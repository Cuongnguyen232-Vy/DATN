# -*- coding: utf-8 -*-
"""
Multi-MT5 Gateway & Built-in Internal Local MT5 API Routes (SQLite-backed).
Supports BOTH:
- `LOCAL_MT5`: Built-in internal Python -> MetaTrader 5 terminal connection (no external bridge needed)
- `HTTP_BRIDGE`: Remote XauApi.WebApi HTTP Gateway (e.g., http://103.67.196.219:5080)
"""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from src.db.database import db
from src.mt5.manager import mt5_manager
from src.web.state import portal_state
from src.web.deps import get_current_user, require_admin

router = APIRouter(
    prefix="/api/mt5",
    tags=["mt5-gateways"],
    dependencies=[Depends(get_current_user)],
)


class MT5GatewayUpsertRequest(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=100)
    gateway_type: str = Field("LOCAL_MT5", pattern="^(LOCAL_MT5|HTTP_BRIDGE)$")
    base_url: str = Field("", max_length=300)
    terminal_path: str = Field(r"C:\Program Files\MetaTrader 5\terminal64.exe", max_length=300)
    mt5_server: str = Field("", max_length=120)
    auth_mode: str = Field("ACCOUNT", pattern="^(ACCOUNT|API_KEY|LOCAL)$")
    username: str = ""
    password: Optional[str] = None
    clear_password: bool = False
    api_key: Optional[str] = None
    clear_api_key: bool = False
    default_symbol: str = "XAUUSD"
    is_active: bool = True
    is_primary: bool = False


class LocalMarketOrderRequest(BaseModel):
    symbol: str = "XAUUSD"
    side: str = Field(..., pattern="^(BUY|SELL|buy|sell)$")
    volume: float = Field(0.02, ge=0.01, le=5.0)
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    comment: str = "VQuant Internal Local MT5"


# ======================================================================
# Multi-MT5 Gateway Registry CRUD (LOCAL_MT5 + HTTP_BRIDGE)
# ======================================================================
@router.get("/gateways")
def list_gateways() -> Dict[str, Any]:
    gws = db.list_mt5_gateways(include_secrets=False)
    return {
        "gateways": gws,
        "active_count": sum(1 for g in gws if g["is_active"]),
        "primary_id": next((g["id"] for g in gws if g["is_primary"]), None),
    }


@router.post("/gateways", dependencies=[Depends(require_admin)])
def upsert_gateway(req: MT5GatewayUpsertRequest) -> Dict[str, Any]:
    try:
        saved = db.upsert_mt5_gateway(req.model_dump())
        mt5_manager.invalidate_client(saved["id"])
        return {
            "ok": True,
            "gateway": saved,
            "gateways": db.list_mt5_gateways(include_secrets=False),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/gateways/{gw_id}", dependencies=[Depends(require_admin)])
def delete_gateway(gw_id: str) -> Dict[str, Any]:
    deleted = db.delete_mt5_gateway(gw_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Không tìm thấy MT5 Gateway.")
    mt5_manager.invalidate_client(gw_id)
    return {"ok": True, "gateways": db.list_mt5_gateways(include_secrets=False)}


@router.post("/gateways/{gw_id}/primary", dependencies=[Depends(require_admin)])
def set_primary_gateway(gw_id: str) -> Dict[str, Any]:
    if not db.set_primary_mt5_gateway(gw_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy MT5 Gateway.")
    mt5_manager.invalidate_client()
    return {"ok": True, "gateways": db.list_mt5_gateways(include_secrets=False)}


@router.post("/gateways/{gw_id}/test", dependencies=[Depends(require_admin)])
def test_gateway(gw_id: str) -> Dict[str, Any]:
    res = mt5_manager.test_gateway(gw_id)
    return {
        "result": res,
        "gateways": db.list_mt5_gateways(include_secrets=False),
    }


@router.post("/gateways/{gw_id}/reconnect", dependencies=[Depends(require_admin)])
def reconnect_gateway(gw_id: str) -> Dict[str, Any]:
    cli = mt5_manager.get_client(gw_id)
    if not cli:
        raise HTTPException(status_code=404, detail="Không tìm thấy MT5 Gateway.")
    try:
        data = cli.reconnect_bridge()
        test_res = mt5_manager.test_gateway(gw_id)
        return {
            "ok": True,
            "reconnect": data,
            "test": test_res,
            "gateways": db.list_mt5_gateways(include_secrets=False),
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/gateways/{gw_id}/accounts")
def list_gateway_accounts(gw_id: str) -> Dict[str, Any]:
    cli = mt5_manager.get_client(gw_id)
    if not cli:
        raise HTTPException(status_code=404, detail="Không tìm thấy MT5 Gateway.")
    try:
        return {"ok": True, "accounts": cli.list_accounts()}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/gateways/{gw_id}/accounts/{account_id}/activate", dependencies=[Depends(require_admin)])
def activate_gateway_account(gw_id: str, account_id: str) -> Dict[str, Any]:
    cli = mt5_manager.get_client(gw_id)
    if not cli:
        raise HTTPException(status_code=404, detail="Không tìm thấy MT5 Gateway.")
    try:
        data = cli.activate_account(account_id)
        mt5_manager.test_gateway(gw_id)
        return {"ok": True, "data": data, "gateways": db.list_mt5_gateways(include_secrets=False)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/gateways/{gw_id}/positions")
def get_gateway_positions(gw_id: str) -> Dict[str, Any]:
    row = db.get_mt5_gateway(gw_id, include_secrets=False)
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy MT5 Gateway.")
    return {
        "gateway_id": gw_id,
        "name": row["name"],
        "gateway_type": row.get("gateway_type", "HTTP_BRIDGE"),
        "positions": mt5_manager.get_gateway_positions(gw_id),
    }


# ======================================================================
# Built-in Internal Local MT5 REST API (/api/mt5/local/*)
# ======================================================================
@router.get("/local/health")
def local_mt5_health() -> Dict[str, Any]:
    cli = mt5_manager.get_local_client()
    return {"ok": True, "data": cli.get_health()}


@router.get("/local/account")
def local_mt5_account() -> Dict[str, Any]:
    cli = mt5_manager.get_local_client()
    try:
        return {"ok": True, "data": cli.get_account()}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/local/tick")
def local_mt5_tick(symbol: str = Query("XAUUSD")) -> Dict[str, Any]:
    cli = mt5_manager.get_local_client()
    try:
        return {"ok": True, "data": cli.get_tick(symbol)}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/local/candles")
def local_mt5_candles(
    symbol: str = Query("XAUUSD"),
    timeframe: str = Query("M15"),
    count: int = Query(200, ge=10, le=2000),
) -> Dict[str, Any]:
    cli = mt5_manager.get_local_client()
    try:
        df = cli.get_candles(symbol, timeframe=timeframe, count=count)
        rows = df.assign(time=df["time"].astype(str)).to_dict(orient="records") if not df.empty else []
        return {"ok": True, "symbol": symbol, "timeframe": timeframe, "count": len(rows), "candles": rows}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/local/positions")
def local_mt5_positions(symbol: Optional[str] = Query(default="XAUUSD")) -> Dict[str, Any]:
    cli = mt5_manager.get_local_client()
    try:
        return {"ok": True, "data": cli.get_positions(symbol)}
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.post("/local/orders/market", dependencies=[Depends(require_admin)])
def local_mt5_market_order(req: LocalMarketOrderRequest) -> Dict[str, Any]:
    try:
        if req.symbol.upper() not in ('XAUUSD', 'XAUUSDM', 'GOLD'):
            raise ValueError('Endpoint này chỉ hỗ trợ XAU/USD.')
        if req.stop_loss is not None or req.take_profit is not None:
            raise ValueError('Thiết lập TP/SL trong Risk Config trước khi đặt lệnh có kiểm soát rủi ro.')
        locals_ = [g for g in mt5_manager.db.list_mt5_gateways(include_secrets=False)
                   if g.get('gateway_type') == 'LOCAL_MT5' and g.get('is_active')]
        if len(locals_) != 1:
            raise ValueError('Chọn một cổng LOCAL_MT5 đang hoạt động.')
        res = portal_state.trader.place_manual_order(req.side, req.volume, req.comment, locals_[0]['id'])
        return {"ok": True, "data": res}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/local/positions/close-all", dependencies=[Depends(require_admin)])
def local_mt5_close_all(symbol: Optional[str] = Query(default="XAUUSD")) -> Dict[str, Any]:
    cli = mt5_manager.get_local_client()
    try:
        return {"ok": True, "data": cli.close_all_positions(symbol)}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
