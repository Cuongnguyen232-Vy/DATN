# -*- coding: utf-8 -*-
"""
Module: Historical Data Loader & Offline Cache Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Fixes applied:
- Exact MT5 timeframe constant mapping (16388 -> H4, 15 -> M15) so H4 candles
  never corrupt XAUUSD_M15.csv.
- Atomic file writes (.tmp -> os.replace) to avoid partial reads.
"""

import os
from datetime import datetime
from typing import Optional, Union

import numpy as np
import pandas as pd
import requests

from src.config import DATA_DIR
from src.core.logger import get_logger

logger = get_logger("data.historical_loader")

CSV_H4_PATH = os.path.join(DATA_DIR, "XAUUSD_H4.csv")
CSV_M15_PATH = os.path.join(DATA_DIR, "XAUUSD_M15.csv")
CSV_H1_PATH = os.path.join(DATA_DIR, "XAUUSD_H1.csv")

# Standard MetaTrader 5 numeric timeframe constants
MT5_TIMEFRAME_MAP = {
    15: "M15",
    16385: "H1",
    16388: "H4",
    16408: "D1",
}


def resolve_timeframe(timeframe: Union[int, str]) -> str:
    """Normalize MT5 numeric constants or string labels into canonical 'H4' or 'M15'."""
    if isinstance(timeframe, int):
        mapped = MT5_TIMEFRAME_MAP.get(timeframe)
        if mapped in ("H4", "M15", "H1"):
            return mapped
        return "H4" if timeframe >= 16388 else "M15"

    tf = str(timeframe).strip().upper()
    if tf in ('16385', 'H1', '1H', '60'):
        return 'H1'
    if tf in ("16388", "H4", "4H", "240"):
        return "H4"
    if tf in ("15", "M15", "15M"):
        return "M15"
    return "H4" if "4" in tf else "M15"


def _target_csv(timeframe: Union[int, str]) -> str:
    return {'H4': CSV_H4_PATH, 'H1': CSV_H1_PATH, 'M15': CSV_M15_PATH}[resolve_timeframe(timeframe)]


def download_gold_yahoo(range_days: int = 730, interval: str = "1h") -> Optional[pd.DataFrame]:
    """Download real Gold futures (GC=F) historical OHLCV from Yahoo Finance."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval={interval}&range={range_days}d"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            result = data["chart"]["result"][0]
            timestamps = result["timestamp"]
            quote = result["indicators"]["quote"][0]
            df = pd.DataFrame({
                "time": pd.to_datetime(timestamps, unit="s"),
                "open": quote.get("open"),
                "high": quote.get("high"),
                "low": quote.get("low"),
                "close": quote.get("close"),
                "tick_volume": quote.get("volume", [100] * len(timestamps)),
            })
            df.dropna(inplace=True)
            df["spread"] = 15.0
            return df
    except Exception as e:
        logger.warning("Yahoo Finance download failed: %s", e)
    return None


def generate_synthetic_gold_candles(
    n_candles: int = 2500, start_price: float = 2350.0, timeframe: str = "H4"
) -> pd.DataFrame:
    """Failsafe generator for realistic geometric random walk Gold OHLCV candles."""
    rng = np.random.default_rng(42)
    dt_end = datetime.now()
    delta = pd.Timedelta(hours=4) if resolve_timeframe(timeframe) == "H4" else pd.Timedelta(minutes=15)
    timestamps = [dt_end - (n_candles - i) * delta for i in range(n_candles)]

    dt = 1.0 / 252.0
    mu = 0.08
    sigma = 0.18
    returns = rng.normal((mu - 0.5 * sigma ** 2) * dt, sigma * np.sqrt(dt), n_candles)
    shocks = rng.choice([0, 1], size=n_candles, p=[0.97, 0.03])
    returns += shocks * rng.normal(0, 0.015, n_candles)

    opens = start_price * np.exp(np.cumsum(returns))
    highs, lows, closes, volumes = [], [], [], []
    for o in opens:
        c = o * (1.0 + rng.normal(0, 0.003))
        h = max(o, c) * (1.0 + abs(rng.normal(0, 0.004)))
        l = min(o, c) * (1.0 - abs(rng.normal(0, 0.004)))
        v = int(rng.lognormal(7.5, 0.6))
        highs.append(round(float(h), 2))
        lows.append(round(float(l), 2))
        closes.append(round(float(c), 2))
        volumes.append(v)

    return pd.DataFrame({
        "time": timestamps,
        "open": np.round(opens, 2),
        "high": highs,
        "low": lows,
        "close": closes,
        "tick_volume": volumes,
        "spread": [15.0] * n_candles,
    })


def _atomic_to_csv(df: pd.DataFrame, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp"
    df.to_csv(tmp_path, index=False)
    os.replace(tmp_path, path)


def ensure_offline_datasets() -> None:
    """Verify offline datasets exist; download or synthesize if missing."""
    os.makedirs(DATA_DIR, exist_ok=True)

    if not os.path.exists(CSV_H4_PATH) or os.path.getsize(CSV_H4_PATH) < 1000:
        logger.info("Initializing local H4 dataset...")
        df_h4 = download_gold_yahoo(range_days=730, interval="1h")
        if df_h4 is not None and len(df_h4) >= 300:
            df_h4 = df_h4.set_index("time").resample("4h").agg({
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "tick_volume": "sum",
                "spread": "last",
            }).dropna().reset_index()
            _atomic_to_csv(df_h4, CSV_H4_PATH)
        else:
            df_syn = generate_synthetic_gold_candles(n_candles=3000, start_price=2150.0, timeframe="H4")
            _atomic_to_csv(df_syn, CSV_H4_PATH)

    if not os.path.exists(CSV_M15_PATH) or os.path.getsize(CSV_M15_PATH) < 1000:
        logger.info("Initializing local M15 dataset...")
        df_m15 = download_gold_yahoo(range_days=60, interval="15m")
        if df_m15 is not None and len(df_m15) >= 500:
            _atomic_to_csv(df_m15, CSV_M15_PATH)
        else:
            df_syn_m15 = generate_synthetic_gold_candles(n_candles=5000, start_price=2600.0, timeframe="M15")
            _atomic_to_csv(df_syn_m15, CSV_M15_PATH)


def load_cached_data(timeframe: Union[int, str] = "H4") -> pd.DataFrame:
    """Read local OHLCV cache for the given timeframe (sorted, deduplicated)."""
    ensure_offline_datasets()
    target_path = _target_csv(timeframe)
    if resolve_timeframe(timeframe) == 'H1' and not os.path.exists(target_path):
        # Only complete hourly groups; never return M15 candles labelled as H1.
        base = load_cached_data('M15').set_index('time')
        hourly = base.resample('1h').agg({'open': 'first', 'high': 'max', 'low': 'min',
                                        'close': 'last', 'tick_volume': 'sum', 'spread': 'last'})
        counts = base['close'].resample('1h').count()
        return hourly[counts == 4].dropna().reset_index()
    if not os.path.exists(target_path):
        return pd.DataFrame()
    df = pd.read_csv(target_path)
    df["time"] = pd.to_datetime(df["time"])
    df = df.drop_duplicates(subset=["time"], keep="last").sort_values("time").reset_index(drop=True)
    return df


def sync_and_append_candles(df_new: pd.DataFrame, timeframe: Union[int, str] = "H4") -> bool:
    """Merge and atomically persist latest candles into the matching timeframe CSV."""
    if df_new is None or len(df_new) == 0:
        return False

    target_path = _target_csv(timeframe)
    try:
        if os.path.exists(target_path):
            df_old = pd.read_csv(target_path)
            df_old["time"] = pd.to_datetime(df_old["time"])
        else:
            df_old = pd.DataFrame()

        keep_cols = ["time", "open", "high", "low", "close", "tick_volume", "spread"]
        available_cols = [c for c in keep_cols if c in df_new.columns]
        df_to_add = df_new[available_cols].copy()
        df_to_add["time"] = pd.to_datetime(df_to_add["time"])

        df_merged = pd.concat([df_old, df_to_add], ignore_index=True) if not df_old.empty else df_to_add
        df_merged = (
            df_merged.drop_duplicates(subset=["time"], keep="last")
            .sort_values("time")
            .reset_index(drop=True)
        )
        _atomic_to_csv(df_merged, target_path)
        return True
    except Exception as e:
        logger.warning("Cache sync failed for %s: %s", target_path, e)
        return False


def update_from_web(range_days: int = 30) -> bool:
    """Pull latest candles from Yahoo Finance and merge into local H4/M15 caches."""
    try:
        df_new_h4 = download_gold_yahoo(range_days=range_days, interval="1h")
        if df_new_h4 is not None and len(df_new_h4) > 0:
            resampled = df_new_h4.set_index("time").resample("4h").agg({
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "tick_volume": "sum",
                "spread": "last",
            }).dropna().reset_index()
            sync_and_append_candles(resampled, "H4")

        df_new_m15 = download_gold_yahoo(range_days=min(range_days, 15), interval="15m")
        if df_new_m15 is not None and len(df_new_m15) > 0:
            sync_and_append_candles(df_new_m15, "M15")
        return True
    except Exception as e:
        logger.warning("Online Yahoo update failed: %s", e)
        return False
