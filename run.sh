#!/usr/bin/env bash
# ==============================================================================
# VQuant 5.0 — macOS / Linux Launcher (run.sh)
# Usage:
#   ./run.sh            -> Interactive menu
#   ./run.sh web        -> Launch Web Management Portal (http://127.0.0.1:8000)
#   ./run.sh cli        -> Launch CLI Control Center (main.py)
#   ./run.sh sentinel   -> Start 24/7 Sentinel & AI Auto-Trader
#   ./run.sh backtest   -> Run AI vs Baseline Backtest & open Tear-Sheet
#   ./run.sh train      -> Train AI model (24 stationary features, purged OOS)
#   ./run.sh benchmark  -> Run 5-Fold Purged Walk-Forward CV Benchmark
#   ./run.sh check      -> Run AI Engine Health Check
#   ./run.sh test       -> Run full automated pytest suite
# ==============================================================================

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

export PYTHONIOENCODING=utf-8
export PYTHONPATH="$PROJECT_ROOT:${PYTHONPATH:-}"

VENV_DIR="$PROJECT_ROOT/.venv"
PY_BIN="$VENV_DIR/bin/python"
HOST="${WEB_HOST:-127.0.0.1}"
PORT="${WEB_PORT:-8000}"

# ANSI colors
GREEN="\033[0;32m"
CYAN="\033[0;36m"
YELLOW="\033[0;33m"
RED="\033[0;31m"
BOLD="\033[1m"
RESET="\033[0m"

ensure_venv() {
  if [[ -x "$PY_BIN" ]]; then
    return 0
  fi

  echo -e "${YELLOW}[Setup] .venv not found. Creating Python virtual environment...${RESET}"
  if command -v uv >/dev/null 2>&1; then
    uv venv "$VENV_DIR" --python 3.12 || uv venv "$VENV_DIR"
    uv pip install --python "$PY_BIN" \
      numpy pandas scikit-learn joblib fastapi uvicorn requests \
      plotly matplotlib seaborn vaderSentiment tabulate pytest httpx pydantic jinja2
  elif command -v python3 >/dev/null 2>&1; then
    python3 -m venv "$VENV_DIR"
    "$PY_BIN" -m pip install --upgrade pip
    "$PY_BIN" -m pip install \
      numpy pandas scikit-learn joblib fastapi uvicorn requests \
      plotly matplotlib seaborn vaderSentiment tabulate pytest httpx pydantic jinja2
  else
    echo -e "${RED}[Error] Neither 'uv' nor 'python3' was found in PATH.${RESET}"
    exit 1
  fi
  echo -e "${GREEN}[Setup] Environment ready at $VENV_DIR${RESET}"
}

open_url() {
  local target="$1"
  if [[ "$(uname -s)" == "Darwin" ]] && command -v open >/dev/null 2>&1; then
    (sleep 2 && open "$target") >/dev/null 2>&1 &
  fi
}

find_free_port() {
  local start_port="$1"
  "$PY_BIN" - "$HOST" "$start_port" <<'PY'
import socket, sys
host = sys.argv[1]
port = int(sys.argv[2])
for p in range(port, port + 50):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, p))
            print(p)
            sys.exit(0)
        except OSError:
            continue
sys.exit(1)
PY
}

cmd_web() {
  ensure_venv
  local requested_port="${1:-$PORT}"
  local active_port
  active_port="$(find_free_port "$requested_port")"
  if [[ "$active_port" != "$requested_port" ]]; then
    echo -e "${YELLOW}[Notice] Port ${requested_port} is already in use. Auto-switching to port ${active_port}.${RESET}"
  fi
  echo -e "${BOLD}${CYAN}==================================================================${RESET}"
  echo -e "${BOLD}  VQUANT 5.0 WEB MANAGEMENT PORTAL (macOS)${RESET}"
  echo -e "  URL: ${GREEN}http://${HOST}:${active_port}${RESET}"
  echo -e "  Press Ctrl+C to stop the server."
  echo -e "${BOLD}${CYAN}==================================================================${RESET}"
  open_url "http://${HOST}:${active_port}"
  exec "$PY_BIN" -m uvicorn src.web.app:app --host "$HOST" --port "$active_port"
}

cmd_cli() {
  ensure_venv
  exec "$PY_BIN" main.py
}

cmd_sentinel() {
  ensure_venv
  echo -e "${GREEN}[Sentinel 24/7] Starting autonomous AI watchdog & trader...${RESET}"
  exec "$PY_BIN" src/engine/sentinel_service.py
}

cmd_backtest() {
  ensure_venv
  "$PY_BIN" src/backtest/run_backtest.py
  local report="$PROJECT_ROOT/data/backtest_report_XAUUSD.html"
  if [[ -f "$report" && "$(uname -s)" == "Darwin" ]]; then
    open "$report"
  fi
}

cmd_train() {
  ensure_venv
  "$PY_BIN" -c "
from src.engine.ai_engine import AIEngine
e = AIEngine()
e.initialize()
meta = e.train_model()
print('\n=== OOS TEST REPORT ===')
print(meta['oos_metrics']['classification_report'])
"
}

cmd_benchmark() {
  ensure_venv
  exec "$PY_BIN" src/models/benchmark_models.py
}

cmd_check() {
  ensure_venv
  exec "$PY_BIN" scripts/check_ai_performance.py
}

cmd_test() {
  ensure_venv
  exec "$PY_BIN" -m pytest -v tests/test_system.py
}

cmd_help() {
  cat <<EOF
VQuant 5.0 macOS Launcher

Usage: ./run.sh [command]

Commands:
  web         Launch Web Management Portal (http://${HOST}:${PORT}) and open browser
  cli         Launch interactive CLI Control Center (main.py)
  sentinel    Start 24/7 Sentinel (News Watchdog + AI Trader)
  backtest    Run AI vs Baseline A/B/C Backtest & open Plotly HTML Tear-Sheet
  train       Train AI model on 24 stationary features (Purged Chronological Split)
  benchmark   Run 5-Fold Purged Walk-Forward Cross-Validation Benchmark
  check       Run AI Engine Health Check & live inference cycle
  test        Run full automated test suite (pytest)
  help        Show this help message

Run without arguments to open the interactive launcher menu.
EOF
}

cmd_menu() {
  echo -e "${BOLD}${CYAN}==================================================================${RESET}"
  echo -e "${BOLD}         VQUANT 5.0 — MACOS LAUNCHER (XAU/USD AI QUANT)${RESET}"
  echo -e "${BOLD}${CYAN}==================================================================${RESET}"
  echo "  1) Launch Web Management Portal  (http://${HOST}:${PORT})"
  echo "  2) Run AI vs Baseline Backtest   (Generate & open Tear-Sheet)"
  echo "  3) Start 24/7 Sentinel Service   (AI Engine + News Watchdog)"
  echo "  4) Launch CLI Control Center     (main.py)"
  echo "  5) Train AI Model                (24 Stationary Features, Purged OOS)"
  echo "  6) Run Academic Benchmark        (5-Fold Walk-Forward CV)"
  echo "  7) Run AI Health Check           (Single live inference cycle)"
  echo "  8) Run Automated Tests           (pytest suite)"
  echo "  0) Exit"
  echo -e "${BOLD}${CYAN}==================================================================${RESET}"
  read -rp "Select option [0-8]: " choice
  case "${choice:-}" in
    1) cmd_web ;;
    2) cmd_backtest ;;
    3) cmd_sentinel ;;
    4) cmd_cli ;;
    5) cmd_train ;;
    6) cmd_benchmark ;;
    7) cmd_check ;;
    8) cmd_test ;;
    0) echo "Bye." ;;
    *) echo -e "${RED}Invalid selection.${RESET}"; exit 1 ;;
  esac
}

case "${1:-menu}" in
  web)       cmd_web "${2:-}" ;;
  cli)       cmd_cli ;;
  sentinel)  cmd_sentinel ;;
  backtest)  cmd_backtest ;;
  train)     cmd_train ;;
  benchmark) cmd_benchmark ;;
  check)     cmd_check ;;
  test)      cmd_test ;;
  help|-h|--help) cmd_help ;;
  menu)      cmd_menu ;;
  *)
    echo -e "${RED}Unknown command: $1${RESET}"
    cmd_help
    exit 1
    ;;
esac
