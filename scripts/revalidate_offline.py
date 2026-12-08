"""Reproduce the corrected CPU model and historical backtests using local CSV only."""
import json
import shutil
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix
from src.models.trainer import ModelTrainer
from src.models.artifacts import sha256_file
from src.data.features import FeatureEngine
from src.engine.ai_engine import AIEngine
from src.backtest.engine import QuantBacktester
from src.core.types import BacktestConfig


def main():
    output = ROOT / 'data/experiments/review_20261205'
    output.mkdir(parents=True, exist_ok=True)
    for source, snapshot in [('XAUUSD_H4.csv', 'h4_source.csv'), ('XAUUSD_M15.csv', 'm15_source.csv')]:
        if not (output / snapshot).exists():
            shutil.copy2(ROOT / 'data' / source, output / snapshot)
    raw = pd.read_csv(output / 'h4_source.csv', parse_dates=['time'])
    raw = raw.sort_values('time').drop_duplicates('time').reset_index(drop=True)
    m15 = pd.read_csv(output / 'm15_source.csv', parse_dates=['time'])
    paths = {'SCALER_PATH': str(output / 'scaler.save'),
             'SKLEARN_MODEL_PATH': str(output / 'model_fallback.joblib'),
             'METADATA_PATH': str(output / 'model_metadata.json')}
    with patch.multiple('src.models.trainer', **paths):
        metadata = ModelTrainer().train(raw, prefer_dl=False)
    engine = AIEngine.__new__(AIEngine)
    engine.model = joblib.load(paths['SKLEARN_MODEL_PATH'])
    engine.scaler = joblib.load(paths['SCALER_PATH'])
    engine.feature_columns = metadata['feature_columns']
    engine.metadata = metadata
    engine.model_backend = metadata['backend']
    splits = ModelTrainer().prepare_chronological_splits(FeatureEngine.add_features(raw))
    pred = engine.model.predict_proba(splits['X_test']).argmax(axis=1)
    pd.DataFrame({'actual': splits['y_test'], 'predicted': pred}).to_csv(output / 'oos_predictions.csv', index=False)
    summary = {'metadata': metadata, 'h4_rows': len(raw), 'm15_rows': len(m15),
               'source_h4_sha256': sha256_file(output / 'h4_source.csv'),
               'source_m15_sha256': sha256_file(output / 'm15_source.csv'),
               'test_majority_reference_accuracy_pct': round(np.bincount(splits['y_test']).max() / len(pred) * 100, 2),
               'majority_train_class': int(np.bincount(splits['y_train']).argmax()),
               'majority_baseline_accuracy_pct': round(float(np.mean(splits['y_test'] == np.bincount(splits['y_train']).argmax())) * 100, 2),
               'confusion_matrix': confusion_matrix(splits['y_test'], pred, labels=[0, 1, 2]).tolist(),
               'backtests': {}}
    with patch('src.backtest.strategies.load_cached_data', return_value=raw):
        for strategy in ('supertrend', 'supertrend_ai', 'ema_baseline'):
            config = BacktestConfig(strategy=strategy, timeframe='M15', max_bars=0, out_of_sample_only=True)
            try:
                result = QuantBacktester(config).run(df_candles=m15, ai_engine=engine)
                summary['backtests'][strategy] = {'metrics': result['metrics'], 'config': result['config']}
                pd.DataFrame(result['trades']).to_csv(output / f'{strategy}_trades.csv', index=False)
            except ValueError as exc:
                summary['backtests'][strategy] = {'not_evaluable': str(exc)}
    (output / 'validation_summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding='utf-8')
    if '--install' in sys.argv:
        backup = output / 'previous_weights'
        backup.mkdir(exist_ok=True)
        for filename in ('model_fallback.joblib', 'scaler.save', 'model_metadata.json'):
            dest = ROOT / 'data/weights' / filename
            if dest.exists() and not (backup / filename).exists():
                shutil.copy2(dest, backup / filename)
            shutil.copy2(output / filename, dest)
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))


if __name__ == '__main__':
    main()
