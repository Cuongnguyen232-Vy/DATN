# -*- coding: utf-8 -*-
"""
DEMO: Chạy toàn bộ pipeline AI từ A đến Z (KHÔNG CẦN MT5 đang mở)
Mục đích: Để sinh viên THẤY ĐƯỢC hệ thống hoạt động thực tế.

Luồng demo:
  1. Nạp dữ liệu nến H4 từ file CSV lịch sử
  2. Trích xuất 20 đặc trưng kỹ thuật
  3. Load mô hình CNN-BiGRU đã train
  4. Chạy Pattern Matcher (KNN Cosine)
  5. Chạy AI Predict → xuất xác suất BUY/HOLD/SELL
  6. Áp dụng Decision Gate → xuất tín hiệu cuối cùng
  7. Ghi file IPC (giống hệt khi chạy thật)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pandas as pd
from datetime import datetime

print("=" * 70)
print("  DEMO PIPELINE HỆ THỐNG VQUANT - DỰ BÁO XU HƯỚNG VÀNG XAU/USD")
print("=" * 70)

# ══════════════════════════════════════════════════════════════
# BƯỚC 1: Nạp dữ liệu nến H4 từ file CSV
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 1] Nạp dữ liệu nến H4 từ file lịch sử...")
csv_path = os.path.join(os.path.dirname(__file__), "..", "data", "XAUUSD_H4.csv")
df = pd.read_csv(csv_path)
print(f"  → Tổng số nến H4: {len(df):,}")
print(f"  → Từ: {df['time'].iloc[0]}  →  Đến: {df['time'].iloc[-1]}")
print(f"  → Các cột: {list(df.columns)}")

# Lấy 150 nến gần nhất (giống hệt khi chạy thật với MT5)
df_recent = df.tail(150).copy().reset_index(drop=True)
print(f"  → Lấy 150 nến gần nhất để phân tích (giống fetcher.py lấy từ MT5)")

# ══════════════════════════════════════════════════════════════
# BƯỚC 2: Trích xuất 20 đặc trưng kỹ thuật
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 2] Trích xuất 20 đặc trưng kỹ thuật (features.py)...")
from src.data.features import FeatureEngine

df_featured = FeatureEngine.add_features(df_recent)
feature_cols = [c for c in df_featured.columns if c not in ['time', 'real_volume']]
print(f"  → Số đặc trưng được tính: {len(feature_cols)}")
print(f"  → Danh sách: {feature_cols}")
print(f"  → Số dòng sau khi loại NaN: {len(df_featured)}")

# Hiển thị mẫu 3 nến cuối
print("\n  → Mẫu dữ liệu 3 nến cuối (giá trị đã chuẩn hóa):")
sample = df_featured[feature_cols].tail(3)
for i, row in sample.iterrows():
    vals = ", ".join([f"{c}={row[c]:.4f}" for c in feature_cols[:6]])
    print(f"    Nến {i}: {vals} ...")

# ══════════════════════════════════════════════════════════════
# BƯỚC 3: Load mô hình CNN-BiGRU đã huấn luyện
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 3] Load mô hình CNN-BiGRU đã huấn luyện...")
import joblib
from tensorflow.keras.models import load_model

model_path = os.path.join(os.path.dirname(__file__), "..", "data", "weights", "model_real.h5")
scaler_path = os.path.join(os.path.dirname(__file__), "..", "data", "weights", "scaler.save")

model = load_model(model_path)
scaler = joblib.load(scaler_path)
print(f"  → Model: {model_path}")
print(f"  → Scaler: {scaler_path}")
print(f"  → Kiến trúc mô hình:")
model.summary(print_fn=lambda x: print(f"    {x}"))

# ══════════════════════════════════════════════════════════════
# BƯỚC 4: Pattern Matcher - Tìm mẫu nến lịch sử tương đồng
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 4] Pattern Matcher - Tìm 5 mẫu nến lịch sử giống nhất...")
from src.models.pattern_matcher import PatternMatcher

TIME_STEPS = 50
try:
    # Load toàn bộ dữ liệu lịch sử để tìm pattern
    df_full = pd.read_csv(csv_path)
    pm = PatternMatcher(df_full, window_size=TIME_STEPS)
    
    current_window = df_featured['close'].tail(TIME_STEPS).values
    similar = pm.find_similar_patterns(current_window, top_k=5)
    
    up = sum(1 for p in similar if p['future_change_usd'] > 0)
    down = sum(1 for p in similar if p['future_change_usd'] < 0)
    pattern_bias = (up - down) / 5.0
    
    print(f"  → Tìm thấy {len(similar)} mẫu hình tương đồng trong lịch sử")
    for i, p in enumerate(similar):
        direction = "TĂNG ↑" if p['future_change_usd'] > 0 else "GIẢM ↓"
        print(f"    #{i+1}: Cosine={p['similarity']:.4f} | Sau đó giá {direction} {abs(p['future_change_usd']):.1f} USD")
    print(f"  → Kết luận: {up} lần TĂNG, {down} lần GIẢM → Pattern Bias = {pattern_bias:+.2f}")
except Exception as e:
    print(f"  → Pattern Matcher lỗi (không ảnh hưởng AI chính): {e}")
    pattern_bias = 0.0

# ══════════════════════════════════════════════════════════════
# BƯỚC 5: Chạy AI Predict - Mô hình CNN-BiGRU
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 5] Chạy AI Predict - Mô hình CNN-BiGRU...")
df_input = df_featured.tail(TIME_STEPS)
features = df_input[feature_cols].values

# Scale dữ liệu
try:
    scaled = scaler.transform(features)
except ValueError as e:
    # Nếu số feature không khớp, chỉ lấy đúng số cột scaler yêu cầu
    n_expected = scaler.n_features_in_
    print(f"  → Scaler yêu cầu {n_expected} features, hiện có {features.shape[1]}. Đang điều chỉnh...")
    features = features[:, :n_expected]
    scaled = scaler.transform(features)

X_input = np.array([scaled])
print(f"  → Input shape: {X_input.shape} (batch=1, timesteps={TIME_STEPS}, features={X_input.shape[2]})")

pred = model.predict(X_input, verbose=0)[0]
prob_hold, prob_buy, prob_sell = float(pred[0]), float(pred[1]), float(pred[2])

print(f"\n  ┌─────────────────────────────────────────┐")
print(f"  │  KẾT QUẢ DỰ BÁO CNN-BiGRU (Raw)         │")
print(f"  │  P(BUY)  = {prob_buy*100:6.2f}%                    │")
print(f"  │  P(HOLD) = {prob_hold*100:6.2f}%                    │")
print(f"  │  P(SELL) = {prob_sell*100:6.2f}%                    │")
print(f"  └─────────────────────────────────────────┘")

# ══════════════════════════════════════════════════════════════
# BƯỚC 6: Ensemble Blending (DL + Pattern + Sentiment)
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 6] Ensemble Blending (DL + Pattern Bias + Sentiment Bias)...")

# Pattern bias
prob_buy += pattern_bias * 0.1
prob_sell -= pattern_bias * 0.1
print(f"  → Pattern Bias áp dụng: BUY {pattern_bias*0.1:+.3f}, SELL {-pattern_bias*0.1:+.3f}")

# Giả lập sentiment = 0 (vì không có internet trong demo)
live_sentiment = 0.0
print(f"  → Sentiment Bias (demo offline): {live_sentiment:+.3f}")

# Normalize
total = prob_hold + prob_buy + prob_sell
if total > 0:
    prob_hold /= total; prob_buy /= total; prob_sell /= total

print(f"\n  ┌─────────────────────────────────────────┐")
print(f"  │  SAU ENSEMBLE (Đã kết hợp đa tầng)      │")
print(f"  │  P(BUY)  = {prob_buy*100:6.2f}%                    │")
print(f"  │  P(HOLD) = {prob_hold*100:6.2f}%                    │")
print(f"  │  P(SELL) = {prob_sell*100:6.2f}%                    │")
print(f"  └─────────────────────────────────────────┘")

# ══════════════════════════════════════════════════════════════
# BƯỚC 7: Decision Gate - Ra quyết định cuối cùng
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 7] Decision Gate - Lọc tín hiệu cuối cùng...")
print(f"  → Điều kiện phát lệnh MẠNH: P >= 45% VÀ bỏ xa đối thủ >= 15%")

signal = "NEUTRAL"
confidence = float(prob_hold)

if prob_buy >= 0.45 and prob_buy > prob_sell + 0.15:
    signal = "BUY_STRONG"
    confidence = float(prob_buy / (prob_buy + prob_sell)) if (prob_buy + prob_sell) > 0 else float(prob_buy)
    print(f"  ✅ P(BUY)={prob_buy*100:.1f}% >= 45% VÀ vượt P(SELL) {(prob_buy-prob_sell)*100:.1f}% >= 15%")
elif prob_sell >= 0.45 and prob_sell > prob_buy + 0.15:
    signal = "SELL_STRONG"
    confidence = float(prob_sell / (prob_buy + prob_sell)) if (prob_buy + prob_sell) > 0 else float(prob_sell)
    print(f"  ✅ P(SELL)={prob_sell*100:.1f}% >= 45% VÀ vượt P(BUY) {(prob_sell-prob_buy)*100:.1f}% >= 15%")
else:
    print(f"  ⚠️ Không đủ điều kiện → NEUTRAL (thị trường chưa rõ xu hướng)")
    if prob_buy < 0.45 and prob_sell < 0.45:
        print(f"     Lý do: Cả BUY ({prob_buy*100:.1f}%) và SELL ({prob_sell*100:.1f}%) đều < 45%")
    elif abs(prob_buy - prob_sell) < 0.15:
        print(f"     Lý do: Chênh lệch BUY-SELL chỉ {abs(prob_buy-prob_sell)*100:.1f}% < 15% (quá sít)")

print(f"\n{'='*70}")
print(f"  ★ TÍN HIỆU CUỐI CÙNG: {signal}")
print(f"  ★ ĐỘ TIN CẬY: {confidence*100:.1f}%")
print(f"{'='*70}")

# ══════════════════════════════════════════════════════════════
# BƯỚC 8: Ghi file IPC (giống hệt khi chạy thật)
# ══════════════════════════════════════════════════════════════
print("\n[BƯỚC 8] Ghi file IPC tín hiệu (giống hệt khi Robot MT5 đọc)...")
ipc_map = {"BUY_STRONG": "LONG_POSITION_ON", "SELL_STRONG": "SHORT_POSITION_ON", "NEUTRAL": "NEUTRAL"}
ipc_signal = ipc_map.get(signal, "NEUTRAL")
timestamp = int(datetime.now().timestamp())
ipc_content = f"{ipc_signal},{confidence:.4f},{timestamp}"

# Ghi vào thư mục signals local (demo)
demo_signal_path = os.path.join(os.path.dirname(__file__), "..", "data", "signals", "vc_signal_XAUUSDm.txt")
with open(demo_signal_path, "w") as f:
    f.write(ipc_content)
print(f"  → File: {demo_signal_path}")
print(f"  → Nội dung: {ipc_content}")
print(f"\n  Robot MQL5 trên MetaTrader 5 sẽ đọc file này mỗi tick,")
print(f"  kiểm tra timestamp < 4 giờ, rồi quyết định mở/không mở lệnh.")

print(f"\n{'='*70}")
print(f"  DEMO HOÀN TẤT - Toàn bộ pipeline đã chạy thành công!")
print(f"{'='*70}")
