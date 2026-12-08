# -*- coding: utf-8 -*-
"""VQuant Data & Financial NLP Layer."""

from src.data.features import FeatureEngine
from src.data.fetcher import MT5Fetcher
from src.data.historical_loader import (
    load_cached_data,
    ensure_offline_datasets,
    sync_and_append_candles,
    resolve_timeframe,
)
from src.data.nlp_finbert import FinBERT_Analyzer
from src.data.news_filter import NewsFilter
from src.data.hft_news_streamer import HFTNewsStreamer

__all__ = [
    "FeatureEngine",
    "MT5Fetcher",
    "load_cached_data",
    "ensure_offline_datasets",
    "sync_and_append_candles",
    "resolve_timeframe",
    "FinBERT_Analyzer",
    "NewsFilter",
    "HFTNewsStreamer",
]
