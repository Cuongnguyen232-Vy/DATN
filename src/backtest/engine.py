# -*- coding: utf-8 -*-
"""
Module: Realistic Spot Gold (XAU/USD) Quantitative Backtesting Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)

Inspired by ZedTrade's TradFi simulation engine — built specifically for realistic XAU/USD testing:
- Contract spec: 1.00 lot = 100 oz ($1.00 price move = $100/lot), point = $0.01.
- Leverage & Margin Stop-Out (e.g., 1:500 leverage, 50% margin level stop-out).
- Real trading costs: Spread + Slippage + ECN Commission ($7/lot) + Overnight Swap (triple Wednesday).
- Lot sizing modes: FIXED_LOT | RISK_PCT | RISK_USD.
- Trading Session filter: ALL | LONDON_NY | LONDON | NEW_YORK | ASIAN (UTC).
- Conservative intrabar fill priority: Stop-Loss checked strictly BEFORE Take-Profit.
- Breakeven auto-move (+1R) & optional ATR Trailing Stop.
- SuperTrend daily BUY/SELL markers plotted directly on candlesticks + Monthly PnL Breakdown (YYYY-MM).
- Supports BOTH Local CSV Cache and Live Connected MT5 Gateway candles.
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.backtest.metrics import calculate_metrics
from src.backtest.strategies import BaseStrategy, create_strategy
from src.core.logger import get_logger
from src.core.types import BacktestConfig
from src.data.historical_loader import load_cached_data
from src.mt5.manager import mt5_manager

logger = get_logger("backtest.engine")


class BacktestPosition:
    """Simulated XAU/USD position with dynamic SL/TP, commission, swap, and margin tracking."""

    def __init__(
        self,
        ticket: int,
        pos_type: str,
        lot: float,
        open_price: float,
        open_time: Any,
        sl_price: Optional[float] = None,
        tp_price: Optional[float] = None,
        initial_risk_usd: float = 0.0,
        commission_usd: float = 0.0,
        ai_confidence: float = 0.0,
    ):
        self.ticket = ticket
        self.pos_type = pos_type
        self.lot = round(float(lot), 2)
        self.open_price = float(open_price)
        self.open_time = open_time
        self.sl_price = sl_price
        self.tp_price = tp_price
        self.initial_risk_usd = float(initial_risk_usd)
        self.commission_usd = float(commission_usd)
        self.swap_usd = 0.0
        self.be_moved = False
        self.ai_confidence = float(ai_confidence)

    def calc_gross_pnl(self, mark_price: float) -> float:
        if self.pos_type == "BUY":
            return (mark_price - self.open_price) * 100.0 * self.lot
        return (self.open_price - mark_price) * 100.0 * self.lot

    def calc_net_pnl(self, mark_price: float) -> float:
        return self.calc_gross_pnl(mark_price) - self.commission_usd + self.swap_usd

    def calc_margin(self, leverage: int) -> float:
        lev = max(1, int(leverage))
        return (self.lot * 100.0 * self.open_price) / lev


def _in_trading_session(ts: pd.Timestamp, session_filter: str) -> bool:
    sf = (session_filter or "ALL").upper()
    if sf == "ALL":
        return True
    hour = int(ts.hour)
    if sf == "LONDON_NY":
        return 7 <= hour < 21
    if sf == "LONDON":
        return 7 <= hour < 16
    if sf == "NEW_YORK":
        return 12 <= hour < 21
    if sf == "ASIAN":
        return 0 <= hour < 8
    return True


class QuantBacktester:
    """High-fidelity chronological XAU/USD backtesting engine."""

    def __init__(
        self,
        config: Optional[BacktestConfig] = None,
        initial_balance: float = 10000.0,
        tp_points: int = 0,
        sl_points: int = 0,
        base_grid_points: int = 1200,
        enable_atr_shield: bool = True,
        atr_multiplier: float = 1.8,
        spread_points: int = 18,
        dd_cutoff_percent: float = 25.0,
        strategy: str = "supertrend_ai",
    ):
        if config is not None:
            self.config = config
        else:
            self.config = BacktestConfig(
                strategy=strategy,
                initial_balance=initial_balance,
                tp_points=tp_points,
                sl_points=sl_points,
                base_grid_points=base_grid_points,
                enable_atr_shield=enable_atr_shield,
                atr_multiplier=atr_multiplier,
                spread_points=spread_points,
                dd_cutoff_percent=dd_cutoff_percent,
            )
        self.point_value = 0.01
        self.matrix_lots = [0.05, 0.05, 0.08, 0.10, 0.12, 0.15]
        self.matrix_caps = [0.40, 0.60, 0.60, 0.60, 0.50, 0.35]

    def _get_tier_dca_lot(self, current_volume: float) -> float:
        remaining = current_volume
        for idx, cap in enumerate(self.matrix_caps):
            if remaining < cap - 1e-4:
                return self.matrix_lots[idx]
            remaining -= cap
        return self.matrix_lots[-1]

    def _get_adaptive_grid_dist(self, atr_val: float, atr_threshold: float) -> int:
        grid = self.config.base_grid_points
        if self.config.enable_atr_shield and np.isfinite(atr_val) and atr_val > 0 and atr_threshold > 0:
            if atr_val > atr_threshold:
                grid = int(grid * self.config.atr_multiplier)
            elif atr_val < (atr_threshold * 0.5):
                grid = int(grid * 0.9)
        return grid

    def _compute_entry_lot(self, balance: float, cur_atr: float, sl_dist_price: float) -> float:
        cfg = self.config
        mode = (cfg.lot_mode or "FIXED_LOT").upper()
        if mode == "FIXED_LOT":
            lot = float(cfg.fixed_lot or 0.05)
        else:
            risk_usd = (
                max(10.0, balance * (float(cfg.risk_pct or 1.0) / 100.0))
                if mode == "RISK_PCT"
                else max(10.0, float(cfg.risk_usd or 100.0))
            )
            eff_sl_price = sl_dist_price if sl_dist_price > 0 else max(cur_atr * 2.0, 6.0)
            usd_per_lot_sl = eff_sl_price * 100.0
            lot = risk_usd / max(usd_per_lot_sl, 50.0)
        return round(max(0.01, min(5.0, lot)), 2)

    @staticmethod
    def _load_source_candles(cfg: BacktestConfig, tf: str) -> Tuple[pd.DataFrame, str]:
        src = (cfg.data_source or "local").strip()
        if src.startswith("mt5:"):
            gw_id = src.split(":", 1)[1].strip()
            req_bars = max(400, (cfg.max_bars or 1200) + 120)
            df_gw = mt5_manager.fetch_live_xau_candles(
                timeframe=tf,
                count=min(req_bars, 2000),
                gw_id=None if gw_id == "primary" else gw_id,
            )
            if df_gw is not None and len(df_gw) >= 120:
                return df_gw, f"MT5 Gateway ({gw_id})"
            logger.warning("MT5 Gateway candles unavailable for '%s' — falling back to local XAUUSD CSV.", src)

        df_local = load_cached_data(tf)
        if df_local is None or len(df_local) == 0:
            raise ValueError(f"Không tìm thấy dữ liệu nến XAU/USD ({tf}) để chạy backtest.")
        return df_local, f"Local CSV Cache (XAUUSD_{tf})"

    @staticmethod
    def _build_monthly_stats(closed_trades: List[Dict[str, Any]], initial_balance: float) -> List[Dict[str, Any]]:
        buckets: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "trades": 0, "wins": 0, "losses": 0, "gross_pnl": 0.0, "fees_usd": 0.0, "net_pnl": 0.0,
        })
        for tr in closed_trades:
            month_key = str(tr.get("close_time", ""))[:7] or "Unknown"
            b = buckets[month_key]
            b["trades"] += 1
            pnl = float(tr.get("pnl", 0.0))
            if pnl >= 0:
                b["wins"] += 1
            else:
                b["losses"] += 1
            b["gross_pnl"] += float(tr.get("gross_pnl", pnl))
            b["fees_usd"] += float(tr.get("commission", 0.0)) - float(tr.get("swap", 0.0))
            b["net_pnl"] += pnl

        out = []
        running_bal = float(initial_balance)
        for m in sorted(buckets.keys()):
            b = buckets[m]
            ret_pct = (b["net_pnl"] / running_bal * 100.0) if running_bal > 0 else 0.0
            running_bal += b["net_pnl"]
            out.append({
                "month": m,
                "trades": b["trades"],
                "wins": b["wins"],
                "losses": b["losses"],
                "win_rate_pct": round((b["wins"] / b["trades"] * 100.0) if b["trades"] else 0.0, 1),
                "gross_pnl": round(b["gross_pnl"], 2),
                "fees_usd": round(b["fees_usd"], 2),
                "net_pnl": round(b["net_pnl"], 2),
                "return_pct": round(ret_pct, 2),
            })
        return out

    def run(
        self,
        df_candles: Optional[pd.DataFrame] = None,
        timeframe: Optional[str] = None,
        strategy_obj: Optional[BaseStrategy] = None,
        ai_engine=None,
    ) -> Dict[str, Any]:
        """Run realistic chronological XAU/USD backtest simulation."""
        cfg = self.config
        tf = timeframe or cfg.timeframe
        source_label = f"Custom DataFrame ({tf})"

        if df_candles is None or len(df_candles) == 0:
            df_candles, source_label = self._load_source_candles(cfg, tf)

        df_full = df_candles.copy().reset_index(drop=True)
        warmup = 100
        if cfg.max_bars and cfg.max_bars > 0 and len(df_full) > (cfg.max_bars + warmup):
            df_full = df_full.tail(cfg.max_bars + warmup).reset_index(drop=True)

        strat = strategy_obj or create_strategy(
            cfg.strategy,
            min_prob=cfg.ai_min_prob,
            min_margin=cfg.ai_min_margin,
            st_period=cfg.supertrend_period,
            st_multiplier=cfg.supertrend_multiplier,
        )
        df = strat.prepare(df_full, ai_engine=ai_engine)

        # Causal ATR(14) & rolling ATR threshold
        prev_close = df["close"].shift(1)
        tr = pd.concat(
            [(df["high"] - df["low"]), (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
            axis=1,
        ).max(axis=1)
        df["atr"] = tr.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
        df["atr_threshold"] = df["atr"].rolling(window=300, min_periods=40).median() * 1.5

        if cfg.out_of_sample_only:
            metadata = getattr(strat, 'ai_metadata', None) or getattr(ai_engine, 'metadata', {})
            boundary = metadata.get('split_boundaries', {}).get('oos_available_from')
            if not boundary:
                raise ValueError('Không có mốc ngoài mẫu của mô hình. Huấn luyện lại và lưu split_boundaries trước khi chạy OOS.')
            cutoff = pd.Timestamp(boundary)
            start_idx = max(warmup, int(pd.to_datetime(df['time']).searchsorted(cutoff)))
            if start_idx >= len(df) - 15:
                raise ValueError('Không đủ dữ liệu sau mốc ngoài mẫu; không tự chuyển về dữ liệu huấn luyện.')
        else:
            start_idx = min(warmup, max(20, len(df) // 5))
        if not cfg.out_of_sample_only and start_idx >= len(df) - 15:
            start_idx = max(15, len(df) // 4)

        balance = float(cfg.initial_balance)
        open_buys: List[BacktestPosition] = []
        open_sells: List[BacktestPosition] = []
        closed_trades: List[Dict[str, Any]] = []
        equity_curve: List[Dict[str, Any]] = []
        trade_markers: List[Dict[str, Any]] = []
        ticket_seq = 1000

        spread_val = cfg.spread_points * self.point_value
        slip_val = cfg.slippage_points * self.point_value
        leverage = max(1, int(cfg.leverage or 500))
        stop_out_pct = max(0.0, float(cfg.stop_out_level_pct or 50.0))
        comm_per_lot = max(0.0, float(cfg.commission_per_lot or 0.0))

        max_orders = 1 if strat.flip_on_opposite else min(cfg.max_grid_orders, len(self.matrix_lots))
        allow_flip = cfg.flip_on_opposite_signal and strat.flip_on_opposite
        effective_tp_points = cfg.tp_points if (cfg.tp_points > 0 or strat.flip_on_opposite) else 1000
        tp_dist = effective_tp_points * self.point_value if effective_tp_points > 0 else 0.0
        sl_dist = cfg.sl_points * self.point_value if cfg.sl_points > 0 else 0.0

        total_commission_usd = 0.0
        total_swap_usd = 0.0
        peak_margin_usd = 0.0
        stopped_out = False
        prev_day: Optional[str] = None

        def _ts(val: Any) -> int:
            return int(pd.Timestamp(val).timestamp())

        def _close_pos(p: BacktestPosition, fill_px: float, cur_time: Any, reason: str) -> None:
            nonlocal balance, total_commission_usd, total_swap_usd
            gross = p.calc_gross_pnl(fill_px)
            net = gross - p.commission_usd + p.swap_usd
            total_commission_usd += p.commission_usd
            total_swap_usd += p.swap_usd
            balance += net
            closed_trades.append({
                "ticket": p.ticket,
                "type": p.pos_type,
                "lot": p.lot,
                "open_price": round(p.open_price, 2),
                "close_price": round(fill_px, 2),
                "open_time": str(p.open_time)[:19],
                "close_time": str(cur_time)[:19],
                "gross_pnl": round(gross, 2),
                "commission": round(p.commission_usd, 2),
                "swap": round(p.swap_usd, 2),
                "pnl": round(net, 2),
                "reason": reason,
                "ai_confidence": round(p.ai_confidence, 3),
            })

        def _close_basket(positions: List[BacktestPosition], fill_px: float, cur_time: Any, reason: str) -> None:
            for p in positions:
                _close_pos(p, fill_px, cur_time, reason)
            positions.clear()

        for i in range(start_idx, len(df)):
            row = df.iloc[i]
            cur_ts = pd.Timestamp(row["time"])
            cur_time = row["time"]
            cur_day = cur_ts.strftime("%Y-%m-%d")
            cur_close = float(row["close"])
            cur_high = float(row["high"])
            cur_low = float(row["low"])
            cur_atr = float(row["atr"]) if pd.notna(row["atr"]) else 4.0
            atr_thresh = float(row["atr_threshold"]) if pd.notna(row["atr_threshold"]) else cur_atr * 1.5

            bid = cur_close
            ask = cur_close + spread_val
            worst_bid = cur_low if cfg.use_intraday_hl else bid
            worst_ask = (cur_high + spread_val) if cfg.use_intraday_hl else ask
            best_bid = cur_high if cfg.use_intraday_hl else bid
            best_ask = (cur_low + spread_val) if cfg.use_intraday_hl else ask

            # STEP -1: Overnight Swap Rollover (UTC midnight crossover, triple swap on Wednesday)
            if cfg.simulate_swap and prev_day is not None and cur_day != prev_day:
                swap_mult = 3.0 if cur_ts.weekday() == 3 else 1.0  # Wed -> Thu rollover
                for p in open_buys:
                    p.swap_usd += cfg.swap_long_usd * p.lot * swap_mult
                for p in open_sells:
                    p.swap_usd += cfg.swap_short_usd * p.lot * swap_mult
            prev_day = cur_day

            # STEP 0: Margin Stop-Out (50%) & Hard Drawdown Circuit Breaker
            total_margin = sum(p.calc_margin(leverage) for p in open_buys) + sum(p.calc_margin(leverage) for p in open_sells)
            peak_margin_usd = max(peak_margin_usd, total_margin)
            worst_floating = (
                sum(p.calc_net_pnl(worst_bid) for p in open_buys)
                + sum(p.calc_net_pnl(worst_ask) for p in open_sells)
            )
            worst_equity = balance + worst_floating

            if total_margin > 0 and (worst_equity / total_margin * 100.0) <= stop_out_pct:
                if open_buys:
                    _close_basket(open_buys, worst_bid - slip_val, cur_time, "Margin Stop-Out (50%)")
                if open_sells:
                    _close_basket(open_sells, worst_ask + slip_val, cur_time, "Margin Stop-Out (50%)")
                stopped_out = True
            elif balance > 0 and worst_floating < 0 and (abs(worst_floating) / balance) * 100.0 >= cfg.dd_cutoff_percent:
                if open_buys:
                    _close_basket(open_buys, worst_bid - slip_val, cur_time, "DD Circuit Breaker")
                if open_sells:
                    _close_basket(open_sells, worst_ask + slip_val, cur_time, "DD Circuit Breaker")

            # STEP 1: Conservative Intrabar Exits — SL strictly BEFORE TP!
            still_buys: List[BacktestPosition] = []
            for p in open_buys:
                # Optional Breakeven & ATR Trailing SL updates
                if cfg.move_sl_to_be and not p.be_moved and p.sl_price is not None:
                    r_dist = abs(p.open_price - p.sl_price)
                    if r_dist > 0 and best_bid >= p.open_price + r_dist:
                        p.sl_price = round(p.open_price + spread_val * 0.5, 2)
                        p.be_moved = True
                if cfg.trailing_atr_mult > 0 and cur_atr > 0:
                    trail_sl = round(best_bid - cfg.trailing_atr_mult * cur_atr, 2)
                    if p.sl_price is None or trail_sl > p.sl_price:
                        p.sl_price = trail_sl

                if p.sl_price is not None and worst_bid <= p.sl_price:
                    _close_pos(p, min(worst_bid, p.sl_price) - slip_val, cur_time, "Breakeven/Trail SL" if p.be_moved else "Stop Loss")
                elif p.tp_price is not None and best_bid >= p.tp_price:
                    _close_pos(p, min(best_bid, p.tp_price) - slip_val, cur_time, "Take Profit")
                else:
                    still_buys.append(p)
            open_buys = still_buys

            still_sells: List[BacktestPosition] = []
            for p in open_sells:
                if cfg.move_sl_to_be and not p.be_moved and p.sl_price is not None:
                    r_dist = abs(p.sl_price - p.open_price)
                    if r_dist > 0 and best_ask <= p.open_price - r_dist:
                        p.sl_price = round(p.open_price - spread_val * 0.5, 2)
                        p.be_moved = True
                if cfg.trailing_atr_mult > 0 and cur_atr > 0:
                    trail_sl = round(best_ask + cfg.trailing_atr_mult * cur_atr, 2)
                    if p.sl_price is None or trail_sl < p.sl_price:
                        p.sl_price = trail_sl

                if p.sl_price is not None and worst_ask >= p.sl_price:
                    _close_pos(p, max(worst_ask, p.sl_price) + slip_val, cur_time, "Breakeven/Trail SL" if p.be_moved else "Stop Loss")
                elif p.tp_price is not None and best_ask <= p.tp_price:
                    _close_pos(p, max(best_ask, p.tp_price) + slip_val, cur_time, "Take Profit")
                else:
                    still_sells.append(p)
            open_sells = still_sells

            # STEP 2: Strategy Signal Entry (respects Session Filter & Free Margin!)
            entry_dir = strat.get_entry_signal(row)
            ai_conf = float(row.get("ai_confidence", 0.60))

            if allow_flip:
                if entry_dir == "BUY" and open_sells:
                    _close_basket(open_sells, ask + slip_val, cur_time, "SuperTrend Flip")
                elif entry_dir == "SELL" and open_buys:
                    _close_basket(open_buys, bid - slip_val, cur_time, "SuperTrend Flip")

            if not stopped_out and balance > 50.0 and _in_trading_session(cur_ts, cfg.session_filter):
                if entry_dir == "BUY" and not open_buys and not open_sells:
                    entry_px = ask + slip_val
                    lot = self._compute_entry_lot(balance, cur_atr, sl_dist)
                    req_margin = (lot * 100.0 * entry_px) / leverage
                    if req_margin < balance * 0.85:
                        ticket_seq += 1
                        pos_sl = round(entry_px - sl_dist, 2) if sl_dist > 0 else None
                        pos_tp = round(entry_px + tp_dist, 2) if tp_dist > 0 else None
                        open_buys.append(
                            BacktestPosition(
                                ticket_seq, "BUY", lot, entry_px, cur_time,
                                sl_price=pos_sl, tp_price=pos_tp,
                                commission_usd=comm_per_lot * lot, ai_confidence=ai_conf,
                            )
                        )
                        trade_markers.append({
                            "time": _ts(cur_time),
                            "position": "belowBar",
                            "color": "#22C55E",
                            "shape": "arrowUp",
                            "text": f"BUY {lot:.2f} @{entry_px:.1f}",
                        })
                elif entry_dir == "SELL" and not open_sells and not open_buys:
                    entry_px = bid - slip_val
                    lot = self._compute_entry_lot(balance, cur_atr, sl_dist)
                    req_margin = (lot * 100.0 * entry_px) / leverage
                    if req_margin < balance * 0.85:
                        ticket_seq += 1
                        pos_sl = round(entry_px + sl_dist, 2) if sl_dist > 0 else None
                        pos_tp = round(entry_px - tp_dist, 2) if tp_dist > 0 else None
                        open_sells.append(
                            BacktestPosition(
                                ticket_seq, "SELL", lot, entry_px, cur_time,
                                sl_price=pos_sl, tp_price=pos_tp,
                                commission_usd=comm_per_lot * lot, ai_confidence=ai_conf,
                            )
                        )
                        trade_markers.append({
                            "time": _ts(cur_time),
                            "position": "aboveBar",
                            "color": "#EF4444",
                            "shape": "arrowDown",
                            "text": f"SELL {lot:.2f} @{entry_px:.1f}",
                        })

            # STEP 3: Optional DCA Grid Addition (for Grid strategies with max_orders > 1)
            if not stopped_out and max_orders > 1:
                grid_dist_val = self._get_adaptive_grid_dist(cur_atr, atr_thresh) * self.point_value
                if open_buys and len(open_buys) < max_orders and (open_buys[-1].open_price - bid) >= grid_dist_val:
                    next_lot = self._get_tier_dca_lot(sum(p.lot for p in open_buys))
                    entry_px = ask + slip_val
                    ticket_seq += 1
                    open_buys.append(
                        BacktestPosition(
                            ticket_seq, "BUY", next_lot, entry_px, cur_time,
                            sl_price=round(entry_px - sl_dist, 2) if sl_dist > 0 else None,
                            tp_price=round(entry_px + tp_dist, 2) if tp_dist > 0 else None,
                            commission_usd=comm_per_lot * next_lot, ai_confidence=ai_conf,
                        )
                    )
                if open_sells and len(open_sells) < max_orders and (ask - open_sells[-1].open_price) >= grid_dist_val:
                    next_lot = self._get_tier_dca_lot(sum(p.lot for p in open_sells))
                    entry_px = bid - slip_val
                    ticket_seq += 1
                    open_sells.append(
                        BacktestPosition(
                            ticket_seq, "SELL", next_lot, entry_px, cur_time,
                            sl_price=round(entry_px + sl_dist, 2) if sl_dist > 0 else None,
                            tp_price=round(entry_px - tp_dist, 2) if tp_dist > 0 else None,
                            commission_usd=comm_per_lot * next_lot, ai_confidence=ai_conf,
                        )
                    )

            # STEP 4: Equity Snapshot
            floating_pnl = sum(p.calc_net_pnl(bid) for p in open_buys) + sum(p.calc_net_pnl(ask) for p in open_sells)
            cur_equity = balance + floating_pnl
            equity_curve.append({
                "time": str(cur_time)[:19],
                "balance": round(balance, 2),
                "equity": round(cur_equity, 2),
                "open_lots": round(sum(p.lot for p in open_buys) + sum(p.lot for p in open_sells), 2),
                "drawdown": round(max(0.0, balance - cur_equity), 2),
            })

        # Close remaining positions at end of period
        if len(df) > start_idx:
            last_row = df.iloc[-1]
            last_close = float(last_row["close"])
            if open_buys:
                _close_basket(open_buys, last_close, last_row["time"], "End of Period")
            if open_sells:
                _close_basket(open_sells, last_close + spread_val, last_row["time"], "End of Period")

        metrics = calculate_metrics(closed_trades, equity_curve, cfg.initial_balance, timeframe=tf)
        metrics["total_commission_usd"] = round(total_commission_usd, 2)
        metrics["total_swap_usd"] = round(total_swap_usd, 2)
        metrics["peak_margin_usd"] = round(peak_margin_usd, 2)
        metrics["stopped_out"] = stopped_out
        metrics["leverage"] = leverage
        metrics["session_filter"] = cfg.session_filter
        metrics["data_source_used"] = source_label

        monthly_stats = self._build_monthly_stats(closed_trades, cfg.initial_balance)

        # Chart window (latest 400 bars)
        sim_df = df.iloc[start_idx:].tail(400)
        chart_candles = []
        supertrend_line = []
        min_chart_ts = _ts(sim_df["time"].iloc[0]) if not sim_df.empty else 0
        for _, r in sim_df.iterrows():
            t = _ts(r["time"])
            chart_candles.append({
                "time": t,
                "open": round(float(r["open"]), 2),
                "high": round(float(r["high"]), 2),
                "low": round(float(r["low"]), 2),
                "close": round(float(r["close"]), 2),
            })
            if pd.notna(r.get("supertrend")):
                supertrend_line.append({
                    "time": t,
                    "value": round(float(r["supertrend"]), 2),
                    "color": "#22C55E" if int(r.get("st_direction", 1)) == 1 else "#EF4444",
                })

        visible_markers = [m for m in trade_markers if m["time"] >= min_chart_ts]

        return {
            "strategy": strat.name,
            "strategy_display": strat.display_name,
            "config": cfg.to_dict(),
            "metrics": metrics,
            "monthly_stats": monthly_stats,
            "trades": closed_trades,
            "equity_curve": equity_curve,
            "chart_candles": chart_candles,
            "supertrend_line": supertrend_line,
            "trade_markers": visible_markers,
            "total_signals": len(trade_markers),
            "df_candles": df,
        }

    @classmethod
    def run_comparison(
        cls,
        base_config: Optional[BacktestConfig] = None,
        ai_engine=None,
    ) -> Dict[str, Any]:
        """Run head-to-head A/B/C comparison: SuperTrend vs SuperTrend + AI vs EMA Baseline."""
        cfg = base_config or BacktestConfig()
        df_candles, source_label = cls._load_source_candles(cfg, cfg.timeframe)

        results: Dict[str, Any] = {}
        for strat_name in ("supertrend", "supertrend_ai", "ema_baseline"):
            strat_cfg = BacktestConfig(**{**cfg.to_dict(), "strategy": strat_name})
            bt = cls(config=strat_cfg)
            res = bt.run(df_candles=df_candles, ai_engine=ai_engine)
            res["metrics"]["data_source_used"] = source_label
            results[strat_name] = {
                "strategy": res["strategy"],
                "strategy_display": res["strategy_display"],
                "metrics": res["metrics"],
                "monthly_stats": res["monthly_stats"],
                "trades_count": len(res["trades"]),
                "total_signals": res["total_signals"],
                "equity_curve": res["equity_curve"],
                "trades": res["trades"],
                "chart_candles": res["chart_candles"],
                "supertrend_line": res["supertrend_line"],
                "trade_markers": res["trade_markers"],
            }

        return {
            "timeframe": cfg.timeframe,
            "data_source_used": source_label,
            "out_of_sample_only": cfg.out_of_sample_only,
            "strategies": results,
        }
