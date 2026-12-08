"""Generate review figures only from saved experiment outputs and source structure."""
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import joblib
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = ROOT / 'bao_cao/hinh_anh'
EXP = ROOT / 'data/experiments/review_20261205'
plt.rcParams['font.family'] = 'DejaVu Sans'
plt.rcParams['font.size'] = 12
summary = json.loads((EXP / 'validation_summary.json').read_text(encoding='utf-8'))


def box(ax, x, y, w, h, title, body, color='#e8f1fa'):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=.08',
                              facecolor=color, edgecolor='#24435b', linewidth=1.2))
    ax.text(x+w/2, y+h-.27, title, ha='center', va='top', fontsize=16, weight='bold')
    ax.text(x+w/2, y+.2, body, ha='center', va='bottom', fontsize=14, linespacing=1.5)


def main():
    cm = np.asarray(summary['confusion_matrix'])
    fig, ax = plt.subplots(figsize=(7.5, 5.5), layout='constrained')
    ax.imshow(cm, cmap='Blues')
    for i in range(3):
        for j in range(3):
            ax.text(j, i, str(cm[i, j]), ha='center', va='center', fontsize=15,
                    color='white' if cm[i,j] > cm.max()*.6 else '#17334c')
    ax.set(xticks=range(3), yticks=range(3), xticklabels=['HOLD', 'BUY', 'SELL'],
           yticklabels=['HOLD', 'BUY', 'SELL'], xlabel='Dự đoán', ylabel='Nhãn thực tế',
           title='Tổ hợp CPU – Test ngoài mẫu (517 mẫu)')
    fig.savefig(OUT / 'review_confusion_matrix.png', dpi=180)
    plt.close(fig)

    model = joblib.load(EXP / 'model_fallback.joblib')
    cols = summary['metadata']['feature_columns']
    imp = model.estimator.named_estimators_['rf'].feature_importances_.reshape(-1, len(cols)).sum(axis=0)
    imp = imp / imp.sum() * 100
    selected = np.argsort(imp)[-15:]
    fig, ax = plt.subplots(figsize=(10, 6), layout='constrained')
    bars = ax.barh(np.asarray(cols)[selected], imp[selected], color='#246798')
    ax.bar_label(bars, fmt='%.2f%%', padding=3, fontsize=12)
    ax.set(xlim=(0, imp.max()*1.22), xlabel='Độ quan trọng RF sau cộng 5 nhóm thống kê (%)',
           title='Top 15 đặc trưng – Random Forest trong tổ hợp CPU 05/12/2026')
    fig.savefig(OUT / 'review_feature_importance.png', dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(12, 8))
    ax.set(xlim=(0, 12), ylim=(0, 8)); ax.axis('off')
    box(ax,.2,5.6,3.4,1.7,'AIEngine / FeatureEngine','Dữ liệu → đặc trưng → dự báo\nModelTrainer / PatternMatcher')
    box(ax,4.2,5.6,3.4,1.7,'AITrader / RiskManager','Điều phối và giới hạn rủi ro\nBaseExecutionBackend')
    box(ax,8.2,5.6,3.4,1.7,'MT5GatewayManager','LocalMT5Client\nMT5GatewayClient')
    box(ax,.2,2.9,3.4,1.7,'Database (SQLite)','PaperExecutionBackend\nNhật ký và cấu hình')
    box(ax,4.2,2.9,3.4,1.7,'QuantBacktester','BaseStrategy\nCác chiến lược kiểm thử')
    box(ax,8.2,2.9,3.4,1.7,'MT5IPCExecutionBackend','Chỉ phát tín hiệu IPC\nĐọc vị thế từ MT5 Gateway')
    box(ax,.5,.25,5.1,1.7,'MQL5: lớp CGridManager','Ma trận tầng/chu kỳ, bước lưới, lot\nĐối tượng ExtGridManager', '#edf6ed')
    box(ax,6.2,.25,5.1,1.7,'MQL5: các module chứa hàm','OrderManager.mqh / Dashboard.mqh\nFileBridge.mqh / Filters.mqh', '#fff2db')
    for start,end in [((3.7,6.4),(4.1,6.4)),((7.7,6.4),(8.1,6.4)),
                      ((1.9,5.5),(1.9,4.7)),((5.9,5.5),(5.9,4.7)),
                      ((9.9,5.5),(9.9,4.7)),((9.9,2.8),(8.8,2.05))]:
        ax.annotate('', xy=end, xytext=start, arrowprops={'arrowstyle':'->','color':'#334155','lw':1.5})
    ax.set_title('Các lớp triển khai và ranh giới module MQL5', fontsize=15, pad=12)
    fig.tight_layout(); fig.savefig(OUT / 'review_class_diagram.png', dpi=180); plt.close(fig)

    fig, ax = plt.subplots(figsize=(12, 8))
    ax.set(xlim=(0,12),ylim=(0,8)); ax.axis('off')
    entries = [
        ('1. V_Capital_OOP.mq5', 'OnInit / OnTick / OnTimer\nĐiều phối sự kiện', '#e8f1fa'),
        ('2. Inputs / Enums', 'Cấu hình, enum và PosCache\nRefreshPositionCache()', '#e8f1fa'),
        ('3. Filters.mqh', 'ATR / EMA và bộ lọc\nWithinSession()', '#e8f1fa'),
        ('4. CGridManager', 'Ma trận tầng và chu kỳ\nKhoảng lưới / khối lượng', '#edf6ed'),
        ('5. OrderManager.mqh', 'ReadAISignal / CheckAllEntryLogic\nDD Cutoff / Basket TP', '#fff2db'),
        ('6. FileBridge.mqh', 'EnsureLogOpened / LogCSV\nNhật ký CSV', '#fff2db'),
        ('7. Dashboard.mqh', 'DrawDashboard\nThông tin và nút điều khiển', '#fff2db'),
    ]
    for i,(title,body,color) in enumerate(entries):
        x = .3 + (i%2)*6
        y = 5.9-(i//2)*1.8
        box(ax,x,y,5.3,1.45,title,body,color)
    ax.set_title('Tổ chức robot MQL5 theo mã nguồn hiện tại', fontsize=15)
    fig.tight_layout(); fig.savefig(OUT / 'review_mql5_pipeline.png', dpi=180); plt.close(fig)


if __name__ == '__main__':
    main()
