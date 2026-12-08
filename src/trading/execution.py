# -*- coding: utf-8 -*-
"""
Module: XAU/USD Execution Backends (SQLite Paper Broker, Multi-MT5 HTTP Gateway, Legacy MT5 IPC)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)
"""

import os
import threading
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.config import COMMON_FILES_PATH
from src.core.logger import get_logger
from src.core.types import ClosedTradeRecord, PositionRecord, SignalType
from src.db.database import Database, db
from src.engine.ipc_bridge import IPCBridge
from src.mt5.manager import MT5GatewayManager, mt5_manager
from src.trading.market_guard import validate_quote

logger = get_logger("trading.execution")


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class BaseExecutionBackend(ABC):
    """Pluggable XAU/USD order execution backend interface."""

    @abstractmethod
    def open_position(
        self,
        symbol: str,
        side: str,
        lot: float,
        bid: float,
        ask: float,
        tp_points: int = 0,
        sl_points: int = 0,
        ai_confidence: float = 0.0,
        comment: str = "",
    ) -> PositionRecord:
        raise NotImplementedError

    @abstractmethod
    def close_position(
        self, ticket: int, bid: float, ask: float, reason: str = "Manual Close"
    ) -> Optional[ClosedTradeRecord]:
        raise NotImplementedError

    @abstractmethod
    def close_all(self, bid: float, ask: float, reason: str = "Close All") -> List[ClosedTradeRecord]:
        raise NotImplementedError

    @abstractmethod
    def get_open_positions(self) -> List[PositionRecord]:
        raise NotImplementedError

    @abstractmethod
    def get_closed_trades(self, limit: int = 100) -> List[ClosedTradeRecord]:
        raise NotImplementedError

    @abstractmethod
    def get_balance(self) -> float:
        raise NotImplementedError


class PaperExecutionBackend(BaseExecutionBackend):
    """
    Simulated XAU/USD brokerage backend backed 100% by SQLite (`paper_accounts`,
    `paper_positions`, `paper_closed_trades`) with spread, TP/SL triggers, and PnL ledger.
    """

    def __init__(self, initial_balance: float = 10000.0, database: Database = db):
        self.db = database
        self.point_value = 0.01
        self._lock = threading.RLock()
        self.initial_balance = float(initial_balance)
        self._ensure_account(initial_balance)

    def _ensure_account(self, initial_balance: float) -> None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT initial_balance FROM paper_accounts WHERE id = 'default'").fetchone()
            if not row:
                conn.execute(
                    "INSERT INTO paper_accounts (id, initial_balance, balance, ticket_seq, updated_at) VALUES (?, ?, ?, ?, ?)",
                    ("default", float(initial_balance), float(initial_balance), 5000, _now_str()),
                )
                self.initial_balance = float(initial_balance)
            else:
                self.initial_balance = float(row["initial_balance"])

    def reset(self, initial_balance: float = 10000.0) -> None:
        with self._lock, self.db.connect() as conn:
            self.initial_balance = float(initial_balance)
            conn.execute("DELETE FROM paper_positions")
            conn.execute("DELETE FROM paper_closed_trades")
            conn.execute(
                """
                INSERT INTO paper_accounts (id, initial_balance, balance, ticket_seq, updated_at)
                VALUES ('default', ?, ?, 5000, ?)
                ON CONFLICT(id) DO UPDATE SET
                    initial_balance = excluded.initial_balance,
                    balance = excluded.balance,
                    ticket_seq = 5000,
                    updated_at = excluded.updated_at
                """,
                (self.initial_balance, self.initial_balance, _now_str()),
            )

    def open_position(
        self,
        symbol: str,
        side: str,
        lot: float,
        bid: float,
        ask: float,
        tp_points: int = 0,
        sl_points: int = 0,
        ai_confidence: float = 0.0,
        comment: str = "",
    ) -> PositionRecord:
        side_u = side.upper()
        entry_px = ask if side_u == "BUY" else bid
        tp_price = None
        sl_price = None
        if tp_points > 0:
            delta = tp_points * self.point_value
            tp_price = round(entry_px + delta if side_u == "BUY" else entry_px - delta, 2)
        if sl_points > 0:
            delta = sl_points * self.point_value
            sl_price = round(entry_px - delta if side_u == "BUY" else entry_px + delta, 2)

        with self._lock, self.db.connect() as conn:
            row = conn.execute("SELECT ticket_seq FROM paper_accounts WHERE id = 'default'").fetchone()
            ticket = (int(row["ticket_seq"]) if row else 5000) + 1
            conn.execute(
                "UPDATE paper_accounts SET ticket_seq = ?, updated_at = ? WHERE id = 'default'",
                (ticket, _now_str()),
            )
            now_s = _now_str()
            pos = PositionRecord(
                ticket=ticket,
                symbol=symbol or "XAUUSD",
                side=side_u,
                lot=round(float(lot), 2),
                open_price=round(float(entry_px), 2),
                open_time=now_s,
                tp_price=tp_price,
                sl_price=sl_price,
                ai_confidence=round(float(ai_confidence), 4),
                comment=comment or "VQuant XAU Paper",
                gateway_name="Paper Broker (SQLite)",
            )
            conn.execute(
                """
                INSERT INTO paper_positions
                (ticket, symbol, side, lot, open_price, open_time, tp_price, sl_price, ai_confidence, comment)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pos.ticket, pos.symbol, pos.side, pos.lot, pos.open_price,
                    pos.open_time, pos.tp_price, pos.sl_price, pos.ai_confidence, pos.comment,
                ),
            )
            return pos

    def close_position(
        self, ticket: int, bid: float, ask: float, reason: str = "Manual Close"
    ) -> Optional[ClosedTradeRecord]:
        with self._lock, self.db.connect() as conn:
            row = conn.execute("SELECT * FROM paper_positions WHERE ticket = ?", (int(ticket),)).fetchone()
            if not row:
                return None
            pos = PositionRecord(
                ticket=int(row["ticket"]),
                symbol=row["symbol"],
                side=row["side"],
                lot=float(row["lot"]),
                open_price=float(row["open_price"]),
                open_time=row["open_time"],
                tp_price=row["tp_price"],
                sl_price=row["sl_price"],
                ai_confidence=float(row["ai_confidence"]),
                comment=row["comment"],
            )
            close_px = bid if pos.side == "BUY" else ask
            pnl = round(pos.calc_pnl(bid, ask), 2)
            now_s = _now_str()

            conn.execute("DELETE FROM paper_positions WHERE ticket = ?", (pos.ticket,))
            conn.execute(
                "UPDATE paper_accounts SET balance = ROUND(balance + ?, 2), updated_at = ? WHERE id = 'default'",
                (pnl, now_s),
            )
            conn.execute(
                """
                INSERT INTO paper_closed_trades
                (ticket, symbol, type, lot, open_price, close_price, open_time, close_time, pnl, reason, ai_confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pos.ticket, pos.symbol, pos.side, pos.lot, pos.open_price,
                    round(close_px, 2), pos.open_time, now_s, pnl, reason, pos.ai_confidence,
                ),
            )
            return ClosedTradeRecord(
                ticket=pos.ticket,
                symbol=pos.symbol,
                type=pos.side,
                lot=pos.lot,
                open_price=pos.open_price,
                close_price=round(close_px, 2),
                open_time=pos.open_time,
                close_time=now_s,
                pnl=pnl,
                reason=reason,
                ai_confidence=pos.ai_confidence,
            )

    def close_all(self, bid: float, ask: float, reason: str = "Close All") -> List[ClosedTradeRecord]:
        positions = self.get_open_positions()
        closed_now: List[ClosedTradeRecord] = []
        for p in positions:
            rec = self.close_position(p.ticket, bid, ask, reason=reason)
            if rec is not None:
                closed_now.append(rec)
        return closed_now

    def evaluate_tp_sl(self, bid: float, ask: float) -> List[ClosedTradeRecord]:
        """Conservative intrabar TP/SL evaluation (SL checked BEFORE TP)."""
        triggers: List[tuple] = []
        for p in self.get_open_positions():
            if p.side == "BUY":
                if p.sl_price is not None and bid <= p.sl_price:
                    triggers.append((p.ticket, "Stop Loss"))
                elif p.tp_price is not None and bid >= p.tp_price:
                    triggers.append((p.ticket, "Take Profit"))
            else:
                if p.sl_price is not None and ask >= p.sl_price:
                    triggers.append((p.ticket, "Stop Loss"))
                elif p.tp_price is not None and ask <= p.tp_price:
                    triggers.append((p.ticket, "Take Profit"))

        closed_now = []
        for tk, reason in triggers:
            rec = self.close_position(tk, bid, ask, reason=reason)
            if rec is not None:
                closed_now.append(rec)
        return closed_now

    def get_open_positions(self) -> List[PositionRecord]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM paper_positions ORDER BY ticket ASC").fetchall()
        return [
            PositionRecord(
                ticket=int(r["ticket"]),
                symbol=r["symbol"],
                side=r["side"],
                lot=float(r["lot"]),
                open_price=float(r["open_price"]),
                open_time=r["open_time"],
                tp_price=r["tp_price"],
                sl_price=r["sl_price"],
                ai_confidence=float(r["ai_confidence"]),
                comment=r["comment"],
                gateway_name="Paper Broker (SQLite)",
            )
            for r in rows
        ]

    def get_closed_trades(self, limit: int = 100) -> List[ClosedTradeRecord]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM paper_closed_trades ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [
            ClosedTradeRecord(
                ticket=int(r["ticket"]),
                symbol=r["symbol"],
                type=r["type"],
                lot=float(r["lot"]),
                open_price=float(r["open_price"]),
                close_price=float(r["close_price"]),
                open_time=r["open_time"],
                close_time=r["close_time"],
                pnl=float(r["pnl"]),
                reason=r["reason"],
                ai_confidence=float(r["ai_confidence"]),
            )
            for r in rows
        ]

    def get_balance(self) -> float:
        with self.db.connect() as conn:
            row = conn.execute("SELECT balance, initial_balance FROM paper_accounts WHERE id = 'default'").fetchone()
            if row:
                self.initial_balance = float(row["initial_balance"])
                return float(row["balance"])
        return self.initial_balance


class MT5GatewayExecutionBackend(BaseExecutionBackend):
    """
    Live Multi-MT5 HTTP Gateway execution backend (XauApi.WebApi).
    Supports targeting a specific MT5 Gateway OR fanning out across ALL active MT5 Gateways.
    """

    def __init__(self, manager: MT5GatewayManager = mt5_manager, target_gateway_id: str = "ALL_ACTIVE"):
        self.manager = manager
        self.target_gateway_id = target_gateway_id or "ALL_ACTIVE"
        self.point_value = 0.01
        self.initial_balance = 10000.0
        self.last_dispatch_results: List[Dict[str, Any]] = []

    def _target_gateways(self) -> List[Dict[str, Any]]:
        gws = self.manager.db.list_mt5_gateways(include_secrets=True)
        if self.target_gateway_id and self.target_gateway_id not in ("ALL", "ALL_ACTIVE"):
            targets = [g for g in gws if g["id"] == self.target_gateway_id and g["is_active"]]
            if not targets:
                raise RuntimeError("MT5 Gateway không tồn tại hoặc đã bị tắt.")
            return targets
        return [g for g in gws if g["is_active"]]

    def execution_gateway_id(self) -> str:
        targets = [g for g in self._target_gateways() if self.manager._has_credentials(g)]
        if len(targets) != 1:
            raise RuntimeError("Chọn đúng một MT5 Gateway để kiểm tra rủi ro riêng cho tài khoản.")
        return targets[0]['id']

    def get_quote(self) -> Dict[str, Any]:
        quote = self.manager.fetch_live_xau_tick(self.execution_gateway_id()) or {}
        validate_quote(quote, live=True)
        return quote

    def open_position(
        self,
        symbol: str,
        side: str,
        lot: float,
        bid: float,
        ask: float,
        tp_points: int = 0,
        sl_points: int = 0,
        ai_confidence: float = 0.0,
        comment: str = "",
    ) -> PositionRecord:
        side_u = side.upper()
        # Recheck account visibility and quote on the exact destination before dispatch.
        gw_id = self.execution_gateway_id()
        self.get_open_positions()
        quote = self.get_quote()
        bid, ask = quote['bid'], quote['ask']
        entry_px = ask if side_u == "BUY" else bid
        tp_price = None
        sl_price = None
        if tp_points > 0:
            delta = tp_points * self.point_value
            tp_price = round(entry_px + delta if side_u == "BUY" else entry_px - delta, 2)
        if sl_points > 0:
            delta = sl_points * self.point_value
            sl_price = round(entry_px - delta if side_u == "BUY" else entry_px + delta, 2)

        results = self.manager.execute_market_order(
            side=side_u,
            volume=lot,
            stop_loss=sl_price,
            take_profit=tp_price,
            comment=comment or "VQuant XAU AI",
            target_gateway_id=gw_id,
        )
        self.last_dispatch_results = results
        ok_res = [r for r in results if r.get("ok")]
        if not ok_res:
            err_msg = "; ".join(f"{r.get('name')}: {r.get('error')}" for r in results) or "Không có MT5 Gateway khả dụng"
            raise RuntimeError(f"MT5 Gateway đặt lệnh thất bại — {err_msg}")

        first = ok_res[0].get("result") or {}
        ticket = int(first.get("ticket") or first.get("order") or first.get("deal") or 0)
        fill_px = float(first.get("price") or entry_px)
        gw_names = ", ".join(r.get("name", "MT5") for r in ok_res)

        return PositionRecord(
            ticket=ticket,
            symbol=symbol or "XAUUSD",
            side=side_u,
            lot=round(float(lot), 2),
            open_price=round(fill_px, 2),
            open_time=_now_str(),
            tp_price=tp_price,
            sl_price=sl_price,
            ai_confidence=round(float(ai_confidence), 4),
            comment=comment or "MT5 Gateway Live",
            gateway_name=gw_names,
        )

    def close_position(
        self, ticket: int, bid: float, ask: float, reason: str = "Manual Close"
    ) -> Optional[ClosedTradeRecord]:
        for g in self._target_gateways():
            cli = self.manager.get_client(g["id"])
            if not cli:
                continue
            try:
                res = cli.close_position(int(ticket), comment=reason)
                return ClosedTradeRecord(
                    ticket=int(ticket),
                    symbol=g.get("default_symbol") or "XAUUSD",
                    type=str(res.get("side", "CLOSE")).upper(),
                    lot=float(res.get("volume", 0.0)),
                    open_price=float(res.get("openPrice", bid)),
                    close_price=float(res.get("price", bid)),
                    open_time=_now_str(),
                    close_time=_now_str(),
                    pnl=float(res.get("profit", 0.0)),
                    reason=f"{reason} ({g['name']})",
                )
            except Exception as e:
                logger.debug("Close ticket #%s on %s skipped: %s", ticket, g["name"], e)
        return None

    def close_all(self, bid: float, ask: float, reason: str = "Close All") -> List[ClosedTradeRecord]:
        positions = self.get_open_positions()
        closed = []
        for position in positions:
            record = self.close_position(position.ticket, bid, ask, reason)
            if record is not None:
                closed.append(record)
        remaining = self.get_open_positions()
        if remaining:
            raise RuntimeError(f'Đã xác nhận đóng {len(closed)} lệnh; còn {len(remaining)} vị thế cần kiểm tra trên MT5.')
        return closed

    def evaluate_tp_sl(self, bid: float, ask: float) -> List[ClosedTradeRecord]:
        # Live MT5 broker handles TP/SL server-side natively!
        return []

    def get_open_positions(self) -> List[PositionRecord]:
        out: List[PositionRecord] = []
        targets = self._target_gateways()
        if not targets:
            raise RuntimeError("Không có MT5 Gateway để xác minh vị thế.")
        for g in targets:
            if not self.manager._has_credentials(g):
                raise RuntimeError(f"Gateway {g['name']}: chưa có thông tin xác thực.")
            raw_pos = self.manager.get_gateway_positions(g["id"])
            for p in raw_pos:
                side = str(p.get("side") or p.get("type") or "BUY").upper()
                if side in ("0", "BUY"):
                    side = "BUY"
                elif side in ("1", "SELL"):
                    side = "SELL"
                out.append(
                    PositionRecord(
                        ticket=int(p.get("ticket", 0)),
                        symbol=str(p.get("symbol", "XAUUSD")),
                        side=side,
                        lot=float(p.get("volume", 0.0)),
                        open_price=float(p.get("priceOpen") or p.get("openPrice") or 0.0),
                        open_time=str(p.get("timeOpenUtc") or p.get("openTime") or "")[:19],
                        tp_price=p.get("takeProfit") or p.get("tp"),
                        sl_price=p.get("stopLoss") or p.get("sl"),
                        ai_confidence=0.0,
                        comment=str(p.get("comment") or ""),
                        gateway_name=g["name"],
                    )
                )
        return out

    def get_closed_trades(self, limit: int = 100) -> List[ClosedTradeRecord]:
        return []

    def get_live_account_metrics(self) -> Optional[Dict[str, float]]:
        """Query live Balance, Equity, Margin, Free Margin and Leverage directly from target MT5 gateways."""
        bal = 0.0
        eq = 0.0
        margin = 0.0
        free_m = 0.0
        lev = 0
        got_live = False
        for g in self._target_gateways():
            cli = self.manager.get_client(g["id"])
            acc = None
            if cli is not None:
                try:
                    acc = cli.get_account(fresh=True)
                except Exception:
                    acc = None
            if acc and acc.get("balance") is not None:
                got_live = True
                g_bal = float(acc.get("balance") or 0.0)
                g_eq = float(acc.get("equity") or g_bal)
                g_m = float(acc.get("margin") or 0.0)
                g_fm = float(acc.get("freeMargin") or acc.get("marginFree") or acc.get("margin_free") or max(0.0, g_eq - g_m))
                g_lev = int(acc.get("leverage") or 0)
                bal += g_bal
                eq += g_eq
                margin += g_m
                free_m += g_fm
                if g_lev > 0:
                    lev = g_lev
                try:
                    self.manager.db.update_mt5_gateway_telemetry(g["id"], {
                        "last_balance": g_bal,
                        "last_equity": g_eq,
                    })
                except Exception:
                    pass
            elif g.get("last_balance") is not None:
                g_bal = float(g["last_balance"])
                bal += g_bal
                eq += float(g.get("last_equity") or g_bal)
        if not got_live and bal <= 0:
            return None
        return {
            "balance": round(bal, 2),
            "equity": round(eq, 2),
            "margin_used": round(margin, 2),
            "free_margin": round(free_m, 2),
            "leverage": lev,
        }

    def get_balance(self) -> float:
        targets = self._target_gateways()
        if not targets:
            raise RuntimeError("Không thể xác minh số dư MT5.")
        total = 0.0
        for g in targets:
            client = self.manager.get_client(g['id'])
            if client is None:
                raise RuntimeError("MT5 account client unavailable")
            account = client.get_account(fresh=True)
            total += float(account['balance'])
        return round(total, 2)


class MT5IPCExecutionBackend(MT5GatewayExecutionBackend):
    """Signal-only IPC; positions are read from MT5, never fabricated in Paper tables.

    The EA owns lot sizing and exits. A file write is not a fill acknowledgement.
    """

    def __init__(self, initial_balance: float = 10000.0, **kwargs):
        super().__init__(**kwargs)

    def submit_signal(self, signal: str, confidence: float) -> Dict[str, Any]:
        gateway_id = self.execution_gateway_id()
        gateway = next(g for g in self._target_gateways() if g['id'] == gateway_id)
        if gateway.get('gateway_type') != 'LOCAL_MT5':
            raise RuntimeError('IPC ghi tệp cục bộ; chọn LOCAL_MT5 của terminal đang chạy EA.')
        self.get_quote()
        self.get_open_positions()
        if not IPCBridge.send_signal(signal, confidence, require_mt5=True):
            raise RuntimeError("Không ghi được tín hiệu vào thư mục MT5 Common/Files.")
        return {'status': 'SIGNAL_DISPATCHED', 'fill_confirmed': False}

    @staticmethod
    def _send_ea_command(cmd: str) -> bool:
        try:
            os.makedirs(COMMON_FILES_PATH, exist_ok=True)
            cmd_path = os.path.join(COMMON_FILES_PATH, "VQUANT.txt")
            with open(cmd_path, "w", encoding="utf-16") as f:
                f.write(cmd)
            return True
        except Exception as e:
            logger.debug("MT5 EA command write skipped (%s): %s", cmd, e)
            return False

    def open_position(
        self,
        symbol: str,
        side: str,
        lot: float,
        bid: float,
        ask: float,
        tp_points: int = 0,
        sl_points: int = 0,
        ai_confidence: float = 0.0,
        comment: str = "",
    ) -> PositionRecord:
        raise RuntimeError("IPC chỉ phát tín hiệu cho EA; chọn MT5_GATEWAY để đặt lệnh có xác nhận.")

    def close_position(self, ticket: int, bid: float, ask: float, reason: str = 'Manual Close'):
        raise RuntimeError("Đóng từng vị thế IPC bằng MT5 hoặc MT5_GATEWAY.")

    def close_all(self, bid: float, ask: float, reason: str = "Close All") -> List[ClosedTradeRecord]:
        IPCBridge.send_signal(SignalType.NEUTRAL.value, 0.0, require_mt5=True)
        if not self._send_ea_command("CLOSE_ALL"):
            raise RuntimeError("Không gửi được yêu cầu đóng lệnh tới EA.")
        # An unacknowledged command must not become a synthetic closed trade.
        return []
