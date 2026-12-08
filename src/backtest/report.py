# -*- coding: utf-8 -*-
"""
Module: Institutional HTML Tear-Sheet & Visual Reporting Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Styled with VQuant OLED Dark Design System tokens (#020617, #0E1223, #22C55E, #EF4444, Fira Code + Fira Sans).
"""

import os
from typing import Any, Dict, Optional

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.config import DATA_DIR


def generate_html_report(
    backtest_results: Dict[str, Any],
    output_filename: str = "backtest_report_XAUUSD.html",
    comparison_results: Optional[Dict[str, Any]] = None,
) -> str:
    """Render an interactive Plotly HTML tear-sheet (with optional A/B strategy comparison)."""
    metrics = backtest_results["metrics"]
    equity_data = backtest_results["equity_curve"]
    trades_data = backtest_results["trades"]
    strat_title = backtest_results.get("strategy_display", "VQuant AI Hybrid Grid")

    df_equity = pd.DataFrame(equity_data)
    df_trades = pd.DataFrame(trades_data)
    output_path = os.path.join(DATA_DIR, output_filename)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        subplot_titles=(
            f"Cumulative Equity & Strategy Trajectory ($ USD) — {strat_title}",
            "Underwater Drawdown Exposure (%)",
        ),
        row_heights=[0.70, 0.30],
    )

    if not df_equity.empty:
        fig.add_trace(
            go.Scatter(
                x=df_equity["time"],
                y=df_equity["balance"],
                mode="lines",
                name="Realized Balance",
                line=dict(color="#38BDF8", width=2),
            ),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=df_equity["time"],
                y=df_equity["equity"],
                mode="lines",
                name="Mark-to-Market Equity",
                line=dict(color="#22C55E", width=1.8),
                fill="tonexty",
                fillcolor="rgba(34, 197, 94, 0.06)",
            ),
            row=1,
            col=1,
        )

        # Optional overlay of baseline equity curve if A/B comparison provided
        if comparison_results and "ema_baseline" in comparison_results.get("strategies", {}):
            base_eq = pd.DataFrame(comparison_results["strategies"]["ema_baseline"]["equity_curve"])
            if not base_eq.empty:
                fig.add_trace(
                    go.Scatter(
                        x=base_eq["time"],
                        y=base_eq["equity"],
                        mode="lines",
                        name="EMA Baseline Equity",
                        line=dict(color="#94A3B8", width=1.4, dash="dot"),
                    ),
                    row=1,
                    col=1,
                )

        peak_equity = df_equity["equity"].cummax()
        dd_pct = ((df_equity["equity"] - peak_equity) / peak_equity.replace(0, 1)) * 100.0
        fig.add_trace(
            go.Scatter(
                x=df_equity["time"],
                y=dd_pct,
                mode="lines",
                name="Drawdown %",
                line=dict(color="#EF4444", width=1.5),
                fill="tozeroy",
                fillcolor="rgba(239, 68, 68, 0.16)",
            ),
            row=2,
            col=1,
        )

    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="#0E1223",
        plot_bgcolor="#020617",
        font=dict(family="Fira Sans, -apple-system, sans-serif", color="#94A3B8"),
        hovermode="x unified",
        height=620,
        margin=dict(l=48, r=32, t=50, b=36),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            bgcolor="rgba(14, 18, 35, 0.9)",
            bordercolor="#334155",
            borderwidth=1,
            font=dict(size=11),
        ),
    )
    fig.update_yaxes(title_text="Capital ($ USD)", row=1, col=1, gridcolor="#1E293B")
    fig.update_yaxes(title_text="Drawdown (%)", row=2, col=1, gridcolor="#1E293B")
    fig.update_xaxes(gridcolor="#1E293B")
    chart_html = fig.to_html(full_html=False, include_plotlyjs="cdn")

    buy_count = int((df_trades["type"] == "BUY").sum()) if not df_trades.empty else 0
    sell_count = int((df_trades["type"] == "SELL").sum()) if not df_trades.empty else 0
    total_trades_count = len(df_trades) if not df_trades.empty else 0

    rows_html = []
    if not df_trades.empty:
        for _, tr in df_trades.tail(300).iterrows():
            pnl_val = float(tr["pnl"])
            pnl_color = "#22C55E" if pnl_val >= 0 else "#EF4444"
            tr_type = str(tr["type"]).upper()
            is_buy = tr_type == "BUY"
            badge_bg = "rgba(34, 197, 94, 0.12)" if is_buy else "rgba(239, 68, 68, 0.12)"
            badge_color = "#22C55E" if is_buy else "#EF4444"
            rows_html.append(
                f"<tr class='trade-item' data-type='{tr_type}'>"
                f"<td class='mono muted'>#{tr['ticket']}</td>"
                f"<td class='muted'>{str(tr['open_time'])[:19]}</td>"
                f"<td><span class='badge' style='background:{badge_bg};color:{badge_color};'>{tr_type}</span></td>"
                f"<td class='mono'>{float(tr['lot']):.2f}</td>"
                f"<td class='mono'>${float(tr['open_price']):.2f}</td>"
                f"<td class='mono'>${float(tr['close_price']):.2f}</td>"
                f"<td class='mono' style='color:{pnl_color};font-weight:600;'>{pnl_val:+,.2f} USD</td>"
                f"<td class='muted'>{tr['reason']}</td>"
                f"</tr>"
            )
    else:
        rows_html.append(
            "<tr><td colspan='8' style='text-align:center;color:#94A3B8;padding:32px;'>No closed trades during period.</td></tr>"
        )

    table_rows = "\n".join(rows_html)
    net_color = "#22C55E" if metrics["net_profit"] >= 0 else "#EF4444"

    full_html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>VQuant Quantitative Tear-Sheet — {strat_title}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500;600;700&family=Fira+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg: #020617; --card: #0E1223; --muted-bg: #1A1E2F; --border: #334155;
      --fg: #F8FAFC; --muted: #94A3B8; --accent: #22C55E; --danger: #EF4444; --info: #38BDF8;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: var(--bg); color: var(--fg); font-family: 'Fira Sans', sans-serif; padding: 28px 32px; line-height: 1.5; }}
    .mono {{ font-family: 'Fira Code', monospace; font-variant-numeric: tabular-nums; }}
    .muted {{ color: var(--muted); }}
    .header {{ display:flex; justify-content:space-between; align-items:flex-end; border-bottom:1px solid var(--border); padding-bottom:18px; margin-bottom:24px; flex-wrap:wrap; gap:12px; }}
    h1 {{ font-family:'Fira Code', monospace; font-size:20px; letter-spacing:-0.02em; }}
    .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(195px, 1fr)); gap:12px; margin-bottom:24px; }}
    .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }}
    .kpi-label {{ font-size:11px; text-transform:uppercase; letter-spacing:0.06em; color:var(--muted); margin-bottom:6px; }}
    .kpi-val {{ font-family:'Fira Code', monospace; font-size:22px; font-weight:700; margin-bottom:4px; }}
    .kpi-sub {{ font-size:12px; color:var(--muted); }}
    .panel {{ background:var(--card); border:1px solid var(--border); border-radius:10px; overflow:hidden; margin-bottom:24px; }}
    .panel-head {{ display:flex; justify-content:space-between; align-items:center; padding:12px 18px; border-bottom:1px solid var(--border); background:var(--muted-bg); }}
    table {{ width:100%; border-collapse:collapse; font-size:13px; }}
    th {{ text-align:left; padding:10px 16px; font-size:11px; text-transform:uppercase; color:var(--muted); border-bottom:1px solid var(--border); }}
    td {{ padding:10px 16px; border-bottom:1px solid rgba(51,65,85,0.45); }}
    tr.trade-item:hover td {{ background:var(--muted-bg); }}
    .badge {{ display:inline-block; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; font-family:'Fira Code', monospace; }}
    .seg {{ display:flex; gap:4px; }}
    .seg button {{ background:transparent; color:var(--muted); border:1px solid var(--border); padding:4px 10px; border-radius:6px; cursor:pointer; font-size:12px; }}
    .seg button.active {{ background:var(--accent); color:#020617; border-color:var(--accent); font-weight:600; }}
  </style>
</head>
<body>
  <div class="header">
    <div>
      <h1>VQUANT TEAR-SHEET // {strat_title.upper()}</h1>
      <div class="muted" style="font-size:13px;margin-top:4px;">Causal Out-of-Sample Quantitative Evaluation • XAU/USD</div>
    </div>
    <div class="mono muted" style="font-size:12px;">Author: Nguyễn Mạnh Cường (B22DCCN099) • PTIT</div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Net Profit</div>
      <div class="kpi-val" style="color:{net_color};">${metrics['net_profit']:+,.2f}</div>
      <div class="kpi-sub">Return: {metrics['return_pct']:+.2f}% | CAGR: {metrics.get('cagr_pct', 0):+.2f}%</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Sharpe / Sortino</div>
      <div class="kpi-val" style="color:#38BDF8;">{metrics['sharpe_ratio']:.2f}</div>
      <div class="kpi-sub">Sortino: {metrics['sortino_ratio']:.2f} | Calmar: {metrics['calmar_ratio']:.2f}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Max Drawdown</div>
      <div class="kpi-val" style="color:#EF4444;">{metrics['max_drawdown_pct']:.2f}%</div>
      <div class="kpi-sub">Peak-to-Trough: -${metrics['max_drawdown_usd']:,.2f}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Profit Factor</div>
      <div class="kpi-val" style="color:#F59E0B;">{metrics['profit_factor']:.2f}</div>
      <div class="kpi-sub">Expectancy: ${metrics.get('expectancy_usd', 0):+.2f} / trade</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Win Rate</div>
      <div class="kpi-val" style="color:#22C55E;">{metrics['win_rate_pct']:.1f}%</div>
      <div class="kpi-sub">{metrics['winning_trades']}W / {metrics['losing_trades']}L ({total_trades_count} total)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Final Equity</div>
      <div class="kpi-val">${metrics['final_equity']:,.2f}</div>
      <div class="kpi-sub">Initial: ${metrics['initial_capital']:,.2f} | {buy_count}L / {sell_count}S</div>
    </div>
  </div>

  <div class="panel">
    <div class="panel-head"><strong class="mono" style="font-size:13px;">EQUITY & DRAWDOWN CURVES</strong></div>
    <div style="padding:10px;">{chart_html}</div>
  </div>

  <div class="panel">
    <div class="panel-head">
      <strong class="mono" style="font-size:13px;">EXECUTION LEDGER (Latest {min(total_trades_count, 300)} / {total_trades_count})</strong>
      <div class="seg">
        <button id="b-ALL" class="active" onclick="flt('ALL')">All ({total_trades_count})</button>
        <button id="b-BUY" onclick="flt('BUY')">Long ({buy_count})</button>
        <button id="b-SELL" onclick="flt('SELL')">Short ({sell_count})</button>
      </div>
    </div>
    <div style="overflow-x:auto;">
      <table>
        <thead><tr><th>Ticket</th><th>Open Time</th><th>Side</th><th>Lot</th><th>Entry</th><th>Exit</th><th>PnL</th><th>Reason</th></tr></thead>
        <tbody>{table_rows}</tbody>
      </table>
    </div>
  </div>
  <script>
    function flt(t) {{
      document.querySelectorAll('.seg button').forEach(b => b.classList.remove('active'));
      const el = document.getElementById('b-' + t);
      if (el) el.classList.add('active');
      document.querySelectorAll('.trade-item').forEach(r => {{
        r.style.display = (t === 'ALL' || r.dataset.type === t) ? '' : 'none';
      }});
    }}
  </script>
</body>
</html>"""

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(full_html)
    return output_path
