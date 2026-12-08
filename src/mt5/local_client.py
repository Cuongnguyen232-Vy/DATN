# -*- coding: utf-8 -*-
"""
Module: Built-in Internal Local MetaTrader 5 API Client (Direct Python -> MT5 Terminal)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)

Implements the exact same interface as `MT5GatewayClient` (XauApi.WebApi),
allowing VQuant to connect DIRECTLY to a locally installed MetaTrader 5 terminal
without any external bridge server — while degrading gracefully on macOS/Linux.
"""

import platform
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

try:
    import MetaTrader5 as mt5  # type: ignore
    HAS_MT5 = True
except (ImportError, Exception):
    mt5 = None  # type: ignore
    HAS_MT5 = False

from src.core.logger import get_logger

logger = get_logger("mt5.local_client")

TF_MAP = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 16385,
    "H4": 16388,
    "D1": 16408,
}


class LocalMT5Client:
    """
    Internal Local MT5 API adapter matching MT5GatewayClient's contract 1-to-1.
    Connects directly to MetaTrader 5 terminal64.exe on the local machine (Windows).
    """

    def __init__(
        self,
        terminal_path: str = r"C:\Program Files\MetaTrader 5\terminal64.exe",
        login: str = "",
        password: str = "",
        server: str = "",
        default_symbol: str = "XAUUSD",
        magic: int = 2026099,
    ):
        self.terminal_path = (terminal_path or "").strip()
        self.login = (login or "").strip()
        self.password = password or ""
        self.server = (server or "").strip()
        self.default_symbol = (default_symbol or "XAUUSD").strip()
        self.magic = int(magic)
        self._connected = False
        self._resolved_symbol = self.default_symbol

    def _ensure_connected(self) -> None:
        if not HAS_MT5:
            sys_name = platform.system()
            raise RuntimeError(
                f"Thư viện MetaTrader5 native chưa khả dụng trên hệ điều hành {sys_name}. "
                "Chế độ MT5 Nội bộ (Local) chạy trực tiếp trên Windows có cài MetaTrader 5 & `pip install MetaTrader5` "
                "(trên macOS/Linux hãy dùng MT5 HTTP Bridge như http://103.67.196.219:5080)."
            )

        if self._connected and mt5.terminal_info() is not None:
            return

        kwargs: Dict[str, Any] = {"timeout": 5000}
        if self.terminal_path:
            kwargs["path"] = self.terminal_path
        if self.login and self.login.isdigit():
            kwargs["login"] = int(self.login)
            if self.password:
                kwargs["password"] = self.password
            if self.server:
                kwargs["server"] = self.server

        if not mt5.initialize(**kwargs):
            err = mt5.last_error()
            self._connected = False
            raise RuntimeError(f"Không thể khởi tạo MetaTrader 5 local ({err}). Hãy đảm bảo MT5 đang mở và bật Algo Trading.")

        self._connected = True
        self._resolve_symbol(self.default_symbol)

    def _resolve_symbol(self, preferred: str) -> str:
        candidates = [preferred, self.default_symbol, "XAUUSD", "XAUUSDm", "GOLD", "XAUUSD.a", "XAUUSDc"]
        seen = set()
        for sym in candidates:
            s = (sym or "").strip()
            if not s or s in seen:
                continue
            seen.add(s)
            if mt5.symbol_select(s, True):
                self._resolved_symbol = s
                return s
        return preferred or self.default_symbol

    # ------------------------------------------------------------------
    # Health / Bridge / Account (same schema as XauApi.WebApi)
    # ------------------------------------------------------------------
    def get_health(self) -> Dict[str, Any]:
        sys_name = platform.system()
        if not HAS_MT5:
            return {
                "status": "unavailable",
                "service": "VQuant Internal Local MT5 API",
                "bridgeProvider": "LocalMt5Native",
                "bridgeState": f"Unsupported OS ({sys_name})" if sys_name.lower() != "windows" else "Package Missing",
                "defaultSymbol": self.default_symbol,
                "terminalPath": self.terminal_path,
                "os": sys_name,
            }
        try:
            self._ensure_connected()
            ti = mt5.terminal_info()
            connected = bool(ti and getattr(ti, "connected", False))
            return {
                "status": "healthy" if connected else "degraded",
                "service": "VQuant Internal Local MT5 API",
                "bridgeProvider": "LocalMt5Native",
                "bridgeState": "Connected" if connected else "Disconnected",
                "defaultSymbol": self._resolved_symbol,
                "terminalPath": self.terminal_path,
                "tradeAllowed": bool(getattr(ti, "trade_allowed", False)),
                "os": sys_name,
            }
        except Exception as e:
            return {
                "status": "offline",
                "service": "VQuant Internal Local MT5 API",
                "bridgeProvider": "LocalMt5Native",
                "bridgeState": "Offline",
                "defaultSymbol": self.default_symbol,
                "error": str(e),
                "os": sys_name,
            }

    def get_bridge_status(self) -> Dict[str, Any]:
        return self.get_health()

    def reconnect_bridge(self) -> Dict[str, Any]:
        if HAS_MT5:
            try:
                mt5.shutdown()
            except Exception:
                pass
        self._connected = False
        self._ensure_connected()
        return self.get_health()

    def get_account(self, fresh: bool = True) -> Dict[str, Any]:
        self._ensure_connected()
        acc = mt5.account_info()
        if acc is None:
            raise RuntimeError(f"Không đọc được thông tin tài khoản MT5 local ({mt5.last_error()}).")
        return {
            "login": int(acc.login),
            "name": str(getattr(acc, "name", "")),
            "server": str(acc.server),
            "currency": str(acc.currency),
            "leverage": int(acc.leverage),
            "balance": round(float(acc.balance), 2),
            "equity": round(float(acc.equity), 2),
            "margin": round(float(acc.margin), 2),
            "freeMargin": round(float(acc.margin_free), 2),
            "marginLevel": round(float(getattr(acc, "margin_level", 0.0) or 0.0), 2),
            "profit": round(float(acc.profit), 2),
            "tradeAllowed": bool(getattr(acc, "trade_allowed", True)),
        }

    def list_accounts(self) -> List[Dict[str, Any]]:
        acc = self.get_account()
        return [{
            "id": str(acc["login"]),
            "login": str(acc["login"]),
            "name": acc.get("name") or f"MT5 Local #{acc['login']}",
            "server": acc.get("server", ""),
            "isActive": True,
        }]

    def activate_account(self, account_id: str) -> Dict[str, Any]:
        return {"ok": True, "activeAccountId": account_id, "message": "MT5 Local đang dùng tài khoản đang mở trên Terminal."}

    # ------------------------------------------------------------------
    # Market Data (XAU/USD)
    # ------------------------------------------------------------------
    def get_tick(self, symbol: str = "XAUUSD", fresh: bool = True) -> Dict[str, Any]:
        self._ensure_connected()
        sym = self._resolve_symbol(symbol)
        tick = mt5.symbol_info_tick(sym)
        if tick is None or tick.bid <= 0:
            raise RuntimeError(f"Không lấy được giá tick cho {sym} từ MT5 Local.")
        bid = float(tick.bid)
        ask = float(tick.ask)
        return {
            "symbol": sym,
            "bid": round(bid, 2),
            "ask": round(ask, 2),
            "spreadPoints": round((ask - bid) / 0.01, 1),
            "timeUtc": datetime.fromtimestamp(tick.time, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        }

    def get_spec(self, symbol: str = "XAUUSD") -> Dict[str, Any]:
        self._ensure_connected()
        sym = self._resolve_symbol(symbol)
        info = mt5.symbol_info(sym)
        if info is None:
            raise RuntimeError(f"Không tìm thấy thông số symbol {sym} trên MT5 Local.")
        return {
            "symbol": sym,
            "digits": int(info.digits),
            "point": float(info.point),
            "contractSize": float(info.trade_contract_size),
            "volumeMin": float(info.volume_min),
            "volumeMax": float(info.volume_max),
            "volumeStep": float(info.volume_step),
            "spread": int(info.spread),
        }

    def get_candles(self, symbol: str = "XAUUSD", timeframe: str = "M15", count: int = 300) -> pd.DataFrame:
        self._ensure_connected()
        sym = self._resolve_symbol(symbol)
        tf_code = TF_MAP.get(timeframe.upper(), 15)
        rates = mt5.copy_rates_from_pos(sym, tf_code, 0, int(count))
        if rates is None or len(rates) == 0:
            return pd.DataFrame()
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s")
        for col in ("open", "high", "low", "close"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        if "tick_volume" not in df.columns:
            df["tick_volume"] = 0.0
        if "spread" not in df.columns:
            df["spread"] = 18.0
        return df.dropna(subset=["time", "open", "high", "low", "close"]).sort_values("time").reset_index(drop=True)

    # ------------------------------------------------------------------
    # Trading (Positions & Direct Orders via MT5 Terminal)
    # ------------------------------------------------------------------
    def get_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        self._ensure_connected()
        if symbol:
            sym = self._resolve_symbol(symbol)
            raw = mt5.positions_get(symbol=sym)
        else:
            raw = mt5.positions_get()
        if raw is None:
            raise RuntimeError(f"Không đọc được vị thế MT5: {mt5.last_error()}")
        if not raw:
            return []
        out = []
        for p in raw:
            out.append({
                "ticket": int(p.ticket),
                "symbol": str(p.symbol),
                "side": "BUY" if int(p.type) == 0 else "SELL",
                "volume": float(p.volume),
                "priceOpen": round(float(p.price_open), 2),
                "priceCurrent": round(float(p.price_current), 2),
                "stopLoss": round(float(p.sl), 2) if p.sl else None,
                "takeProfit": round(float(p.tp), 2) if p.tp else None,
                "profit": round(float(p.profit), 2),
                "swap": round(float(p.swap), 2),
                "comment": str(p.comment or ""),
                "timeOpenUtc": datetime.fromtimestamp(p.time, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            })
        return out

    def place_market_order(
        self,
        symbol: str,
        side: str,
        volume: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        comment: str = "VQuant XAU Local",
    ) -> Dict[str, Any]:
        self._ensure_connected()
        sym = self._resolve_symbol(symbol)
        tick = mt5.symbol_info_tick(sym)
        if tick is None or tick.bid <= 0:
            raise RuntimeError(f"Không có báo giá cho {sym} trên MT5 Local.")

        side_u = side.upper()
        order_type = mt5.ORDER_TYPE_BUY if side_u == "BUY" else mt5.ORDER_TYPE_SELL
        price = float(tick.ask if side_u == "BUY" else tick.bid)

        req: Dict[str, Any] = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": sym,
            "volume": round(float(volume), 2),
            "type": order_type,
            "price": price,
            "deviation": 30,
            "magic": self.magic,
            "comment": (comment or "VQuant XAU")[:31],
            "type_time": mt5.ORDER_TIME_GTC,
        }
        if stop_loss and stop_loss > 0:
            req["sl"] = round(float(stop_loss), 2)
        if take_profit and take_profit > 0:
            req["tp"] = round(float(take_profit), 2)

        last_res = None
        for fill_mode in (mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_RETURN):
            req["type_filling"] = fill_mode
            res = mt5.order_send(req)
            last_res = res
            if res is not None and res.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED):
                return {
                    "ticket": int(res.order or res.deal or 0),
                    "deal": int(res.deal or 0),
                    "symbol": sym,
                    "side": side_u,
                    "volume": float(res.volume or volume),
                    "price": round(float(res.price or price), 2),
                    "comment": str(res.comment or "OK"),
                }

        err_txt = f"{getattr(last_res, 'retcode', '?')} — {getattr(last_res, 'comment', mt5.last_error())}"
        raise RuntimeError(f"MT5 Local order_send thất bại: {err_txt}")

    def modify_sltp(
        self, ticket: int, stop_loss: Optional[float] = None, take_profit: Optional[float] = None
    ) -> Dict[str, Any]:
        self._ensure_connected()
        pos_list = mt5.positions_get(ticket=int(ticket))
        if not pos_list:
            raise RuntimeError(f"Không tìm thấy lệnh #{ticket} trên MT5 Local.")
        p = pos_list[0]
        req = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": p.symbol,
            "position": int(ticket),
            "sl": round(float(stop_loss), 2) if stop_loss is not None else float(p.sl),
            "tp": round(float(take_profit), 2) if take_profit is not None else float(p.tp),
        }
        res = mt5.order_send(req)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"Sửa SL/TP thất bại cho #{ticket}: {getattr(res, 'comment', mt5.last_error())}")
        return {"ticket": int(ticket), "sl": req["sl"], "tp": req["tp"], "ok": True}

    def close_position(self, ticket: int, comment: str = "VQuant Close") -> Dict[str, Any]:
        self._ensure_connected()
        pos_list = mt5.positions_get(ticket=int(ticket))
        if not pos_list:
            raise RuntimeError(f"Không tìm thấy vị thế #{ticket} trên MT5 Local.")
        p = pos_list[0]
        tick = mt5.symbol_info_tick(p.symbol)
        is_buy = int(p.type) == 0
        close_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
        price = float(tick.bid if is_buy else tick.ask)

        req = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": p.symbol,
            "volume": float(p.volume),
            "type": close_type,
            "position": int(p.ticket),
            "price": price,
            "deviation": 30,
            "magic": self.magic,
            "comment": (comment or "VQuant Close")[:31],
            "type_time": mt5.ORDER_TIME_GTC,
        }
        last_res = None
        for fill_mode in (mt5.ORDER_FILLING_IOC, mt5.ORDER_FILLING_FOK, mt5.ORDER_FILLING_RETURN):
            req["type_filling"] = fill_mode
            res = mt5.order_send(req)
            last_res = res
            if res is not None and res.retcode == mt5.TRADE_RETCODE_DONE:
                return {
                    "ticket": int(p.ticket),
                    "side": "BUY" if is_buy else "SELL",
                    "volume": float(p.volume),
                    "openPrice": round(float(p.price_open), 2),
                    "price": round(float(res.price or price), 2),
                    "profit": round(float(p.profit), 2),
                }
        raise RuntimeError(f"Đóng lệnh #{ticket} thất bại: {getattr(last_res, 'comment', mt5.last_error())}")

    def close_all_positions(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        positions = self.get_positions(symbol)
        closed = []
        errors = []
        for p in positions:
            try:
                closed.append(self.close_position(int(p["ticket"]), comment="VQuant CloseAll"))
            except Exception as e:
                errors.append({"ticket": p["ticket"], "error": str(e)})
        return {"closedCount": len(closed), "closed": closed, "errors": errors}

    def test_connection(self) -> Dict[str, Any]:
        health = self.get_health()
        try:
            acc = self.get_account(fresh=True)
            return {
                "ok": True,
                "health_ok": True,
                "health": health,
                "bridge": health,
                "account": acc,
                "message": (
                    f"Kết nối MT5 Nội bộ thành công! Account #{acc.get('login')} "
                    f"({acc.get('server')}) | Balance: ${float(acc.get('balance', 0)):,.2f}"
                ),
            }
        except Exception as e:
            return {
                "ok": False,
                "health_ok": False,
                "health": health,
                "message": str(e),
            }
