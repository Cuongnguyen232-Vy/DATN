# -*- coding: utf-8 -*-
"""Generate 4 crisp explanatory visual diagrams to replace text-heavy sections in Chapters 1, 2, 3."""

import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle

plt.rcParams["font.sans-serif"] = ["Segoe UI", "Arial", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hinh_anh")


def gen_dss_model():
    """Hình 1.1: Mô hình 4 phân hệ DSS của VQuant 360"""
    fig, ax = plt.subplots(figsize=(11.5, 6.2), dpi=220)
    ax.set_xlim(0, 12.0)
    ax.set_ylim(0, 6.6)
    ax.axis("off")

    ax.text(6.0, 6.25, "MÔ HÌNH HỆ THỐNG HỖ TRỢ RA QUYẾT ĐỊNH GIAO DỊCH (DSS — VQUANT 360)",
            ha="center", va="center", fontsize=11.5, fontweight="bold", color="#1E3A5F")

    # Center User / Trader
    center = FancyBboxPatch((4.25, 2.55), 3.5, 1.35, boxstyle="round,pad=0.10",
                            facecolor="#1E3A5F", edgecolor="#0F172A", lw=1.8)
    ax.add_patch(center)
    ax.text(6.0, 3.38, "NHÀ GIAO DỊCH / QUẢN TRỊ VIÊN", ha="center", va="center",
            fontsize=9.5, fontweight="bold", color="white")
    ax.text(6.0, 2.95, "Ra quyết định & Giám sát 24/7\n(MT5 Dashboard • Web Portal • Telegram)",
            ha="center", va="center", fontsize=8.0, color="#E2E8F0")

    cards = [
        (0.4, 4.35, 3.5, 1.45, "1. PHÂN HỆ DỮ LIỆU", "Data Management Subsystem",
         "• Nến OHLCV đa khung từ MT5\n• 24 đặc trưng dừng nhân quả\n• Cơ sở dữ liệu SQLite (10 bảng)", "#0F4C81", "#EFF6FF"),
        (8.1, 4.35, 3.5, 1.45, "2. PHÂN HỆ MÔ HÌNH AI", "Model Management Subsystem",
         "• CNN-BiGRU & Temporal Ensemble\n• So khớp quỹ đạo KNN (K=50)\n• Lọc tin NLP & Trợ lý LLM", "#4C1D95", "#F5F3FF"),
        (0.4, 0.55, 3.5, 1.45, "3. PHÂN HỆ QUY TẮC & RỦI RO", "Knowledge / Rule Base",
         "• Ma trận lưới DCA 6 tầng theo ATR\n• Khóa chiều AI & Watchdog 4 giờ\n• Cắt lỗ bất đồng bộ DD Cutoff", "#14532D", "#F0FDF4"),
        (8.1, 0.55, 3.5, 1.45, "4. PHÂN HỆ GIAO DIỆN & CẢNH BÁO", "User Interface Subsystem",
         "• Dashboard & Inputs trên MT5\n• Cổng Web FastAPI & Backtest Lab\n• Cảnh báo tức thì Telegram Bot", "#9A3412", "#FFF7ED"),
    ]

    for x, y, w, h, title, sub, body, edge, bg in cards:
        box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08", facecolor=bg, edgecolor=edge, lw=1.6)
        ax.add_patch(box)
        ax.text(x + w / 2, y + h - 0.24, title, ha="center", va="center", fontsize=9.0, fontweight="bold", color=edge)
        ax.text(x + w / 2, y + h - 0.48, sub, ha="center", va="center", fontsize=7.6, style="italic", color="#475569")
        ax.text(x + 0.16, y + 0.46, body, ha="left", va="center", fontsize=8.0, color="#1E293B", linespacing=1.32)

    arrows = [
        ((3.95, 4.75), (4.75, 3.95)),
        ((8.05, 4.75), (7.25, 3.95)),
        ((3.95, 1.75), (4.75, 2.50)),
        ((8.05, 1.75), (7.25, 2.50)),
    ]
    for p1, p2 in arrows:
        ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="<->", mutation_scale=14, lw=1.6, color="#334155"))

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "hinh_1_1_dss_model.png"), dpi=220)
    plt.close(fig)
    print("[OK] hinh_1_1_dss_model.png")


def gen_nlp_news_shield():
    """Hình 2.4: Luồng xử lý NLP tin tức vĩ mô & cơ chế đảo chiều cảm xúc Vàng"""
    fig, ax = plt.subplots(figsize=(12.2, 4.6), dpi=220)
    ax.set_xlim(0, 13.0)
    ax.set_ylim(0, 5.0)
    ax.axis("off")

    ax.text(6.5, 4.65, "LUỒNG PHÂN TÍCH CẢM XÚC TIN TỨC VĨ MÔ & LÁ CHẮN NEWS SHIELD (XAU/USD)",
            ha="center", va="center", fontsize=11.2, fontweight="bold", color="#1E3A5F")

    steps = [
        (0.3, 1.25, 2.5, 2.75, "1. NGUỒN TIN VĨ MÔ", "ForexFactory (Lịch USD)\nFinnhub / NewsAPI\n\n• Non-Farm Payrolls\n• CPI, Lãi suất FED\n• Tin địa chính trị", "#0F4C81", "#EFF6FF"),
        (3.4, 1.25, 2.7, 2.75, "2. CHẤM ĐIỂM NLP", "FinBERT + Financial VADER\n+ Macro Surprise\n\n• So sánh Actual vs Forecast\n• Trọng số từ khóa hawkish,\n  dovish, war crisis...", "#4C1D95", "#F5F3FF"),
        (6.7, 1.25, 2.7, 2.75, "3. ĐẢO CHIỀU VÀNG", "Quy luật nghịch pha USD\n\n• Tin Mỹ tốt (USD tăng)\n  → Đảo dấu (-1) → Giảm Vàng\n• Khủng hoảng / Chiến tranh\n  → Trú ẩn (+1) → Tăng Vàng", "#B45309", "#FFFBEB"),
        (10.0, 1.25, 2.7, 2.75, "4. LÁ CHẮN & CẢNH BÁO", "News Shield (±30 phút)\n\n• Tin Đỏ (High) cận kề:\n  Ép tín hiệu về NEUTRAL\n• Đẩy cảnh báo sớm kèm\n  điểm NLP về Telegram", "#991B1B", "#FEF2F2"),
    ]

    for x, y, w, h, title, body, edge, bg in steps:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08", facecolor=bg, edgecolor=edge, lw=1.6))
        ax.add_patch(FancyBboxPatch((x, y + h - 0.52), w, 0.52, boxstyle="round,pad=0.04", facecolor=edge, edgecolor=edge, lw=1.0))
        ax.text(x + w / 2, y + h - 0.26, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color="white")
        ax.text(x + 0.14, y + (h - 0.52) / 2, body, ha="left", va="center", fontsize=8.0, color="#1E293B", linespacing=1.35)

    for x1, x2 in [(2.85, 3.35), (6.15, 6.65), (9.45, 9.95)]:
        ax.add_patch(FancyArrowPatch((x1, 2.62), (x2, 2.62), arrowstyle="-|>", mutation_scale=15, lw=1.8, color="#334155"))

    ax.text(6.5, 0.55, "Ví dụ thực tế: Bản tin Unemployment Rate tăng (USD yếu) → NLP Score = +0.296 (BULLISH GOLD) → Cảnh báo sớm Telegram trước 30 phút",
            ha="center", va="center", fontsize=8.5, style="italic", color="#334155",
            bbox=dict(facecolor="#F1F5F9", edgecolor="#CBD5E1", boxstyle="round,pad=0.3"))

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "hinh_2_4_nlp_news_shield.png"), dpi=220)
    plt.close(fig)
    print("[OK] hinh_2_4_nlp_news_shield.png")


def gen_triple_barrier_and_purge():
    """Hình 3.x: Minh họa Gán nhãn Triple-Barrier & Chia tập Purged Chronological Split"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.6), dpi=220, gridspec_kw={"width_ratios": [1.15, 1.0]})

    # Left: Triple-Barrier
    t = np.arange(0, 5)
    c0 = 3650.0
    atr = 16.0
    upper = c0 + 1.25 * atr  # 3670
    lower = c0 - 1.25 * atr  # 3630

    p_buy = [3650, 3656, 3664, 3673, 3675]
    p_sell = [3650, 3643, 3635, 3627, 3624]
    p_hold = [3650, 3655, 3647, 3654, 3651]

    ax1.axhline(upper, color="#15803D", linestyle="--", lw=1.8, label=f"Rào trên: $C_t + 1,25×ATR$ ({upper:.0f})")
    ax1.axhline(lower, color="#DC2626", linestyle="--", lw=1.8, label=f"Rào dưới: $C_t - 1,25×ATR$ ({lower:.0f})")
    ax1.axvline(4, color="#475569", linestyle=":", lw=1.8, label="Rào thời gian: H = 4 nến H4")
    ax1.plot(t, p_buy, "-o", lw=2.0, color="#16A34A", label="Chạm trên trước → Nhãn BUY (1)")
    ax1.plot(t, p_sell, "-s", lw=2.0, color="#EF4444", label="Chạm dưới trước → Nhãn SELL (2)")
    ax1.plot(t, p_hold, "-^", lw=1.8, color="#64748B", label="Hết 4 nến chưa chạm → HOLD (0)")
    ax1.set_title("A. Gán nhãn Triple-Barrier theo biến động ATR(14)", fontsize=10.5, fontweight="bold")
    ax1.set_xlabel("Số nến H4 tương lai (t → t + 4)", fontsize=9.2)
    ax1.set_ylabel("Giá XAU/USD (USD/oz)", fontsize=9.2)
    ax1.set_xticks([0, 1, 2, 3, 4])
    ax1.set_xticklabels(["t", "t+1", "t+2", "t+3", "t+4"])
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="best", fontsize=7.6, framealpha=0.92)

    # Right: Purged Chronological Split
    ax2.set_xlim(0, 100)
    ax2.set_ylim(0, 6)
    ax2.axis("off")
    ax2.set_title("B. Chia tập theo dòng thời gian chống rò rỉ (Purged Split)", fontsize=10.5, fontweight="bold")

    segments = [
        (2, 62, "#1D6FA5", "Tập Train (70%)\n3.412 mẫu\n(Fit RobustScaler)"),
        (64, 5, "#F59E0B", ""),
        (69, 13, "#7C3AED", "Val\n15%\n(685)"),
        (82, 5, "#F59E0B", ""),
        (87, 11, "#15803D", "Test\n15%\n(685)"),
    ]
    for x, w, col, lbl in segments:
        ax2.add_patch(Rectangle((x, 2.7), w, 1.5, facecolor=col, edgecolor="#0F172A", lw=1.2))
        if lbl:
            ax2.text(x + w / 2, 3.45, lbl, ha="center", va="center", fontsize=8.0, fontweight="bold", color="white")

    # Purge gap annotations
    ax2.annotate("Purge Gap\n54 nến", xy=(66.5, 4.25), xytext=(60, 5.25),
                 ha="center", fontsize=8.0, fontweight="bold", color="#B45309",
                 arrowprops=dict(arrowstyle="->", color="#B45309", lw=1.3))
    ax2.annotate("Purge Gap\n54 nến", xy=(84.5, 4.25), xytext=(86, 5.25),
                 ha="center", fontsize=8.0, fontweight="bold", color="#B45309",
                 arrowprops=dict(arrowstyle="->", color="#B45309", lw=1.3))

    ax2.annotate("", xy=(98, 1.9), xytext=(2, 1.9), arrowprops=dict(arrowstyle="->", lw=1.8, color="#334155"))
    ax2.text(50, 1.5, "Trục thời gian tăng dần (Quá khứ → Hiện tại — Tuyệt đối không xáo trộn ngẫu nhiên)",
             ha="center", fontsize=8.2, style="italic", color="#334155")
    ax2.text(50, 0.65, "Khoảng đệm Purge = TIME_STEPS (50) + Horizon (4) = 54 nến\nĐảm bảo 0% dữ liệu tương lai lọt vào tập Train/Validation",
             ha="center", va="center", fontsize=8.3, color="#0F172A",
             bbox=dict(facecolor="#FEF3C7", edgecolor="#F59E0B", boxstyle="round,pad=0.35"))

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "hinh_3_x_triple_barrier_purge.png"), dpi=220)
    plt.close(fig)
    print("[OK] hinh_3_x_triple_barrier_purge.png")


def gen_mql5_oop_pipeline():
    """Hình 3.x: Kiến trúc 7 phân hệ Robot MQL5 OOP & Luồng xử lý 1 tick giá"""
    fig, ax = plt.subplots(figsize=(12.4, 5.0), dpi=220)
    ax.set_xlim(0, 13.2)
    ax.set_ylim(0, 5.4)
    ax.axis("off")

    ax.text(6.6, 5.05, "KIẾN TRÚC 7 PHÂN HỆ ROBOT MQL5 OOP (V CAPITAL OOP) & LUỒNG XỬ LÝ TỪNG TICK",
            ha="center", va="center", fontsize=11.3, fontweight="bold", color="#1E3A5F")

    # Top config bar
    cfg = FancyBboxPatch((0.4, 3.85), 12.4, 0.78, boxstyle="round,pad=0.06", facecolor="#F1F5F9", edgecolor="#475569", lw=1.4)
    ax.add_patch(cfg)
    ax.text(6.6, 4.24, "Phân hệ 1 & 2: Enums + Inputs (9 nhóm tham số cấu hình: Lot, Ma trận 6 tầng, ATR Shield, EMA 21/89, DD Cutoff 35%, AI Bridge)",
            ha="center", va="center", fontsize=8.7, fontweight="bold", color="#1E293B")

    mods = [
        (0.4, 0.9, 2.25, 2.4, "3. FileBridge", "Cầu nối AI & Log", "• Đọc tín hiệu IPC\n• Watchdog 4 giờ\n• Ghi CSV kiểm toán", "#0F4C81", "#EFF6FF"),
        (3.0, 0.9, 2.25, 2.4, "4. Filters", "Bộ lọc kỹ thuật", "• EMA 21/89 (H4/H1)\n• Đo ATR(14) M15\n• Kiểm tra giờ phiên", "#4C1D95", "#F5F3FF"),
        (5.6, 0.9, 2.35, 2.4, "5. CGridManager", "Ma trận DCA 6 tầng", "• 4 chế độ ATR Regime\n• Tính bước lưới động\n• Tính hòa vốn rổ lệnh", "#14532D", "#F0FDF4"),
        (8.3, 0.9, 2.30, 2.4, "6. OrderManager", "Thực thi & Rủi ro", "• PosCache tốc độ tick\n• Khóa chiều AI Filter\n• Basket TP & DD 35%", "#991B1B", "#FEF2F2"),
        (10.95, 0.9, 1.85, 2.4, "7. Dashboard", "UI trên Chart", "• Hiển thị KPI\n• Đường Buy/Sell TP\n• 3 nút tương tác", "#9A3412", "#FFF7ED"),
    ]

    for x, y, w, h, title, sub, body, edge, bg in mods:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.07", facecolor=bg, edgecolor=edge, lw=1.6))
        ax.add_patch(FancyBboxPatch((x, y + h - 0.48), w, 0.48, boxstyle="round,pad=0.04", facecolor=edge, edgecolor=edge, lw=1.0))
        ax.text(x + w / 2, y + h - 0.24, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color="white")
        ax.text(x + w / 2, y + h - 0.72, sub, ha="center", va="center", fontsize=7.8, style="italic", color=edge)
        ax.text(x + 0.12, y + 0.72, body, ha="left", va="center", fontsize=7.9, color="#1E293B", linespacing=1.35)
        ax.add_patch(FancyArrowPatch((x + w / 2, 3.82), (x + w / 2, 3.35), arrowstyle="-|>", mutation_scale=11, lw=1.2, color="#64748B"))

    for x1, x2 in [(2.68, 2.97), (5.28, 5.57), (7.98, 8.27), (10.63, 10.92)]:
        ax.add_patch(FancyArrowPatch((x1, 2.1), (x2, 2.1), arrowstyle="-|>", mutation_scale=14, lw=1.7, color="#334155"))

    ax.text(6.6, 0.38, "Vòng lặp OnTick() thực thi toàn bộ chuỗi kiểm tra trong < 1 mili-giây nhờ bộ đệm vị thế PosCache & đóng lệnh bất đồng bộ Async Mode",
            ha="center", va="center", fontsize=8.4, style="italic", color="#334155")

    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "hinh_3_x_mql5_oop_pipeline.png"), dpi=220)
    plt.close(fig)
    print("[OK] hinh_3_x_mql5_oop_pipeline.png")


if __name__ == "__main__":
    gen_dss_model()
    gen_nlp_news_shield()
    gen_triple_barrier_and_purge()
    gen_mql5_oop_pipeline()
