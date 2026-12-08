# -*- coding: utf-8 -*-
"""VQuant Quantitative Backtesting Suite."""

from src.backtest.metrics import calculate_metrics
from src.backtest.strategies import (
    BaseStrategy,
    EMABaselineStrategy,
    AISignalStrategy,
    AIHybridGridStrategy,
    create_strategy,
)
from src.backtest.engine import QuantBacktester
from src.backtest.report import generate_html_report

__all__ = [
    "calculate_metrics",
    "BaseStrategy",
    "EMABaselineStrategy",
    "AISignalStrategy",
    "AIHybridGridStrategy",
    "create_strategy",
    "QuantBacktester",
    "generate_html_report",
]
