# -*- coding: utf-8 -*-
"""
Script: Diagnostic & Evaluation Suite for VQuant AI Engine
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.data.features import FeatureEngine
from src.data.historical_loader import load_cached_data
from src.engine.ai_engine import AIEngine


def test_ai_health() -> None:
    print("=" * 70)
    print("1. VQUANT AI ENGINE HEALTH CHECK")
    print("=" * 70)

    engine = AIEngine()
    engine.initialize()
    loaded = engine.load_model(auto_train_if_incompatible=True)
    engine.setup_pattern_matcher()

    print(f"[*] Model Backend   : {'[OK] ' + engine.model_backend if loaded else '[FAIL]'}")
    print(f"[*] Stationary Spec : {len(engine.feature_columns)} causal features")
    print(f"[*] Pattern Matcher : {len(engine.pattern_matcher.patterns) if engine.pattern_matcher else 0} windows")
    print(f"[*] NLP Engine      : {engine.nlp_analyzer.model_name}")

    print("\n" + "=" * 70)
    print("2. LIVE INFERENCE CYCLE (CLOSED H4 CANDLES)")
    print("=" * 70)
    res = engine.predict(dispatch_ipc=True)
    if not res:
        print("[FAIL] Prediction returned None.")
        return

    print(f"-> SIGNAL      : [{res['display_signal']}] ({res['signal']})")
    print(f"-> CONFIDENCE  : {res['confidence']*100:.2f}%")
    print(f"-> PROBS       : BUY={res['prob_buy']*100:.1f}% | HOLD={res['prob_hold']*100:.1f}% | SELL={res['prob_sell']*100:.1f}%")
    print(f"-> KNN PATTERN : bias={res['pattern_bias']:+.2f} | avg_sim={res['pattern_similarity']*100:.1f}%")
    print(f"-> NLP SENT    : {res['sentiment']:+.3f} ({res['sentiment_engine']})")
    print(f"-> IPC BRIDGE  : {'[OK]' if res['ipc_success'] else '[FAIL]'}")
    print(f"-> REASON      : {res['reason']}")

    df = load_cached_data("H4")
    df_feat = FeatureEngine.add_features(df)
    print(f"\n[*] H4 Dataset : {len(df):,} raw candles -> {len(df_feat):,} valid stationary rows")
    print("=" * 70)


if __name__ == "__main__":
    test_ai_health()
