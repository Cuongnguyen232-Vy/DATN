# -*- coding: utf-8 -*-
"""
Shared Application State for VQuant Web Portal.
Coordinates AIEngine, AITrader, HFTNewsStreamer, and background auto-trading loop.
"""

from datetime import datetime
import threading
import time
from typing import Any, Dict, Optional, Set

from src.bot.notifier import TelegramNotifier
from src.config import SYMBOL
from src.core.logger import get_logger
from src.engine.ai_engine import AIEngine
from src.trading.ai_trader import AITrader

logger = get_logger("web.state")


class PortalState:
    """Singleton state container powering all FastAPI portal routers."""

    def __init__(self):
        self.ai_engine = AIEngine(SYMBOL)
        self.trader = AITrader(ai_engine=self.ai_engine)
        self.latest_backtest: Optional[Dict[str, Any]] = None
        self.latest_comparison: Optional[Dict[str, Any]] = None
        self.is_training: bool = False
        self.last_train_error: str = ""

        self._started = False
        self._stop_event = threading.Event()
        self._loop_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._notified_news_events: Set[str] = set()
        self._notifier = TelegramNotifier()

    def startup(self) -> None:
        with self._lock:
            if self._started:
                return
            self.ai_engine.initialize()
            self.ai_engine.load_model(auto_train_if_incompatible=True)
            self.ai_engine.setup_pattern_matcher()
            self.ai_engine.start_hft_streamer()
            # Run initial inference so telemetry is immediately populated with real AI data
            try:
                self.ai_engine.predict(dispatch_ipc=False)
            except Exception as e:
                logger.warning("Initial startup inference warning: %s", e)

            self._stop_event.clear()
            self._loop_thread = threading.Thread(
                target=self._auto_trade_loop, name="VQuant-AutoTradeLoop", daemon=True
            )
            self._loop_thread.start()
            self._started = True
            logger.info("PortalState initialized | Backend: %s", self.ai_engine.model_backend)

    def shutdown(self) -> None:
        with self._lock:
            if not self._started:
                return
            self._stop_event.set()
            if self._loop_thread and self._loop_thread.is_alive():
                self._loop_thread.join(timeout=3.0)
            self.ai_engine.shutdown()
            self._started = False
            logger.info("PortalState shutdown complete.")

    def _check_macro_news_alerts(self) -> None:
        """Scan upcoming/released High-impact USD events and push Telegram alerts."""
        streamer = self.ai_engine.hft_streamer
        if not streamer:
            return

        # 1. Push newly fetched live headlines (Finnhub / NewsAPI)
        try:
            agg = streamer.get_aggregated_sentiment()
            sent_hl = 0
            for h in (agg.get("latest_headlines") or []):
                src = str(h.get("source") or "")
                if src not in ("FinnHub", "NewsAPI"):
                    continue
                hl_title = str(h.get("headline") or "").strip()
                if not hl_title:
                    continue
                hl_key = f"hl_{src}_{hl_title[:80]}"
                if hl_key in self._notified_news_events:
                    continue
                if sent_hl >= 2:
                    self._notified_news_events.add(hl_key)
                    continue
                if self._notifier.notify_economic_news(
                    title=hl_title,
                    impact=str(h.get("impact") or "Medium"),
                    time_str=datetime.now().strftime("%H:%M - %d/%m/%Y"),
                    score=float(h.get("sentiment_value") or 0.0),
                    label=str(h.get("label") or "neutral"),
                    proximity_text=f"[{src} LIVE]",
                ):
                    self._notified_news_events.add(hl_key)
                    sent_hl += 1
        except Exception as e:
            logger.debug("Live headline alert warning: %s", e)

        # 2. Push ForexFactory High-Impact USD Calendar Events (pre-release & actual release)
        events = streamer.get_active_events()
        if not events:
            return
        now_local = datetime.now().astimezone()
        for ev in events:
            if ev.get("country") != "USD":
                continue
            title = ev.get("title", "USD Event")
            impact = ev.get("impact", "Low")
            date_str = ev.get("date", "")
            actual = str(ev.get("actual") or "").strip()
            forecast = str(ev.get("forecast") or "").strip()
            previous = str(ev.get("previous") or "").strip()
            if not date_str:
                continue
            event_id = f"{title}_{date_str}_{actual}"
            if event_id in self._notified_news_events:
                continue
            try:
                event_dt = datetime.fromisoformat(date_str).astimezone()
                diff_min = (event_dt - now_local).total_seconds() / 60.0
                time_str = event_dt.strftime("%H:%M - %d/%m")
                if 0 < diff_min <= 30 and impact == "High":
                    nlp_res = self.ai_engine.nlp_analyzer.analyze_headline(f"Upcoming {title}")
                    if self._notifier.notify_economic_news(
                        title=title, impact=impact, time_str=time_str,
                        score=nlp_res["sentiment_value"], label=nlp_res["label"],
                        actual="", forecast=forecast, previous=previous,
                        proximity_text=f"(CÒN {int(diff_min)} PHÚT)",
                    ):
                        self._notified_news_events.add(event_id)
                elif -30 <= diff_min <= 0 and actual:
                    nlp_res = (
                        self.ai_engine.nlp_analyzer.evaluate_macro_surprise(title, actual, forecast, impact)
                        or self.ai_engine.nlp_analyzer.analyze_headline(f"{title}: Actual {actual} vs {forecast}")
                    )
                    if self._notifier.notify_economic_news(
                        title=title, impact=impact, time_str=time_str,
                        score=nlp_res["sentiment_value"], label=nlp_res["label"],
                        actual=actual, forecast=forecast, previous=previous,
                        proximity_text="(ĐÃ CÔNG BỐ SỐ LIỆU)",
                    ):
                        self._notified_news_events.add(event_id)
            except Exception:
                continue

    def _auto_trade_loop(self) -> None:
        """Background loop that runs trader.step() and macro news alerts periodically."""
        while not self._stop_event.is_set():
            try:
                self._check_macro_news_alerts()
            except Exception as e:
                logger.debug("Macro news alert check warning: %s", e)
            try:
                # Position protection remains active when new entries are paused.
                self.trader.step()
            except Exception as e:
                logger.warning("Background auto-trade step error: %s", e)
            self._stop_event.wait(timeout=15.0)


portal_state = PortalState()
