# -*- coding: utf-8 -*-
"""SQLite Settings & Alerts API Routes (Telegram Multi-Channel, News API Keys — Zero .env!)."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.bot.notifier import TelegramNotifier
from src.db.database import db
from src.web.deps import get_current_user, require_admin

router = APIRouter(
    prefix="/api/settings",
    tags=["settings"],
    dependencies=[Depends(get_current_user)],
)


class TelegramChannelUpsert(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=100)
    bot_token: str = ""
    chat_id: str = Field(..., min_length=1, max_length=80)
    notify_signals: bool = True
    notify_trades: bool = True
    notify_news: bool = True
    is_active: bool = True


class TelegramTestRequest(BaseModel):
    channel_id: Optional[str] = None
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None
    message: str = "Test kết nối từ <b>VQuant XAU/USD Portal</b> — cấu hình Telegram SQLite hoạt động!"


class NewsKeysRequest(BaseModel):
    finnhub_api_key: Optional[str] = None
    newsapi_api_key: Optional[str] = None
    clear_finnhub: bool = False
    clear_newsapi: bool = False


@router.get("/telegram")
def list_telegram_channels() -> Dict[str, Any]:
    return {"channels": db.list_telegram_channels(include_secrets=False)}


@router.post("/telegram", dependencies=[Depends(require_admin)])
def upsert_telegram_channel(req: TelegramChannelUpsert) -> Dict[str, Any]:
    try:
        ch = db.upsert_telegram_channel(req.model_dump())
        return {"ok": True, "channel": ch, "channels": db.list_telegram_channels(include_secrets=False)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/telegram/{channel_id}", dependencies=[Depends(require_admin)])
def delete_telegram_channel(channel_id: str) -> Dict[str, Any]:
    if not db.delete_telegram_channel(channel_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh Telegram.")
    return {"ok": True, "channels": db.list_telegram_channels(include_secrets=False)}


@router.post("/telegram/test", dependencies=[Depends(require_admin)])
def test_telegram_channel(req: TelegramTestRequest) -> Dict[str, Any]:
    token = (req.bot_token or "").strip()
    chat_id = (req.chat_id or "").strip()
    if req.channel_id and (not token or not chat_id):
        all_ch = db.list_telegram_channels(include_secrets=True)
        match = next((c for c in all_ch if c["id"] == req.channel_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="Không tìm thấy kênh Telegram.")
        token = token or match["bot_token"]
        chat_id = chat_id or match["chat_id"]
    return TelegramNotifier.send_direct(token, chat_id, req.message)


@router.get("/news-keys")
def get_news_keys() -> Dict[str, Any]:
    cfg = db.get_setting("news_api_keys", {}) or {}
    fk = str(cfg.get("finnhub_api_key", "")).strip()
    nk = str(cfg.get("newsapi_api_key", "")).strip()
    return {
        "has_finnhub": bool(fk),
        "finnhub_masked": db._mask(fk),
        "has_newsapi": bool(nk),
        "newsapi_masked": db._mask(nk),
    }


@router.post("/news-keys", dependencies=[Depends(require_admin)])
def save_news_keys(req: NewsKeysRequest) -> Dict[str, Any]:
    cfg = dict(db.get_setting("news_api_keys", {}) or {})
    if req.clear_finnhub:
        cfg["finnhub_api_key"] = ""
    elif req.finnhub_api_key:
        cfg["finnhub_api_key"] = req.finnhub_api_key.strip()

    if req.clear_newsapi:
        cfg["newsapi_api_key"] = ""
    elif req.newsapi_api_key:
        cfg["newsapi_api_key"] = req.newsapi_api_key.strip()

    db.set_setting("news_api_keys", cfg)
    return {"ok": True, **get_news_keys()}
