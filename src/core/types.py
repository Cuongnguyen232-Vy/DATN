# -*- coding: utf-8 -*-
"""Shared domain models, enums, and typed contracts across VQuant (XAU/USD Only)."""

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Dict, List, Optional


class SignalType(str, Enum):
    """Standardized trading direction emitted by AI Engine & IPC Bridge."""
    LONG = "LONG_POSITION_ON"
    SHORT = "SHORT_POSITION_ON"
    NEUTRAL = "NEUTRAL"

    @property
    def display_name(self) -> str:
        if self == SignalType.LONG:
            return "BUY_STRONG"
        if self == SignalType.SHORT:
            return "SELL_STRONG"
        return "NEUTRAL"


class TradingMode(str, Enum):
    """Allowed trade direction filter."""
    BOTH = "BOTH"
    BUY_ONLY = "BUY_ONLY"
    SELL_ONLY = "SELL_ONLY"


class ExecutionMode(str, Enum):
    """Execution backend mode for the AI Trader."""
    PAPER = "PAPER"             # Simulated SQLite XAU/USD broker with realistic accounting
    MT5_GATEWAY = "MT5_GATEWAY" # Live execution via one or multiple MT5 HTTP Gateways
    MT5_IPC = "MT5_IPC"         # Legacy local file IPC bridge to MT5 EA


@dataclass
class SentimentSnapshot:
    """Aggregated news sentiment snapshot from HFTNewsStreamer or NewsFilter."""
    composite_score: float = 0.0
    num_active_news: int = 0
    is_burst: bool = False
    is_news_blocked: bool = False
    news_block_reason: str = ""
    dominant_label: str = "neutral"
    polling_interval_ms: float = 15000.0
    latest_headlines: List[Dict[str, Any]] = field(default_factory=list)
    engine: str = "Financial_NLP"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AIInferenceResult:
    """Complete structured output from one AI inference cycle."""
    symbol: str
    timestamp: str
    candle_time: str
    price: float
    signal: str                  # LONG_POSITION_ON | SHORT_POSITION_ON | NEUTRAL
    display_signal: str          # BUY_STRONG | SELL_STRONG | NEUTRAL
    prev_signal: Optional[str]
    signal_changed: bool
    confidence: float
    prob_buy: float
    prob_sell: float
    prob_hold: float
    dl_prob_buy: float
    dl_prob_sell: float
    dl_prob_hold: float
    pattern_bias: float
    pattern_similarity: float
    pattern_matches: List[Dict[str, Any]]
    sentiment: float
    sentiment_label: str
    sentiment_engine: str
    is_blocked: bool
    news_msg: str
    rsi: float
    ema_spread_pct: float
    macd_diff: float
    atr_norm: float
    model_backend: str
    reason: str
    ipc_success: bool = False
    hft_data: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["sentiment_value"] = self.sentiment
        return data


@dataclass
class RiskConfig:
    """Risk management parameters for XAU/USD AI Trading (persisted in SQLite)."""
    enabled: bool = False
    execution_mode: ExecutionMode = ExecutionMode.PAPER
    target_gateway_id: str = "ALL_ACTIVE"  # "ALL_ACTIVE" or specific MT5 Gateway ID
    signal_strategy: str = "supertrend_ai" # "supertrend_ai" | "supertrend_llm" | "ml_strict"
    signal_timeframe: str = "M15"          # "M15" | "H1" | "H4"
    auto_flip_on_reverse: bool = True
    use_llm_confirmation: bool = False
    trading_mode: TradingMode = TradingMode.BOTH
    base_lot: float = 0.02
    leverage: int = 500
    max_open_positions: int = 6
    max_total_lots: float = 0.30
    min_confidence: float = 0.50
    take_profit_points: int = 800       # $8.00 move on XAUUSD (point=0.01)
    stop_loss_points: int = 1200        # $12.00 move on XAUUSD
    grid_step_points: int = 1000        # $10.00 DCA spacing
    enable_grid_dca: bool = False
    max_drawdown_pct: float = 20.0
    respect_news_shield: bool = True
    cooldown_seconds: int = 30

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["execution_mode"] = self.execution_mode.value
        d["trading_mode"] = self.trading_mode.value
        return d

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "RiskConfig":
        data = dict(payload)
        if "execution_mode" in data and isinstance(data["execution_mode"], str):
            try:
                data["execution_mode"] = ExecutionMode(data["execution_mode"].upper())
            except ValueError:
                data["execution_mode"] = ExecutionMode.PAPER
        if "trading_mode" in data and isinstance(data["trading_mode"], str):
            try:
                data["trading_mode"] = TradingMode(data["trading_mode"].upper())
            except ValueError:
                data["trading_mode"] = TradingMode.BOTH
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)


@dataclass
class PositionRecord:
    """Represents an active open XAU/USD position."""
    ticket: int
    symbol: str
    side: str          # BUY | SELL
    lot: float
    open_price: float
    open_time: str
    tp_price: Optional[float] = None
    sl_price: Optional[float] = None
    ai_confidence: float = 0.0
    comment: str = ""
    gateway_name: str = "Paper Broker"

    def calc_pnl(self, bid: float, ask: float) -> float:
        """XAUUSD standard contract: 1 lot = 100 oz -> $1 move = $100/lot."""
        if self.side == "BUY":
            return (bid - self.open_price) * 100.0 * self.lot
        return (self.open_price - ask) * 100.0 * self.lot

    def to_dict(self, bid: Optional[float] = None, ask: Optional[float] = None) -> Dict[str, Any]:
        d = asdict(self)
        if bid is not None and ask is not None:
            d["floating_pnl"] = round(self.calc_pnl(bid, ask), 2)
        return d


@dataclass
class ClosedTradeRecord:
    """Represents a closed historical XAU/USD trade."""
    ticket: int
    symbol: str
    type: str          # BUY | SELL
    lot: float
    open_price: float
    close_price: float
    open_time: str
    close_time: str
    pnl: float
    reason: str
    ai_confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestConfig:
    """Realistic Spot Gold (XAU/USD) Backtest Configuration (inspired by ZedTrade TradFi engine)."""
    strategy: str = "supertrend_ai"     # "supertrend" | "supertrend_ai" | "ema_baseline" | "ai_hybrid" | "ai_signal"
    timeframe: str = "M15"
    data_source: str = "local"          # "local" | "mt5:primary" | "mt5:<gateway_id>"
    initial_balance: float = 10000.0
    leverage: int = 500
    stop_out_level_pct: float = 50.0
    lot_mode: str = "FIXED_LOT"         # "FIXED_LOT" | "RISK_PCT" | "RISK_USD"
    fixed_lot: float = 0.05
    risk_pct: float = 1.0
    risk_usd: float = 100.0
    tp_points: int = 0                  # 0 = SuperTrend trailing-flip exit
    sl_points: int = 0                  # 0 = SuperTrend trailing-flip exit
    base_grid_points: int = 1200
    enable_atr_shield: bool = True
    atr_multiplier: float = 1.8
    spread_points: int = 18             # Realistic XAUUSD spread (~$0.18)
    slippage_points: int = 3
    commission_per_lot: float = 7.0     # Standard ECN round-trip commission ($7/lot)
    swap_long_usd: float = -12.0        # Overnight swap per lot for BUY XAUUSD
    swap_short_usd: float = 4.0         # Overnight swap per lot for SELL XAUUSD
    simulate_swap: bool = True
    session_filter: str = "ALL"         # "ALL" | "LONDON_NY" | "LONDON" | "NEW_YORK" | "ASIAN"
    move_sl_to_be: bool = False         # Move SL to breakeven once profit reaches +1R
    trailing_atr_mult: float = 0.0      # >0 enables ATR trailing stop
    dd_cutoff_percent: float = 25.0
    max_grid_orders: int = 3
    ai_min_prob: float = 0.42
    ai_min_margin: float = 0.08
    supertrend_period: int = 10
    supertrend_multiplier: float = 3.0
    max_bars: int = 1500                # 0 = full dataset
    flip_on_opposite_signal: bool = True
    use_intraday_hl: bool = True
    out_of_sample_only: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
