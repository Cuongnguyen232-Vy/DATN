"""Validate quotes before using them for live risk checks or orders."""
import math
from datetime import datetime, timezone, timedelta
from typing import Any, Dict


def validate_quote(quote: Dict[str, Any], live: bool = False, max_age_seconds: int = 120) -> None:
    bid, ask = float(quote.get('bid', 0)), float(quote.get('ask', 0))
    if not math.isfinite(bid) or not math.isfinite(ask) or bid <= 0 or ask < bid:
        raise ValueError('Giá bid/ask không hợp lệ; không thực hiện giao dịch.')
    if not live:
        return
    if quote.get('source') in (None, '', 'OFFLINE_CACHE', 'UNAVAILABLE'):
        raise ValueError('Giao dịch MT5 yêu cầu giá trực tiếp, không sử dụng CSV dự phòng.')
    try:
        stamp = datetime.fromisoformat(str(quote['time']).replace('Z', '+00:00'))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - stamp).total_seconds()
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError('Không xác minh được thời gian giá MT5.') from exc
    if age < -30 or age > max_age_seconds:
        raise ValueError('Giá MT5 đã quá hạn hoặc đồng hồ không đồng bộ; dừng giao dịch.')


def validate_candle_time(stamp, timeframe: str) -> None:
    """A live decision must use a recently closed candle, never a stale CSV bar."""
    minutes = {'M15': 15, 'H1': 60, 'H4': 240}[timeframe]
    try:
        opened = datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
        if opened.tzinfo is None:
            opened = opened.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - (opened + timedelta(minutes=minutes))).total_seconds()
    except (ValueError, TypeError) as exc:
        raise ValueError('Không xác minh được thời gian nến dùng cho giao dịch.') from exc
    if age < -30 or age > minutes * 60 + 120:
        raise ValueError('Nến phân tích chưa đóng hoặc đã quá hạn; dừng mở lệnh MT5.')
