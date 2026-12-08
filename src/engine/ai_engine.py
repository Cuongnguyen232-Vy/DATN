# -*- coding: utf-8 -*-
"""
Module: VQuant AI Inference Engine
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Upgrades & Fixes:
- Uses 24 strictly causal stationary features matching saved model_metadata.json.
- Fetches CLOSED H4 candles (`closed_only=True`) to prevent intra-bar repainting.
- Safe non-negative probability clipping before ensemble normalization (fixes negative prob bug).
- Auto-initializes scale-invariant PatternMatcher (no self-match leakage) for all run modes.
- Supports both Keras CNN-BiGRU-Attention (.h5) and SklearnSequenceModel (.joblib).
- Provides `predict_series(df_h4)` so Backtest Engine uses the EXACT same AI model!
"""

import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from src.ai.llm_analyst import LLMAnalyst
from src.config import (
    METADATA_PATH,
    MODEL_PATH,
    SCALER_PATH,
    SKLEARN_MODEL_PATH,
    SYMBOL,
    TIME_STEPS,
    settings,
)
from src.core.logger import get_logger
from src.core.types import AIInferenceResult, SignalType
from src.data.features import FeatureEngine
from src.data.fetcher import MT5Fetcher
from src.data.hft_news_streamer import HFTNewsStreamer
from src.data.news_filter import NewsFilter
from src.data.nlp_finbert import FinBERT_Analyzer
from src.engine.ipc_bridge import IPCBridge
from src.models.gru_model import HAS_TF
from src.models.pattern_matcher import PatternMatcher
from src.models.trainer import ModelTrainer
from src.models.artifacts import FEATURE_SPEC_VERSION, sha256_file

logger = get_logger("engine.ai_engine")


class AIEngine:
    """Institutional multi-layer AI inference engine (DL/ML + KNN Pattern + HFT NLP + IPC)."""

    def __init__(self, symbol: str = SYMBOL):
        self.symbol = symbol
        self.fetcher = MT5Fetcher(symbol)
        self.model = None
        self.model_backend: str = "UNLOADED"
        self.scaler = None
        self.feature_columns: List[str] = list(FeatureEngine.FEATURE_COLUMNS)
        self.metadata: Dict[str, Any] = {}
        self.pattern_matcher: Optional[PatternMatcher] = None
        self.nlp_analyzer = FinBERT_Analyzer()
        self.llm_analyst = LLMAnalyst()
        self.news_filter = NewsFilter(currency="USD")
        self.hft_streamer: Optional[HFTNewsStreamer] = None

        self.last_display_signal: Optional[str] = None
        self.last_snapshot: Optional[Dict[str, Any]] = None
        self.last_result: Optional[AIInferenceResult] = None
        self.last_supertrend: Dict[str, Any] = {"direction": "BULLISH", "value": 0.0, "signal": None}

    def initialize(self) -> bool:
        return self.fetcher.initialize()

    def load_model(self, auto_train_if_incompatible: bool = True) -> bool:
        """
        Load scaler, metadata, and compatible model weights (Keras CNN-BiGRU or Sklearn).
        If existing weights have mismatched feature dimensions from legacy code, optionally
        re-trains cleanly on the local H4 dataset with zero leakage.
        """
        if os.path.exists(METADATA_PATH):
            try:
                with open(METADATA_PATH, "r", encoding="utf-8") as f:
                    self.metadata = json.load(f)
                self.feature_columns = self.metadata.get("feature_columns", list(FeatureEngine.FEATURE_COLUMNS))
            except Exception as e:
                logger.warning("Failed reading model metadata: %s", e)

        expected_n = len(self.feature_columns)
        self.model = None
        self.scaler = None
        self.model_backend = 'UNLOADED'
        backend = self.metadata.get('backend')
        model_path = MODEL_PATH if backend == 'CNN_BiGRU_Attention_Keras' else SKLEARN_MODEL_PATH
        hashes = self.metadata.get('artifact_sha256', {})
        try:
            compatible = (
                self.metadata.get('feature_spec_version') == FEATURE_SPEC_VERSION
                and self.feature_columns == list(FeatureEngine.FEATURE_COLUMNS)
                and self.metadata.get('time_steps') == TIME_STEPS
                and hashes.get('scaler') == sha256_file(SCALER_PATH)
                and hashes.get('model') == sha256_file(model_path)
            )
        except OSError:
            compatible = False
        if not compatible:
            logger.error('Model/scaler provenance missing or mismatched; train a verified artifact bundle.')
            return False
        scaler_ok = False
        if os.path.exists(SCALER_PATH):
            try:
                sc = joblib.load(SCALER_PATH)
                if getattr(sc, "n_features_in_", None) == expected_n:
                    self.scaler = sc
                    scaler_ok = True
                else:
                    logger.warning(
                        "Legacy scaler feature count (%s) != stationary feature count (%d).",
                        getattr(sc, "n_features_in_", None),
                        expected_n,
                    )
            except Exception as e:
                logger.warning("Could not load scaler: %s", e)

        if scaler_ok:
            # 1. Prefer Keras CNN-BiGRU-Attention if TensorFlow is installed and input shape matches
            if backend == 'CNN_BiGRU_Attention_Keras' and HAS_TF and os.path.exists(MODEL_PATH):
                try:
                    from tensorflow.keras.models import load_model as keras_load_model
                    m = keras_load_model(MODEL_PATH)
                    if tuple(m.input_shape[1:]) == (TIME_STEPS, expected_n):
                        self.model = m
                        self.model_backend = "CNN_BiGRU_Attention_Keras"
                        logger.info("Loaded Keras CNN-BiGRU-Attention model (%d features).", expected_n)
                        return True
                except Exception as e:
                    logger.warning("Keras model load skipped: %s", e)

            # 2. Load Sklearn Temporal Ensemble fallback
            if backend == 'Sklearn_Temporal_Ensemble' and os.path.exists(SKLEARN_MODEL_PATH):
                try:
                    self.model = joblib.load(SKLEARN_MODEL_PATH)
                    self.model_backend = "Sklearn_Temporal_Ensemble"
                    logger.info("Loaded Sklearn Temporal Ensemble model (%d features).", expected_n)
                    return True
                except Exception as e:
                    logger.warning("Sklearn model load failed: %s", e)

        if auto_train_if_incompatible:
            logger.info("No compatible stationary model found — running fast leakage-free auto-training...")
            self.initialize()
            self.train_model(prefer_dl=HAS_TF)
            return self.load_model(auto_train_if_incompatible=False)

        return False

    def setup_pattern_matcher(self, n_candles: int = 3500) -> bool:
        """Initialize scale-invariant PatternMatcher on historical H4 candles."""
        hist_df = self.fetcher.fetch_data("H4", n_candles, closed_only=True)
        if hist_df is not None and len(hist_df) > TIME_STEPS + 20:
            self.pattern_matcher = PatternMatcher(hist_df, window_size=TIME_STEPS, future_horizon=4)
            logger.info("PatternMatcher initialized with %d historical windows.", len(self.pattern_matcher.patterns))
            return True
        return False

    def start_hft_streamer(self) -> None:
        if self.hft_streamer is not None and self.hft_streamer.running:
            return
        self.hft_streamer = HFTNewsStreamer(nlp_analyzer=self.nlp_analyzer, currency="USD")
        self.hft_streamer.start()

    def stop_hft_streamer(self) -> None:
        if self.hft_streamer is not None:
            self.hft_streamer.stop()
            self.hft_streamer = None

    # Keep legacy private aliases for compatibility
    _start_hft_streamer = start_hft_streamer
    _stop_hft_streamer = stop_hft_streamer

    def _predict_raw_proba(self, X_seq: np.ndarray) -> np.ndarray:
        """Unified probability prediction returning array shape (N, 3) -> [HOLD, BUY, SELL]."""
        if self.model is None:
            raise RuntimeError("AI Model is not loaded. Call load_model() first.")
        if hasattr(self.model, "predict_proba"):
            return np.asarray(self.model.predict_proba(X_seq), dtype=np.float64)
        return np.asarray(self.model.predict(X_seq, verbose=0), dtype=np.float64)

    def predict_series(self, df_h4: pd.DataFrame) -> pd.DataFrame:
        """
        Batch out-of-sample AI inference over a historical H4 DataFrame (used by Backtest Engine).
        Returns DataFrame indexed by `time` with columns:
        [prob_hold, prob_buy, prob_sell, signal, confidence].
        """
        if self.model is None or self.scaler is None:
            if not self.load_model(auto_train_if_incompatible=True):
                raise RuntimeError("Cannot load or train AI model for batch backtest.")

        df_feat = FeatureEngine.add_features(df_h4)
        raw_mat = FeatureEngine.get_feature_matrix(df_feat, self.feature_columns)
        scaled = np.clip(self.scaler.transform(raw_mat), -6.0, 6.0).astype(np.float32)

        if len(scaled) < TIME_STEPS:
            return pd.DataFrame(columns=["time", "prob_hold", "prob_buy", "prob_sell", "signal", "confidence"])

        windows = np.lib.stride_tricks.sliding_window_view(scaled, (TIME_STEPS, scaled.shape[1]))[:, 0, :, :]
        probs = self._predict_raw_proba(windows)
        times = df_feat["time"].iloc[TIME_STEPS - 1 :].reset_index(drop=True)

        signals, confs = [], []
        for row in probs:
            p_h, p_b, p_s = float(row[0]), float(row[1]), float(row[2])
            sig, conf = self._apply_decision_gate(p_h, p_b, p_s, is_blocked=False)
            signals.append(sig.value)
            confs.append(conf)

        return pd.DataFrame({
            "time": times,
            "prob_hold": probs[:, 0],
            "prob_buy": probs[:, 1],
            "prob_sell": probs[:, 2],
            "signal": signals,
            "confidence": confs,
        })

    @staticmethod
    def _fuse_probabilities(
        prob_hold: float,
        prob_buy: float,
        prob_sell: float,
        pattern_bias: float,
        live_sentiment: float,
        is_burst: bool = False,
    ) -> Tuple[float, float, float]:
        """
        Combine DL probabilities + Pattern Matching + HFT Sentiment with strict
        non-negative clamping before renormalization (eliminates negative probabilities).
        """
        pb = prob_buy + pattern_bias * settings.pattern_weight
        ps = prob_sell - pattern_bias * settings.pattern_weight
        ph = prob_hold

        sent_w = settings.sentiment_weight + (settings.burst_sentiment_weight if is_burst else 0.0)
        if abs(live_sentiment) >= 0.15:
            shift = abs(live_sentiment) * sent_w
            if live_sentiment > 0:
                pb += shift
                ps -= shift * 0.5
            else:
                ps += shift
                pb -= shift * 0.5

        # Strict non-negative floor before normalization
        ph = max(1e-4, ph)
        pb = max(1e-4, pb)
        ps = max(1e-4, ps)
        total = ph + pb + ps
        return ph / total, pb / total, ps / total

    @staticmethod
    def _apply_decision_gate(
        prob_hold: float,
        prob_buy: float,
        prob_sell: float,
        is_blocked: bool,
    ) -> Tuple[SignalType, float]:
        """Multi-threshold directional confidence gate."""
        if is_blocked:
            return SignalType.NEUTRAL, 1.0

        min_p = settings.min_signal_prob
        margin = settings.min_signal_margin

        if prob_buy >= min_p and (prob_buy - prob_sell) >= margin:
            conf = prob_buy / max(prob_buy + prob_sell, 1e-8)
            return SignalType.LONG, float(conf)
        if prob_sell >= min_p and (prob_sell - prob_buy) >= margin:
            conf = prob_sell / max(prob_buy + prob_sell, 1e-8)
            return SignalType.SHORT, float(conf)
        return SignalType.NEUTRAL, float(prob_hold)

    def predict(self, dispatch_ipc: bool = False) -> Optional[Dict[str, Any]]:
        """Execute one full 3-layer AI inference cycle on confirmed closed H4 candles."""
        if self.model is None or self.scaler is None:
            if not self.load_model(auto_train_if_incompatible=True):
                return None

        if self.pattern_matcher is None:
            self.setup_pattern_matcher()

        df_h4 = self.fetcher.fetch_data("H4", 160, closed_only=True)
        if df_h4 is None or len(df_h4) < TIME_STEPS + 55:
            logger.warning("Insufficient H4 bars for inference (%s).", 0 if df_h4 is None else len(df_h4))
            return None

        df_feat = FeatureEngine.add_features(df_h4)
        if len(df_feat) < TIME_STEPS:
            logger.warning("Insufficient bars after feature warmup (%d < %d).", len(df_feat), TIME_STEPS)
            return None

        # Compute causal SuperTrend(10, 2.5) on H4 for regime confirmation
        df_st = FeatureEngine.compute_supertrend(df_h4, period=10, multiplier=2.5)
        st_last = df_st.iloc[-1]
        st_dir_int = int(st_last.get("st_direction", 1))
        st_dir_str = "BULLISH" if st_dir_int == 1 else "BEARISH"
        st_val = float(st_last["supertrend"]) if pd.notna(st_last.get("supertrend")) else float(st_last["close"])
        self.last_supertrend = {
            "direction": st_dir_str,
            "value": round(st_val, 2),
            "signal": st_last.get("st_signal"),
        }

        # 1. HFT News Sentiment (Zero-I/O read from background streamer, or calendar check)
        hft_data: Optional[Dict[str, Any]] = None
        if self.hft_streamer is not None and self.hft_streamer.running:
            hft_data = self.hft_streamer.get_aggregated_sentiment()
            live_sentiment = float(hft_data["composite_score"])
            sentiment_label = str(hft_data["dominant_label"])
            is_blocked = bool(hft_data["is_news_blocked"])
            news_msg = str(hft_data.get("news_block_reason", ""))
            is_burst = bool(hft_data.get("is_burst", False))
            sentiment_engine = self.nlp_analyzer.model_name
        else:
            is_blocked, news_msg = self.news_filter.check_news_block()
            live_sentiment = 0.0
            sentiment_label = "neutral"
            is_burst = False
            sentiment_engine = self.nlp_analyzer.model_name

        # 2. Stationary Feature Matrix & Deep Learning / ML Inference
        df_recent = df_feat.tail(TIME_STEPS)
        raw_mat = FeatureEngine.get_feature_matrix(df_recent, self.feature_columns)
        scaled = np.clip(self.scaler.transform(raw_mat), -6.0, 6.0).astype(np.float32)
        X_input = np.expand_dims(scaled, axis=0)

        pred = self._predict_raw_proba(X_input)[0]
        dl_hold, dl_buy, dl_sell = float(pred[0]), float(pred[1]), float(pred[2])

        # 3. Scale-Invariant Pattern Matching (self-match excluded)
        pattern_bias = 0.0
        pattern_similarity = 0.0
        similar_patterns: List[Dict[str, Any]] = []
        if self.pattern_matcher is not None:
            current_close_window = df_recent["close"].values
            similar_patterns = self.pattern_matcher.find_similar_patterns(
                current_close_window, top_k=5, exclude_last_n=TIME_STEPS
            )
            if similar_patterns:
                up_count = sum(1 for p in similar_patterns if p["future_change_pct"] > 0)
                down_count = sum(1 for p in similar_patterns if p["future_change_pct"] < 0)
                pattern_bias = (up_count - down_count) / float(len(similar_patterns))
                pattern_similarity = float(np.mean([p["similarity"] for p in similar_patterns]))

        # 4. Safe Probability Fusion (ML + SuperTrend + KNN Pattern + HFT NLP + LLM)
        st_bias = 0.35 if st_dir_int == 1 else -0.35
        llm_bias = 0.0
        active_prov = self.llm_analyst.active_provider
        if self.llm_analyst.last_analysis and active_prov is not None:
            llm_bias = float(self.llm_analyst.last_analysis.get("score", 0.0)) * float(
                active_prov.ensemble_weight
            )
        combined_pattern_bias = max(-1.0, min(1.0, pattern_bias * 0.65 + st_bias + llm_bias))

        prob_hold, prob_buy, prob_sell = self._fuse_probabilities(
            dl_hold, dl_buy, dl_sell, combined_pattern_bias, live_sentiment, is_burst=is_burst
        )
        if is_blocked:
            prob_buy, prob_sell, prob_hold = 0.0, 0.0, 1.0

        sig_enum, confidence = self._apply_decision_gate(prob_hold, prob_buy, prob_sell, is_blocked)
        display_signal = sig_enum.display_name

        latest_row = df_recent.iloc[-1]
        latest_price = float(latest_row["close"])
        candle_time = str(latest_row["time"])[:19] if "time" in df_recent.columns else ""
        latest_rsi = float(latest_row.get("rsi", 50.0))
        latest_ema_spread = float(latest_row.get("ema_spread_pct", 0.0))
        latest_macd_diff = float(latest_row.get("macd_diff", 0.0))
        latest_atr_norm = float(latest_row.get("atr_norm", 0.0))

        prev_signal = self.last_display_signal
        signal_changed = (prev_signal is None) or (display_signal != prev_signal)

        reason = self._build_signal_reason(
            prev_signal=prev_signal,
            display_signal=display_signal,
            latest_price=latest_price,
            prob_buy=prob_buy,
            prob_sell=prob_sell,
            prob_hold=prob_hold,
            dl_buy=dl_buy,
            dl_sell=dl_sell,
            pattern_bias=pattern_bias,
            live_sentiment=live_sentiment,
            is_blocked=is_blocked,
            news_msg=news_msg,
            is_burst=is_burst,
            rsi=latest_rsi,
            ema_spread_pct=latest_ema_spread,
            macd_diff=latest_macd_diff,
        )

        self.last_display_signal = display_signal
        self.last_snapshot = {
            "price": latest_price,
            "prob_buy": prob_buy,
            "prob_sell": prob_sell,
            "sentiment": live_sentiment,
            "pattern_bias": pattern_bias,
            "rsi": latest_rsi,
        }

        ipc_ok = False
        if dispatch_ipc:
            ipc_ok = IPCBridge.send_signal(
                sig_enum.value,
                confidence,
                audit_info={
                    "symbol": self.symbol,
                    "price": round(latest_price, 2),
                    "candle_time": candle_time,
                    "prev_signal": prev_signal or "INIT",
                    "display_signal": display_signal,
                    "signal_changed": signal_changed,
                    "prob_buy": round(prob_buy, 4),
                    "prob_sell": round(prob_sell, 4),
                    "prob_hold": round(prob_hold, 4),
                    "dl_buy": round(dl_buy, 4),
                    "dl_sell": round(dl_sell, 4),
                    "dl_hold": round(dl_hold, 4),
                    "pattern_bias": round(pattern_bias, 3),
                    "pattern_similarity": round(pattern_similarity, 4),
                    "sentiment": round(live_sentiment, 4),
                    "rsi": round(latest_rsi, 2),
                    "model_backend": self.model_backend,
                    "reason": reason,
                },
            )

        result = AIInferenceResult(
            symbol=self.symbol,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            candle_time=candle_time,
            price=round(latest_price, 2),
            signal=sig_enum.value,
            display_signal=display_signal,
            prev_signal=prev_signal,
            signal_changed=signal_changed,
            confidence=round(confidence, 4),
            prob_buy=round(prob_buy, 4),
            prob_sell=round(prob_sell, 4),
            prob_hold=round(prob_hold, 4),
            dl_prob_buy=round(dl_buy, 4),
            dl_prob_sell=round(dl_sell, 4),
            dl_prob_hold=round(dl_hold, 4),
            pattern_bias=round(pattern_bias, 3),
            pattern_similarity=round(pattern_similarity, 4),
            pattern_matches=similar_patterns,
            sentiment=round(live_sentiment, 4),
            sentiment_label=sentiment_label,
            sentiment_engine=sentiment_engine,
            is_blocked=is_blocked,
            news_msg=news_msg if is_blocked else "",
            rsi=round(latest_rsi, 2),
            ema_spread_pct=round(latest_ema_spread, 4),
            macd_diff=round(latest_macd_diff, 4),
            atr_norm=round(latest_atr_norm, 4),
            model_backend=self.model_backend,
            reason=reason,
            ipc_success=ipc_ok,
            hft_data=hft_data,
        )
        self.last_result = result
        out_dict = result.to_dict()
        out_dict['data_source'] = df_h4.attrs.get('source', 'UNKNOWN')
        out_dict["supertrend"] = dict(self.last_supertrend)
        if not dispatch_ipc:
            IPCBridge.record_inference(out_dict)
        return out_dict

    def run_llm_analysis(self, custom_question: Optional[str] = None) -> Dict[str, Any]:
        """Run deep market commentary via configured AI Provider (OpenAI/Gemini/Claude/Ollama/Local)."""
        if self.last_result is None:
            self.predict(dispatch_ipc=False)
        r = self.last_result
        ctx = {
            "symbol": self.symbol,
            "price": r.price if r else 0.0,
            "candle_time": r.candle_time if r else "",
            "supertrend_direction": self.last_supertrend.get("direction", "BULLISH"),
            "supertrend_value": self.last_supertrend.get("value", 0.0),
            "ai_signal": r.display_signal if r else "NEUTRAL",
            "prob_buy": r.prob_buy if r else 0.33,
            "prob_sell": r.prob_sell if r else 0.33,
            "prob_hold": r.prob_hold if r else 0.34,
            "rsi": r.rsi if r else 50.0,
            "ema_spread_pct": r.ema_spread_pct if r else 0.0,
            "macd_diff": r.macd_diff if r else 0.0,
            "atr_usd": round((r.atr_norm / 100.0) * r.price, 2) if (r and r.price > 0) else 15.0,
            "pattern_bias": r.pattern_bias if r else 0.0,
            "sentiment": r.sentiment if r else 0.0,
            "sentiment_label": r.sentiment_label if r else "neutral",
            "news_blocked": r.is_blocked if r else False,
            "top_headlines": [
                h.get("headline", "") for h in (r.hft_data or {}).get("latest_headlines", [])[:4]
            ] if r else [],
        }
        return self.llm_analyst.analyze_market(ctx, custom_question=custom_question)

    @staticmethod
    def _build_signal_reason(
        prev_signal: Optional[str],
        display_signal: str,
        latest_price: float,
        prob_buy: float,
        prob_sell: float,
        prob_hold: float,
        dl_buy: float,
        dl_sell: float,
        pattern_bias: float,
        live_sentiment: float,
        is_blocked: bool,
        news_msg: str,
        is_burst: bool,
        rsi: float,
        ema_spread_pct: float,
        macd_diff: float,
    ) -> str:
        if is_blocked:
            return f"News Shield active at ${latest_price:.2f} ({news_msg}) — forcing NEUTRAL."

        parts = []
        if prev_signal and prev_signal != display_signal:
            parts.append(f"Regime shift {prev_signal} -> {display_signal} at ${latest_price:.2f}")
        else:
            parts.append(f"Hold {display_signal} at ${latest_price:.2f}")

        if display_signal == "BUY_STRONG":
            parts.append(f"P(BUY)={prob_buy*100:.1f}% beats P(SELL) by {(prob_buy-prob_sell)*100:.1f}%")
        elif display_signal == "SELL_STRONG":
            parts.append(f"P(SELL)={prob_sell*100:.1f}% beats P(BUY) by {(prob_sell-prob_buy)*100:.1f}%")
        else:
            parts.append(f"Sideway/uncertain (B:{prob_buy*100:.1f}% S:{prob_sell*100:.1f}% H:{prob_hold*100:.1f}%)")

        drivers = [f"Model(B:{dl_buy*100:.1f}%/S:{dl_sell*100:.1f}%)"]
        if abs(pattern_bias) > 0:
            drivers.append(f"KNN({pattern_bias:+.2f})")
        if abs(live_sentiment) > 0.05:
            tag = " [Burst]" if is_burst else ""
            drivers.append(f"NLP({live_sentiment:+.2f}{tag})")
        ema_tag = "EMA20>50" if ema_spread_pct >= 0 else "EMA20<50"
        macd_tag = "MACD+" if macd_diff >= 0 else "MACD-"
        drivers.append(f"RSI={rsi:.1f}, {ema_tag}, {macd_tag}")
        parts.append(" | ".join(drivers))
        return ". ".join(parts)

    def train_model(self, prefer_dl: bool = True, epochs: int = 50) -> Dict[str, Any]:
        """Train model cleanly on H4 dataset with zero data leakage."""
        df = self.fetcher.fetch_data("H4", 5000, closed_only=True)
        if df is None or len(df) < 200:
            raise RuntimeError("Not enough H4 candles to train AI model.")
        df_feat = FeatureEngine.add_features(df)
        trainer = ModelTrainer(time_steps=TIME_STEPS)
        meta = trainer.train(df_feat, prefer_dl=prefer_dl, epochs=epochs)
        self.load_model(auto_train_if_incompatible=False)
        return meta

    def run_loop(self, interval_seconds: int = 15) -> None:
        if not self.load_model(auto_train_if_incompatible=True):
            logger.error("Could not load or train AI model.")
            return
        self.start_hft_streamer()
        time.sleep(2)
        self.setup_pattern_matcher()

        cycle = 0
        while True:
            try:
                cycle += 1
                res = self.predict(dispatch_ipc=True)
                if res:
                    logger.info(
                        "[Cycle #%d] %s | Conf=%.1f%% | B=%.1f%% S=%.1f%% H=%.1f%% | Sent=%+.3f",
                        cycle,
                        res["display_signal"],
                        res["confidence"] * 100,
                        res["prob_buy"] * 100,
                        res["prob_sell"] * 100,
                        res["prob_hold"] * 100,
                        res["sentiment"],
                    )
                time.sleep(interval_seconds)
            except KeyboardInterrupt:
                self.stop_hft_streamer()
                break

    def shutdown(self) -> None:
        self.stop_hft_streamer()
        self.fetcher.shutdown()
