# -*- coding: utf-8 -*-
"""
Module: Quantitative Triple-Barrier & Sequence Labeling
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Implements Marcos López de Prado's Triple-Barrier Method using strictly causal
ATR(14) barriers over a multi-candle horizon. Eliminates single-candle noise and
hardcoded USD thresholds ($3.00) that fail when Gold doubles in price.
"""

from typing import Tuple

import numpy as np
import pandas as pd


def triple_barrier_labels(
    df: pd.DataFrame,
    horizon: int = 4,
    tp_atr_mult: float = 1.25,
    sl_atr_mult: float = 1.25,
) -> np.ndarray:
    """
    Assign scale-invariant 3-class labels to every bar t based on future bars [t+1 .. t+horizon]:
      - 1 (BUY)  : Upper barrier (close[t] + tp_atr_mult * atr[t]) hit BEFORE lower barrier.
      - 2 (SELL) : Lower barrier (close[t] - sl_atr_mult * atr[t]) hit BEFORE upper barrier.
      - 0 (HOLD) : Vertical barrier (horizon expires) without decisively hitting either barrier.

    Bars within the final `horizon` rows receive label -1 (unlabeled) and are excluded.
    """
    closes = df["close"].astype(float).values
    highs = df["high"].astype(float).values
    lows = df["low"].astype(float).values

    if "atr_14" in df.columns:
        atrs = df["atr_14"].astype(float).values
    else:
        tr = np.maximum(
            highs - lows,
            np.maximum(
                np.abs(highs - np.roll(closes, 1)),
                np.abs(lows - np.roll(closes, 1)),
            ),
        )
        tr[0] = highs[0] - lows[0]
        atrs = pd.Series(tr).ewm(alpha=1.0 / 14.0, adjust=False).mean().values

    n = len(df)
    labels = np.full(n, -1, dtype=np.int64)

    for i in range(n - horizon):
        entry = closes[i]
        atr_i = atrs[i]
        if not np.isfinite(atr_i) or atr_i <= 0:
            labels[i] = 0
            continue

        upper = entry + tp_atr_mult * atr_i
        lower = entry - sl_atr_mult * atr_i

        outcome = 0
        for step in range(1, horizon + 1):
            h = highs[i + step]
            l = lows[i + step]
            hit_up = h >= upper
            hit_dn = l <= lower
            if hit_up and hit_dn:
                # Ambiguous bar hitting both barriers -> use bar close bias
                outcome = 1 if closes[i + step] >= entry else 2
                break
            elif hit_up:
                outcome = 1
                break
            elif hit_dn:
                outcome = 2
                break

        labels[i] = outcome

    return labels


def build_sequence_dataset(
    scaled_features: np.ndarray,
    labels: np.ndarray,
    time_steps: int = 50,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Build sliding sequences X of shape (N, time_steps, n_features), aligned labels y,
    and ending row indices `end_indices` so splits can enforce exact temporal boundaries.
    """
    n = len(scaled_features)
    X_list, y_list, idx_list = [], [], []
    for end_idx in range(time_steps - 1, n):
        lbl = labels[end_idx]
        if lbl < 0:
            continue
        start_idx = end_idx - time_steps + 1
        X_list.append(scaled_features[start_idx : end_idx + 1])
        y_list.append(lbl)
        idx_list.append(end_idx)

    if not X_list:
        return (
            np.empty((0, time_steps, scaled_features.shape[1]), dtype=np.float32),
            np.empty((0,), dtype=np.int64),
            np.empty((0,), dtype=np.int64),
        )
    return (
        np.asarray(X_list, dtype=np.float32),
        np.asarray(y_list, dtype=np.int64),
        np.asarray(idx_list, dtype=np.int64),
    )
