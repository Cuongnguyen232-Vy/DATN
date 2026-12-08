# -*- coding: utf-8 -*-
"""VQuant Inference & Automation Engine Package."""

__all__ = ["IPCBridge", "AIEngine", "Sentinel247"]


def __getattr__(name):
    # Avoid execution -> engine -> sentinel -> execution during package import.
    from importlib import import_module
    modules = {'IPCBridge': 'ipc_bridge', 'AIEngine': 'ai_engine', 'Sentinel247': 'sentinel_service'}
    if name not in modules:
        raise AttributeError(name)
    return getattr(import_module(f'src.engine.{modules[name]}'), name)
