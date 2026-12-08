# -*- coding: utf-8 -*-
"""
Module: Unified SQLite Database Layer (Zero .env required!)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)

All runtime state lives cleanly inside a single SQLite file (`data/vquant.db`):
- users & sessions (Portal Login Authentication)
- mt5_gateways (Multi-MT5 HTTP Bridge connections, pre-seeded with 103.67.196.219:5080)
- ai_providers (Dynamic LLM provider & model registry)
- telegram_channels (Multi-channel Telegram bot alerts)
- app_settings (XAU/USD risk config, external news keys, global flags)
- paper_accounts, paper_positions, paper_closed_trades (Paper Broker ledger)
- signal_logs (Auditable XAU/USD AI decision history)
"""

import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterator, List, Optional

from src.config import DATA_DIR
from src.core.logger import get_logger

logger = get_logger("db.database")

DB_PATH = os.path.join(DATA_DIR, "vquant.db")


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    """Thread-safe SQLite repository with WAL mode and auto-migrations."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._lock = threading.RLock()
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'ADMIN',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mt5_gateways (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    gateway_type TEXT NOT NULL DEFAULT 'HTTP_BRIDGE',
                    base_url TEXT NOT NULL DEFAULT '',
                    terminal_path TEXT NOT NULL DEFAULT '',
                    mt5_server TEXT NOT NULL DEFAULT '',
                    auth_mode TEXT NOT NULL DEFAULT 'ACCOUNT',
                    username TEXT DEFAULT '',
                    password TEXT DEFAULT '',
                    api_key TEXT DEFAULT '',
                    default_symbol TEXT NOT NULL DEFAULT 'XAUUSD',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    is_primary INTEGER NOT NULL DEFAULT 0,
                    bridge_state TEXT DEFAULT 'Chưa kiểm tra',
                    account_login TEXT DEFAULT '',
                    account_server TEXT DEFAULT '',
                    currency TEXT DEFAULT 'USD',
                    last_balance REAL,
                    last_equity REAL,
                    last_error TEXT DEFAULT '',
                    last_checked_at TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_providers (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    api_format TEXT NOT NULL DEFAULT 'openai_compatible',
                    base_url TEXT NOT NULL DEFAULT '',
                    api_key TEXT NOT NULL DEFAULT '',
                    models_json TEXT NOT NULL DEFAULT '[]',
                    active_model TEXT NOT NULL DEFAULT '',
                    temperature REAL NOT NULL DEFAULT 0.2,
                    max_tokens INTEGER NOT NULL DEFAULT 700,
                    timeout_seconds INTEGER NOT NULL DEFAULT 25,
                    ensemble_weight REAL NOT NULL DEFAULT 0.20,
                    system_prompt TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS telegram_channels (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    bot_token TEXT NOT NULL,
                    chat_id TEXT NOT NULL,
                    notify_signals INTEGER NOT NULL DEFAULT 1,
                    notify_trades INTEGER NOT NULL DEFAULT 1,
                    notify_news INTEGER NOT NULL DEFAULT 1,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS paper_accounts (
                    id TEXT PRIMARY KEY,
                    initial_balance REAL NOT NULL DEFAULT 10000.0,
                    balance REAL NOT NULL DEFAULT 10000.0,
                    ticket_seq INTEGER NOT NULL DEFAULT 5000,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS paper_positions (
                    ticket INTEGER PRIMARY KEY,
                    symbol TEXT NOT NULL DEFAULT 'XAUUSD',
                    side TEXT NOT NULL,
                    lot REAL NOT NULL,
                    open_price REAL NOT NULL,
                    open_time TEXT NOT NULL,
                    tp_price REAL,
                    sl_price REAL,
                    ai_confidence REAL NOT NULL DEFAULT 0.0,
                    comment TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS paper_closed_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket INTEGER NOT NULL,
                    symbol TEXT NOT NULL DEFAULT 'XAUUSD',
                    type TEXT NOT NULL,
                    lot REAL NOT NULL,
                    open_price REAL NOT NULL,
                    close_price REAL NOT NULL,
                    open_time TEXT NOT NULL,
                    close_time TEXT NOT NULL,
                    pnl REAL NOT NULL,
                    reason TEXT NOT NULL,
                    ai_confidence REAL NOT NULL DEFAULT 0.0
                );

                CREATE TABLE IF NOT EXISTS signal_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT NOT NULL DEFAULT 'XAUUSD',
                    price REAL NOT NULL,
                    prev_signal TEXT NOT NULL,
                    new_signal TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    prob_buy REAL NOT NULL,
                    prob_sell REAL NOT NULL,
                    prob_hold REAL NOT NULL,
                    pattern_bias REAL NOT NULL DEFAULT 0.0,
                    sentiment REAL NOT NULL DEFAULT 0.0,
                    rsi REAL NOT NULL DEFAULT 50.0,
                    reason TEXT NOT NULL DEFAULT ''
                );
                """
            )

            # Auto-migrate existing mt5_gateways table with new LOCAL_MT5 columns if needed
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(mt5_gateways)").fetchall()}
            if "gateway_type" not in cols:
                conn.execute("ALTER TABLE mt5_gateways ADD COLUMN gateway_type TEXT NOT NULL DEFAULT 'HTTP_BRIDGE'")
            if "terminal_path" not in cols:
                conn.execute("ALTER TABLE mt5_gateways ADD COLUMN terminal_path TEXT NOT NULL DEFAULT ''")
            if "mt5_server" not in cols:
                conn.execute("ALTER TABLE mt5_gateways ADD COLUMN mt5_server TEXT NOT NULL DEFAULT ''")

            # Seed default Paper Account if missing
            row = conn.execute("SELECT id FROM paper_accounts WHERE id = 'default'").fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO paper_accounts (id, initial_balance, balance, ticket_seq, updated_at) VALUES (?, ?, ?, ?, ?)",
                    ("default", 10000.0, 10000.0, 5000, _now_str()),
                )

            # Seed default MT5 Bridge Gateway pointing to user's XauApi bridge if none exists
            gw_count = conn.execute("SELECT COUNT(*) AS c FROM mt5_gateways").fetchone()["c"]
            if gw_count == 0:
                conn.execute(
                    """
                    INSERT INTO mt5_gateways (
                        id, name, gateway_type, base_url, terminal_path, mt5_server,
                        auth_mode, username, password, api_key,
                        default_symbol, is_active, is_primary, bridge_state, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "mt5-primary",
                        "XAU MT5 Bridge (103.67.196.219)",
                        "HTTP_BRIDGE",
                        "http://103.67.196.219:5080",
                        "",
                        "",
                        "ACCOUNT",
                        "admin",
                        "",
                        "",
                        "XAUUSD",
                        1,
                        1,
                        "Chưa đăng nhập",
                        _now_str(),
                    ),
                )

            # Seed built-in Internal Local MT5 Gateway once so users always have a ready Local MT5 option
            seeded_local = conn.execute("SELECT key FROM app_settings WHERE key = 'seeded_local_mt5'").fetchone()
            if not seeded_local:
                has_local = conn.execute("SELECT id FROM mt5_gateways WHERE gateway_type = 'LOCAL_MT5'").fetchone()
                if not has_local:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO mt5_gateways (
                            id, name, gateway_type, base_url, terminal_path, mt5_server,
                            auth_mode, username, password, api_key,
                            default_symbol, is_active, is_primary, bridge_state, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            "mt5-local",
                            "MT5 Nội bộ (Local Terminal API)",
                            "LOCAL_MT5",
                            "local://mt5",
                            r"C:\Program Files\MetaTrader 5\terminal64.exe",
                            "",
                            "LOCAL",
                            "",
                            "",
                            "",
                            "XAUUSD",
                            1,
                            0,
                            "Sẵn sàng (Local API)",
                            _now_str(),
                        ),
                    )
                conn.execute(
                    "INSERT OR REPLACE INTO app_settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                    ("seeded_local_mt5", "true", _now_str()),
                )

    # ------------------------------------------------------------------
    # Key-Value Settings (replaces .env completely!)
    # ------------------------------------------------------------------
    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value_json"])
            except Exception:
                return default

    def set_setting(self, key: str, value: Any) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), _now_str()),
            )

    # ------------------------------------------------------------------
    # Multi-MT5 Gateways CRUD
    # ------------------------------------------------------------------
    def list_mt5_gateways(self, include_secrets: bool = False) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mt5_gateways ORDER BY is_primary DESC, created_at ASC"
            ).fetchall()
        return [self._format_gateway(dict(r), include_secrets=include_secrets) for r in rows]

    def get_mt5_gateway(self, gw_id: str, include_secrets: bool = True) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM mt5_gateways WHERE id = ?", (gw_id,)).fetchone()
        return self._format_gateway(dict(row), include_secrets=include_secrets) if row else None

    def get_primary_mt5_gateway(self, include_secrets: bool = True) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM mt5_gateways WHERE is_active = 1 ORDER BY is_primary DESC, created_at ASC LIMIT 1"
            ).fetchone()
        return self._format_gateway(dict(row), include_secrets=include_secrets) if row else None

    @staticmethod
    def _mask(secret: str) -> str:
        s = (secret or "").strip()
        if not s:
            return ""
        if len(s) <= 6:
            return "*" * len(s)
        return f"{s[:3]}{'*' * min(12, len(s) - 6)}{s[-3:]}"

    def _format_gateway(self, row: Dict[str, Any], include_secrets: bool) -> Dict[str, Any]:
        row["gateway_type"] = str(row.get("gateway_type") or "HTTP_BRIDGE").upper()
        row["terminal_path"] = str(row.get("terminal_path") or "")
        row["mt5_server"] = str(row.get("mt5_server") or "")
        row["is_active"] = bool(row.get("is_active", 1))
        row["is_primary"] = bool(row.get("is_primary", 0))
        row["has_password"] = bool((row.get("password") or "").strip())
        row["has_api_key"] = bool((row.get("api_key") or "").strip())
        row["api_key_masked"] = self._mask(row.get("api_key") or "")
        if not include_secrets:
            row["password"] = ""
            row["api_key"] = ""
        return row

    def upsert_mt5_gateway(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        gw_id = (payload.get("id") or "").strip() or f"mt5-{uuid.uuid4().hex[:8]}"
        existing = self.get_mt5_gateway(gw_id, include_secrets=True)

        gateway_type = str(payload.get("gateway_type", existing["gateway_type"] if existing else "HTTP_BRIDGE")).strip().upper()
        if gateway_type not in ("HTTP_BRIDGE", "LOCAL_MT5"):
            gateway_type = "HTTP_BRIDGE"

        name = str(payload.get("name", "")).strip() or (
            "MT5 Nội bộ (Local API)" if gateway_type == "LOCAL_MT5" else "MT5 HTTP Gateway"
        )
        terminal_path = str(
            payload.get("terminal_path", existing["terminal_path"] if existing else r"C:\Program Files\MetaTrader 5\terminal64.exe")
        ).strip()
        mt5_server = str(payload.get("mt5_server", existing["mt5_server"] if existing else "")).strip()

        base_url = str(payload.get("base_url", "")).strip().rstrip("/")
        if gateway_type == "LOCAL_MT5":
            base_url = base_url or "local://mt5"
            auth_mode = "LOCAL"
        else:
            if not base_url:
                raise ValueError("Base URL của MT5 HTTP Bridge không được để trống.")
            auth_mode = str(payload.get("auth_mode", "ACCOUNT")).strip().upper()
            if auth_mode not in ("ACCOUNT", "API_KEY"):
                auth_mode = "ACCOUNT"

        username = str(payload.get("username", existing["username"] if existing else "")).strip()
        # Preserve stored secrets when blank unless explicit clear requested
        if payload.get("clear_password"):
            password = ""
        elif payload.get("password"):
            password = str(payload["password"])
        else:
            password = existing["password"] if existing else ""

        if payload.get("clear_api_key"):
            api_key = ""
        elif payload.get("api_key"):
            api_key = str(payload["api_key"]).strip()
        else:
            api_key = existing["api_key"] if existing else ""

        default_symbol = str(payload.get("default_symbol", "XAUUSD")).strip() or "XAUUSD"
        is_active = 1 if payload.get("is_active", True) else 0
        is_primary = 1 if payload.get("is_primary", False) else 0

        with self.connect() as conn:
            if is_primary:
                conn.execute("UPDATE mt5_gateways SET is_primary = 0")
            if existing:
                conn.execute(
                    """
                    UPDATE mt5_gateways
                    SET name=?, gateway_type=?, base_url=?, terminal_path=?, mt5_server=?,
                        auth_mode=?, username=?, password=?, api_key=?,
                        default_symbol=?, is_active=?, is_primary=?
                    WHERE id=?
                    """,
                    (
                        name, gateway_type, base_url, terminal_path, mt5_server,
                        auth_mode, username, password, api_key, default_symbol,
                        is_active, is_primary, gw_id,
                    ),
                )
            else:
                cnt = conn.execute("SELECT COUNT(*) AS c FROM mt5_gateways").fetchone()["c"]
                if cnt == 0:
                    is_primary = 1
                conn.execute(
                    """
                    INSERT INTO mt5_gateways (
                        id, name, gateway_type, base_url, terminal_path, mt5_server,
                        auth_mode, username, password, api_key,
                        default_symbol, is_active, is_primary, bridge_state, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        gw_id, name, gateway_type, base_url, terminal_path, mt5_server,
                        auth_mode, username, password, api_key, default_symbol,
                        is_active, is_primary,
                        "Sẵn sàng (Local API)" if gateway_type == "LOCAL_MT5" else "Chưa kiểm tra",
                        _now_str(),
                    ),
                )
        return self.get_mt5_gateway(gw_id, include_secrets=False)  # type: ignore

    def update_mt5_gateway_telemetry(self, gw_id: str, fields: Dict[str, Any]) -> None:
        allowed = {
            "bridge_state", "account_login", "account_server", "currency",
            "last_balance", "last_equity", "last_error", "last_checked_at",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        updates["last_checked_at"] = _now_str()
        set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
        with self.connect() as conn:
            conn.execute(f"UPDATE mt5_gateways SET {set_clause} WHERE id = ?", (*updates.values(), gw_id))

    def set_primary_mt5_gateway(self, gw_id: str) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM mt5_gateways WHERE id = ?", (gw_id,)).fetchone()
            if not row:
                return False
            conn.execute("UPDATE mt5_gateways SET is_primary = 0")
            conn.execute("UPDATE mt5_gateways SET is_primary = 1, is_active = 1 WHERE id = ?", (gw_id,))
            return True

    def delete_mt5_gateway(self, gw_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM mt5_gateways WHERE id = ?", (gw_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Telegram Channels CRUD (Zero .env!)
    # ------------------------------------------------------------------
    def list_telegram_channels(self, include_secrets: bool = False) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM telegram_channels ORDER BY created_at ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["notify_signals"] = bool(d["notify_signals"])
            d["notify_trades"] = bool(d["notify_trades"])
            d["notify_news"] = bool(d["notify_news"])
            d["is_active"] = bool(d["is_active"])
            d["has_token"] = bool((d.get("bot_token") or "").strip())
            d["bot_token_masked"] = self._mask(d.get("bot_token") or "")
            if not include_secrets:
                d["bot_token"] = ""
            out.append(d)
        return out

    def upsert_telegram_channel(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        cid = (payload.get("id") or "").strip() or f"tg-{uuid.uuid4().hex[:8]}"
        with self.connect() as conn:
            existing = conn.execute("SELECT * FROM telegram_channels WHERE id = ?", (cid,)).fetchone()
            name = str(payload.get("name", "")).strip() or "Telegram Alert"
            chat_id = str(payload.get("chat_id", existing["chat_id"] if existing else "")).strip()
            bot_token = str(payload.get("bot_token", "")).strip() or (existing["bot_token"] if existing else "")
            if not chat_id or not bot_token:
                raise ValueError("Bot Token và Chat ID không được để trống.")
            n_sig = 1 if payload.get("notify_signals", True) else 0
            n_trd = 1 if payload.get("notify_trades", True) else 0
            n_nws = 1 if payload.get("notify_news", True) else 0
            is_act = 1 if payload.get("is_active", True) else 0

            if existing:
                conn.execute(
                    """
                    UPDATE telegram_channels
                    SET name=?, bot_token=?, chat_id=?, notify_signals=?, notify_trades=?, notify_news=?, is_active=?
                    WHERE id=?
                    """,
                    (name, bot_token, chat_id, n_sig, n_trd, n_nws, is_act, cid),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO telegram_channels
                    (id, name, bot_token, chat_id, notify_signals, notify_trades, notify_news, is_active, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cid, name, bot_token, chat_id, n_sig, n_trd, n_nws, is_act, _now_str()),
                )
        channels = self.list_telegram_channels(include_secrets=False)
        return next(c for c in channels if c["id"] == cid)

    def delete_telegram_channel(self, cid: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM telegram_channels WHERE id = ?", (cid,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Signal Audit Logs
    # ------------------------------------------------------------------
    def insert_signal_log(self, entry: Dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO signal_logs (
                    timestamp, symbol, price, prev_signal, new_signal, confidence,
                    prob_buy, prob_sell, prob_hold, pattern_bias, sentiment, rsi, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.get("timestamp") or _now_str(),
                    entry.get("symbol", "XAUUSD"),
                    float(entry.get("price", 0.0)),
                    str(entry.get("prev_signal", "INIT")),
                    str(entry.get("new_signal", "NEUTRAL")),
                    float(entry.get("confidence", 0.0)),
                    float(entry.get("prob_buy", 0.0)),
                    float(entry.get("prob_sell", 0.0)),
                    float(entry.get("prob_hold", 0.0)),
                    float(entry.get("pattern_bias", 0.0)),
                    float(entry.get("sentiment", 0.0)),
                    float(entry.get("rsi", 50.0)),
                    str(entry.get("reason", "")),
                ),
            )

    def list_signal_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM signal_logs ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [dict(r) for r in rows]


db = Database()
