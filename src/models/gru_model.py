# -*- coding: utf-8 -*-
"""
Module: Deep Learning & Tabular Sequence Models (CNN-BiGRU-Attention + Sklearn Fallback)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System
"""

from typing import Tuple

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier, VotingClassifier

try:
    import tensorflow as tf
    from tensorflow.keras.layers import (
        Add, BatchNormalization, Bidirectional, Conv1D, Dense, Dropout,
        GlobalAveragePooling1D, GRU, Input, LayerNormalization, MaxPooling1D,
        MultiHeadAttention,
    )
    from tensorflow.keras.models import Model
    HAS_TF = True
except (ImportError, Exception):
    tf = None  # type: ignore
    HAS_TF = False


class TradingGRU:
    """
    Proposed Deep Learning Architecture: Compact CNN-BiGRU with Multi-Head Self-Attention.
    Single source of truth shared between ModelTrainer and Academic Benchmark Suite.
    """

    @staticmethod
    def build_model(input_shape: Tuple[int, int]):
        if not HAS_TF:
            raise RuntimeError(
                "TensorFlow is not installed in this environment. "
                "Install tensorflow>=2.15 or use SklearnSequenceModel fallback."
            )

        inputs = Input(shape=input_shape, name="sequence_features_input")

        # Block 1: Local Morphological Conv1D Extractor
        x = Conv1D(filters=48, kernel_size=3, padding="same", activation="relu")(inputs)
        x = BatchNormalization()(x)
        x = Conv1D(filters=32, kernel_size=3, padding="same", activation="relu")(x)
        x = BatchNormalization()(x)
        x = MaxPooling1D(pool_size=2)(x)
        x = Dropout(0.25)(x)

        # Block 2: Bidirectional GRU Temporal Encoder
        gru_seq = Bidirectional(GRU(32, return_sequences=True), name="bidirectional_gru")(x)
        gru_seq = Dropout(0.25)(gru_seq)

        # Block 3: Multi-Head Self-Attention + Residual + LayerNorm
        attn_out = MultiHeadAttention(num_heads=4, key_dim=16, name="multi_head_attention")(
            query=gru_seq, value=gru_seq, key=gru_seq
        )
        attn_norm = LayerNormalization()(Add()([gru_seq, attn_out]))

        # Block 4: Global Temporal Pooling + MLP Head
        pooled = GlobalAveragePooling1D(name="global_temporal_pooling")(attn_norm)
        d = Dense(32, activation="relu")(pooled)
        d = Dropout(0.25)(d)
        d = Dense(16, activation="relu")(d)
        outputs = Dense(3, activation="softmax", name="direction_probabilities")(d)

        model = Model(inputs=inputs, outputs=outputs, name="CNN_BiGRU_MultiHead_Attention")
        optimizer = tf.keras.optimizers.Adam(learning_rate=0.0008)
        model.compile(
            optimizer=optimizer,
            loss="categorical_crossentropy",
            metrics=["accuracy"],
        )
        return model


class SklearnSequenceModel:
    """
    Fast, CPU-friendly Temporal Ensemble (HistGradientBoosting + RandomForest)
    operating on multi-scale summary embeddings of 3D sequence windows (N, T, F).
    Provides seamless training/inference when TensorFlow is unavailable and acts
    as a high-speed quantitative ensemble peer.
    """

    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.estimator = VotingClassifier(
            estimators=[
                (
                    "hgb",
                    HistGradientBoostingClassifier(
                        max_iter=200,
                        max_depth=5,
                        learning_rate=0.04,
                        l2_regularization=1.0,
                        min_samples_leaf=25,
                        random_state=random_state,
                    ),
                ),
                (
                    "rf",
                    RandomForestClassifier(
                        n_estimators=220,
                        max_depth=8,
                        min_samples_leaf=12,
                        class_weight="balanced_subsample",
                        n_jobs=-1,
                        random_state=random_state,
                    ),
                ),
            ],
            voting="soft",
            weights=[0.55, 0.45],
        )

    @staticmethod
    def summarize_sequences(X: np.ndarray) -> np.ndarray:
        """
        Convert 3D tensor (N, T, F) into compact multi-horizon tabular embedding (N, 5*F):
          - Last candle state: X[:, -1, :]
          - Short-term mean (last 5 bars): mean(X[:, -5:, :])
          - Medium-term mean (last 20 bars): mean(X[:, -20:, :])
          - Rolling volatility (last 20 bars): std(X[:, -20:, :])
          - Short-term momentum shift: X[:, -1, :] - X[:, -6, :]
        """
        t_len = X.shape[1]
        short_w = min(5, t_len)
        med_w = min(20, t_len)
        lag = min(6, t_len)

        last_step = X[:, -1, :]
        mean_short = np.mean(X[:, -short_w:, :], axis=1)
        mean_med = np.mean(X[:, -med_w:, :], axis=1)
        std_med = np.std(X[:, -med_w:, :], axis=1)
        delta_short = X[:, -1, :] - X[:, -lag, :]
        return np.concatenate([last_step, mean_short, mean_med, std_med, delta_short], axis=1)

    def fit(self, X: np.ndarray, y: np.ndarray, sample_weight: np.ndarray = None) -> "SklearnSequenceModel":
        X_tab = self.summarize_sequences(X)
        if sample_weight is not None:
            self.estimator.fit(X_tab, y, sample_weight=sample_weight)
        else:
            self.estimator.fit(X_tab, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        X_tab = self.summarize_sequences(X)
        probs = self.estimator.predict_proba(X_tab)
        # Ensure output always has shape (N, 3) aligned to classes [0, 1, 2]
        if probs.shape[1] == 3:
            return probs
        full = np.zeros((len(X_tab), 3), dtype=np.float64)
        for idx, cls_id in enumerate(self.estimator.classes_):
            full[:, int(cls_id)] = probs[:, idx]
        return full

    def predict(self, X: np.ndarray, verbose: int = 0) -> np.ndarray:
        """Keras-compatible .predict() returning class probability matrix (N, 3)."""
        return self.predict_proba(X)
