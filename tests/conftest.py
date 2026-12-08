"""Keep pytest database, logs and signal files away from the running application."""
import os
from pathlib import Path
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / '.test_runtime'
BASE.mkdir(exist_ok=True)
_runtime = tempfile.mkdtemp(prefix='pytest-', dir=BASE)
os.environ['VQUANT_DATA_DIR'] = _runtime
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['TRANSFORMERS_OFFLINE'] = '1'


@pytest.fixture(autouse=True)
def isolate_signal_files(monkeypatch):
    import src.engine.ipc_bridge as ipc
    import src.trading.execution as execution
    signal_dir = Path(_runtime) / 'mt5_common'
    monkeypatch.setattr(ipc, 'SIGNAL_FILE', str(signal_dir / 'vc_signal_XAUUSD.txt'))
    monkeypatch.setattr(execution, 'COMMON_FILES_PATH', str(signal_dir))
