# -*- coding: utf-8 -*-
"""
Module: Atomic IPC Bridge & SQLite Signal Audit Telemetry
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)
"""

import csv
import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.config import AUDIT_CSV, LOG_FILE, SIGNAL_FILE, SIGNALS_DIR
from src.core.logger import get_logger
from src.db.database import db

logger = get_logger("engine.ipc_bridge")


class IPCBridge:
    """Thread-safe atomic IPC bridge + SQLite signal audit persistence."""

    SYMBOLS = ("XAUUSD", "XAUUSDm", "GOLD")

    @staticmethod
    def record_inference(result: Dict[str, Any]) -> None:
        """Persist an analysis without publishing an executable MT5 signal."""
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, 'a', encoding='utf-8') as stream:
            stream.write(json.dumps(result, ensure_ascii=False, default=str) + '\n')
        if result.get('signal_changed'):
            db.insert_signal_log({
                'timestamp': result['timestamp'], 'symbol': result['symbol'],
                'price': result['price'], 'prev_signal': result.get('prev_signal') or 'INIT',
                'new_signal': result['display_signal'], 'confidence': result['confidence'],
                'prob_buy': result['prob_buy'], 'prob_sell': result['prob_sell'],
                'prob_hold': result['prob_hold'], 'pattern_bias': result['pattern_bias'],
                'sentiment': result['sentiment'], 'rsi': result['rsi'], 'reason': result['reason'],
            })

    @staticmethod
    def _atomic_write_text(filepath: str, content: str) -> None:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        tmp_path = f"{filepath}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, filepath)

    @classmethod
    def send_signal(
        cls,
        signal_string: str,
        confidence: float,
        audit_info: Optional[Dict[str, Any]] = None,
        require_mt5: bool = False,
    ) -> bool:
        now_ts = int(time.time())
        conf = float(max(0.0, min(1.0, confidence)))
        content = f"{signal_string},{conf:.4f},{now_ts}"

        payload: Dict[str, Any] = {
            "signal": signal_string,
            "confidence": round(conf, 4),
            "timestamp": now_ts,
            "iso_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        if audit_info:
            payload.update(audit_info)

        # 1. MetaQuotes Common/Files directory (best effort for legacy EA)
        mt5_ok = False
        try:
            mt5_dir = os.path.dirname(SIGNAL_FILE)
            for sym in cls.SYMBOLS:
                cls._atomic_write_text(os.path.join(mt5_dir, f"vc_signal_{sym}.txt"), content)
            mt5_ok = True
        except Exception as e:
            logger.debug("MetaQuotes Common/Files write skipped: %s", e)

        # 2. Local signals mirror
        local_ok = False
        try:
            for sym in cls.SYMBOLS:
                cls._atomic_write_text(os.path.join(SIGNALS_DIR, f"vc_signal_{sym}.txt"), content)
            cls._atomic_write_text(
                os.path.join(SIGNALS_DIR, "latest_signal.json"),
                json.dumps(payload, ensure_ascii=False, indent=2),
            )
            local_ok = True
        except Exception as e:
            logger.error("Local IPC signal write failed: %s", e)

        # 3. Structured JSONL telemetry log
        try:
            os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except Exception as e:
            logger.warning("Telemetry JSONL write failed: %s", e)

        # 4. Persist regime-change audit record in SQLite
        if audit_info and audit_info.get("signal_changed"):
            try:
                db.insert_signal_log({
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "symbol": audit_info.get("symbol", "XAUUSD"),
                    "price": float(audit_info.get("price", 0.0) or 0.0),
                    "prev_signal": str(audit_info.get("prev_signal", "INIT")),
                    "new_signal": str(audit_info.get("display_signal", signal_string)),
                    "confidence": conf,
                    "prob_buy": float(audit_info.get("dl_buy", 0.0)),
                    "prob_sell": float(audit_info.get("dl_sell", 0.0)),
                    "prob_hold": float(audit_info.get("dl_hold", 0.0)),
                    "pattern_bias": float(audit_info.get("pattern_bias", 0.0)),
                    "sentiment": float(audit_info.get("sentiment", 0.0)),
                    "rsi": float(audit_info.get("rsi", 50.0)),
                    "reason": str(audit_info.get("reason", "")),
                })
            except Exception as e:
                logger.warning("SQLite signal log insert failed: %s", e)

        return mt5_ok if require_mt5 else local_ok

    @staticmethod
    def read_latest_signal() -> Optional[Dict[str, Any]]:
        path = os.path.join(SIGNALS_DIR, "latest_signal.json")
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    @staticmethod
    def read_audit_history(limit: int = 30) -> List[Dict[str, Any]]:
        """Read recent signal-change audit records from SQLite (fallback to legacy CSV if empty)."""
        rows = db.list_signal_logs(limit=limit)
        if rows:
            return [
                {
                    "Timestamp": r["timestamp"],
                    "Symbol": r["symbol"],
                    "Close_Price": f"{r['price']:.2f}",
                    "Prev_Signal": r["prev_signal"],
                    "New_Signal": r["new_signal"],
                    "Confidence": f"{r['confidence']:.4f}",
                    "DL_Buy": f"{r['prob_buy']:.4f}",
                    "DL_Sell": f"{r['prob_sell']:.4f}",
                    "DL_Hold": f"{r['prob_hold']:.4f}",
                    "Pattern_Bias": f"{r['pattern_bias']:+.2f}",
                    "Sentiment": f"{r['sentiment']:+.4f}",
                    "RSI_14": f"{r['rsi']:.2f}",
                    "Reason": r["reason"],
                }
                for r in rows
            ]

        if not os.path.exists(AUDIT_CSV):
            return []
        legacy: List[Dict[str, Any]] = []
        try:
            with open(AUDIT_CSV, "r", encoding="utf-8-sig") as f:
                for r in csv.DictReader(f):
                    legacy.append(dict(r))
            return legacy[-limit:][::-1]
        except Exception:
            return []
