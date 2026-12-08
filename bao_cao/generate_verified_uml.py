"""Generate UML views whose class names, inheritance and ERD are checked against source.

These are selected design views, not a claim that every attribute or branch is shown.
PNG and editable PlantUML descriptions are written together.
"""
import ast
import json
from pathlib import Path
import re
import sqlite3
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Ellipse, Circle, FancyArrowPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'bao_cao/hinh_anh/uml_verified'
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 12})
BLUE, EDGE = '#e4eff9', '#274b69'
CLASSES = {}
for source in (ROOT / 'src').rglob('*.py'):
    for node in ast.walk(ast.parse(source.read_text(encoding='utf-8-sig'))):
        if isinstance(node, ast.ClassDef):
            CLASSES[node.name] = node


def save(fig, name, puml):
    fig.savefig(OUT / (name + '.png'), dpi=200, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    (OUT / (name + '.puml')).write_text('@startuml\nskinparam defaultFontName Arial\n' + puml + '\n@enduml\n', encoding='utf-8')


def actor(ax, x, y, label):
    ax.add_patch(Circle((x, y+.28), .16, fill=False, ec=EDGE, lw=1.3))
    ax.plot([x, x], [y+.12, y-.3], color=EDGE)
    ax.plot([x-.26, x+.26], [y-.02, y-.02], color=EDGE)
    ax.plot([x-.23, x, x+.23], [y-.65, y-.3, y-.65], color=EDGE)
    ax.text(x, y-.78, label, ha='center', va='top', fontsize=12, weight='bold')


def line(ax, start, end, kind='association', label=''):
    if kind == 'inherit':
        patch = FancyArrowPatch(start, end, arrowstyle='-|>', mutation_scale=17,
                                facecolor='white', edgecolor=EDGE, lw=1.2)
    else:
        patch = FancyArrowPatch(start, end, arrowstyle='->' if kind != 'association' else '-',
                                linestyle='--' if kind == 'dependency' else '-',
                                mutation_scale=13, color=EDGE, lw=1.1)
    ax.add_patch(patch)
    if label:
        ax.text((start[0]+end[0])/2, (start[1]+end[1])/2+.09, label,
                ha='center', fontsize=10.5, bbox={'facecolor':'white','edgecolor':'none','pad':1})


def fitted_text(ax, x, y, label, width, fontsize=12, **kwargs):
    """Fit actual rendered glyph widths, including long source identifiers."""
    item = ax.text(x, y, label, fontsize=fontsize, **kwargs)
    ax.figure.canvas.draw()
    pixels = abs(ax.transData.transform((width, 0))[0] - ax.transData.transform((0, 0))[0])
    actual = item.get_window_extent().width
    if actual > pixels:
        item.set_fontsize(fontsize * pixels / actual)
    return item


def usecases(name, title, cases, viewer=(), external=None, includes=()):
    external = external or {}
    height = max(5.5, len(cases)*.9+1.6)
    fig, ax = plt.subplots(figsize=(10, height*.70))
    ax.set(xlim=(0, 14), ylim=(0, height)); ax.axis('off')
    ax.add_patch(Rectangle((2.7,.35),8.4,height-.65,fc='#fcfdff',ec=EDGE,lw=1.4))
    fitted_text(ax,6.9,height-.78,title,8.0,ha='center',fontsize=14,weight='bold')
    actor(ax,1.1,height*.67,'Admin')
    if viewer:
        actor(ax,1.1,height*.27,'Viewer')
    locations = {}
    puml = 'left to right direction\nactor Admin\n' + ('actor Viewer\n' if viewer else '') + 'rectangle "VQuant" {\n'
    for index,(code,label) in enumerate(cases):
        y = height-1.4-index*.9
        locations[code] = y
        ax.add_patch(Ellipse((6.9,y),7.4,.65,fc=BLUE,ec=EDGE,lw=1.2))
        ax.text(6.9,y,label,ha='center',va='center',fontsize=12)
        line(ax,(1.45,height*.67),(3.2,y))
        puml += f'usecase "{label}" as {code}\n'
    puml += '}\n'
    for code,_ in cases:
        puml += f'Admin -- {code}\n'
    for code in viewer:
        line(ax,(1.45,height*.27),(3.2,locations[code]))
        puml += f'Viewer -- {code}\n'
    for i,(label,targets) in enumerate(external.items()):
        y = height-1.4-i*max(1.6,(height-3)/max(1,len(external)-1))
        actor(ax,12.6,y,label.replace(' ', '\n', 1))
        alias = 'external'+str(i)
        puml += f'actor "{label}" as {alias}\n'
        for code in targets:
            line(ax,(10.6,locations[code]),(12.25,y))
            puml += f'{alias} -- {code}\n'
    for start,end in includes:
        y1,y2 = locations[start],locations[end]
        ax.plot([10.6,10.85,10.85],[y1,y1,y2],color=EDGE,ls='--',lw=1)
        line(ax,(10.85,y2),(10.6,y2),'dependency')
        ax.text(9.9,(y1+y2)/2,'«include»',ha='center',fontsize=9,
                bbox={'facecolor':'white','edgecolor':'none','pad':1})
        puml += f'{start} ..> {end} : <<include>>\n'
    save(fig,name,puml)


def sequence(name, title, participants, events):
    def event_height(event):
        if event[0] == 'end':
            return .55
        if event[0] in ('alt', 'else', 'opt', 'loop'):
            return .60
        if event[0] == 'note':
            return .75 + .30 * len(textwrap.wrap(event[1], 82))
        return .90
    height = 1.8 + sum(event_height(event) for event in events)
    fig,ax = plt.subplots(figsize=(10, height*.66))
    ax.set(xlim=(0,16),ylim=(0,height)); ax.axis('off')
    ax.text(8,height-.25,title,ha='center',fontsize=14,weight='bold')
    xs = {p:1.6+i*(12.8/max(1,len(participants)-1)) for i,p in enumerate(participants)}
    puml = ''
    for p,x in xs.items():
        ax.add_patch(Rectangle((x-1.35,height-1.15),2.7,.6,fc=BLUE,ec=EDGE))
        fitted_text(ax,x,height-.85,p,2.55,ha='center',va='center',fontsize=12,weight='bold')
        ax.plot([x,x],[height-1.15,.3],ls='--',lw=.8,color='#74808b')
        puml += f'participant "{p}" as {p}\n'
    y = height-1.7
    stack=[]
    for event in events:
        kind = event[0]
        if kind in ('alt','opt','loop'):
            stack.append((y+.24, kind))
            ax.text(.28,y,event[1],ha='left',va='center',fontsize=11.5,weight='bold',
                    bbox={'facecolor':'white','edgecolor':EDGE,'pad':2})
            puml += kind+' '+event[1]+'\n'
        elif kind == 'else':
            ax.plot([.18,15.82],[y+.12,y+.12],ls='--',color=EDGE,lw=.8)
            ax.text(.3,y-.09,event[1],fontsize=11,bbox={'facecolor':'white','edgecolor':'none'})
            puml += 'else '+event[1]+'\n'
        elif kind == 'end':
            top,operator = stack.pop()
            ax.add_patch(Rectangle((.16,y-.10),15.68,top-y+.10,fill=False,ec=EDGE,lw=.8))
            puml += 'end\n'
        elif kind == 'note':
            ax.text(8,y-.08,textwrap.fill(event[1],82),ha='center',va='top',fontsize=10.5,
                        bbox={'facecolor':'#fff6db','edgecolor':'#c1a66b','pad':3})
            puml += 'note over '+participants[0]+','+participants[-1]+' : '+event[1]+'\n'
        else:
            _,src,dst,label = event
            x1,x2 = xs[src],xs[dst]
            if src == dst:
                ax.plot([x1,x1+.5,x1+.5],[y,y,y-.17],color=EDGE,lw=1)
                line(ax,(x1+.5,y-.17),(x1,y-.17),'call')
                ax.text(x1+.60,y+.06,textwrap.fill(label,48),fontsize=9.5,va='bottom',
                            bbox={'facecolor':'white','edgecolor':'none','pad':1})
            else:
                line(ax,(x1,y-.10),(x2,y-.10),'dependency' if kind=='ret' else 'call')
                max_chars=max(32,int(abs(x2-x1)*9))
                ax.text((x1+x2)/2,y+.03,textwrap.fill(label,max_chars),ha='center',va='bottom',fontsize=10.8,
                            bbox={'facecolor':'white','edgecolor':'none','pad':1})
            puml += f'{src} {"-->" if kind=="ret" else "->"} {dst} : {label}\n'
        y -= event_height(event)
    assert not stack, name
    save(fig,name,puml)


def class_box(ax,x,y,name,attrs,methods,w=4.8,abstract=False):
    if name != 'CGridManager':
        assert name in CLASSES, name
        available={n.name for n in CLASSES[name].body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
        for method in methods:
            method_name=method.split('(')[0].lstrip('+ -')
            assert method_name in available,(name,method_name)
    else:
        source=(ROOT/'mql5/Include/VQuant/Trading/GridManager.mqh').read_text(encoding='utf-8')
        assert all(m.split('(')[0].lstrip('+ -')+'(' in source for m in methods)
    h=.58+max(1,len(attrs))*.32+.15+len(methods)*.34+.12
    ax.add_patch(Rectangle((x,y),w,h,fc=BLUE,ec=EDGE,lw=1.2))
    ax.plot([x,x+w],[y+h-.58]*2,color=EDGE,lw=1)
    separator=y+.12+len(methods)*.34
    ax.plot([x,x+w],[separator]*2,color=EDGE,lw=1)
    fitted_text(ax,x+w/2,y+h-.29,name,w-.15,ha='center',va='center',fontsize=13.2,weight='bold',style='italic' if abstract else 'normal')
    for i,label in enumerate(attrs):
        fitted_text(ax,x+.10,y+h-.82-i*.32,label,w-.20,fontsize=11.6,va='center')
    for i,label in enumerate(methods):
        fitted_text(ax,x+.10,separator-.24-i*.34,label,w-.20,fontsize=11.6,va='center')
    return (x,y,w,h)


def classes(name,title,specs,edges,note=''):
    fig,ax=plt.subplots(figsize=(10,7.5))
    ax.set(xlim=(-.3,16.4),ylim=(-.5,12)); ax.axis('off')
    ax.text(8,11.7,title,ha='center',fontsize=14,weight='bold')
    boxes={}
    puml=''
    for cls,x,y,attrs,methods,abstract in specs:
        boxes[cls]=class_box(ax,x,y,cls,attrs,methods,abstract=abstract)
        puml += ('abstract ' if abstract else '')+f'class {cls} {{\n'+'\n'.join(attrs+methods)+'\n}\n'
    for child,parent,kind,label,side in edges:
        a,b=boxes[child],boxes[parent]
        if kind=='inherit' and child in CLASSES:
            assert parent in [ast.unparse(base).split('.')[-1] for base in CLASSES[child].bases],(child,parent)
        if side=='horizontal':
            direction=1 if a[0]<b[0] else -1
            start=(a[0]+a[2] if direction==1 else a[0],a[1]+a[3]/2)
            end=(b[0] if direction==1 else b[0]+b[2],b[1]+b[3]/2)
        else:
            upwards = a[1] < b[1]
            start=(a[0]+a[2]/2,a[1]+a[3] if upwards else a[1])
            end=(b[0]+b[2]/2,b[1] if upwards else b[1]+b[3])
        line(ax,start,end,kind,'' if side=='horizontal' else label)
        puml+=f'{child} '+{'inherit':'--|>','dependency':'..>','call':'-->'}[kind]+f' {parent}'+(' : '+label if label else '')+'\n'
    ax.text(8,-.12,textwrap.fill(note,110),ha='center',va='center',fontsize=10.5)
    save(fig,name,puml)


def erd():
    source=(ROOT/'src/db/database.py').read_text(encoding='utf-8')
    ddl=re.findall(r'CREATE TABLE IF NOT EXISTS \w+\s*\(.*?\n\s*\);',source,re.S)
    conn=sqlite3.connect(':memory:'); conn.executescript('\n'.join(ddl))
    names=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    assert len(names)==10
    fk=[]
    for name in names:
        fk += [(name,row[3],row[2],row[4]) for row in conn.execute(f'PRAGMA foreign_key_list({name})')]
    assert fk==[('sessions','user_id','users','id')]
    chosen={
        'users':['id','username','role','is_active'], 'sessions':['token','user_id','expires_at'],
        'app_settings':['key','value_json'], 'mt5_gateways':['id','gateway_type','default_symbol'],
        'ai_providers':['id','api_format','active_model'], 'telegram_channels':['id','chat_id','is_active'],
        'paper_accounts':['id','balance','ticket_seq'], 'paper_positions':['ticket','symbol','side','lot'],
        'paper_closed_trades':['id','ticket','pnl'], 'signal_logs':['id','new_signal','confidence'],
    }
    fig,ax=plt.subplots(figsize=(10,8.2)); ax.set(xlim=(0,16),ylim=(0,12)); ax.axis('off')
    ax.text(8,11.65,'ERD vật lý — chỉ vẽ khóa ngoại thực sự có trong SQLite',ha='center',fontsize=14,weight='bold')
    boxes={}; puml=''
    for i,(name,columns) in enumerate(chosen.items()):
        x=.2+(i%3)*5.3; y=9.1-(i//3)*2.6
        schema={r[1]:r for r in conn.execute(f'PRAGMA table_info({name})')}
        assert set(columns)<=schema.keys()
        h=.55+len(columns)*.32+.18
        ax.add_patch(Rectangle((x,y),4.8,h,fc='#fffdf5',ec=EDGE))
        ax.add_patch(Rectangle((x,y+h-.55),4.8,.55,fc=BLUE,ec=EDGE))
        ax.text(x+2.4,y+h-.275,name,ha='center',va='center',fontsize=12.8,weight='bold')
        puml+=f'entity {name} {{\n'
        for j,col in enumerate(columns):
            info=schema[col]; marker='PK ' if info[5] else ('FK ' if name=='sessions' and col=='user_id' else '')
            label=marker+col+' : '+info[2]
            ax.text(x+.12,y+h-.8-j*.32,label,fontsize=11.5)
            puml+=label+'\n'
        puml+='}\n'; boxes[name]=(x,y,4.8,h)
    u,s=boxes['users'],boxes['sessions']
    line(ax,(u[0]+u[2],u[1]+.8),(s[0],s[1]+.8),'association')
    ax.text(5.25,10.32,'1 : 0..*',ha='center',fontsize=10,bbox={'facecolor':'white','edgecolor':'none','pad':1})
    puml+='users ||--o{ sessions : user_id\n'
    ax.text(8,.12,'Thuộc tính đã lược bớt. Paper dùng tài khoản mặc định; chưa có account_id/FK giữa các bảng Paper.\nĐóng vị thế là thao tác nghiệp vụ, không phải quan hệ khóa ngoại với paper_closed_trades.',
            ha='center',fontsize=10.5)
    save(fig,'02_erd_sqlite',puml)
    return {'table_count':len(names),'foreign_keys':fk}


def main():
    usecases('01_usecase_tong_quan','VQUANT — CÁC MỤC TIÊU NGƯỜI DÙNG',[
        ('Login','Đăng nhập'),('Users','Quản lý người dùng'),('Gateways','Quản lý / kiểm tra MT5 Gateway'),
        ('View','Xem biểu đồ và nhật ký'),('Predict','Chạy phân tích AI'),('LLM','Hỏi đáp phân tích LLM'),
        ('Backtest','Chạy / đối chiếu backtest'),('Trade','Đặt lệnh và vận hành tự động'),('Telegram','Cấu hình cảnh báo Telegram')],
        viewer=('Login','View'), external={'MT5 Terminal':['Gateways','View','Predict','Backtest','Trade'],
                 'Nguồn tin':['Predict'],'LLM API':['LLM'],'Telegram API':['Telegram','Trade']})
    usecases('03_uc_module1_auth_mt5','ĐĂNG NHẬP VÀ QUẢN LÝ GATEWAY',[
        ('Login','Đăng nhập'),('Users','Quản lý người dùng'),('Gateways','Thêm / sửa / xóa gateway'),
        ('Test','Kiểm tra kết nối MT5')],viewer=('Login',),external={'MT5 Terminal':['Test']})
    usecases('05_uc_module2_ai_analyst','PHÂN TÍCH VÀ GIÁM SÁT THỊ TRƯỜNG',[
        ('View','Xem biểu đồ và SuperTrend'),('Predict','Chạy dự báo AI'),('Audit','Xem nhật ký tín hiệu'),
        ('LLM','Hỏi đáp phân tích LLM')],viewer=('View','Audit'),external={'MT5 Data':['View','Predict'],'Nguồn tin':['Predict'],'LLM API':['LLM']})
    usecases('07_uc_module3_backtest','KIỂM THỬ CHIẾN LƯỢC',[
        ('Config','Chọn chiến lược, dữ liệu và chi phí'),('Run','Chạy một backtest'),
        ('Compare','Đối chiếu ba chiến lược'),('Report','Xem kết quả / tải báo cáo')],external={'MT5 Data':['Run']},includes=(('Compare','Run'),))
    usecases('09_uc_module4_trading','GIAO DỊCH CÓ KIỂM SOÁT RỦI RO',[
        ('Config','Cấu hình rủi ro và gateway'),('Manual','Đặt lệnh tay'),('Auto','Chạy chu kỳ tự động'),
        ('Risk','Kiểm tra điều kiện rủi ro'),('Close','Đóng vị thế / đóng khẩn cấp'),('Pause','Tạm dừng mở lệnh mới')],
        external={'MT5 Terminal':['Manual','Auto','Close'],'Telegram API':['Auto']},includes=(('Manual','Risk'),('Auto','Risk')))

    sequence('04_seq_module1_auth_mt5','ĐĂNG NHẬP VÀ KIỂM TRA KẾT NỐI', ['Admin','WebAPI','AuthService','Database','GatewayManager'],[
        ('call','Admin','WebAPI','POST /api/auth/login'),('call','WebAPI','AuthService','authenticate(username, password)'),
        ('call','AuthService','Database','Đọc user và xác minh mật khẩu'),('alt','alt [thông tin không hợp lệ]'),
        ('ret','AuthService','WebAPI','Không xác thực được'),('ret','WebAPI','Admin','HTTP 401'),('else','[hợp lệ]'),
        ('call','AuthService','Database','Tạo sessions(token, user_id)'),('ret','AuthService','WebAPI','token và role từ users'),
        ('ret','WebAPI','Admin','Cookie phiên và HTTP 200'),('end',),('opt','opt [ADMIN chọn Test Connect]'),
        ('call','Admin','WebAPI','POST /mt5/gateways/{id}/test'),('call','WebAPI','GatewayManager','require_admin; test_gateway(id)'),
        ('note','GatewayManager chọn LocalMT5Client hoặc MT5GatewayClient theo gateway_type'),
        ('call','GatewayManager','Database','Lưu telemetry thành công hoặc last_error'),
        ('ret','GatewayManager','WebAPI','Kết quả kiểm tra kết nối'),('ret','WebAPI','Admin','Hiển thị trạng thái gateway'),('end',)])
    sequence('06_seq_module2_ai_analyst','PHÂN TÍCH AI KHÔNG TỰ PHÁT LỆNH', ['Admin','WebAPI','AIEngine','FeatureEngine','Audit'],[
        ('call','Admin','WebAPI','POST /api/ai/predict'),('call','WebAPI','AIEngine','predict(dispatch_ipc=False)'),
        ('call','AIEngine','FeatureEngine','add_features(nến H4 đã đóng)'),('ret','FeatureEngine','AIEngine','24 đặc trưng'),
        ('call','AIEngine','AIEngine','Scaler; mô hình; KNN; NLP; SuperTrend'),('alt','alt [News Shield đang chặn]'),
        ('call','AIEngine','AIEngine','Ép NEUTRAL'),('else','[không chặn]'),('call','AIEngine','AIEngine','Hợp nhất xác suất; Decision Gate'),('end',),
        ('call','AIEngine','Audit','record_inference(result)'),('note','Audit ghi JSONL; chỉ ghi signal_logs khi tín hiệu đổi. Không ghi tệp tín hiệu MT5.'),
        ('ret','AIEngine','WebAPI','Tín hiệu, xác suất và lý do'),('ret','WebAPI','Admin','HTTP 200: kết quả phân tích'),
        ('note','Hỏi đáp LLM là yêu cầu POST /api/ai/analyze riêng; LLMAnalyst trả phân tích hoặc dùng Local Quant khi API lỗi.')])
    sequence('08_seq_module3_backtest','BACKTEST VÀ KIỂM TRA NGOÀI MẪU', ['Admin','BacktestAPI','QuantBacktester','Strategy','AIEngine'],[
        ('call','Admin','BacktestAPI','POST /api/backtest/run'),('call','BacktestAPI','QuantBacktester','run(ai_engine=...)'),
        ('call','QuantBacktester','Strategy','prepare(df_candles, ai_engine)'),('opt','opt [chiến lược có AI]'),
        ('call','Strategy','AIEngine','predict_series(df_h4)'),('ret','AIEngine','Strategy','Xác suất / tín hiệu theo H4'),
        ('call','Strategy','Strategy','available_time = H4 + 4h; merge_asof backward'),('end',),('ret','Strategy','QuantBacktester','Dữ liệu có chỉ báo và tín hiệu'),
        ('alt','alt [OOS được bật nhưng mốc thiếu / dữ liệu không đủ]'),('ret','QuantBacktester','BacktestAPI','Từ chối; không dùng lại Train'),
        ('else','[điều kiện hợp lệ]'),('loop','loop [mỗi nến sau warmup / mốc OOS]'),
        ('call','QuantBacktester','QuantBacktester','Mô phỏng chi phí, đóng / mở, DD'),('end',),
        ('ret','QuantBacktester','BacktestAPI','Metrics, trades và equity curve'),
        ('call','BacktestAPI','BacktestAPI','generate_html_report(result)'),('ret','BacktestAPI','Admin','JSON và report_url'),('end',)])
    sequence('10a_seq_monitoring','GIÁM SÁT VỊ THẾ VÀ KIỂM TRA DỮ LIỆU', ['Admin','WebAPI','AITrader','RiskManager','Backend'],[
        ('call','Admin','WebAPI','Bật Auto / Run AI Step'),('call','WebAPI','AITrader','set_enabled / step'),
        ('loop','loop [chu kỳ nền, khoảng 15 giây]'),('call','AITrader','Backend','Đọc giá, vị thế và số dư'),
        ('alt','alt [dữ liệu trực tiếp lỗi / quá hạn]'),('note','Dừng chu kỳ; không coi lỗi đọc vị thế là danh mục rỗng.'),('else','[snapshot hợp lệ]'),
        ('call','AITrader','RiskManager','Kiểm tra DD; bảo vệ vị thế'),('opt','opt [chạm DD Cutoff]'),
        ('call','AITrader','Backend','Yêu cầu đóng; tạm dừng mở mới'),('end',),
        ('opt','opt [Auto bật hoặc Run AI Step; không chạm DD]'),
        ('note','Thực hiện tương tác mở mới ở Hình 3.11b. Khi tắt Auto vẫn giám sát và bảo vệ vị thế.'),
        ('end',),('end',),('end',),('ret','AITrader','WebAPI','Trạng thái và nhật ký quyết định')])
    sequence('10b_seq_execution','MỞ MỚI SAU KHI KIỂM TRA RỦI RO', ['Admin','WebAPI','AITrader','RiskManager','Backend'],[
        ('note','Tiền điều kiện: yêu cầu Admin hoặc Auto đã bật; snapshot hợp lệ; không chạm DD Cutoff.'),
        ('call','AITrader','AITrader','Dự báo không phát IPC; kiểm tra nguồn / tuổi nến'),
        ('call','AITrader','RiskManager','can_open_trade(...)'),('alt','alt [không được phép]'),('note','Ghi SKIPPED; IPC thu hồi hướng cũ khi bị chặn.'),
        ('else','[được phép]'),('alt','alt [MT5_IPC]'),('call','AITrader','Backend','submit_signal(signal, confidence)'),
        ('ret','Backend','AITrader','SIGNAL_DISPATCHED; fill_confirmed=False'),('else','[Paper hoặc MT5_GATEWAY]'),
        ('call','AITrader','Backend','open_position(...)'),('ret','Backend','AITrader','Vị thế / xác nhận thực thi hoặc lỗi'),('end',),
        ('end',),('ret','AITrader','WebAPI','Trạng thái và nhật ký quyết định'),
        ('note','Lệnh tay dùng place_manual_order và cùng kiểm tra rủi ro; IPC không hỗ trợ lệnh tay trực tiếp.')])

    schema=erd()
    classes('11a_class_ai','BIỂU ĐỒ LỚP — XỬ LÝ DỮ LIỆU VÀ AI',[
        ('FeatureEngine',.2,8.2,['+ FEATURE_COLUMNS'],['+ add_features(df)','+ compute_supertrend(df)','+ get_feature_matrix(df)'],False),
        ('ModelTrainer',5.6,8.2,['+ time_steps: int','+ horizon: int'],['+ prepare_chronological_splits(df)','+ train(df)'],False),
        ('TradingGRU',11,8.2,[],['+ build_model(input_shape)'],False),
        ('PatternMatcher',.2,3.2,['+ window_size: int'],['+ find_similar_patterns(...)'],False),
        ('AIEngine',5.6,3.2,['+ model, scaler','+ pattern_matcher'],['+ load_model(...)','+ predict(dispatch_ipc)','+ predict_series(df_h4)'],False),
        ('SklearnSequenceModel',11,3.2,['+ estimator'],['+ summarize_sequences(X)','+ fit(X, y)','+ predict_proba(X)'],False),
    ], [('ModelTrainer','FeatureEngine','dependency','dùng','horizontal'),('ModelTrainer','TradingGRU','dependency','tạo mạng','horizontal'),
        ('ModelTrainer','SklearnSequenceModel','dependency','huấn luyện','vertical'),('AIEngine','FeatureEngine','dependency','đặc trưng','vertical'),
        ('AIEngine','PatternMatcher','call','pattern_matcher: 0..1','horizontal'),('AIEngine','SklearnSequenceModel','call','model CPU: 0..1','horizontal')],
        'Chỉ thể hiện lớp và thành viên chính. TradingGRU là lớp tạo Keras Model; không phải lớp mà AIEngine kế thừa.')
    classes('11b_class_execution','BIỂU ĐỒ LỚP — ĐIỀU PHỐI VÀ THỰC THI',[
        ('RiskManager',.2,8.3,['+ config: RiskConfig'],['+ can_open_trade(...)','+ check_drawdown_breach(...)'],False),
        ('AITrader',5.6,8.3,['+ risk_config','+ risk_manager'],['+ step(...)','+ place_manual_order(...)','+ close_all(...)'],False),
        ('BaseExecutionBackend',11,8.3,[],['+ open_position(...)','+ close_position(...)','+ get_open_positions()'],True),
        ('PaperExecutionBackend',.2,4.5,['+ db: Database'],['+ open_position(...)','+ evaluate_tp_sl(...)'],False),
        ('MT5GatewayExecutionBackend',5.6,4.5,['+ manager','+ target_gateway_id'],['+ get_quote()','+ open_position(...)'],False),
        ('MT5IPCExecutionBackend',11,4.5,[],['+ submit_signal(...)','+ close_all(...)'],False),
        ('Database',.2,.7,['+ db_path'],['+ connect()','+ insert_signal_log(...)'],False),
        ('MT5GatewayManager',5.6,.7,['+ db','- _clients'],['+ get_client(gw_id)','+ execute_market_order(...)'],False),
        ('CGridManager',11,.7,['- m_cycles[]','- m_cycleCount'],['+ CalculateNextLot(...)','+ CalculateBreakevenPrice(...)'],False),
    ], [('AITrader','RiskManager','call','1','horizontal'),('AITrader','BaseExecutionBackend','call','backend','horizontal'),
        ('PaperExecutionBackend','BaseExecutionBackend','inherit','','vertical'),('MT5GatewayExecutionBackend','BaseExecutionBackend','inherit','','vertical'),
        ('MT5IPCExecutionBackend','MT5GatewayExecutionBackend','inherit','','horizontal'),
        ('PaperExecutionBackend','Database','call','db: 1','vertical'),('MT5GatewayExecutionBackend','MT5GatewayManager','call','manager: 1','vertical')],
        'Tam giác rỗng: kế thừa. Mũi tên thường: tham chiếu đối tượng. CGridManager chạy trong EA MQL5; Python không gọi trực tiếp các phương thức MQL5.')
    strategy_specs=[('QuantBacktester',.2,.8,['+ config: BacktestConfig'],['+ run(...)','+ run_comparison(...)'],False),
                    ('BaseStrategy',.2,6.1,['+ name','+ flip_on_opposite'],['+ prepare(...)','+ get_entry_signal(row)'],True)]
    edges=[('QuantBacktester','BaseStrategy','call','strategy dùng khi run','vertical')]
    for i,name in enumerate(['SuperTrendStrategy','SuperTrendAIStrategy','EMABaselineStrategy','AISignalStrategy','AIHybridGridStrategy']):
        strategy_specs.append((name,9,9.5-i*2.1,[],['+ get_entry_signal(row)'],False))
        edges.append((name,'BaseStrategy','inherit','','horizontal'))
    classes('11c_class_strategies','BIỂU ĐỒ LỚP — CÁC CHIẾN LƯỢC BACKTEST',strategy_specs,edges,
        'Ba lớp có AI còn kế thừa _AISignalMixin để chiếu H4; quan hệ này được lược bớt trong hình. Không phải mọi chiến lược đều gọi AIEngine.')
    (OUT/'verification.json').write_text(json.dumps({'classes_checked':sorted(CLASSES),'schema':schema,
        'png_count':len(list(OUT.glob('*.png')))},indent=2,ensure_ascii=False),encoding='utf-8')
    print('Verified UML assets:',len(list(OUT.glob('*.png'))))


if __name__=='__main__':
    main()
