# -*- coding: utf-8 -*-
"""
Generate 11 clean Visual Paradigm-style UML Diagrams (PNG, 220 DPI) for Chapter 3:
  1. 01_usecase_tong_quan.png
  2. 02_erd_sqlite.png
  3. 03_uc_module1_auth_mt5.png
  4. 04_seq_module1_auth_mt5.png
  5. 05_uc_module2_ai_analyst.png
  6. 06_seq_module2_ai_analyst.png
  7. 07_uc_module3_backtest.png
  8. 08_seq_module3_backtest.png
  9. 09_uc_module4_trading.png
 10. 10_seq_module4_trading.png
 11. 11_class_diagram.png
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Ellipse, Rectangle, Circle, FancyArrowPatch

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hinh_anh", "uml_mau")
os.makedirs(OUT_DIR, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Tahoma"]
plt.rcParams["axes.unicode_minus"] = False

# Visual Paradigm classic UML palette
VPP_FILL = "#DCEBFA"      # classic VPP light blue
VPP_EDGE = "#2B5B84"      # classic VPP dark blue border
VPP_HEAD = "#B8D6F4"
VPP_ERD_FILL = "#FFFDF5"
VPP_ERD_HEAD = "#DCEBFA"
VPP_ACT = "#E8F1FA"


def draw_actor(ax, x, y, label, scale=1.0):
    """Draw classic UML stick-figure actor (human primary actor)."""
    r = 0.22 * scale
    ax.add_patch(Circle((x, y + 0.55 * scale), r, facecolor="white", edgecolor="#1F2937", lw=1.6, zorder=5))
    ax.plot([x, x], [y + 0.33 * scale, y - 0.15 * scale], color="#1F2937", lw=1.6, zorder=5)
    ax.plot([x - 0.32 * scale, x + 0.32 * scale], [y + 0.18 * scale, y + 0.18 * scale], color="#1F2937", lw=1.6, zorder=5)
    ax.plot([x, x - 0.28 * scale], [y - 0.15 * scale, y - 0.55 * scale], color="#1F2937", lw=1.6, zorder=5)
    ax.plot([x, x + 0.28 * scale], [y - 0.15 * scale, y - 0.55 * scale], color="#1F2937", lw=1.6, zorder=5)
    ax.text(x, y - 0.72 * scale, label, ha="center", va="top", fontsize=9.0, fontweight="bold", color="#111827")


def draw_system_actor(ax, x, y, label, w=2.15, h=0.95):
    """Draw standard Visual Paradigm <<actor>> rectangle for external systems."""
    box = Rectangle((x - w / 2, y - h / 2), w, h, facecolor="#F3F8FE", edgecolor=VPP_EDGE, lw=1.5, zorder=5)
    ax.add_patch(box)
    ax.text(x, y + h * 0.24, "<<actor>>", ha="center", va="center", fontsize=7.8, style="italic", color="#4B5563", zorder=6)
    ax.text(x, y - h * 0.12, label, ha="center", va="center", fontsize=8.4, fontweight="bold", color="#111827", zorder=6)


def draw_usecase(ax, x, y, text, w=3.1, h=0.78, fontsize=8.8):
    """Draw classic VPP light-blue UML Use Case oval."""
    ell = Ellipse((x, y), w, h, facecolor=VPP_FILL, edgecolor=VPP_EDGE, lw=1.4, zorder=4)
    ax.add_patch(ell)
    ax.text(x, y, text, ha="center", va="center", fontsize=fontsize, color="#111827", zorder=5)


def draw_line(ax, p1, p2, dashed=False, arrow=False, label="", label_offset=(0, 0.15)):
    if arrow:
        arr = FancyArrowPatch(
            p1, p2,
            arrowstyle="-|>" if not dashed else "->",
            mutation_scale=13,
            linestyle="--" if dashed else "-",
            color="#374151",
            lw=1.2,
            zorder=3,
        )
        ax.add_patch(arr)
    else:
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], linestyle="--" if dashed else "-", color="#374151", lw=1.2, zorder=3)
    if label:
        mx = (p1[0] + p2[0]) / 2 + label_offset[0]
        my = (p1[1] + p2[1]) / 2 + label_offset[1]
        ax.text(mx, my, label, ha="center", va="center", fontsize=8.0, style="italic",
                color="#1F2937", bbox=dict(facecolor="white", edgecolor="none", pad=1.2), zorder=6)


def save_fig(fig, filename):
    path = os.path.join(OUT_DIR, filename)
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"[OK] {filename}")


# ---------------------------------------------------------------------------
# 1. USE CASE TONG QUAN
# ---------------------------------------------------------------------------
def build_uc_overview():
    fig, ax = plt.subplots(figsize=(12.5, 8.2))
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 10)
    ax.axis("off")

    # System boundary
    ax.add_patch(Rectangle((3.0, 0.5), 7.8, 9.0, facecolor="#FAFCFF", edgecolor="#1F2937", lw=1.6, zorder=1))
    ax.text(6.9, 9.2, "HỆ THỐNG HỖ TRỢ RA QUYẾT ĐỊNH VQUANT 360", ha="center", va="center",
            fontsize=11, fontweight="bold", color="#1E3A5F")

    # Left Actors
    draw_actor(ax, 1.3, 6.6, "Nhà giao dịch /\nQuản trị viên\n(Admin)")
    draw_actor(ax, 1.3, 2.7, "Người xem\n(Viewer)")

    # Right Actors (External Systems as standard <<actor>> boxes)
    draw_system_actor(ax, 12.6, 7.6, "MetaTrader 5\n(Terminal / Broker)")
    draw_system_actor(ax, 12.6, 4.9, "Nguồn tin tức\n& LLM API")
    draw_system_actor(ax, 12.6, 2.2, "Nền tảng\nTelegram")

    ucs = [
        ("UC1", 6.8, 8.3, "UC1: Đăng nhập & Quản lý người dùng"),
        ("UC2", 6.8, 7.1, "UC2: Quản lý kết nối đa cổng MetaTrader 5"),
        ("UC3", 6.8, 5.9, "UC3: Xem biểu đồ XAU/USD & Nhật ký tín hiệu"),
        ("UC4", 6.8, 4.7, "UC4: Dự báo xu hướng AI & Hỏi đáp LLM"),
        ("UC5", 6.8, 3.5, "UC5: Kiểm thử chiến lược & So sánh A/B/C"),
        ("UC6", 6.8, 2.3, "UC6: Giao dịch tự động & Robot MQL5 OOP"),
        ("UC7", 6.8, 1.1, "UC7: Cảnh báo tin tức & Điều khiển Telegram"),
    ]
    pos = {}
    for code, cx, cy, lbl in ucs:
        draw_usecase(ax, cx, cy, lbl, w=5.6, h=0.78, fontsize=8.8)
        pos[code] = (cx, cy)

    # Admin links
    for code in ["UC1", "UC2", "UC3", "UC4", "UC5", "UC6", "UC7"]:
        draw_line(ax, (1.8, 6.7), (4.0, pos[code][1]))

    # Viewer links
    for code in ["UC1", "UC3", "UC5"]:
        draw_line(ax, (1.8, 2.8), (4.0, pos[code][1]))

    # External actor links (connect to left edge of <<actor>> boxes at x=11.52)
    for code in ["UC2", "UC3", "UC5", "UC6"]:
        draw_line(ax, (9.6, pos[code][1]), (11.52, 7.6))
    draw_line(ax, (9.6, pos["UC4"][1]), (11.52, 4.9))
    draw_line(ax, (9.6, pos["UC7"][1]), (11.52, 4.9))
    draw_line(ax, (9.6, pos["UC7"][1]), (11.52, 2.2))
    draw_line(ax, (9.6, pos["UC6"][1]), (11.52, 2.2))

    save_fig(fig, "01_usecase_tong_quan.png")


# ---------------------------------------------------------------------------
# 2. MODULE USE CASE BUILDER (4 MODULES)
# ---------------------------------------------------------------------------
def build_module_uc(filename, title, left_actors, right_actors, usecases, links, rels):
    fig, ax = plt.subplots(figsize=(11.2, 6.2))
    ax.set_xlim(0, 12.5)
    ax.set_ylim(0, 7.2)
    ax.axis("off")

    ax.add_patch(Rectangle((2.8, 0.5), 6.8, 6.2, facecolor="#FAFCFF", edgecolor="#1F2937", lw=1.5, zorder=1))
    ax.text(6.2, 6.38, title, ha="center", va="center", fontsize=10.5, fontweight="bold", color="#1E3A5F")

    lpos = {}
    for name, x, y in left_actors:
        draw_actor(ax, x, y, name, scale=0.92)
        lpos[name] = (x + 0.45, y + 0.1)

    rpos = {}
    for name, x, y in right_actors:
        draw_system_actor(ax, x, y, name, w=2.15, h=0.92)
        rpos[name] = (x - 1.08, y)

    upos = {}
    for code, cx, cy, lbl, w in usecases:
        draw_usecase(ax, cx, cy, lbl, w=w, h=0.76, fontsize=8.4)
        upos[code] = (cx, cy, w)

    for src, dst in links:
        if src in lpos:
            ux, uy, uw = upos[dst]
            draw_line(ax, lpos[src], (ux - uw / 2, uy))
        elif dst in rpos:
            ux, uy, uw = upos[src]
            draw_line(ax, (ux + uw / 2, uy), rpos[dst])

    for src, dst, lbl, off in rels:
        x1, y1, _ = upos[src]
        x2, y2, _ = upos[dst]
        p1 = (x1, y1 - 0.39) if y1 > y2 else (x1, y1 + 0.39)
        p2 = (x2, y2 + 0.39) if y1 > y2 else (x2, y2 - 0.39)
        draw_line(ax, p1, p2, dashed=True, arrow=True, label=lbl, label_offset=off)

    save_fig(fig, filename)


# ---------------------------------------------------------------------------
# 3. SEQUENCE DIAGRAM BUILDER (4 MODULES)
# ---------------------------------------------------------------------------
def build_sequence(filename, title, participants, messages):
    n = len(participants)
    fig_w = max(11.5, n * 2.2)
    fig_h = max(6.4, 2.0 + len(messages) * 0.62)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_xlim(0, n * 2.2)
    ax.set_ylim(0, fig_h)
    ax.axis("off")

    ax.text(n * 1.1, fig_h - 0.25, title, ha="center", va="center", fontsize=11, fontweight="bold", color="#1E3A5F")

    top_y = fig_h - 0.95
    bot_y = 0.45
    xs = {}

    for idx, p in enumerate(participants):
        cx = 1.1 + idx * 2.2
        xs[p] = cx
        box = FancyBboxPatch((cx - 0.88, top_y - 0.30), 1.76, 0.60,
                             boxstyle="round,pad=0.04", facecolor=VPP_FILL, edgecolor=VPP_EDGE, lw=1.4, zorder=4)
        ax.add_patch(box)
        ax.text(cx, top_y, p, ha="center", va="center", fontsize=8.4, fontweight="bold", color="#111827", zorder=5)
        ax.plot([cx, cx], [top_y - 0.30, bot_y], linestyle="--", color="#6B7280", lw=1.1, zorder=1)

    y = top_y - 0.72
    step_y = (top_y - bot_y - 0.8) / max(len(messages), 1)

    for src, dst, lbl, is_return in messages:
        x1, x2 = xs[src], xs[dst]
        if src == dst:
            # Self-call
            ax.plot([x1, x1 + 0.55, x1 + 0.55, x1], [y, y, y - 0.24, y - 0.24], color="#1F2937", lw=1.2, zorder=3)
            arr = FancyArrowPatch((x1 + 0.15, y - 0.24), (x1, y - 0.24), arrowstyle="-|>", mutation_scale=11, color="#1F2937", lw=1.2, zorder=4)
            ax.add_patch(arr)
            ax.text(x1 + 0.62, y - 0.10, lbl, ha="left", va="center", fontsize=7.9, color="#111827",
                    bbox=dict(facecolor="white", edgecolor="none", pad=1.0), zorder=6)
        else:
            # Activation bar
            ax.add_patch(Rectangle((x2 - 0.08, y - 0.22), 0.16, 0.28, facecolor=VPP_ACT, edgecolor=VPP_EDGE, lw=0.9, zorder=2))
            arr = FancyArrowPatch(
                (x1, y), (x2, y),
                arrowstyle="->" if is_return else "-|>",
                mutation_scale=12,
                linestyle="--" if is_return else "-",
                color="#374151" if is_return else "#111827",
                lw=1.25,
                zorder=4,
            )
            ax.add_patch(arr)
            ax.text((x1 + x2) / 2, y + 0.14, lbl, ha="center", va="bottom", fontsize=7.9,
                    style="italic" if is_return else "normal",
                    color="#111827", bbox=dict(facecolor="white", edgecolor="none", pad=0.8), zorder=6)
        y -= step_y

    save_fig(fig, filename)


# ---------------------------------------------------------------------------
# 4. ERD 10 TABLES (SQLite)
# ---------------------------------------------------------------------------
def build_erd():
    fig, ax = plt.subplots(figsize=(14.0, 10.0))
    ax.set_xlim(0, 15.5)
    ax.set_ylim(0, 11.2)
    ax.axis("off")

    ax.text(7.75, 10.85, "SƠ ĐỒ QUAN HỆ THỰC THỂ (ERD) — CƠ SỞ DỮ LIỆU SQLITE (VQUANT 360)",
            ha="center", va="center", fontsize=11.5, fontweight="bold", color="#1E3A5F")

    tables = [
        ("users", 0.4, 8.1, ["PK id : TEXT", "UQ username : TEXT", "display_name : TEXT", "password_hash : TEXT", "role : TEXT", "is_active : INT"]),
        ("sessions", 4.1, 8.4, ["PK token : TEXT", "FK user_id : TEXT", "expires_at : REAL", "created_at : TEXT"]),
        ("app_settings", 7.8, 8.6, ["PK key : TEXT", "value_json : TEXT", "updated_at : TEXT"]),
        ("telegram_channels", 11.4, 7.8, ["PK id : TEXT", "name : TEXT", "bot_token : TEXT", "chat_id : TEXT", "notify_signals : INT", "notify_trades : INT", "notify_news : INT"]),
        ("mt5_gateways", 0.4, 4.1, ["PK id : TEXT", "name : TEXT", "gateway_type : TEXT", "base_url / terminal_path", "account_login : TEXT", "bridge_state : TEXT", "last_balance : REAL", "is_primary : INT"]),
        ("ai_providers", 4.1, 4.3, ["PK id : TEXT", "name : TEXT", "api_format : TEXT", "base_url : TEXT", "active_model : TEXT", "temperature : REAL", "is_active : INT"]),
        ("signal_logs", 7.8, 4.1, ["PK id : INT AI", "timestamp : TEXT", "symbol : TEXT", "price : REAL", "prev_signal : TEXT", "new_signal : TEXT", "confidence : REAL", "reason : TEXT"]),
        ("paper_accounts", 11.4, 4.8, ["PK id : TEXT", "initial_balance : REAL", "balance : REAL", "ticket_seq : INT"]),
        ("paper_positions", 11.4, 0.5, ["PK ticket : INT", "symbol : TEXT", "side : TEXT", "lot : REAL", "open_price : REAL", "tp_price / sl_price", "ai_confidence : REAL"]),
        ("paper_closed_trades", 7.8, 0.3, ["PK id : INT AI", "ticket : INT", "type : TEXT", "lot : REAL", "open_price : REAL", "close_price : REAL", "pnl : REAL", "reason : TEXT"]),
    ]

    w = 3.25
    row_h = 0.28
    boxes = {}
    for name, x, y, cols in tables:
        h = 0.42 + len(cols) * row_h + 0.12
        ax.add_patch(Rectangle((x, y), w, h, facecolor=VPP_ERD_FILL, edgecolor=VPP_EDGE, lw=1.3, zorder=2))
        ax.add_patch(Rectangle((x, y + h - 0.42), w, 0.42, facecolor=VPP_ERD_HEAD, edgecolor=VPP_EDGE, lw=1.3, zorder=3))
        ax.text(x + w / 2, y + h - 0.21, name, ha="center", va="center", fontsize=9.0, fontweight="bold", color="#1E3A5F", zorder=4)
        cy = y + h - 0.60
        for c in cols:
            is_pk = c.startswith("PK ") or c.startswith("FK ")
            ax.text(x + 0.12, cy, c, ha="left", va="center", fontsize=7.8,
                    fontweight="bold" if is_pk else "normal",
                    color="#B45309" if c.startswith("PK ") else ("#1D4ED8" if c.startswith("FK ") else "#1F2937"), zorder=4)
            cy -= row_h
        boxes[name] = (x, y, w, h)

    # FK Relation: users 1 --- * sessions
    u = boxes["users"]
    s = boxes["sessions"]
    draw_line(ax, (u[0] + u[2], u[1] + u[3] * 0.6), (s[0], s[1] + s[3] * 0.6), label="1 : N", label_offset=(0, 0.2))

    # Logical link: paper_accounts -> paper_positions -> paper_closed_trades
    pa = boxes["paper_accounts"]
    pp = boxes["paper_positions"]
    pc = boxes["paper_closed_trades"]
    draw_line(ax, (pa[0] + pa[2] / 2, pa[1]), (pp[0] + pp[2] / 2, pp[1] + pp[3]), dashed=True, label="1 : N", label_offset=(0.35, 0))
    draw_line(ax, (pp[0], pp[1] + 1.0), (pc[0] + pc[2], pc[1] + 1.0), dashed=True, label="close", label_offset=(0, 0.22))

    save_fig(fig, "02_erd_sqlite.png")


# ---------------------------------------------------------------------------
# 5. CLASS DIAGRAM (PYTHON + MQL5 OOP)
# ---------------------------------------------------------------------------
def build_class_diagram():
    fig, ax = plt.subplots(figsize=(14.0, 8.8))
    ax.set_xlim(0, 15.2)
    ax.set_ylim(0, 9.6)
    ax.axis("off")

    ax.text(7.6, 9.25, "BIỂU ĐỒ LỚP (CLASS DIAGRAM) — HỆ THỐNG VQUANT 360 & ROBOT MQL5 OOP",
            ha="center", va="center", fontsize=11.5, fontweight="bold", color="#1E3A5F")

    classes = [
        ("FeatureEngine & ModelTrainer", 0.3, 6.0,
         ["+ FEATURE_COLUMNS[24]", "- time_steps = 50, horizon = 4"],
         ["+ add_features(df)", "+ compute_supertrend(df)", "+ prepare_chronological_splits()", "+ train(df)"]),
        ("AIEngine (Python)", 4.1, 5.7,
         ["- model, scaler, metadata", "- pattern_matcher", "- hft_streamer, llm_analyst"],
         ["+ load_model()", "+ predict() : AIInferenceResult", "+ predict_series(df_h4)", "+ _build_signal_reason()"]),
        ("AITrader & RiskManager", 7.9, 5.7,
         ["- risk_config : RiskConfig", "- paper_backend, mt5_gw_backend", "- decision_log : List"],
         ["+ run_step()", "+ execute_manual_order()", "+ close_all_positions()", "+ check_dd_cutoff()"]),
        ("MT5GatewayManager", 11.7, 5.9,
         ["- db : Database", "- _clients : Dict"],
         ["+ get_client(gw_id)", "+ get_local_client()", "+ test_gateway(gw_id)"]),
        ("QuantBacktester", 0.3, 1.3,
         ["- initial_balance, spread", "- strategy : BaseStrategy"],
         ["+ run(timeframe)", "+ compare_ab(s1, s2)", "+ calculate_metrics()"]),
        ("Database (SQLite)", 4.1, 1.3,
         ["- db_path : str"],
         ["+ authenticate_user()", "+ list_mt5_gateways()", "+ save_signal_log()", "+ get_setting() / set_setting()"]),
        ("CGridManager (MQL5)", 7.9, 1.3,
         ["- m_cycles[] : CycleConfig", "- m_cycleCount : int"],
         ["+ Initialize(caps, lots, dist)", "+ GetTierAndCycle()", "+ CalculateAdaptiveGridDistance()", "+ CalculateBreakevenPrice()"]),
        ("COrderManager & CDashboard", 11.7, 1.1,
         ["- g_ai_signal, g_ai_confidence", "- g_ai_signal_time"],
         ["+ ReadAISignal()", "+ CheckAllEntryLogic()", "+ CheckBasketTP()", "+ CheckDDCutoff()", "+ DrawDashboard()"]),
    ]

    w = 3.25
    bmap = {}
    for name, x, y, attrs, methods in classes:
        lh = 0.26
        h_head = 0.42
        h_attr = len(attrs) * lh + 0.14
        h_meth = len(methods) * lh + 0.14
        h = h_head + h_attr + h_meth
        ax.add_patch(Rectangle((x, y), w, h, facecolor="white", edgecolor=VPP_EDGE, lw=1.35, zorder=2))
        ax.add_patch(Rectangle((x, y + h - h_head), w, h_head, facecolor=VPP_FILL, edgecolor=VPP_EDGE, lw=1.35, zorder=3))
        ax.plot([x, x + w], [y + h_meth, y + h_meth], color=VPP_EDGE, lw=1.0, zorder=3)
        ax.text(x + w / 2, y + h - h_head / 2, name, ha="center", va="center", fontsize=8.1, fontweight="bold", color="#1E3A5F", zorder=4)
        cy = y + h - h_head - 0.18
        for a in attrs:
            ax.text(x + 0.10, cy, a, ha="left", va="center", fontsize=7.5, color="#374151", zorder=4)
            cy -= lh
        cy = y + h_meth - 0.18
        for m in methods:
            ax.text(x + 0.10, cy, m, ha="left", va="center", fontsize=7.5, color="#111827", zorder=4)
            cy -= lh
        bmap[name] = (x, y, w, h)

    # Relationships (zero crossings)
    draw_line(ax, (bmap["AIEngine (Python)"][0], 7.0), (bmap["FeatureEngine & ModelTrainer"][0] + w, 7.0), arrow=True, label="uses", label_offset=(0, 0.22))
    draw_line(ax, (bmap["AITrader & RiskManager"][0], 7.0), (bmap["AIEngine (Python)"][0] + w, 7.0), arrow=True, label="queries", label_offset=(0, 0.22))
    draw_line(ax, (bmap["AITrader & RiskManager"][0] + w, 7.0), (bmap["MT5GatewayManager"][0], 7.0), arrow=True, label="routes", label_offset=(0, 0.22))
    draw_line(ax, (bmap["QuantBacktester"][0] + 1.6, bmap["QuantBacktester"][1] + bmap["QuantBacktester"][3]), (bmap["FeatureEngine & ModelTrainer"][0] + 1.6, bmap["FeatureEngine & ModelTrainer"][1]), arrow=True, label="features", label_offset=(0.45, 0))
    draw_line(ax, (bmap["AIEngine (Python)"][0] + 1.6, bmap["AIEngine (Python)"][1]), (bmap["Database (SQLite)"][0] + 1.6, bmap["Database (SQLite)"][1] + bmap["Database (SQLite)"][3]), arrow=True, label="logs", label_offset=(0.35, 0))
    draw_line(ax, (bmap["COrderManager & CDashboard"][0], 2.3), (bmap["CGridManager (MQL5)"][0] + w, 2.3), arrow=True, label="uses", label_offset=(0, 0.22))
    draw_line(ax, (bmap["MT5GatewayManager"][0] + 1.6, bmap["MT5GatewayManager"][1]), (bmap["COrderManager & CDashboard"][0] + 1.6, bmap["COrderManager & CDashboard"][1] + bmap["COrderManager & CDashboard"][3]), dashed=True, arrow=True, label="MT5 / IPC", label_offset=(0.55, 0))

    save_fig(fig, "11_class_diagram.png")


if __name__ == "__main__":
    build_uc_overview()
    build_erd()

    # Module 1: Auth & MT5 Gateways
    build_module_uc(
        "03_uc_module1_auth_mt5.png",
        "MODULE 1: ĐĂNG NHẬP & QUẢN LÝ CỔNG MT5",
        [("Quản trị viên\n(Admin)", 1.2, 3.6)],
        [("MetaTrader 5\nTerminal", 11.2, 2.6)],
        [
            ("login", 6.2, 5.2, "Đăng nhập & Xác thực phiên", 4.6),
            ("user", 6.2, 3.9, "Quản lý tài khoản & Đổi mật khẩu", 4.6),
            ("gw", 6.2, 2.5, "Thêm / Sửa cấu hình MT5 Gateway", 4.6),
            ("test", 6.2, 1.2, "Kiểm tra kết nối & Đồng bộ số dư", 4.6),
        ],
        [("Quản trị viên\n(Admin)", "login"), ("Quản trị viên\n(Admin)", "user"), ("Quản trị viên\n(Admin)", "gw"), ("Quản trị viên\n(Admin)", "test"), ("test", "MetaTrader 5\nTerminal")],
        [("gw", "test", "<<include>>", (0.75, 0))],
    )

    build_sequence(
        "04_seq_module1_auth_mt5.png",
        "BIỂU ĐỒ TUẦN TỰ — MODULE ĐĂNG NHẬP & KẾT NỐI CỔNG MT5",
        ["Admin", "Web Portal", "Auth / SQLite", "MT5GatewayMgr", "LocalMT5Client"],
        [
            ("Admin", "Web Portal", "1: Nhập username, password", False),
            ("Web Portal", "Auth / SQLite", "2: POST /api/auth/login -> verify_password()", False),
            ("Auth / SQLite", "Web Portal", "3: Trả session_token + role ADMIN", True),
            ("Admin", "Web Portal", "4: Chọn tab MT5 Gateways & nhấn Test Connect", False),
            ("Web Portal", "MT5GatewayMgr", "5: POST /api/mt5/gateways/{id}/test", False),
            ("MT5GatewayMgr", "LocalMT5Client", "6: mt5.initialize() & account_info()", False),
            ("LocalMT5Client", "MT5GatewayMgr", "7: Trả login, server, balance, equity", True),
            ("MT5GatewayMgr", "Auth / SQLite", "8: Cập nhật trạng thái Connected vào mt5_gateways", False),
            ("MT5GatewayMgr", "Web Portal", "9: Hiển thị thẻ Gateway Connected", True),
        ],
    )

    # Module 2: AI Forecast & LLM Analyst
    build_module_uc(
        "05_uc_module2_ai_analyst.png",
        "MODULE 2: PHÂN TÍCH THỊ TRƯỜNG, DỰ BÁO AI & TƯ VẤN LLM",
        [("Nhà giao dịch", 1.2, 3.6)],
        [("MT5 Data Feed", 11.2, 4.8), ("LLM & Tin tức", 11.2, 2.2)],
        [
            ("chart", 6.2, 5.2, "Xem biểu đồ nến XAU/USD & SuperTrend", 4.9),
            ("pred", 6.2, 3.8, "Chạy dự báo AI Ensemble (ML + KNN + NLP)", 4.9),
            ("audit", 6.2, 2.5, "Ghi lý do & Xem Nhật ký tín hiệu (Audit Log)", 4.9),
            ("llm", 6.2, 1.2, "Hỏi đáp phân tích với Live AI Analyst (LLM)", 4.9),
        ],
        [("Nhà giao dịch", "chart"), ("Nhà giao dịch", "pred"), ("Nhà giao dịch", "audit"), ("Nhà giao dịch", "llm"),
         ("chart", "MT5 Data Feed"), ("pred", "MT5 Data Feed"), ("pred", "LLM & Tin tức"), ("llm", "LLM & Tin tức")],
        [("pred", "audit", "<<include>>", (0.75, 0))],
    )

    build_sequence(
        "06_seq_module2_ai_analyst.png",
        "BIỂU ĐỒ TUẦN TỰ — MODULE PHÂN TÍCH THỊ TRƯỜNG & DỰ BÁO AI",
        ["Trader", "Web Portal", "AIEngine", "FeatureEngine", "SQLite / IPC", "LLMAnalyst"],
        [
            ("Trader", "Web Portal", "1: Nhấn Run AI Cycle", False),
            ("Web Portal", "AIEngine", "2: POST /api/ai/predict -> predict()", False),
            ("AIEngine", "FeatureEngine", "3: add_features(150 nến H4 đóng cửa)", False),
            ("FeatureEngine", "AIEngine", "4: Trả ma trận 24 đặc trưng dừng", True),
            ("AIEngine", "AIEngine", "5: Ensemble (ML + KNN + NLP) & Decision Gate", False),
            ("AIEngine", "SQLite / IPC", "6: Lưu signal_logs & ghi vc_signal_XAUUSDm.txt", False),
            ("AIEngine", "Web Portal", "7: Trả tín hiệu, xác suất & lý do định lượng", True),
            ("Trader", "Web Portal", "8: Gửi câu hỏi tại Live XAUUSD AI Analyst", False),
            ("Web Portal", "LLMAnalyst", "9: POST /api/ai/analyze (kèm bối cảnh nến)", False),
            ("LLMAnalyst", "Web Portal", "10: Trả phân tích xu hướng & Support/Resistance", True),
        ],
    )

    # Module 3: Backtest Lab (Only external system MetaTrader 5, no CSV actor)
    build_module_uc(
        "07_uc_module3_backtest.png",
        "MODULE 3: PHÒNG THÍ NGHIỆM KIỂM THỬ (BACKTEST LAB)",
        [("Nhà giao dịch", 1.2, 3.6)],
        [("MetaTrader 5\nData Feed", 11.2, 3.6)],
        [
            ("cfg", 6.2, 5.2, "Cấu hình tham số & Chi phí (Spread/Swap)", 4.9),
            ("run", 6.2, 3.8, "Chạy mô phỏng chiến lược (Run Backtest)", 4.9),
            ("ab", 6.2, 2.5, "So sánh đối chứng chiến lược (Compare A/B/C)", 4.9),
            ("exp", 6.2, 1.2, "Xem Equity Curve & Xuất báo cáo chi tiết", 4.9),
        ],
        [("Nhà giao dịch", "cfg"), ("Nhà giao dịch", "run"), ("Nhà giao dịch", "ab"), ("Nhà giao dịch", "exp"),
         ("run", "MetaTrader 5\nData Feed"), ("ab", "MetaTrader 5\nData Feed")],
        [("run", "cfg", "<<include>>", (0.75, 0)), ("run", "exp", "<<include>>", (0.75, 0))],
    )

    build_sequence(
        "08_seq_module3_backtest.png",
        "BIỂU ĐỒ TUẦN TỰ — MODULE KIỂM THỬ CHIẾN LƯỢC (BACKTEST LAB)",
        ["Trader", "Web Portal", "BacktestRoute", "QuantBacktester", "AIEngine", "Metrics & Report"],
        [
            ("Trader", "Web Portal", "1: Chọn chiến lược, vốn, phí & nhấn Run Backtest", False),
            ("Web Portal", "BacktestRoute", "2: POST /api/backtest/run", False),
            ("BacktestRoute", "QuantBacktester", "3: Chạy mô phỏng với cấu hình & dữ liệu nến", False),
            ("QuantBacktester", "AIEngine", "4: Dự báo chuỗi H4 & chiếu nhân quả +4h", False),
            ("AIEngine", "QuantBacktester", "5: Trả chuỗi tín hiệu AI lịch sử", True),
            ("QuantBacktester", "QuantBacktester", "6: Duyệt nến, khớp lệnh, trừ Spread/Swap & DD", False),
            ("QuantBacktester", "Metrics & Report", "7: Tính bộ chỉ số & tạo bảng Monthly PnL", False),
            ("Metrics & Report", "Web Portal", "8: Hiển thị Equity Curve, A/B/C & Sổ lệnh", True),
        ],
    )

    # Module 4: AI Trade Desk & Robot MQL5 OOP
    build_module_uc(
        "09_uc_module4_trading.png",
        "MODULE 4: GIAO DỊCH TỰ ĐỘNG & ROBOT MQL5 OOP",
        [("Quản trị viên\n(Admin)", 1.2, 3.6)],
        [("MetaTrader 5\n(Robot MQL5)", 11.2, 4.7), ("Telegram Bot", 11.2, 2.2)],
        [
            ("risk", 6.2, 5.2, "Cấu hình rủi ro & Kênh thực thi MT5", 4.9),
            ("man", 6.2, 3.8, "Đặt lệnh thủ công & Đóng lệnh khẩn cấp", 4.9),
            ("auto", 6.2, 2.5, "Vận hành giao dịch tự động & Robot MQL5 OOP", 4.9),
            ("tele", 6.2, 1.2, "Nhận cảnh báo tin tức, lệnh & Điều khiển Telegram", 4.9),
        ],
        [("Quản trị viên\n(Admin)", "risk"), ("Quản trị viên\n(Admin)", "man"), ("Quản trị viên\n(Admin)", "auto"), ("Quản trị viên\n(Admin)", "tele"),
         ("man", "MetaTrader 5\n(Robot MQL5)"), ("auto", "MetaTrader 5\n(Robot MQL5)"), ("auto", "Telegram Bot"), ("tele", "Telegram Bot")],
        [("auto", "risk", "<<include>>", (0.75, 0))],
    )

    build_sequence(
        "10_seq_module4_trading.png",
        "BIỂU ĐỒ TUẦN TỰ — MODULE GIAO DỊCH TỰ ĐỘNG & ĐỒNG BỘ MT5",
        ["Admin", "Web Portal", "AITrader", "RiskManager", "ExecutionBackend", "TelegramNotifier"],
        [
            ("Admin", "Web Portal", "1: Lưu cấu hình rủi ro & bật Auto-Trading", False),
            ("Web Portal", "AITrader", "2: Kích hoạt vòng lặp tự động (chu kỳ 15s)", False),
            ("AITrader", "AITrader", "3: Đánh giá SuperTrend + AI Filter + News Shield", False),
            ("AITrader", "RiskManager", "4: Kiểm tra giới hạn lệnh, lot & DD Cutoff", False),
            ("RiskManager", "AITrader", "5: Xác nhận hợp lệ (APPROVED)", True),
            ("AITrader", "ExecutionBackend", "6: Gửi lệnh mở/đóng (MT5 Gateway / IPC / Paper)", False),
            ("ExecutionBackend", "AITrader", "7: Trả mã ticket & đồng bộ số dư MT5 thực tế", True),
            ("AITrader", "TelegramNotifier", "8: Đẩy thông báo khớp lệnh & tin tức về Telegram", False),
            ("AITrader", "Web Portal", "9: Đồng bộ vị thế & số dư lên giao diện (2s)", True),
        ],
    )

    build_class_diagram()
    print("DONE: All 11 UML diagrams generated in", OUT_DIR)
