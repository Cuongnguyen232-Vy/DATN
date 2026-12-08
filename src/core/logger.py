# -*- coding: utf-8 -*-
"""Structured logging utility for VQuant modules."""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from src.config import LOGS_DIR, settings

_CONFIGURED = False


def _configure_root() -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    os.makedirs(LOGS_DIR, exist_ok=True)
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root = logging.getLogger("vquant")
    root.setLevel(level)
    root.propagate = False

    if not root.handlers:
        console = logging.StreamHandler(sys.stdout)
        console.setLevel(level)
        console.setFormatter(formatter)
        root.addHandler(console)

        try:
            log_file = os.path.join(LOGS_DIR, "vquant.log")
            file_handler = RotatingFileHandler(
                log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            root.addHandler(file_handler)
        except OSError:
            pass

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a scoped logger under the 'vquant' hierarchy."""
    _configure_root()
    if not name.startswith("vquant"):
        name = f"vquant.{name}"
    return logging.getLogger(name)
