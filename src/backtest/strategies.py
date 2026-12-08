# -*- coding: utf-8 -*-
"""
Module: Pluggable Quantitative Backtest Strategies
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Strategies:
1. SuperTrendStrategy   : Daily BUY/SELL flip signals via causal SuperTrend(period, mult).
2. SuperTrendAIStrategy : SuperTrend daily BUY/SELL entries enhanced with causal H4 AI confirmation/sizing.
3. EMABaselineStrategy  : Classical EMA(21)/EMA(89) trend crossover baseline.
4. AISignalStrategy     : Pure AI directional signal strategy.
5. AIHybridGridStrategy : Causal H4 AI Regime Filter + M15 EMA + ATR Grid.
"""

from abc import ABC, abstractmethod
from typing import Optional

import pandas as pd

from src.core.logger import get_logger
from src.core.types import SignalType
from src.data.features import FeatureEngine
from src.data.historical_loader import load_cached_data

logger = get_logger("backtest.strategies")


class BaseStrategy(ABC):
    """Interface for pluggable backtesting strategies."""

    name: str = "base"
    display_name: str = "Base Strategy"
    flip_on_opposite: bool = False

    def __init__(self, st_period: int = 10, st_multiplier: float = 2.5):
        self.st_period = int(st_period)
        self.st_multiplier = float(st_multiplier)

    def prepare(self, df: pd.DataFrame, ai_engine=None) -> pd.DataFrame:
        """Attach causal EMA & SuperTrend columns to `df` prior to simulation."""
        out = FeatureEngine.compute_supertrend(df, period=self.st_period, multiplier=self.st_multiplier)
        out["ema_fast"] = out["close"].ewm(span=21, adjust=False, min_periods=21).mean()
        out["ema_slow"] = out["close"].ewm(span=89, adjust=False, min_periods=89).mean()
        return out

    @abstractmethod
    def get_entry_signal(self, row: pd.Series) -> Optional[str]:
        """Return 'BUY', 'SELL', or None for the current bar."""
        raise NotImplementedError


class _AISignalMixin:
    """Projects strictly causal closed-bar H4 AI predictions onto execution timeframe."""

    def _attach_causal_h4_ai(self, df: pd.DataFrame, ai_engine=None) -> pd.DataFrame:
        from src.engine.ai_engine import AIEngine

        engine = ai_engine or AIEngine()
        if engine.model is None or engine.scaler is None:
            if not engine.load_model(auto_train_if_incompatible=False):
                raise ValueError('A verified model is required; backtesting must not auto-train on evaluation data.')
        self.ai_metadata = engine.metadata

        df_h4 = load_cached_data("H4")
        ai_df = engine.predict_series(df_h4)

        out = df.copy()
        out["time"] = pd.to_datetime(out["time"])
        if ai_df.empty:
            out["ai_signal"] = SignalType.NEUTRAL.value
            out["ai_prob_buy"] = 0.33
            out["ai_prob_sell"] = 0.33
            out["ai_prob_hold"] = 0.34
            out["ai_confidence"] = 0.34
            return out

        ai_proj = ai_df.copy()
        ai_proj["available_time"] = pd.to_datetime(ai_proj["time"]) + pd.Timedelta(hours=4)
        ai_proj = ai_proj.sort_values("available_time").rename(columns={
            "signal": "ai_signal",
            "prob_buy": "ai_prob_buy",
            "prob_sell": "ai_prob_sell",
            "prob_hold": "ai_prob_hold",
            "confidence": "ai_confidence",
        })

        merged = pd.merge_asof(
            out.sort_values("time"),
            ai_proj[["available_time", "ai_signal", "ai_prob_buy", "ai_prob_sell", "ai_prob_hold", "ai_confidence"]],
            left_on="time",
            right_on="available_time",
            direction="backward",
        )
        merged["ai_signal"] = merged["ai_signal"].fillna(SignalType.NEUTRAL.value)
        merged["ai_prob_buy"] = merged["ai_prob_buy"].fillna(0.33)
        merged["ai_prob_sell"] = merged["ai_prob_sell"].fillna(0.33)
        merged["ai_prob_hold"] = merged["ai_prob_hold"].fillna(0.34)
        merged["ai_confidence"] = merged["ai_confidence"].fillna(0.34)
        merged = merged.drop(columns=["available_time"], errors="ignore")
        return merged.reset_index(drop=True)


class SuperTrendStrategy(BaseStrategy):
    """Pure SuperTrend Strategy: active daily BUY/SELL entries & exits on every SuperTrend flip."""

    name = "supertrend"
    display_name = "SuperTrend Daily Trend"
    flip_on_opposite = True

    def get_entry_signal(self, row: pd.Series) -> Optional[str]:
        sig = row.get("st_signal")
        if sig in ("BUY", "SELL"):
            return sig
        return None


class SuperTrendAIStrategy(_AISignalMixin, BaseStrategy):
    """
    SuperTrend + AI Filter Strategy:
    Generates clear daily BUY/SELL trades on SuperTrend flips while vetoing extreme
    counter-regime signals where H4 AI strongly opposes the flip.
    """

    name = "supertrend_ai"
    display_name = "SuperTrend + AI Filter"
    flip_on_opposite = True

    def __init__(
        self,
        st_period: int = 10,
        st_multiplier: float = 2.5,
        veto_prob: float = 0.56,
        veto_margin: float = 0.22,
    ):
        super().__init__(st_period=st_period, st_multiplier=st_multiplier)
        self.veto_prob = veto_prob
        self.veto_margin = veto_margin

    def prepare(self, df: pd.DataFrame, ai_engine=None) -> pd.DataFrame:
        out = super().prepare(df, ai_engine=ai_engine)
        return self._attach_causal_h4_ai(out, ai_engine=ai_engine)

    def get_entry_signal(self, row: pd.Series) -> Optional[str]:
        sig = row.get("st_signal")
        if sig not in ("BUY", "SELL"):
            return None
        pb = float(row.get("ai_prob_buy", 0.33))
        ps = float(row.get("ai_prob_sell", 0.33))
        # Veto only when AI has strong conviction AGAINST the SuperTrend flip
        if sig == "BUY" and ps >= self.veto_prob and (ps - pb) >= self.veto_margin:
            return None
        if sig == "SELL" and pb >= self.veto_prob and (pb - ps) >= self.veto_margin:
            return None
        return sig


class EMABaselineStrategy(BaseStrategy):
    """Baseline: Classical EMA(21)/EMA(89) trend-following."""

    name = "ema_baseline"
    display_name = "EMA(21/89) Baseline"
    flip_on_opposite = False

    def get_entry_signal(self, row: pd.Series) -> Optional[str]:
        if pd.isna(row["ema_fast"]) or pd.isna(row["ema_slow"]):
            return None
        if row["ema_fast"] > row["ema_slow"] and row["close"] > row["ema_fast"]:
            return "BUY"
        if row["ema_fast"] < row["ema_slow"] and row["close"] < row["ema_fast"]:
            return "SELL"
        return None


class AISignalStrategy(_AISignalMixin, BaseStrategy):
    """Pure AI Directional Strategy using causal H4 AI probability gate."""

    name = "ai_signal"
    display_name = "VQuant Pure AI Signal"
    flip_on_opposite = True

    def __init__(self, min_prob: float = 0.42, min_margin: float = 0.08, **kwargs):
        super().__init__(**kwargs)
        self.min_prob = min_prob
        self.min_margin = min_margin

    def prepare(self, df: pd.DataFrame, ai_engine=None) -> pd.DataFrame:
        out = super().prepare(df, ai_engine=ai_engine)
        return self._attach_causal_h4_ai(out, ai_engine=ai_engine)

    def get_entry_signal(self, row: pd.Series) -> Optional[str]:
        pb = float(row.get("ai_prob_buy", 0.0))
        ps = float(row.get("ai_prob_sell", 0.0))
        if pb >= self.min_prob and (pb - ps) >= self.min_margin:
            return "BUY"
        if ps >= self.min_prob and (ps - pb) >= self.min_margin:
            return "SELL"
        return None


class AIHybridGridStrategy(_AISignalMixin, BaseStrategy):
    """Flagship Hybrid Grid Strategy: EMA21/89 Momentum + Causal H4 AI Veto Filter."""

    name = "ai_hybrid"
    display_name = "VQuant AI + EMA Hybrid Grid"
    flip_on_opposite = False

    def __init__(self, min_prob: float = 0.45, min_margin: float = 0.10, **kwargs):
        super().__init__(**kwargs)
        self.min_prob = min_prob
        self.min_margin = min_margin

    def prepare(self, df: pd.DataFrame, ai_engine=None) -> pd.DataFrame:
        out = super().prepare(df, ai_engine=ai_engine)
        return self._attach_causal_h4_ai(out, ai_engine=ai_engine)

    def get_entry_signal(self, row: pd.Series) -> Optional[str]:
        if pd.isna(row["ema_fast"]) or pd.isna(row["ema_slow"]):
            return None
        pb = float(row.get("ai_prob_buy", 0.33))
        ps = float(row.get("ai_prob_sell", 0.33))
        ema_bull = (row["ema_fast"] > row["ema_slow"]) and (row["close"] > row["ema_fast"])
        ema_bear = (row["ema_fast"] < row["ema_slow"]) and (row["close"] < row["ema_fast"])

        ai_blocks_buy = (ps >= self.min_prob) and ((ps - pb) >= self.min_margin)
        ai_blocks_sell = (pb >= self.min_prob) and ((pb - ps) >= self.min_margin)
        if ema_bull and not ai_blocks_buy:
            return "BUY"
        if ema_bear and not ai_blocks_sell:
            return "SELL"
        return None


def create_strategy(
    name: str,
    min_prob: float = 0.42,
    min_margin: float = 0.08,
    st_period: int = 10,
    st_multiplier: float = 2.5,
) -> BaseStrategy:
    key = str(name).strip().lower()
    if key in ("supertrend", "st"):
        return SuperTrendStrategy(st_period=st_period, st_multiplier=st_multiplier)
    if key in ("supertrend_ai", "st_ai"):
        return SuperTrendAIStrategy(st_period=st_period, st_multiplier=st_multiplier)
    if key in ("ema", "ema_baseline", "baseline"):
        return EMABaselineStrategy(st_period=st_period, st_multiplier=st_multiplier)
    if key in ("ai", "ai_signal", "pure_ai"):
        return AISignalStrategy(min_prob=min_prob, min_margin=min_margin, st_period=st_period, st_multiplier=st_multiplier)
    return AIHybridGridStrategy(min_prob=min_prob, min_margin=min_margin, st_period=st_period, st_multiplier=st_multiplier)
