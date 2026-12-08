# -*- coding: utf-8 -*-
"""
Module: Leakage-Free Chronological Model Trainer
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System

Key academic & engineering guarantees:
1. Strict Chronological Split: Train (70%) | Purge Gap | Val (15%) | Purge Gap | Test (15%).
2. Zero Scaler Leakage: RobustScaler is fit ONLY on raw Training rows, then applied to Val/Test.
3. Triple-Barrier Labeling over multi-bar ATR horizons (no random-walk 1-candle noise).
4. Saves feature_columns + metadata JSON alongside scaler & weights so train/serve never drift.
5. Evaluates strictly on unseen Out-of-Sample Test set.
"""

import json
import os
from datetime import datetime
from typing import Any, Dict, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, f1_score, precision_score, recall_score
from sklearn.preprocessing import RobustScaler
from sklearn.utils.class_weight import compute_class_weight, compute_sample_weight

from src.config import (
    BASE_DIR,
    METADATA_PATH,
    MODEL_PATH,
    SCALER_PATH,
    SKLEARN_MODEL_PATH,
    TIME_STEPS,
)
from src.core.logger import get_logger
from src.data.features import FeatureEngine
from src.models.gru_model import HAS_TF, SklearnSequenceModel, TradingGRU
from src.models.labeling import build_sequence_dataset, triple_barrier_labels
from src.models.artifacts import FEATURE_SPEC_VERSION, sha256_file

logger = get_logger("models.trainer")


class ModelTrainer:
    """Leakage-free trainer supporting CNN-BiGRU-Attention (Keras) and SklearnSequenceModel."""

    def __init__(
        self,
        time_steps: int = TIME_STEPS,
        horizon: int = 4,
        tp_atr_mult: float = 1.25,
        sl_atr_mult: float = 1.25,
    ):
        self.time_steps = int(time_steps)
        self.horizon = int(horizon)
        self.tp_atr_mult = float(tp_atr_mult)
        self.sl_atr_mult = float(sl_atr_mult)

    def prepare_chronological_splits(
        self,
        df: pd.DataFrame,
        train_ratio: float = 0.70,
        val_ratio: float = 0.15,
    ) -> Dict[str, Any]:
        """
        Prepare strictly chronological Train / Val / Test datasets with purge gaps
        and train-only RobustScaler fitting (ZERO data leakage).
        """
        feature_cols = FeatureEngine.FEATURE_COLUMNS
        raw_features = FeatureEngine.get_feature_matrix(df, feature_cols)
        labels = triple_barrier_labels(
            df,
            horizon=self.horizon,
            tp_atr_mult=self.tp_atr_mult,
            sl_atr_mult=self.sl_atr_mult,
        )

        n_rows = len(df)
        train_end = int(n_rows * train_ratio)
        val_end = int(n_rows * (train_ratio + val_ratio))
        purge = self.time_steps + self.horizon

        # Fit RobustScaler STRICTLY on training rows only!
        scaler = RobustScaler()
        scaler.fit(raw_features[:train_end])
        scaled_all = np.clip(scaler.transform(raw_features), -6.0, 6.0).astype(np.float32)

        X_all, y_all, end_idx = build_sequence_dataset(scaled_all, labels, time_steps=self.time_steps)

        # Enforce non-overlapping temporal boundaries with purge gaps
        train_mask = end_idx < (train_end - self.horizon)
        val_mask = (end_idx >= train_end + purge) & (end_idx < val_end - self.horizon)
        test_mask = end_idx >= (val_end + purge)

        if min(train_mask.sum(), val_mask.sum(), test_mask.sum()) < 10:
            raise ValueError('Insufficient data for purged Train/Val/Test; add candles instead of removing gaps.')
        X_train, y_train = X_all[train_mask], y_all[train_mask]
        X_val, y_val = X_all[val_mask], y_all[val_mask]
        X_test, y_test = X_all[test_mask], y_all[test_mask]

        time_at = lambda idx: str(df['time'].iloc[int(idx)]) if 'time' in df else None
        test_first = int(end_idx[test_mask][0])
        bounds = {
            'train_end': time_at(train_end - 1), 'validation_end': time_at(val_end - 1),
            'test_start': time_at(test_first),
            'oos_available_from': str(pd.Timestamp(df['time'].iloc[test_first]) + pd.Timedelta(hours=4)) if 'time' in df else None,
            'data_start': time_at(0), 'data_end': time_at(n_rows - 1),
        }

        return {
            "X_train": X_train,
            "y_train": y_train,
            "X_val": X_val,
            "y_val": y_val,
            "X_test": X_test,
            "y_test": y_test,
            "scaler": scaler,
            "feature_columns": list(feature_cols),
            "split_boundaries": bounds,
        }

    def train(self, df: pd.DataFrame, prefer_dl: bool = True, epochs: int = 50) -> Dict[str, Any]:
        """Train model end-to-end, persist scaler + metadata + weights, and evaluate OOS."""
        if "log_ret_1" not in df.columns:
            df = FeatureEngine.add_features(df)

        splits = self.prepare_chronological_splits(df)
        X_train, y_train = splits["X_train"], splits["y_train"]
        X_val, y_val = splits["X_val"], splits["y_val"]
        X_test, y_test = splits["X_test"], splits["y_test"]
        scaler = splits["scaler"]
        feature_cols = splits["feature_columns"]

        logger.info(
            "Chronological Purged Split | Train=%d | Val=%d | Test(OOS)=%d | Features=%d",
            len(X_train), len(X_val), len(X_test), len(feature_cols),
        )

        os.makedirs(os.path.dirname(SCALER_PATH), exist_ok=True)
        joblib.dump(scaler, SCALER_PATH)

        backend = "Sklearn_Temporal_Ensemble"
        test_probs: np.ndarray

        # Always train the fast sklearn temporal ensemble so CPU/macOS & fallback work seamlessly
        sw_train = compute_sample_weight("balanced", y=y_train)
        sk_model = SklearnSequenceModel(random_state=42)
        sk_model.fit(X_train, y_train, sample_weight=sw_train)
        joblib.dump(sk_model, SKLEARN_MODEL_PATH)
        test_probs = sk_model.predict_proba(X_test)

        # If TensorFlow is installed and requested, train primary CNN-BiGRU-Attention
        if prefer_dl and HAS_TF:
            import tensorflow as tf
            from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau

            y_train_cat = tf.keras.utils.to_categorical(y_train, num_classes=3)
            y_val_cat = tf.keras.utils.to_categorical(y_val, num_classes=3)

            classes = np.unique(y_train)
            cw = compute_class_weight("balanced", classes=classes, y=y_train)
            class_weight_dict = {int(c): float(w) for c, w in zip(classes, cw)}

            dl_model = TradingGRU.build_model(input_shape=(X_train.shape[1], X_train.shape[2]))
            callbacks = [
                EarlyStopping(monitor="val_loss", patience=10, restore_best_weights=True, verbose=1),
                ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=4, min_lr=1e-5, verbose=1),
            ]
            history = dl_model.fit(
                X_train,
                y_train_cat,
                validation_data=(X_val, y_val_cat),
                epochs=epochs,
                batch_size=32,
                class_weight=class_weight_dict,
                callbacks=callbacks,
                verbose=1,
            )
            dl_model.save(MODEL_PATH)
            self._plot_history(history)
            test_probs = dl_model.predict(X_test, verbose=0)
            backend = "CNN_BiGRU_Attention_Keras"

        metrics = self._evaluate_oos(y_test, test_probs)
        metadata = {
            'feature_spec_version': FEATURE_SPEC_VERSION,
            'artifact_sha256': {
                'scaler': sha256_file(SCALER_PATH),
                'model': sha256_file(MODEL_PATH if backend == 'CNN_BiGRU_Attention_Keras' else SKLEARN_MODEL_PATH),
            },
            'split_boundaries': splits['split_boundaries'],
            "backend": backend,
            "feature_columns": feature_cols,
            "n_features": len(feature_cols),
            "time_steps": self.time_steps,
            "horizon": self.horizon,
            "tp_atr_mult": self.tp_atr_mult,
            "sl_atr_mult": self.sl_atr_mult,
            "train_samples": int(len(X_train)),
            "val_samples": int(len(X_val)),
            "test_samples": int(len(X_test)),
            "oos_metrics": metrics,
            "trained_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with open(METADATA_PATH, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        logger.info(
            "Training complete [%s] | OOS Accuracy=%.2f%% | Macro F1=%.2f%%",
            backend, metrics["accuracy_pct"], metrics["macro_f1_pct"],
        )
        return metadata

    @staticmethod
    def _evaluate_oos(y_true: np.ndarray, probs: np.ndarray) -> Dict[str, Any]:
        y_pred = np.argmax(probs, axis=1)
        acc = accuracy_score(y_true, y_pred) * 100.0
        prec = precision_score(y_true, y_pred, average="macro", zero_division=0) * 100.0
        rec = recall_score(y_true, y_pred, average="macro", zero_division=0) * 100.0
        f1 = f1_score(y_true, y_pred, average="macro", zero_division=0) * 100.0
        report = classification_report(
            y_true,
            y_pred,
            labels=[0, 1, 2],
            target_names=["HOLD (0)", "BUY (1)", "SELL (2)"],
            zero_division=0,
        )
        return {
            "accuracy_pct": round(float(acc), 2),
            "macro_precision_pct": round(float(prec), 2),
            "macro_recall_pct": round(float(rec), 2),
            "macro_f1_pct": round(float(f1), 2),
            "classification_report": report,
        }

    @staticmethod
    def _plot_history(history) -> None:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt

            report_dir = os.path.join(BASE_DIR, "bao_cao", "hinh_anh")
            os.makedirs(report_dir, exist_ok=True)
            out_img = os.path.join(report_dir, "training_history.png")

            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5), dpi=200)
            epochs = range(1, len(history.history["loss"]) + 1)
            ax1.plot(epochs, history.history["loss"], "b-", label="Train Loss", linewidth=2)
            ax1.plot(epochs, history.history["val_loss"], "r--", label="Val Loss", linewidth=2)
            ax1.set_title("Loss Curve (Categorical Cross-Entropy)", fontweight="bold")
            ax1.set_xlabel("Epoch")
            ax1.set_ylabel("Loss")
            ax1.legend()
            ax1.grid(True, linestyle=":", alpha=0.6)

            ax2.plot(epochs, [a * 100 for a in history.history["accuracy"]], "b-", label="Train Acc", linewidth=2)
            ax2.plot(epochs, [a * 100 for a in history.history["val_accuracy"]], "r--", label="Val Acc", linewidth=2)
            ax2.set_title("Accuracy Curve (%)", fontweight="bold")
            ax2.set_xlabel("Epoch")
            ax2.set_ylabel("Accuracy (%)")
            ax2.legend()
            ax2.grid(True, linestyle=":", alpha=0.6)

            plt.tight_layout()
            plt.savefig(out_img)
            plt.close(fig)
        except Exception as e:
            logger.warning("Could not save training history plot: %s", e)
