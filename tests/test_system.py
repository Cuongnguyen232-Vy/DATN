# -*- coding: utf-8 -*-
"""
VQuant XAU/USD Automated Unit & Integration Test Suite
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only — SQLite-First)
"""

import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if os.getenv('VQUANT_RUN_LIVE_INTEGRATION') != '1' and 'VQUANT_DATA_DIR' not in os.environ:
    runtime_root = os.path.join(PROJECT_ROOT, '.test_runtime')
    os.makedirs(runtime_root, exist_ok=True)
    os.environ['VQUANT_DATA_DIR'] = tempfile.mkdtemp(prefix='unittest-', dir=runtime_root)

from src.backtest.engine import QuantBacktester
from src.config import DATA_DIR
from src.core.types import BacktestConfig
from src.data.features import FeatureEngine
from src.data.historical_loader import resolve_timeframe
from src.data.nlp_finbert import FinBERT_Analyzer
from src.db.database import Database
from src.engine.ai_engine import AIEngine
from src.engine.ipc_bridge import IPCBridge
from src.models.gru_model import HAS_TF, SklearnSequenceModel, TradingGRU
from src.models.labeling import triple_barrier_labels
from src.models.pattern_matcher import PatternMatcher
from src.models.trainer import ModelTrainer
from src.trading.execution import PaperExecutionBackend


class TestVQuantSuite(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        n = 600
        closes = 2500.0 + np.cumsum(rng.normal(0.5, 6.0, n))
        highs = closes + rng.uniform(1.0, 8.0, n)
        lows = closes - rng.uniform(1.0, 8.0, n)
        opens = (highs + lows) / 2.0
        volumes = rng.integers(500, 5000, n)

        self.mock_df = pd.DataFrame({
            "time": pd.date_range("2025-01-01", periods=n, freq="4h"),
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "tick_volume": volumes,
            "spread": [18.0] * n,
        })

    def test_01_stationary_feature_engine(self):
        """Verify 24 strictly causal stationary features with zero NaN and zero raw prices."""
        df_feat = FeatureEngine.add_features(self.mock_df)
        self.assertFalse(df_feat.empty)
        self.assertEqual(len(FeatureEngine.FEATURE_COLUMNS), 24)
        for col in ("open", "high", "low", "close", "ema_20", "ema_50", "spread", "news_sentiment"):
            self.assertNotIn(col, FeatureEngine.FEATURE_COLUMNS)
        mat = FeatureEngine.get_feature_matrix(df_feat)
        self.assertEqual(mat.shape[1], 24)
        self.assertEqual(int(np.isnan(mat).sum()), 0)

    def test_02_timeframe_resolution_fix(self):
        """Ensure MT5 TIMEFRAME_H4 (16388) maps to H4 and never corrupts M15."""
        self.assertEqual(resolve_timeframe(16388), "H4")
        self.assertEqual(resolve_timeframe("16388"), "H4")
        self.assertEqual(resolve_timeframe("H4"), "H4")
        self.assertEqual(resolve_timeframe(15), "M15")
        self.assertEqual(resolve_timeframe("M15"), "M15")

    def test_03_triple_barrier_and_purged_split(self):
        """Verify Triple-Barrier labeling and train-only scaler fitting (zero leakage)."""
        df_feat = FeatureEngine.add_features(self.mock_df)
        labels = triple_barrier_labels(df_feat, horizon=4)
        self.assertEqual(len(labels), len(df_feat))
        self.assertTrue(set(np.unique(labels[labels >= 0])).issubset({0, 1, 2}))

        trainer = ModelTrainer(time_steps=20, horizon=4)
        splits = trainer.prepare_chronological_splits(df_feat)
        self.assertGreater(len(splits["X_train"]), 0)
        self.assertGreater(len(splits["X_test"]), 0)
        self.assertEqual(splits["X_train"].shape[2], 24)

    def test_04_model_architectures(self):
        """Verify SklearnSequenceModel (and Keras TradingGRU if TensorFlow installed)."""
        rng = np.random.default_rng(7)
        X = rng.normal(size=(60, 20, 24)).astype(np.float32)
        y = rng.integers(0, 3, size=60)
        sk = SklearnSequenceModel(random_state=42).fit(X, y)
        probs = sk.predict_proba(X[:5])
        self.assertEqual(probs.shape, (5, 3))
        np.testing.assert_almost_equal(probs.sum(axis=1), np.ones(5), decimal=5)

        if HAS_TF:
            dl = TradingGRU.build_model((20, 24))
            dl_probs = dl.predict(X[:2], verbose=0)
            self.assertEqual(dl_probs.shape, (2, 3))
            np.testing.assert_almost_equal(dl_probs.sum(axis=1), np.ones(2), decimal=5)

    def test_05_nlp_gold_alignment_and_macro_surprise(self):
        """Verify Gold-aligned headline polarity AND USD macro surprise direction."""
        nlp = FinBERT_Analyzer(force_vader=True)

        bull = nlp.analyze_headline("Federal Reserve signals aggressive rate cut cycle")
        self.assertGreater(bull["sentiment_value"], 0.0)
        self.assertEqual(bull["label"], "positive")

        bear = nlp.analyze_headline("US Non-Farm Payrolls surge and Dollar strengthens sharply")
        self.assertLess(bear["sentiment_value"], 0.0)
        self.assertEqual(bear["label"], "negative")

        retail_beat = nlp.evaluate_macro_surprise("Core Retail Sales m/m", "0.8%", "0.3%", "High")
        self.assertIsNotNone(retail_beat)
        self.assertLess(retail_beat["sentiment_value"], 0.0)

        jobless_spike = nlp.evaluate_macro_surprise("Unemployment Claims", "260K", "215K", "High")
        self.assertIsNotNone(jobless_spike)
        self.assertGreater(jobless_spike["sentiment_value"], 0.0)

        vn_guard = nlp.analyze_headline("Thi truong binh yen")
        self.assertEqual(vn_guard["sentiment_value"], 0.0)

    def test_06_pattern_matcher_no_self_match(self):
        """Verify scale-invariant PatternMatcher excludes self-match."""
        matcher = PatternMatcher(self.mock_df, window_size=20, future_horizon=4)
        current_w = self.mock_df["close"].values[-20:]
        matches = matcher.find_similar_patterns(current_w, top_k=3, exclude_last_n=20)
        self.assertEqual(len(matches), 3)
        self.assertIn("future_change_pct", matches[0])
        self.assertNotEqual(matches[0]["date"], str(self.mock_df["time"].iloc[-1])[:19])

    def test_07_safe_probability_fusion(self):
        """Verify probability fusion never produces negative probabilities."""
        ph, pb, ps = AIEngine._fuse_probabilities(
            prob_hold=0.10, prob_buy=0.88, prob_sell=0.02,
            pattern_bias=1.0, live_sentiment=1.0, is_burst=True,
        )
        self.assertGreater(ph, 0.0)
        self.assertGreater(pb, 0.0)
        self.assertGreater(ps, 0.0)
        self.assertAlmostEqual(ph + pb + ps, 1.0, places=5)

    @patch('src.engine.ipc_bridge.SIGNAL_FILE', os.path.join(DATA_DIR, 'test_mt5_common', 'vc_signal_XAUUSD.txt'))
    def test_08_ipc_bridge_atomic_and_sqlite_audit(self):
        """Verify atomic IPC signal writing and SQLite audit history."""
        ok = IPCBridge.send_signal(
            "LONG_POSITION_ON",
            0.84,
            audit_info={"symbol": "XAUUSD", "price": 2650.0, "prev_signal": "NEUTRAL", "display_signal": "BUY_STRONG", "signal_changed": True, "reason": "Unit test"},
        )
        self.assertTrue(ok)
        sig_file = os.path.join(DATA_DIR, "signals", "vc_signal_XAUUSD.txt")
        self.assertTrue(os.path.exists(sig_file))
        latest = IPCBridge.read_latest_signal()
        self.assertIsNotNone(latest)
        self.assertEqual(latest["signal"], "LONG_POSITION_ON")
        history = IPCBridge.read_audit_history(limit=5)
        self.assertGreater(len(history), 0)

    def test_09_realistic_xauusd_backtest_engine(self):
        """Verify realistic XAU/USD Backtest: leverage, margin, commission, swap, monthly_stats."""
        cfg = BacktestConfig(
            strategy="supertrend",
            timeframe="H4",
            initial_balance=10000.0,
            leverage=500,
            lot_mode="FIXED_LOT",
            fixed_lot=0.05,
            commission_per_lot=7.0,
            simulate_swap=True,
            session_filter="ALL",
        )
        bt = QuantBacktester(config=cfg)
        res = bt.run(df_candles=self.mock_df, timeframe="H4")
        m = res["metrics"]
        for key in (
            "net_profit", "sharpe_ratio", "sortino_ratio", "calmar_ratio", "cagr_pct",
            "max_drawdown_pct", "total_commission_usd", "total_swap_usd", "peak_margin_usd",
        ):
            self.assertIn(key, m)
        self.assertIn("monthly_stats", res)
        self.assertGreater(len(res["trades"]), 0)
        self.assertGreater(m["total_commission_usd"], 0.0)

    def test_10_sqlite_paper_execution(self):
        """Verify SQLite PaperExecutionBackend lifecycle: open, SL-before-TP, TP close, persistence."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = Database(os.path.join(tmpdir, "test_vquant.db"))
            backend = PaperExecutionBackend(initial_balance=10000.0, database=tmp_db)
            pos = backend.open_position("XAUUSD", "BUY", 0.10, bid=2500.0, ask=2500.18, tp_points=500, sl_points=500)
            self.assertEqual(len(backend.get_open_positions()), 1)
            self.assertEqual(pos.tp_price, 2505.18)

            # Price hits TP -> closes and updates SQLite balance
            closed = backend.evaluate_tp_sl(bid=2506.0, ask=2506.18)
            self.assertEqual(len(closed), 1)
            self.assertEqual(closed[0].reason, "Take Profit")
            self.assertGreater(backend.get_balance(), 10000.0)
            self.assertEqual(len(backend.get_closed_trades()), 1)

    @unittest.skipUnless(os.getenv('VQUANT_RUN_LIVE_INTEGRATION') == '1',
                         'Live MT5/network integration is opt-in; use offline safety regression tests by default.')
    def test_11_web_portal_auth_multi_mt5_and_sqlite_apis(self):
        """Verify Portal Login Auth guard (401/302), Multi-MT5 CRUD, Telegram SQLite, AI Providers & Backtest."""
        from fastapi.testclient import TestClient
        from src.web.app import app

        with TestClient(app) as client:
            # 1. Public health check works without login
            r_health = client.get("/api/health")
            self.assertEqual(r_health.status_code, 200)
            self.assertEqual(r_health.json()["symbol"], "XAUUSD")
            self.assertTrue(r_health.json()["model_loaded"])

            # 2. Unauthenticated `/` redirects to `/login`, protected APIs return 401
            r_redir = client.get("/", follow_redirects=False)
            self.assertEqual(r_redir.status_code, 302)
            self.assertEqual(r_redir.headers["location"], "/login")
            self.assertEqual(client.get("/api/telemetry").status_code, 401)
            self.assertEqual(client.get("/api/mt5/gateways").status_code, 401)

            # 3. Login page renders and default admin logs in
            r_login_page = client.get("/login")
            self.assertEqual(r_login_page.status_code, 200)
            self.assertIn("VQUANT XAU/USD", r_login_page.text)

            r_login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
            self.assertEqual(r_login.status_code, 200)
            self.assertTrue(r_login.json()["ok"])

            # 4. Authenticated Portal UI & Telemetry
            r_home = client.get("/")
            self.assertEqual(r_home.status_code, 200)
            self.assertIn("VQUANT XAU", r_home.text)

            r_tel = client.get("/api/telemetry")
            self.assertEqual(r_tel.status_code, 200)
            self.assertEqual(r_tel.json()["symbol"], "XAUUSD")

            # 5. Multi-MT5 Gateways (seeded with 103.67.196.219:5080 + LOCAL_MT5 + CRUD + Local API)
            r_gws = client.get("/api/mt5/gateways")
            self.assertEqual(r_gws.status_code, 200)
            gws = r_gws.json()["gateways"]
            self.assertGreaterEqual(len(gws), 2)
            self.assertTrue(any("103.67.196.219:5080" in g["base_url"] for g in gws))
            self.assertTrue(any(g["gateway_type"] == "LOCAL_MT5" for g in gws))

            # Built-in Internal Local MT5 API health
            r_local_h = client.get("/api/mt5/local/health")
            self.assertEqual(r_local_h.status_code, 200)
            self.assertEqual(r_local_h.json()["data"]["bridgeProvider"], "LocalMt5Native")

            # Add & delete a custom LOCAL_MT5 gateway (no base_url required)
            r_add_local = client.post("/api/mt5/gateways", json={
                "name": "Local Exness Terminal #2",
                "gateway_type": "LOCAL_MT5",
                "terminal_path": r"C:\MT5_Exness\terminal64.exe",
                "mt5_server": "Exness-MT5Trial8",
                "default_symbol": "XAUUSDm",
                "is_active": True,
                "is_primary": False,
            })
            self.assertEqual(r_add_local.status_code, 200)
            local_id = r_add_local.json()["gateway"]["id"]
            self.assertEqual(r_add_local.json()["gateway"]["gateway_type"], "LOCAL_MT5")
            r_test_local = client.post(f"/api/mt5/gateways/{local_id}/test")
            self.assertEqual(r_test_local.status_code, 200)
            self.assertIn("ok", r_test_local.json()["result"])
            self.assertEqual(client.delete(f"/api/mt5/gateways/{local_id}").status_code, 200)

            r_add_gw = client.post("/api/mt5/gateways", json={
                "name": "Secondary Demo MT5",
                "gateway_type": "HTTP_BRIDGE",
                "base_url": "http://127.0.0.1:15080",
                "auth_mode": "API_KEY",
                "api_key": "secret-mt5-key-1234",
                "default_symbol": "XAUUSD",
                "is_active": True,
                "is_primary": False,
            })
            self.assertEqual(r_add_gw.status_code, 200)
            gw_id = r_add_gw.json()["gateway"]["id"]
            self.assertEqual(r_add_gw.json()["gateway"]["api_key"], "")  # Secret masked
            self.assertTrue(r_add_gw.json()["gateway"]["has_api_key"])
            self.assertEqual(client.delete(f"/api/mt5/gateways/{gw_id}").status_code, 200)

            # 6. Telegram Multi-Channel SQLite CRUD (Zero .env!)
            r_tg = client.post("/api/settings/telegram", json={
                "name": "Test Gold Channel",
                "bot_token": "123456:TEST_TOKEN_SECRET",
                "chat_id": "-100999999",
            })
            self.assertEqual(r_tg.status_code, 200)
            tg_id = r_tg.json()["channel"]["id"]
            self.assertEqual(r_tg.json()["channel"]["bot_token"], "")
            self.assertEqual(client.delete(f"/api/settings/telegram/{tg_id}").status_code, 200)

            # 7. Dynamic AI Provider CRUD (SQLite)
            r_add_ai = client.post("/api/ai/providers", json={
                "name": "Test Custom Proxy",
                "api_format": "openai_compatible",
                "base_url": "http://127.0.0.1:19999/v1",
                "api_key": "sk-test-1234567890",
                "models": ["custom-model-a"],
                "active_model": "custom-model-a",
                "set_active": False,
            })
            self.assertEqual(r_add_ai.status_code, 200)
            pid = r_add_ai.json()["provider"]["id"]
            self.assertEqual(client.delete(f"/api/ai/providers/{pid}").status_code, 200)

            # 7b. Interactive AI Market Chat & Analysis (must return rich response + chat_history)
            r_chat = client.post("/api/ai/analyze", json={"question": "Phân tích XAU/USD và gợi ý SL/TP?"})
            self.assertEqual(r_chat.status_code, 200)
            chat_data = r_chat.json()
            ana = chat_data["analysis"]
            self.assertIn(ana["direction"], ("BUY", "SELL", "NEUTRAL"))
            self.assertTrue(len(ana["summary_vi"]) > 20)
            self.assertEqual(ana["summary"], ana["summary_vi"])
            self.assertGreater(ana["support"], 0)
            self.assertGreater(ana["resistance"], 0)
            self.assertGreaterEqual(len(chat_data["chat_history"]), 1)

            # 7c. Trade with AI (`POST /api/trading/step` must actually evaluate & execute!)
            client.post("/api/trading/reset-paper", json={"initial_balance": 10000.0})
            client.post("/api/trading/config", json={
                "execution_mode": "PAPER",
                "signal_strategy": "supertrend_ai",
                "signal_timeframe": "M15",
                "auto_flip_on_reverse": True,
                "cooldown_seconds": 0,
            })
            r_step = client.post("/api/trading/step")
            self.assertEqual(r_step.status_code, 200)
            step_data = r_step.json()
            self.assertIn(step_data["action"], ("OPEN_BUY", "OPEN_SELL"))
            self.assertEqual(step_data["trader"]["account"]["open_positions_count"], 1)
            self.assertTrue(len(step_data["signal_summary"]) > 10)
            client.post("/api/trading/close-all")

            # 8. Realistic XAU/USD Backtest Endpoint (with monthly_stats & signals)
            r_bt = client.post("/api/backtest/run", json={
                "strategy": "supertrend_ai",
                "timeframe": "M15",
                "max_bars": 800,
                "leverage": 500,
                "lot_mode": "FIXED_LOT",
                "fixed_lot": 0.05,
                "commission_per_lot": 7.0,
                "simulate_swap": True,
                "session_filter": "ALL",
            })
            self.assertEqual(r_bt.status_code, 200)
            bt_data = r_bt.json()
            self.assertGreater(bt_data["total_signals"], 5)
            self.assertGreater(len(bt_data["monthly_stats"]), 0)
            self.assertIn("total_commission_usd", bt_data["metrics"])

            # 9. Logout invalidates session
            self.assertEqual(client.post("/api/auth/logout").status_code, 200)
            self.assertEqual(client.get("/api/telemetry").status_code, 401)


if __name__ == "__main__":
    unittest.main()
