# -*- coding: utf-8 -*-
"""
Module: Institutional Quantitative Performance Metrics
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Fixes applied:
- Timeframe-aware annualization (M15 / H1 / H4 / D1 on 23h x 252 trading days for Gold).
- True CAGR computed from elapsed timeline duration.
- True Calmar Ratio = CAGR (%) / Max Drawdown (%).
- Sortino Ratio uses target downside semi-deviation relative to MAR = 0.
- Adds Expectancy ($) and Recovery Factor.
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd

BARS_PER_YEAR = {
    "M15": 23 * 4 * 252,   # 23,184 bars/yr
    "H1": 23 * 252,        # 5,796 bars/yr
    "H4": 6 * 252,         # 1,512 bars/yr
    "D1": 252,
}


def calculate_metrics(
    trades: List[Dict[str, Any]],
    equity_history: List[Dict[str, Any]],
    initial_capital: float = 10000.0,
    risk_free_rate: float = 0.04,
    timeframe: str = "M15",
) -> Dict[str, Any]:
    """Compute institutional risk-adjusted performance metrics for a backtest run."""
    if not equity_history:
        equity_df = pd.DataFrame([
            {"time": pd.Timestamp.now(), "equity": initial_capital, "balance": initial_capital}
        ])
    else:
        equity_df = pd.DataFrame(equity_history)

    equity_series = equity_df["equity"].astype(float).values
    final_equity = float(equity_series[-1]) if len(equity_series) > 0 else float(initial_capital)
    net_profit = final_equity - initial_capital
    return_pct = (net_profit / initial_capital) * 100.0 if initial_capital > 0 else 0.0

    # Peak-to-trough Drawdown
    peak = np.maximum.accumulate(equity_series)
    drawdowns = peak - equity_series
    drawdown_pcts = np.where(peak > 0, (drawdowns / peak) * 100.0, 0.0)
    max_dd_usd = float(np.max(drawdowns)) if len(drawdowns) > 0 else 0.0
    max_dd_pct = float(np.max(drawdown_pcts)) if len(drawdown_pcts) > 0 else 0.0

    # Elapsed years for CAGR
    years = 0.0
    if len(equity_df) >= 2 and "time" in equity_df.columns:
        try:
            t0 = pd.to_datetime(equity_df["time"].iloc[0])
            t1 = pd.to_datetime(equity_df["time"].iloc[-1])
            days = max((t1 - t0).total_seconds() / 86400.0, 1.0)
            years = days / 365.25
        except Exception:
            years = 0.0

    if years > 0.02 and final_equity > 0 and initial_capital > 0:
        cagr_pct = ((final_equity / initial_capital) ** (1.0 / years) - 1.0) * 100.0
        cagr_pct = float(np.clip(cagr_pct, -99.9, 999.0))
    else:
        cagr_pct = return_pct

    # Trade Analytics
    trades_df = pd.DataFrame(trades) if trades else pd.DataFrame()
    total_trades = len(trades_df)
    if total_trades > 0 and "pnl" in trades_df.columns:
        pnl_series = trades_df["pnl"].astype(float).values
        wins = pnl_series[pnl_series > 0]
        losses = pnl_series[pnl_series <= 0]

        n_wins = int(len(wins))
        n_losses = int(len(losses))
        win_rate = (n_wins / total_trades) * 100.0

        gross_profit = float(np.sum(wins)) if n_wins > 0 else 0.0
        gross_loss = float(abs(np.sum(losses))) if n_losses > 0 else 0.0
        profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (99.0 if gross_profit > 0 else 1.0)

        avg_trade = float(np.mean(pnl_series))
        avg_win = float(np.mean(wins)) if n_wins > 0 else 0.0
        avg_loss = float(np.mean(losses)) if n_losses > 0 else 0.0
        payoff_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else 1.0
        max_win = float(np.max(wins)) if n_wins > 0 else 0.0
        max_loss = float(np.min(losses)) if n_losses > 0 else 0.0
        expectancy = (win_rate / 100.0) * avg_win + (1.0 - win_rate / 100.0) * avg_loss
    else:
        n_wins = n_losses = 0
        win_rate = 0.0
        gross_profit = gross_loss = 0.0
        profit_factor = 1.0
        avg_trade = avg_win = avg_loss = max_win = max_loss = expectancy = 0.0
        payoff_ratio = 1.0

    # Risk-Adjusted Returns (Sharpe, Sortino, Calmar, Recovery Factor)
    steps_per_year = BARS_PER_YEAR.get(str(timeframe).upper(), BARS_PER_YEAR["M15"])
    if len(equity_series) > 2:
        prev_eq = np.where(equity_series[:-1] > 1e-8, equity_series[:-1], 1.0)
        returns = np.diff(equity_series) / prev_eq
        mean_ret = float(np.mean(returns))
        std_ret = float(np.std(returns, ddof=1))

        annual_factor = np.sqrt(steps_per_year)
        rf_per_step = risk_free_rate / steps_per_year

        sharpe_ratio = float(((mean_ret - rf_per_step) / std_ret) * annual_factor) if std_ret > 1e-9 else 0.0

        downside = np.minimum(returns, 0.0)
        downside_dev = float(np.sqrt(np.mean(downside ** 2)))
        sortino_ratio = (
            float(((mean_ret - rf_per_step) / downside_dev) * annual_factor)
            if downside_dev > 1e-9
            else sharpe_ratio
        )
        calmar_ratio = float(cagr_pct / max_dd_pct) if max_dd_pct > 1e-4 else float(cagr_pct)
    else:
        sharpe_ratio = sortino_ratio = calmar_ratio = 0.0

    recovery_factor = float(net_profit / max_dd_usd) if max_dd_usd > 1e-4 else 0.0

    return {
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(final_equity, 2),
        "net_profit": round(net_profit, 2),
        "return_pct": round(return_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "total_trades": total_trades,
        "winning_trades": n_wins,
        "losing_trades": n_losses,
        "win_rate_pct": round(win_rate, 2),
        "profit_factor": round(profit_factor, 2),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "sharpe_ratio": round(sharpe_ratio, 2),
        "sortino_ratio": round(sortino_ratio, 2),
        "calmar_ratio": round(calmar_ratio, 2),
        "recovery_factor": round(recovery_factor, 2),
        "expectancy_usd": round(expectancy, 2),
        "avg_trade_pnl": round(avg_trade, 2),
        "payoff_ratio": round(payoff_ratio, 2),
        "max_win": round(max_win, 2),
        "max_loss": round(max_loss, 2),
    }
