# -*- coding: utf-8 -*-
"""
VQuant Telegram Notifier — Reads active channels directly from SQLite (zero .env needed!).
Supports multi-channel broadcast & direct Test Message verification from Web Portal.
"""

import html
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

from src.db.database import db


class TelegramNotifier:
    """Dispatches real-time XAU/USD alerts across all active Telegram channels in SQLite."""

    def __init__(self, token: Optional[str] = None, chat_id: Optional[str] = None):
        self._override_token = token
        self._override_chat_id = chat_id

    @staticmethod
    def send_direct(bot_token: str, chat_id: str, text: str, parse_mode: str = "HTML") -> Dict[str, Any]:
        if not bot_token or not chat_id:
            return {"ok": False, "message": "Thiếu Bot Token hoặc Chat ID."}
        url = f"https://api.telegram.org/bot{bot_token.strip()}/sendMessage"
        payload = {
            "chat_id": str(chat_id).strip(),
            "text": text,
            "parse_mode": parse_mode,
            "disable_web_page_preview": True,
        }
        try:
            resp = requests.post(url, json=payload, timeout=8)
            if resp.status_code == 200:
                return {"ok": True, "message": "Đã gửi tin nhắn Telegram thành công!"}
            return {"ok": False, "message": f"Telegram HTTP {resp.status_code}: {resp.text[:200]}"}
        except Exception as e:
            return {"ok": False, "message": f"Lỗi mạng gửi Telegram: {e}"}

    def _active_targets(self, category: Optional[str] = None) -> List[Dict[str, str]]:
        if self._override_token and self._override_chat_id:
            return [{"bot_token": self._override_token, "chat_id": self._override_chat_id}]
        channels = db.list_telegram_channels(include_secrets=True)
        out = []
        for ch in channels:
            if not ch.get("is_active"):
                continue
            if category == "signals" and not ch.get("notify_signals"):
                continue
            if category == "trades" and not ch.get("notify_trades"):
                continue
            if category == "news" and not ch.get("notify_news"):
                continue
            if ch.get("bot_token") and ch.get("chat_id"):
                out.append({"bot_token": ch["bot_token"], "chat_id": ch["chat_id"]})
        return out

    def send_message(self, text: str, parse_mode: str = "HTML", category: Optional[str] = None) -> bool:
        targets = self._active_targets(category=category)
        if not targets:
            return False
        any_ok = False
        for t in targets:
            res = self.send_direct(t["bot_token"], t["chat_id"], text, parse_mode=parse_mode)
            if res["ok"]:
                any_ok = True
        return any_ok

    def notify_economic_news(
        self, title: str, impact: str, time_str: str, score: float, label: str,
        actual: str = "", forecast: str = "", previous: str = "", proximity_text: str = "",
    ) -> bool:
        trend = "BULLISH GOLD" if score > 0.05 else ("BEARISH GOLD" if score < -0.05 else "NEUTRAL")
        msg = (
            f"<b>[VQUANT XAU/USD] MACRO NEWS ALERT</b>\n"
            f"Event: <code>{html.escape(title)}</code> ({impact})\n"
            f"Time: {time_str} {html.escape(proximity_text)}\n"
            f"Actual: <code>{actual or '--'}</code> | Forecast: <code>{forecast or '--'}</code> | Prev: <code>{previous or '--'}</code>\n"
            f"NLP Score: <code>{score:+.3f}</code> ({label.upper()} → <b>{trend}</b>)"
        )
        return self.send_message(msg, category="news")

    def notify_trading_signal(
        self, symbol: str, signal_str: str, confidence: float, sentiment_score: float,
        prob_buy: float, prob_sell: float, prob_hold: float, reason: str = "", price: Optional[float] = None,
    ) -> bool:
        price_str = f" @ <code>${price:.2f}</code>" if price is not None else ""
        msg = (
            f"<b>[VQUANT XAU/USD] AI SIGNAL: {html.escape(signal_str)}</b>{price_str}\n"
            f"Confidence: <code>{confidence*100:.1f}%</code> | Sentiment: <code>{sentiment_score:+.3f}</code>\n"
            f"BUY: <code>{prob_buy*100:.1f}%</code> | SELL: <code>{prob_sell*100:.1f}%</code> | HOLD: <code>{prob_hold*100:.1f}%</code>\n"
            f"Reason: {html.escape(reason)}\n"
            f"<i>{datetime.now().strftime('%H:%M:%S - %d/%m/%Y')}</i>"
        )
        return self.send_message(msg, category="signals")

    def notify_trade_execution(self, side: str, lot: float, price: float, target: str, note: str = "") -> bool:
        msg = (
            f"<b>[VQUANT XAU/USD] ORDER EXECUTED</b>\n"
            f"Action: <b>{side}</b> <code>{lot:.2f} lot</code> @ <code>${price:.2f}</code>\n"
            f"Target: <code>{html.escape(target)}</code>\n"
            f"Note: {html.escape(note)}"
        )
        return self.send_message(msg, category="trades")

    def notify_burst_alert(self, active_count: int, composite_score: float, news_blocked: bool) -> bool:
        msg = (
            f"<b>[VQUANT XAU/USD] NEWS BURST MODE</b>\n"
            f"Active items: <code>{active_count}</code> | Composite: <code>{composite_score:+.3f}</code>\n"
            f"Shield Active: <b>{'YES' if news_blocked else 'NO'}</b>"
        )
        return self.send_message(msg, category="news")

    def notify_heartbeat(self, uptime_str: str, active_news: int, last_signal: str, sentiment: float) -> bool:
        msg = (
            f"<b>[VQUANT XAU/USD] HEARTBEAT</b>\n"
            f"Uptime: {uptime_str} | Signal: <code>{last_signal}</code> | Sentiment: <code>{sentiment:+.3f}</code>"
        )
        return self.send_message(msg)
