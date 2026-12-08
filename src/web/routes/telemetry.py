# -*- coding: utf-8 -*-
"""XAU/USD Telemetry, Market Candles (SuperTrend/EMA/Markers), HFT Sentiment & Audit Log Routes."""

from datetime import datetime
from typing import Any, Dict

import pandas as pd
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from src.data.features import FeatureEngine
from src.db.database import db
from src.engine.ipc_bridge import IPCBridge
from src.web.deps import get_current_user
from src.web.state import portal_state

router = APIRouter(prefix="/api", tags=["telemetry"])


class HeadlineAnalyzeRequest(BaseModel):
    headline: str
    inject: bool = False
    impact: str = "High"


@router.get("/health")
def health_check() -> Dict[str, Any]:
    """Public liveness & health check endpoint."""
    eng = portal_state.ai_engine
    active_p = eng.llm_analyst.active_provider
    gws = db.list_mt5_gateways(include_secrets=False)
    return {
        "status": "online",
        "symbol": "XAUUSD",
        "author": "Nguyễn Mạnh Cường (B22DCCN099)",
        "mt5_gateways_count": len(gws),
        "mt5_active_count": sum(1 for g in gws if g["is_active"]),
        "model_loaded": eng.model is not None,
        "model_backend": eng.model_backend,
        "ai_provider": active_p.name if active_p else "Local Quant",
        "ai_model": active_p.active_model if active_p else "vquant-supertrend-ml",
        "hft_streamer_running": bool(eng.hft_streamer and eng.hft_streamer.running),
        "auto_trade_enabled": portal_state.trader.risk_config.enabled,
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/telemetry", dependencies=[Depends(get_current_user)])
def get_telemetry() -> Dict[str, Any]:
    """Return real-time XAU/USD telemetry including MT5 Gateway status, SuperTrend & AI Provider."""
    eng = portal_state.ai_engine
    quote = eng.fetcher.get_latest_quote()
    pred = eng.last_result.to_dict() if eng.last_result else (eng.predict(dispatch_ipc=False) or {})
    trader_status = portal_state.trader.get_status()

    if eng.llm_analyst.last_analysis is None:
        try:
            eng.run_llm_analysis()
        except Exception:
            pass

    hft_agg = (
        eng.hft_streamer.get_aggregated_sentiment()
        if (eng.hft_streamer and eng.hft_streamer.running)
        else {
            "composite_score": 0.0,
            "num_active_news": 0,
            "is_burst": False,
            "is_news_blocked": False,
            "news_block_reason": "",
            "dominant_label": "neutral",
            "latest_headlines": [],
            "polling_interval_ms": 15000.0,
        }
    )

    active_p = eng.llm_analyst.active_provider
    gws = db.list_mt5_gateways(include_secrets=False)
    primary_gw = next((g for g in gws if g["is_primary"]), gws[0] if gws else None)
    quote_src = quote.get("source", "OFFLINE_CACHE")

    return {
        "symbol": "XAUUSD",
        "price": quote["bid"],
        "ask": quote["ask"],
        "spread_points": quote["spread_points"],
        "last_candle_time": quote["time"],
        "quote_source": quote_src,
        "mt5_status": quote_src if str(quote_src).startswith("MT5") else ("MT5_NATIVE" if eng.fetcher.connected_mt5 else "OFFLINE_CACHE"),
        "primary_gateway": primary_gw,
        "mt5_gateways_count": len(gws),
        "supertrend": eng.last_supertrend,
        "ai_provider": active_p.to_public_dict() if active_p else {
            "id": None,
            "name": "Local Quant",
            "api_format": "local",
            "active_model": "vquant-supertrend-ml",
            "has_api_key": False,
        },
        "llm_analysis": eng.llm_analyst.last_analysis,
        "ai_prediction": {
            "signal": pred.get("display_signal", "NEUTRAL"),
            "ipc_signal": pred.get("signal", "NEUTRAL"),
            "confidence_pct": round(float(pred.get("confidence", 0.0)) * 100.0, 1),
            "prob_buy_pct": round(float(pred.get("prob_buy", 0.0)) * 100.0, 1),
            "prob_sell_pct": round(float(pred.get("prob_sell", 0.0)) * 100.0, 1),
            "prob_hold_pct": round(float(pred.get("prob_hold", 0.0)) * 100.0, 1),
            "dl_buy_pct": round(float(pred.get("dl_prob_buy", 0.0)) * 100.0, 1),
            "dl_sell_pct": round(float(pred.get("dl_prob_sell", 0.0)) * 100.0, 1),
            "pattern_bias": pred.get("pattern_bias", 0.0),
            "pattern_similarity_pct": round(float(pred.get("pattern_similarity", 0.0)) * 100.0, 1),
            "pattern_matches": pred.get("pattern_matches", []),
            "rsi": pred.get("rsi", 50.0),
            "ema_spread_pct": pred.get("ema_spread_pct", 0.0),
            "macd_diff": pred.get("macd_diff", 0.0),
            "atr_norm": pred.get("atr_norm", 0.0),
            "candle_time": pred.get("candle_time", ""),
            "timestamp": pred.get("timestamp", ""),
            "reason": pred.get("reason", ""),
            "model_architecture": eng.model_backend,
        },
        "nlp_sentiment": hft_agg,
        "account_summary": trader_status["account"],
        "risk_config": trader_status["config"],
    }


@router.get("/candles", dependencies=[Depends(get_current_user)])
def get_candles(
    timeframe: str = Query("M15", pattern="^(H4|H1|M15)$"),
    limit: int = Query(220, ge=40, le=500),
    st_period: int = Query(10, ge=5, le=30),
    st_mult: float = Query(2.5, ge=1.0, le=6.0),
) -> Dict[str, Any]:
    """Return XAU/USD OHLCV + Volume + SuperTrend + EMA20/50 + BUY/SELL Flip Markers."""
    fetch_n = limit + 60
    df = portal_state.ai_engine.fetcher.fetch_data(timeframe, fetch_n, closed_only=False)
    if df is None or df.empty:
        return {"symbol": "XAUUSD", "timeframe": timeframe, "candles": [], "volume": [], "supertrend": [], "ema20": [], "ema50": [], "markers": []}

    df = FeatureEngine.compute_supertrend(df, period=st_period, multiplier=st_mult)
    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df_vis = df.tail(limit).reset_index(drop=True)

    candles, volumes, supertrend, ema20, ema50, markers = [], [], [], [], [], []
    seen_ts = set()
    for _, row in df_vis.iterrows():
        ts = int(pd.Timestamp(row["time"]).timestamp())
        if ts in seen_ts:
            continue
        seen_ts.add(ts)
        o = round(float(row["open"]), 2)
        h = round(float(row["high"]), 2)
        l = round(float(row["low"]), 2)
        c = round(float(row["close"]), 2)
        v = float(row.get("tick_volume", 0.0))

        candles.append({"time": ts, "open": o, "high": h, "low": l, "close": c})
        volumes.append({
            "time": ts,
            "value": v,
            "color": "rgba(38, 166, 154, 0.35)" if c >= o else "rgba(239, 83, 80, 0.35)",
        })
        if pd.notna(row.get("supertrend")):
            supertrend.append({
                "time": ts,
                "value": round(float(row["supertrend"]), 2),
                "color": "#22C55E" if int(row.get("st_direction", 1)) == 1 else "#EF4444",
            })
        if pd.notna(row.get("ema20")):
            ema20.append({"time": ts, "value": round(float(row["ema20"]), 2)})
        if pd.notna(row.get("ema50")):
            ema50.append({"time": ts, "value": round(float(row["ema50"]), 2)})

        sig = row.get("st_signal")
        if sig == "BUY":
            markers.append({
                "time": ts,
                "position": "belowBar",
                "color": "#22C55E",
                "shape": "arrowUp",
                "text": f"BUY {c:.1f}",
            })
        elif sig == "SELL":
            markers.append({
                "time": ts,
                "position": "aboveBar",
                "color": "#EF4444",
                "shape": "arrowDown",
                "text": f"SELL {c:.1f}",
            })

    first_c = candles[0]["close"] if candles else 0.0
    last_c = candles[-1]["close"] if candles else 0.0
    period_high = max((x["high"] for x in candles), default=0.0)
    period_low = min((x["low"] for x in candles), default=0.0)
    change_pct = ((last_c - first_c) / first_c * 100.0) if first_c > 0 else 0.0

    return {
        "symbol": "XAUUSD",
        "timeframe": timeframe,
        "candles": candles,
        "volume": volumes,
        "supertrend": supertrend,
        "ema20": ema20,
        "ema50": ema50,
        "markers": markers,
        "summary": {
            "change_pct": round(change_pct, 2),
            "period_high": period_high,
            "period_low": period_low,
            "signal_count": len(markers),
            "last_st_direction": "BULLISH" if (len(df_vis) > 0 and int(df_vis.iloc[-1]["st_direction"]) == 1) else "BEARISH",
        },
    }


@router.get("/hft-sentiment", dependencies=[Depends(get_current_user)])
def get_hft_sentiment() -> Dict[str, Any]:
    streamer = portal_state.ai_engine.hft_streamer
    if not streamer:
        return {
            "composite_score": 0.0,
            "num_active_news": 0,
            "is_burst": False,
            "is_pre_news": False,
            "is_news_blocked": False,
            "news_block_reason": "",
            "dominant_label": "neutral",
            "polling_interval_ms": 15000.0,
            "latest_headlines": [],
            "calendar_events": [],
            "streamer_stats": {},
        }
    agg = streamer.get_aggregated_sentiment()
    agg["calendar_events"] = streamer.get_upcoming_calendar(limit=12)
    agg["streamer_stats"] = streamer.get_stats()
    return agg


@router.post("/nlp/analyze", dependencies=[Depends(get_current_user)])
def analyze_custom_headline(req: HeadlineAnalyzeRequest) -> Dict[str, Any]:
    from datetime import datetime
    from src.bot.notifier import TelegramNotifier

    eng = portal_state.ai_engine
    res = eng.nlp_analyzer.analyze_headline(req.headline)
    if req.inject and eng.hft_streamer:
        injected = eng.hft_streamer.inject_headline(req.headline, impact=req.impact, source="Portal_Manual")
        res["injected"] = injected
    try:
        sent_ok = TelegramNotifier().notify_economic_news(
            title=req.headline,
            impact=req.impact or "High",
            time_str=datetime.now().strftime("%H:%M - %d/%m/%Y"),
            score=float(res.get("sentiment_value", 0.0)),
            label=str(res.get("label", "neutral")),
            proximity_text="(NLP LIVE SCORE)",
        )
        res["telegram_sent"] = sent_ok
    except Exception:
        res["telegram_sent"] = False
    return res


@router.get("/audit-log", dependencies=[Depends(get_current_user)])
def get_audit_log(limit: int = Query(30, ge=1, le=100)) -> Dict[str, Any]:
    return {"items": IPCBridge.read_audit_history(limit=limit)}
