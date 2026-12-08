# -*- coding: utf-8 -*-
"""
Module: Pre-Trade & Portfolio Risk Manager
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System
"""

import time
import math
from typing import List, Tuple

from src.core.types import PositionRecord, RiskConfig, SignalType, TradingMode


class RiskManager:
    """Evaluates pre-trade risk rules and continuous drawdown circuit breakers."""

    def __init__(self, config: RiskConfig):
        self.config = config
        self._last_entry_ts: float = 0.0

    def update_config(self, config: RiskConfig) -> None:
        self.config = config

    def record_entry(self) -> None:
        self._last_entry_ts = time.time()

    def check_drawdown_breach(
        self, balance: float, floating_pnl: float
    ) -> Tuple[bool, float]:
        """Return (is_breached, current_dd_pct)."""
        if balance <= 0 or floating_pnl >= 0:
            return False, 0.0
        dd_pct = (abs(floating_pnl) / balance) * 100.0
        return dd_pct >= self.config.max_drawdown_pct, round(dd_pct, 2)

    def can_open_trade(
        self,
        signal: str,
        confidence: float,
        is_news_blocked: bool,
        open_positions: List[PositionRecord],
        balance: float,
        floating_pnl: float,
        requested_lot: float,
        is_dca: bool = False,
        ignore_paused: bool = False,
    ) -> Tuple[bool, str]:
        """Validate whether a proposed AI trade passes all institutional risk guards."""
        if not math.isfinite(requested_lot) or requested_lot <= 0:
            return False, "Lot must be a finite positive number"
        if not math.isfinite(balance) or balance <= 0 or not math.isfinite(floating_pnl):
            return False, "Account snapshot is unavailable or invalid"
        if not ignore_paused and not self.config.enabled:
            return False, "Auto-Trading đang tạm dừng (hãy bật công tắc Autonomous AI Trading)"

        if self.config.respect_news_shield and is_news_blocked:
            return False, "Blocked by Macroeconomic News Shield"

        breached, dd_pct = self.check_drawdown_breach(balance, floating_pnl)
        if breached:
            return False, f"Drawdown Circuit Breaker triggered ({dd_pct:.2f}% >= {self.config.max_drawdown_pct:.1f}%)"

        if signal == SignalType.LONG.value:
            side = "BUY"
        elif signal == SignalType.SHORT.value:
            side = "SELL"
        else:
            return False, "AI signal is NEUTRAL"

        if self.config.trading_mode == TradingMode.BUY_ONLY and side != "BUY":
            return False, "Trading mode restricted to BUY_ONLY"
        if self.config.trading_mode == TradingMode.SELL_ONLY and side != "SELL":
            return False, "Trading mode restricted to SELL_ONLY"

        if not is_dca and confidence < self.config.min_confidence:
            return False, f"Confidence {confidence*100:.1f}% below threshold {self.config.min_confidence*100:.1f}%"

        if len(open_positions) >= self.config.max_open_positions:
            return False, f"Max open positions reached ({len(open_positions)}/{self.config.max_open_positions})"

        total_lots = sum(p.lot for p in open_positions)
        if total_lots + requested_lot > self.config.max_total_lots + 1e-6:
            return False, f"Max exposure reached ({total_lots:.2f} + {requested_lot:.2f} > {self.config.max_total_lots:.2f} lot)"

        elapsed = time.time() - self._last_entry_ts
        if not is_dca and elapsed < self.config.cooldown_seconds:
            remaining = int(self.config.cooldown_seconds - elapsed)
            return False, f"Entry cooldown active ({remaining}s remaining)"

        return True, "Approved by RiskManager"
