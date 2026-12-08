-- VQuant 360 SQLite Database Schema (Extracted from src/db/database.py)
-- Hướng dẫn: Mở Visual Paradigm -> Tools -> DB -> Reverse DDL -> Chọn file này để tự động vẽ ERD!

CREATE TABLE users (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'ADMIN',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    expires_at REAL NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE app_settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE mt5_gateways (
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
    bridge_state TEXT DEFAULT 'Idle',
    account_login TEXT DEFAULT '',
    account_server TEXT DEFAULT '',
    currency TEXT DEFAULT 'USD',
    last_balance REAL DEFAULT 0.0,
    last_equity REAL DEFAULT 0.0,
    last_error TEXT DEFAULT '',
    last_checked_at TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE ai_providers (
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
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE telegram_channels (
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

CREATE TABLE paper_accounts (
    id TEXT PRIMARY KEY,
    initial_balance REAL NOT NULL DEFAULT 10000.0,
    balance REAL NOT NULL DEFAULT 10000.0,
    ticket_seq INTEGER NOT NULL DEFAULT 5000,
    updated_at TEXT NOT NULL
);

CREATE TABLE paper_positions (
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

CREATE TABLE paper_closed_trades (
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
    reason TEXT NOT NULL DEFAULT ''
);

CREATE TABLE signal_logs (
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
