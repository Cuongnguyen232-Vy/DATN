# -*- coding: utf-8 -*-
"""
VQuant 24/7 Autonomous Sentinel — Tự động lọc tin tức, suy luận AI & thực thi giao dịch 24/7.
Author: Nguyễn Mạnh Cường_B22DCCN099
Institution: PTIT

Upgrades:
- Initializes PatternMatcher properly (was missing previously).
- Integrates AITrader for optional Paper / MT5_IPC auto-execution.
- Fault-tolerant 24/7 daemon loop with Telegram alerts & heartbeat.
"""

import os
import sys
import time
from datetime import datetime
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.bot.notifier import TelegramNotifier
from src.config import SYMBOL
from src.core.logger import get_logger
from src.core.types import RiskConfig
from src.engine.ai_engine import AIEngine
from src.trading.ai_trader import AITrader

logger = get_logger("engine.sentinel")


class Sentinel247:
    """Autonomous 24/7 AI Monitoring, News Watchdog, and Trade Execution Service."""

    def __init__(self, cycle_seconds: int = 20, enable_auto_trade: bool = False):
        self.cycle_seconds = cycle_seconds
        self.start_time = datetime.now()
        self.notifier = TelegramNotifier()
        self.ai_engine = AIEngine(SYMBOL)
        self.trader = AITrader(
            ai_engine=self.ai_engine,
            risk_config=RiskConfig(enabled=enable_auto_trade),
        )

        self.notified_news_events = set()
        self.last_sent_signal = "NEUTRAL"
        self.last_signal_time = 0.0
        self.last_heartbeat_time = time.time()
        self.last_burst_notified = 0.0
        self.total_cycles = 0
        self.total_signals_sent = 0
        self.total_news_alerted = 0
        self.running = False

    def initialize(self) -> bool:
        logger.info("Initializing VQuant 24/7 Sentinel...")
        if not self.ai_engine.initialize():
            return False
        if not self.ai_engine.load_model(auto_train_if_incompatible=True):
            return False
        self.ai_engine.setup_pattern_matcher()
        self.ai_engine.start_hft_streamer()
        time.sleep(2)

        welcome_msg = (
            f"<b>[VQUANT 24/7] SENTINEL STARTED</b>\n"
            f"Asset: <code>{SYMBOL}</code> | Backend: <code>{self.ai_engine.model_backend}</code>\n"
            f"Cycle: <code>{self.cycle_seconds}s</code> | Auto-Trade: <code>{self.trader.risk_config.enabled}</code>\n"
            f"<i>{datetime.now().strftime('%H:%M:%S - %d/%m/%Y')}</i>"
        )
        self.notifier.send_message(welcome_msg)
        return True

    def process_news_alerts(self, hft_data: Optional[dict]) -> None:
        if not hft_data or not self.ai_engine.hft_streamer:
            return
        now_local = datetime.now().astimezone()
        events = self.ai_engine.hft_streamer.get_active_events()

        for item in events:
            title = item.get("title", "")
            impact = item.get("impact", "")
            date_str = item.get("date", "")
            actual = item.get("actual", "")
            forecast = item.get("forecast", "")
            previous = item.get("previous", "")
            if item.get("country") != "USD" or not title or impact not in ("High", "Medium"):
                continue

            event_id = f"{title}_{date_str}_{actual}"
            if event_id in self.notified_news_events:
                continue

            try:
                event_dt = datetime.fromisoformat(date_str).astimezone()
                time_diff_min = (event_dt - now_local).total_seconds() / 60.0
                time_str = event_dt.strftime("%H:%M - %d/%m")

                if 0 < time_diff_min <= 30 and impact == "High":
                    nlp_res = self.ai_engine.nlp_analyzer.analyze_headline(f"Upcoming {title}")
                    self.notifier.notify_economic_news(
                        title=title, impact=impact, time_str=time_str,
                        score=nlp_res["sentiment_value"], label=nlp_res["label"],
                        actual="", forecast=forecast, previous=previous,
                        proximity_text=f"IN {int(time_diff_min)} MINUTES",
                    )
                    self.notified_news_events.add(event_id)
                    self.total_news_alerted += 1

                elif -30 <= time_diff_min <= 0 and actual:
                    nlp_res = (
                        self.ai_engine.nlp_analyzer.evaluate_macro_surprise(title, actual, forecast, impact)
                        or self.ai_engine.nlp_analyzer.analyze_headline(f"{title}: Actual {actual} vs {forecast}")
                    )
                    self.notifier.notify_economic_news(
                        title=title, impact=impact, time_str=time_str,
                        score=nlp_res["sentiment_value"], label=nlp_res["label"],
                        actual=actual, forecast=forecast, previous=previous,
                        proximity_text="ACTUAL RELEASED",
                    )
                    self.notified_news_events.add(event_id)
                    self.total_news_alerted += 1
            except Exception:
                continue

    def check_burst_mode(self, hft_data: Optional[dict]) -> None:
        if not hft_data:
            return
        now_ts = time.time()
        if hft_data.get("is_burst") and (now_ts - self.last_burst_notified > 300):
            self.last_burst_notified = now_ts
            self.notifier.notify_burst_alert(
                active_count=hft_data.get("num_active_news", 0),
                composite_score=hft_data.get("composite_score", 0.0),
                news_blocked=hft_data.get("is_news_blocked", False),
            )

    def dispatch_trading_signal(self, pred_result: Optional[dict]) -> None:
        if not pred_result:
            return
        sig = pred_result.get("signal", "NEUTRAL")
        display_sig = pred_result.get("display_signal", "NEUTRAL")
        is_blocked = bool(pred_result.get("is_blocked", False))
        now_ts = time.time()
        signal_changed = sig != self.last_sent_signal

        should_send = False
        if is_blocked and (signal_changed or now_ts - self.last_signal_time > 300):
            should_send = True
        elif signal_changed:
            should_send = True
        elif display_sig in ("BUY_STRONG", "SELL_STRONG") and (now_ts - self.last_signal_time > 1800):
            should_send = True

        if should_send:
            self.last_sent_signal = sig
            self.last_signal_time = now_ts
            self.total_signals_sent += 1
            self.notifier.notify_trading_signal(
                symbol=SYMBOL,
                signal_str=display_sig,
                confidence=pred_result.get("confidence", 0.0),
                sentiment_score=pred_result.get("sentiment", 0.0),
                prob_buy=pred_result.get("prob_buy", 0.0),
                prob_sell=pred_result.get("prob_sell", 0.0),
                prob_hold=pred_result.get("prob_hold", 0.0),
                reason=pred_result.get("reason", ""),
                price=pred_result.get("price"),
            )

    def check_heartbeat(self, hft_data: Optional[dict]) -> None:
        now_ts = time.time()
        if now_ts - self.last_heartbeat_time >= 14400:
            self.last_heartbeat_time = now_ts
            uptime_sec = int((datetime.now() - self.start_time).total_seconds())
            h, rem = divmod(uptime_sec, 3600)
            m, _ = divmod(rem, 60)
            self.notifier.notify_heartbeat(
                uptime_str=f"{h}h {m}m",
                active_news=hft_data.get("num_active_news", 0) if hft_data else 0,
                last_signal=self.last_sent_signal,
                sentiment=hft_data.get("composite_score", 0.0) if hft_data else 0.0,
            )

    def run_247(self) -> None:
        if not self.initialize():
            return
        self.running = True
        logger.info("VQuant 24/7 Sentinel is live.")

        while self.running:
            try:
                self.total_cycles += 1
                step_out = self.trader.step()
                pred_result = step_out.get("prediction")
                hft_data = pred_result.get("hft_data") if pred_result else None

                self.process_news_alerts(hft_data)
                self.check_burst_mode(hft_data)
                self.dispatch_trading_signal(pred_result)
                self.check_heartbeat(hft_data)

                if pred_result:
                    logger.info(
                        "Cycle #%d | Sig=%s | Conf=%.1f%% | Sent=%+.3f | Action=%s",
                        self.total_cycles,
                        pred_result.get("display_signal"),
                        pred_result.get("confidence", 0) * 100,
                        pred_result.get("sentiment", 0),
                        step_out.get("action", "IDLE"),
                    )
                time.sleep(self.cycle_seconds)
            except KeyboardInterrupt:
                self.stop()
                break
            except Exception as e:
                logger.warning("Sentinel temporary error: %s — recovering in 5s.", e)
                time.sleep(5)

    def stop(self) -> None:
        self.running = False
        self.ai_engine.shutdown()
        self.notifier.send_message(
            f"<b>[VQUANT 24/7] SENTINEL STOPPED</b>\nCycles: <code>{self.total_cycles}</code>"
        )


def run_standalone() -> None:
    Sentinel247(cycle_seconds=20).run_247()


if __name__ == "__main__":
    run_standalone()
