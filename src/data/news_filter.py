# -*- coding: utf-8 -*-
"""
Module: Economic Calendar News Filter & Circuit Breaker
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System
"""

import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple

import requests

from src.core.logger import get_logger

logger = get_logger("data.news_filter")


class NewsFilter:
    """Macroeconomic event circuit breaker monitoring ForexFactory USD High-Impact events."""

    def __init__(
        self,
        currency: str = "USD",
        impact_levels: List[str] = None,
        before_mins: int = 30,
        after_mins: int = 30,
    ):
        self.currency = currency
        self.impact_levels = impact_levels or ["High"]
        self.before_mins = before_mins
        self.after_mins = after_mins
        self.news_url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

        self._cached_events: List[Dict[str, Any]] = []
        self._cache_timestamp = 0.0
        self._CACHE_TTL = 180.0

    def fetch_news(self) -> List[Dict[str, Any]]:
        now = time.time()
        if self._cached_events and (now - self._cache_timestamp) < self._CACHE_TTL:
            return self._cached_events
        try:
            response = requests.get(self.news_url, timeout=8)
            if response.status_code == 200:
                self._cached_events = response.json()
                self._cache_timestamp = now
                return self._cached_events
        except Exception as e:
            logger.debug("ForexFactory fetch error: %s", e)
        return self._cached_events

    def check_news_block(self) -> Tuple[bool, str]:
        """Return (is_blocked, reason) if within [-after_mins, +before_mins] of a High-Impact event."""
        news_data = self.fetch_news()
        if not news_data:
            return False, "Calendar feed unavailable"

        now_local = datetime.now().astimezone()
        upcoming: List[str] = []

        for item in news_data:
            if item.get("country") != self.currency or item.get("impact") not in self.impact_levels:
                continue
            date_str = item.get("date")
            if not date_str:
                continue
            try:
                event_time = datetime.fromisoformat(date_str).astimezone()
                time_diff = (event_time - now_local).total_seconds() / 60.0
                if -self.after_mins <= time_diff <= self.before_mins:
                    return True, f"High-Impact USD Event: {item.get('title')} at {event_time.strftime('%H:%M')}"
                if 0 < time_diff <= 120:
                    upcoming.append(f"{item.get('title')} ({int(time_diff)}m)")
            except Exception:
                continue

        if upcoming:
            return False, "Upcoming: " + ", ".join(upcoming[:3])
        return False, "Market calm"

    def get_upcoming_events(self, hours_ahead: int = 24) -> List[Dict[str, Any]]:
        news_data = self.fetch_news()
        if not news_data:
            return []
        now_local = datetime.now().astimezone()
        cutoff = now_local + timedelta(hours=hours_ahead)
        events: List[Dict[str, Any]] = []
        for item in news_data:
            if item.get("country") != self.currency:
                continue
            date_str = item.get("date")
            if not date_str:
                continue
            try:
                event_time = datetime.fromisoformat(date_str).astimezone()
                if now_local <= event_time <= cutoff:
                    events.append({
                        "title": item.get("title", ""),
                        "time": event_time.strftime("%Y-%m-%d %H:%M"),
                        "impact": item.get("impact", ""),
                        "forecast": item.get("forecast", ""),
                        "previous": item.get("previous", ""),
                        "minutes_until": int((event_time - now_local).total_seconds() / 60),
                    })
            except Exception:
                continue
        return sorted(events, key=lambda x: x.get("minutes_until", 9999))
