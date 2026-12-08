# -*- coding: utf-8 -*-
"""
Module: Academic Benchmark & Purged Walk-Forward Time-Series Cross-Validation Suite
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Fixes applied:
- Zero Scaler Leakage: RobustScaler is fit INSIDE each Walk-Forward fold on train rows only.
- Zero Class-Weight Leakage: Class weights computed per-fold strictly on `y_f_tr`.
- Uses the exact single-source-of-truth `TradingGRU.build_model()` architecture.
- Supports both full TensorFlow Deep Learning benchmark and CPU Sklearn benchmark.
"""

import os
import sys
import time
from typing import Dict, List

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import RobustScaler
from sklearn.utils.class_weight import compute_class_weight, compute_sample_weight

from src.config import DATA_DIR, TIME_STEPS
from src.core.logger import get_logger
from src.data.features import FeatureEngine
from src.data.historical_loader import load_cached_data
from src.models.gru_model import HAS_TF, SklearnSequenceModel, TradingGRU
from src.models.labeling import build_sequence_dataset, triple_barrier_labels

logger = get_logger("models.benchmark")
REPORT_IMG_DIR = os.path.join(PROJECT_ROOT, "bao_cao", "hinh_anh")


def _build_lstm(input_shape):
    import tensorflow as tf
    inputs = tf.keras.Input(shape=input_shape)
    x = tf.keras.layers.LSTM(32)(inputs)
    x = tf.keras.layers.Dropout(0.25)(x)
    x = tf.keras.layers.Dense(16, activation="relu")(x)
    outputs = tf.keras.layers.Dense(3, activation="softmax")(x)
    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="Standard_LSTM")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
        loss="categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def _build_gru(input_shape):
    import tensorflow as tf
    inputs = tf.keras.Input(shape=input_shape)
    x = tf.keras.layers.GRU(32)(inputs)
    x = tf.keras.layers.Dropout(0.25)(x)
    x = tf.keras.layers.Dense(16, activation="relu")(x)
    outputs = tf.keras.layers.Dense(3, activation="softmax")(x)
    model = tf.keras.Model(inputs=inputs, outputs=outputs, name="Standard_GRU")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=0.001),
        loss="categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def run_benchmark(n_splits: int = 5, horizon: int = 4) -> pd.DataFrame:
    """Execute leakage-free 5-Fold Purged Walk-Forward CV + Out-of-Sample Test evaluation."""
    os.makedirs(REPORT_IMG_DIR, exist_ok=True)
    df_raw = load_cached_data("H4")
    df_feat = FeatureEngine.add_features(df_raw)
    raw_feat = FeatureEngine.get_feature_matrix(df_feat)
    labels = triple_barrier_labels(df_feat, horizon=horizon)

    # Outer Chronological Split (80% Train/CV | Purge | 20% Unseen OOS Test)
    n_rows = len(df_feat)
    split_row = int(n_rows * 0.80)
    purge = TIME_STEPS + horizon

    model_names = ["Random Forest (Baseline)", "Temporal HGB+RF Ensemble"]
    if HAS_TF:
        model_names.extend(["Standard LSTM", "Standard GRU", "Proposed CNN-BiGRU-Attention"])

    cv_scores: Dict[str, Dict[str, List[float]]] = {m: {"acc": [], "f1": []} for m in model_names}

    # 1. Leakage-free Walk-Forward CV inside raw[:split_row]
    tscv = TimeSeriesSplit(n_splits=n_splits, gap=purge)
    indices = np.arange(split_row - horizon)

    for fold, (tr_rows, val_rows) in enumerate(tscv.split(indices), start=1):
        if len(tr_rows) <= TIME_STEPS + 20 or len(val_rows) <= TIME_STEPS + 10:
            continue
        scaler_f = RobustScaler()
        scaler_f.fit(raw_feat[tr_rows])
        scaled_f = np.clip(scaler_f.transform(raw_feat[: val_rows[-1] + 1]), -6.0, 6.0).astype(np.float32)

        X_tr, y_tr, _ = build_sequence_dataset(scaled_f[tr_rows[0] : tr_rows[-1] + 1], labels[tr_rows[0] : tr_rows[-1] + 1], TIME_STEPS)
        X_va, y_va, _ = build_sequence_dataset(scaled_f[val_rows[0] : val_rows[-1] + 1], labels[val_rows[0] : val_rows[-1] + 1], TIME_STEPS)
        if len(X_tr) < 20 or len(X_va) < 10:
            continue

        # RF Baseline
        rf = RandomForestClassifier(n_estimators=120, max_depth=8, random_state=42, class_weight="balanced", n_jobs=-1)
        rf.fit(SklearnSequenceModel.summarize_sequences(X_tr), y_tr)
        p_rf = rf.predict(SklearnSequenceModel.summarize_sequences(X_va))
        cv_scores["Random Forest (Baseline)"]["acc"].append(accuracy_score(y_va, p_rf) * 100)
        cv_scores["Random Forest (Baseline)"]["f1"].append(f1_score(y_va, p_rf, average="macro", zero_division=0) * 100)

        # Temporal Ensemble
        sw = compute_sample_weight("balanced", y=y_tr)
        ens = SklearnSequenceModel(random_state=42).fit(X_tr, y_tr, sample_weight=sw)
        p_ens = np.argmax(ens.predict_proba(X_va), axis=1)
        cv_scores["Temporal HGB+RF Ensemble"]["acc"].append(accuracy_score(y_va, p_ens) * 100)
        cv_scores["Temporal HGB+RF Ensemble"]["f1"].append(f1_score(y_va, p_ens, average="macro", zero_division=0) * 100)

        if HAS_TF:
            import tensorflow as tf
            from tensorflow.keras.callbacks import EarlyStopping

            y_tr_cat = tf.keras.utils.to_categorical(y_tr, num_classes=3)
            cls_u = np.unique(y_tr)
            cw = {int(c): float(w) for c, w in zip(cls_u, compute_class_weight("balanced", classes=cls_u, y=y_tr))}
            in_shape = (X_tr.shape[1], X_tr.shape[2])
            es = EarlyStopping(monitor="loss", patience=4, restore_best_weights=True)

            for name, builder in [
                ("Standard LSTM", _build_lstm),
                ("Standard GRU", _build_gru),
                ("Proposed CNN-BiGRU-Attention", TradingGRU.build_model),
            ]:
                m = builder(in_shape)
                m.fit(X_tr, y_tr_cat, epochs=18, batch_size=32, verbose=0, class_weight=cw, callbacks=[es])
                preds = np.argmax(m.predict(X_va, verbose=0), axis=1)
                cv_scores[name]["acc"].append(accuracy_score(y_va, preds) * 100)
                cv_scores[name]["f1"].append(f1_score(y_va, preds, average="macro", zero_division=0) * 100)

        logger.info("Completed Walk-Forward Fold %d/%d", fold, n_splits)

    # 2. Final OOS Evaluation (Fit Scaler strictly on Train [:split_row])
    scaler_final = RobustScaler()
    scaler_final.fit(raw_feat[:split_row])
    scaled_all = np.clip(scaler_final.transform(raw_feat), -6.0, 6.0).astype(np.float32)
    X_all, y_all, end_idx = build_sequence_dataset(scaled_all, labels, TIME_STEPS)

    X_train_val = X_all[end_idx < (split_row - horizon)]
    y_train_val = y_all[end_idx < (split_row - horizon)]
    X_test = X_all[end_idx >= (split_row + purge)]
    y_test = y_all[end_idx >= (split_row + purge)]

    results = []

    def _record(name: str, y_pred: np.ndarray, t_train: float, t_inf_ms: float):
        acc_list = cv_scores[name]["acc"]
        f1_list = cv_scores[name]["f1"]
        results.append({
            "Model": name,
            "CV Accuracy (%)": f"{np.mean(acc_list):.2f} ± {np.std(acc_list):.2f}" if acc_list else "N/A",
            "CV F1 (%)": f"{np.mean(f1_list):.2f} ± {np.std(f1_list):.2f}" if f1_list else "N/A",
            "Test Accuracy (%)": round(accuracy_score(y_test, y_pred) * 100, 2),
            "Test Precision (%)": round(precision_score(y_test, y_pred, average="macro", zero_division=0) * 100, 2),
            "Test Recall (%)": round(recall_score(y_test, y_pred, average="macro", zero_division=0) * 100, 2),
            "Test F1 (%)": round(f1_score(y_test, y_pred, average="macro", zero_division=0) * 100, 2),
            "Train Time (s)": round(t_train, 2),
            "Inference (ms)": round(t_inf_ms, 3),
        })

    # RF Final
    t0 = time.time()
    rf_f = RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42, class_weight="balanced", n_jobs=-1)
    rf_f.fit(SklearnSequenceModel.summarize_sequences(X_train_val), y_train_val)
    t_tr = time.time() - t0
    ti = time.time()
    p_rf = rf_f.predict(SklearnSequenceModel.summarize_sequences(X_test))
    _record("Random Forest (Baseline)", p_rf, t_tr, (time.time() - ti) / max(len(X_test), 1) * 1000)

    # Temporal Ensemble Final
    t0 = time.time()
    sw_tv = compute_sample_weight("balanced", y=y_train_val)
    ens_f = SklearnSequenceModel(random_state=42).fit(X_train_val, y_train_val, sample_weight=sw_tv)
    t_tr = time.time() - t0
    ti = time.time()
    p_ens = np.argmax(ens_f.predict_proba(X_test), axis=1)
    _record("Temporal HGB+RF Ensemble", p_ens, t_tr, (time.time() - ti) / max(len(X_test), 1) * 1000)

    if HAS_TF:
        import tensorflow as tf
        from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau

        y_tv_cat = tf.keras.utils.to_categorical(y_train_val, num_classes=3)
        cls_u = np.unique(y_train_val)
        cw = {int(c): float(w) for c, w in zip(cls_u, compute_class_weight("balanced", classes=cls_u, y=y_train_val))}
        in_shape = (X_train_val.shape[1], X_train_val.shape[2])

        for name, builder in [
            ("Standard LSTM", _build_lstm),
            ("Standard GRU", _build_gru),
            ("Proposed CNN-BiGRU-Attention", TradingGRU.build_model),
        ]:
            m = builder(in_shape)
            cbs = [
                EarlyStopping(monitor="val_loss", patience=8, restore_best_weights=True),
                ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=3, min_lr=1e-5),
            ]
            t0 = time.time()
            m.fit(X_train_val, y_tv_cat, validation_split=0.15, epochs=35, batch_size=32, verbose=0, class_weight=cw, callbacks=cbs)
            t_tr = time.time() - t0
            ti = time.time()
            preds = np.argmax(m.predict(X_test, verbose=0), axis=1)
            _record(name, preds, t_tr, (time.time() - ti) / max(len(X_test), 1) * 1000)

    df_res = pd.DataFrame(results)
    df_res.to_csv(os.path.join(DATA_DIR, "model_benchmark_results.csv"), index=False)

    md_path = os.path.join(REPORT_IMG_DIR, "bang_so_sanh_mo_hinh.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# BẢNG TỔNG HỢP SO SÁNH HIỆU NĂNG CÁC MÔ HÌNH (PURGED WALK-FORWARD CV)\n\n")
        f.write(df_res.to_markdown(index=False))
        f.write("\n\n*Ghi chú: 24 đặc trưng dừng (Stationary), Triple-Barrier Labeling (H=4), RobustScaler fit riêng trong từng Fold (0% Data Leakage).*\n")

    print("\n" + "=" * 78)
    print(df_res.to_string(index=False))
    print("=" * 78)
    return df_res


if __name__ == "__main__":
    run_benchmark()
