# -*- coding: utf-8 -*-
"""
Main Entry Point: VQuant Quantitative Algorithmic Trading Ecosystem
Author: Nguyễn Mạnh Cường_B22DCCN099
Institution: Posts and Telecommunications Institute of Technology (PTIT)
"""

import os
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.backtest.run_backtest import main as execute_backtest
from src.config import DATA_DIR, METADATA_PATH, SCALER_PATH, SYMBOL, settings
from src.data.fetcher import MT5Fetcher
from src.data.nlp_finbert import FinBERT_Analyzer
from src.engine.ai_engine import AIEngine
from src.engine.sentinel_service import Sentinel247
from src.trading.ai_trader import AITrader


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def run_diagnostics() -> None:
    """End-to-end health audit across all architectural layers."""
    clear_screen()
    print("=" * 72)
    print("  VQUANT 5.0 SYSTEM HEALTH AUDIT & DIAGNOSTIC SUITE")
    print("=" * 72)

    print("\n[1/5] Data Layer:")
    fetcher = MT5Fetcher()
    fetcher.initialize()
    df_h4 = fetcher.fetch_data("H4", 80, closed_only=True)
    if df_h4 is not None and len(df_h4) >= 50:
        print(f"  -> [OK] H4 ({SYMBOL}): {len(df_h4)} closed candles | Last close: ${df_h4.iloc[-1]['close']:.2f}")
    else:
        print("  -> [FAIL] Unable to fetch H4 data.")

    print("\n[2/5] AI Model & Stationary Scaler:")
    if os.path.exists(SCALER_PATH) and os.path.exists(METADATA_PATH):
        print(f"  -> [OK] Scaler & Metadata present ({METADATA_PATH})")
    else:
        print("  -> [INFO] Model not trained with 24 stationary features yet. Run Menu [3].")

    print("\n[3/5] Gold-Aligned Financial NLP:")
    nlp = FinBERT_Analyzer()
    t0 = time.time()
    res = nlp.analyze_headline("US Non-Farm Payrolls surge past expectations, dollar strengthens")
    print(f"  -> [OK] {res['engine']} | {(time.time()-t0)*1000:.2f}ms | Score: {res['sentiment_value']:+.3f} ({res['label']})")

    print("\n[4/5] MQL5 Expert Advisor:")
    mql5_root = os.path.join(PROJECT_ROOT, "mql5")
    ea_ok = (
        os.path.exists(os.path.join(mql5_root, "Include", "VQuant", "Trading", "GridManager.mqh"))
        and os.path.exists(os.path.join(mql5_root, "V_Capital_OOP.mq5"))
    )
    print("  -> [OK] VQuant MQL5 OOP files verified." if ea_ok else "  -> [WARN] Missing MQL5 files.")

    print("\n[5/5] Backtest Tear-Sheet:")
    report_file = os.path.join(DATA_DIR, "backtest_report_XAUUSD.html")
    if os.path.exists(report_file):
        print(f"  -> [OK] Tear-Sheet available: {report_file}")
    else:
        print("  -> [INFO] Not generated yet. Run Menu [4] to execute AI vs Baseline backtest.")
    print("=" * 72)


def start_web_dashboard() -> None:
    clear_screen()
    print("=" * 72)
    print(f"  VQUANT PORTAL v5.0 — http://{settings.web_host}:{settings.web_port}")
    print("=" * 72)
    try:
        import uvicorn
        uvicorn.run("src.web.app:app", host=settings.web_host, port=settings.web_port, reload=False)
    except KeyboardInterrupt:
        print("\n[Web] Portal stopped.")


def run_ai_trader_cli() -> None:
    clear_screen()
    engine = AIEngine(SYMBOL)
    engine.initialize()
    engine.load_model(auto_train_if_incompatible=True)
    engine.setup_pattern_matcher()
    trader = AITrader(ai_engine=engine)
    trader.set_enabled(True)
    print("=" * 72)
    print("  VQUANT AI TRADER — SINGLE STEP / PAPER EXECUTION CHECK")
    print("=" * 72)
    out = trader.step()
    st = out["trader"]
    acc = st["account"]
    pred = out.get("prediction") or {}
    print(f"  AI Signal  : {pred.get('display_signal', 'N/A')} (Conf: {pred.get('confidence', 0)*100:.1f}%)")
    print(f"  Action     : {out.get('action')}")
    print(f"  Balance    : ${acc['balance']:,.2f} | Equity: ${acc['equity']:,.2f} | Open: {acc['open_positions_count']}")
    print(f"  Reason     : {pred.get('reason', '')}")
    engine.shutdown()


def main_loop() -> None:
    clear_screen()
    engine = AIEngine(SYMBOL)

    while True:
        print("==================================================================")
        print("      VQUANT 5.0 — INSTITUTIONAL QUANTITATIVE AI ECOSYSTEM        ")
        print("   Author: Nguyen Manh Cuong _ B22DCCN099 (FIT 1 - PTIT)          ")
        print("==================================================================")
        print("   [CONTROL CENTER]")
        print("   1. Start AI Engine (Live Inference & MT5 IPC Bridge)           ")
        print("   2. Start Sentinel 24/7 (News Watchdog + AI Auto-Trader)        ")
        print("   3. Train AI Model (24 Stationary Features + Purged OOS Split)  ")
        print("   4. Run Backtest Lab (EMA Baseline vs Pure AI vs AI Hybrid)     ")
        print("   5. Launch Web Management Portal (FastAPI + Lightweight Charts) ")
        print("   6. Execute 1 AI Trader Step (Paper / MT5_IPC Console)          ")
        print("   7. Start Telegram Remote Bot                                   ")
        print("   8. System Health Diagnostics                                   ")
        print("   9. Academic Benchmark Suite (5-Fold Purged Walk-Forward CV)    ")
        print("   0. Exit                                                        ")
        print("==================================================================")

        choice = input("\n[System] Select option (0-9): ").strip()

        if choice == "1":
            clear_screen()
            if engine.initialize():
                engine.run_loop()
                engine.shutdown()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "2":
            clear_screen()
            Sentinel247(cycle_seconds=20, enable_auto_trade=True).run_247()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "3":
            clear_screen()
            if engine.initialize():
                meta = engine.train_model()
                print("\nOOS Metrics:", meta.get("oos_metrics", {}).get("classification_report", ""))
                engine.shutdown()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "4":
            clear_screen()
            execute_backtest(compare=True)
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "5":
            start_web_dashboard()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "6":
            run_ai_trader_cli()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "7":
            clear_screen()
            bot_path = os.path.join(os.path.dirname(__file__), "bot", "telegram_bot.py")
            os.system(f"{sys.executable} {bot_path}")
            clear_screen()
        elif choice == "8":
            run_diagnostics()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "9":
            clear_screen()
            from src.models.benchmark_models import run_benchmark
            run_benchmark()
            input("\nPress Enter to return...")
            clear_screen()
        elif choice == "0":
            print("\n[System] Goodbye.")
            break
        else:
            print("\nInvalid selection.")
            time.sleep(1)
            clear_screen()


if __name__ == "__main__":
    main_loop()
