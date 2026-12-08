# -*- coding: utf-8 -*-
"""
Module: Stationary Causal Quantitative Feature Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Design guarantees:
1. 100% Causal: Zero .bfill(), zero centered windows, zero future lookahead.
2. 100% Scale-Invariant / Stationary Model Inputs: Raw price levels (open, high,
   low, close, ema_20, ema_50, bb_high, bb_low, atr_14, spread) are NEVER fed into
   ML/DL models — preventing distribution shift when Gold moves from $2,300 to $5,500+.
3. Explicit FEATURE_COLUMNS contract shared across training, benchmark, and live inference.
4. Zero dependency on unmaintained 'ta' package — pure vectorized pandas/numpy.
"""

from typing import List

import numpy as np
import pandas as pd


class FeatureEngine:
    """Computes 24 strictly causal, stationary quantitative features for XAU/USD."""

    FEATURE_COLUMNS: List[str] = [
        # 1. Multi-horizon Log Returns (4)
        "log_ret_1",
        "log_ret_3",
        "log_ret_6",
        "log_ret_12",
        # 2. ATR-Normalized Candle Microstructure (4)
        "body_atr",
        "upper_wick_atr",
        "lower_wick_atr",
        "hl_range_pct",
        # 3. Momentum Oscillators (4)
        "rsi_norm",
        "stoch_k_norm",
        "stoch_d_norm",
        "roc_10",
        # 4. Stationary Trend & Moving Average Distance (6)
        "ema_spread_pct",
        "close_ema20_atr",
        "close_ema50_atr",
        "macd_norm",
        "macd_signal_norm",
        "macd_diff_norm",
        # 5. Volatility Regime (3)
        "bb_width",
        "bb_pct",
        "atr_norm",
        # 6. Volume Dynamics & Market Session Cyclical Encoding (3)
        "vol_ratio",
        "hour_sin",
        "hour_cos",
    ]

    @staticmethod
    def _wilder_rsi(close: pd.Series, window: int = 14) -> pd.Series:
        delta = close.diff()
        gain = delta.clip(lower=0.0)
        loss = (-delta).clip(lower=0.0)
        avg_gain = gain.ewm(alpha=1.0 / window, min_periods=window, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1.0 / window, min_periods=window, adjust=False).mean()
        rs = avg_gain / (avg_loss + 1e-10)
        return 100.0 - (100.0 / (1.0 + rs))

    @staticmethod
    def _atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
        prev_close = close.shift(1)
        tr = pd.concat(
            [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
            axis=1,
        ).max(axis=1)
        return tr.ewm(alpha=1.0 / window, min_periods=window, adjust=False).mean()

    @classmethod
    def add_features(cls, df: pd.DataFrame) -> pd.DataFrame:
        """
        Compute causal stationary features while preserving OHLCV/time/atr_14/rsi
        for labeling, charting, and telemetry explanations.
        """
        out = df.copy()
        close = out["close"].astype(float)
        open_ = out["open"].astype(float)
        high = out["high"].astype(float)
        low = out["low"].astype(float)
        eps = 1e-8

        # Base Volatility: Wilder ATR(14) — strictly causal
        atr_14 = cls._atr(high, low, close, window=14)
        out["atr_14"] = atr_14
        out["atr_norm"] = (atr_14 / (close + eps)) * 100.0

        # 1. Multi-horizon Log Returns (%)
        log_c = np.log(close.clip(lower=eps))
        out["log_ret_1"] = (log_c - log_c.shift(1)) * 100.0
        out["log_ret_3"] = (log_c - log_c.shift(3)) * 100.0
        out["log_ret_6"] = (log_c - log_c.shift(6)) * 100.0
        out["log_ret_12"] = (log_c - log_c.shift(12)) * 100.0

        # 2. ATR-Normalized Candle Structure
        out["body_atr"] = (close - open_) / (atr_14 + eps)
        out["upper_wick_atr"] = (high - np.maximum(open_, close)) / (atr_14 + eps)
        out["lower_wick_atr"] = (np.minimum(open_, close) - low) / (atr_14 + eps)
        out["hl_range_pct"] = ((high - low) / (close + eps)) * 100.0

        # 3. Momentum Indicators (keep raw 'rsi' / 'stoch_k' for telemetry & tests)
        rsi = cls._wilder_rsi(close, window=14)
        out["rsi"] = rsi
        out["rsi_norm"] = (rsi - 50.0) / 50.0

        low14 = low.rolling(window=14, min_periods=14).min()
        high14 = high.rolling(window=14, min_periods=14).max()
        stoch_k = ((close - low14) / (high14 - low14 + eps)) * 100.0
        stoch_d = stoch_k.rolling(window=3, min_periods=3).mean()
        out["stoch_k"] = stoch_k
        out["stoch_d"] = stoch_d
        out["stoch_k_norm"] = (stoch_k - 50.0) / 50.0
        out["stoch_d_norm"] = (stoch_d - 50.0) / 50.0

        out["roc_10"] = ((close - close.shift(10)) / (close.shift(10) + eps)) * 100.0

        # 4. Trend Indicators (Normalized — no raw price levels in FEATURE_COLUMNS)
        ema_12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
        ema_26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
        macd_line = ema_12 - ema_26
        macd_sig = macd_line.ewm(span=9, adjust=False, min_periods=9).mean()
        macd_diff = macd_line - macd_sig
        out["macd"] = macd_line
        out["macd_signal"] = macd_sig
        out["macd_diff"] = macd_diff
        out["macd_norm"] = (macd_line / (close + eps)) * 100.0
        out["macd_signal_norm"] = (macd_sig / (close + eps)) * 100.0
        out["macd_diff_norm"] = (macd_diff / (close + eps)) * 100.0

        ema_20 = close.ewm(span=20, adjust=False, min_periods=20).mean()
        ema_50 = close.ewm(span=50, adjust=False, min_periods=50).mean()
        out["ema_20"] = ema_20
        out["ema_50"] = ema_50
        out["ema_spread_pct"] = ((ema_20 - ema_50) / (close + eps)) * 100.0
        out["close_ema20_atr"] = (close - ema_20) / (atr_14 + eps)
        out["close_ema50_atr"] = (close - ema_50) / (atr_14 + eps)

        # 5. Volatility Bands (Normalized)
        bb_mid = close.rolling(window=20, min_periods=20).mean()
        bb_std = close.rolling(window=20, min_periods=20).std(ddof=0)
        bb_high = bb_mid + 2.0 * bb_std
        bb_low = bb_mid - 2.0 * bb_std
        out["bb_width"] = ((bb_high - bb_low) / (bb_mid + eps)) * 100.0
        out["bb_pct"] = (close - bb_low) / (bb_high - bb_low + eps)

        # 6. Causal Volume Ratio (NO .bfill()!)
        if "tick_volume" in out.columns:
            vol = out["tick_volume"].astype(float)
            vol_mean = vol.rolling(window=20, min_periods=20).mean()
            out["vol_ratio"] = np.log1p((vol / (vol_mean + eps)).clip(lower=0.0, upper=20.0))
        else:
            out["vol_ratio"] = 0.0

        # 7. Market Session Cyclical Time Encoding (Asia / London / NY Gold sessions)
        if "time" in out.columns:
            dt = pd.to_datetime(out["time"])
            hour_rad = 2.0 * np.pi * dt.dt.hour / 24.0
            out["hour_sin"] = np.sin(hour_rad)
            out["hour_cos"] = np.cos(hour_rad)
        else:
            out["hour_sin"] = 0.0
            out["hour_cos"] = 1.0

        # Drop warmup NaN rows strictly (no forward/backward leak)
        out = out.replace([np.inf, -np.inf], np.nan)
        out = out.dropna(subset=cls.FEATURE_COLUMNS)
        return out.reset_index(drop=True)

    @classmethod
    def get_feature_matrix(cls, df: pd.DataFrame, feature_cols: List[str] = None) -> np.ndarray:
        """Extract exact ordered feature matrix matching FEATURE_COLUMNS."""
        cols = feature_cols or cls.FEATURE_COLUMNS
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required stationary feature columns: {missing}")
        return df[cols].astype(np.float32).values

    @classmethod
    def compute_supertrend(
        cls,
        df: pd.DataFrame,
        period: int = 10,
        multiplier: float = 2.5,
    ) -> pd.DataFrame:
        """
        Strictly causal SuperTrend indicator returning:
          - supertrend   : active trailing SuperTrend price level
          - st_direction : +1 (BULLISH) or -1 (BEARISH)
          - st_signal    : 'BUY' on -1 -> +1 flip, 'SELL' on +1 -> -1 flip, else None
        """
        out = df.copy()
        high = out["high"].astype(float).values
        low = out["low"].astype(float).values
        close = out["close"].astype(float).values
        n = len(out)

        atr = cls._atr(
            pd.Series(high), pd.Series(low), pd.Series(close), window=max(2, int(period))
        ).values
        hl2 = (high + low) * 0.5
        basic_upper = hl2 + multiplier * atr
        basic_lower = hl2 - multiplier * atr

        final_upper = np.full(n, np.nan, dtype=np.float64)
        final_lower = np.full(n, np.nan, dtype=np.float64)
        supertrend = np.full(n, np.nan, dtype=np.float64)
        direction = np.ones(n, dtype=np.int8)
        signals = [None] * n

        start = max(1, int(period))
        for i in range(start, n):
            if np.isnan(atr[i]):
                continue
            prev_fu = final_upper[i - 1]
            prev_fl = final_lower[i - 1]

            if np.isnan(prev_fu) or basic_upper[i] < prev_fu or close[i - 1] > prev_fu:
                final_upper[i] = basic_upper[i]
            else:
                final_upper[i] = prev_fu

            if np.isnan(prev_fl) or basic_lower[i] > prev_fl or close[i - 1] < prev_fl:
                final_lower[i] = basic_lower[i]
            else:
                final_lower[i] = prev_fl

            prev_dir = direction[i - 1]
            if prev_dir == 1:
                if close[i] < final_lower[i]:
                    direction[i] = -1
                    supertrend[i] = final_upper[i]
                    signals[i] = "SELL"
                else:
                    direction[i] = 1
                    supertrend[i] = final_lower[i]
            else:
                if close[i] > final_upper[i]:
                    direction[i] = 1
                    supertrend[i] = final_lower[i]
                    signals[i] = "BUY"
                else:
                    direction[i] = -1
                    supertrend[i] = final_upper[i]

        out["supertrend"] = supertrend
        out["st_direction"] = direction
        out["st_signal"] = signals
        return out
