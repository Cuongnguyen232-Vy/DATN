# -*- coding: utf-8 -*-
"""
Module: MT5 HTTP Trading API Gateway Client (XauApi.WebApi v1)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)

Aligned 1-to-1 with ZedTrade's `Mt5GatewayClient`:
- Auth Mode ACCOUNT: `POST /api/v1/auth/login` (session cookie cached, auto re-login on 401)
- Auth Mode API_KEY: `X-API-Key` header
- Health, Bridge status, Reconnect, Multi-account profiles, Live XAUUSD tick & candles,
  Open positions, Market orders, Modify SL/TP, Close position, Close all.
"""

import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import pandas as pd
import requests

from src.core.logger import get_logger

logger = get_logger("mt5.gateway_client")


class MT5GatewayClient:
    """HTTP client for a single XauApi.WebApi MT5 Bridge instance (e.g. http://103.67.196.219:5080)."""

    def __init__(
        self,
        base_url: str,
        auth_mode: str = "ACCOUNT",
        username: str = "",
        password: str = "",
        api_key: str = "",
        timeout: float = 12.0,
    ):
        self.base_url = base_url.strip().rstrip("/")
        self.auth_mode = (auth_mode or "ACCOUNT").strip().upper()
        self.username = (username or "").strip()
        self.password = password or ""
        self.api_key = (api_key or "").strip()
        self.timeout = timeout
        self._session = requests.Session()
        self._logged_in = False

    def _login(self, force: bool = False) -> None:
        if self.auth_mode != "ACCOUNT":
            return
        if self._logged_in and not force:
            return
        if not self.username or not self.password:
            raise ValueError("MT5 Gateway thiếu username hoặc password để đăng nhập.")

        resp = self._session.post(
            f"{self.base_url}/api/v1/auth/login",
            json={"username": self.username, "password": self.password, "rememberMe": True},
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=self.timeout,
        )
        data = None
        try:
            data = resp.json()
        except Exception:
            pass
        if not resp.ok or (isinstance(data, dict) and data.get("ok") is False):
            err = (data or {}).get("error", {}).get("message") if isinstance(data, dict) else resp.text[:200]
            raise RuntimeError(err or f"MT5 Gateway login failed (HTTP {resp.status_code})")
        self._logged_in = True

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        skip_auth: bool = False,
        timeout: Optional[float] = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        clean_params = {k: v for k, v in (params or {}).items() if v is not None and v != ""}

        def _do(force_relogin: bool = False) -> requests.Response:
            headers = {"Accept": "application/json"}
            if json_body is not None:
                headers["Content-Type"] = "application/json"
            if not skip_auth:
                if self.auth_mode == "API_KEY":
                    if not self.api_key:
                        raise ValueError("MT5 Gateway thiếu X-API-Key.")
                    headers["X-API-Key"] = self.api_key
                else:
                    self._login(force=force_relogin)
            return self._session.request(
                method=method,
                url=url,
                params=clean_params or None,
                json=json_body,
                headers=headers,
                timeout=timeout or self.timeout,
            )

        resp = _do(False)
        if resp.status_code == 401 and not skip_auth and self.auth_mode == "ACCOUNT":
            self._logged_in = False
            resp = _do(True)

        parsed = None
        try:
            parsed = resp.json()
        except Exception:
            pass

        if not resp.ok:
            msg = None
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                msg = parsed["error"].get("message")
            raise RuntimeError(f"MT5 {method} {path} failed ({resp.status_code}): {msg or resp.text[:200]}")

        if isinstance(parsed, dict) and parsed.get("ok") is False:
            msg = (parsed.get("error") or {}).get("message") or f"MT5 error on {path}"
            raise RuntimeError(msg)

        if isinstance(parsed, dict) and "data" in parsed:
            return parsed["data"]
        return parsed

    # ─── System & Bridge ───
    def get_health(self) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/system/health", skip_auth=True, timeout=6.0)

    def get_bridge_status(self) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/bridge/status")

    def reconnect_bridge(self, account_id: Optional[str] = None) -> Any:
        return self._request("POST", "/api/v1/bridge/reconnect", params={"accountId": account_id})

    # ─── Accounts ───
    def get_account(self, fresh: bool = True, account_id: Optional[str] = None) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/account", params={"fresh": "true" if fresh else None, "accountId": account_id})

    def list_accounts(self) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/accounts")

    def activate_account(self, account_id: str) -> Any:
        return self._request("POST", f"/api/v1/accounts/{quote(account_id, safe='')}/activate")

    # ─── Market Data (XAUUSD) ───
    def get_tick(self, symbol: str = "XAUUSD", fresh: bool = True) -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/market/tick/{quote(symbol, safe='')}", params={"fresh": "true" if fresh else None})

    def get_spec(self, symbol: str = "XAUUSD") -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/market/spec/{quote(symbol, safe='')}")

    def get_candles(self, symbol: str = "XAUUSD", timeframe: str = "M15", count: int = 300) -> pd.DataFrame:
        data = self._request(
            "GET",
            f"/api/v1/market/candles/{quote(symbol, safe='')}",
            params={"timeframe": timeframe, "count": count},
            timeout=20.0,
        )
        raw_candles = data.get("candles", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        if not raw_candles:
            return pd.DataFrame()
        rows = []
        for c in raw_candles:
            ts = c.get("timeUnixSec") or c.get("time") or c.get("timestamp")
            rows.append({
                "time": pd.to_datetime(ts, unit="s") if isinstance(ts, (int, float)) else pd.to_datetime(ts),
                "open": float(c.get("open", 0.0)),
                "high": float(c.get("high", 0.0)),
                "low": float(c.get("low", 0.0)),
                "close": float(c.get("close", 0.0)),
                "tick_volume": float(c.get("tickVolume", c.get("tick_volume", c.get("volume", 0.0)))),
                "spread": float(c.get("spread", 15.0)),
            })
        return pd.DataFrame(rows).sort_values("time").reset_index(drop=True)

    # ─── Trading & Positions ───
    def get_positions(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        res = self._request("GET", "/api/v1/trading/positions", params={"symbol": symbol})
        if not isinstance(res, list):
            raise RuntimeError('MT5 returned an invalid positions snapshot')
        return res

    def get_history(self, days: int = 30, symbol: Optional[str] = None, page_size: int = 100) -> Dict[str, Any]:
        return self._request(
            "GET",
            "/api/v1/trading/history",
            params={"days": days, "symbol": symbol, "pageSize": page_size},
            timeout=20.0,
        )

    def place_market_order(
        self,
        symbol: str,
        side: str,
        volume: float,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        comment: str = "VQuant XAU AI",
        deviation: int = 25,
    ) -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "symbol": symbol,
            "side": side.lower(),
            "volume": round(float(volume), 2),
            "deviation": int(deviation),
            "comment": comment,
        }
        if stop_loss is not None and stop_loss > 0:
            body["stopLoss"] = round(float(stop_loss), 2)
        if take_profit is not None and take_profit > 0:
            body["takeProfit"] = round(float(take_profit), 2)
        return self._request("POST", "/api/v1/trading/orders/market", json_body=body, timeout=20.0)

    def modify_sltp(self, ticket: Any, stop_loss: float, take_profit: float) -> Any:
        return self._request(
            "PUT",
            f"/api/v1/trading/positions/{quote(str(ticket), safe='')}/sltp",
            json_body={"stopLoss": round(float(stop_loss), 2), "takeProfit": round(float(take_profit), 2)},
        )

    def close_position(
        self,
        ticket: Any,
        volume: Optional[float] = None,
        deviation: int = 25,
        comment: str = "VQuant Close",
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/trading/positions/{quote(str(ticket), safe='')}/close",
            json_body={"volume": volume, "deviation": int(deviation), "comment": comment[:31]},
            timeout=20.0,
        )

    def close_all_positions(self, symbol: Optional[str] = None) -> Any:
        return self._request(
            "POST",
            "/api/v1/trading/positions/close-all",
            json_body={"symbol": symbol} if symbol else {},
            timeout=25.0,
        )

    def test_connection(self) -> Dict[str, Any]:
        """Probe health -> auth -> bridge status -> account info."""
        t0 = time.perf_counter()
        health = None
        try:
            health = self.get_health()
        except Exception as e:
            return {
                "ok": False,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "message": f"Không kết nối được tới MT5 Bridge ({self.base_url}): {e}",
            }

        try:
            bridge = self.get_bridge_status()
            account = self.get_account(fresh=True)
            latency = round((time.perf_counter() - t0) * 1000.0, 1)
            login = account.get("login", "")
            server = account.get("server", "")
            balance = float(account.get("balance", 0.0))
            equity = float(account.get("equity", 0.0))
            currency = account.get("currency", "USD")
            return {
                "ok": True,
                "latency_ms": latency,
                "health": health,
                "bridge": bridge,
                "account": account,
                "message": f"Kết nối thành công · {server} (#{login}) · Equity {equity:,.2f} {currency} ({latency:.0f}ms)",
            }
        except Exception as e:
            latency = round((time.perf_counter() - t0) * 1000.0, 1)
            bridge_state = (health or {}).get("bridgeState", "Reachable")
            return {
                "ok": False,
                "health_ok": True,
                "latency_ms": latency,
                "health": health,
                "message": f"Bridge online ({bridge_state}) nhưng chưa xác thực được tài khoản: {e}",
            }
