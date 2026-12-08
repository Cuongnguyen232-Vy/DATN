# -*- coding: utf-8 -*-
"""
Module: Scale-Invariant Time-Series Pattern Matcher (KNN Cosine Similarity)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Fixes applied:
- Uses scale-invariant cumulative percentage returns ((window / window[0]) - 1.0)
  instead of raw USD deltas so patterns at $2,300 match patterns at $5,500 accurately.
- Excludes the most recent `exclude_last_n` historical windows to prevent trivial
  self-matching leakage (similarity = 1.0 against the current window).
- Evaluates multi-bar future % return (`future_horizon=4` by default) matching Triple-Barrier horizon.
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity

from src.core.logger import get_logger

logger = get_logger("models.pattern_matcher")


class PatternMatcher:
    """Vectorized KNN Cosine Similarity search over historical Gold price trajectories."""

    def __init__(
        self,
        history_df: pd.DataFrame,
        window_size: int = 50,
        future_horizon: int = 4,
    ):
        self.window_size = int(window_size)
        self.future_horizon = int(future_horizon)
        self.history_df = history_df.copy()

        if "time" in self.history_df.columns:
            self.history_df = self.history_df.set_index("time")

        self.patterns, self.outcomes_pct, self.outcomes_usd, self.dates = self._build_database()

    @staticmethod
    def _normalize_window(window: np.ndarray) -> np.ndarray:
        """Scale-invariant relative trajectory starting from 0.0."""
        arr = np.asarray(window, dtype=np.float64)
        base = arr[0] if abs(arr[0]) > 1e-8 else 1.0
        rel = (arr / base) - 1.0
        # Guard against zero-norm flat windows
        if np.linalg.norm(rel) < 1e-12:
            return np.zeros_like(rel)
        return rel

    def _build_database(self):
        closes = self.history_df["close"].astype(float).values
        idx_dates = self.history_df.index.values

        max_start = len(closes) - self.window_size - self.future_horizon
        if max_start <= 0:
            return np.empty((0, self.window_size)), np.empty((0,)), np.empty((0,)), []

        patterns, outcomes_pct, outcomes_usd, dates = [], [], [], []
        for i in range(max_start):
            end = i + self.window_size
            window = closes[i:end]
            norm_w = self._normalize_window(window)

            entry_close = closes[end - 1]
            future_close = closes[end - 1 + self.future_horizon]
            change_usd = future_close - entry_close
            change_pct = (change_usd / max(entry_close, 1e-8)) * 100.0

            patterns.append(norm_w)
            outcomes_pct.append(change_pct)
            outcomes_usd.append(change_usd)
            dates.append(idx_dates[end - 1])

        return (
            np.asarray(patterns, dtype=np.float64),
            np.asarray(outcomes_pct, dtype=np.float64),
            np.asarray(outcomes_usd, dtype=np.float64),
            dates,
        )

    def find_similar_patterns(
        self,
        current_window: np.ndarray,
        top_k: int = 5,
        exclude_last_n: int = None,
    ) -> List[Dict[str, Any]]:
        """
        Find top_k non-overlapping historical analogues most similar to `current_window`.
        Automatically excludes the most recent `window_size` patterns to eliminate self-matching.
        """
        if len(current_window) != self.window_size or len(self.patterns) == 0:
            return []

        exclude = self.window_size if exclude_last_n is None else int(exclude_last_n)
        usable_end = len(self.patterns) - max(0, exclude)
        if usable_end < top_k:
            usable_end = len(self.patterns)

        query = self._normalize_window(current_window).reshape(1, -1)
        if np.linalg.norm(query) < 1e-12:
            return []

        pool = self.patterns[:usable_end]
        similarities = cosine_similarity(query, pool)[0]

        # Enforce minimum spacing between selected matches so top_k are distinct regimes
        sorted_indices = np.argsort(similarities)[::-1]
        selected: List[int] = []
        min_gap = max(3, self.window_size // 5)
        for idx in sorted_indices:
            if all(abs(int(idx) - s) >= min_gap for s in selected):
                selected.append(int(idx))
                if len(selected) >= top_k:
                    break

        results: List[Dict[str, Any]] = []
        for idx in selected:
            results.append({
                "similarity": round(float(similarities[idx]), 4),
                "future_change_pct": round(float(self.outcomes_pct[idx]), 3),
                "future_change_usd": round(float(self.outcomes_usd[idx]), 2),
                "date": str(self.dates[idx])[:19],
            })
        return results
