"""Offline regression suite. No MT5 terminal, network or production database."""
import os
import socket
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.core.types import BacktestConfig, ExecutionMode, RiskConfig, SignalType, PositionRecord
from src.db.database import Database
from src.trading.ai_trader import AITrader
from src.trading.execution import PaperExecutionBackend, MT5GatewayExecutionBackend, MT5IPCExecutionBackend
from src.trading.market_guard import validate_quote, validate_candle_time
from src.models.trainer import ModelTrainer
from src.data.historical_loader import resolve_timeframe
from src.backtest.engine import QuantBacktester

with patch('src.engine.ai_engine.FinBERT_Analyzer', return_value=Mock()):
    from src.web.routes import trading, mt5, settings, ai, backtest
    from src.web.deps import get_current_user
    from src.web.state import PortalState


@pytest.fixture(autouse=True)
def no_external_connections():
    real_connect = socket.socket.connect
    def local_only(sock, address):
        # asyncio on Windows uses a loopback socketpair for its own event loop.
        if isinstance(address, tuple) and address[0] in ('127.0.0.1', '::1'):
            return real_connect(sock, address)
        raise AssertionError('Network forbidden in regression tests')
    with patch('socket.socket.connect', new=local_only), \
         patch('requests.sessions.Session.request', side_effect=AssertionError('HTTP forbidden')), \
         patch('src.mt5.local_client.LocalMT5Client._ensure_connected', side_effect=AssertionError('MT5 forbidden')):
        yield


@pytest.fixture
def trader(tmp_path):
    engine = Mock()
    engine.fetcher.get_latest_quote.return_value = {'bid': 2500.0, 'ask': 2500.18, 'source': 'OFFLINE_CACHE'}
    engine.news_filter.check_news_block.return_value = (False, '')
    engine.last_result = None
    with patch('src.trading.ai_trader.TelegramNotifier'), patch('src.trading.ai_trader.db'):
        obj = AITrader(ai_engine=engine, risk_config=RiskConfig(cooldown_seconds=0))
    obj.paper_backend = PaperExecutionBackend(database=Database(str(tmp_path / 'paper.db')))
    obj.notifier = Mock()
    obj._notify_trade = Mock()
    return obj


@pytest.mark.parametrize('module', [trading, mt5, settings, ai, backtest])
def test_viewer_cannot_mutate_any_router(module):
    app = FastAPI()
    app.include_router(module.router)
    app.dependency_overrides[get_current_user] = lambda: {'id': 'viewer', 'role': 'VIEWER'}
    client = TestClient(app)
    for route in module.router.routes:
        for method in route.methods & {'POST', 'PUT', 'PATCH', 'DELETE'}:
            path = route.path
            import re
            path = re.sub(r'\{[^}]+\}', '123', path)
            response = client.request(method, path, json={})
            assert response.status_code == 403, (method, path, response.text)


def test_admin_can_toggle_but_anonymous_cannot():
    app = FastAPI()
    app.include_router(trading.router)
    client = TestClient(app)
    assert client.post('/api/trading/toggle', json={'enabled': False}).status_code == 401
    app.dependency_overrides[get_current_user] = lambda: {'role': 'ADMIN'}
    with patch.object(trading.portal_state.trader, 'set_enabled', return_value={'ok': True}) as toggle:
        assert client.post('/api/trading/toggle', json={'enabled': False}).status_code == 200
        toggle.assert_called_once_with(False)


def test_startup_inference_never_dispatches_ipc():
    with patch('src.web.state.AIEngine') as cls, patch('src.web.state.AITrader'), \
         patch('src.web.state.TelegramNotifier'), patch('src.web.state.threading.Thread'):
        state = PortalState()
        state.startup()
        cls.return_value.predict.assert_called_once_with(dispatch_ipc=False)


def test_paused_trader_monitors_tp_without_prediction(trader):
    trader.paper_backend.open_position('XAUUSD', 'BUY', .01, 2490, 2490.18, tp_points=100)
    result = trader.step()
    assert result['action'] == 'MONITORING'
    assert trader.paper_backend.get_open_positions() == []
    trader.ai_engine.predict.assert_not_called()


def test_paper_inference_never_dispatches_ipc(trader):
    trader._evaluate_effective_signal = Mock(return_value=(SignalType.LONG.value, .8, 'test'))
    trader.ai_engine.predict.return_value = {'is_blocked': False}
    assert trader.step(force_execute=True)['action'] == 'OPEN_BUY'
    trader.ai_engine.predict.assert_called_once_with(dispatch_ipc=False)


@pytest.mark.parametrize('guard', ['exposure', 'count', 'news', 'drawdown'])
def test_manual_order_obeys_risk_limits(trader, guard):
    if guard == 'exposure':
        trader.risk_config.max_total_lots = .01
    elif guard == 'count':
        trader.risk_config.max_open_positions = 0
    elif guard == 'news':
        trader.ai_engine.news_filter.check_news_block.return_value = (True, 'red news')
    else:
        trader.paper_backend.open_position('XAUUSD', 'BUY', 1, 3000, 3000.18)
    before = len(trader.paper_backend.get_open_positions())
    with pytest.raises(ValueError):
        trader.place_manual_order('BUY', .02)
    assert len(trader.paper_backend.get_open_positions()) == before


def test_explicit_paper_never_uses_live_backend(trader):
    trader.risk_config.execution_mode = ExecutionMode.MT5_GATEWAY
    trader.mt5_gw_backend = Mock()
    result = trader.place_manual_order('BUY', .01, gateway_id='PAPER')
    assert result['gateway_name'] == 'Paper Broker (SQLite)'
    trader.mt5_gw_backend.open_position.assert_not_called()


@pytest.mark.parametrize('quote', [
    {'bid': 2500, 'ask': 2501, 'source': 'OFFLINE_CACHE'},
    {'bid': 2500, 'ask': 2501, 'source': 'MT5', 'time': '2020-01-01 00:00:00'},
    {'bid': 2500, 'ask': 2499, 'source': 'MT5'},
    {'bid': float('nan'), 'ask': 2501, 'source': 'MT5'},
])
def test_live_rejects_invalid_or_stale_quote(quote):
    with pytest.raises(ValueError):
        validate_quote(quote, live=True)


def test_live_accepts_fresh_quote():
    validate_quote({'bid': 2500, 'ask': 2501, 'source': 'MT5',
                    'time': datetime.now(timezone.utc).isoformat()}, live=True)


def test_gateway_read_failure_is_not_empty_portfolio():
    from src.mt5.manager import MT5GatewayManager
    manager = MT5GatewayManager(database=Mock())
    manager.db.get_mt5_gateway.return_value = {'gateway_type': 'LOCAL_MT5'}
    client = Mock()
    client.get_positions.side_effect = RuntimeError('Disconnected')
    with patch.object(manager, 'get_client', return_value=client), pytest.raises(RuntimeError, match='unavailable'):
        manager.get_gateway_positions('test')


def test_gateway_cannot_trade_without_snapshot():
    backend = MT5GatewayExecutionBackend(manager=Mock())
    backend.execution_gateway_id = Mock(return_value='one')
    backend.get_open_positions = Mock(side_effect=RuntimeError('Disconnected'))
    with pytest.raises(RuntimeError):
        backend.open_position('XAUUSD', 'BUY', .01, 2500, 2501)
    backend.manager.execute_market_order.assert_not_called()


def test_ipc_does_not_create_synthetic_trade():
    backend = MT5IPCExecutionBackend()
    assert not isinstance(backend, PaperExecutionBackend)
    with pytest.raises(RuntimeError, match='IPC'):
        backend.open_position('XAUUSD', 'BUY', .01, 2500, 2501)


def test_ipc_local_mirror_is_not_delivery(tmp_path):
    from src.engine.ipc_bridge import IPCBridge
    def fake_write(path, content):
        if 'mt5_unavailable' in path:
            raise OSError('unavailable')
    with patch('src.engine.ipc_bridge.SIGNAL_FILE', str(tmp_path / 'mt5_unavailable/signal.txt')), \
         patch.object(IPCBridge, '_atomic_write_text', side_effect=fake_write):
        assert not IPCBridge.send_signal(SignalType.LONG.value, .8, require_mt5=True)


def candles(n=800):
    rng = np.random.default_rng(42)
    close = 2500 + rng.normal(0, 3, n).cumsum()
    return pd.DataFrame({'time': pd.date_range('2025-01-01', periods=n, freq='4h'),
                         'open': close, 'close': close, 'high': close + 4,
                         'low': close - 4, 'tick_volume': 1000, 'spread': 18})


def test_split_retains_purge_and_dates():
    from src.data.features import FeatureEngine
    result = ModelTrainer().prepare_chronological_splits(FeatureEngine.add_features(candles()))
    dates = result['split_boundaries']
    assert pd.Timestamp(dates['train_end']) < pd.Timestamp(dates['validation_end']) < pd.Timestamp(dates['test_start'])
    assert pd.Timestamp(dates['oos_available_from']) == pd.Timestamp(dates['test_start']) + pd.Timedelta(hours=4)


def test_small_dataset_does_not_silently_remove_purge():
    from src.data.features import FeatureEngine
    with pytest.raises(ValueError, match='Insufficient'):
        ModelTrainer().prepare_chronological_splits(FeatureEngine.add_features(candles(150)))


@pytest.mark.parametrize('value', ['H1', 16385, '16385', '1H', '60'])
def test_h1_is_not_m15(value):
    assert resolve_timeframe(value) == 'H1'


def test_oos_missing_boundary_rejected():
    cfg = BacktestConfig(strategy='supertrend', out_of_sample_only=True)
    with pytest.raises(ValueError, match='ngoài mẫu'):
        QuantBacktester(cfg).run(df_candles=candles())


def test_oos_after_end_does_not_fall_back_to_training():
    cfg = BacktestConfig(strategy='supertrend', out_of_sample_only=True)
    engine = SimpleNamespace(metadata={'split_boundaries': {'oos_available_from': '2030-01-01'}})
    with pytest.raises(ValueError, match='Không đủ'):
        QuantBacktester(cfg).run(df_candles=candles(), ai_engine=engine)


@pytest.mark.parametrize('corrupt', ['scaler', 'order', 'none'])
def test_model_bundle_provenance(tmp_path, corrupt):
    import json
    import joblib
    from src.models.artifacts import FEATURE_SPEC_VERSION, sha256_file
    from src.data.features import FeatureEngine
    from src.engine.ai_engine import AIEngine
    from sklearn.preprocessing import RobustScaler
    from src.models.gru_model import SklearnSequenceModel
    scaler_path, model_path = tmp_path / 'scaler.save', tmp_path / 'model.joblib'
    joblib.dump(RobustScaler().fit(np.zeros((5, 24))), scaler_path)
    joblib.dump(SklearnSequenceModel(), model_path)
    metadata = {'backend': 'Sklearn_Temporal_Ensemble', 'time_steps': 50,
                'feature_columns': list(FeatureEngine.FEATURE_COLUMNS),
                'feature_spec_version': FEATURE_SPEC_VERSION,
                'artifact_sha256': {'model': sha256_file(model_path), 'scaler': sha256_file(scaler_path)}}
    if corrupt == 'scaler':
        scaler_path.write_bytes(b'changed')
    elif corrupt == 'order':
        metadata['feature_columns'].reverse()
    meta_path = tmp_path / 'metadata.json'
    meta_path.write_text(json.dumps(metadata), encoding='utf-8')
    engine = AIEngine.__new__(AIEngine)
    with patch.multiple('src.engine.ai_engine', METADATA_PATH=str(meta_path),
                        SCALER_PATH=str(scaler_path), SKLEARN_MODEL_PATH=str(model_path)):
        assert engine.load_model(auto_train_if_incompatible=False) == (corrupt == 'none')


def test_h1_cache_aggregates_complete_hours(tmp_path):
    from src.data.historical_loader import load_cached_data
    data = candles(8)
    data['time'] = pd.date_range('2025-01-01', periods=8, freq='15min')
    m15 = tmp_path / 'm15.csv'
    data.to_csv(m15, index=False)
    with patch('src.data.historical_loader.ensure_offline_datasets'), \
         patch('src.data.historical_loader.CSV_M15_PATH', str(m15)), \
         patch('src.data.historical_loader.CSV_H1_PATH', str(tmp_path / 'absent.csv')):
        hourly = load_cached_data('H1')
    assert len(hourly) == 2
    assert hourly.iloc[0]['open'] == data.iloc[0]['open']
    assert hourly.iloc[0]['close'] == data.iloc[3]['close']


def test_signal_uses_closed_supertrend_bars(trader):
    trader.ai_engine.last_supertrend = {'direction': 'BULLISH', 'value': 2500}
    trader.ai_engine.fetcher.fetch_data.return_value = None
    trader._evaluate_effective_signal({'signal': 'NEUTRAL', 'confidence': .5})
    trader.ai_engine.fetcher.fetch_data.assert_called_once_with('M15', 120, closed_only=True)


def test_invalid_http_snapshot_is_not_empty_portfolio():
    from src.mt5.gateway_client import MT5GatewayClient
    client = MT5GatewayClient('http://unused.invalid')
    with patch.object(client, '_request', return_value={'unexpected': True}), pytest.raises(RuntimeError, match='snapshot'):
        client.get_positions()


def test_close_all_does_not_report_partial_success():
    backend = MT5GatewayExecutionBackend(manager=Mock())
    position = PositionRecord(123, 'XAUUSD', 'BUY', .01, 2500, '')
    backend.get_open_positions = Mock(return_value=[position])
    backend.close_position = Mock(return_value=None)
    with pytest.raises(RuntimeError, match='còn 1'):
        backend.close_all(2500, 2501)


@pytest.mark.parametrize('offset', [-timedelta(days=2), timedelta(hours=1)])
def test_live_rejects_stale_or_unfinished_candle(offset):
    with pytest.raises(ValueError):
        validate_candle_time(datetime.now(timezone.utc) + offset, 'H4')


def test_live_accepts_recent_closed_candle():
    validate_candle_time(datetime.now(timezone.utc) - timedelta(hours=4, minutes=5), 'H4')


def test_live_does_not_fall_back_to_offline_supertrend(trader):
    trader.risk_config.execution_mode = ExecutionMode.MT5_GATEWAY
    trader.ai_engine.last_supertrend = {'direction': 'BULLISH', 'value': 2500}
    frame = candles(30)
    frame.attrs['source'] = 'OFFLINE_CACHE'
    trader.ai_engine.fetcher.fetch_data.return_value = frame
    with pytest.raises(RuntimeError, match='SuperTrend'):
        trader._evaluate_effective_signal({'signal': 'NEUTRAL', 'confidence': .5})


def test_analysis_audit_is_independent_from_live_ipc():
    from src.engine.ai_engine import AIEngine
    from src.engine.ipc_bridge import IPCBridge
    with patch('src.engine.ai_engine.FinBERT_Analyzer', return_value=Mock()):
        engine = AIEngine()
    engine.fetcher = Mock()
    engine.fetcher.fetch_data.return_value = candles(200)
    engine.news_filter = Mock()
    engine.news_filter.check_news_block.return_value = (False, '')
    engine.model = Mock()
    engine.model.predict_proba.return_value = np.array([[.1, .8, .1]])
    engine.scaler = Mock()
    engine.scaler.transform.side_effect = lambda x: x
    engine.pattern_matcher = Mock()
    engine.pattern_matcher.find_similar_patterns.return_value = []
    engine.llm_analyst = Mock(active_provider=None, last_analysis=None)
    with patch.object(IPCBridge, 'send_signal') as send:
        result = engine.predict(dispatch_ipc=False)
        send.assert_not_called()
    history = IPCBridge.read_audit_history(limit=1)
    assert result['signal_changed'] and history[0]['New_Signal'] == result['display_signal']
