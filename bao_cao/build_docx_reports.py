# -*- coding: utf-8 -*-
"""
Script: Generate Formal Word Reports (.docx) for Thesis Chapters 1 & 2
PTIT Graduation Thesis Standard Format
Author: Nguyễn Mạnh Cường - B22DCCN099
"""

import os
import re
import tempfile
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn


def append_field(paragraph, instruction):
    begin = OxmlElement('w:fldChar')
    begin.set(qn('w:fldCharType'), 'begin')
    paragraph.add_run()._r.append(begin)
    code = OxmlElement('w:instrText')
    code.set(qn('xml:space'), 'preserve')
    code.text = ' ' + instruction + ' '
    paragraph.add_run()._r.append(code)
    separate = OxmlElement('w:fldChar')
    separate.set(qn('w:fldCharType'), 'separate')
    paragraph.add_run()._r.append(separate)
    end = OxmlElement('w:fldChar')
    end.set(qn('w:fldCharType'), 'end')
    paragraph.add_run()._r.append(end)


def finalize_report_layout(doc):
    """Fit table columns deliberately and keep short rows intact across pages."""
    for table in doc.tables:
        header = [cell.text for cell in table.rows[0].cells]
        count = len(header)
        widths = None
        if count == 5 and 'Tên đặc trưng' in header:
            widths = [.45, 1.40, .95, 2.15, 1.35]
        elif count == 3 and header[0] == 'Nhóm':
            widths = [1.3, 4.25, .75]
        elif count == 3 and 'Từ viết tắt' in header:
            widths = [.45, 1.2, 4.65]
        elif count == 2:
            widths = [1.35, 4.95] if header[0] == 'Trường thông tin' else [2.2, 4.1]
        elif count == 7:
            widths = [1.75, .65, .70, .70, .70, .90, .95]
        elif count == 6:
            widths = [1.8, .65, 1.1, .9, .95, .9]
        elif count == 5 and 'Tên bảng' in header:
            widths = [.3, 1.15, 1.1, 1.35, 2.4]
        elif count == 3:
            widths = [1.35, 2.45, 2.5]
        elif count == 4:
            widths = [1.35, 1.6, 1.6, 1.75]
        if widths:
            table.autofit = False
            for col, width in zip(table.columns, widths):
                col.width = Inches(width)
            for row in table.rows:
                for cell, width in zip(row.cells, widths):
                    cell.width = Inches(width)
        for row in table.rows:
            cant_split = OxmlElement('w:cantSplit')
            row._tr.get_or_add_trPr().append(cant_split)
    for p in doc.paragraphs:
        if p.style.name == 'Table Caption' and not re.match(r'^Bảng\s+\d+\.\d+\s*:', p.text):
            p.style = doc.styles['Normal']
            p.paragraph_format.keep_with_next = False
    for name in ('Heading 3', 'Heading 4', 'Heading 5'):
        doc.styles[name].font.color.rgb = RGBColor(0, 0, 0)
    for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
        border.set(qn('w:val'), 'nil')


def clean_xml_string(s):
    """Loại bỏ ký tự điều khiển XML không hợp lệ"""
    if not isinstance(s, str):
        return str(s)
    return "".join(c for c in s if ord(c) >= 32 or c in ("\t", "\n", "\r"))


def set_cell_background(cell, fill_hex):
    """Tô màu nền cho cell trong bảng"""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Đặt lề trong của cell (dxf)"""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)


def apply_ptit_page_setup(doc, footer_label="Nguyễn Mạnh Cường (B22DCCN099) — Khóa luận tốt nghiệp Đại học"):
    """Thiết lập kích thước trang và căn lề chuẩn PTIT (Top: 2cm, Bottom: 2cm, Left: 3cm, Right: 2cm)"""
    for section in doc.sections:
        section.page_width = Inches(8.27)    # A4 Width: 21.0 cm
        section.page_height = Inches(11.69)  # A4 Height: 29.7 cm
        section.top_margin = Inches(0.79)    # 2.0 cm
        section.bottom_margin = Inches(0.79) # 2.0 cm
        section.left_margin = Inches(1.18)   # 3.0 cm
        section.right_margin = Inches(0.79)  # 2.0 cm

        header = section.header
        hp = header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run("HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG — KHOA CNTT 1")
        hrun.font.name = "Times New Roman"
        hrun.font.size = Pt(8.5)
        hrun.font.italic = True
        hrun.font.color.rgb = RGBColor(120, 120, 120)

        footer = section.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        frun = fp.add_run(footer_label)
        frun.font.name = "Times New Roman"
        frun.font.size = Pt(8.5)
        frun.font.italic = True
        frun.font.color.rgb = RGBColor(120, 120, 120)
        fp.add_run('  |  ')
        append_field(fp, 'PAGE')


def add_cover_box(doc, chapter_title, report_heading="BÁO CÁO ĐỒ ÁN TỐT NGHIỆP ĐẠI HỌC"):
    """Tạo khung bìa báo cáo chuẩn PTIT"""
    p_inst = doc.add_paragraph()
    p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_inst = p_inst.add_run("HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG\nKHOA CÔNG NGHỆ THÔNG TIN 1\n")
    r_inst.font.name = "Times New Roman"
    r_inst.font.size = Pt(12)
    r_inst.font.bold = True
    r_inst.font.color.rgb = RGBColor(180, 0, 0)
    p_inst.paragraph_format.space_after = Pt(4)
    p_inst.paragraph_format.space_before = Pt(0)

    p_div = doc.add_paragraph()
    p_div.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_div = p_div.add_run("-------------------***-------------------")
    r_div.font.name = "Times New Roman"
    r_div.font.size = Pt(10)
    r_div.font.color.rgb = RGBColor(150, 150, 150)
    p_div.paragraph_format.space_after = Pt(18)

    p_rpt = doc.add_paragraph()
    p_rpt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_rpt = p_rpt.add_run(report_heading)
    r_rpt.font.name = "Times New Roman"
    r_rpt.font.size = Pt(15)
    r_rpt.font.bold = True
    r_rpt.font.color.rgb = RGBColor(0, 32, 96)
    p_rpt.paragraph_format.space_after = Pt(6)

    p_chap = doc.add_paragraph()
    p_chap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_chap = p_chap.add_run(chapter_title)
    r_chap.font.name = "Times New Roman"
    r_chap.font.size = Pt(13.5)
    r_chap.font.bold = True
    r_chap.font.color.rgb = RGBColor(180, 0, 0)
    p_chap.paragraph_format.space_after = Pt(14)

    table = doc.add_table(rows=5, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    data = [
        ("Tên đề tài:", "Xây dựng hệ thống hỗ trợ ra quyết định giao dịch tài chính sử dụng dữ liệu chuỗi thời gian"),
        ("Sinh viên thực hiện:", "Nguyễn Mạnh Cường"),
        ("Mã sinh viên / Lớp:", "B22DCCN099   |   Lớp: D22CNPM02"),
        ("Ngành đào tạo:", "Công nghệ thông tin (Hệ Đại học chính quy 2022 - 2027)"),
        ("Giảng viên hướng dẫn:", "ThS. Nguyễn Mai Trang"),
    ]

    col_widths = [Inches(1.8), Inches(4.5)]
    for row_idx, (label, val) in enumerate(data):
        row = table.rows[row_idx]
        c0 = row.cells[0]
        c1 = row.cells[1]
        c0.width = col_widths[0]
        c1.width = col_widths[1]

        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(2)
        p0.paragraph_format.space_before = Pt(2)
        r0 = p0.add_run(label)
        r0.font.name = "Times New Roman"
        r0.font.size = Pt(11)
        r0.font.bold = True

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(2)
        p1.paragraph_format.space_before = Pt(2)
        r1 = p1.add_run(val)
        r1.font.name = "Times New Roman"
        r1.font.size = Pt(11)
        if row_idx == 0:
            r1.font.bold = True
            r1.font.color.rgb = RGBColor(0, 32, 96)

        set_cell_background(c0, "F8F9FA")
        set_cell_margins(c0, top=60, bottom=60, left=100, right=100)
        set_cell_margins(c1, top=60, bottom=60, left=100, right=100)

    p_loc = doc.add_paragraph()
    p_loc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_loc.paragraph_format.space_before = Pt(14)
    p_loc.paragraph_format.space_after = Pt(20)
    r_loc = p_loc.add_run("Hà Nội — Năm học 2026")
    r_loc.font.name = "Times New Roman"
    r_loc.font.size = Pt(10.5)
    r_loc.font.italic = True
    r_loc.font.color.rgb = RGBColor(100, 100, 100)

    doc.add_page_break()


def add_abbreviations_table(doc):
    """Thêm danh mục các ký hiệu và chữ viết tắt chuẩn PTIT"""
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(6)
    p_title.paragraph_format.space_after = Pt(10)
    r_title = p_title.add_run("DANH MỤC CÁC KÝ HIỆU VÀ TỪ VIẾT TẮT")
    r_title.font.name = "Times New Roman"
    r_title.font.size = Pt(13)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(0, 32, 96)

    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    headers = ["STT", "Từ viết tắt", "Diễn giải tiếng Việt / Định nghĩa chuyên môn"]
    widths = [Inches(0.6), Inches(1.5), Inches(4.2)]

    hdr_cells = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].width = widths[i]
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.space_before = Pt(3)
        r = p.add_run(h)
        r.font.name = "Times New Roman"
        r.font.size = Pt(10.5)
        r.font.bold = True
        set_cell_background(hdr_cells[i], "EAECEF")
        set_cell_margins(hdr_cells[i], top=80, bottom=80, left=100, right=100)

    abbr_data = [
        ("AI", "Artificial Intelligence — Trí tuệ nhân tạo"),
        ("ATR", "Average True Range — Độ biến động thực tế trung bình"),
        ("BiGRU", "Bidirectional Gated Recurrent Unit — Mạng nơ-ron hồi quy 2 chiều"),
        ("CNN", "Convolutional Neural Network — Mạng nơ-ron tích chập 1 chiều (1D-CNN)"),
        ("DCA", "Dollar-Cost Averaging — Chiến lược quản lý vốn trung bình giá"),
        ("DXY", "US Dollar Index — Chỉ số sức mạnh đồng Đô la Mỹ"),
        ("EA", "Expert Advisor — Robot phần mềm giao dịch tự động trên MetaTrader"),
        ("EMA", "Exponential Moving Average — Đường trung bình động hàm mũ"),
        ("FinBERT", "Financial Bidirectional Encoder Representations from Transformers"),
        ("IPC", "Inter-Process Communication — Cơ chế giao tiếp liên tiến trình"),
        ("KNN", "K-Nearest Neighbors — Thuật toán K láng giềng gần nhất"),
        ("MACD", "Moving Average Convergence Divergence — Chỉ báo hội tụ phân kỳ"),
        ("MDD", "Maximum Drawdown — Mức sụt giảm tài khoản tối đa"),
        ("MQL5", "MetaQuotes Language 5 — Ngôn ngữ lập trình hướng đối tượng trên MT5"),
        ("MT5", "MetaTrader 5 — Nền tảng giao dịch tài chính đa tài sản quốc tế"),
        ("MHA", "Multi-Head Attention — Cơ chế chú ý đa đầu"),
        ("NLP", "Natural Language Processing — Xử lý ngôn ngữ tự nhiên"),
        ("NFP", "Non-Farm Payrolls — Báo cáo việc làm phi nông nghiệp Mỹ"),
        ("OHLCV", "Open, High, Low, Close, Volume — Dữ liệu giá nến và khối lượng"),
        ("ROC", "Rate of Change — Chỉ báo tốc độ thay đổi giá"),
        ("RSI", "Relative Strength Index — Chỉ số sức mạnh tương đối"),
        ("VADER", "Valence Aware Dictionary and sEntiment Reasoner"),
        ("XAU/USD", "Tỷ giá Vàng giao ngay (Gold Spot) tính bằng Đô la Mỹ (USD)")
    ]

    for idx, (abbr, desc) in enumerate(abbr_data, 1):
        row = table.add_row()
        cells = row.cells
        cells[0].width = widths[0]
        cells[1].width = widths[1]
        cells[2].width = widths[2]

        cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        r0 = cells[0].paragraphs[0].add_run(str(idx))
        r0.font.name = "Times New Roman"
        r0.font.size = Pt(10)

        r1 = cells[1].paragraphs[0].add_run(abbr)
        r1.font.name = "Times New Roman"
        r1.font.size = Pt(10)
        r1.font.bold = True

        r2 = cells[2].paragraphs[0].add_run(desc)
        r2.font.name = "Times New Roman"
        r2.font.size = Pt(10)

        bg = "FFFFFF" if idx % 2 == 1 else "F8F9FA"
        for c in cells:
            set_cell_background(c, bg)
            set_cell_margins(c, top=40, bottom=40, left=80, right=80)

    doc.add_page_break()


def format_cell_paragraph(p, text, font_size_pt=10, is_first_col=False):
    """Định dạng văn bản trong ô bảng: hỗ trợ bold, italic, code, xuống dòng <br> và inline math $...$"""
    text = text.replace("<br/>", "\n").replace("<br />", "\n").replace("<br>", "\n").replace("&nbsp;", " ")
    parts = re.split(r'(\*\*.*?\*\*|\*.*?\*|`.*?`|\$[^\$]+\$)', text)
    for part in parts:
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            r = p.add_run(clean_xml_string(part[2:-2]))
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_size_pt)
            r.font.bold = True
            if is_first_col:
                r.font.color.rgb = RGBColor(0, 32, 96)
        elif part.startswith('*') and part.endswith('*'):
            r = p.add_run(clean_xml_string(part[1:-1]))
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_size_pt)
            r.font.italic = True
        elif part.startswith('`') and part.endswith('`'):
            r = p.add_run(clean_xml_string(part[1:-1]))
            r.font.name = "Consolas"
            r.font.size = Pt(font_size_pt)
            r.font.color.rgb = RGBColor(160, 32, 64)
        elif part.startswith('$') and part.endswith('$'):
            math_content = part[1:-1]
            runs = parse_formula_to_runs(math_content)
            for m_text, is_sub, is_sup, is_italic, is_bold in runs:
                r = p.add_run(clean_xml_string(m_text))
                r.font.name = "Cambria Math"
                r.font.size = Pt(font_size_pt)
                if is_sub:
                    r.font.subscript = True
                if is_sup:
                    r.font.superscript = True
                if is_italic:
                    r.font.italic = True
                if is_bold:
                    r.font.bold = True
        else:
            r = p.add_run(clean_xml_string(part))
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_size_pt)


def format_body_paragraph(p, text, is_intro=False):
    """Định dạng đoạn văn chuẩn PTIT: Font Times 13pt, Giãn dòng 1.3, Thụt đầu dòng 1.0cm"""
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.first_line_indent = Inches(0.39)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    parts = re.split(r'(\*\*.*?\*\*|\*.*?\*|`.*?`|\$[^\$]+\$)', text)
    for part in parts:
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            run = p.add_run(clean_xml_string(part[2:-2]))
            run.font.name = "Times New Roman"
            run.font.size = Pt(13)
            run.font.bold = True
        elif part.startswith('*') and part.endswith('*'):
            run = p.add_run(clean_xml_string(part[1:-1]))
            run.font.name = "Times New Roman"
            run.font.size = Pt(13)
            run.font.italic = True
        elif part.startswith('`') and part.endswith('`'):
            run = p.add_run(clean_xml_string(part[1:-1]))
            run.font.name = 'Times New Roman'
            run.font.size = Pt(12)
        elif part.startswith('$') and part.endswith('$'):
            math_content = part[1:-1]
            runs = parse_formula_to_runs(math_content)
            for m_text, is_sub, is_sup, is_italic, is_bold in runs:
                run = p.add_run(clean_xml_string(m_text))
                run.font.name = "Cambria Math"
                run.font.size = Pt(12)
                if is_sub:
                    run.font.subscript = True
                if is_sup:
                    run.font.superscript = True
                if is_italic:
                    run.font.italic = True
                if is_bold:
                    run.font.bold = True
        else:
            run = p.add_run(clean_xml_string(part))
            run.font.name = "Times New Roman"
            run.font.size = Pt(13)
            if is_intro:
                run.font.italic = True


def format_heading(doc, text, level):
    """Định dạng các cấp tiêu đề chuẩn PTIT"""
    p = doc.add_paragraph(style=f'Heading {min(level, 5)}')
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(12 if level <= 2 else 8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.first_line_indent = Inches(0)

    clean_text = clean_xml_string(text)
    if level == 1:
        p.paragraph_format.space_before = Pt(16)
        p.paragraph_format.space_after = Pt(8)
        run = p.add_run(clean_text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(15)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0, 32, 96)
    elif level == 2:
        run = p.add_run(clean_text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(13.5)
        run.font.bold = True
        run.font.color.rgb = RGBColor(0, 0, 0)
    elif level == 3:
        run = p.add_run(clean_text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(13)
        run.font.bold = True
        run.font.italic = True
    elif level >= 4:
        run = p.add_run(clean_text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(13)
        run.font.italic = True
    return p


MATH_KEYWORDS = {
    'ReLU', 'Attention', 'softmax', 'LayerNorm', 'MultiHead', 'Sim', 'Sentiment',
    'Spacing', 'BaseSpacing', 'BaseLot', 'MaxLotLimit', 'BreakEven', 'Hedge',
    'Precision', 'Recall', 'Macro', 'Sharpe', 'Ratio', 'Drawdown', 'MDD', 'Equity',
    'High', 'Low', 'Close', 'OpenPrice', 'BUY', 'SELL', 'HOLD', 'XAU', 'USD',
    'Final', 'Attn', 'total', 'current', 'baseline', 'downside', 'tanh', 'max', 'min', 'log', 'exp',
    'Average', 'Gain', 'Loss', 'Score', 'SafeHaven', 'Netting', 'Hedging', 'TR', 'ATR', 'F1'
}


def clean_nested_frac(s):
    """Xử lý triệt để \\frac{A}{B} kể cả khi có ngoặc nhọn lồng nhau"""
    while r'\frac' in s:
        idx = s.find(r'\frac')
        start_num = s.find('{', idx)
        if start_num == -1:
            break
        depth = 0
        end_num = -1
        for i in range(start_num, len(s)):
            if s[i] == '{':
                depth += 1
            elif s[i] == '}':
                depth -= 1
                if depth == 0:
                    end_num = i
                    break
        if end_num == -1:
            break
            
        start_den = s.find('{', end_num)
        if start_den == -1:
            break
        depth = 0
        end_den = -1
        for i in range(start_den, len(s)):
            if s[i] == '{':
                depth += 1
            elif s[i] == '}':
                depth -= 1
                if depth == 0:
                    end_den = i
                    break
        if end_den == -1:
            break
            
        num = s[start_num+1:end_num].strip()
        den = s[start_den+1:end_den].strip()
        s = s[:idx] + f"({num}) / ({den})" + s[end_den+1:]
    return s


def clean_nested_sqrt(s):
    """Xử lý triệt để \\sqrt{A} kể cả khi có ngoặc nhọn lồng nhau"""
    while r'\sqrt' in s:
        idx = s.find(r'\sqrt')
        start = s.find('{', idx)
        if start == -1:
            break
        depth = 0
        end = -1
        for i in range(start, len(s)):
            if s[i] == '{':
                depth += 1
            elif s[i] == '}':
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end == -1:
            break
        inner = s[start+1:end].strip()
        s = s[:idx] + f"√({inner})" + s[end+1:]
    return s


def parse_formula_to_runs(latex_str):
    """
    Phân tích chuỗi LaTeX thành danh sách các runs định dạng chuẩn cho Microsoft Word:
    (text, is_sub, is_sup, is_italic, is_bold)
    """
    s = str(latex_str).strip()

    # 0. Loại bỏ môi trường cases, aligned và text
    s = s.replace(r'\begin{cases}', '').replace(r'\end{cases}', '')
    s = s.replace(r'\begin{aligned}', '').replace(r'\end{aligned}', '')
    s = s.replace(r'\\', '\n')

    for _ in range(5):
        s = re.sub(r'\\(?:text|mathrm|mathbf)\s*\{([^{}]+)\}', r'\1', s)

    # Xử lý phân số và căn bậc hai trước khi thay thế ký hiệu
    s = clean_nested_frac(s)
    s = clean_nested_sqrt(s)

    # 1. Thay thế các toán tử và ký hiệu toán học
    replaces = [
        (r'\left(', '('), (r'\right)', ')'),
        (r'\left[', '['), (r'\right]', ']'),
        (r'\left|', '|'), (r'\right|', '|'),
        (r'\left.', ''), (r'\right.', ''),
        (r'\,', ' '), (r'\quad', '   '), (r'\qquad', '      '),
        (r'\times', ' × '), (r'\cdot', ' · '), (r'\odot', ' ⊙ '),
        (r'\sigma', 'σ'), (r'\alpha', 'α'), (r'\beta', 'β'), (r'\gamma', 'γ'),
        (r'\Delta', 'Δ'), (r'\tau', 'τ'), (r'\mathbb{E}', 'E'), (r'\mathbb{R}', 'ℝ'),
        (r'\approx', '≈'), (r'\ge', '≥'), (r'\le', '≤'), (r'\ne', '≠'),
        (r'\sum', '∑'), (r'\max', 'max'), (r'\min', 'min'),
        (r'\tanh', 'tanh'), (r'\log', 'log'), (r'\ln', 'ln'),
        (r'\sin', 'sin'), (r'\cos', 'cos'), (r'\pi', 'π'),
        (r'\in', '∈'), (r'\pm', '±'), (r'\bar{r}', 'r̄'),
        (r'\tilde{h}', 'h̃'), (r'\tilde', '~'),
        (r'\hat{y}', 'ŷ'), (r'\hat', '^'),
        (r'\overrightarrow{h}', 'h⃗'), (r'\overleftarrow{h}', 'h⃖'), (r'\vec{h}', 'h⃗'),
        (r'\bar{p}', 'p̄'), (r'\bar{P}', 'P̄'), (r'\bar{Q}', 'Q̄'), (r'\bar{q}', 'q̄'),
        (r'\mathcal{L}', 'L'), (r'\|', '‖'), (r'\%', '%'),
    ]
    for p, r in replaces:
        s = s.replace(p, r)

    # Dọn dẹp lệnh LaTeX còn sót lại
    s = re.sub(r'\\[a-zA-Z]+', '', s)

    # 2. Tokenize với Subscript và Superscript
    token_pattern = re.compile(
        r'(?P<sub>_\{[^{}]+\}|_[a-zA-Z0-9]+)|'
        r'(?P<sup>\^\{[^{}]+\}|\^[a-zA-Z0-9]+)|'
        r'(?P<word>[a-zA-Z]+)|'
        r'(?P<other>[^a-zA-Z_\^]+)'
    )

    runs = []
    for m in token_pattern.finditer(s):
        if m.group('sub'):
            sub_val = m.group('sub')[1:]
            if sub_val.startswith('{') and sub_val.endswith('}'):
                sub_val = sub_val[1:-1]
            runs.append((sub_val, True, False, False, False))
        elif m.group('sup'):
            sup_val = m.group('sup')[1:]
            if sup_val.startswith('{') and sup_val.endswith('}'):
                sup_val = sup_val[1:-1]
            runs.append((sup_val, False, True, False, False))
        elif m.group('word'):
            word = m.group('word')
            if word in MATH_KEYWORDS:
                runs.append((word, False, False, False, False))
            elif len(word) == 1:
                runs.append((word, False, False, True, False))
            else:
                runs.append((word, False, False, False, False))
        elif m.group('other'):
            runs.append((m.group('other'), False, False, False, False))

    return runs


def clean_latex_formula(s):
    """Hàm tương thích ngược"""
    runs = parse_formula_to_runs(s)
    return "".join(r[0] for r in runs)


def add_math_formula(doc, formula_text, eq_number=None):
    """
    Thêm công thức toán học chuẩn quy cách đồ án tốt nghiệp PTIT:
    Sử dụng cơ chế Tab Stop (Center Tab ở 3.15 in, Right Tab ở 6.30 in)
    - Loại bỏ hoàn toàn Table để công thức tận dụng trọn vẹn bề ngang trang (6.30 inch)
    - Công thức KHÔNG BAO GIỜ bị ép co hẹp hay rớt dòng vụn vặt
    - Số công thức căn đều sát lề phải chuẩn IEEE/PTIT
    """
    if not formula_text or not formula_text.strip():
        return

    lines = [l.strip() for l in formula_text.split('\n') if l.strip()]
    if not lines:
        return

    for idx, line in enumerate(lines):
        p = doc.add_paragraph()
        p.paragraph_format.keep_together = True
        p.paragraph_format.keep_with_next = idx < len(lines) - 1
        line = line.replace('&', '')
        p.paragraph_format.first_line_indent = Inches(0)
        p.paragraph_format.space_before = Pt(3 if idx > 0 else 6)
        p.paragraph_format.space_after = Pt(3 if idx < len(lines) - 1 else 6)

        tab_stops = p.paragraph_format.tab_stops
        tab_stops.add_tab_stop(Inches(3.15), WD_TAB_ALIGNMENT.CENTER)
        tab_stops.add_tab_stop(Inches(6.30), WD_TAB_ALIGNMENT.RIGHT)

        p.add_run('\t')
        runs = parse_formula_to_runs(line)
        for text, is_sub, is_sup, is_italic, is_bold in runs:
            r = p.add_run(clean_xml_string(text))
            r.font.name = "Cambria Math"
            r.font.size = Pt(12)
            if is_sub:
                r.font.subscript = True
            if is_sup:
                r.font.superscript = True
            if is_italic:
                r.font.italic = True
            if is_bold:
                r.font.bold = True

        # Đánh số công thức ở dòng đầu tiên (hoặc dòng duy nhất)
        if eq_number and idx == 0:
            p.add_run('\t')
            r_num = p.add_run(eq_number)
            r_num.font.name = "Times New Roman"
            r_num.font.size = Pt(12)


def add_image_figure(doc, img_path, caption, width_inch=5.5):
    """Chèn hình ảnh kèm chú thích chuẩn PTIT"""
    if os.path.exists(img_path):
        if os.path.basename(img_path).startswith('review_') or 'uml_verified' in img_path:
            width_inch = 6.2
        from PIL import Image
        with Image.open(img_path) as image:
            width_inch = min(width_inch, 7.8 * image.width / image.height)
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(6)
        p_img.paragraph_format.space_after = Pt(2)
        p_img.paragraph_format.first_line_indent = Inches(0)
        p_img.paragraph_format.keep_with_next = True
        p_img.add_run().add_picture(img_path, width=Inches(width_inch))

        p_cap = doc.add_paragraph()
        if 'Figure Caption' not in doc.styles:
            doc.styles.add_style('Figure Caption', 1)
        p_cap.style = doc.styles['Figure Caption']
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_before = Pt(2)
        p_cap.paragraph_format.space_after = Pt(8)
        p_cap.paragraph_format.first_line_indent = Inches(0)
        rcap = p_cap.add_run(clean_xml_string(caption))
        rcap.font.name = "Times New Roman"
        rcap.font.size = Pt(11)
        rcap.font.bold = True
        rcap.font.italic = True


def parse_and_write_markdown(doc, md_file_path, chapter_num=1):
    """Phân tích Markdown và chuyển thành tài liệu Word chuẩn tắc"""
    with open(md_file_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    in_code_block = False
    in_math_block = False
    math_buffer = []
    table_buffer = []
    formula_count = 0

    def flush_math():
        nonlocal math_buffer, formula_count
        if math_buffer:
            combined = "\n".join(math_buffer)
            formula_count += 1
            eq_num = f"({chapter_num}.{formula_count})"
            add_math_formula(doc, combined, eq_number=eq_num)
            math_buffer = []

    def flush_table():
        nonlocal table_buffer
        if not table_buffer:
            return
        rows_data = []
        for r_line in table_buffer:
            if re.match(r'^\|[\s\:\-]+(?:\|[\s\:\-]+)+\|$', r_line):
                continue
            cells = [c.strip() for c in r_line.strip('|').split('|')]
            if cells:
                rows_data.append(cells)
        table_buffer = []
        if not rows_data:
            return

        num_rows = len(rows_data)
        num_cols = max(len(r) for r in rows_data)
        tbl = doc.add_table(rows=num_rows, cols=num_cols)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = True

        for r_idx, row in enumerate(rows_data):
            if r_idx == 0:
                repeat = OxmlElement('w:tblHeader')
                tbl.rows[r_idx]._tr.get_or_add_trPr().append(repeat)
            for c_idx, val in enumerate(row):
                if c_idx >= num_cols:
                    break
                cell = tbl.rows[r_idx].cells[c_idx]
                set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
                p = cell.paragraphs[0]
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.first_line_indent = Inches(0)
                if r_idx == 0:
                    set_cell_background(cell, "F0F4F8")
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    val_clean = val.replace('**', '')
                    run = p.add_run(clean_xml_string(val_clean))
                    run.font.name = "Times New Roman"
                    run.font.size = Pt(10.5)
                    run.font.bold = True
                    run.font.color.rgb = RGBColor(0, 32, 96)
                else:
                    if r_idx % 2 == 1:
                        set_cell_background(cell, "FFFFFF")
                    else:
                        set_cell_background(cell, "FBFBFB")
                    if c_idx == 0 or (c_idx == len(row) - 1 and val.startswith('[')):
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    else:
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    format_cell_paragraph(p, val, font_size_pt=10, is_first_col=(c_idx <= 1))

        p_after = doc.add_paragraph()
        p_after.paragraph_format.space_before = Pt(0)
        p_after.paragraph_format.space_after = Pt(4)
        p_after.paragraph_format.first_line_indent = Inches(0)

    for line in lines:
        raw = line.strip()
        if not raw:
            flush_math()
            flush_table()
            continue

        if raw == '---':
            flush_math()
            flush_table()
            continue

        if raw.startswith('|') and raw.endswith('|'):
            flush_math()
            table_buffer.append(raw)
            continue
        else:
            flush_table()

        if in_code_block:
            if raw.startswith('```'):
                in_code_block = False
            else:
                p_code = doc.add_paragraph()
                p_code.alignment = WD_ALIGN_PARAGRAPH.LEFT
                p_code.paragraph_format.space_before = Pt(0)
                p_code.paragraph_format.space_after = Pt(0)
                p_code.paragraph_format.first_line_indent = Inches(0.2)
                run_c = p_code.add_run(clean_xml_string(line.rstrip()))
                run_c.font.name = "Consolas"
                run_c.font.size = Pt(8.5)
                run_c.font.color.rgb = RGBColor(60, 60, 60)
            continue

        if raw.startswith('```'):
            flush_math()
            in_code_block = True
            continue

        # Handling math formulas
        if raw == '$$':
            if in_math_block:
                in_math_block = False
                flush_math()
            else:
                flush_math()
                in_math_block = True
            continue

        if in_math_block:
            if raw.endswith('$$'):
                content = raw[:-2].strip()
                if content:
                    math_buffer.append(content)
                in_math_block = False
                flush_math()
            else:
                math_buffer.append(raw)
            continue

        if raw.startswith('$$'):
            if raw.endswith('$$') and len(raw) > 4:
                math_buffer.append(raw[2:-2].strip())
                continue
            else:
                flush_math()
                in_math_block = True
                content = raw[2:].strip()
                if content:
                    math_buffer.append(content)
                continue

        flush_math()

        if raw.startswith('![') and ']' in raw and '(' in raw and raw.endswith(')'):
            m = re.match(r'!\[(.*?)\]\((.*?)\)', raw)
            if m:
                caption = m.group(1).strip()
                img_path = m.group(2).strip()
                if not os.path.isabs(img_path):
                    img_path = os.path.normpath(os.path.join(os.path.dirname(md_file_path), img_path))
                add_image_figure(doc, img_path, caption, width_inch=5.2)
        elif raw.startswith('# '):
            format_heading(doc, raw[2:].strip(), 1)
        elif raw.startswith('## '):
            format_heading(doc, raw[3:].strip(), 2)
        elif raw.startswith('### '):
            format_heading(doc, raw[4:].strip(), 3)
        elif raw.startswith('#### '):
            format_heading(doc, raw[5:].strip(), 4)
        elif raw.startswith('##### '):
            format_heading(doc, raw[6:].strip(), 5)
        elif raw.startswith('*') and raw.endswith('*') and not raw.startswith('**'):
            p = doc.add_paragraph()
            format_body_paragraph(p, raw[1:-1].strip(), is_intro=True)
        elif raw.startswith('> '):
            txt_q = clean_xml_string(raw[2:].strip())
            if txt_q.startswith('[CHÈN HÌNH'):
                tbl_ph = doc.add_table(rows=1, cols=1)
                tbl_ph.alignment = WD_TABLE_ALIGNMENT.CENTER
                cell_ph = tbl_ph.cell(0, 0)
                set_cell_background(cell_ph, "FFF8E1")
                set_cell_margins(cell_ph, top=160, bottom=160, left=200, right=200)
                tcPr = cell_ph._tc.get_or_add_tcPr()
                tcBorders = parse_xml(
                    f'<w:tcBorders {nsdecls("w")}>'
                    f'<w:top w:val="dashed" w:sz="6" w:space="0" w:color="D97706"/>'
                    f'<w:left w:val="dashed" w:sz="6" w:space="0" w:color="D97706"/>'
                    f'<w:bottom w:val="dashed" w:sz="6" w:space="0" w:color="D97706"/>'
                    f'<w:right w:val="dashed" w:sz="6" w:space="0" w:color="D97706"/>'
                    f'</w:tcBorders>'
                )
                tcPr.append(tcBorders)
                p_ph = cell_ph.paragraphs[0]
                p_ph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r_ph = p_ph.add_run(txt_q)
                r_ph.font.name = "Times New Roman"
                r_ph.font.size = Pt(11.5)
                r_ph.font.bold = True
                r_ph.font.italic = True
                r_ph.font.color.rgb = RGBColor(146, 64, 14)
                p_sp = doc.add_paragraph()
                p_sp.paragraph_format.space_before = Pt(0)
                p_sp.paragraph_format.space_after = Pt(4)
            else:
                p = doc.add_paragraph()
                p.paragraph_format.first_line_indent = Inches(0.2)
                run = p.add_run(txt_q)
                run.font.name = "Times New Roman"
                run.font.size = Pt(12)
                run.font.italic = True
                run.font.color.rgb = RGBColor(40, 40, 40)
        elif raw.startswith('- ') or raw.startswith('* '):
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.3
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.left_indent = Inches(0.35)
            p.paragraph_format.first_line_indent = Inches(-0.15)
            format_body_paragraph(p, "–  " + raw[2:].strip())
        elif re.match(r'^\d+\.\s', raw):
            p = doc.add_paragraph()
            p.paragraph_format.line_spacing = 1.3
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.first_line_indent = Inches(0.2)
            format_body_paragraph(p, raw)
        else:
            p = doc.add_paragraph()
            format_body_paragraph(p, raw)

    flush_math()
    flush_table()


def safe_save(doc, target_path):
    """Lưu file Word an toàn, nếu file đang mở thì lưu file thay thế"""
    fd, temp_path = tempfile.mkstemp(prefix='report-', suffix='.docx', dir=os.path.dirname(target_path))
    os.close(fd)
    try:
        doc.save(temp_path)
        try:
            os.replace(temp_path, target_path)
        except PermissionError:
            target_path = target_path.replace('.docx', '_moinhat.docx')
            os.replace(temp_path, target_path)
        print(f"[OK] Da tao thanh cong file: {target_path}")
        return target_path
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


BASE_BAO_CAO = os.path.dirname(os.path.abspath(__file__))


def add_front_matter(doc):
    """Thêm Lời cam đoan, Lời cảm ơn và Hướng dẫn cập nhật Mục lục tự động"""
    # Lời cam đoan
    format_heading(doc, "LỜI CAM ĐOAN", 1)
    p1 = doc.add_paragraph()
    format_body_paragraph(
        p1,
        "Em xin cam đoan toàn bộ nội dung trong báo cáo Khóa luận tốt nghiệp với đề tài "
        "\"Xây dựng hệ thống hỗ trợ ra quyết định giao dịch tài chính sử dụng dữ liệu chuỗi thời gian\" "
        "là kết quả nghiên cứu, thiết kế và triển khai trung thực dưới sự hướng dẫn của Giảng viên hướng dẫn. "
        "Các kết quả tái lập được ghi nhận từ dữ liệu, cấu hình và bộ kiểm thử nêu trong báo cáo; "
        "ảnh và số liệu vận hành trước chỉnh sửa được nhận diện riêng là hồ sơ lịch sử. "
        "Các tài liệu tham khảo được dẫn nguồn, không sao chép bất hợp pháp từ các công trình khác."
    )
    p_sig = doc.add_paragraph()
    p_sig.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r_sig = p_sig.add_run("\nHà Nội, tháng 12 năm 2026\nSinh viên thực hiện\n\n\n\nNguyễn Mạnh Cường")
    r_sig.font.name = "Times New Roman"
    r_sig.font.size = Pt(12.5)
    r_sig.font.italic = True

    doc.add_page_break()

    # Lời cảm ơn
    format_heading(doc, "LỜI CẢM ƠN", 1)
    p2 = doc.add_paragraph()
    format_body_paragraph(
        p2,
        "Em xin bày tỏ lòng biết ơn sâu sắc tới Quý Thầy, Cô Khoa Công nghệ Thông tin 1 – Học viện Công nghệ "
        "Bưu chính Viễn thông đã tận tình giảng dạy, truyền đạt kiến thức nền tảng và kỹ năng nghề nghiệp trong "
        "suốt quá trình học tập tại trường. Đặc biệt, em xin gửi lời cảm ơn chân thành tới Giảng viên hướng dẫn "
        "đã định hướng khoa học, góp ý chi tiết và tạo điều kiện thuận lợi để em hoàn thành đồ án tốt nghiệp này."
    )
    p3 = doc.add_paragraph()
    format_body_paragraph(
        p3,
        "Em cũng xin cảm ơn gia đình và bạn bè đã luôn đồng hành, động viên và hỗ trợ em trong suốt thời gian "
        "nghiên cứu và thực hiện khóa luận. Mặc dù đã nỗ lực hết mình, báo cáo khó tránh khỏi những thiếu sót nhất định; "
        "em rất mong nhận được ý kiến đóng góp quý báu của Quý Thầy, Cô để hệ thống ngày càng hoàn thiện hơn."
    )

    doc.add_page_break()

    # Mục lục tự động
    format_heading(doc, "MỤC LỤC", 1).style = doc.styles['Title']
    p_toc = doc.add_paragraph()
    append_field(p_toc, 'TOC \\o "1-3" \\h \\z')
    doc.add_page_break()
    format_heading(doc, 'DANH MỤC HÌNH VẼ', 1).style = doc.styles['Title']
    append_field(doc.add_paragraph(), 'TOC \\t "Figure Caption,1" \\h \\z')
    doc.add_page_break()
    format_heading(doc, 'DANH MỤC BẢNG BIỂU', 1).style = doc.styles['Title']
    append_field(doc.add_paragraph(), 'TOC \\t "Table Caption,1" \\h \\z')

    doc.add_page_break()


def add_references(doc):
    """Thêm trang Tài liệu tham khảo chuẩn học thuật"""
    doc.add_page_break()
    format_heading(doc, "TÀI LIỆU THAM KHẢO", 1)
    refs = [
        "[1] Marcos López de Prado, Advances in Financial Machine Learning, John Wiley & Sons, 2018.",
        "[2] Kyunghyun Cho et al., Learning Phrase Representations using RNN Encoder–Decoder for Statistical Machine Translation (GRU), EMNLP, 2014.",
        "[3] Ashish Vaswani et al., Attention Is All You Need, Advances in Neural Information Processing Systems (NeurIPS), 2017.",
        "[4] Dogu Araci, FinBERT: Financial Sentiment Analysis with Pre-trained Language Models, arXiv:1908.10063, 2019.",
        "[5] C. J. Hutto and E. Gilbert, VADER: A Parsimonious Rule-based Model for Sentiment Analysis of Social Media Text, ICWSM, 2014.",
        "[6] J. Welles Wilder Jr., New Concepts in Technical Trading Systems (RSI & ATR), Trend Research, 1978.",
        "[7] MetaQuotes Software Corp., MQL5 Reference & MetaTrader 5 Python Integration Documentation, https://www.mql5.com/en/docs.",
        "[8] Sebastián Ramírez, FastAPI Modern Python Web Framework Documentation, https://fastapi.tiangolo.com/.",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.3
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.first_line_indent = Inches(-0.3)
        r = p.add_run(ref)
        r.font.name = "Times New Roman"
        r.font.size = Pt(12.5)


def build_chapter_1():
    """Tạo file Word độc lập cho Chương 1"""
    doc = docx.Document()
    apply_ptit_page_setup(doc)
    add_cover_box(doc, "CHƯƠNG 1. TỔNG QUAN VỀ BÀI TOÁN")
    add_abbreviations_table(doc)

    md_p = os.path.join(BASE_BAO_CAO, "CHUONG_1_TONG_QUAN.md")
    parse_and_write_markdown(doc, md_p, chapter_num=1)

    out_p = os.path.join(BASE_BAO_CAO, "BaoCao_Chuong_1_NguyenManhCuong_B22DCCN099.docx")
    safe_save(doc, out_p)


def build_chapter_2():
    """Tạo file Word độc lập cho Chương 2"""
    doc = docx.Document()
    apply_ptit_page_setup(doc)
    add_cover_box(doc, "CHƯƠNG 2. CƠ SỞ LÝ THUYẾT VÀ CÔNG NGHỆ ÁP DỤNG")
    add_abbreviations_table(doc)

    md_p = os.path.join(BASE_BAO_CAO, "CHUONG_2_CO_SO_LY_THUYET.md")
    parse_and_write_markdown(doc, md_p, chapter_num=2)

    out_p = os.path.join(BASE_BAO_CAO, "BaoCao_Chuong_2_NguyenManhCuong_B22DCCN099.docx")
    safe_save(doc, out_p)


def build_chapter_3():
    """Tạo file Word độc lập cho Chương 3"""
    doc = docx.Document()
    apply_ptit_page_setup(doc)
    add_cover_box(doc, "CHƯƠNG 3. PHÂN TÍCH, THIẾT KẾ, CÀI ĐẶT VÀ ĐÁNH GIÁ HỆ THỐNG VQUANT")

    md_p = os.path.join(BASE_BAO_CAO, "CHUONG_3_THIET_KE_HE_THONG.md")
    parse_and_write_markdown(doc, md_p, chapter_num=3)

    out_p = os.path.join(BASE_BAO_CAO, "BaoCao_Chuong_3_NguyenManhCuong_B22DCCN099.docx")
    safe_save(doc, out_p)


def build_full_thesis(output_path=None):
    """Tạo file Quyển Báo cáo Toàn văn (Bìa + Phần đầu + Chương 1 + Chương 2 + Chương 3 + TLTK)"""
    doc = docx.Document()
    apply_ptit_page_setup(doc, footer_label="Nguyễn Mạnh Cường (B22DCCN099) — Khóa luận tốt nghiệp Đại học")
    add_cover_box(doc, "KHÓA LUẬN TỐT NGHIỆP ĐẠI HỌC", report_heading="BÁO CÁO ĐỒ ÁN TỐT NGHIỆP")
    add_front_matter(doc)
    add_abbreviations_table(doc)

    parse_and_write_markdown(doc, os.path.join(BASE_BAO_CAO, "CHUONG_1_TONG_QUAN.md"), chapter_num=1)
    doc.add_page_break()
    parse_and_write_markdown(doc, os.path.join(BASE_BAO_CAO, "CHUONG_2_CO_SO_LY_THUYET.md"), chapter_num=2)
    doc.add_page_break()
    parse_and_write_markdown(doc, os.path.join(BASE_BAO_CAO, "CHUONG_3_THIET_KE_HE_THONG.md"), chapter_num=3)
    add_references(doc)

    if 'Table Caption' not in doc.styles:
        doc.styles.add_style('Table Caption', 1)
    for p in doc.paragraphs:
        if re.match(r'^Bảng\s+\d+\.\d+\s*:', p.text):
            p.style = doc.styles['Table Caption']
            p.paragraph_format.keep_with_next = True
    for name in ['Title', 'Heading 1', 'Heading 2', 'Heading 3', 'Heading 4', 'Heading 5', 'Figure Caption', 'Table Caption']:
        doc.styles[name].font.name = 'Times New Roman'
    doc.styles['Normal'].font.name = 'Times New Roman'
    doc.styles['Normal'].font.size = Pt(13)
    update = OxmlElement('w:updateFields')
    update.set(qn('w:val'), 'true')
    doc.settings.element.append(update)
    finalize_report_layout(doc)

    out_p = os.path.join(BASE_BAO_CAO, "BaoCao_ToanVan_NguyenManhCuong_B22DCCN099.docx")
    safe_save(doc, output_path or out_p)


if __name__ == "__main__":
    build_chapter_1()
    build_chapter_2()
    build_chapter_3()
    build_full_thesis()
