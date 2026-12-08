# -*- coding: utf-8 -*-
"""
VQuant Central Configuration Module (XAU/USD Only — SQLite-First, Zero .env Required).
All user-editable settings (Telegram, AI Providers, MT5 Gateways, News Keys, Risk Config,
Users/Auth) are stored persistently in SQLite (`data/vquant.db`) and managed via the Web Portal.
"""

import os
from dataclasses import dataclass

# Base Directories
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.abspath(os.getenv("VQUANT_DATA_DIR", os.path.join(BASE_DIR, "data")))
WEIGHTS_DIR = os.path.join(DATA_DIR, "weights")
LOGS_DIR = os.path.join(DATA_DIR, "logs")
SIGNALS_DIR = os.path.join(DATA_DIR, "signals")
REPORTS_DIR = os.path.join(DATA_DIR, "reports")
DB_PATH = os.path.join(DATA_DIR, "vquant.db")


@dataclass(frozen=True)
class Settings:
    """Typed immutable path & runtime defaults for the XAU/USD VQuant ecosystem."""
    base_dir: str = BASE_DIR
    data_dir: str = DATA_DIR
    weights_dir: str = WEIGHTS_DIR
    logs_dir: str = LOGS_DIR
    signals_dir: str = SIGNALS_DIR
    reports_dir: str = REPORTS_DIR
    db_path: str = DB_PATH

    # Strictly Spot Gold (XAU/USD)
    symbol: str = "XAUUSD"
    timeframe: str = "H4"
    time_steps: int = 50
    mt5_path: str = r"C:\Program Files\MetaTrader 5\terminal64.exe"

    # Model Artifacts
    model_path: str = os.path.join(WEIGHTS_DIR, "model_real.h5")
    sklearn_model_path: str = os.path.join(WEIGHTS_DIR, "model_fallback.joblib")
    scaler_path: str = os.path.join(WEIGHTS_DIR, "scaler.save")
    metadata_path: str = os.path.join(WEIGHTS_DIR, "model_metadata.json")

    # Logs & IPC
    log_file: str = os.path.join(LOGS_DIR, "system_telemetry.jsonl")
    audit_csv: str = os.path.join(LOGS_DIR, "signal_audit_log.csv")

    # AI Decision Defaults
    min_signal_prob: float = 0.45
    min_signal_margin: float = 0.12
    pattern_weight: float = 0.10
    sentiment_weight: float = 0.15
    burst_sentiment_weight: float = 0.10

    # Web Portal Runtime Defaults (can still be overridden by CLI args / run.sh)
    web_host: str = os.getenv("WEB_HOST", "127.0.0.1")
    web_port: int = int(os.getenv("WEB_PORT", "8000"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    paper_trading_default: bool = True


settings = Settings()

# Common MetaQuotes Communication Directory (legacy EA IPC compatibility)
_app_data = os.getenv("APPDATA") or os.path.expanduser("~")
COMMON_FILES_PATH = os.path.join(_app_data, "MetaQuotes", "Terminal", "Common", "Files")
SIGNAL_FILE = os.path.join(COMMON_FILES_PATH, f"vc_signal_{settings.symbol}.txt")

# Backwards-compatible module constants
MT5_PATH = settings.mt5_path
SYMBOL = settings.symbol
TIME_STEPS = settings.time_steps
MODEL_PATH = settings.model_path
SKLEARN_MODEL_PATH = settings.sklearn_model_path
SCALER_PATH = settings.scaler_path
METADATA_PATH = settings.metadata_path
LOG_FILE = settings.log_file
AUDIT_CSV = settings.audit_csv
