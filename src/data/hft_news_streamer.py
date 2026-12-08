# -*- coding: utf-8 -*-
"""
Module: HFT News Streamer — Real-time Multi-Source Sentiment Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Fixes applied:
- Imports FINNHUB_API_KEY & NEWSAPI_API_KEY from src.config (respects .env).
- Preserves genuine event_ts (no longer overwrites weekly events with `now`),
  eliminating false startup Burst Mode and stale/future event pollution.
- Uses FinBERT_Analyzer.evaluate_macro_surprise() for Actual-vs-Forecast releases.
- Properly tracks High-impact news block & pre-news proximity (30-60m before event).
"""

import hashlib
import math
import threading
import time
from collections import deque
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests
except ImportError:
    requests = None  # type: ignore

from src.core.logger import get_logger
from src.db.database import db

logger = get_logger("data.hft_news_streamer")


def _get_news_keys() -> Tuple[str, str]:
    """Read Finnhub & NewsAPI keys dynamically from SQLite (zero .env required)."""
    cfg = db.get_setting("news_api_keys", {}) or {}
    return str(cfg.get("finnhub_api_key", "")).strip(), str(cfg.get("newsapi_api_key", "")).strip()

POLL_INTERVAL_NORMAL = 15.0
POLL_INTERVAL_PRE_NEWS = 5.0
POLL_INTERVAL_DURING_NEWS = 2.0
POLL_INTERVAL_BURST = 1.0

CACHE_MAX_SIZE = 500
SENTIMENT_HALF_LIFE_SECONDS = 300.0
ACTIVE_NEWS_TTL_SECONDS = 1800.0  # 30 minutes
BURST_THRESHOLD = 3
BURST_WINDOW_SECONDS = 60.0

FOREXFACTORY_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
FINNHUB_BASE_URL = "https://finnhub.io/api/v1"
NEWSAPI_BASE_URL = "https://newsapi.org/v2"


class SentimentEntry:
    """Timestamped news item scored for Gold (XAU/USD) impact."""

    __slots__ = (
        "headline", "source", "sentiment_value", "label",
        "confidence", "timestamp", "hash_id", "impact", "currency", "engine",
    )

    def __init__(
        self,
        headline: str,
        source: str,
        sentiment_value: float,
        label: str,
        confidence: float,
        timestamp: float,
        impact: str = "Medium",
        currency: str = "USD",
        engine: str = "Financial_NLP",
    ):
        self.headline = headline
        self.source = source
        self.sentiment_value = float(sentiment_value)
        self.label = label
        self.confidence = float(confidence)
        self.timestamp = float(timestamp)
        self.hash_id = hashlib.md5(headline.encode("utf-8", errors="replace")).hexdigest()[:12]
        self.impact = impact
        self.currency = currency
        self.engine = engine

    def age_seconds(self) -> float:
        return max(0.0, time.time() - self.timestamp)

    def decayed_sentiment(self, half_life: float = SENTIMENT_HALF_LIFE_SECONDS) -> float:
        age = self.age_seconds()
        decay_factor = math.exp(-0.693147 * age / half_life)
        return self.sentiment_value * decay_factor

    def to_dict(self) -> Dict[str, Any]:
        return {
            "headline": self.headline,
            "source": self.source,
            "sentiment_value": round(self.sentiment_value, 4),
            "label": self.label,
            "confidence": round(self.confidence, 3),
            "age_seconds": round(self.age_seconds(), 1),
            "decayed_value": round(self.decayed_sentiment(), 4),
            "impact": self.impact,
            "currency": self.currency,
            "engine": self.engine,
        }


class HFTNewsStreamer:
    """Thread-safe daemon streamer polling macro/news feeds with zero-I/O reads."""

    def __init__(self, nlp_analyzer=None, currency: str = "USD"):
        self.nlp_analyzer = nlp_analyzer
        self.currency = currency

        self._cache: deque = deque(maxlen=CACHE_MAX_SIZE)
        self._lock = threading.Lock()
        self._seen_hashes: set = set()

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._is_running = False

        self._current_interval = POLL_INTERVAL_NORMAL
        self._is_burst_mode = False
        self._is_pre_news = False
        self._news_block_active = False
        self._news_block_reason = ""

        self._stats = {
            "total_headlines_processed": 0,
            "total_poll_cycles": 0,
            "sources_active": ["ForexFactory"],
            "last_poll_time": 0.0,
            "last_poll_duration_ms": 0.0,
            "burst_events": 0,
        }

        self._ff_cache: List[Dict[str, Any]] = []
        self._ff_last_fetch = 0.0
        self._FF_CACHE_TTL = 300.0

    def get_aggregated_sentiment(self) -> Dict[str, Any]:
        """Zero-I/O thread-safe read of time-decayed Gold sentiment."""
        with self._lock:
            now = time.time()
            active_entries: List[SentimentEntry] = []
            weighted_sum = 0.0
            weight_total = 0.0

            for entry in self._cache:
                age = now - entry.timestamp
                # Ignore future events (negative age > 60s) or stale events (> 30m)
                if age < -60.0 or age > ACTIVE_NEWS_TTL_SECONDS:
                    continue
                decayed = entry.decayed_sentiment()
                impact_weight = {"High": 3.0, "Medium": 1.5, "Low": 0.5}.get(entry.impact, 1.0)
                weighted_sum += decayed * impact_weight
                weight_total += impact_weight
                active_entries.append(entry)

            composite = max(-1.0, min(1.0, weighted_sum / weight_total)) if weight_total > 0 else 0.0
            dominant = "positive" if composite >= 0.15 else ("negative" if composite <= -0.15 else "neutral")

            latest = sorted(active_entries, key=lambda e: e.timestamp, reverse=True)[:8]
            # If no active breaking news in last 30m, still expose up to 5 recent cached items for UI context
            if not latest and self._cache:
                latest = list(self._cache)[-5:][::-1]

            return {
                "composite_score": round(composite, 4),
                "num_active_news": len(active_entries),
                "is_burst": self._is_burst_mode,
                "is_pre_news": self._is_pre_news,
                "is_news_blocked": self._news_block_active,
                "news_block_reason": self._news_block_reason,
                "dominant_label": dominant,
                "latest_headlines": [e.to_dict() for e in latest],
                "polling_interval_ms": self._current_interval * 1000.0,
            }

    def get_live_sentiment_value(self) -> float:
        return self.get_aggregated_sentiment()["composite_score"]

    def is_news_blocked(self) -> Tuple[bool, str]:
        with self._lock:
            return self._news_block_active, self._news_block_reason

    def get_active_events(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._ff_cache)

    def get_upcoming_calendar(self, limit: int = 8) -> List[Dict[str, Any]]:
        """Return upcoming/recent USD High & Medium ForexFactory events for Web Portal."""
        events = self.get_active_events()
        now_dt = datetime.now().astimezone()
        out = []
        for item in events:
            if item.get("country") != self.currency or item.get("impact") not in ("High", "Medium"):
                continue
            ds = item.get("date", "")
            try:
                edt = datetime.fromisoformat(ds).astimezone()
                diff_min = int((edt - now_dt).total_seconds() / 60)
                out.append({
                    "title": item.get("title", ""),
                    "impact": item.get("impact", ""),
                    "time": edt.strftime("%Y-%m-%d %H:%M"),
                    "actual": item.get("actual", ""),
                    "forecast": item.get("forecast", ""),
                    "previous": item.get("previous", ""),
                    "minutes_until": diff_min,
                })
            except Exception:
                continue
        out.sort(key=lambda x: abs(x["minutes_until"]))
        return out[:limit]

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._stats)

    def start(self) -> None:
        if self._is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._polling_loop, name="HFT-NewsStreamer", daemon=True)
        self._thread.start()
        self._is_running = True
        logger.info("HFT News Streamer started (poll=%.1fs, half_life=%.0fs).", self._current_interval, SENTIMENT_HALF_LIFE_SECONDS)

    def stop(self) -> None:
        if not self._is_running:
            return
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=4.0)
        self._is_running = False
        logger.info("HFT News Streamer stopped.")

    @property
    def running(self) -> bool:
        return self._is_running

    def _polling_loop(self) -> None:
        while not self._stop_event.is_set():
            cycle_start = time.time()
            try:
                finnhub_key, newsapi_key = _get_news_keys()
                new_items: List[Dict[str, Any]] = []
                new_items.extend(self._fetch_forexfactory())
                if finnhub_key:
                    new_items.extend(self._fetch_finnhub(finnhub_key))
                if newsapi_key:
                    new_items.extend(self._fetch_newsapi(newsapi_key))

                added_count = 0
                for item in new_items:
                    h_hash = hashlib.md5(item["headline"].encode("utf-8", errors="replace")).hexdigest()[:12]
                    if h_hash in self._seen_hashes:
                        continue

                    if item.get("pre_scored"):
                        nlp_res = item["pre_scored"]
                    elif self.nlp_analyzer is not None:
                        nlp_res = self.nlp_analyzer.analyze_headline(item["headline"])
                    else:
                        nlp_res = {"sentiment_value": 0.0, "label": "neutral", "confidence": 0.0, "engine": "None"}

                    entry = SentimentEntry(
                        headline=item["headline"],
                        source=item.get("source", "unknown"),
                        sentiment_value=nlp_res["sentiment_value"],
                        label=nlp_res["label"],
                        confidence=nlp_res["confidence"],
                        timestamp=item.get("timestamp", time.time()),
                        impact=item.get("impact", "Medium"),
                        currency=item.get("currency", self.currency),
                        engine=nlp_res.get("engine", "Financial_NLP"),
                    )
                    with self._lock:
                        self._cache.append(entry)
                        self._seen_hashes.add(h_hash)
                        if len(self._seen_hashes) > CACHE_MAX_SIZE * 2:
                            self._seen_hashes = {e.hash_id for e in self._cache}
                    added_count += 1

                self._update_polling_interval()
                cycle_dur = (time.time() - cycle_start) * 1000.0
                active_sources = ["ForexFactory"]
                if finnhub_key:
                    active_sources.append("FinnHub")
                if newsapi_key:
                    active_sources.append("NewsAPI")

                with self._lock:
                    self._stats["total_headlines_processed"] += added_count
                    self._stats["total_poll_cycles"] += 1
                    self._stats["last_poll_time"] = time.time()
                    self._stats["last_poll_duration_ms"] = round(cycle_dur, 2)
                    self._stats["sources_active"] = active_sources
            except Exception as e:
                logger.debug("HFT polling cycle warning: %s", e)

            self._stop_event.wait(timeout=self._current_interval)

    def _fetch_forexfactory(self) -> List[Dict[str, Any]]:
        """Poll ForexFactory calendar, update circuit breaker, and emit ONLY released recent surprises."""
        results: List[Dict[str, Any]] = []
        now = time.time()

        if (now - self._ff_last_fetch) < self._FF_CACHE_TTL and self._ff_cache:
            raw_events = self._ff_cache
        else:
            raw_events = self._ff_cache
            if requests is not None:
                try:
                    resp = requests.get(FOREXFACTORY_URL, timeout=8)
                    if resp.status_code == 200:
                        raw_events = resp.json()
                        with self._lock:
                            self._ff_cache = raw_events
                            self._ff_last_fetch = now
                except Exception as e:
                    logger.debug("ForexFactory fetch error: %s", e)

        now_dt = datetime.now().astimezone()
        high_block_active = False
        high_block_reason = ""
        pre_news_active = False

        for item in raw_events:
            if item.get("country") != self.currency:
                continue
            impact = item.get("impact", "")
            title = item.get("title", "")
            if impact not in ("High", "Medium") or not title:
                continue

            date_str = item.get("date", "")
            if not date_str:
                continue

            try:
                event_dt = datetime.fromisoformat(date_str).astimezone()
                event_ts = event_dt.timestamp()
                time_diff_min = (event_dt - now_dt).total_seconds() / 60.0
            except Exception:
                continue

            # Circuit Breaker applies strictly to High-Impact events (±30m)
            if impact == "High":
                if -30.0 <= time_diff_min <= 30.0:
                    high_block_active = True
                    high_block_reason = (
                        f"[NEWS STORM] {title} ({'+' if time_diff_min > 0 else ''}{int(time_diff_min)}m)"
                    )
                elif 30.0 < time_diff_min <= 60.0:
                    pre_news_active = True

            actual = str(item.get("actual", "") or "").strip()
            forecast = str(item.get("forecast", "") or "").strip()
            previous = str(item.get("previous", "") or "").strip()

            # Only push RELEASED events within the last 60 minutes into live sentiment cache
            if actual and -60.0 <= time_diff_min <= 5.0:
                pre_scored = None
                if self.nlp_analyzer is not None and forecast:
                    pre_scored = self.nlp_analyzer.evaluate_macro_surprise(title, actual, forecast, impact)
                headline = f"{title}: Actual {actual} vs Forecast {forecast or 'N/A'} (Prev: {previous or 'N/A'})"
                results.append({
                    "headline": headline,
                    "source": "ForexFactory",
                    "timestamp": event_ts,
                    "impact": impact,
                    "currency": self.currency,
                    "pre_scored": pre_scored,
                })

        with self._lock:
            self._news_block_active = high_block_active
            self._news_block_reason = high_block_reason
            self._is_pre_news = pre_news_active

        return results

    def _fetch_finnhub(self, api_key: str = "") -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        if not api_key or requests is None:
            return results
        try:
            resp = requests.get(
                f"{FINNHUB_BASE_URL}/news",
                params={"category": "forex", "token": api_key},
                timeout=8,
            )
            if resp.status_code == 200:
                gold_keywords = (
                    "gold", "xauusd", "xau", "precious metal", "federal reserve",
                    "fed ", "interest rate", "inflation", "cpi", "nonfarm", "non-farm",
                    "treasury", "dollar", "usd", "fomc", "geopolitical", "safe haven",
                )
                for article in resp.json()[:40]:
                    title = article.get("headline") or article.get("title") or ""
                    if title and any(kw in title.lower() for kw in gold_keywords):
                        results.append({
                            "headline": title,
                            "source": "FinnHub",
                            "timestamp": float(article.get("datetime", time.time())),
                            "impact": "Medium",
                            "currency": self.currency,
                        })
        except Exception as e:
            logger.debug("FinnHub fetch error: %s", e)
        return results

    def _fetch_newsapi(self, api_key: str = "") -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        if not api_key or requests is None:
            return results
        try:
            resp = requests.get(
                f"{NEWSAPI_BASE_URL}/everything",
                params={
                    "q": '(gold OR XAUUSD OR "federal reserve" OR inflation) AND (USD OR dollar)',
                    "language": "en",
                    "sortBy": "publishedAt",
                    "pageSize": 20,
                    "apiKey": api_key,
                },
                timeout=8,
            )
            if resp.status_code == 200:
                for article in resp.json().get("articles", []):
                    title = article.get("title", "")
                    if not title or title == "[Removed]":
                        continue
                    pub_str = article.get("publishedAt", "")
                    try:
                        ts = datetime.fromisoformat(pub_str.replace("Z", "+00:00")).timestamp()
                    except Exception:
                        ts = time.time()
                    results.append({
                        "headline": title,
                        "source": "NewsAPI",
                        "timestamp": ts,
                        "impact": "Medium",
                        "currency": self.currency,
                    })
        except Exception as e:
            logger.debug("NewsAPI fetch error: %s", e)
        return results

    def _update_polling_interval(self) -> None:
        with self._lock:
            now = time.time()
            recent_count = sum(
                1 for e in self._cache if 0.0 <= (now - e.timestamp) < BURST_WINDOW_SECONDS
            )
            if recent_count >= BURST_THRESHOLD:
                self._is_burst_mode = True
                self._current_interval = POLL_INTERVAL_BURST
                self._stats["burst_events"] += 1
            elif self._news_block_active:
                self._is_burst_mode = False
                self._current_interval = POLL_INTERVAL_DURING_NEWS
            elif self._is_pre_news:
                self._is_burst_mode = False
                self._current_interval = POLL_INTERVAL_PRE_NEWS
            else:
                self._is_burst_mode = False
                self._current_interval = POLL_INTERVAL_NORMAL

    def inject_headline(
        self, headline: str, impact: str = "High", source: str = "Manual"
    ) -> Dict[str, Any]:
        """Inject a headline manually into the live rolling sentiment cache."""
        if self.nlp_analyzer is not None:
            res = self.nlp_analyzer.analyze_headline(headline)
        else:
            res = {"sentiment_value": 0.0, "label": "neutral", "confidence": 0.0, "engine": "None"}

        entry = SentimentEntry(
            headline=headline,
            source=source,
            sentiment_value=res["sentiment_value"],
            label=res["label"],
            confidence=res["confidence"],
            timestamp=time.time(),
            impact=impact,
            currency=self.currency,
            engine=res.get("engine", "Financial_NLP"),
        )
        with self._lock:
            self._cache.append(entry)
            self._seen_hashes.add(entry.hash_id)
            self._stats["total_headlines_processed"] += 1
        self._update_polling_interval()
        return entry.to_dict()
