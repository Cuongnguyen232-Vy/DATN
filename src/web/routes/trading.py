# -*- coding: utf-8 -*-
"""XAU/USD AI Trading Console API Routes (Paper SQLite & Multi-MT5 Gateway Execution)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.web.deps import get_current_user, require_admin
from src.web.state import portal_state

router = APIRouter(
    prefix="/api/trading",
    tags=["trading"],
    dependencies=[Depends(get_current_user)],
)


class ToggleRequest(BaseModel):
    enabled: bool


class RiskConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    execution_mode: Optional[str] = None
    target_gateway_id: Optional[str] = None
    signal_strategy: Optional[str] = Field(None, pattern="^(supertrend_ai|supertrend_llm|ml_strict)$")
    signal_timeframe: Optional[str] = Field(None, pattern="^(M15|H1|H4)$")
    auto_flip_on_reverse: Optional[bool] = None
    use_llm_confirmation: Optional[bool] = None
    trading_mode: Optional[str] = None
    base_lot: Optional[float] = Field(None, ge=0.01, le=5.0)
    leverage: Optional[int] = Field(None, ge=10, le=2000)
    max_open_positions: Optional[int] = Field(None, ge=1, le=20)
    max_total_lots: Optional[float] = Field(None, ge=0.01, le=20.0)
    min_confidence: Optional[float] = Field(None, ge=0.30, le=0.99)
    take_profit_points: Optional[int] = Field(None, ge=0, le=20000)
    stop_loss_points: Optional[int] = Field(None, ge=0, le=20000)
    grid_step_points: Optional[int] = Field(None, ge=100, le=20000)
    enable_grid_dca: Optional[bool] = None
    max_drawdown_pct: Optional[float] = Field(None, ge=1.0, le=80.0)
    respect_news_shield: Optional[bool] = None
    cooldown_seconds: Optional[int] = Field(None, ge=0, le=3600)


class ManualOrderRequest(BaseModel):
    side: str = Field(..., pattern="^(BUY|SELL|buy|sell)$")
    lot: Optional[float] = Field(None, ge=0.01, le=5.0)
    comment: str = "Manual XAU Portal Order"
    gateway_id: Optional[str] = None


class ResetPaperRequest(BaseModel):
    initial_balance: float = Field(10000.0, ge=500.0, le=1000000.0)


@router.get("/status")
def trading_status() -> Dict[str, Any]:
    return portal_state.trader.get_status()


@router.post("/toggle", dependencies=[Depends(require_admin)])
def toggle_auto_trading(req: ToggleRequest) -> Dict[str, Any]:
    return portal_state.trader.set_enabled(req.enabled)


@router.post("/config", dependencies=[Depends(require_admin)])
def update_trading_config(req: RiskConfigUpdate) -> Dict[str, Any]:
    patch = {k: v for k, v in req.model_dump().items() if v is not None}
    try:
        return portal_state.trader.update_config(patch)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/step", dependencies=[Depends(require_admin)])
def run_ai_trading_step() -> Dict[str, Any]:
    """Trigger one immediate XAU/USD AI inference + strategy evaluation + execution cycle."""
    return portal_state.trader.step(force_execute=True)


@router.post("/manual-order", dependencies=[Depends(require_admin)])
def manual_order(req: ManualOrderRequest) -> Dict[str, Any]:
    try:
        pos = portal_state.trader.place_manual_order(
            req.side.upper(), req.lot, req.comment, gateway_id=req.gateway_id
        )
        return {"position": pos, "status": portal_state.trader.get_status()}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/close/{ticket}", dependencies=[Depends(require_admin)])
def close_single_position(ticket: int) -> Dict[str, Any]:
    rec = portal_state.trader.close_position(ticket)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Position #{ticket} not found")
    return {"closed": rec, "status": portal_state.trader.get_status()}


@router.post("/close-all", dependencies=[Depends(require_admin)])
def close_all_positions() -> Dict[str, Any]:
    closed = portal_state.trader.close_all("Portal Emergency Close All")
    return {"closed_count": len(closed), "closed": closed, "status": portal_state.trader.get_status()}


@router.post("/reset-paper", dependencies=[Depends(require_admin)])
def reset_paper(req: ResetPaperRequest) -> Dict[str, Any]:
    return portal_state.trader.reset_paper_account(req.initial_balance)


@router.post("/simulate-signal", dependencies=[Depends(require_admin)])
def simulate_supertrend_trade() -> Dict[str, Any]:
    """Execute an immediate XAU/USD trade aligned with the latest live SuperTrend + AI direction."""
    eng = portal_state.ai_engine
    pred = eng.predict(dispatch_ipc=False) or {}
    if not pred:
        raise HTTPException(status_code=409, detail='Chưa có dự báo hợp lệ để đặt lệnh.')
    st_dir = eng.last_supertrend.get("direction", "BULLISH")
    side = "BUY" if st_dir == "BULLISH" else "SELL"
    try:
        pos = portal_state.trader.place_manual_order(
            side=side,
            lot=portal_state.trader.risk_config.base_lot,
            comment=f"AI SuperTrend {st_dir} Signal",
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "side": side,
        "position": pos,
        "prediction": pred,
        "status": portal_state.trader.get_status(),
    }
