# -*- coding: utf-8 -*-
"""
台灣諾華 RTD / 醫學會議 100% 制式 A4 簽到表通用 PDF 生成引擎 (支援 2026–2030+ 跨年度所有場次)
特色：
1. 內嵌完整繁體中文 NotoSansTC 字型子集，確保 7-11 ibon、手機、電腦、公司印表機 100% 清晰列印不缺字。
2. 向量繪製核選方框 (□ / ☑) 與表格線條，永不出現亂碼或方框缺字。
3. 嚴格遵守諾華合規格式：
   - 頂部官方諾華 Logo + 頁次 (含現場加簽/候補備用頁標示)
   - 活動名稱、日期、時間、地點
   - 100% 逐字一致之台灣諾華【個人資料告知事項】【同意】及【贊助相關事項】條款
   - 欄位順序：No. | 單位所在縣市 | 服務醫院/機構 | 科別/單位 | 職稱 | 姓名 | 簽名
4. 動態分頁：每頁 22 列，已報名貴賓排完後，永遠自動加附 2 頁完全空白之現場加簽/候補備用頁 (項次連續編號)。
"""

import io
import math
import os
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
FONT_REGULAR_PATH = os.path.join(BASE_DIR, "assets", "fonts", "NotoSansTC-Regular.ttf")
FONT_BOLD_PATH = os.path.join(BASE_DIR, "assets", "fonts", "NotoSansTC-Bold.ttf")
LOGO_PATH = os.path.join(BASE_DIR, "assets", "novartis_logo.png")

FONT_REGULAR = "NotoSansTC-Regular"
FONT_BOLD = "NotoSansTC-Bold"
_FONTS_REGISTERED = False


def _ensure_fonts():
    global _FONTS_REGISTERED, FONT_REGULAR, FONT_BOLD
    if _FONTS_REGISTERED:
        return FONT_REGULAR, FONT_BOLD
    reg_ok = False
    bold_ok = False
    if os.path.exists(FONT_REGULAR_PATH):
        try:
            pdfmetrics.registerFont(TTFont(FONT_REGULAR, FONT_REGULAR_PATH))
            reg_ok = True
        except Exception as e:
            print("Regular TTFont 註冊失敗:", e)
    if os.path.exists(FONT_BOLD_PATH):
        try:
            pdfmetrics.registerFont(TTFont(FONT_BOLD, FONT_BOLD_PATH))
            bold_ok = True
        except Exception as e:
            print("Bold TTFont 註冊失敗:", e)
    if not reg_ok:
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
        FONT_REGULAR = "MSung-Light"
    if not bold_ok:
        FONT_BOLD = FONT_REGULAR
    _FONTS_REGISTERED = True
    return FONT_REGULAR, FONT_BOLD


def _draw_text_bold(c, x, y, text, font_bold, font_size, fill_color=colors.black, stroke_width=0.0):
    """使用內嵌靜態粗體字型繪製銳利粗體文字。"""
    c.saveState()
    c.setFillColor(fill_color)
    c.setFont(font_bold, font_size)
    c.drawString(x, y, text)
    c.restoreState()


def _draw_text_bold_centered(c, center_x, y, text, font_bold, font_size, fill_color=colors.black, stroke_width=0.0):
    c.saveState()
    c.setFillColor(fill_color)
    c.setFont(font_bold, font_size)
    c.drawCentredString(center_x, y, text)
    c.restoreState()


def _fit_text_size(text, font_name, max_width, start_size, min_size=5.5):
    """若文字過長，自動微調字級以確保絕不超出欄位邊界。"""
    size = start_size
    while size > min_size and pdfmetrics.stringWidth(text, font_name, size) > max_width:
        size -= 0.4
    return max(size, min_size)


def _wrap_text(text, font_name, font_size, max_width):
    """將中英文混排文字依寬度換行。"""
    if not text:
        return [""]
    lines = []
    cur = ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        test = cur + ch
        if pdfmetrics.stringWidth(test, font_name, font_size) <= max_width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines or [""]


def _draw_checkbox(c, x, y, size=6.2, checked=False):
    """向量繪製核選方框 (□ 或 ☑)，100% 跨平台相容 7-11 ibon 列印。"""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#1e293b"))
    c.setLineWidth(0.55)
    c.setFillColor(colors.white)
    c.rect(x, y, size, size, stroke=1, fill=1)
    if checked:
        c.setStrokeColor(colors.HexColor("#0f172a"))
        c.setLineWidth(0.95)
        p = c.beginPath()
        p.moveTo(x + size * 0.18, y + size * 0.48)
        p.lineTo(x + size * 0.44, y + size * 0.20)
        p.lineTo(x + size * 0.85, y + size * 0.82)
        c.drawPath(p, stroke=1, fill=0)
    c.restoreState()


LEGAL_LINES = [
    (False, "與會者於此簽到表簽名，即表示已閱讀並同意下列【個人資料告知事項】及【同意】條款；如本活動提供住宿/交通或其他出席贊助（如適用），亦同意並確認下列贊助相關事項。"),
    (True,  "【個人資料告知事項】"),
    (False, "(1) 蒐集者：台灣諾華股份有限公司（以下稱『諾華』）。"),
    (False, "(2) 蒐集目的：辦理本活動之出席管理、內外部法規遵循/稽核及相關行政作業（如有贊助/費用核銷等需求亦屬之）。"),
    (False, "(3) 個人資料類別：姓名、服務機構、科別/單位、職稱、（如有提供）聯絡方式、簽名及出席紀錄等。"),
    (False, "(4) 利用期間/地區/對象/方式：於活動期間及結束後5年，在中華民國境內，得以紙本或電子方式於前述目的範圍內利用，並得提供予諾華之關係企業及受託之第三方服務供應商；另得依法律或主管機關要求揭露。"),
    (False, "(5) 權利：本人得依法行使查詢或請求閱覽、請求製給複製本、請求補充或更正、請求停止蒐集/處理/利用、請求刪除等權利；如需聯繫，請洽：taiwan.dp@novartis.com。"),
    (False, "(6) 不提供之影響：本人得自由選擇是否提供個人資料；惟如不提供必要資料，可能影響本活動之參與或相關服務提供（例如出席證明/贊助核銷等）。"),
    (False, "【同意】本人已閱讀並了解上述告知事項，並同意諾華於前述目的範圍內蒐集、處理及利用本人個人資料。"),
    (True,  "【若本活動提供住宿/交通或其他出席贊助（如適用）】"),
    (False, "(a) 遵守所有相關法規命令，及所屬醫院、大學或機關之相關規章；"),
    (False, "(b) 若有接受住宿之贊助，其住宿係由台灣諾華統籌辦理；"),
    (False, "(c) 會提供相關單據、出席紀錄及個人資料予諾華及其指定之第三人以進行贊助查核付款作業；"),
    (False, "(d) 如因法規要求，諾華得公開揭露贊助醫師之項目內容；"),
    (False, "(e) 上述補助並非用以換取採購或處方諾華產品，亦非成為推薦、處方、採購或施用諾華產品之誘因。"),
]


def build_signin_pdf(event_info, attendees, rows_per_page=22, blank_backup_pages=2):
    """
    產生台灣諾華制式 A4 多頁簽到表 PDF (bytes)。

    Parameters
    ----------
    event_info : dict
        包含 title, date, time, venue (或 location)
    attendees : list[dict]
        每筆包含 city, hospital, dept, title, name
    rows_per_page : int
        每頁列數 (預設 22 列，與核准範本 1:1 一致)
    blank_backup_pages : int
        額外附加之完全空白現場加簽備用頁數 (預設 2 頁)
    """
    font_name, font_bold = _ensure_fonts()
    info = event_info or {}
    title = str(info.get("title") or "醫學會議研討會 (RTD)").strip()
    date_str = str(info.get("date") or f"{datetime.now().year}年").strip()
    time_str = str(info.get("time") or "18:30 - 20:30").strip()
    venue = str(info.get("venue") or info.get("location") or "待定").strip()

    att_list = list(attendees) if isinstance(attendees, list) else []

    attendee_pages = max(1, math.ceil(len(att_list) / rows_per_page))
    total_pages = attendee_pages + max(0, int(blank_backup_pages))

    buf = io.BytesIO()
    page_w, page_h = A4  # 210mm x 297mm (595.27 x 841.89 pt)
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"{title} - 會議簽到表")
    c.setAuthor("台灣諾華 RTD 智慧報名系統")

    logo_img = None
    logo_aspect = 4.5
    if os.path.exists(LOGO_PATH):
        try:
            logo_img = ImageReader(LOGO_PATH)
            lw, lh = logo_img.getSize()
            if lh > 0:
                logo_aspect = lw / float(lh)
        except Exception as e:
            print("載入諾華 Logo 失敗:", e)

    margin_x = 9.0 * mm
    margin_top = 8.0 * mm
    margin_bottom = 8.0 * mm
    content_w = page_w - 2 * margin_x  # 192mm

    # 7 欄寬度設定 (總和 = 192mm)
    col_widths = [
        9.5 * mm,   # No.
        19.5 * mm,  # 單位所在縣市
        37.0 * mm,  # 服務醫院/機構
        23.5 * mm,  # 科別/單位
        42.0 * mm,  # 職稱 (核選方框)
        23.5 * mm,  # 姓名
        37.0 * mm,  # 簽名
    ]
    col_headers = ["No.", "單位所在縣市", "服務醫院/機構", "科別/單位", "職稱", "姓名", "簽名"]

    # 計算欄位 X 座標
    col_x = [margin_x]
    for w in col_widths:
        col_x.append(col_x[-1] + w)

    for page_num in range(1, total_pages + 1):
        is_blank_backup = page_num > attendee_pages
        y = page_h - margin_top

        # ==================== 1. 頂部 Banner (諾華官方 Logo + 頁次) ====================
        logo_h = 8.2 * mm
        logo_w = logo_h * logo_aspect
        if logo_w > 65 * mm:
            logo_w = 65 * mm
            logo_h = logo_w / logo_aspect

        if logo_img is not None:
            c.drawImage(
                logo_img,
                margin_x,
                y - logo_h,
                width=logo_w,
                height=logo_h,
                mask="auto",
                preserveAspectRatio=True,
            )
        else:
            _draw_text_bold(c, margin_x, y - 6 * mm, "NOVARTIS", font_bold, 13, fill_color=colors.HexColor("#042742"))

        page_label = f"頁次：{page_num} / {total_pages}"
        if is_blank_backup:
            page_label += "（現場加簽／候補備用頁）"
        c.setFont(font_name, 8.2)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawRightString(page_w - margin_x, y - 5.2 * mm, page_label)

        y -= (logo_h + 2.5 * mm)

        # ==================== 2. 活動基本資訊 (活動名稱 / 日期時間 / 地點) ====================
        label_w = 18.0 * mm
        val_max_w = content_w - label_w - 2 * mm
        info_font_size = 9.0
        line_gap = 4.4 * mm

        # 活動名稱 (若太長自動微縮或兩行)
        _draw_text_bold(c, margin_x, y - 3.2 * mm, "活動名稱", font_bold, info_font_size)
        title_size = _fit_text_size(title, font_name, val_max_w, info_font_size, min_size=7.4)
        c.setFont(font_name, title_size)
        c.setFillColor(colors.black)
        c.drawString(margin_x + label_w, y - 3.2 * mm, title)
        y -= line_gap

        # 日期與時間
        _draw_text_bold(c, margin_x, y - 3.2 * mm, "日期", font_bold, info_font_size)
        c.setFont(font_name, info_font_size)
        c.setFillColor(colors.black)
        c.drawString(margin_x + label_w, y - 3.2 * mm, date_str)
        date_w = pdfmetrics.stringWidth(date_str, font_name, info_font_size)
        time_label_x = margin_x + label_w + max(date_w + 10 * mm, 38 * mm)
        _draw_text_bold(c, time_label_x, y - 3.2 * mm, "時間：", font_bold, info_font_size)
        time_label_w = pdfmetrics.stringWidth("時間：", font_bold, info_font_size)
        c.setFont(font_name, info_font_size)
        c.drawString(time_label_x + time_label_w, y - 3.2 * mm, time_str)
        y -= line_gap

        # 地點
        _draw_text_bold(c, margin_x, y - 3.2 * mm, "地點", font_bold, info_font_size)
        venue_size = _fit_text_size(venue, font_name, val_max_w, info_font_size, min_size=7.2)
        c.setFont(font_name, venue_size)
        c.setFillColor(colors.black)
        c.drawString(margin_x + label_w, y - 3.2 * mm, venue)
        y -= (line_gap + 1.5 * mm)

        # ==================== 3. 諾華制式個人資料告知事項及同意條款方框 ====================
        legal_font_size = 5.65
        legal_leading = 7.25  # pt
        pad_x = 2.0 * mm
        pad_y = 1.6 * mm
        legal_max_w = content_w - 2 * pad_x

        wrapped_legal = []
        for is_bold, raw_line in LEGAL_LINES:
            sub_lines = _wrap_text(raw_line, font_bold if is_bold else font_name, legal_font_size, legal_max_w)
            for idx_sub, sl in enumerate(sub_lines):
                wrapped_legal.append((is_bold, sl, idx_sub == 0 and raw_line.startswith("【同意】")))

        legal_box_h = len(wrapped_legal) * legal_leading + 2 * pad_y
        legal_box_bottom = y - legal_box_h

        c.saveState()
        c.setStrokeColor(colors.HexColor("#64748b"))
        c.setLineWidth(0.6)
        c.setFillColor(colors.white)
        c.rect(margin_x, legal_box_bottom, content_w, legal_box_h, stroke=1, fill=1)
        c.restoreState()

        text_y = y - pad_y - legal_font_size * 0.85
        for is_bold, sl, bold_prefix in wrapped_legal:
            if is_bold:
                _draw_text_bold(c, margin_x + pad_x, text_y, sl, font_bold, legal_font_size,
                                fill_color=colors.HexColor("#0f172a"))
            elif bold_prefix and sl.startswith("【同意】"):
                prefix = "【同意】"
                rest = sl[len(prefix):]
                _draw_text_bold(c, margin_x + pad_x, text_y, prefix, font_bold, legal_font_size,
                                fill_color=colors.HexColor("#0f172a"))
                pw = pdfmetrics.stringWidth(prefix, font_bold, legal_font_size)
                c.setFont(font_name, legal_font_size)
                c.setFillColor(colors.HexColor("#0f172a"))
                c.drawString(margin_x + pad_x + pw, text_y, rest)
            else:
                c.setFont(font_name, legal_font_size)
                c.setFillColor(colors.HexColor("#0f172a"))
                c.drawString(margin_x + pad_x, text_y, sl)
            text_y -= legal_leading

        y = legal_box_bottom - 2.2 * mm

        # ==================== 4. 制式簽到表格 (22 列) ====================
        avail_table_h = y - margin_bottom
        header_h = 6.8 * mm
        row_h = min(9.2 * mm, (avail_table_h - header_h) / float(rows_per_page))
        table_h = header_h + row_h * rows_per_page
        table_bottom = y - table_h

        # 表頭灰底
        c.saveState()
        c.setFillColor(colors.HexColor("#f1f5f9"))
        c.rect(margin_x, y - header_h, content_w, header_h, stroke=0, fill=1)
        c.restoreState()

        # 表頭文字 (置中粗體)
        header_text_y = y - header_h / 2.0 - 3.0
        for i, h_text in enumerate(col_headers):
            cx = col_x[i] + col_widths[i] / 2.0
            _draw_text_bold_centered(c, cx, header_text_y, h_text, font_bold, 8.6, fill_color=colors.black)

        # 資料列
        start_idx = (page_num - 1) * rows_per_page
        for r in range(rows_per_page):
            global_idx = start_idx + r
            row_top = y - header_h - r * row_h
            row_bot = row_top - row_h
            mid_y = row_bot + row_h / 2.0 - 2.9

            attendee = None
            if not is_blank_backup and global_idx < len(att_list):
                attendee = att_list[global_idx]

            # 欄 0: No.
            c.setFont(font_name, 8.3)
            c.setFillColor(colors.black if attendee else colors.HexColor("#334155"))
            c.drawCentredString(col_x[0] + col_widths[0] / 2.0, mid_y, str(global_idx + 1))

            # 職稱核選邏輯
            is_doc = False
            is_nurse = False
            is_pharm = False
            is_other = False
            other_text = "____________"

            if attendee:
                city_str = str(attendee.get("city") or "台北市").strip()
                hosp_str = str(attendee.get("hospital") or "").strip()
                dept_str = str(attendee.get("dept") or "").strip()
                title_str = str(attendee.get("title") or "").strip()
                name_str = str(attendee.get("name") or "").strip()

                # 欄 1: 單位所在縣市
                c_size = _fit_text_size(city_str, font_name, col_widths[1] - 2.4 * mm, 8.2, min_size=6.2)
                c.setFont(font_name, c_size)
                c.setFillColor(colors.black)
                c.drawCentredString(col_x[1] + col_widths[1] / 2.0, mid_y, city_str)

                # 欄 2: 服務醫院/機構
                h_size = _fit_text_size(hosp_str, font_name, col_widths[2] - 2.6 * mm, 8.2, min_size=6.0)
                c.setFont(font_name, h_size)
                c.setFillColor(colors.black)
                c.drawString(col_x[2] + 1.4 * mm, mid_y, hosp_str)

                # 欄 3: 科別/單位
                d_size = _fit_text_size(dept_str, font_name, col_widths[3] - 2.4 * mm, 8.2, min_size=6.0)
                c.setFont(font_name, d_size)
                c.setFillColor(colors.black)
                c.drawString(col_x[3] + 1.3 * mm, mid_y, dept_str)

                # 欄 5: 姓名 (置中粗體)
                n_size = _fit_text_size(name_str, font_bold, col_widths[5] - 2.4 * mm, 8.8, min_size=6.4)
                _draw_text_bold_centered(c, col_x[5] + col_widths[5] / 2.0, mid_y, name_str, font_bold, n_size,
                                         fill_color=colors.black)

                # 判斷職稱勾選
                is_doc = (title_str == "醫師")
                is_nurse = (title_str == "護理師")
                is_pharm = (title_str == "藥師")
                is_novartis = (title_str == "台灣諾華") or ("諾華" in hosp_str)
                is_other = (not is_doc and not is_nurse and not is_pharm)
                if is_novartis:
                    other_text = "台灣諾華"
                elif is_other:
                    other_text = title_str if title_str else "其他"

            # 欄 4: 職稱兩行核選方框 (每列必繪製，包含空白列)
            cb_size = 5.4
            role_font_size = 6.6
            line1_y = row_bot + row_h * 0.56
            line2_y = row_bot + row_h * 0.14
            rx = col_x[4] + 1.6 * mm

            c.setFont(font_name, role_font_size)
            c.setFillColor(colors.HexColor("#0f172a"))

            # 第一行: □ 醫師  □ 護理師  □ 藥師
            items_line1 = [("醫師", is_doc), ("護理師", is_nurse), ("藥師", is_pharm)]
            cur_x = rx
            for lbl, chk in items_line1:
                _draw_checkbox(c, cur_x, line1_y, size=cb_size, checked=chk)
                cur_x += cb_size + 1.6
                c.setFont(font_name, role_font_size)
                c.setFillColor(colors.HexColor("#0f172a"))
                c.drawString(cur_x, line1_y + 0.6, lbl)
                cur_x += pdfmetrics.stringWidth(lbl, font_name, role_font_size) + 4.2

            # 第二行: □ 其他HCP: ____________
            _draw_checkbox(c, rx, line2_y, size=cb_size, checked=is_other)
            other_str = f"其他HCP: {other_text}"
            o_size = _fit_text_size(other_str, font_name, col_widths[4] - cb_size - 4.0 * mm, role_font_size, min_size=5.3)
            c.setFont(font_name, o_size)
            c.setFillColor(colors.HexColor("#0f172a"))
            c.drawString(rx + cb_size + 1.6, line2_y + 0.6, other_str)

        # 繪製表格格線與外框 (銳利黑色線條)
        c.saveState()
        c.setStrokeColor(colors.black)
        # 水平線
        c.setLineWidth(0.95)
        c.line(margin_x, y, margin_x + content_w, y)
        c.line(margin_x, y - header_h, margin_x + content_w, y - header_h)
        c.line(margin_x, table_bottom, margin_x + content_w, table_bottom)

        c.setLineWidth(0.6)
        for r in range(1, rows_per_page):
            ry = y - header_h - r * row_h
            c.line(margin_x, ry, margin_x + content_w, ry)

        # 垂直線
        for i, vx in enumerate(col_x):
            c.setLineWidth(0.95 if (i == 0 or i == len(col_x) - 1) else 0.6)
            c.line(vx, y, vx, table_bottom)
        c.restoreState()

        c.showPage()

    c.save()
    return buf.getvalue()
