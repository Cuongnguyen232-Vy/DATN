# -*- coding: utf-8 -*-
"""Multi-MT5 Gateway Management (Remote HTTP Bridge & Internal Local MT5 API)."""

from src.mt5.gateway_client import MT5GatewayClient
from src.mt5.local_client import LocalMT5Client
from src.mt5.manager import MT5GatewayManager, mt5_manager

__all__ = ["MT5GatewayClient", "LocalMT5Client", "MT5GatewayManager", "mt5_manager"]
