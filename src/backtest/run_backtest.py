# -*- coding: utf-8 -*-
"""
Script: Execute Full AI vs Baseline Quantitative Backtest & Tear-Sheet
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System
"""

import os
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.backtest.engine import QuantBacktester
from src.backtest.report import generate_html_report
from src.core.types import BacktestConfig


def main(compare: bool = True) -> str:
    print("=" * 74)
    print("  VQUANT QUANTITATIVE BACKTEST ENGINE — AI vs BASELINE EVALUATION")
    print("=" * 74)

    t0 = time.time()
    cfg = BacktestConfig(
        strategy="supertrend_ai",
        timeframe="H4",
        initial_balance=10000.0,
        tp_points=0,
        sl_points=0,
        supertrend_period=10,
        supertrend_multiplier=3.0,
        max_bars=1500,
        dd_cutoff_percent=25.0,
        use_intraday_hl=True,
    )

    if compare:
        comp = QuantBacktester.run_comparison(cfg)
        elapsed = time.time() - t0
        print(f"\n>> Completed A/B/C Backtest in {elapsed:.2f}s:\n")
        print(f"{'Strategy':<30} | {'Return':>9} | {'Sharpe':>6} | {'MaxDD':>7} | {'PF':>5} | {'Trades':>6}")
        print("-" * 74)
        for key, res in comp["strategies"].items():
            m = res["metrics"]
            print(
                f"{res['strategy_display']:<30} | {m['return_pct']:>+8.2f}% | "
                f"{m['sharpe_ratio']:>6.2f} | {m['max_drawdown_pct']:>6.2f}% | "
                f"{m['profit_factor']:>5.2f} | {m['total_trades']:>6d}"
            )
        primary = comp["strategies"]["supertrend_ai"]
        report_file = generate_html_report(primary, "backtest_report_XAUUSD.html", comparison_results=comp)
    else:
        bt = QuantBacktester(config=cfg)
        primary = bt.run()
        report_file = generate_html_report(primary, "backtest_report_XAUUSD.html")

    print(f"\n>> Interactive Tear-Sheet saved: {report_file}")
    print("=" * 74)
    return report_file


if __name__ == "__main__":
    main()
