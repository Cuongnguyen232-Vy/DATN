# -*- coding: utf-8 -*-
"""
Module: Multi-MT5 Gateway Manager (Supports BOTH Remote HTTP Bridge & Internal Local MT5)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)
"""

import threading
from typing import Any, Dict, List, Optional, Union

import pandas as pd

from src.core.logger import get_logger
from src.db.database import Database, db
from src.mt5.gateway_client import MT5GatewayClient
from src.mt5.local_client import LocalMT5Client

logger = get_logger("mt5.manager")

MT5ClientLike = Union[MT5GatewayClient, LocalMT5Client]


class MT5GatewayManager:
    """Multi-MT5 connection pool supporting both XauApi HTTP Bridges and Internal Local MT5 terminals."""

    def __init__(self, database: Database = db):
        self.db = database
        self._clients: Dict[str, MT5ClientLike] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _has_credentials(row: Dict[str, Any]) -> bool:
        if str(row.get("gateway_type", "HTTP_BRIDGE")).upper() == "LOCAL_MT5":
            # Local MT5 terminal can connect directly to the currently logged-in local terminal
            return True
        return (
            (row.get("auth_mode") == "API_KEY" and bool(row.get("api_key")))
            or (row.get("auth_mode") == "ACCOUNT" and bool(row.get("username")) and bool(row.get("password")))
        )

    def invalidate_client(self, gw_id: Optional[str] = None) -> None:
        with self._lock:
            if gw_id:
                self._clients.pop(gw_id, None)
            else:
                self._clients.clear()

    def get_client(self, gw_id: str) -> Optional[MT5ClientLike]:
        with self._lock:
            if gw_id in self._clients:
                return self._clients[gw_id]
            row = self.db.get_mt5_gateway(gw_id, include_secrets=True)
            if not row:
                return None
            if str(row.get("gateway_type", "HTTP_BRIDGE")).upper() == "LOCAL_MT5":
                client: MT5ClientLike = LocalMT5Client(
                    terminal_path=row.get("terminal_path", ""),
                    login=row.get("username", ""),
                    password=row.get("password", ""),
                    server=row.get("mt5_server", ""),
                    default_symbol=row.get("default_symbol") or "XAUUSD",
                )
            else:
                client = MT5GatewayClient(
                    base_url=row["base_url"],
                    auth_mode=row["auth_mode"],
                    username=row.get("username", ""),
                    password=row.get("password", ""),
                    api_key=row.get("api_key", ""),
                )
            self._clients[gw_id] = client
            return client

    def get_local_client(self) -> LocalMT5Client:
        """Return the primary/first LOCAL_MT5 client, or a default LocalMT5Client instance."""
        gws = self.db.list_mt5_gateways(include_secrets=True)
        local_row = next((g for g in gws if g.get("gateway_type") == "LOCAL_MT5" and g.get("is_active")), None)
        if local_row:
            cli = self.get_client(local_row["id"])
            if isinstance(cli, LocalMT5Client):
                return cli
        return LocalMT5Client()

    def get_primary_client(self) -> Optional[tuple]:
        """Return (gateway_dict, client) for the primary active gateway if runnable."""
        row = self.db.get_primary_mt5_gateway(include_secrets=True)
        if not row or not self._has_credentials(row):
            return None
        client = self.get_client(row["id"])
        return (row, client) if client else None

    def test_gateway(self, gw_id: str) -> Dict[str, Any]:
        self.invalidate_client(gw_id)
        client = self.get_client(gw_id)
        if not client:
            return {"ok": False, "message": f"Gateway '{gw_id}' không tồn tại."}

        res = client.test_connection()
        if res.get("ok"):
            acc = res.get("account") or {}
            bridge = res.get("bridge") or res.get("health") or {}
            self.db.update_mt5_gateway_telemetry(gw_id, {
                "bridge_state": str(bridge.get("bridgeState") or bridge.get("state") or "Connected"),
                "account_login": str(acc.get("login", "")),
                "account_server": str(acc.get("server", "")),
                "currency": str(acc.get("currency", "USD")),
                "last_balance": float(acc.get("balance", 0.0)),
                "last_equity": float(acc.get("equity", 0.0)),
                "last_error": "",
            })
        else:
            health = res.get("health") or {}
            state_txt = health.get("bridgeState") or ("Disconnected" if not res.get("health_ok") else "Error")
            self.db.update_mt5_gateway_telemetry(gw_id, {
                "bridge_state": str(state_txt),
                "last_error": str(res.get("message", ""))[:300],
            })
        return res

    def fetch_live_xau_tick(self, gw_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        pair = None
        if gw_id:
            row = self.db.get_mt5_gateway(gw_id, include_secrets=True)
            cli = self.get_client(gw_id) if row else None
            if row and cli:
                pair = (row, cli)
        else:
            pair = self.get_primary_client()

        if not pair:
            return None
        row, client = pair
        sym = row.get("default_symbol") or "XAUUSD"
        try:
            tick = client.get_tick(sym, fresh=True)
            bid = float(tick.get("bid", 0.0))
            ask = float(tick.get("ask", 0.0))
            if bid <= 0:
                return None
            spread_pts = float(tick.get("spreadPoints", round((ask - bid) / 0.01, 1)))
            return {
                "bid": round(bid, 2),
                "ask": round(ask, 2),
                "spread_points": round(spread_pts, 1),
                "time": str(tick.get("timeUtc") or tick.get("time") or "")[:19],
                "source": f"MT5:{row['name']}",
                "gateway_id": row["id"],
                "symbol": sym,
            }
        except Exception as e:
            logger.debug("Live MT5 tick fetch failed (%s): %s", row["name"], e)
            return None

    def fetch_live_xau_candles(
        self, timeframe: str = "M15", count: int = 300, gw_id: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        pair = None
        if gw_id:
            row = self.db.get_mt5_gateway(gw_id, include_secrets=True)
            cli = self.get_client(gw_id) if row else None
            if row and cli:
                pair = (row, cli)
        else:
            pair = self.get_primary_client()

        if not pair:
            return None
        row, client = pair
        sym = row.get("default_symbol") or "XAUUSD"
        try:
            df = client.get_candles(sym, timeframe=timeframe, count=count)
            return df if not df.empty else None
        except Exception as e:
            logger.debug("Live MT5 candles fetch failed (%s): %s", row["name"], e)
            return None

    def get_gateway_positions(self, gw_id: str) -> List[Dict[str, Any]]:
        row = self.db.get_mt5_gateway(gw_id, include_secrets=True)
        cli = self.get_client(gw_id) if row else None
        if not row or not cli or not self._has_credentials(row):
            raise RuntimeError(f"Cannot verify positions for gateway {gw_id}")
        try:
            return cli.get_positions(row.get("default_symbol") or "XAUUSD")
        except Exception as e:
            logger.warning("Failed fetching MT5 positions for %s: %s", gw_id, e)
            raise RuntimeError(f"Gateway {gw_id}: positions unavailable") from e

    def execute_market_order(
        self,
        side: str,
        volume: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        comment: str = "VQuant XAU AI",
        target_gateway_id: str = "ALL_ACTIVE",
    ) -> List[Dict[str, Any]]:
        """Execute an XAU/USD market order on a specific gateway OR fan-out across ALL active gateways (Local + HTTP)."""
        gateways = self.db.list_mt5_gateways(include_secrets=True)
        if target_gateway_id and target_gateway_id not in ("ALL", "ALL_ACTIVE"):
            targets = [g for g in gateways if g["id"] == target_gateway_id]
        else:
            targets = [g for g in gateways if g["is_active"]]

        results = []
        for g in targets:
            if not self._has_credentials(g):
                results.append({"gateway_id": g["id"], "name": g["name"], "ok": False, "error": "Chưa nhập credentials/API key"})
                continue
            cli = self.get_client(g["id"])
            if not cli:
                continue
            try:
                res = cli.place_market_order(
                    symbol=g.get("default_symbol") or "XAUUSD",
                    side=side,
                    volume=volume,
                    stop_loss=stop_loss,
                    take_profit=take_profit,
                    comment=comment,
                )
                results.append({"gateway_id": g["id"], "name": g["name"], "ok": True, "result": res})
            except Exception as e:
                results.append({"gateway_id": g["id"], "name": g["name"], "ok": False, "error": str(e)})
        return results

    def close_all_on_gateways(self, target_gateway_id: str = "ALL_ACTIVE") -> List[Dict[str, Any]]:
        gateways = self.db.list_mt5_gateways(include_secrets=True)
        if target_gateway_id and target_gateway_id not in ("ALL", "ALL_ACTIVE"):
            targets = [g for g in gateways if g["id"] == target_gateway_id]
        else:
            targets = [g for g in gateways if g["is_active"]]
        results = []
        for g in targets:
            cli = self.get_client(g["id"])
            if not cli:
                continue
            try:
                res = cli.close_all_positions(g.get("default_symbol") or "XAUUSD")
                results.append({"gateway_id": g["id"], "name": g["name"], "ok": True, "result": res})
            except Exception as e:
                results.append({"gateway_id": g["id"], "name": g["name"], "ok": False, "error": str(e)})
        return results


mt5_manager = MT5GatewayManager(db)
