# -*- coding: utf-8 -*-
"""
Module: XAU/USD Market Data Fetcher (Multi-MT5 Gateway -> Native MT5 -> Local CSV Cache)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)

Data source priority:
1. Primary authenticated MT5 HTTP Gateway configured in SQLite (works on macOS, Linux & Windows!)
2. Local Windows MetaTrader 5 terminal (if running natively on Windows)
3. Standardized local XAUUSD CSV dataset cache (`data/XAUUSD_M15.csv`, `data/XAUUSD_H4.csv`)
"""

import platform
import subprocess
import time
from typing import Any, Dict, Optional, Tuple, Union

import pandas as pd

try:
    import MetaTrader5 as mt5  # type: ignore
    HAS_MT5 = True
except (ImportError, Exception):
    mt5 = None  # type: ignore
    HAS_MT5 = False

from src.config import MT5_PATH, SYMBOL
from src.core.logger import get_logger
from src.data.historical_loader import (
    ensure_offline_datasets,
    load_cached_data,
    resolve_timeframe,
    sync_and_append_candles,
)
from src.mt5.manager import mt5_manager

logger = get_logger("data.fetcher")

TIMEFRAME_TO_MT5 = {
    "M15": 15,
    "H1": 16385,
    "H4": 16388,
    "D1": 16408,
}


class MT5Fetcher:
    """Tri-source XAU/USD data provider: MT5 HTTP Gateway -> Native MT5 -> Local CSV Cache."""

    def __init__(self, symbol: Optional[str] = None):
        self.symbol = symbol or SYMBOL
        self.connected_mt5 = False
        self._tick_cache: Tuple[float, Optional[Dict[str, Any]]] = (0.0, None)
        self._candles_cache: Dict[str, Tuple[float, pd.DataFrame]] = {}

    def is_terminal_running(self) -> bool:
        """Check whether MetaTrader 5 terminal64.exe is running (Windows only)."""
        if not HAS_MT5 or platform.system().lower() != "windows":
            return False
        try:
            res = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq terminal64.exe"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            return "terminal64.exe" in res.stdout.lower()
        except Exception:
            return False

    def initialize(self) -> bool:
        """Initialize market data sources: ensure CSV fallback exists and probe MT5 if native Windows."""
        ensure_offline_datasets()

        if HAS_MT5 and self.is_terminal_running():
            try:
                if mt5.initialize(path=MT5_PATH, timeout=3000):
                    self.connected_mt5 = True
                    for sym_candidate in [self.symbol, "XAUUSD", "XAUUSDm", "GOLD"]:
                        if mt5.symbol_select(sym_candidate, True):
                            self.symbol = sym_candidate
                            logger.info("Connected to native MT5 terminal | Symbol: %s", self.symbol)
                            break
                    return True
            except Exception as e:
                logger.warning("Native MT5 init warning: %s", e)

        primary = mt5_manager.get_primary_client()
        if primary:
            row, _ = primary
            logger.info("MT5 HTTP Gateway active (%s -> %s) with CSV cache backup.", row["name"], row["base_url"])
        else:
            logger.info("Using local XAUUSD CSV dataset cache (connect an MT5 Gateway in Portal for live ticks).")

        self.connected_mt5 = False
        return True

    def fetch_data(
        self,
        timeframe: Union[int, str],
        n_candles: int = 200,
        closed_only: bool = True,
        prefer_gateway: bool = True,
    ) -> Optional[pd.DataFrame]:
        """
        Fetch n_candles for XAU/USD.
        Uses closed_only=True by default to avoid unfinished-candle repainting during AI inference.
        """
        tf_str = resolve_timeframe(timeframe)
        mt5_tf = timeframe if isinstance(timeframe, int) else TIMEFRAME_TO_MT5.get(tf_str, 16388)

        # 1. Try Primary MT5 HTTP Gateway (with 15s TTL cache to keep portal snappy)
        if prefer_gateway:
            cache_key = f"{tf_str}:{n_candles}:{closed_only}"
            now = time.time()
            cached = self._candles_cache.get(cache_key)
            if cached and (now - cached[0]) < 15.0:
                return cached[1].copy()

            if mt5_manager.get_primary_client() is not None:
                req_count = n_candles + 1 if closed_only else n_candles
                df_gw = mt5_manager.fetch_live_xau_candles(timeframe=tf_str, count=req_count)
                if df_gw is not None and len(df_gw) >= 20:
                    if closed_only and len(df_gw) > 1:
                        df_gw = df_gw.iloc[:-1].tail(n_candles).reset_index(drop=True)
                    else:
                        df_gw = df_gw.tail(n_candles).reset_index(drop=True)
                    df_gw.attrs['source'] = 'MT5_GATEWAY'
                    self._candles_cache[cache_key] = (now, df_gw.copy())
                    return df_gw

        # 2. Try Native Windows MT5
        if self.connected_mt5 and HAS_MT5:
            try:
                mt5.symbol_select(self.symbol, True)
                start_pos = 1 if closed_only else 0
                rates = mt5.copy_rates_from_pos(self.symbol, mt5_tf, start_pos, n_candles)
                if rates is not None and len(rates) > 0:
                    df = pd.DataFrame(rates)
                    df["time"] = pd.to_datetime(df["time"], unit="s")
                    df = df.dropna().reset_index(drop=True)
                    if closed_only:
                        sync_and_append_candles(df, tf_str)
                    df.attrs['source'] = 'MT5_NATIVE'
                    return df
            except Exception as e:
                logger.warning("Native MT5 fetch error: %s — using local cache.", e)

        # 3. Local Standardized CSV Dataset Cache
        df_cached = load_cached_data(tf_str)
        if df_cached is not None and len(df_cached) > 0:
            if closed_only:
                minutes = {'M15': 15, 'H1': 60, 'H4': 240}[tf_str]
                closed_at = pd.to_datetime(df_cached['time'], utc=True) + pd.Timedelta(minutes=minutes)
                df_cached = df_cached[closed_at <= pd.Timestamp.now(tz='UTC')]
            result = df_cached.tail(n_candles).copy().reset_index(drop=True)
            result.attrs['source'] = 'OFFLINE_CACHE'
            return result

        logger.error("Failed to fetch XAU/USD data from MT5 Gateway and local cache.")
        return None

    def get_latest_quote(self) -> Dict[str, Any]:
        """Return latest XAU/USD bid/ask/spread quote from MT5 Gateway, Native MT5, or CSV cache."""
        now = time.time()
        if self._tick_cache[1] and (now - self._tick_cache[0]) < 2.0:
            return dict(self._tick_cache[1])

        # 1. Live MT5 HTTP Gateway tick
        gw_tick = mt5_manager.fetch_live_xau_tick()
        if gw_tick and gw_tick.get("bid", 0) > 0:
            self._tick_cache = (now, gw_tick)
            return dict(gw_tick)

        # 2. Native Windows MT5 tick
        if self.connected_mt5 and HAS_MT5:
            try:
                tick = mt5.symbol_info_tick(self.symbol)
                if tick is not None and tick.bid > 0:
                    spread_pts = round((tick.ask - tick.bid) / 0.01, 1)
                    q = {
                        "bid": float(tick.bid),
                        "ask": float(tick.ask),
                        "spread_points": spread_pts,
                        "time": pd.to_datetime(tick.time, unit="s").strftime("%Y-%m-%d %H:%M:%S"),
                        "source": "MT5_NATIVE",
                        "symbol": self.symbol,
                    }
                    self._tick_cache = (now, q)
                    return dict(q)
            except Exception:
                pass

        # 3. Local CSV Cache
        df = self.fetch_data("M15", 5, closed_only=False, prefer_gateway=False)
        if df is not None and len(df) > 0:
            last = df.iloc[-1]
            bid = float(last["close"])
            spread_pts = float(last.get("spread", 18.0))
            ask = round(bid + spread_pts * 0.01, 2)
            q = {
                "bid": round(bid, 2),
                "ask": ask,
                "spread_points": spread_pts,
                "time": str(last["time"])[:19],
                "source": "OFFLINE_CACHE",
                "symbol": self.symbol,
            }
            self._tick_cache = (now, q)
            return dict(q)

        return {
            "bid": 0.0,
            "ask": 0.0,
            "spread_points": 18.0,
            "time": "",
            "source": "UNAVAILABLE",
            "symbol": self.symbol,
        }

    def shutdown(self) -> None:
        if self.connected_mt5 and HAS_MT5:
            mt5.shutdown()
            self.connected_mt5 = False
