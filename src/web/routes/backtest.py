# -*- coding: utf-8 -*-
"""Realistic XAU/USD Backtest Lab & Tear-Sheet API Routes."""

import os
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.backtest.engine import QuantBacktester
from src.backtest.report import generate_html_report
from src.config import DATA_DIR
from src.core.types import BacktestConfig
from src.web.deps import get_current_user, require_admin
from src.web.state import portal_state

router = APIRouter(
    prefix="/api",
    tags=["backtest"],
    dependencies=[Depends(get_current_user)],
)


class BacktestRunRequest(BaseModel):
    strategy: str = Field(
        "supertrend_ai",
        pattern="^(supertrend|supertrend_ai|ema_baseline|ai_signal|ai_hybrid)$",
    )
    timeframe: str = Field("M15", pattern="^(M15|H1|H4)$")
    data_source: str = Field("local", max_length=80)
    initial_balance: float = Field(10000.0, ge=500.0, le=1000000.0)
    leverage: int = Field(500, ge=10, le=2000)
    stop_out_level_pct: float = Field(50.0, ge=0.0, le=90.0)
    lot_mode: str = Field("FIXED_LOT", pattern="^(FIXED_LOT|RISK_PCT|RISK_USD)$")
    fixed_lot: float = Field(0.05, ge=0.01, le=5.0)
    risk_pct: float = Field(1.0, ge=0.1, le=10.0)
    risk_usd: float = Field(100.0, ge=10.0, le=50000.0)
    tp_points: int = Field(0, ge=0, le=20000)
    sl_points: int = Field(0, ge=0, le=20000)
    base_grid_points: int = Field(1200, ge=200, le=10000)
    spread_points: int = Field(18, ge=0, le=200)
    slippage_points: int = Field(3, ge=0, le=100)
    commission_per_lot: float = Field(7.0, ge=0.0, le=50.0)
    swap_long_usd: float = Field(-12.0, ge=-100.0, le=50.0)
    swap_short_usd: float = Field(4.0, ge=-100.0, le=50.0)
    simulate_swap: bool = True
    session_filter: str = Field("ALL", pattern="^(ALL|LONDON_NY|LONDON|NEW_YORK|ASIAN)$")
    move_sl_to_be: bool = False
    trailing_atr_mult: float = Field(0.0, ge=0.0, le=8.0)
    supertrend_period: int = Field(10, ge=5, le=30)
    supertrend_multiplier: float = Field(3.0, ge=1.0, le=6.0)
    max_bars: int = Field(1500, ge=0, le=15000)
    enable_atr_shield: bool = True
    atr_multiplier: float = Field(1.8, ge=1.0, le=5.0)
    dd_cutoff_percent: float = Field(25.0, ge=5.0, le=80.0)
    out_of_sample_only: bool = False
    use_intraday_hl: bool = True


def _downsample_curve(curve: List[Dict[str, Any]], max_pts: int = 420) -> List[Dict[str, Any]]:
    if len(curve) <= max_pts:
        return curve
    step = max(1, len(curve) // max_pts)
    sampled = curve[::step]
    if sampled[-1] != curve[-1]:
        sampled.append(curve[-1])
    return sampled


@router.post("/backtest/run", dependencies=[Depends(require_admin)])
def run_backtest_api(req: BacktestRunRequest) -> Dict[str, Any]:
    cfg = BacktestConfig(**req.model_dump())
    bt = QuantBacktester(config=cfg)
    res = bt.run(ai_engine=portal_state.ai_engine)
    generate_html_report(res, "backtest_report_XAUUSD.html")

    payload = {
        "strategy": res["strategy"],
        "strategy_display": res["strategy_display"],
        "config": res["config"],
        "metrics": res["metrics"],
        "monthly_stats": res.get("monthly_stats", []),
        "total_signals": res["total_signals"],
        "equity_curve": _downsample_curve(res["equity_curve"], 420),
        "chart_candles": res["chart_candles"],
        "supertrend_line": res["supertrend_line"],
        "trade_markers": res["trade_markers"],
        "recent_trades": res["trades"][-150:][::-1],
        "report_url": "/api/report",
    }
    portal_state.latest_backtest = payload
    return payload


@router.post("/backtest/compare", dependencies=[Depends(require_admin)])
def compare_backtests_api(req: BacktestRunRequest) -> Dict[str, Any]:
    """Run head-to-head A/B/C comparison: SuperTrend vs SuperTrend+AI vs EMA Baseline."""
    cfg = BacktestConfig(**req.model_dump())
    comp = QuantBacktester.run_comparison(cfg, ai_engine=portal_state.ai_engine)
    primary = comp["strategies"]["supertrend_ai"]
    generate_html_report(primary, "backtest_report_XAUUSD.html", comparison_results=comp)

    compact_strategies = {}
    for k, v in comp["strategies"].items():
        compact_strategies[k] = {
            "strategy": v["strategy"],
            "strategy_display": v["strategy_display"],
            "metrics": v["metrics"],
            "monthly_stats": v.get("monthly_stats", []),
            "trades_count": v["trades_count"],
            "total_signals": v["total_signals"],
            "equity_curve": _downsample_curve(v["equity_curve"], 360),
            "chart_candles": v["chart_candles"],
            "supertrend_line": v["supertrend_line"],
            "trade_markers": v["trade_markers"],
            "recent_trades": v["trades"][-120:][::-1],
        }

    payload = {
        "timeframe": comp["timeframe"],
        "data_source_used": comp.get("data_source_used", ""),
        "out_of_sample_only": comp["out_of_sample_only"],
        "strategies": compact_strategies,
        "primary_strategy": "supertrend_ai",
        "report_url": "/api/report",
    }
    portal_state.latest_comparison = payload
    return payload


@router.get("/backtest/latest")
def get_latest_backtest() -> Dict[str, Any]:
    return {
        "latest_run": portal_state.latest_backtest,
        "latest_comparison": portal_state.latest_comparison,
    }


@router.get("/report")
def get_report():
    report_path = os.path.join(DATA_DIR, "backtest_report_XAUUSD.html")
    if os.path.exists(report_path):
        return FileResponse(report_path)
    cfg = BacktestConfig(strategy="supertrend_ai", timeframe="M15")
    bt = QuantBacktester(config=cfg)
    res = bt.run(ai_engine=portal_state.ai_engine)
    path = generate_html_report(res, "backtest_report_XAUUSD.html")
    return FileResponse(path)
