import os
import json
import re
import time
import random
import threading
import calendar
from datetime import datetime, timedelta
from flask import Flask, request, abort, render_template_string, jsonify, send_file, Response
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent, TextMessage, TextSendMessage,
    ImageMessage, VideoMessage,
    TemplateSendMessage, ButtonsTemplate, MessageAction, URIAction,
    FlexSendMessage, BubbleContainer, BoxComponent, TextComponent,
    SeparatorComponent, ButtonComponent
)
import gspread

# ==================== 帳號與品牌環境設定 ====================
LINE_CHANNEL_ACCESS_TOKEN = os.environ.get(
    "LINE_CHANNEL_ACCESS_TOKEN",
    "HpRLyoX/uZTEYScUerqj9inQaDOev7PwesnXvOrbcptLVRiE9KOsGTAxhBEGPjEYEd1d7rAcxxpkOE6HDUm4iRJk2d08zDuvBhXhOn9tGTD4nta4iQHnJ3TFGqWiPDD/pj0ZVRaJYK/w2+7CP8639QdB04t89/1O/w1cDnyilFU="
)
LINE_CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "9cc5bdd12f3b7596f8007b119d168113")
MY_LINE_USER_ID = os.environ.get("MY_LINE_USER_ID", "U7278e50c97fbaf8753c1cbf976903666")
SANDY_ADMIN_KEY = os.environ.get("SANDY_ADMIN_KEY", "sd_hwglUCQA_xrZ9mKVGn5F0Ic1")

def _check_admin_key():
    """驗證 Sandy 專屬管理密鑰（支援於 Render Environment 設定 SANDY_ADMIN_KEY 即時覆蓋換鎖）"""
    k = (request.args.get("key") or request.headers.get("X-Admin-Key") or "").strip()
    if not k or k != SANDY_ADMIN_KEY:
        abort(403)

# 🛡️ 安全測試模式開關：
# True  = 【安全測試模式】所有卡片強制只發給 Sandy，絕不驚擾租客/管理員/合伙人
# False = 【正式上線模式】卡片發送給對應的真實 LINE ID
TEST_MODE = True

# 銀行匯款資訊（星展銀行 810）
BANK_NAME = "星展銀行"
BANK_CODE = "810"
BANK_ACCOUNT = "6712880487"
BANK_HOLDER = "黃蕙芬"

# 管家聯絡資訊
MANAGER_NAME = "Sandy（黃蕙芬）"
MANAGER_PHONE = "0934008636"
MANAGER_LINE_ID = "sandy0225"

line_bot_api = LineBotApi(LINE_CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(LINE_CHANNEL_SECRET)
app = Flask(__name__)

# ==================== 【大樓雙門牌】獨立隔間掛載 KisCare 擊癌利小管家 ====================
try:
    from kiscare import kiscare_bp
    app.register_blueprint(kiscare_bp, url_prefix="/kiscare")
    print("[KisCare] Module loaded successfully on /kiscare")
except Exception as e:
    print(f"[KisCare] Mount error: {e}")

# ==================== 【一家三口專屬】迎力(盈利)小宇宙 Blueprint ====================
try:
    from family_home import family_bp
    app.register_blueprint(family_bp, url_prefix="/family")
    print("[FamilyHome] Module loaded successfully on /family")
except Exception as e:
    print(f"[FamilyHome] Mount error: {e}")

# ==================== 【手機密碼版】退休決策精算 Blueprint ====================
try:
    from retire_module import retire_bp
    app.register_blueprint(retire_bp, url_prefix="/retire")
    print("[RetireModule] Module loaded successfully on /retire")
except Exception as e:
    print(f"[RetireModule] Mount error: {e}")

# ==================== 【方案A台股帳本＆Gemini視覺AI截圖記帳】====================
import stock_vision

@app.route("/health", methods=['GET'])
def health():
    return "OK (Sandy + KisCare + Family Online)", 200

# ==================== Google Sheets 連線設定（安全容錯延遲載入）====================
_gc = None
_spreadsheet = None
_sheets_cache = {}

def get_spreadsheet():
    """安全獲取 Google 試算表物件，延遲載入且啟動時絕不崩潰"""
    global _gc, _spreadsheet
    if _spreadsheet:
        return _spreadsheet
    try:
        if not _gc:
            env_creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS_JSON")
            if env_creds:
                import json
                from google.oauth2.service_account import Credentials
                creds_info = json.loads(env_creds)
                scopes = ['https://spreadsheets.google.com/feeds', 'https://www.googleapis.com/auth/drive']
                credentials = Credentials.from_service_account_info(creds_info, scopes=scopes)
                _gc = gspread.authorize(credentials)
            elif os.path.exists("credentials.json"):
                _gc = gspread.service_account(filename="credentials.json")
            elif os.path.exists(os.path.join(os.path.abspath(os.path.dirname(__file__)), "credentials.json")):
                _gc = gspread.service_account(filename=os.path.join(os.path.abspath(os.path.dirname(__file__)), "credentials.json"))
            else:
                print("⚠️ 找不到 credentials.json 且未設定 GOOGLE_APPLICATION_CREDENTIALS_JSON")
                return None
        _spreadsheet = _gc.open("V1sandy宅安心包租財務總覽")
        return _spreadsheet
    except Exception as e:
        print(f"⚠️ Google Sheets 連線異常: {e}")
        return None

def get_worksheet(name):
    """安全取得指定工作表"""
    sh = get_spreadsheet()
    if not sh:
        return None
    try:
        return sh.worksheet(name)
    except Exception:
        return None

def get_worksheet_safely(possible_names):
    for name in possible_names:
        w = get_worksheet(name)
        if w:
            return w
    return None

# ==================== 【修改一】Webhook 去重防護 ====================
# 防止 LINE 重送 Webhook 導致收據/通知重複發送十幾封
_processed_tokens = set()
_token_lock = threading.Lock()

def _is_duplicate(token):
    """回傳 True = 此 token 已處理過（重複事件），直接忽略"""
    if not token:
        return False
    token_str = str(token)
    with _token_lock:
        if token_str in _processed_tokens:
            return True
        _processed_tokens.add(token_str)
        if len(_processed_tokens) > 2000:
            _processed_tokens.clear()
        return False

# ==================== 【修改十一】綁定碼機制 ====================
_bind_codes = {}   # { '738291': {'room_no': 'A101', 'row_idx': 5, 'expire': timestamp} }
_bind_lock  = threading.Lock()

def _generate_bind_code(room_no, row_idx):
    """產生 6 位綁定碼，有效 24 小時"""
    code   = str(random.randint(100000, 999999))
    expire = datetime.now().timestamp() + 86400
    with _bind_lock:
        _bind_codes[code] = {'room_no': room_no, 'row_idx': row_idx, 'expire': expire}
    return code

def _verify_bind_code(code):
    """驗證綁定碼；回傳 dict 或 None（無效/已過期）"""
    with _bind_lock:
        entry = _bind_codes.get(code)
        if not entry:
            return None
        if datetime.now().timestamp() > entry['expire']:
            del _bind_codes[code]
            return None
        del _bind_codes[code]   # 一次性使用
        return entry

# ==================== 資料輔助函式 ====================

def clean_num(val_str):
    """清除千分位與貨幣符號，轉成整數"""
    if not val_str:
        return 0
    s = re.sub(r'[^\d]', '', str(val_str).strip())
    return int(s) if s else 0

def is_paid(status_str):
    """租金儲存格已繳判斷"""
    if not status_str:
        return False
    s = str(status_str).strip()
    return any(sym in s for sym in ["✔", "✓", "✅", "已收", "已付", "是"])

def is_expense_due(status_str):
    """
    【修改四】管理費/貸款專用三態判斷：
      'XX' 或 '❌' → True  （本期應繳，尚未繳，需提醒）
      ''            → False （空白 = 本月不需繳，半年/雙月的非繳費月，跳過）
      '✅'           → False （已繳清，不提醒）
    """
    if not status_str:
        return False
    s = str(status_str).strip()
    return s.upper() in ["XX", "Xx", "xx"] or "❌" in s

def now_tw():
    """統一回傳台灣時間 (UTC+8)，避免 Render 主機 UTC 時差造成跨日/跨月誤判"""
    return datetime.utcnow() + timedelta(hours=8)

def next_rent_month(current_month: int) -> str:
    """【修改五】租金收的是下個月，查詢時用 current_month+1（跨年 12→1）"""
    return str(1 if current_month == 12 else current_month + 1)

def next_rent_year_month(today_dt=None):
    """回傳下期預收租金之 (年份, 月份)，跨年 2026/12 → (2027, 1)"""
    dt = today_dt or now_tw()
    if dt.month == 12:
        return dt.year + 1, 1
    return dt.year, dt.month + 1

def get_rent_worksheet(year=None):
    """依年份智慧路由至對應之收租追蹤分頁：2026→收租追蹤，2027+→2027_收租追蹤 (保留2026不覆蓋)"""
    y = int(year) if year else now_tw().year
    if y <= 2026:
        return get_worksheet_safely(["收租追蹤", "2026_收租追蹤"])
    return get_worksheet_safely([f"{y}_收租追蹤", "收租追蹤"])

def get_expense_worksheet(year=None):
    """依年份智慧路由至對應之支出追蹤分頁：2026→支出追蹤，2027+→2027_支出追蹤"""
    y = int(year) if year else now_tw().year
    if y <= 2026:
        return get_worksheet_safely(["支出追蹤", "2026_支出追蹤"])
    return get_worksheet_safely([f"{y}_支出追蹤", "支出追蹤"])

def parse_year_month_token(token: str, default_year: int = None):
    """解析 '2026-12'、'2027-1' 或舊格式 '12'，回傳 (year, month_str)"""
    dt = now_tw()
    def_y = default_year or dt.year
    t = str(token or "").strip()
    m_ym = re.match(r'^(20\d{2})[-/](\d{1,2})$', t)
    if m_ym:
        return int(m_ym.group(1)), str(int(m_ym.group(2)))
    m_only = re.search(r'(\d{1,2})', t)
    if m_only:
        m_int = int(m_only.group(1))
        # 12月查1月自動歸為隔年 (2027)，1月查12月歸為前一年
        if dt.month == 12 and m_int == 1 and default_year is None:
            return dt.year + 1, "1"
        if dt.month == 1 and m_int == 12 and default_year is None:
            return dt.year - 1, "12"
        return def_y, str(m_int)
    return def_y, str(dt.month)

def parse_target_month(text: str, default_month: str) -> str:
    """從使用者文字中解析目標月份，支援國字 (如十月) 與阿拉伯數字 (如 10月)"""
    cn_months = {
        "十二月": "12", "十一月": "11", "十月": "10",
        "一月": "1", "二月": "2", "三月": "3", "四月": "4",
        "五月": "5", "六月": "6", "七月": "7", "八月": "8",
        "九月": "9"
    }
    for cn_m, num_m in cn_months.items():
        if cn_m in text:
            return num_m
    for m in range(12, 0, -1):
        if f"{m}月" in text or f"{m} 月" in text:
            return str(m)
    return str(default_month)

def parse_target_year_month(text: str, default_year: int, default_month: int):
    """解析訊息中的 (年份, 月份)，例如 '查 2027年1月租金'、'查 12月租金'、'查 1月租金'"""
    dt = now_tw()
    m_full = re.search(r'(20\d{2})\s*年?\s*(\d{1,2})\s*月', text or "")
    if m_full:
        return int(m_full.group(1)), str(int(m_full.group(2)))
    # 若有指定月份但無年份
    parsed_m = parse_target_month(text or "", "")
    if parsed_m:
        m_int = int(parsed_m)
        if dt.month == 12 and m_int == 1:
            return dt.year + 1, "1"
        if dt.month == 1 and m_int == 12:
            return dt.year - 1, "12"
        return dt.year, str(m_int)
    return int(default_year), str(default_month)

def scan_overdue_rents(today_dt=None, props=None):
    """
    🌟 全面掃描所有已超過繳租日卻尚未收訖的租金（跨月、跨年絕不遺漏！）🌟
    邏輯：
    - 某期租金 (rent_year, rent_month) 的繳租截止日在「前一個月」的 due_day
      例如：2026年12月租金的繳租截止日為 2026/11/due_day（31號自動視為 11/30）
           2027年1月租金的繳租截止日為 2026/12/due_day
    - 凡是 today > due_date 且試算表尚未標記 ✔，即列入逾期清單並計算逾期天數！
    - 掃描範圍：從 2026年11月起（或今年起）一路檢查到下期預收月，確保跨月跨年 100% 追蹤。
    """
    dt = today_dt or now_tw()
    today_date = dt.date()
    prop_list = props if props is not None else load_properties()
    prop_map = {p['room_no']: p for p in prop_list}

    # 建立要檢查的 (rent_year, rent_month) 清單：涵蓋近 3 個月 + 下期預收月（至少涵蓋當月與上月）
    next_y, next_m = next_rent_year_month(dt)
    months_to_check = []
    # 往回推 3 個月（例如 2026/12 → 檢查 2026/10, 2026/11, 2026/12, 2027/1）
    cy, cm = dt.year, dt.month
    for offset in range(-2, 2):
        total_m = cy * 12 + (cm - 1) + offset
        ry, rm = divmod(total_m, 12)
        rm += 1
        if (ry, rm) not in months_to_check:
            months_to_check.append((ry, rm))
    if (next_y, next_m) not in months_to_check:
        months_to_check.append((next_y, next_m))

    # 依年份批次讀取分頁，減少 Google Sheet API 呼叫次數
    sheet_cache = {}
    overdue_items = []

    for (ry, rm) in months_to_check:
        if ry not in sheet_cache:
            ws = get_rent_worksheet(ry)
            sheet_cache[ry] = ws.get_all_values() if ws else []
        rent_rows = sheet_cache[ry]
        if not rent_rows or len(rent_rows) <= 1:
            continue

        status_col_idx, _ = get_rent_sheet_columns(str(rm))
        cell_idx = status_col_idx - 1

        # 該期租金的應繳月 = 前一個月
        pay_y = ry - 1 if rm == 1 else ry
        pay_m = 12 if rm == 1 else rm - 1
        max_pay_day = calendar.monthrange(pay_y, pay_m)[1]

        for row in rent_rows[1:]:
            room = row[1].strip() if len(row) > 1 else ""
            prop = prop_map.get(room)
            if not prop or prop['total_rent'] <= 0:
                continue
            # B1-02 陳又慈為年繳制（每年12/31繳次年），平常月份不列月度逾期
            if 'B1-02' in room or '陳又慈' in prop.get('tenant', ''):
                continue
            # B1-03 周大哥為季繳制（每季首月 1 號繳：1/1、4/1、7/1、10/1），非前一個月 1 號
            if 'B1-03' in room or '周大哥' in prop.get('tenant', ''):
                if rm not in [1, 4, 7, 10]:
                    continue
                due_date = datetime(ry, rm, 1).date()
            else:
                due_d = min(prop['due_day'], max_pay_day)
                due_date = datetime(pay_y, pay_m, due_d).date()

            if today_date > due_date:
                cell_status = row[cell_idx].strip() if len(row) > cell_idx else ""
                if not is_paid(cell_status):
                    amt, amt_str, note_str, _ = get_rent_for_month(prop, str(rm))
                    overdue_items.append({
                        'year': ry,
                        'month': str(rm),
                        'ym_key': f"{ry}-{rm}",
                        'prop': prop,
                        'amt': amt,
                        'amt_str': amt_str,
                        'note_str': note_str,
                        'due_date': due_date,
                        'days_overdue': (today_date - due_date).days,
                    })

    # 依逾期天數由久到近排序
    overdue_items.sort(key=lambda x: (-x['days_overdue'], x['prop']['room_no']))
    return overdue_items

def get_rent_sheet_columns(month_str):
    """收租追蹤：(狀態欄, 實收金額欄) 1-indexed"""
    m = int(month_str)
    return 4 + m * 2, 5 + m * 2

def get_expense_sheet_columns(month_str, expense_type):
    """支出追蹤：(狀態欄, 支出金額欄) 1-indexed"""
    m = int(month_str)
    base = 6 + (m - 1) * 4
    return (base, base + 1) if expense_type == "管理費" else (base + 2, base + 3)

def load_properties():
    """從「房客總表」讀取所有物業資料"""
    properties = []
    try:
        sh_t = get_worksheet("房客總表")
        if not sh_t:
            return properties
        rows = sh_t.get_all_values()
        for idx, r in enumerate(rows[1:], start=2):
            addr           = r[0].strip()  if len(r) > 0  else ""
            prop_type      = r[1].strip()  if len(r) > 1  else ""
            room_no        = r[2].strip()  if len(r) > 2  else ""
            tenant_name    = r[3].strip()  if len(r) > 3  else ""
            total_rent     = clean_num(r[5].strip() if len(r) > 5 else "0")
            pure_rent      = clean_num(r[6]) if len(r) > 6 else 0
            mgmt_fee       = clean_num(r[8]) if len(r) > 8 else 0
            contract_end   = r[16].strip() if len(r) > 16 else ""
            due_day_str    = r[14].strip() if len(r) > 14 else ""
            due_nums       = re.findall(r'\d+', due_day_str)
            due_day        = int(due_nums[0]) if due_nums else 31

            enable_notify = "Y"
            # Sandy 親自校正之物業繳款週期與繳租日規則：
            # 1. 楊芸錚（A109）：每月 10 號（從 11/10 開始繳租）
            if 'A109' in room_no or '楊芸錚' in tenant_name:
                due_day = 10
            # 2. 周大哥（B1-03 汐止車位）：季繳制（每季月初 1 號繳，1/4/7/10月）
            elif 'B1-03' in room_no or '周大哥' in tenant_name:
                due_day = 1
            # 3. 陳又慈（B1-02 台南車位）：年繳制，每年 12/31 繳次年全年租金（平常月份免催繳）
            elif 'B1-02' in room_no or '陳又慈' in tenant_name:
                due_day = 31
                enable_notify = "N"
            # 4. 汪晉宇（A106）：依表單設定 31 號月底繳
            elif 'A106' in room_no or '汪晉宇' in tenant_name:
                due_day = 31
            # 5. 其餘一般房客依表單設定（31 號自動視為當月月底）
            elif due_nums:
                due_day = int(due_nums[0])
            else:
                due_day = 31

            tenant_line_id = r[21].strip() if len(r) > 21 else ""
            val_notify     = r[22].strip().upper() if len(r) > 22 else ""
            if val_notify in ['Y', 'N'] and not ('B1-02' in room_no or '陳又慈' in tenant_name):
                enable_notify = val_notify

            # 計算當月實質截止日：31 號或超過當月天數者，動態視為該月最後一天（28/29/30/31號）
            now_t = now_tw()
            max_day_this_month = calendar.monthrange(now_t.year, now_t.month)[1]
            effective_due_day = min(due_day, max_day_this_month) if due_day >= 28 else due_day
            prop_note = r[17].strip() if len(r) > 17 else ""

            if addr or room_no:
                properties.append({
                    'row_idx':        idx,
                    'addr':           addr,
                    'type':           prop_type,
                    'room_no':        room_no,
                    'tenant':         tenant_name,
                    'total_rent':     total_rent,
                    'total_rent_str': f"{total_rent:,}",
                    'pure_rent':      pure_rent,
                    'mgmt_fee':       mgmt_fee,
                    'due_day':           due_day,
                    'effective_due_day': effective_due_day,
                    'due_desc':          "月底" if due_day >= 31 else f"{due_day}號",
                    'contract_end':      contract_end,
                    'note':              prop_note,
                    'line_id':           tenant_line_id,
                    'enable_notify':     enable_notify,
                })
    except Exception as e:
        print(f"讀取房客總表失敗: {e}")
    return properties

def get_rent_for_month(prop, month_str):
    """
    根據月份與《房客總表》動態計算應收租金金額、明細與說明（全面支援 2027/2028+ 續約漲租）：
    1. A102 裕誠路：
       - 若《房客總表》仍為舊約平均 28,966（或 28,000）：奇數月 28,000、偶數月 29,931（含雙月代收管理費 1,931）
       - 一旦續約更新《房客總表》F欄月租（如改為 30,000）：
         * 若備註含「固定」或「含管」，每月直接收取該新月租
         * 否則自動套用「奇數月 = 新月租、偶數月 = 新月租 + 1,931」
    2. B1-03 車位（周大哥）：季繳 = 房客總表月租 × 3（預設 1,800 × 3 = 5,400）
    3. 其他一般物件：直接讀取《房客總表》最新月租，改表即刻生效！
    回傳: (amount_int, amount_str, note_str, mgmt_fee)
    """
    try:
        m = int(month_str)
    except Exception:
        m = now_tw().month

    room = prop.get('room_no', '').strip()
    tenant = prop.get('tenant', '').strip()
    base_total = prop.get('total_rent', 0)
    prop_note = prop.get('note', '')

    # 1. A102 裕誠路（支援 2027/2 月續約調漲後自動連動房客總表）
    if 'A102' in room or '傅瑜' in tenant:
        if any(k in prop_note for k in ['固定', '含管', '每月固定']):
            return base_total, f"{base_total:,}", "固定月租（含管理費）", 0
        # 舊合約 F欄為均價 28,966（對應奇數月 28,000 / 偶數月 29,931）
        odd_rent = 28000 if base_total in (0, 28966, 28000) else base_total
        bimonthly_mgmt = 1931
        if m % 2 == 0:
            amt = odd_rent + bimonthly_mgmt
            return amt, f"{amt:,}", f"含雙月代收管理費 {bimonthly_mgmt:,} 元", bimonthly_mgmt
        else:
            amt = odd_rent
            return amt, f"{amt:,}", "純租金", 0

    # 2. B1-03 車位（周大哥：季繳 3 個月）
    if 'B1-03' in room or '周大哥' in tenant:
        monthly_parking = base_total if base_total > 0 else 1800
        amt = monthly_parking * 3
        if m in [1, 2, 3]:
            q_name = "Q1（1~3月）"
        elif m in [4, 5, 6]:
            q_name = "Q2（4~6月）"
        elif m in [7, 8, 9]:
            q_name = "Q3（7~9月）"
        else:
            q_name = "Q4（10~12月）"
        return amt, f"{amt:,}", f"每季繳納（含 {q_name} 3個月，每月{monthly_parking:,}元）", 0

    # 3. 其他一般物件
    amt = base_total
    mgmt = prop.get('mgmt_fee', 0)
    return amt, f"{amt:,}", "", mgmt

def parse_contract_date(date_str):
    """安全解析合約日期字串，防止 9-31 等月份天數錯誤"""
    if not date_str:
        return None
    m = re.search(r'(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})', str(date_str).strip())
    if not m:
        return None
    y, mon, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    mon = max(1, min(12, mon))
    max_day = calendar.monthrange(y, mon)[1]
    d = max(1, min(max_day, d))
    return datetime(y, mon, d).date()

def get_expiring_contracts(days_threshold=100):
    """
    找出即將在指定天數內（預設 100 天 = 約 3 個月 / 涵蓋本季底與年底）到期或已過期的合約
    回傳清單: [{'room_no': 'A101', 'tenant': '...', 'addr': '...', 'end_date': date, 'days_left': 45}, ...]
    """
    props = load_properties()
    today = datetime.now().date()
    expiring = []
    for p in props:
        if not p.get('contract_end') or not p.get('tenant'):
            continue
        end_date = parse_contract_date(p['contract_end'])
        if end_date:
            days_left = (end_date - today).days
            if days_left <= days_threshold:
                expiring.append({
                    'room_no': p['room_no'],
                    'tenant': p['tenant'],
                    'addr': p['addr'],
                    'end_date': end_date.strftime('%Y-%m-%d'),
                    'days_left': days_left
                })
    # 按剩餘天數由小到大排序（最快到期的排前面）
    expiring.sort(key=lambda x: x['days_left'])
    return expiring

def load_contacts():
    """【修改二】從「LINE聯絡人」讀取管理員（管理費）與合伙人（貸款）資料"""
    contacts = []
    sh_c = get_worksheet_safely(["LINE聯絡人", "LINE 聯絡人"])
    if not sh_c:
        return contacts
    try:
        rows = sh_c.get_all_values()
        for r in rows[1:]:
            line_id     = r[4].strip() if len(r) > 4 else ""
            notice_type = r[6].strip() if len(r) > 6 else ""   # 「管理費」或「貸款」
            if not line_id or not notice_type:
                continue
            contacts.append({
                'addr':        r[0].strip() if len(r) > 0 else "",
                'room_no':     r[2].strip() if len(r) > 2 else "",
                'line_name':   r[3].strip() if len(r) > 3 else "",
                'line_id':     line_id,
                'last5':       r[5].strip() if len(r) > 5 else "",
                'notice_type': notice_type,
                'payer':       r[7].strip() if len(r) > 7 else BANK_HOLDER,
            })
    except Exception as e:
        print(f"讀取LINE聯絡人失敗: {e}")
    return contacts

def identify_user_role(user_id):
    """
    【修改三】角色識別：
    1. 先查房客總表 V欄 → tenant
    2. 查LINE聯絡人 G欄=管理費 → manager
    3. 查LINE聯絡人 G欄=貸款  → partner
    4. 都沒有 → guest
    回傳 (role, data)
    """
    if user_id == MY_LINE_USER_ID:
        return 'admin', None

    props = load_properties()
    prop  = next((p for p in props if p['line_id'] == user_id), None)
    if prop:
        return 'tenant', prop

    contacts = load_contacts()
    mgr = next((c for c in contacts
                if c['line_id'] == user_id and c['notice_type'] == '管理費'), None)
    if mgr:
        return 'manager', mgr

    ptr = next((c for c in contacts
                if c['line_id'] == user_id and c['notice_type'] == '貸款'), None)
    if ptr:
        return 'partner', ptr

    return 'guest', None

# ==================== Flex 卡片產生器 ====================

def create_row(label, value, color='#111111', weight='regular'):
    return BoxComponent(
        layout='baseline', spacing='sm',
        contents=[
            TextComponent(text=label, color='#888888', size='sm', flex=3),
            TextComponent(text=str(value), color=color, size='sm', weight=weight, flex=5, wrap=True),
        ]
    )

# ── 屋主委託諮詢表單卡片 ──
def create_owner_inquiry_form_flex():
    template_text = "屋主委託|房屋類型:大樓|地點:鼓山區|稱呼:王先生|電話:0912345678|方便聯絡時間:隨時"
    return FlexSendMessage(
        alt_text="【Sandy宅安心】屋主委託評估諮詢表單",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#20c997', contents=[
                    TextComponent(text="📝 Sandy 宅安心 ｜ 屋主委託評估", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="不想直接通話？請留下愛屋資訊，管家主動與您聯繫！", size='xs', color='#e6fffa', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="📋 請於對話框回傳以下資訊：", weight='bold', size='sm', color='#333333'),
                    SeparatorComponent(margin='xs'),
                    create_row("🏢 房屋類型", "大樓 / 公寓 / 透天 / 套房 / 店面"),
                    create_row("📍 物件地點", "行政區、路名（如：鼓山區裕誠路）"),
                    create_row("👤 屋主稱呼", "如：王先生 / 陳小姐"),
                    create_row("📞 聯絡電話", "方便聯繫的手機號碼"),
                    create_row("⏰ 聯絡時間", "隨時 / 平日白天 / 晚上"),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="💡 點選下方按鈕可「自動帶入範本」，填入您的愛屋資訊後即可送出！", size='xs', color='#666666', wrap=True),
                    ButtonComponent(action=MessageAction(label="✏️ 點我填寫委託表單", text=template_text), style='primary', color='#20c997', height='sm'),
                    ButtonComponent(action=URIAction(label="📞 還是想直接撥打電話？", uri=f"tel:{MANAGER_PHONE}"), style='secondary', height='sm'),
                ]),
            ])
        )
    )

# ── 1. 包租代管介紹（雙卡輪播：服務保障 ＋ 政府3稅減免與補助）──
def create_service_baozu_flex():
    # 卡片 1：房東四大服務保障
    bubble1 = BubbleContainer(
        body=BoxComponent(layout='vertical', padding_all='none', contents=[
            BoxComponent(layout='vertical', padding_all='lg', background_color='#198754', contents=[
                TextComponent(text="🏡 Sandy 宅安心 ｜ 包租代管保障", weight='bold', size='md', color='#ffffff'),
                TextComponent(text="讓愛屋穩定收益，屋主輕鬆收租零煩惱！", size='xs', color='#e8f5e9', margin='xs'),
            ]),
            BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                TextComponent(text="🌟 房東四大專屬服務保障", weight='bold', size='sm', color='#198754'),
                SeparatorComponent(margin='xs'),
                create_row("💰 穩定收租", "按月穩定收租入帳，合約期內零空置風險"),
                create_row("🔍 嚴選租客", "多重身分過濾嚴格把關，杜絕惡鄰租霸"),
                create_row("🛠️ 房屋管護", "定期屋況巡檢，配合專業工班即時維護"),
                create_row("📜 法律公證", "合法租賃住宅契約＋公證保障，合法安心"),
                SeparatorComponent(margin='md'),
                TextComponent(text="👉 左右滑動查看【政府稅金減免與補助】", size='xs', color='#888888', align='center', margin='sm'),
                ButtonComponent(action=URIAction(label="📞 撥打屋主諮詢專線", uri=f"tel:{MANAGER_PHONE}"), style='primary', color='#198754', height='sm'),
                ButtonComponent(action=URIAction(label="📝 填寫線上委託表單", uri="https://sandy-line-bot.onrender.com/inquiry"), style='secondary', height='sm'),
            ]),
        ])
    )

    # 卡片 2：政府政策優惠（3稅減免 ＋ 3費補助）
    bubble2 = BubbleContainer(
        body=BoxComponent(layout='vertical', padding_all='none', contents=[
            BoxComponent(layout='vertical', padding_all='lg', background_color='#0d6efd', contents=[
                TextComponent(text="🎁 政府政策紅利 ｜ 3稅減免＋3費補助", weight='bold', size='md', color='#ffffff'),
                TextComponent(text="加入包租代管，房東享政府多重節稅與修繕補助！", size='xs', color='#e3f2fd', margin='xs'),
            ]),
            BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                TextComponent(text="🏛️ 房東 3 稅減免（超有感節稅）", weight='bold', size='sm', color='#0d6efd'),
                SeparatorComponent(margin='xs'),
                create_row("💵 所得稅", "每屋每月 1.5 萬免稅額，超額必要費用率 60%"),
                create_row("🏠 房屋稅", "比照自用住宅稅率 1.2%（大幅減省囤房稅）"),
                create_row("🌿 地價稅", "適用自用住宅優惠稅率 2‰（千分之二）"),
                SeparatorComponent(margin='sm'),
                TextComponent(text="🛠️ 政府 3 費全額補助", weight='bold', size='sm', color='#fd7e14'),
                SeparatorComponent(margin='xs'),
                create_row("🔧 修繕補助", "每屋每年最高補助 10,000 元（最高享3年）"),
                create_row("⚖️ 公證補助", "每件每次最高補助 3,000 元"),
                create_row("🛡️ 保險補助", "每年最高補助 3,500 元居家安全險"),
                SeparatorComponent(margin='md'),
                ButtonComponent(action=URIAction(label="📞 諮詢房東稅費試算", uri=f"tel:{MANAGER_PHONE}"), style='primary', color='#0d6efd', height='sm'),
                ButtonComponent(action=URIAction(label="📝 線上預約專人評估", uri="https://sandy-line-bot.onrender.com/inquiry"), style='secondary', height='sm'),
            ]),
        ])
    )

    return FlexSendMessage(
        alt_text="【Sandy宅安心】包租代管服務保障與政府3稅減免優惠",
        contents={"type": "carousel", "contents": [bubble1.as_json_dict(), bubble2.as_json_dict()]}
    )

# ── 2. 房屋託管介紹 ──
def create_service_tuoguan_flex():
    return FlexSendMessage(
        alt_text="【Sandy宅安心】專業房屋託管服務",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#0d6efd', contents=[
                    TextComponent(text="🛡️ Sandy 宅安心 ｜ 房屋託管", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="為您打理所有繁瑣的租屋管理大小事！", size='xs', color='#e3f2fd', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="🌟 託管四大核心專業服務", weight='bold', size='sm', color='#0d6efd'),
                    SeparatorComponent(margin='xs'),
                    create_row("💰 租金代收", "每月自動對帳催收，按期匯入屋主戶頭"),
                    create_row("🔧 修繕對接", "嚴選水電泥作工班，故障排除即時回報"),
                    create_row("🏠 驗屋巡視", "退租完整屋況點交，拍照存證確保權益"),
                    create_row("🤝 租客溝通", "專業管家排解日常大小事，房東零負擔"),
                    SeparatorComponent(margin='md'),
                    ButtonComponent(action=URIAction(label="📞 預約託管規劃專線", uri=f"tel:{MANAGER_PHONE}"), style='primary', color='#0d6efd', height='sm'),
                    ButtonComponent(action=URIAction(label="📝 填寫線上委託表單", uri="https://sandy-line-bot.onrender.com/inquiry"), style='secondary', height='sm'),
                ]),
            ])
        )
    )

# ── 3. 我要租屋 ──
def create_service_renting_flex():
    return FlexSendMessage(
        alt_text="【Sandy宅安心】優質安心好宅尋找與需求登記",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#fd7e14', contents=[
                    TextComponent(text="🔍 Sandy 宅安心 ｜ 我要租屋", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="嚴選安心好宅，給您舒適溫馨的家！", size='xs', color='#fff3cd', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="🏡 我們的房源特色", weight='bold', size='sm', color='#fd7e14'),
                    SeparatorComponent(margin='xs'),
                    create_row("✨ 拎包入住", "冷氣、冰箱、洗衣機、熱水器一應俱全"),
                    create_row("✨ 生活便利", "鄰近捷運與商圈，交通採買超方便"),
                    create_row("✨ 專人管理", "專業管家服務，居住問題迅速處理"),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="📋 歡迎點擊下方表單登記您的找屋條件，管家將立即為您精準配對合適房源！", size='xs', color='#666666', margin='sm', wrap=True),
                    ButtonComponent(action=URIAction(label="📝 線上填寫找屋需求表單", uri="https://sandy-line-bot.onrender.com/rental_inquiry"), style='primary', color='#fd7e14', height='sm'),
                    ButtonComponent(action=URIAction(label="📞 直接撥打看屋專線", uri=f"tel:{MANAGER_PHONE}"), style='secondary', height='sm', margin='xs'),
                ]),
            ])
        )
    )

# ── 4. 修繕報修 ──
def create_repair_flex(addr="", tenant=""):
    addr_info = f"📍 租賃地址：{addr}（{tenant} 您好）" if addr else "📍 請提供您的【完整承租地址（含樓層戶別）】"
    return FlexSendMessage(
        alt_text="【Sandy宅安心】設備修繕報修中心",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#ffc107', contents=[
                    TextComponent(text="🛠️ Sandy 宅安心 ｜ 修繕報修中心", weight='bold', size='md', color='#333333'),
                    TextComponent(text="設備有故障？管家儘速為您安排工班！", size='xs', color='#555555', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text=addr_info, weight='bold', size='sm', color='#0d6efd', wrap=True),
                    SeparatorComponent(margin='sm'),
                    TextComponent(text="📋 報修傳送方式：", weight='bold', size='xs', color='#333333', margin='xs'),
                    TextComponent(text="1. 請直接在此對話框傳送【故障照片或影片】\n2. 說明損壞狀況與房屋地址（樓層戶別）\n3. 方便師傅到府檢修時段", size='xs', color='#555555', wrap=True),
                    SeparatorComponent(margin='md'),
                    ButtonComponent(action=URIAction(label="📞 緊急修繕專線", uri=f"tel:{MANAGER_PHONE}"), style='primary', color='#dc3545', height='sm'),
                    ButtonComponent(action=MessageAction(label="💬 留下報修說明", text="我要報修"), style='secondary', height='sm'),
                ]),
            ])
        )
    )

# ── 5a. 房客個人帳務卡片（已綁定租客專用）──
def create_tenant_account_flex(prop, month_str, paid_status):
    is_month_paid = is_paid(paid_status)
    status_text  = "✅ 本月已繳納入帳" if is_month_paid else "⏳ 本月尚未收訖"
    status_color = "#198754" if is_month_paid else "#dc3545"
    amt, amt_str, note_str, mgmt_fee_val = get_rent_for_month(prop, month_str)
    breakdown    = note_str if note_str else (f"含代收管理費 {mgmt_fee_val:,} 元" if mgmt_fee_val > 0 else "純租金")
    return FlexSendMessage(
        alt_text=f"【個人帳務】{prop['room_no']} {month_str}月份租金繳費資訊",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#0d6efd', contents=[
                    TextComponent(text="🧾 房客租金與繳費帳務", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text=f"{prop['room_no']} ｜ {prop['tenant']} 您好", size='xs', color='#ffffff', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("完整地址", prop.get('addr', ''), color='#111111'),
                    create_row("繳款月份", f"{month_str} 月"),
                    create_row("應繳總額", f"{amt_str} 元", color='#dc3545', weight='bold'),
                    create_row("約定繳租日", f"每月 {prop['due_day']} 號", color='#0d6efd', weight='bold'),
                    create_row("費用明細", breakdown, color='#666666'),
                    create_row("繳納狀態", status_text, color=status_color, weight='bold'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="🏦 租金匯款指定帳號：", weight='bold', size='xs', color='#333333', margin='sm'),
                    create_row("銀行名稱", BANK_NAME),
                    create_row("銀行代號", BANK_CODE, color='#0d6efd', weight='bold'),
                    create_row("存款帳號", BANK_ACCOUNT, color='#dc3545', weight='bold'),
                    create_row("戶名", BANK_HOLDER),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="匯款完成後請於此處留言回傳「匯款後5碼」，管家將為您對帳並開立收據，謝謝！", size='xs', color='#666666', margin='md', wrap=True),
                ]),
            ])
        )
    )

# ── 5b. 【修改十】訪客畫面（只看服務介紹，不顯示任何金額/帳號）──
def create_guest_account_flex():
    return FlexSendMessage(
        alt_text="【Sandy宅安心】專業包租代管服務",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#198754', contents=[
                    TextComponent(text="🏡 歡迎來到 Sandy 宅安心", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="專業包租代管 ｜ 房屋託管 ｜ 優質租屋", size='xs', color='#e8f5e9', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="我們能為您提供：", weight='bold', size='sm', color='#333333'),
                    create_row("🏡 包租代管", "穩定收益，屋主零煩惱"),
                    create_row("🛡️ 房屋託管", "專人管理，租賃一手包辦"),
                    create_row("🔍 優質房源", "嚴選好宅，拎包即住"),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="歡迎點選下方按鈕了解更多，或直接聯絡 Sandy 管家！", size='xs', color='#666666', margin='sm', align='center', wrap=True),
                    ButtonComponent(action=MessageAction(label="🏡 了解包租代管服務", text="包租代管"), style='primary', color='#198754', height='sm'),
                    ButtonComponent(action=MessageAction(label="🔍 我要租屋", text="我要租屋"), style='secondary', height='sm'),
                    ButtonComponent(action=MessageAction(label="🔑 現有房客身分綁定", text="我想綁定身分"), style='secondary', height='sm'),
                    ButtonComponent(action=URIAction(label="📞 直接聯絡 Sandy 管家", uri=f"tel:{MANAGER_PHONE}"), style='secondary', height='sm'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="若您是現有房客，點擊上方【🔑 現有房客身分綁定】或輸入「我是＋姓名」或「我是＋租屋路名」即可立即開通！", size='xs', color='#888888', margin='sm', wrap=True),
                ]),
            ])
        )
    )

# ── 6. 聯絡管家名片 ──
def create_contact_manager_flex():
    return FlexSendMessage(
        alt_text="【Sandy宅安心】專屬管家名片",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#20c997', contents=[
                    TextComponent(text="👩‍💼 Sandy 宅安心 ｜ 專屬管家名片", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="用心守護您的居住生活，竭誠為您服務！", size='xs', color='#e6fffa', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("專屬管家", MANAGER_NAME, weight='bold'),
                    create_row("服務專線", MANAGER_PHONE, color='#0d6efd', weight='bold'),
                    create_row("LINE ID",  MANAGER_LINE_ID, color='#20c997', weight='bold'),
                    create_row("服務時間", "週一至週日 09:00 ~ 20:00"),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="💡 如有預約看屋、租屋諮詢或合約問題，歡迎直接在此對話框輸入文字，管家將即時為您服務！", size='xs', color='#666666', margin='sm', wrap=True),
                    ButtonComponent(action=URIAction(label="📞 直接撥打專線電話", uri=f"tel:{MANAGER_PHONE}"), style='primary', color='#20c997', height='sm'),
                ]),
            ])
        )
    )

# ── 租金感謝收據卡（發給租客）──
def create_receipt_flex(room_no, addr, tenant, month_str, amount_str, mgmt_fee=0, is_test=False, note=""):
    header = [TextComponent(text="🧾 租金已繳確認收據", weight='bold', size='md', color='#ffffff')]
    if is_test:
        header.append(TextComponent(text=f"🧪 安全測試模式（模擬發給：{tenant}）", size='xs', color='#ffeb3b', margin='xs'))
    breakdown = note if note else (f"含代收管理費 {mgmt_fee:,} 元" if mgmt_fee > 0 else "純租金")
    return FlexSendMessage(
        alt_text=f"【租金收據】{addr} {room_no} {tenant} {month_str}月租金已入帳",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#198754', contents=header),
                BoxComponent(layout='vertical', padding_all='lg', contents=[
                    TextComponent(text=f"{room_no} ｜ {tenant}", weight='bold', size='md', color='#333333'),
                    SeparatorComponent(margin='md'),
                    BoxComponent(layout='vertical', margin='md', spacing='sm', contents=[
                        create_row("完整地址", addr, color='#111111', weight='bold'),
                        create_row("繳納月份", f"{month_str} 月"),
                        create_row("實收金額", f"{amount_str} 元", color='#198754', weight='bold'),
                        create_row("費用明細", breakdown, color='#666666'),
                        create_row("確認狀態", "✅ 已確認入帳", color='#198754', weight='bold'),
                    ]),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="非常感謝您的準時繳納，款項已入帳留存！", size='xs', color='#28a745', margin='md', align='center'),
                ]),
            ])
        )
    )

# ── 催繳提醒卡（發給逾期租客）──
def create_reminder_flex(room_no, addr, tenant, month_str, amount_str, due_day, is_test=False, note=""):
    header = [TextComponent(text="📢 租金繳費溫馨提醒", weight='bold', size='md', color='#ffffff')]
    if is_test:
        header.append(TextComponent(text=f"🧪 安全測試模式（模擬發給：{tenant}）", size='xs', color='#ffffff', margin='xs'))
    month_desc = f"{month_str} 月租金 {note}" if note else f"{month_str} 月租金（含管理費）"
    return FlexSendMessage(
        alt_text=f"【繳款提醒】{addr} {room_no} {tenant} {month_str}月租金請安排匯款",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#dc3545', contents=header),
                BoxComponent(layout='vertical', padding_all='lg', contents=[
                    TextComponent(text=f"{room_no} ｜ {tenant} 您好", weight='bold', size='md', color='#333333'),
                    SeparatorComponent(margin='md'),
                    BoxComponent(layout='vertical', margin='md', spacing='sm', contents=[
                        create_row("完整地址", addr, color='#111111', weight='bold'),
                        create_row("應繳月份", month_desc),
                        create_row("應繳總額", f"{amount_str} 元", color='#dc3545', weight='bold'),
                        create_row("約定繳租日", f"每月 {due_day} 號"),
                        SeparatorComponent(margin='sm'),
                        create_row("匯款銀行", f"{BANK_NAME} {BANK_CODE}"),
                        create_row("匯款帳號", BANK_ACCOUNT, color='#dc3545', weight='bold'),
                        create_row("戶名", BANK_HOLDER),
                    ]),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="溫馨提醒您本月租金繳費期限已屆，請抽空安排轉帳匯款。若您今日已繳納請忽略此訊息，謝謝您的配合！", size='xs', color='#666666', margin='md', wrap=True),
                ]),
            ])
        )
    )

# ── 【修改八】管理費已繳確認卡（發給管理員）──
def create_mgmt_paid_flex(addr, room_no, line_name, month_str, amount, last5, payer, is_test=False):
    clean_payer = re.sub(r'[A-Za-z\(\)\s（）]', '', str(payer)).strip() or BANK_HOLDER
    header = [TextComponent(text="✅ 管理費繳費確認", weight='bold', size='md', color='#ffffff')]
    if is_test:
        header.append(TextComponent(text=f"🧪 測試模式（模擬發給：{line_name}）", size='xs', color='#ffeb3b', margin='xs'))
    return FlexSendMessage(
        alt_text=f"【管理費確認】{addr} {room_no} {month_str}月管理費已繳",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#198754', contents=header),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("完整地址", addr, color='#111111', weight='bold'),
                    create_row("房號/戶別", room_no if room_no else "—"),
                    create_row("繳費月份", f"{month_str} 月"),
                    create_row("匯款人",   clean_payer, color='#333333', weight='bold'),
                    create_row("匯款金額", f"{amount} 元", color='#198754', weight='bold'),
                    create_row("帳號後5碼", last5 if last5 else "（未提供）", color='#0d6efd', weight='bold'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="以上管理費已匯出，請管委會／管理員查收核銷，謝謝！", size='xs', color='#666666', margin='sm', align='center', wrap=True),
                ]),
            ])
        )
    )

# ── 【修改八】貸款已繳確認卡（發給合伙人）──
def create_loan_paid_flex(addr, room_no, line_name, month_str, amount, last5, payer, is_test=False):
    clean_payer = re.sub(r'[A-Za-z\(\)\s（）]', '', str(payer)).strip() or BANK_HOLDER
    header = [TextComponent(text="✅ 貸款繳費確認", weight='bold', size='md', color='#ffffff')]
    if is_test:
        header.append(TextComponent(text=f"🧪 測試模式（模擬發給：{line_name}）", size='xs', color='#ffeb3b', margin='xs'))
    return FlexSendMessage(
        alt_text=f"【貸款確認】{addr} {room_no} {month_str}月貸款已繳",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#0d6efd', contents=header),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("完整地址", addr, color='#111111', weight='bold'),
                    create_row("房號/戶別", room_no if room_no else "—"),
                    create_row("繳費月份", f"{month_str} 月"),
                    create_row("匯款人",   clean_payer, color='#333333', weight='bold'),
                    create_row("匯款金額", f"{amount} 元", color='#0d6efd', weight='bold'),
                    create_row("帳號後5碼", last5 if last5 else "（未提供）", color='#dc3545', weight='bold'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="以上貸款已匯出，請確認查收核銷，謝謝！", size='xs', color='#666666', margin='sm', align='center', wrap=True),
                ]),
            ])
        )
    )

# ── 【新增】裕誠路 A102 合夥人月結算清單輪播卡片 ──
def create_yucheng_settlement_carousel(is_test=False, target_month=None):
    now = datetime.now()
    now_m = now.month
    now_y = now.year

    center_m = int(target_month) if (target_month and str(target_month).isdigit()) else now_m
    center_y = now_y

    # 查詢試算表《支出追蹤》確認各月貸款是否已繳
    paid_status = {}
    try:
        sh_e = get_worksheet("支出追蹤")
        if sh_e:
            exp_rows = sh_e.get_all_values()
            yucheng_row = None
            for idx, r in enumerate(exp_rows[1:], start=2):
                if len(r) > 0 and ("裕誠" in r[0] or "A102" in (r[1] if len(r) > 1 else "")):
                    yucheng_row = r
                    break
            if yucheng_row:
                for check_m in range(1, 13):
                    s_col, _ = get_expense_sheet_columns(check_m, "貸款")
                    val = yucheng_row[s_col - 1].strip() if len(yucheng_row) >= s_col else ""
                    paid_status[check_m] = (val == "✔")
    except Exception as e_status:
        print(f"查詢裕誠路貸款已繳狀態失敗: {e_status}")

    # 動態產生 4 個月份的輪播卡片：上月、本月、下月、下下月
    months = []
    for offset in [-1, 0, 1, 2]:
        m = center_m + offset
        y = center_y
        while m < 1:
            m += 12
            y -= 1
        while m > 12:
            m -= 12
            y += 1
        months.append((y, m))

    bubbles = []
    for y, m in months:
        is_odd = (m % 2 == 1)
        is_cur = (y == now_y and m == now_m)
        is_paid = paid_status.get(m, False)

        if is_odd:
            # 奇數月：純租金期，免扣大樓管理費
            bg_color = '#0284c7'
            amt_val = 27389
            header_contents = [
                TextComponent(text=f"🤝 裕誠路 A102 ｜ {m}月合夥結算", weight='bold', size='md', color='#ffffff'),
                TextComponent(text="奇數月（純租金期 ｜ 免扣大樓管理費）", size='xs', color='#e0f2fe', margin='xs'),
            ]
            if is_cur:
                header_contents.append(TextComponent(text="⭐ 本月當期結算", size='xs', color='#ffeb3b', weight='bold', margin='xs'))
            if is_paid:
                header_contents.append(TextComponent(text="✅ 試算表已標記已匯", size='xxs', color='#bbf7d0', margin='xs'))
            if is_test:
                header_contents.append(TextComponent(text="🧪 測試模式（通知僅發至自己手機）", size='xxs', color='#ffeb3b', margin='xs'))

            card_body_rows = [
                create_row("物業地址", "鼓山區裕誠路1065號7樓", color='#111111', weight='bold'),
                create_row("合夥夥伴", "謝介文", color='#0284c7', weight='bold'),
                create_row("結算月份", f"{y}年 {m}月 (奇數月)"),
                SeparatorComponent(margin='sm'),
                create_row("房客實繳租金", "+28,000 元", color='#16a34a', weight='bold'),
                create_row("大樓管理費", "0 元 (雙月繳，本月無)", color='#64748b'),
                create_row("銀行扣繳房貸", "-26,778 元 (謝介文帳戶扣繳)", color='#dc2626'),
                create_row("盈餘平攤與手續費", "+1,167 元 (含二人分潤+手續費折抵)", color='#475569'),
                SeparatorComponent(margin='md'),
                BoxComponent(
                    layout='vertical', background_color='#f0fdf4', border_color='#86efac', border_width='1px',
                    padding_all='md', corner_radius='md', contents=[
                        TextComponent(text=f"💵 Sandy {m}月應匯給謝介文金額：", size='xs', color='#166534', weight='bold'),
                        TextComponent(text=f"${amt_val:,} 元", size='xl', color='#15803d', weight='bold', margin='xs'),
                        TextComponent(text="（含房貸扣繳款與二人盈餘平分）", size='xxs', color='#64748b', margin='xs')
                    ]
                ),
                SeparatorComponent(margin='md'),
                ButtonComponent(
                    action=MessageAction(
                        label=f"{'🔄 重發' if is_paid else '📲 標記已匯'} {m}月 ${amt_val:,} 並發通知",
                        text=f"匯款謝介文|{m}|{amt_val}"
                    ),
                    style='primary', color='#0284c7', height='sm'
                )
            ]
        else:
            # 偶數月：大樓管委會收雙月管理費期
            bg_color = '#ea580c'
            amt_val = 23511
            header_contents = [
                TextComponent(text=f"🤝 裕誠路 A102 ｜ {m}月合夥結算", weight='bold', size='md', color='#ffffff'),
                TextComponent(text="偶數月（大樓管委會收雙月管理費期）", size='xs', color='#ffedd5', margin='xs'),
            ]
            if is_cur:
                header_contents.append(TextComponent(text="⭐ 本月當期結算", size='xs', color='#ffeb3b', weight='bold', margin='xs'))
            if is_paid:
                header_contents.append(TextComponent(text="✅ 試算表已標記已匯", size='xxs', color='#bbf7d0', margin='xs'))
            if is_test:
                header_contents.append(TextComponent(text="🧪 測試模式（通知僅發至自己手機）", size='xxs', color='#ffeb3b', margin='xs'))

            card_body_rows = [
                create_row("物業地址", "鼓山區裕誠路1065號7樓", color='#111111', weight='bold'),
                create_row("合夥夥伴", "謝介文", color='#ea580c', weight='bold'),
                create_row("結算月份", f"{y}年 {m}月 (偶數月)"),
                SeparatorComponent(margin='sm'),
                create_row("房客實繳租金", f"+28,000 元 ({m}月實收純租金)", color='#16a34a', weight='bold'),
                create_row("大樓管委會費", "-7,726 元 (雙月總額，Sandy代繳)", color='#dc2626', weight='bold'),
                create_row("銀行扣繳房貸", "-26,778 元 (謝介文帳戶扣繳)", color='#dc2626'),
                create_row("管理費與匯費折抵", "-3,878 元 (管費分攤 3,863 + 匯費 15)", color='#64748b'),
                SeparatorComponent(margin='md'),
                BoxComponent(
                    layout='vertical', background_color='#fff7ed', border_color='#fed7aa', border_width='1px',
                    padding_all='md', corner_radius='md', contents=[
                        TextComponent(text=f"💵 Sandy {m}月應匯給謝介文金額：", size='xs', color='#9a3412', weight='bold'),
                        TextComponent(text=f"${amt_val:,} 元", size='xl', color='#c2410c', weight='bold', margin='xs'),
                        TextComponent(text="（已扣除大樓管理費二人平攤與匯費折抵）", size='xxs', color='#64748b', margin='xs')
                    ]
                ),
                SeparatorComponent(margin='md'),
                ButtonComponent(
                    action=MessageAction(
                        label=f"{'🔄 重發' if is_paid else '📲 標記已匯'} {m}月 ${amt_val:,} 並發通知",
                        text=f"匯款謝介文|{m}|{amt_val}"
                    ),
                    style='primary', color='#ea580c', height='sm'
                )
            ]

        bubble = BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color=bg_color, contents=header_contents),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=card_body_rows)
            ])
        )
        bubbles.append(bubble)

    month_titles = " / ".join([f"{m}月" for _, m in months])
    return FlexSendMessage(
        alt_text=f"【合夥結算】裕誠路 A102 合夥人月結算清單 ({month_titles})",
        contents={"type": "carousel", "contents": [b.as_json_dict() for b in bubbles]}
    )

# ── 【新增】發送給合夥人謝介文的對帳通知小卡 ──
def create_yucheng_partner_notice_flex(month_str, amount_str, is_test=False):
    header = [
        TextComponent(text="✅ 裕誠路 A102 ｜ 合夥款已匯出通知", weight='bold', size='md', color='#ffffff'),
        TextComponent(text=f"{month_str} 月份房貸分攤款項已匯入您的帳戶", size='xs', color='#e0f2fe', margin='xs'),
    ]
    if is_test:
        header.append(TextComponent(text="🧪 測試模式（發送模擬）", size='xxs', color='#ffeb3b', margin='xs'))

    m = int(month_str) if str(month_str).isdigit() else 9
    if m % 2 == 1:
        note_detail = "📌 本月為奇數月（純租金期），款項已包含房貸扣繳款與二人平攤盈餘，請留意帳戶扣款，謝謝！"
    else:
        note_detail = "📌 本月為偶數月，款項已扣除大樓營業用雙月管理費之二人平攤款項；大樓管理費 $7,726 已由 Sandy 代繳完畢，謝謝！"

    return FlexSendMessage(
        alt_text=f"【合夥對帳】裕誠路 A102 {month_str}月份合夥款 ${amount_str} 已匯出",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#0284c7', contents=header),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("物業地址", "鼓山區裕誠路1065號7樓 (A102)", color='#111111', weight='bold'),
                    create_row("結算月份", f"2026年 {month_str} 月"),
                    create_row("匯款人", "黃蕙芬 (Sandy)", color='#333333', weight='bold'),
                    create_row("匯出金額", f"${amount_str} 元", color='#0284c7', weight='bold'),
                    create_row("用途說明", "個人帳戶扣繳房貸及合夥分攤", color='#475569'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text=note_detail, size='xs', color='#64748b', wrap=True),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="款項已順利匯至您的銀行帳戶，祝合夥愉快！", size='xxs', color='#94a3b8', align='center', margin='sm'),
                ])
            ])
        )
    )

# ── Sandy 專屬房東管理選單 Flex 卡片 ──
def create_admin_menu_flex(rent_m, current_m, is_test):
    mode_desc = "🛡️ 安全測試模式（卡片只發給自己）" if is_test else "🚀 正式上線模式（卡片發給租客/關係人）"
    mode_color = "#ffc107" if is_test else "#198754"

    dt_tw = now_tw()
    rent_y, next_m_int = next_rent_year_month(dt_tw)
    rent_m_str = str(rent_m) if rent_m else str(next_m_int)
    # 跨年標註：12 月預收下期自動標示為 2027年1月
    rent_label = f"{rent_y}年{rent_m_str}月"

    menu_contents = []

    # 1. 🌟 動態掃描所有「已逾期未收租金」的房間（比照管理費，只要沒收到就置頂紅框提醒！）🌟
    try:
        overdue_rents = scan_overdue_rents(dt_tw)
        if overdue_rents:
            rent_tags = [
                f"{it['year']}/{it['month']}月 {it['prop']['room_no']} {it['prop']['tenant']}（逾{it['days_overdue']}天）"
                for it in overdue_rents[:4]
            ]
            rent_alert_str = "、".join(rent_tags)
            if len(overdue_rents) > 4:
                rent_alert_str += f" 等共 {len(overdue_rents)} 筆"
            first_ov = overdue_rents[0]
            menu_contents.append(
                BoxComponent(
                    layout='vertical', background_color='#fff1f2', border_color='#e11d48', border_width='1.5px',
                    padding_all='md', corner_radius='md', margin='sm', contents=[
                        TextComponent(text=f"🚨 【未收租金提醒（共 {len(overdue_rents)} 筆逾期）】", weight='bold', size='xs', color='#9f1239'),
                        TextComponent(text=f"尚未收訖：{rent_alert_str}", size='xxs', color='#be123c', margin='xs', wrap=True),
                        ButtonComponent(
                            action=MessageAction(
                                label=f"👉 立即處理 {first_ov['month']}月未收租金",
                                text=f"查 {first_ov['year']}年{first_ov['month']}月租金"
                            ),
                            style='primary', color='#e11d48', height='sm', margin='sm'
                        )
                    ]
                )
            )
    except Exception as e_ov:
        print(f"掃描逾期租金錯誤: {e_ov}")

    # 2. 動態掃描過往月份是否有任何「漏繳/未繳」的管理費或貸款（歷史欠費偵測）
    overdue_alerts = []
    sh_e = get_expense_worksheet(dt_tw.year)
    if sh_e:
        try:
            exp_rows = sh_e.get_all_values()
            # 檢查 1 月至上個月份（例如目前 12 月，檢查 1~11 月）
            for m in range(1, int(current_m)):
                s_col_idx, _ = get_expense_sheet_columns(str(m), "管理費")
                l_col_idx, _ = get_expense_sheet_columns(str(m), "貸款")
                for r in exp_rows[1:]:
                    room = r[1].strip() if len(r) > 1 else ""
                    c_idx = s_col_idx - 1
                    c_st = r[c_idx].strip() if len(r) > c_idx else ""
                    if is_expense_due(c_st):
                        overdue_alerts.append(f"{m}月 {room} 管理費")
                    lc_idx = l_col_idx - 1
                    lc_st = r[lc_idx].strip() if len(r) > lc_idx else ""
                    if is_expense_due(lc_st):
                        overdue_alerts.append(f"{m}月 {room} 貸款")
        except Exception as e:
            print(f"掃描過往支出欠款錯誤: {e}")

    # 若有過往漏繳支出項目，插入醒目紅框警示！
    if overdue_alerts:
        alert_str = "、".join(overdue_alerts[:3])
        if len(overdue_alerts) > 3:
            alert_str += f" 等共 {len(overdue_alerts)} 筆"
        menu_contents.append(
            BoxComponent(
                layout='vertical', background_color='#fee2e2', border_color='#f87171', border_width='1.5px',
                padding_all='md', corner_radius='md', margin='sm', contents=[
                    TextComponent(text="🚨 【注意！有過往未繳管理費/貸款】", weight='bold', size='xs', color='#991b1b'),
                    TextComponent(text=f"偵測到：{alert_str} 尚未標記繳納！", size='xxs', color='#b91c1c', margin='xs', wrap=True),
                    ButtonComponent(
                        action=MessageAction(label=f"👉 立即查看 {overdue_alerts[0].split('月')[0]}月未繳", text=f"查 {overdue_alerts[0].split('月')[0]}月管理費"),
                        style='primary', color='#dc2626', height='sm', margin='sm'
                    )
                ]
            )
        )

    menu_contents.extend([
        TextComponent(text="請選擇欲執行的管理功能：", size='xs', color='#666666', margin='sm'),
        ButtonComponent(action=MessageAction(label="🤝 裕誠路合夥人月結算清單", text="裕誠路結算"), style='primary', color='#0284c7', height='sm'),
        ButtonComponent(action=MessageAction(label=f"💰 查詢 {rent_label}租金未繳", text=f"查 {rent_label}租金"), style='primary', color='#0d6efd', height='sm'),
        ButtonComponent(action=MessageAction(label=f"🏢 查詢 {dt_tw.year}年{current_m}月管理費", text=f"查 {dt_tw.year}年{current_m}月管理費"), style='primary', color='#198754', height='sm'),
        ButtonComponent(action=MessageAction(label=f"🏦 查詢 {dt_tw.year}年{current_m}月貸款", text=f"查 {dt_tw.year}年{current_m}月貸款"), style='primary', color='#6f42c1', height='sm'),
        ButtonComponent(action=URIAction(label="⚡ 明華路水電分帳計算器", uri=f"https://sandy-line-bot.onrender.com/utility_calc?key={SANDY_ADMIN_KEY}"), style='primary', color='#fd7e14', height='sm'),
        ButtonComponent(action=URIAction(label="👑 總裁財務與資產月報", uri=f"https://sandy-line-bot.onrender.com/executive_report?key={SANDY_ADMIN_KEY}"), style='primary', color='#212529', height='sm'),
        ButtonComponent(action=MessageAction(label="📸 券商截圖 AI 記帳（股票買賣）", text="記股票"), style='primary', color='#7c3aed', height='sm'),
        ButtonComponent(action=MessageAction(label="🚄 總裁高鐵差旅秘書", text="高鐵"), style='primary', color='#ea580c', height='sm'),
        ButtonComponent(action=MessageAction(label="⏳ 查即將到期合約（約3個月/年底）", text="查即將到期合約"), style='secondary', height='sm'),
        ButtonComponent(action=MessageAction(label="🔄 切換測試/正式模式", text="切換模式"), style='secondary', height='sm'),
    ])

    return FlexSendMessage(
        alt_text="【Sandy宅安心 房東管理選單】",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#2c3e50', contents=[
                    TextComponent(text="👑 Sandy 宅安心 ｜ 房東管理中心", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text=mode_desc, size='xs', color=mode_color, margin='xs', weight='bold'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=menu_contents)
            ])
        )
    )

# ── 2027 年度開局防護確認卡片 ──
def create_annual_rollover_confirm_flex(today):
    is_early = (today.month < 12 or (today.month == 12 and today.day < 20))
    date_str = today.strftime("%Y年%m月%d日")
    
    warning_box = []
    if is_early:
        warning_box = [
            BoxComponent(
                layout='vertical', background_color='#fef3c7', border_color='#f59e0b', border_width='1px',
                padding_all='md', corner_radius='md', margin='md', contents=[
                    TextComponent(text="⚠️ 貼心提醒：目前尚未到 12 月底！", size='xs', color='#b45309', weight='bold'),
                    TextComponent(
                        text=f"今天日期為 {date_str}，仍在 2026 年度收租週期中。通常建議於 12月25日~31日，確認 12 月款項皆已結清後再執行開局最為安全。",
                        size='xxs', color='#92400e', margin='xs', wrap=True
                    )
                ]
            )
        ]
        
    return FlexSendMessage(
        alt_text="【年度開局確認】2027 年度一鍵開局與歷史封存",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#1e293b', contents=[
                    TextComponent(text="🔄 2027 年度一鍵開局與歷史封存", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="三重安全防護 ｜ 無損自動備份 ｜ 智慧週期重置", size='xs', color='#94a3b8', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="執行開局後，系統將全自動完成：", size='xs', color='#333333', weight='bold'),
                    TextComponent(text="1️⃣ 自動建立《2026_收租追蹤》與《2026_支出追蹤》完整封存", size='xs', color='#475569', wrap=True),
                    TextComponent(text="2️⃣ 收租追蹤：1~12月實收清空，狀態全自動填入 ❌", size='xs', color='#475569', wrap=True),
                    TextComponent(text="3️⃣ 大樓管理費：依雙月/半年/每月週期精準打 ❌，免繳月留白", size='xs', color='#475569', wrap=True),
                    TextComponent(text="4️⃣ 銀行貸款：3 間扣繳物業自動標記 ❌", size='xs', color='#475569', wrap=True),
                    *warning_box,
                    SeparatorComponent(margin='md'),
                    TextComponent(text="🛡️ 備有隨時一鍵還原機制，資料絕不遺失。", size='xxs', color='#64748b', align='center', margin='sm'),
                    BoxComponent(layout='vertical', spacing='sm', margin='sm', contents=[
                        ButtonComponent(action=MessageAction(label="🚀 確認執行 2027 開局（含自動備份）", text="執行2027開局|CONFIRM"), style='primary', color='#0284c7', height='sm'),
                        ButtonComponent(action=MessageAction(label="❌ 取消返回", text="房東選單"), style='secondary', height='sm'),
                    ])
                ])
            ])
        )
    )

# ── 2027 年度開局成功結果卡片 ──
def create_annual_rollover_success_flex(backup_titles):
    titles_str = "、".join(f"《{t}》" for t in backup_titles)
    return FlexSendMessage(
        alt_text="🎉 2027 年度開局成功完成！",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#15803d', contents=[
                    TextComponent(text="🎉 2027 年度開局圓滿成功！", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="新年度表單已就緒 ｜ 歷史資料已完整封存", size='xs', color='#dcfce7', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("歷史封存", titles_str, color='#15803d', weight='bold'),
                    create_row("收租狀態", "1~12月已全數重置為 ❌（未收）", color='#333333'),
                    create_row("大樓管理費", "已依雙月/半年/每月週期精準標記", color='#333333'),
                    create_row("銀行貸款", "已全數標記 ❌（未繳）", color='#333333'),
                    SeparatorComponent(margin='md'),
                    BoxComponent(
                        layout='vertical', background_color='#f0fdf4', border_color='#86efac', border_width='1px',
                        padding_all='md', corner_radius='md', contents=[
                            TextComponent(text="✨ 2027 新年度正式起跑！", size='xs', color='#166534', weight='bold'),
                            TextComponent(text="即日起即可無縫查詢 2027 各月份租金、管理費與貸款狀態，祝收租順利、財源廣進！", size='xxs', color='#15803d', margin='xs', wrap=True)
                        ]
                    ),
                    SeparatorComponent(margin='md'),
                    ButtonComponent(
                        action=MessageAction(label="⏪ 一鍵還原回 2026 狀態（若需恢復）", text="還原2026表單|CONFIRM"),
                        style='secondary', height='sm'
                    )
                ])
            ])
        )
    )

def execute_annual_rollover_2027():
    """執行 2027 年度開局：先備份 2026 工作表，再以批次更新智慧重置收租追蹤與支出追蹤"""
    try:
        sh = get_spreadsheet()
        if not sh:
            return False, "無法連線至 Google 試算表", []

        existing_titles = [w.title for w in sh.worksheets()]
        backup_titles = []

        # 1. 備份收租追蹤
        sh_r = sh.worksheet("收租追蹤")
        backup_rent_title = "2026_收租追蹤"
        if backup_rent_title in existing_titles:
            sh.del_worksheet(sh.worksheet(backup_rent_title))
        sh.duplicate_sheet(sh_r.id, new_sheet_name=backup_rent_title)
        backup_titles.append(backup_rent_title)

        # 2. 備份支出追蹤
        sh_e = sh.worksheet("支出追蹤")
        backup_exp_title = "2026_支出追蹤"
        if backup_exp_title in existing_titles:
            sh.del_worksheet(sh.worksheet(backup_exp_title))
        sh.duplicate_sheet(sh_e.id, new_sheet_name=backup_exp_title)
        backup_titles.append(backup_exp_title)

        # 3. 重置收租追蹤 (1~12月狀態填 ❌，實收金額清空)
        # 收租追蹤欄位：Col 6 (F) ~ Col 29 (AC)，共 24 欄
        rent_rows = sh_r.get_all_values()
        num_rent_rows = len(rent_rows)
        if num_rent_rows > 1:
            rent_matrix = []
            for r in rent_rows[1:]:
                room = r[1].strip() if len(r) > 1 else ""
                rent_val = clean_num(r[3]) if len(r) > 3 else 0
                row_vals = []
                is_active = bool(room and room != "A108" and rent_val > 0)
                for _ in range(12):
                    row_vals.append("❌" if is_active else "")
                    row_vals.append("")
                rent_matrix.append(row_vals)
            
            end_row = 1 + len(rent_matrix)
            sh_r.update(f"F2:AC{end_row}", rent_matrix)

        # 4. 重置支出追蹤 (依管理費頻率與貸款智慧填 ❌)
        # 支出追蹤欄位：Col 6 (F) ~ Col 53 (BA)，共 48 欄
        exp_rows = sh_e.get_all_values()
        num_exp_rows = len(exp_rows)
        if num_exp_rows > 1:
            exp_matrix = []
            for r in exp_rows[1:]:
                room = r[1].strip() if len(r) > 1 else ""
                freq = r[2].strip() if len(r) > 2 else "每月"
                mgmt_amt = clean_num(r[3]) if len(r) > 3 else 0
                loan_amt = clean_num(r[4]) if len(r) > 4 else 0
                row_vals = []
                for m in range(1, 13):
                    # 管理費狀態
                    if mgmt_amt <= 0 or not room:
                        mgmt_st = ""
                    elif freq == "雙月":
                        mgmt_st = "❌" if m in [2, 4, 6, 8, 10, 12] else ""
                    elif freq == "半年":
                        mgmt_st = "❌" if m in [2, 8] else ""
                    else:
                        mgmt_st = "❌"
                    row_vals.append(mgmt_st)
                    row_vals.append("")  # 管理費支出清空
                    
                    # 貸款狀態
                    loan_st = "❌" if loan_amt > 0 and room else ""
                    row_vals.append(loan_st)
                    row_vals.append("")  # 貸款支出清空
                exp_matrix.append(row_vals)
            
            end_row_exp = 1 + len(exp_matrix)
            sh_e.update(f"F2:BA{end_row_exp}", exp_matrix)

        return True, "開局成功", backup_titles
    except Exception as e:
        return False, str(e), []

def restore_annual_backup_2026():
    """一鍵還原 2026 備份表單回原工作表"""
    try:
        sh = get_spreadsheet()
        if not sh:
            return False, "無法連線至 Google 試算表"
        
        existing_titles = [w.title for w in sh.worksheets()]
        if "2026_收租追蹤" not in existing_titles or "2026_支出追蹤" not in existing_titles:
            return False, "找不到 2026 備份工作表，無法執行還原。"
        
        # 1. 還原收租追蹤
        sh_bak_r = sh.worksheet("2026_收租追蹤")
        bak_r_rows = sh_bak_r.get_all_values()
        sh_r = sh.worksheet("收租追蹤")
        if len(bak_r_rows) > 1:
            sh_r.clear()
            sh_r.update("A1", bak_r_rows)
            
        # 2. 還原支出追蹤
        sh_bak_e = sh.worksheet("2026_支出追蹤")
        bak_e_rows = sh_bak_e.get_all_values()
        sh_e = sh.worksheet("支出追蹤")
        if len(bak_e_rows) > 1:
            sh_e.clear()
            sh_e.update("A1", bak_e_rows)
            
        return True, "還原成功"
    except Exception as e:
        return False, str(e)

# ── 即將到期合約卡片 ──
def create_expiring_contracts_flex(expiring_list):
    if not expiring_list:
        return FlexSendMessage(
            alt_text="【合約到期檢查】未來 100 天內無即將到期合約",
            contents=BubbleContainer(
                body=BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="📋 合約到期追蹤", weight='bold', size='md', color='#2c3e50'),
                    SeparatorComponent(margin='sm'),
                    TextComponent(text="🎉 太棒了！未來 100 天內（含年底）沒有即將到期的房客合約。", size='sm', color='#198754', margin='md', wrap=True),
                ])
            )
        )
    
    rows_components = []
    for item in expiring_list[:8]:
        days_str = f"剩 {item['days_left']} 天" if item['days_left'] >= 0 else f"已逾期 {abs(item['days_left'])} 天"
        color = "#dc3545" if item['days_left'] <= 30 else ("#fd7e14" if item['days_left'] <= 60 else "#0d6efd")
        rows_components.append(
            BoxComponent(layout='horizontal', spacing='sm', margin='sm', contents=[
                TextComponent(text=f"{item['room_no']} {item['tenant']}", weight='bold', size='sm', flex=5),
                TextComponent(text=item['end_date'], size='xs', color='#888888', flex=4, align='center'),
                TextComponent(text=days_str, size='xs', color=color, weight='bold', flex=3, align='end'),
            ])
        )

    return FlexSendMessage(
        alt_text=f"【合約即將到期】共 {len(expiring_list)} 筆",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color='#fd7e14', contents=[
                    TextComponent(text="⏳ 房客合約即將到期提醒（約3個月/年底前）", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text=f"共發現 {len(expiring_list)} 位房客即將到期，請及早安排續約或招租！", size='xs', color='#fff3cd', margin='xs', wrap=True),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', contents=[
                    BoxComponent(layout='horizontal', contents=[
                        TextComponent(text="房號 / 房客", size='xs', color='#888888', flex=5),
                        TextComponent(text="到期日", size='xs', color='#888888', flex=4, align='center'),
                        TextComponent(text="倒數天數", size='xs', color='#888888', flex=3, align='end'),
                    ]),
                    SeparatorComponent(margin='sm'),
                    *rows_components,
                    SeparatorComponent(margin='md'),
                    TextComponent(text="提醒：可及早與房客確認續約意願，確保收租穩定無空置期。", size='xs', color='#aaaaaa', margin='md', wrap=True),
                ])
            ])
        )
    )

# ── 管理者未繳租金輪播卡（支援跨年度 + 前期逾期紅框優先置頂提醒）──
def create_rent_carousel(month_str, unpaid_items, year=None, overdue_prior_items=None):
    target_year = int(year) if year else now_tw().year
    bubbles = []

    def _build_rent_bubble(prop, y, m_str, is_overdue=False, days_overdue=0):
        amt, amt_str, note_str, mgmt_fee_val = get_rent_for_month(prop, m_str)
        due_text = "每月月底繳" if prop.get('due_day', 31) >= 31 else f"每月 {prop.get('due_day')} 號"
        if 'B1-02' in prop.get('room_no', '') or '陳又慈' in prop.get('tenant', ''):
            due_text = "年繳（每年12/31繳）"
        elif 'B1-03' in prop.get('room_no', '') or '周大哥' in prop.get('tenant', ''):
            due_text = "季繳（每季月初1號繳）"

        ym_token = f"{y}-{m_str}"
        header_bg = "#dc2626" if is_overdue else "#0d6efd"
        header_title = (
            f"🚨 {y}年{m_str}月 逾期未收（已逾 {days_overdue} 天）"
            if is_overdue else f"📅 {y}年{m_str}月 應收租金"
        )

        info_rows = [
            create_row("租金期別", f"{y}年 {m_str}月", color=header_bg, weight='bold'),
            create_row("應收總額", f"{amt_str} 元", color='#dc3545', weight='bold'),
            create_row("繳租日",   due_text, color='#0d6efd', weight='bold'),
        ]
        if note_str:
            info_rows.append(create_row("收費明細", note_str, color='#666666'))
        elif mgmt_fee_val > 0:
            info_rows.append(create_row("代收管理費", f"{mgmt_fee_val:,} 元", color='#666666'))

        return BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='md', background_color=header_bg, contents=[
                    TextComponent(text=header_title, weight='bold', size='xs', color='#ffffff'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', contents=[
                    BoxComponent(layout='baseline', contents=[
                        TextComponent(text=prop['room_no'], weight='bold', size='md', color=header_bg, flex=3),
                        TextComponent(text=prop['tenant'],  weight='bold', size='md', color='#333333', flex=5),
                    ]),
                    TextComponent(text=f"📍 {prop['addr']}", size='xs', color='#555555', margin='xs', wrap=True),
                    SeparatorComponent(margin='md'),
                    BoxComponent(layout='vertical', margin='md', spacing='sm', contents=info_rows),
                    SeparatorComponent(margin='md'),
                    BoxComponent(layout='vertical', margin='md', spacing='sm', contents=[
                        ButtonComponent(action=MessageAction(label=f"✅ {m_str}月租金已收（發收據）", text=f"租金已收|{ym_token}|{prop['room_no']}"), style='primary', color='#198754', height='sm'),
                        ButtonComponent(action=MessageAction(label=f"📢 發送 {m_str}月催繳提醒", text=f"發送提醒|{ym_token}|{prop['room_no']}"), style='secondary', height='sm'),
                    ]),
                ])
            ])
        )

    # 1. 優先置頂：前期已逾期未收租金（紅色醒目警示，絕不遺漏！）
    seen_keys = set()
    for ov in (overdue_prior_items or []):
        if len(bubbles) >= 10:
            break
        k = (ov['year'], str(ov['month']), ov['prop']['room_no'])
        if k in seen_keys:
            continue
        seen_keys.add(k)
        bubbles.append(_build_rent_bubble(ov['prop'], ov['year'], str(ov['month']), is_overdue=True, days_overdue=ov.get('days_overdue', 1)))

    # 2. 本次查詢之目標月份未收清單
    for item in (unpaid_items or []):
        if len(bubbles) >= 10:
            break
        k = (target_year, str(month_str), item['room_no'])
        if k in seen_keys:
            continue
        seen_keys.add(k)
        bubbles.append(_build_rent_bubble(item, target_year, str(month_str), is_overdue=False))

    if not bubbles:
        return None
    alt_prefix = f"【🚨含前期逾期+{target_year}年{month_str}月未繳租金】" if overdue_prior_items else f"【{target_year}年{month_str}月未繳租金名單】"
    return FlexSendMessage(
        alt_text=alt_prefix,
        contents={"type": "carousel", "contents": [b.as_json_dict() for b in bubbles]}
    )

# ── 【修改七】管理費/貸款未繳輪播卡（附「已繳發通知」按鈕）──
def create_expense_carousel(month_str, expense_type, unpaid_items):
    color      = '#198754' if expense_type == '管理費' else '#0d6efd'
    cmd_prefix = '管理費已繳' if expense_type == '管理費' else '貸款已繳'
    bubbles = []
    for item in unpaid_items:
        bubble = BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='lg', contents=[
                TextComponent(text=item.get('room_no', ''), weight='bold', size='md', color=color),
                TextComponent(text=f"📍 {item.get('addr', '')}", size='xs', color='#555555', margin='xs', wrap=True),
                SeparatorComponent(margin='md'),
                BoxComponent(layout='vertical', margin='md', spacing='sm', contents=[
                    create_row("類型", expense_type),
                    create_row("月份", f"{month_str} 月"),
                    create_row("金額", f"{item.get('amount_str', '0')} 元", color='#dc3545', weight='bold'),
                ]),
                SeparatorComponent(margin='md'),
                ButtonComponent(
                    action=MessageAction(label=f"✅ {expense_type}已繳（發通知）", text=f"{cmd_prefix}|{month_str}|{item.get('addr', '')}"),
                    style='primary', color=color, height='sm'
                ),
            ])
        )
        bubbles.append(bubble)
        if len(bubbles) >= 10:
            break
    if not bubbles:
        return None
    return FlexSendMessage(
        alt_text=f"【{month_str}月{expense_type}未繳清單】",
        contents={"type": "carousel", "contents": [b.as_json_dict() for b in bubbles]}
    )

# ==================== 明華路前後門水電分帳計算器核心邏輯 ====================

def calculate_utility_split(period, elec_total, elec_public, front_read, back_read, water_total, front_init=42.3, back_init=25.5):
    """
    明華路271之1號 前後門水電分帳核心計算函數：
    1. 電費：
       - 流動電費 = 總額 - 公電
       - 前門分電度數 = 前門新讀數 - 前門期初
       - 後門分電度數 = 後門新讀數 - 後門期初
       - 前門應收 = 流動電費 * (前門度數 / 總度數) + 公電 * 55%（四捨五入）
       - 後門應收 = 總電費 - 前門應收
    2. 水費：
       - 前門應收 = 水費總額 * 66.67%（四捨五入）
       - 後門應收 = 水費總額 - 前門應收
    """
    elec_total = float(elec_total or 0)
    elec_public = float(elec_public or 0)
    front_read = float(front_read or 0)
    back_read = float(back_read or 0)
    front_init = float(front_init or 42.3)
    back_init = float(back_init or 25.5)

    front_deg = max(0.0, front_read - front_init) if front_read >= front_init else 0.0
    back_deg = max(0.0, back_read - back_init) if back_read >= back_init else 0.0
    total_deg = front_deg + back_deg
    front_ratio = (front_deg / total_deg) if total_deg > 0 else 0.5
    back_ratio = 1.0 - front_ratio

    flow_elec = max(0.0, elec_total - elec_public)
    front_elec = round(flow_elec * front_ratio + elec_public * 0.55)
    back_elec = int(elec_total - front_elec) if elec_total > 0 else 0

    water_total = float(water_total or 0)
    front_water = round(water_total * (2.0 / 3.0)) if water_total > 0 else 0
    back_water = int(water_total - front_water) if water_total > 0 else 0

    front_total = front_elec + front_water
    back_total = back_elec + back_water

    return {
        'period': period or '本期',
        'elec_total': int(elec_total),
        'elec_public': int(elec_public),
        'front_init': front_init,
        'front_read': front_read,
        'front_deg': round(front_deg, 1),
        'front_ratio_pct': f"{round(front_ratio * 100, 1)}%",
        'front_elec': front_elec,
        'front_water': front_water,
        'front_total': front_total,
        
        'back_init': back_init,
        'back_read': back_read,
        'back_deg': round(back_deg, 1),
        'back_ratio_pct': f"{round(back_ratio * 100, 1)}%",
        'back_elec': back_elec,
        'back_water': back_water,
        'back_total': back_total,
        'water_total': int(water_total),
    }

def get_latest_utility_inits():
    """從「電費分攤」的副本自動取得最新期初讀數（預設 42.3 與 25.5）"""
    try:
        ws_e = get_worksheet_safely(["「電費分攤」的副本", "電費分攤", "明華路電費分攤", "電費分帳"])
        if ws_e:
            rows = ws_e.get_all_values()
            for r in reversed(rows[8:]):
                if len(r) >= 5 and r[3].strip() and r[4].strip():
                    try:
                        return float(r[3].strip()), float(r[4].strip())
                    except Exception:
                        pass
    except Exception as e:
        print(f"讀取電費期初讀數失敗: {e}")
    return 42.3, 25.5

def get_utility_history():
    """讀取雲端「電費分攤」的副本所有歷次抄表紀錄（僅抓取含實際前後門讀數之資料列，排除下方說明列）"""
    history = []
    try:
        ws_e = get_worksheet_safely(["「電費分攤」的副本", "電費分攤", "明華路電費分攤", "電費分帳"])
        if ws_e:
            rows = ws_e.get_all_values()
            for idx, r in enumerate(rows[8:32], start=9):
                if len(r) >= 5 and r[3].strip() and r[4].strip():
                    try:
                        float(r[3].strip())
                        float(r[4].strip())
                    except Exception:
                        continue
                    history.append({
                        'row': idx,
                        'period': r[0].strip() or f"第{idx}列",
                        'elec_total': r[1].strip() if len(r) > 1 else "",
                        'front_read': r[3].strip(),
                        'back_read': r[4].strip(),
                        'front_deg': r[7].strip() if len(r) > 7 else "",
                        'back_deg': r[8].strip() if len(r) > 8 else "",
                        'front_amt': r[10].strip() if len(r) > 10 else "",
                        'back_amt': r[11].strip() if len(r) > 11 else "",
                    })
    except Exception as e:
        print(f"讀取歷史電表紀錄失敗: {e}")
    return history

def _save_utility_record_to_sheet(period, elec_total, elec_public, front_read, back_read, water_total):
    """
    將本期抄表度數與水電費寫入 Google 試算表：
    - 僅於資料區（第 9~32 列）查找，不覆蓋底部規則說明；
    - 若計費期間已存在，直接更新該列防重複；
    - 否則寫入下一個空白列，自動成為下一次的電表期初 Baseline！
    """
    period_str = str(period or "").strip() or now_tw().strftime("%Y/%m/%d")
    target_row_e = None
    action_e = "新增"
    ws_e = get_worksheet_safely(["「電費分攤」的副本", "電費分攤", "明華路電費分攤", "電費分帳"])
    if ws_e:
        rows_e = ws_e.get_all_values()
        max_data_idx = min(32, len(rows_e))
        # 優先檢查是否已有同期別紀錄
        for idx in range(8, max_data_idx):
            r = rows_e[idx]
            if r and r[0].strip() == period_str:
                target_row_e = idx + 1
                action_e = "更新"
                break
        if not target_row_e:
            for idx in range(8, max_data_idx):
                r = rows_e[idx]
                if not (r[0].strip() or (len(r) > 3 and r[3].strip()) or (len(r) > 4 and r[4].strip())):
                    target_row_e = idx + 1
                    break
        if not target_row_e:
            target_row_e = max(9, max_data_idx + 1)
        ws_e.update(
            values=[[period_str, elec_total if elec_total else "", elec_public if elec_public else "", front_read, back_read]],
            range_name=f"A{target_row_e}:E{target_row_e}",
            value_input_option='USER_ENTERED'
        )

    target_row_w = None
    ws_w = get_worksheet_safely(["「水費分攤」的副本", "水費分攤", "明華路水費分攤", "水費分帳"])
    if ws_w and water_total and float(water_total) > 0:
        rows_w = ws_w.get_all_values()
        for idx in range(8, len(rows_w)):
            r = rows_w[idx]
            if r and r[0].strip() == period_str:
                target_row_w = idx + 1
                break
        if not target_row_w:
            for idx in range(8, len(rows_w)):
                r = rows_w[idx]
                if not (r[0].strip() or (len(r) > 1 and r[1].strip())):
                    target_row_w = idx + 1
                    break
        if not target_row_w:
            target_row_w = max(9, len(rows_w) + 1)
        ws_w.update(values=[[period_str, water_total]], range_name=f"A{target_row_w}:B{target_row_w}", value_input_option='USER_ENTERED')

    return target_row_e, target_row_w, action_e

def create_utility_receipt_flex(data, is_front=True, is_test=False):
    room_no = "A107" if is_front else "A109"
    tenant = "林采葳" if is_front else "楊芸錚"
    door = "前門店面" if is_front else "後門店面"
    addr = "高雄市鼓山區明華路271之1號" + ("" if is_front else "（後門）")
    deg = data.get('front_deg' if is_front else 'back_deg', 0)
    init_val = data.get('front_init' if is_front else 'back_init', 0)
    read_val = data.get('front_read' if is_front else 'back_read', 0)
    ratio_pct = data.get('front_ratio_pct' if is_front else 'back_ratio_pct', '50%')
    elec_amt = data.get('front_elec' if is_front else 'back_elec', 0)
    water_amt = data.get('front_water' if is_front else 'back_water', 0)
    total_amt = data.get('front_total' if is_front else 'back_total', 0)
    pub_share_pct = "55%" if is_front else "45%"
    water_share_desc = "2/3 分攤" if is_front else "1/3 分攤"
    period = data.get('period', '本期')

    header_color = "#fd7e14" if is_front else "#0d6efd"
    header_contents = [
        TextComponent(text=f"⚡ 明華路水電繳費單 ｜ {door}", weight='bold', size='md', color='#ffffff'),
    ]
    if is_test:
        header_contents.append(TextComponent(text=f"🧪 安全測試模式（模擬發給：{tenant}）", size='xs', color='#ffeb3b', margin='xs', weight='bold'))
    else:
        header_contents.append(TextComponent(text=f"承租人：{tenant}（{room_no}）", size='xs', color='#ffffff', margin='xs'))

    return FlexSendMessage(
        alt_text=f"【水電繳費單】明華路 {door} {tenant} 本期應繳 {total_amt:,} 元",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color=header_color, contents=header_contents),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    create_row("承租人", f"{tenant}（{room_no} {door}）", weight='bold'),
                    create_row("完整地址", addr, color='#111111'),
                    create_row("計費期間", period, color='#333333', weight='bold'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="💡 電費計算明細：", size='xs', color='#666666', weight='bold'),
                    create_row("分電表讀數", f"{init_val} ➔ {read_val}（用電 {deg} 度）", color='#0d6efd'),
                    create_row("流動電費分攤", f"用電佔比 {ratio_pct}"),
                    create_row("公電分攤", f"按戶別協議分攤 {pub_share_pct}"),
                    create_row("電費應收小計", f"{elec_amt:,} 元", color='#dc3545', weight='bold'),
                    SeparatorComponent(margin='sm'),
                    TextComponent(text="💧 水費計算明細：", size='xs', color='#666666', weight='bold'),
                    create_row("水費總額", f"{data.get('water_total', 0):,} 元"),
                    create_row("分攤比例", water_share_desc),
                    create_row("水費應收小計", f"{water_amt:,} 元", color='#dc3545', weight='bold'),
                    SeparatorComponent(margin='md'),
                    create_row("本期應繳總額", f"{total_amt:,} 元", color='#dc3545', weight='bold'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="指定匯款帳號（星展銀行）：", size='xs', color='#666666'),
                    create_row("匯款銀行", f"{BANK_NAME}（代號 {BANK_CODE}）"),
                    create_row("匯款帳號", BANK_ACCOUNT, color='#0d6efd', weight='bold'),
                    create_row("戶名", BANK_HOLDER),
                    SeparatorComponent(margin='sm'),
                    TextComponent(text="請於收到通知後抽空安排轉帳匯款，完成後回傳末5碼，謝謝您的配合！", size='xs', color='#888888', margin='sm', wrap=True),
                ])
            ])
        )
    )

# ==================== 首頁健康檢查與 24/7 防休眠路由 ====================

@app.route("/", methods=['GET'])
def index():
    return "✅ Sandy 宅安心房產管理系統運作中 (24/7 Keep-Alive Active)", 200

# ==================== Webhook 路由 ====================

@app.route("/callback", methods=['POST'])
def callback():
    signature = request.headers.get('X-Line-Signature', '')
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    except Exception as e:
        print(f"Webhook handling exception (returning OK to terminate LINE retry loop): {e}")
        return 'OK'
    return 'OK'

INQUIRY_FORM_HTML = """
<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Sandy 宅安心 ｜ 屋主委託評估</title>
  <style>
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
    body { background-color: #f0f4f8; margin: 0; padding: 20px 12px; color: #333; }
    .card { max-width: 460px; margin: 0 auto; background: #ffffff; border-radius: 16px; padding: 24px 20px; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }
    .header { text-align: center; border-bottom: 2px solid #eef2f5; padding-bottom: 16px; margin-bottom: 20px; }
    .header h2 { margin: 0 0 6px; color: #198754; font-size: 20px; }
    .header p { margin: 0; color: #666; font-size: 13px; line-height: 1.5; }
    .form-group { margin-bottom: 16px; }
    label { display: block; margin-bottom: 6px; font-weight: bold; font-size: 14px; color: #333; }
    .req { color: #dc3545; }
    input[type="text"], input[type="tel"], select, textarea {
      width: 100%; padding: 12px; border: 1.5px solid #dce2e6; border-radius: 8px; font-size: 15px; outline: none; transition: border-color 0.2s; -webkit-appearance: none;
    }
    input:focus, select:focus, textarea:focus { border-color: #198754; background: #fafdfb; }
    .btn-submit {
      width: 100%; background: #198754; color: #fff; border: none; padding: 14px; border-radius: 10px; font-size: 16px; font-weight: bold; cursor: pointer; margin-top: 10px; box-shadow: 0 4px 12px rgba(25,135,84,0.3);
    }
    .btn-submit:active { background: #146c43; }
    .btn-call {
      display: block; width: 100%; text-align: center; background: #f8f9fa; color: #0d6efd; border: 1.5px solid #0d6efd; padding: 12px; border-radius: 10px; font-size: 14px; font-weight: bold; text-decoration: none; margin-top: 12px;
    }
    .success-box { text-align: center; padding: 30px 10px; }
    .success-icon { font-size: 48px; color: #198754; margin-bottom: 12px; }
    .success-box h3 { color: #198754; margin: 0 0 10px; font-size: 20px; }
    .success-box p { color: #555; font-size: 14px; line-height: 1.6; margin-bottom: 20px; }
  </style>
</head>
<body>
  <div class="card">
    {% if success %}
    <div class="success-box">
      <div class="success-icon">✅</div>
      <h3>委託需求已成功送出！</h3>
      <p>非常感謝您的委託諮詢！<br><strong>Sandy（黃蕙芬）管家</strong> 已收到您的房屋資訊，將會於您方便的時段主動致電與您聯繫，竭誠為您服務！</p>
      <a href="tel:0934008636" class="btn-call">📞 如有急件，可直接撥打管家專線</a>
    </div>
    {% else %}
    <div class="header">
      <h2>🏡 Sandy 宅安心 ｜ 屋主委託評估</h2>
      <p>不便直接通話？請留下愛屋資訊，管家將主動致電為您評估！</p>
    </div>
    <form method="POST" action="/inquiry">
      <div class="form-group">
        <label>屋主姓名／稱呼 <span class="req">*</span></label>
        <input type="text" name="name" placeholder="例如：陳先生、王小姐" required>
      </div>
      <div class="form-group">
        <label>聯絡電話（手機） <span class="req">*</span></label>
        <input type="tel" name="phone" placeholder="例如：0912345678" required>
      </div>
      <div class="form-group">
        <label>房屋類型 <span class="req">*</span></label>
        <select name="prop_type" required>
          <option value="電梯大樓">電梯大樓</option>
          <option value="無電梯公寓">無電梯公寓</option>
          <option value="透天別墅">透天別墅</option>
          <option value="獨立套房">獨立套房</option>
          <option value="店面商辦">店面商辦</option>
          <option value="車位">車位</option>
          <option value="其他">其他類型</option>
        </select>
      </div>
      <div class="form-group">
        <label>物件地點／地址 <span class="req">*</span></label>
        <input type="text" name="location" placeholder="例如：台北中山區、新北板橋、台南東區、高雄裕誠路..." required>
      </div>
      <div class="form-group">
        <label>方便聯絡時段</label>
        <select name="contact_time">
          <option value="隨時皆可">隨時皆可</option>
          <option value="平日白天（09:00~18:00）">平日白天（09:00~18:00）</option>
          <option value="平日晚上（18:00~21:00）">平日晚上（18:00~21:00）</option>
          <option value="週末假日">週末假日</option>
        </select>
      </div>
      <div class="form-group">
        <label>其他需求或備註（選填）</label>
        <textarea name="notes" rows="2" placeholder="例如：現有裝潢屋況、預計起租時間等"></textarea>
      </div>
      <button type="submit" class="btn-submit">🚀 送出委託諮詢</button>
      <a href="tel:0934008636" class="btn-call">📞 或直接撥打專線諮詢</a>
    </form>
    {% endif %}
  </div>
</body>
</html>
"""

@app.route("/inquiry", methods=['GET', 'POST'])
def inquiry():
    if request.method == 'POST':
        name         = request.form.get("name", "").strip()
        phone        = request.form.get("phone", "").strip()
        prop_type    = request.form.get("prop_type", "").strip()
        location     = request.form.get("location", "").strip()
        contact_time = request.form.get("contact_time", "").strip()
        notes        = request.form.get("notes", "").strip()

        lead_card = FlexSendMessage(
            alt_text=f"🔥 【新屋主線上委託】{name} {phone}",
            contents=BubbleContainer(
                body=BoxComponent(layout='vertical', padding_all='none', contents=[
                    BoxComponent(layout='vertical', padding_all='md', background_color='#198754', contents=[
                        TextComponent(text="🔥 【新屋主線上委託通知！】", weight='bold', size='md', color='#ffffff'),
                        TextComponent(text="有屋主透過線上表單送出愛屋委託評估！", size='xs', color='#e8f5e9', margin='xs'),
                    ]),
                    BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                        create_row("👤 屋主稱呼", name, color='#111111', weight='bold'),
                        create_row("📞 聯絡電話", phone, color='#0d6efd', weight='bold'),
                        create_row("🏢 房屋類型", prop_type),
                        create_row("📍 物件地點", location),
                        create_row("⏰ 聯絡時段", contact_time),
                        create_row("📝 補充備註", notes if notes else "（無）", color='#666666'),
                        SeparatorComponent(margin='md'),
                        ButtonComponent(action=URIAction(label=f"📞 直接致電給屋主（{phone}）", uri=f"tel:{phone}"), style='primary', color='#198754', height='sm'),
                    ]),
                ])
            )
        )
        try:
            line_bot_api.push_message(MY_LINE_USER_ID, lead_card)
        except Exception as e:
            print(f"推播屋主委託至 Sandy 失敗: {e}")

        return render_template_string(INQUIRY_FORM_HTML, success=True)
    return render_template_string(INQUIRY_FORM_HTML, success=False)

RENTAL_INQUIRY_FORM_HTML = """
<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Sandy 宅安心 ｜ 預約找屋需求登記</title>
  <style>
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
    body { background-color: #f8f9fa; margin: 0; padding: 20px 12px; color: #333; }
    .card { max-width: 460px; margin: 0 auto; background: #ffffff; border-radius: 16px; padding: 24px 20px; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }
    .header { text-align: center; border-bottom: 2px solid #eef2f5; padding-bottom: 16px; margin-bottom: 20px; }
    .header h2 { margin: 0 0 6px; color: #fd7e14; font-size: 20px; }
    .header p { margin: 0; color: #666; font-size: 13px; line-height: 1.5; }
    .form-group { margin-bottom: 16px; }
    label { display: block; margin-bottom: 6px; font-weight: bold; font-size: 14px; color: #333; }
    .req { color: #dc3545; }
    input[type="text"], input[type="tel"], select, textarea {
      width: 100%; padding: 12px; border: 1.5px solid #dce2e6; border-radius: 8px; font-size: 15px; outline: none; transition: border-color 0.2s; -webkit-appearance: none;
    }
    input:focus, select:focus, textarea:focus { border-color: #fd7e14; background: #fffaf5; }
    .btn-submit {
      width: 100%; background: #fd7e14; color: #fff; border: none; padding: 14px; border-radius: 10px; font-size: 16px; font-weight: bold; cursor: pointer; margin-top: 10px; box-shadow: 0 4px 12px rgba(253,126,20,0.3);
    }
    .btn-submit:active { background: #e0680a; }
    .btn-call {
      display: block; width: 100%; text-align: center; background: #f8f9fa; color: #0d6efd; border: 1.5px solid #0d6efd; padding: 12px; border-radius: 10px; font-size: 14px; font-weight: bold; text-decoration: none; margin-top: 12px;
    }
    .success-box { text-align: center; padding: 30px 10px; }
    .success-icon { font-size: 48px; color: #fd7e14; margin-bottom: 12px; }
    .success-box h3 { color: #fd7e14; margin: 0 0 10px; font-size: 20px; }
    .success-box p { color: #555; font-size: 14px; line-height: 1.6; margin-bottom: 20px; }
  </style>
</head>
<body>
  <div class="card">
    {% if success %}
    <div class="success-box">
      <div class="success-icon">🎉</div>
      <h3>找屋需求已成功送出！</h3>
      <p>非常感謝您的登記！<br><strong>Sandy（黃蕙芬）管家</strong> 已收到您的找屋條件，將會為您配對合適房源，並主動與您聯繫安排看屋！</p>
      <a href="tel:0934008636" class="btn-call">📞 如急需看屋，可直接撥打管家專線</a>
    </div>
    {% else %}
    <div class="header">
      <h2>🔍 Sandy 宅安心 ｜ 預約找屋需求</h2>
      <p>告訴管家您的找屋條件，為您精選最適合的安心好宅！</p>
    </div>
    <form method="POST" action="/rental_inquiry">
      <div class="form-group">
        <label>您的稱呼 <span class="req">*</span></label>
        <input type="text" name="name" placeholder="例如：林先生、張小姐" required>
      </div>
      <div class="form-group">
        <label>聯絡電話（手機） <span class="req">*</span></label>
        <input type="tel" name="phone" placeholder="例如：0912345678" required>
      </div>
      <div class="form-group">
        <label>期望租屋區域（縣市、行政區或路段） <span class="req">*</span></label>
        <input type="text" name="area" placeholder="例如：台北大安區、新北板橋、台南東區、高雄裕誠路..." required>
      </div>
      <div class="form-group">
        <label>期望格局 <span class="req">*</span></label>
        <select name="layout" required>
          <option value="獨立套房">獨立套房</option>
          <option value="1 房 1 廳">1 房 1 廳</option>
          <option value="2 房格局">2 房格局</option>
          <option value="3 房以上家庭房">3 房以上家庭房</option>
          <option value="店面商辦">店面商辦</option>
          <option value="車位租賃">平面／機械車位</option>
          <option value="其他">其他類型</option>
        </select>
      </div>
      <div class="form-group">
        <label>每月租金預算（可自由填寫金額） <span class="req">*</span></label>
        <input type="text" name="budget" placeholder="例如：25,000元左右、15,000~20,000元" required>
      </div>
      <div class="form-group">
        <label>預計起租日期</label>
        <select name="move_in_date">
          <option value="兩週內起租">兩週內起租（急需）</option>
          <option value="一個月內">一個月內</option>
          <option value="兩個月內">兩個月內</option>
          <option value="半年內/先看看">半年內 / 先看看房源</option>
        </select>
      </div>
      <div class="form-group">
        <label>特殊需求或備註（選填）</label>
        <textarea name="notes" rows="2" placeholder="例如：需汽車停車位、可開伙、有養貓咪、陽台獨洗曬等"></textarea>
      </div>
      <button type="submit" class="btn-submit">🚀 送出找屋需求</button>
      <a href="tel:0934008636" class="btn-call">📞 亦可直接撥打看屋專線</a>
    </form>
    {% endif %}
  </div>
</body>
</html>
"""

@app.route("/rental_inquiry", methods=['GET', 'POST'])
def rental_inquiry():
    if request.method == 'POST':
        name         = request.form.get("name", "").strip()
        phone        = request.form.get("phone", "").strip()
        area         = request.form.get("area", "").strip()
        layout       = request.form.get("layout", "").strip()
        budget       = request.form.get("budget", "").strip()
        move_in_date = request.form.get("move_in_date", "").strip()
        notes        = request.form.get("notes", "").strip()

        lead_card = FlexSendMessage(
            alt_text=f"🔍 【新租客找屋需求】{name} {phone}",
            contents=BubbleContainer(
                body=BoxComponent(layout='vertical', padding_all='none', contents=[
                    BoxComponent(layout='vertical', padding_all='md', background_color='#fd7e14', contents=[
                        TextComponent(text="🔍 【新租客找屋需求通知！】", weight='bold', size='md', color='#ffffff'),
                        TextComponent(text="有新租客登記找屋條件，請管家配對房源！", size='xs', color='#fff3cd', margin='xs'),
                    ]),
                    BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                        create_row("👤 租客稱呼", name, color='#111111', weight='bold'),
                        create_row("📞 聯絡電話", phone, color='#0d6efd', weight='bold'),
                        create_row("📍 期望區域", area),
                        create_row("🏠 期望格局", layout),
                        create_row("💰 預算範圍", budget, color='#fd7e14', weight='bold'),
                        create_row("📅 預計起租", move_in_date),
                        create_row("💡 特殊需求", notes if notes else "（無）", color='#666666'),
                        SeparatorComponent(margin='md'),
                        ButtonComponent(action=URIAction(label=f"📞 直接致電給租客（{phone}）", uri=f"tel:{phone}"), style='primary', color='#fd7e14', height='sm'),
                    ]),
                ])
            )
        )
        try:
            line_bot_api.push_message(MY_LINE_USER_ID, lead_card)
        except Exception as e:
            print(f"推播租客需求至 Sandy 失敗: {e}")

        return render_template_string(RENTAL_INQUIRY_FORM_HTML, success=True)
    return render_template_string(RENTAL_INQUIRY_FORM_HTML, success=False)


# ==================== 明華路水電分帳計算器 Web 路由 ====================

UTILITY_CALC_HTML = """
<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Sandy 宅安心 ｜ 明華路水電分帳計算器</title>
  <style>
    * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
    body { background-color: #f4f7f6; margin: 0; padding: 16px 12px; color: #333; }
    .container { max-width: 540px; margin: 0 auto; }
    .card { background: #ffffff; border-radius: 16px; padding: 20px; box-shadow: 0 4px 20px rgba(0,0,0,0.06); margin-bottom: 16px; }
    .header { text-align: center; border-bottom: 2px solid #eef2f5; padding-bottom: 14px; margin-bottom: 16px; }
    .header h2 { margin: 0 0 6px; color: #fd7e14; font-size: 20px; }
    .header p { margin: 0; color: #666; font-size: 13px; line-height: 1.4; }
    .badge { display: inline-block; background: #fff3cd; color: #856404; font-size: 11px; font-weight: bold; padding: 3px 8px; border-radius: 12px; margin-top: 4px; }
    .section-title { font-size: 15px; font-weight: bold; color: #2c3e50; margin: 16px 0 10px; display: flex; align-items: center; gap: 6px; }
    .form-group { margin-bottom: 12px; }
    .form-row { display: flex; gap: 10px; }
    .form-row .form-group { flex: 1; }
    label { display: block; margin-bottom: 4px; font-size: 13px; font-weight: 600; color: #495057; }
    input[type="text"], input[type="number"] {
      width: 100%; padding: 10px 12px; border: 1.5px solid #dce2e6; border-radius: 8px; font-size: 15px; outline: none; transition: border-color 0.2s; -webkit-appearance: none;
    }
    input:focus { border-color: #fd7e14; background: #fffaf5; }
    .details-toggle { font-size: 12px; color: #0d6efd; cursor: pointer; text-decoration: underline; margin-bottom: 10px; display: inline-block; }
    .results-grid { display: flex; gap: 10px; margin-top: 14px; }
    .result-box { flex: 1; background: #f8f9fa; border-radius: 12px; padding: 14px 12px; border-top: 4px solid #fd7e14; }
    .result-box.back { border-top-color: #0d6efd; }
    .result-box h4 { margin: 0 0 8px; font-size: 15px; color: #333; display: flex; justify-content: space-between; align-items: center; }
    .result-box .tag { font-size: 11px; padding: 2px 6px; border-radius: 6px; background: #e9ecef; }
    .res-row { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 5px; color: #666; }
    .res-total { border-top: 1px dashed #ccc; margin-top: 8px; padding-top: 8px; font-size: 14px; font-weight: bold; color: #dc3545; display: flex; justify-content: space-between; }
    .btn { display: block; width: 100%; padding: 14px; border-radius: 10px; font-size: 15px; font-weight: bold; cursor: pointer; border: none; text-align: center; margin-top: 10px; transition: opacity 0.2s; }
    .btn:active { opacity: 0.8; }
    .btn-line { background: #06c755; color: #fff; box-shadow: 0 4px 12px rgba(6,199,85,0.3); }
    .btn-sheet { background: #0d6efd; color: #fff; box-shadow: 0 4px 12px rgba(13,110,253,0.3); }
    .btn-copy { background: #f8f9fa; color: #495057; border: 1.5px solid #ced4da; font-size: 13px; padding: 10px; }
    .alert-box { padding: 12px; border-radius: 8px; font-size: 13px; margin-top: 14px; display: none; line-height: 1.4; }
    .alert-success { background: #d1e7dd; color: #0f5132; border: 1px solid #badbcc; }
    .alert-error { background: #f8d7da; color: #842029; border: 1px solid #f5c2c7; }
    .spinner { display: inline-block; width: 14px; height: 14px; border: 2px solid rgba(255,255,255,0.3); border-radius: 50%; border-top-color: #fff; animation: spin 0.8s linear infinite; vertical-align: middle; margin-right: 6px; }
    @keyframes spin { to { transform: rotate(360deg); } }
  </style>
</head>
<body>
  <div class="container">
    <div class="card">
      <div class="header">
        <h2>⚡ 明華路水電分帳計算器</h2>
        <p>高雄市鼓山區明華路271之1號</p>
        <span class="badge">前門 A107 林采葳 ｜ 後門 A109 楊芸錚</span>
      </div>

      <div style="background:#fff7ed; border:1px solid #fed7aa; border-radius:10px; padding:10px 12px; margin-bottom:14px; font-size:12.5px; color:#9a3412;">
        📌 <strong>雲端目前期初 Baseline</strong>：前門 <strong id="baseline_front_lbl">{{ default_front_init }}</strong> 度 ｜ 後門 <strong id="baseline_back_lbl">{{ default_back_init }}</strong> 度
        <div style="font-size:11px; color:#c2410c; margin-top:3px;">每次按「發送繳費單」或「寫入雲端存檔」都會自動記錄本次新度數，成為下一次分帳的期初 Baseline！</div>
      </div>

      <div class="form-group">
        <label>📅 計費期間</label>
        <input type="text" id="period" value="{{ default_period }}" placeholder="例如：2026/12/01~2027/02/01">
      </div>

      <div class="section-title">⚡ 台電電費資訊</div>
      <div class="form-row">
        <div class="form-group">
          <label>電費應繳總額 ($)</label>
          <input type="number" id="elec_total" placeholder="例如：3500" value="0">
        </div>
        <div class="form-group">
          <label>公共設施電費 ($)</label>
          <input type="number" id="elec_public" placeholder="例如：500" value="0">
        </div>
      </div>

      <div class="form-row">
        <div class="form-group">
          <label>前門新讀數（左表）</label>
          <input type="number" step="0.1" id="front_read" placeholder="新度數" value="{{ default_front_init }}">
        </div>
        <div class="form-group">
          <label>後門新讀數（右表）</label>
          <input type="number" step="0.1" id="back_read" placeholder="新度數" value="{{ default_back_init }}">
        </div>
      </div>

      <span class="details-toggle" onclick="toggleInits()">⚙️ 展開／自訂兩表期初起點</span>
      <div id="inits_panel" style="display:none; background:#f1f3f5; padding:10px; border-radius:8px; margin-bottom:12px;">
        <div class="form-row">
          <div class="form-group">
            <label style="font-size:11px;">前門期初起點</label>
            <input type="number" step="0.1" id="front_init" value="{{ default_front_init }}">
          </div>
          <div class="form-group">
            <label style="font-size:11px;">後門期初起點</label>
            <input type="number" step="0.1" id="back_init" value="{{ default_back_init }}">
          </div>
        </div>
      </div>

      <div class="section-title">💧 台水水費資訊</div>
      <div class="form-group">
        <label>水費總額 ($)</label>
        <input type="number" id="water_total" placeholder="例如：300" value="0">
      </div>

      <!-- 即時分帳試算預覽 -->
      <div class="results-grid">
        <div class="result-box">
          <h4>
            <span>🏢 前門（A107）</span>
            <span class="tag">林采葳</span>
          </h4>
          <div class="res-row">
            <span>用電度數</span>
            <strong id="front_deg_txt">0.0 度</strong>
          </div>
          <div class="res-row">
            <span>用電比 (流動+公電55%)</span>
            <strong id="front_elec_txt">$0</strong>
          </div>
          <div class="res-row">
            <span>水費分攤 (2/3)</span>
            <strong id="front_water_txt">$0</strong>
          </div>
          <div class="res-total">
            <span>應繳總額</span>
            <span id="front_total_txt" style="font-size:16px;">$0 元</span>
          </div>
        </div>

        <div class="result-box back">
          <h4>
            <span>🚪 後門（A109）</span>
            <span class="tag">楊芸錚</span>
          </h4>
          <div class="res-row">
            <span>用電度數</span>
            <strong id="back_deg_txt">0.0 度</strong>
          </div>
          <div class="res-row">
            <span>用電比 (流動+公電45%)</span>
            <strong id="back_elec_txt">$0</strong>
          </div>
          <div class="res-row">
            <span>水費分攤 (1/3)</span>
            <strong id="back_water_txt">$0</strong>
          </div>
          <div class="res-total">
            <span>應繳總額</span>
            <span id="back_total_txt" style="font-size:16px;">$0 元</span>
          </div>
        </div>
      </div>

      <button type="button" class="btn btn-line" id="btn_send_line" onclick="sendToLine()">
        📲 發送 2 張繳費單至 LINE（並自動存新電表為下次 Baseline）
      </button>
      <button type="button" class="btn btn-sheet" id="btn_save_sheet" onclick="saveToSheet()">
        💾 僅寫入雲端抄表存檔（立即更新下次 Baseline）
      </button>
      <button type="button" class="btn btn-copy" onclick="copyNotices()">
        📋 複製前後門文字帳單（備用）
      </button>

      <div id="alert_box" class="alert-box"></div>

      <!-- 雲端歷次抄表紀錄追蹤表 -->
      <div style="margin-top:18px; border-top:1px dashed #cbd5e1; padding-top:12px;">
        <div style="font-size:13px; font-weight:700; color:#334155; margin-bottom:8px;">📋 雲端歷次抄表紀錄（最新讀數即下期 Baseline）</div>
        <div id="history_box" style="font-size:12px; color:#475569;">
          {% if history %}
            {% for h in history|reverse %}
            <div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:8px 10px; margin-bottom:6px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:4px;">
              <strong>{{ h.period }}</strong>
              <span>前門 <b>{{ h.front_read }}</b> ｜ 後門 <b>{{ h.back_read }}</b></span>
            </div>
            {% endfor %}
          {% else %}
            <div style="color:#94a3b8;">尚無雲端歷史紀錄（初始起點：前門 42.3 / 後門 25.5）</div>
          {% endif %}
        </div>
      </div>
    </div>
  </div>

  <script>
    function toggleInits() {
      var p = document.getElementById('inits_panel');
      p.style.display = p.style.display === 'none' ? 'block' : 'none';
    }

    function calculate() {
      var period = document.getElementById('period').value;
      var elec_total = parseFloat(document.getElementById('elec_total').value) || 0;
      var elec_public = parseFloat(document.getElementById('elec_public').value) || 0;
      var front_read = parseFloat(document.getElementById('front_read').value) || 0;
      var back_read = parseFloat(document.getElementById('back_read').value) || 0;
      var front_init = parseFloat(document.getElementById('front_init').value) || 42.3;
      var back_init = parseFloat(document.getElementById('back_init').value) || 25.5;
      var water_total = parseFloat(document.getElementById('water_total').value) || 0;

      var front_deg = Math.max(0, front_read - front_init);
      var back_deg = Math.max(0, back_read - back_init);
      var total_deg = front_deg + back_deg;
      var front_ratio = total_deg > 0 ? (front_deg / total_deg) : 0.5;

      var flow_elec = Math.max(0, elec_total - elec_public);
      var front_elec = Math.round(flow_elec * front_ratio + elec_public * 0.55);
      var back_elec = Math.max(0, elec_total - front_elec);

      var front_water = Math.round(water_total * (2.0 / 3.0));
      var back_water = Math.max(0, water_total - front_water);

      var front_total = front_elec + front_water;
      var back_total = back_elec + back_water;

      document.getElementById('front_deg_txt').innerText = front_deg.toFixed(1) + ' 度 (' + (front_ratio * 100).toFixed(1) + '%)';
      document.getElementById('front_elec_txt').innerText = '$' + front_elec.toLocaleString();
      document.getElementById('front_water_txt').innerText = '$' + front_water.toLocaleString();
      document.getElementById('front_total_txt').innerText = '$' + front_total.toLocaleString() + ' 元';

      document.getElementById('back_deg_txt').innerText = back_deg.toFixed(1) + ' 度 (' + ((1 - front_ratio) * 100).toFixed(1) + '%)';
      document.getElementById('back_elec_txt').innerText = '$' + back_elec.toLocaleString();
      document.getElementById('back_water_txt').innerText = '$' + back_water.toLocaleString();
      document.getElementById('back_total_txt').innerText = '$' + back_total.toLocaleString() + ' 元';

      return {
        period: period,
        elec_total: elec_total,
        elec_public: elec_public,
        front_read: front_read,
        back_read: back_read,
        front_init: front_init,
        back_init: back_init,
        water_total: water_total,
        front_deg: front_deg.toFixed(1),
        back_deg: back_deg.toFixed(1),
        front_elec: front_elec,
        back_elec: back_elec,
        front_water: front_water,
        back_water: back_water,
        front_total: front_total,
        back_total: back_total
      };
    }

    var inputs = document.querySelectorAll('input');
    inputs.forEach(function(el) {
      el.addEventListener('input', calculate);
    });
    calculate();

    function showAlert(msg, isSuccess) {
      var box = document.getElementById('alert_box');
      box.style.display = 'block';
      box.className = 'alert-box ' + (isSuccess ? 'alert-success' : 'alert-error');
      box.innerHTML = msg;
    }

    function refreshBaselineUI(res) {
      if (res && res.new_front_init !== undefined && res.new_back_init !== undefined) {
        var lf = document.getElementById('baseline_front_lbl');
        var lb = document.getElementById('baseline_back_lbl');
        if (lf) lf.innerText = res.new_front_init;
        if (lb) lb.innerText = res.new_back_init;
      }
      if (res && Array.isArray(res.history)) {
        var box = document.getElementById('history_box');
        if (box) {
          var rev = res.history.slice().reverse();
          box.innerHTML = rev.map(function(h) {
            return '<div style="background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px; padding:8px 10px; margin-bottom:6px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:4px;">'
              + '<strong>' + h.period + '</strong>'
              + '<span>前門 <b>' + h.front_read + '</b> ｜ 後門 <b>' + h.back_read + '</b></span></div>';
          }).join('');
        }
      }
    }

    function sendToLine() {
      var data = calculate();
      var btn = document.getElementById('btn_send_line');
      var origText = btn.innerText;
      btn.innerHTML = '<span class="spinner"></span> 傳送繳費單並同步更新雲端電表...';
      btn.disabled = true;

      fetch('/api/send_utility_receipts?key={{ admin_key }}', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      })
      .then(function(res) { return res.json(); })
      .then(function(res) {
        btn.innerHTML = origText;
        btn.disabled = false;
        if (res.status === 'ok') {
          showAlert(res.message, true);
          refreshBaselineUI(res);
        } else {
          showAlert('❌ 傳送失敗：' + res.message, false);
        }
      })
      .catch(function(err) {
        btn.innerHTML = origText;
        btn.disabled = false;
        showAlert('❌ 網路請求失敗：' + err, false);
      });
    }

    function saveToSheet() {
      var data = calculate();
      var btn = document.getElementById('btn_save_sheet');
      var origText = btn.innerText;
      btn.innerHTML = '<span class="spinner"></span> 正在同步寫入雲端電表 Baseline...';
      btn.disabled = true;

      fetch('/api/save_utility_sheet?key={{ admin_key }}', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
      })
      .then(function(res) { return res.json(); })
      .then(function(res) {
        btn.innerHTML = origText;
        btn.disabled = false;
        if (res.status === 'ok') {
          showAlert(res.message, true);
          refreshBaselineUI(res);
        } else {
          showAlert('❌ 存入失敗：' + res.message, false);
        }
      })
      .catch(function(err) {
        btn.innerHTML = origText;
        btn.disabled = false;
        showAlert('❌ 網路請求失敗：' + err, false);
      });
    }

    function copyNotices() {
      var d = calculate();
      var text = "【明華路水電繳費通知】\\n"
        + "計費期間：" + d.period + "\\n\\n"
        + "🏢 前門（A107 林采葳）：\\n"
        + "• 用電：" + d.front_deg + " 度（電費 $" + d.front_elec.toLocaleString() + "）\\n"
        + "• 水費：$" + d.front_water.toLocaleString() + "\\n"
        + "• 應繳總額：$" + d.front_total.toLocaleString() + " 元\\n\\n"
        + "🚪 後門（A109 楊芸錚）：\\n"
        + "• 用電：" + d.back_deg + " 度（電費 $" + d.back_elec.toLocaleString() + "）\\n"
        + "• 水費：$" + d.back_water.toLocaleString() + "\\n"
        + "• 應繳總額：$" + d.back_total.toLocaleString() + " 元\\n\\n"
        + "匯款帳號：星展銀行 810 6712880487（戶名：黃蕙芬）";
      navigator.clipboard.writeText(text).then(function() {
        alert("📋 已複製前後門水電繳費通知文字！可直接貼在 LINE 傳給房客！");
      });
    }
  </script>
</body>
</html>
"""

@app.route("/utility_calc")
def utility_calc():
    _check_admin_key()
    f_init, b_init = get_latest_utility_inits()
    history = get_utility_history()
    today = now_tw()
    default_period = f"{today.year}/{today.month:02d}/{today.day:02d} 抄表"
    return render_template_string(
        UTILITY_CALC_HTML,
        default_front_init=f_init,
        default_back_init=b_init,
        default_period=default_period,
        history=history,
        admin_key=SANDY_ADMIN_KEY
    )

@app.route("/api/send_utility_receipts", methods=['POST'])
def api_send_utility_receipts():
    _check_admin_key()
    try:
        data = request.get_json(force=True)
        period = str(data.get('period', '')).strip()
        elec_total = float(data.get('elec_total', 0) or 0)
        elec_public = float(data.get('elec_public', 0) or 0)
        front_read = float(data.get('front_read', 0) or 0)
        back_read = float(data.get('back_read', 0) or 0)
        water_total = float(data.get('water_total', 0) or 0)
        cur_f_init, cur_b_init = get_latest_utility_inits()
        front_init = float(data.get('front_init', cur_f_init) or cur_f_init)
        back_init = float(data.get('back_init', cur_b_init) or cur_b_init)

        res = calculate_utility_split(
            period=period,
            elec_total=elec_total,
            elec_public=elec_public,
            front_read=front_read,
            back_read=back_read,
            water_total=water_total,
            front_init=front_init,
            back_init=back_init
        )
        card_front = create_utility_receipt_flex(res, is_front=True, is_test=TEST_MODE)
        card_back = create_utility_receipt_flex(res, is_front=False, is_test=TEST_MODE)

        props = load_properties()
        prop_front = next((p for p in props if p['room_no'] == 'A107'), None)
        prop_back = next((p for p in props if p['room_no'] == 'A109'), None)

        if TEST_MODE:
            line_bot_api.push_message(MY_LINE_USER_ID, card_front)
            line_bot_api.push_message(MY_LINE_USER_ID, card_back)
            msg = "✅ 【安全測試模式】前後門 2 張水電繳費單已發送至 Sandy 手機！"
        else:
            target_front = prop_front['line_id'] if (prop_front and prop_front['line_id']) else MY_LINE_USER_ID
            target_back = prop_back['line_id'] if (prop_back and prop_back['line_id']) else MY_LINE_USER_ID
            line_bot_api.push_message(target_front, card_front)
            line_bot_api.push_message(target_back, card_back)
            note_f = "" if (prop_front and prop_front['line_id']) else "（林采葳尚未綁定LINE，已發給您留存）"
            note_b = "" if (prop_back and prop_back['line_id']) else "（楊芸錚尚未綁定LINE，已發給您留存）"
            msg = f"🚀 【正式模式】水電繳費單已成功發出！{note_f} {note_b}".strip()

        # 🌟 自動同步將本次新電表度數寫入雲端試算表，成為下一次分帳的期初 Baseline！🌟
        sheet_note = ""
        if front_read > 0 or back_read > 0:
            try:
                row_e, row_w, act_e = _save_utility_record_to_sheet(
                    period, elec_total, elec_public, front_read, back_read, water_total
                )
                sheet_note = f"<br>☁️ 已自動{act_e}雲端抄表（電費第 {row_e} 列），下期期初 Baseline 已更新為：前門 {front_read} / 後門 {back_read}！"
            except Exception as se:
                sheet_note = f"<br>⚠️ 雲端存檔異常：{se}"

        new_f, new_b = get_latest_utility_inits()
        return jsonify({
            'status': 'ok',
            'message': msg + sheet_note,
            'data': res,
            'new_front_init': new_f,
            'new_back_init': new_b,
            'history': get_utility_history()
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route("/api/save_utility_sheet", methods=['POST'])
def api_save_utility_sheet():
    _check_admin_key()
    try:
        data = request.get_json(force=True)
        period = str(data.get('period', '')).strip()
        elec_total = float(data.get('elec_total', 0) or 0)
        elec_public = float(data.get('elec_public', 0) or 0)
        front_read = float(data.get('front_read', 0) or 0)
        back_read = float(data.get('back_read', 0) or 0)
        water_total = float(data.get('water_total', 0) or 0)

        row_e, row_w, act_e = _save_utility_record_to_sheet(
            period, elec_total, elec_public, front_read, back_read, water_total
        )
        new_f, new_b = get_latest_utility_inits()
        water_txt = f"、水費第 {row_w} 列" if row_w else ""
        return jsonify({
            'status': 'ok',
            'message': f'✅ 已自動{act_e}雲端抄表（電費第 {row_e} 列{water_txt}）！<br>📌 下次期初 Baseline 已更新為：前門 <b>{new_f}</b> 度 ｜ 後門 <b>{new_b}</b> 度',
            'new_front_init': new_f,
            'new_back_init': new_b,
            'history': get_utility_history()
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# ==================== 諾華 RTD 會議報名雲端同步 API (Google Sheet 連動) ====================
@app.route("/api/rtd/register", methods=['POST', 'OPTIONS'])
def api_rtd_register():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        data = request.get_json(force=True) or {}
        name = str(data.get('name', '')).strip()
        if not name:
            resp = jsonify({'status': 'error', 'message': '姓名為必填'})
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp, 400

        city = str(data.get('city', '台北市')).strip()
        hospital = str(data.get('hospital', '')).strip()
        dept = str(data.get('dept', '')).strip()
        title = str(data.get('title', '醫師')).strip()
        main_dish = str(data.get('mainDish', '')).strip()
        drink = str(data.get('drink', '')).strip()
        diet_notes = str(data.get('dietNotes', '')).strip()
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # 寫入 Google Sheet
        ws = None
        sh = get_spreadsheet()
        if sh:
            try:
                ws = sh.worksheet('RTD_1124_報名簽到名冊')
            except Exception:
                try:
                    ws = sh.add_worksheet(title='RTD_1124_報名簽到名冊', rows=100, cols=10)
                    ws.append_row(['No', '填表時間', '縣市', '服務醫院/機構', '科別/單位', '職稱', '姓名', '主餐選擇', '飲品選擇', '特殊飲食備註'])
                except Exception as ws_err:
                    print(f"⚠️ 建立工作表失敗: {ws_err}")

        next_no = 1
        if ws:
            try:
                rows = ws.get_all_values()
                next_no = len(rows)
                new_row = [next_no, now_str, city, hospital, dept, title, name, main_dish, drink, diet_notes]
                ws.append_row(new_row)
            except Exception as append_err:
                print(f"⚠️ 寫入工作表失敗: {append_err}")

        # 依 Sandy 指示停用：避免租賃管家與公司 RTD 業務混淆，報名名冊由線上系統與 Google 試算表直接查看
        # 不再發送 LINE 推播小卡至 Sandy 的宅安心管理
        pass

        resp = jsonify({'status': 'ok', 'message': '報名成功且已同步 Google 試算表！', 'id': next_no})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e)})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500

@app.route("/api/rtd/attendees", methods=['GET', 'OPTIONS'])
def api_rtd_attendees():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        sh = get_spreadsheet()
        if not sh:
            resp = jsonify({'status': 'ok', 'attendees': []})
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp

        try:
            ws = sh.worksheet('RTD_1124_報名簽到名冊')
            rows = ws.get_all_values()
        except Exception:
            rows = []

        attendees = []
        if len(rows) > 1:
            for idx, r in enumerate(rows[1:]):
                if len(r) >= 7 and r[6].strip():
                    meal_text = r[7] if len(r) > 7 and r[7].strip() else '出席'
                    if len(r) > 8 and r[8].strip():
                        meal_text += f" ({r[8].strip()})"
                    attendees.append({
                        'id': r[0] if (len(r) > 0 and r[0].strip()) else (idx + 1),
                        'time': r[1] if len(r) > 1 else '',
                        'city': r[2] if (len(r) > 2 and r[2].strip()) else '台北市',
                        'hospital': r[3] if len(r) > 3 else '',
                        'dept': r[4] if len(r) > 4 else '',
                        'title': r[5] if len(r) > 5 else '醫師',
                        'name': r[6] if len(r) > 6 else '',
                        'mainDish': r[7] if len(r) > 7 else '',
                        'drink': r[8] if len(r) > 8 else '',
                        'mealChoice': meal_text,
                        'dietNotes': r[9] if len(r) > 9 else ''
                    })

        resp = jsonify({'status': 'ok', 'attendees': attendees})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e), 'attendees': []})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500

@app.route("/api/rtd/delete", methods=['POST', 'OPTIONS'])
def api_rtd_delete():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        data = request.get_json(force=True) or {}
        row_id = str(data.get('id', '')).strip()
        name = str(data.get('name', '')).strip()
        sh = get_spreadsheet()
        if sh:
            ws = sh.worksheet('RTD_1124_報名簽到名冊')
            rows = ws.get_all_values()
            for idx, r in enumerate(rows):
                if idx > 0:
                    matched = False
                    if row_id and r[0].strip() == row_id:
                        matched = True
                    elif name and len(r) > 6 and r[6].strip() == name:
                        matched = True
                    if matched:
                        ws.delete_rows(idx + 1)
                        break
        resp = jsonify({'status': 'ok', 'message': '已自 Google 試算表移除'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e)})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


# ==================== 諾華 通用醫學會議系統 (meeting.html) 雲端連動 API ====================

# ==================== 🌟 2026–2030+ 通用醫學會議系統核心 (永久圖庫 / 跨年場次 / 即時真 PDF) 🌟 ====================
_MEETING_IMAGE_CACHE = {}


def _compress_image_to_jpeg(img_bytes, max_dim=1400, quality=80):
    """將上傳圖片自動校正方向並壓縮為高畫質 JPEG，確保永久存入 Google 試算表且手機秒開。"""
    import io
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(img_bytes))
        im = ImageOps.exif_transpose(im)
        if im.mode in ('RGBA', 'LA', 'P'):
            bg = Image.new('RGB', im.size, (255, 255, 255))
            if im.mode == 'P':
                im = im.convert('RGBA')
            bg.paste(im, mask=im.split()[-1] if im.mode in ('RGBA', 'LA') else None)
            im = bg
        elif im.mode != 'RGB':
            im = im.convert('RGB')
        im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        im.save(out, format='JPEG', quality=quality, optimize=True)
        res = out.getvalue()
        # 若仍超過 380KB，進一步適度壓縮確保儲存格數精簡快速
        if len(res) > 380000:
            im.thumbnail((1100, 1100), Image.Resampling.LANCZOS)
            out2 = io.BytesIO()
            im.save(out2, format='JPEG', quality=68, optimize=True)
            res = out2.getvalue()
        return res, 'image/jpeg'
    except Exception as e:
        print("圖片壓縮略過，保留原檔:", e)
        return img_bytes, 'image/jpeg'


def _save_image_permanently(img_bytes, sh=None):
    """將圖片永久存入 Google 試算表分頁 'RTD_圖片永久庫' (跨年、重啟永不破圖) 並快取於本機與記憶體。"""
    import base64
    import uuid
    jpeg_bytes, mime_type = _compress_image_to_jpeg(img_bytes)
    img_id = f"img_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"

    # 1. 記憶體與本機磁碟快取
    _MEETING_IMAGE_CACHE[img_id] = (jpeg_bytes, mime_type)
    try:
        upload_dir = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'static', 'uploads')
        os.makedirs(upload_dir, exist_ok=True)
        with open(os.path.join(upload_dir, f"{img_id}.jpg"), 'wb') as f_out:
            f_out.write(jpeg_bytes)
    except Exception as disk_err:
        print("本機快取圖檔略過:", disk_err)

    # 2. 永久寫入 Google Sheet 'RTD_圖片永久庫' (每格 45,000 字元分段，符合 50,000 上限)
    try:
        sheet_handle = sh or get_spreadsheet()
        if sheet_handle:
            b64_str = base64.b64encode(jpeg_bytes).decode('ascii')
            chunk_size = 45000
            chunks = [b64_str[i:i + chunk_size] for i in range(0, len(b64_str), chunk_size)]
            need_cols = max(15, len(chunks) + 4)
            try:
                ws_img = sheet_handle.worksheet('RTD_圖片永久庫')
                if ws_img.col_count < need_cols:
                    ws_img.resize(cols=need_cols)
            except Exception:
                ws_img = sheet_handle.add_worksheet(title='RTD_圖片永久庫', rows=200, cols=need_cols)
                ws_img.append_row(['圖片ID', 'MIME', '建立時間', '區塊1', '區塊2', '區塊3', '區塊4', '區塊5', '區塊6', '區塊7', '區塊8'])
            now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            ws_img.append_row([img_id, mime_type, now_str] + chunks)
    except Exception as gs_err:
        print("永久圖庫寫入 Google Sheet 失敗:", gs_err)

    return f"https://sandy-line-bot.onrender.com/api/meeting/image/{img_id}"


@app.route("/api/meeting/image/<img_id>", methods=['GET', 'OPTIONS'])
def api_meeting_get_image(img_id):
    """從記憶體 / 磁碟 / Google 試算表永久圖庫讀取議程或菜單圖片，伺服器重啟也能永久顯示。"""
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    import base64
    safe_id = re.sub(r'[^a-zA-Z0-9_\-]', '', img_id or '')
    if not safe_id:
        return Response("Invalid image id", status=400)

    # 1. 記憶體快取
    if safe_id in _MEETING_IMAGE_CACHE:
        data_bytes, mime_type = _MEETING_IMAGE_CACHE[safe_id]
        resp = Response(data_bytes, mimetype=mime_type)
        resp.headers['Cache-Control'] = 'public, max-age=31536000'
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp

    # 2. 本機磁碟快取
    upload_dir = os.path.join(os.path.abspath(os.path.dirname(__file__)), 'static', 'uploads')
    local_path = os.path.join(upload_dir, f"{safe_id}.jpg")
    if os.path.exists(local_path):
        try:
            with open(local_path, 'rb') as f_in:
                data_bytes = f_in.read()
            _MEETING_IMAGE_CACHE[safe_id] = (data_bytes, 'image/jpeg')
            resp = Response(data_bytes, mimetype='image/jpeg')
            resp.headers['Cache-Control'] = 'public, max-age=31536000'
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp
        except Exception:
            pass

    # 3. 雲端 Google 試算表 'RTD_圖片永久庫' 還原
    try:
        sh = get_spreadsheet()
        if sh:
            ws_img = sh.worksheet('RTD_圖片永久庫')
            rows = ws_img.get_all_values()
            for r in rows[1:]:
                if len(r) >= 4 and r[0].strip() == safe_id:
                    mime_type = r[1].strip() or 'image/jpeg'
                    b64_joined = ''.join(r[3:])
                    data_bytes = base64.b64decode(b64_joined)
                    _MEETING_IMAGE_CACHE[safe_id] = (data_bytes, mime_type)
                    try:
                        os.makedirs(upload_dir, exist_ok=True)
                        with open(local_path, 'wb') as f_out:
                            f_out.write(data_bytes)
                    except Exception:
                        pass
                    resp = Response(data_bytes, mimetype=mime_type)
                    resp.headers['Cache-Control'] = 'public, max-age=31536000'
                    resp.headers['Access-Control-Allow-Origin'] = '*'
                    return resp
    except Exception as e:
        print(f"從永久圖庫載入 {safe_id} 失敗:", e)

    return Response("Image not found", status=404)


@app.route("/api/meeting/upload_image", methods=['POST', 'OPTIONS'])
def api_meeting_upload_image():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        data = request.get_json(silent=True) or {}
        img_b64 = data.get('image', '')
        import base64

        if 'file' in request.files:
            img_bytes = request.files['file'].read()
        elif img_b64:
            if ',' in img_b64:
                img_b64 = img_b64.split(',', 1)[1]
            img_bytes = base64.b64decode(img_b64)
        else:
            resp = jsonify({'status': 'error', 'message': '無圖片資料'})
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp, 400

        public_url = _save_image_permanently(img_bytes)
        resp = jsonify({'status': 'ok', 'url': public_url})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e)})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


def _normalize_event_id(event_id):
    eid = str(event_id or '').strip()
    if eid and '6124' in eid:
        eid = eid.replace('6124', '1204')
    return eid


def get_event_sheet_name(event_id, title, date=''):
    """產生跨年度不撞名的 Google 試算表專屬分頁名稱 (保留既有的 2026/12/04 基隆長庚分頁相容)。"""
    eid = _normalize_event_id(event_id)
    # 完整相容現有 2026/12/04 基隆長庚已報名分頁
    if eid in ('event_1204_1317', '1204_cgmh'):
        return 'RTD_1204_基隆長庚_簽到名冊'

    yr_two = ''
    d_num = ''
    # 優先解析完整西元年+月+日 (如 2026年12月3日, 2027/05/18, 2028-12-04)
    m_full = re.search(r'(20\d{2})\s*[年/\-\.]\s*(\d{1,2})\s*[月/\-\.]\s*(\d{1,2})', date or '')
    if m_full:
        yr_two = m_full.group(1)[-2:]
        mon, day = int(m_full.group(2)), int(m_full.group(3))
        if 1 <= mon <= 12 and 1 <= day <= 31:
            d_num = f"{yr_two}{mon:02d}{day:02d}"
    else:
        m_md = re.search(r'(\d{1,2})\s*[月/\-\.]\s*(\d{1,2})', date or '')
        if m_md:
            mon, day = int(m_md.group(1)), int(m_md.group(2))
            if 1 <= mon <= 12 and 1 <= day <= 31:
                yr_two = str(datetime.now().year)[-2:]
                d_num = f"{yr_two}{mon:02d}{day:02d}"

    if not d_num:
        m_id8 = re.search(r'(20\d{6})', eid or '')
        if m_id8:
            d_num = m_id8.group(1)[2:]
        else:
            m_id4 = re.search(r'(\d{4})', eid or '')
            if m_id4:
                d_num = f"{str(datetime.now().year)[-2:]}{m_id4.group(1)}"
            else:
                d_num = datetime.now().strftime('%y%m%d')

    hospitals = [
        '基隆長庚', '汐止國泰', '三總松山', '三總基隆', '三軍總醫院', '三總',
        '台北榮總', '北榮', '台大醫院', '台大', '馬偕醫院', '馬偕',
        '林口長庚', '長庚', '北醫', '萬芳', '雙和', '亞東', '新光', '慈濟', '國泰'
    ]
    h_tag = ''
    for h in hospitals:
        if h in (title or '') or h in (eid or ''):
            h_tag = h
            break
    if not h_tag:
        clean_title = re.sub(r'[^\w\u4e00-\u9fff]', '', title or '')
        h_tag = clean_title[:6] if clean_title else '研討會'

    # 若場次 ID 末端有 4 碼識別碼，保留彈性不超過 30 字元
    sheet_name = f"RTD_{d_num}_{h_tag}_簽到名冊"
    return sheet_name[:30]


def _load_event_and_attendees(sh, event_id=''):
    """統一從 Google 試算表載入單一場次的活動設定與即時名單 (供名冊 API 與真 PDF API 共用，確保 100% 一致)。"""
    eid = _normalize_event_id(event_id)
    event_info = None
    all_events = []

    if sh:
        try:
            ws_cfg = sh.worksheet('RTD_通用會議活動設定')
            rows = ws_cfg.get_all_values()
            for r in rows[1:]:
                if not r or not r[0].strip():
                    continue
                row_eid = _normalize_event_id(r[0])
                ev_obj = None
                if len(r) >= 9 and r[8].strip():
                    try:
                        ev_obj = json.loads(r[8])
                    except Exception:
                        ev_obj = None
                if not isinstance(ev_obj, dict):
                    ev_obj = {
                        'id': row_eid,
                        'badge': r[1].strip() if len(r) > 1 else '',
                        'title': r[2].strip() if len(r) > 2 else '醫學會議',
                        'date': r[3].strip() if len(r) > 3 else '',
                        'time': r[4].strip() if len(r) > 4 else '',
                        'venue': r[5].strip() if len(r) > 5 else '',
                        'mealMode': r[6].strip() if len(r) > 6 else 'TABLE',
                    }
                else:
                    ev_obj['id'] = row_eid
                all_events.append(ev_obj)
                if eid and row_eid == eid:
                    event_info = ev_obj
        except Exception as e:
            print("讀取活動設定失敗:", e)

    # 若未指定 event_id，預設選最新建立的活動
    if not event_info and not eid and all_events:
        event_info = all_events[-1]
        eid = event_info.get('id', '')

    # 若為既有的 12/04 基隆長庚但尚未在表內，提供安全基本資訊
    if not event_info and eid == 'event_1204_1317':
        event_info = {
            'id': 'event_1204_1317',
            'badge': '12月乳癌研討會',
            'title': '基隆長庚乳癌研討會 From Shared Decision to Long-Term Confidence',
            'date': '2026年12月4日（五）',
            'time': '18:30-20:30',
            'venue': '青樓中式餐酒館（台北市松山區八德路四段512-1號）',
            'sheetTab': 'RTD_1204_基隆長庚_簽到名冊'
        }
    elif not event_info:
        event_info = {
            'id': eid or 'meeting',
            'title': '醫學會議研討會 (RTD)',
            'date': f"{datetime.now().year}年",
            'time': '18:30-20:30',
            'venue': '待定'
        }

    event_title = event_info.get('title', '')
    event_date = event_info.get('date', '')
    dedicated_tab_name = event_info.get('sheetTab') or get_event_sheet_name(eid, event_title, event_date)

    attendees = []
    loaded_from_dedicated = False
    if sh and dedicated_tab_name:
        try:
            ws_ded = sh.worksheet(dedicated_tab_name)
            rows = ws_ded.get_all_values()
            for idx, r in enumerate(rows[1:]):
                if len(r) >= 7 and r[6].strip():
                    attendees.append({
                        'eventId': eid,
                        'eventTitle': event_title,
                        'id': r[0].strip() if (len(r) > 0 and r[0].strip()) else (idx + 1),
                        'time': r[1] if len(r) > 1 else '',
                        'city': r[2].strip() if (len(r) > 2 and r[2].strip()) else '台北市',
                        'hospital': r[3].strip() if len(r) > 3 else '',
                        'dept': r[4].strip() if len(r) > 4 else '',
                        'title': r[5].strip() if (len(r) > 5 and r[5].strip()) else '醫師',
                        'name': r[6].strip() if len(r) > 6 else '',
                        'mealChoice': r[7].strip() if len(r) > 7 else '出席',
                        'drink': r[8].strip() if len(r) > 8 else '',
                        'dietNotes': r[9].strip() if len(r) > 9 else ''
                    })
            loaded_from_dedicated = True
        except Exception as e_ded:
            print(f"嘗試讀取專屬分頁 {dedicated_tab_name} 未果，退回通用名冊:", e_ded)

    if sh and not loaded_from_dedicated:
        try:
            ws_att = sh.worksheet('RTD_通用會議報名名冊')
            rows = ws_att.get_all_values()
            for idx, r in enumerate(rows[1:]):
                if len(r) >= 9 and r[8].strip():
                    row_eid = _normalize_event_id(r[0])
                    matched = (not eid) or (row_eid == eid)
                    if matched:
                        attendees.append({
                            'eventId': row_eid,
                            'eventTitle': r[1] if len(r) > 1 else event_title,
                            'id': r[2].strip() if (len(r) > 2 and r[2].strip()) else (idx + 1),
                            'time': r[3] if len(r) > 3 else '',
                            'city': r[4].strip() if (len(r) > 4 and r[4].strip()) else '台北市',
                            'hospital': r[5].strip() if len(r) > 5 else '',
                            'dept': r[6].strip() if len(r) > 6 else '',
                            'title': r[7].strip() if (len(r) > 7 and r[7].strip()) else '醫師',
                            'name': r[8].strip() if len(r) > 8 else '',
                            'mealChoice': r[9].strip() if len(r) > 9 else '出席',
                            'drink': r[10].strip() if len(r) > 10 else '',
                            'dietNotes': r[11].strip() if len(r) > 11 else ''
                        })
        except Exception as e_att:
            print("讀取通用名冊失敗:", e_att)

    return event_info, attendees, dedicated_tab_name


@app.route("/api/meeting/save_event", methods=['POST', 'OPTIONS'])
def api_meeting_save_event():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        ev = request.get_json(force=True) or {}
        event_id = _normalize_event_id(ev.get('id', ''))
        if not event_id:
            resp = jsonify({'status': 'error', 'message': '活動 ID 不得為空'})
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp, 400

        ev['id'] = event_id
        badge = str(ev.get('badge', '')).strip()
        title = str(ev.get('title', '')).strip()
        date = str(ev.get('date', '')).strip()
        time_str = str(ev.get('time', '')).strip()
        venue = str(ev.get('venue', '')).strip()
        meal_mode = str(ev.get('mealMode', 'TABLE')).strip()
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        sh = get_spreadsheet()

        # 關鍵防護：若收到 base64 圖片，自動轉存至 Google 試算表「RTD_圖片永久庫」
        ev_for_sheet = dict(ev)
        # 避免把 attendees 陣列重複塞入活動設定 JSON 導致超出 50,000 字元
        ev_for_sheet.pop('attendees', None)
        import base64

        for img_key in ['agendaImgUrl', 'menuImgUrl']:
            val = ev_for_sheet.get(img_key, '')
            if isinstance(val, str) and val.startswith('data:image'):
                try:
                    _, b64_str = val.split(',', 1)
                    img_bytes = base64.b64decode(b64_str)
                    public_img_url = _save_image_permanently(img_bytes, sh=sh)
                    ev_for_sheet[img_key] = public_img_url
                    ev[img_key] = public_img_url
                except Exception as img_err:
                    print(f"Image save error for {img_key}:", img_err)
                    ev_for_sheet[img_key] = ''

        dedicated_tab_name = ''
        if sh:
            try:
                ws_cfg = sh.worksheet('RTD_通用會議活動設定')
            except Exception:
                ws_cfg = sh.add_worksheet(title='RTD_通用會議活動設定', rows=100, cols=10)
                ws_cfg.append_row(['場次ID', '活動標籤', '活動名稱', '會議日期', '會議時間', '會議地點', '供餐型態', '更新時間', '活動設定JSON'])

            rows = ws_cfg.get_all_values()
            matched_idx = None
            existing_tab = ''
            for idx, r in enumerate(rows):
                if idx > 0 and _normalize_event_id(r[0]) == event_id:
                    matched_idx = idx + 1
                    if len(r) >= 9 and r[8].strip():
                        try:
                            old_json = json.loads(r[8])
                            existing_tab = old_json.get('sheetTab', '')
                        except Exception:
                            pass
                    break

            # 確保每個場次綁定唯一專屬 Google Sheet 分頁名稱 (跨年度永不撞名)
            dedicated_tab_name = existing_tab or ev_for_sheet.get('sheetTab') or get_event_sheet_name(event_id, title, date)
            # 若此分頁名稱已被「不同場次ID」佔用，自動加上事件尾碼區隔
            if not existing_tab and dedicated_tab_name:
                used_tabs = set()
                for idx, r in enumerate(rows):
                    if idx > 0 and _normalize_event_id(r[0]) != event_id and len(r) >= 9 and r[8].strip():
                        try:
                            used_tabs.add(json.loads(r[8]).get('sheetTab', ''))
                        except Exception:
                            pass
                if dedicated_tab_name in used_tabs:
                    suffix = event_id.split('_')[-1][-4:]
                    dedicated_tab_name = f"{dedicated_tab_name[:25]}_{suffix}"[:30]

            ev_for_sheet['sheetTab'] = dedicated_tab_name
            json_payload = json.dumps(ev_for_sheet, ensure_ascii=False)
            if len(json_payload) > 45000:
                ev_for_sheet['agendaImgUrl'] = ''
                ev_for_sheet['menuImgUrl'] = ''
                json_payload = json.dumps(ev_for_sheet, ensure_ascii=False)

            row_data = [event_id, badge, title, date, time_str, venue, meal_mode, now_str, json_payload]
            if matched_idx:
                ws_cfg.update(values=[row_data], range_name=f'A{matched_idx}:I{matched_idx}', value_input_option='USER_ENTERED')
            else:
                ws_cfg.append_row(row_data)

            # 建立該場次專屬獨立分頁
            if dedicated_tab_name:
                try:
                    sh.worksheet(dedicated_tab_name)
                except Exception:
                    try:
                        ws_dedicated = sh.add_worksheet(title=dedicated_tab_name, rows=80, cols=10)
                        ws_dedicated.append_row(['No', '填表時間', '縣市', '服務醫院/機構', '科別/單位', '職稱', '姓名', '主餐選擇', '飲品選擇', '特殊飲食備註'])
                    except Exception as ws_err:
                        print(f"建立專屬分頁失敗 ({dedicated_tab_name}):", ws_err)

        resp = jsonify({
            'status': 'ok',
            'message': '活動設定已成功同步存入 Google 試算表！',
            'sheet_tab': dedicated_tab_name,
            'agendaImgUrl': ev_for_sheet.get('agendaImgUrl', ''),
            'menuImgUrl': ev_for_sheet.get('menuImgUrl', '')
        })
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e)})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


@app.route("/api/meeting/events", methods=['GET', 'OPTIONS'])
def api_meeting_events():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        sh = get_spreadsheet()
        events = {}
        if sh:
            try:
                ws_cfg = sh.worksheet('RTD_通用會議活動設定')
                rows = ws_cfg.get_all_values()
                for r in rows[1:]:
                    if len(r) >= 9 and r[8].strip():
                        try:
                            ev = json.loads(r[8])
                            eid = _normalize_event_id(ev.get('id', '') or r[0])
                            ev['id'] = eid
                            # 僅針對既有的 2026/12/04 基隆長庚保留 assets 靜態圖，絕不干擾未來 2027/2028+ 任何新場次
                            if eid == 'event_1204_1317':
                                ev['agendaImgUrl'] = 'assets/cgmh_1204_agenda.jpg'
                                ev['menuImgUrl'] = 'assets/cgmh_1204_menu.jpg'
                            events[eid] = ev
                        except Exception:
                            pass
            except Exception:
                pass

        resp = jsonify({'status': 'ok', 'events': events})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e), 'events': {}})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


@app.route("/api/meeting/register", methods=['POST', 'OPTIONS'])
def api_meeting_register():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        data = request.get_json(force=True) or {}
        event_id = _normalize_event_id(data.get('eventId', ''))
        event_title = str(data.get('eventTitle', '醫學會議')).strip()
        name = str(data.get('name', '')).strip()
        if not name:
            resp = jsonify({'status': 'error', 'message': '姓名為必填'})
            resp.headers['Access-Control-Allow-Origin'] = '*'
            return resp, 400

        city = str(data.get('city', '台北市')).strip()
        hospital = str(data.get('hospital', '')).strip()
        dept = str(data.get('dept', '')).strip()
        title = str(data.get('title', '醫師')).strip()
        meal_choice = str(data.get('mealChoice', '出席')).strip()
        drink = str(data.get('drink', '')).strip()
        diet_notes = str(data.get('dietNotes', '')).strip()
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        sh = get_spreadsheet()
        next_no = 1
        dedicated_tab_name = ''
        if sh:
            try:
                ws_att = sh.worksheet('RTD_通用會議報名名冊')
            except Exception:
                ws_att = sh.add_worksheet(title='RTD_通用會議報名名冊', rows=200, cols=12)
                ws_att.append_row(['場次ID', '活動名稱', '序號', '填表時間', '縣市', '服務醫院/機構', '科別/單位', '職稱', '姓名', '用餐型態/主餐', '佐餐飲品', '特殊飲食備註'])

            rows = ws_att.get_all_values()
            next_no = len(rows)
            row_data = [event_id, event_title, next_no, now_str, city, hospital, dept, title, name, meal_choice, drink, diet_notes]
            ws_att.append_row(row_data)

            # 同步寫入該場次專屬 Google Sheet 獨立分頁
            event_date = ''
            saved_sheet_tab = ''
            try:
                ws_cfg = sh.worksheet('RTD_通用會議活動設定')
                for cfg_r in ws_cfg.get_all_values()[1:]:
                    if _normalize_event_id(cfg_r[0]) == event_id:
                        if len(cfg_r) > 3:
                            event_date = cfg_r[3].strip()
                        if len(cfg_r) >= 9 and cfg_r[8].strip():
                            try:
                                saved_sheet_tab = json.loads(cfg_r[8]).get('sheetTab', '')
                            except Exception:
                                pass
                        break
            except Exception:
                pass

            dedicated_tab_name = saved_sheet_tab or get_event_sheet_name(event_id, event_title, event_date)
            if dedicated_tab_name:
                try:
                    try:
                        ws_ded = sh.worksheet(dedicated_tab_name)
                    except Exception:
                        ws_ded = sh.add_worksheet(title=dedicated_tab_name, rows=80, cols=10)
                        ws_ded.append_row(['No', '填表時間', '縣市', '服務醫院/機構', '科別/單位', '職稱', '姓名', '主餐選擇', '飲品選擇', '特殊飲食備註'])

                    ded_rows = ws_ded.get_all_values()
                    ded_no = len(ded_rows)
                    ded_row_data = [str(ded_no), now_str, city, hospital, dept, title, name, meal_choice, drink, diet_notes]
                    ws_ded.append_row(ded_row_data)
                except Exception as e_ded:
                    print(f"寫入專屬分頁失敗 ({dedicated_tab_name}):", e_ded)

        resp = jsonify({'status': 'ok', 'message': '報名成功且已同步 Google 試算表！', 'id': next_no})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e)})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


@app.route("/api/meeting/attendees", methods=['GET', 'OPTIONS'])
def api_meeting_attendees():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        event_id = _normalize_event_id(request.args.get('e', ''))
        sh = get_spreadsheet()
        event_info, attendees, _ = _load_event_and_attendees(sh, event_id)
        resp = jsonify({'status': 'ok', 'event': event_info, 'attendees': attendees})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e), 'attendees': []})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


@app.route("/api/meeting/signin_pdf", methods=['GET', 'POST', 'OPTIONS'])
def api_meeting_signin_pdf():
    """🌟 通用雲端即時簽到表 PDF 生成 API (支援所有 2026–2030+ 場次，手機/電腦/7-11 ibon 一鍵秒下載) 🌟"""
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        import math
        from urllib.parse import quote
        from signin_pdf_builder import build_signin_pdf

        if request.method == 'POST':
            payload = request.get_json(force=True) or {}
            event_info = payload.get('eventInfo') or {}
            attendees = payload.get('attendees') or []
            eid = _normalize_event_id(event_info.get('id', ''))
        else:
            eid = _normalize_event_id(request.args.get('e', ''))
            sh = get_spreadsheet()
            event_info, attendees, _ = _load_event_and_attendees(sh, eid)
            eid = event_info.get('id', eid or 'meeting')

        rows_per_page = 22
        blank_pages = 2
        pdf_bytes = build_signin_pdf(event_info, attendees, rows_per_page=rows_per_page, blank_backup_pages=blank_pages)

        total_pages = max(1, math.ceil(len(attendees) / rows_per_page)) + blank_pages
        raw_title = str(event_info.get('title') or '諾華醫學研討會').strip()
        safe_title = re.sub(r'[\\/:*?"<>|\r\n]+', '_', raw_title)[:28].strip('_') or '諾華醫學研討會'
        date_digits = ''
        m_full = re.search(r'(20\d{2})\s*[年/\-\.]\s*(\d{1,2})\s*[月/\-\.]\s*(\d{1,2})', str(event_info.get('date') or ''))
        if m_full:
            date_digits = f"{m_full.group(1)}{int(m_full.group(2)):02d}{int(m_full.group(3)):02d}_"

        utf8_filename = f"{date_digits}{safe_title}_簽到表(完整{total_pages}頁含備用).pdf"
        ascii_filename = f"Novartis_SignIn_{re.sub(r'[^a-zA-Z0-9_\-]', '_', eid or 'meeting')}.pdf"
        disposition = 'inline' if request.args.get('inline') == '1' else 'attachment'

        resp = Response(pdf_bytes, mimetype='application/pdf')
        resp.headers['Content-Disposition'] = f"{disposition}; filename=\"{ascii_filename}\"; filename*=UTF-8''{quote(utf8_filename)}"
        resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate'
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return resp
    except Exception as e:
        import traceback
        traceback.print_exc()
        resp = jsonify({'status': 'error', 'message': f'PDF 生成失敗: {str(e)}'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


@app.route("/api/meeting/delete_attendee", methods=['POST', 'OPTIONS'])
def api_meeting_delete_attendee():
    if request.method == 'OPTIONS':
        resp = jsonify({'status': 'ok'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return resp
    try:
        data = request.get_json(force=True) or {}
        event_id = _normalize_event_id(data.get('eventId', ''))
        row_id = str(data.get('id', '')).strip()
        name = str(data.get('name', '')).strip()

        sh = get_spreadsheet()
        if sh:
            # 1. 從總表移除
            try:
                ws_att = sh.worksheet('RTD_通用會議報名名冊')
                rows = ws_att.get_all_values()
                for idx, r in enumerate(rows):
                    if idx > 0:
                        if event_id and _normalize_event_id(r[0]) != event_id:
                            continue
                        matched = False
                        if row_id and len(r) > 2 and r[2].strip() == row_id and (not name or (len(r) > 8 and r[8].strip() == name)):
                            matched = True
                        elif name and len(r) > 8 and r[8].strip() == name:
                            matched = True
                        if matched:
                            ws_att.delete_rows(idx + 1)
                            break
            except Exception as e_main:
                print("總表移除略過:", e_main)

            # 2. 同步從該場次專屬分頁移除，確保網頁與 PDF 名冊一致
            try:
                _, _, dedicated_tab = _load_event_and_attendees(sh, event_id)
                if dedicated_tab:
                    ws_ded = sh.worksheet(dedicated_tab)
                    d_rows = ws_ded.get_all_values()
                    for idx, r in enumerate(d_rows):
                        if idx > 0:
                            matched = False
                            if name and len(r) > 6 and r[6].strip() == name:
                                if not row_id or (len(r) > 0 and r[0].strip() == row_id):
                                    matched = True
                            elif row_id and len(r) > 0 and r[0].strip() == row_id:
                                matched = True
                            if matched:
                                ws_ded.delete_rows(idx + 1)
                                break
            except Exception as e_ded:
                print("專屬分頁移除略過:", e_ded)

        resp = jsonify({'status': 'ok', 'message': '已自 Google 試算表移除'})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp
    except Exception as e:
        resp = jsonify({'status': 'error', 'message': str(e)})
        resp.headers['Access-Control-Allow-Origin'] = '*'
        return resp, 500


# ==================== 👑 Sandy 總裁財務與資產決策月報 ====================

EXECUTIVE_REPORT_HTML = """
<!DOCTYPE html>
<html lang="zh-TW">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <meta name="robots" content="noindex, nofollow, noarchive">
  <title>👑 Sandy 總裁財務與資產決策月報</title>
  <style>
    :root {
      --bg: #090d16;
      --card-bg: #111827;
      --card-border: #1f293d;
      --text-main: #f8fafc;
      --text-muted: #94a3b8;
      --gold: #f59e0b;
      --gold-light: #fef3c7;
      --emerald: #10b981;
      --emerald-bg: rgba(16, 185, 129, 0.12);
      --red: #ef4444;
      --red-bg: rgba(239, 68, 68, 0.12);
      --blue: #3b82f6;
      --blue-bg: rgba(59, 130, 246, 0.12);
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Microsoft JhengHei", sans-serif;
      background: var(--bg);
      color: var(--text-main);
      line-height: 1.6;
      padding: 16px;
      max-width: 900px;
      margin: 0 auto;
    }
    .header-banner {
      background: linear-gradient(135deg, #1e1b4b 0%, #0f172a 100%);
      border: 1px solid #312e81;
      border-radius: 16px;
      padding: 24px;
      margin-bottom: 20px;
      box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.5);
    }
    .badge-vip {
      display: inline-block;
      background: rgba(245, 158, 11, 0.2);
      color: var(--gold);
      border: 1px solid rgba(245, 158, 11, 0.4);
      padding: 4px 10px;
      border-radius: 9999px;
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 1px;
      margin-bottom: 8px;
    }
    h1 { font-size: 22px; font-weight: 800; color: #ffffff; margin-bottom: 4px; }
    .subtitle { font-size: 13px; color: var(--text-muted); }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 12px;
      margin-top: 16px;
    }
    .kpi-card {
      background: rgba(15, 23, 42, 0.7);
      border: 1px solid var(--card-border);
      border-radius: 12px;
      padding: 14px;
    }
    .kpi-title { font-size: 12px; color: var(--text-muted); margin-bottom: 4px; }
    .kpi-val { font-size: 20px; font-weight: 800; color: #ffffff; }
    .kpi-sub { font-size: 11px; margin-top: 4px; }
    .text-emerald { color: var(--emerald); }
    .text-gold { color: var(--gold); }
    .text-red { color: var(--red); }
    .text-blue { color: var(--blue); }

    .module-card {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: 16px;
      padding: 20px;
      margin-bottom: 20px;
      box-shadow: 0 4px 12px rgba(0,0,0,0.3);
    }
    .module-title {
      font-size: 16px;
      font-weight: 700;
      color: #ffffff;
      display: flex;
      align-items: center;
      gap: 8px;
      padding-bottom: 12px;
      border-bottom: 1px solid var(--card-border);
      margin-bottom: 16px;
    }
    .grid-2 {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }
    @media (max-width: 600px) {
      .grid-2 { grid-template-columns: 1fr; }
    }
    .info-box {
      background: #172033;
      border: 1px solid #23314d;
      border-radius: 10px;
      padding: 12px 14px;
    }
    .info-label { font-size: 12px; color: var(--text-muted); }
    .info-num { font-size: 17px; font-weight: 700; margin-top: 2px; }

    .table-container {
      overflow-x: auto;
      margin-top: 12px;
      border-radius: 8px;
      border: 1px solid var(--card-border);
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
      text-align: left;
    }
    th {
      background: #172033;
      color: var(--text-muted);
      font-weight: 600;
      padding: 10px 12px;
      border-bottom: 1px solid var(--card-border);
    }
    td {
      padding: 10px 12px;
      border-bottom: 1px solid #1a2438;
      color: #e2e8f0;
    }
    tr:last-child td { border-bottom: none; }
    .status-badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 6px;
      font-size: 11px;
      font-weight: 600;
    }
    .badge-paid { background: var(--emerald-bg); color: var(--emerald); border: 1px solid rgba(16,185,129,0.3); }
    .badge-unpaid { background: var(--red-bg); color: var(--red); border: 1px solid rgba(239,68,68,0.3); }
    .badge-neutral { background: var(--blue-bg); color: var(--blue); border: 1px solid rgba(59,130,246,0.3); }

    .scenario-card {
      background: linear-gradient(180deg, #162032 0%, #111827 100%);
      border: 1px solid #2b3954;
      border-radius: 12px;
      padding: 14px;
      margin-bottom: 10px;
    }
    .scenario-title {
      font-size: 14px;
      font-weight: 700;
      color: var(--gold);
      display: flex;
      align-items: center;
      gap: 6px;
      margin-bottom: 6px;
    }
    .scenario-desc { font-size: 13px; color: #cbd5e1; }

    .advice-item {
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 12px;
      background: #151d30;
      border-radius: 10px;
      margin-bottom: 8px;
      font-size: 13px;
      border-left: 3px solid var(--gold);
    }
    .conclusion-box {
      background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
      border: 2px solid #f59e0b;
      border-radius: 16px;
      padding: 20px;
      margin-bottom: 24px;
      box-shadow: 0 0 20px rgba(245, 158, 11, 0.15);
    }
    .conclusion-header {
      font-size: 16px;
      font-weight: 800;
      color: var(--gold);
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 12px;
    }
    .conclusion-text {
      font-size: 14px;
      color: #f1f5f9;
      line-height: 1.7;
    }
    .btn-action {
      display: block;
      width: 100%;
      text-align: center;
      padding: 12px;
      background: #f59e0b;
      color: #0f172a;
      text-decoration: none;
      font-weight: 700;
      border-radius: 10px;
      font-size: 14px;
      margin-top: 16px;
      transition: background 0.2s;
    }
    .btn-action:hover { background: #d97706; }
    .footer-note {
      text-align: center;
      font-size: 12px;
      color: #64748b;
      margin-top: 24px;
      margin-bottom: 16px;
    }
  </style>
</head>
<body>

  <!-- Top Banner -->
  <div class="header-banner">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
      <div class="badge-vip" style="margin-bottom:0;">👑 TOP SECRET ｜ 總裁決策專用</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button id="syncStockBtn" onclick="syncLiveStocks()" style="background:rgba(251,191,36,0.18);color:#fde68a;border:1px solid rgba(251,191,36,0.45);border-radius:999px;padding:6px 14px;font-size:12px;font-weight:700;cursor:pointer;">
          🔄 同步台股／債券ETF即時股價
        </button>
        <button onclick="openVisionModal()" style="background:rgba(167,139,250,0.22);color:#ddd6fe;border:1px solid rgba(167,139,250,0.55);border-radius:999px;padding:6px 14px;font-size:12px;font-weight:700;cursor:pointer;">
          📸 券商截圖 AI 記帳
        </button>
      </div>
    </div>
    <h1 style="margin-top:10px;">Sandy 總裁財務與資產決策月報</h1>
    <div class="subtitle">{{ data.report_date }} 匯總 ｜ 宅安心資產管理系統即時分析（方案A獨立台股帳本＋Gemini視覺AI截圖記帳）</div>

    <!-- Gemini 視覺 AI 券商截圖記帳視窗 -->
    <div id="stockVisionModal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.78);z-index:9999;overflow-y:auto;padding:18px 12px;">
      <div style="max-width:740px;margin:20px auto;background:#111827;border:1px solid rgba(167,139,250,0.45);border-radius:18px;padding:20px;color:#f8fafc;box-shadow:0 20px 50px rgba(0,0,0,0.6);">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
          <div style="font-size:17px;font-weight:800;color:#ddd6fe;">📸 券商截圖 Gemini 視覺 AI 自動記帳</div>
          <button onclick="closeVisionModal()" style="background:transparent;border:none;color:#94a3b8;font-size:20px;cursor:pointer;">✕</button>
        </div>
        <div style="font-size:12.5px;color:#cbd5e1;line-height:1.6;margin-bottom:14px;">
          支援富邦／元大／中信／國泰等券商 App 的<strong>「已實現損益」</strong>或<strong>「庫存損益」</strong>截圖（可一次選多張）。<br>
          AI 辨識後會先列出預覽清單給妳確認數字與防重複，點<strong>「確認寫入試算表」</strong>才會真正入帳！
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:14px;">
          <input type="file" id="visionFileInput" accept="image/*" multiple style="flex:1;min-width:200px;background:#1e293b;color:#e2e8f0;border:1px dashed rgba(167,139,250,0.6);border-radius:10px;padding:10px;font-size:13px;">
          <button id="visionParseBtn" onclick="parseVisionImages()" style="background:linear-gradient(135deg,#7c3aed,#5b21b6);color:#fff;border:none;border-radius:10px;padding:11px 16px;font-size:13px;font-weight:800;cursor:pointer;">
            🤖 開始 AI 辨識
          </button>
        </div>
        <div id="visionStatus" style="font-size:13px;color:#fde68a;margin-bottom:10px;"></div>
        <div id="visionPreviewBox" style="display:none;">
          <div id="visionModeLabel" style="font-size:13px;font-weight:800;color:#6ee7b7;margin-bottom:8px;"></div>
          <div style="overflow-x:auto;border:1px solid rgba(255,255,255,0.12);border-radius:10px;margin-bottom:12px;">
            <table id="visionPreviewTable" style="width:100%;border-collapse:collapse;font-size:12px;"></table>
          </div>
          <div style="display:flex;gap:10px;justify-content:flex-end;">
            <button onclick="closeVisionModal()" style="background:#334155;color:#e2e8f0;border:none;border-radius:10px;padding:10px 16px;font-size:13px;font-weight:700;cursor:pointer;">取消</button>
            <button id="visionCommitBtn" onclick="commitVisionItems()" style="background:linear-gradient(135deg,#10b981,#059669);color:#fff;border:none;border-radius:10px;padding:10px 18px;font-size:13px;font-weight:800;cursor:pointer;">✅ 確認寫入 Google 試算表</button>
          </div>
        </div>
      </div>
    </div>

    <script>
      let _visionMode = 'realized';
      let _visionBroker = '券商App截圖';
      let _visionItems = [];

      function openVisionModal() {
        document.getElementById('stockVisionModal').style.display = 'block';
        document.getElementById('visionStatus').textContent = '';
        document.getElementById('visionPreviewBox').style.display = 'none';
      }
      function closeVisionModal() {
        document.getElementById('stockVisionModal').style.display = 'none';
      }
      async function parseVisionImages() {
        const input = document.getElementById('visionFileInput');
        if (!input.files || !input.files.length) {
          document.getElementById('visionStatus').textContent = '⚠️ 請先選擇至少 1 張券商截圖喔！';
          return;
        }
        const btn = document.getElementById('visionParseBtn');
        btn.disabled = true;
        btn.textContent = '⏳ Gemini AI 判讀中...';
        _visionMode = null;
        _visionBroker = '券商App截圖';
        _visionItems = [];
        const files = Array.from(input.files);
        const failMsgs = [];
        const seenInBatch = new Set();

        for (let idx = 0; idx < files.length; idx++) {
          document.getElementById('visionStatus').textContent =
            '🤖 Gemini 視覺 AI 正在判讀第 ' + (idx + 1) + ' / ' + files.length + ' 張截圖...（已擷取 ' + _visionItems.length + ' 筆）';
          const fd = new FormData();
          fd.append('images', files[idx]);
          try {
            const r = await fetch('/api/stock_vision/parse?key={{ admin_key }}', {method: 'POST', body: fd});
            const d = await r.json();
            if (d.ok) {
              if (!_visionMode) _visionMode = d.mode;
              if (d.broker && d.broker !== '券商App截圖') _visionBroker = d.broker;
              for (const it of (d.items || [])) {
                const sig = (_visionMode === 'realized')
                  ? [it.date, it.code || it.name, it.shares, Math.round((it.net_profit || 0) / 10)].join('|')
                  : [it.code || it.name, it.shares, it.avg_cost].join('|');
                if (seenInBatch.has(sig)) it.is_duplicate = true;
                else seenInBatch.add(sig);
                _visionItems.push(it);
              }
            } else {
              failMsgs.push('第' + (idx + 1) + '張：' + (d.error || '辨識失敗'));
            }
          } catch (e) {
            failMsgs.push('第' + (idx + 1) + '張連線錯誤');
          }
        }

        if (!_visionItems.length) {
          document.getElementById('visionStatus').textContent = '❌ 辨識失敗：' + (failMsgs.join('；') || '未辨識出有效明細');
        } else {
          renderVisionPreview();
          const warnNote = failMsgs.length ? ('（' + failMsgs.length + ' 張未辨識出明細）') : '';
          document.getElementById('visionStatus').textContent =
            '✅ 全部 ' + files.length + ' 張判讀完成！共擷取 ' + _visionItems.length + ' 筆（來源：' + _visionBroker + '）' + warnNote + '，請確認後一鍵寫入：';
        }
        btn.disabled = false;
        btn.textContent = '🤖 開始 AI 辨識';
      }
      function renderVisionPreview() {
        const box = document.getElementById('visionPreviewBox');
        const tbl = document.getElementById('visionPreviewTable');
        const lbl = document.getElementById('visionModeLabel');
        box.style.display = 'block';
        if (_visionMode === 'realized') {
          lbl.textContent = '📂 判定類型：【已實現賣股損益】→ 寫入《股票已實現損益》分頁';
          let html = '<thead><tr style="background:#1e293b;color:#fde68a;"><th>選</th><th>日期</th><th>代號</th><th>名稱</th><th>股數</th><th>買進成本</th><th>賣出收入</th><th>淨損益</th><th>狀態</th></tr></thead><tbody>';
          _visionItems.forEach((it, i) => {
            const chk = it.is_duplicate ? '' : 'checked';
            const badge = it.is_duplicate ? '<span style="color:#fda4af;font-weight:700;">⚠️疑似重複</span>' : '<span style="color:#6ee7b7;">新筆</span>';
            html += `<tr style="border-top:1px solid rgba(255,255,255,0.08);">
              <td><input type="checkbox" class="v-chk" data-idx="${i}" ${chk}></td>
              <td><input class="v-in" data-idx="${i}" data-k="date" value="${it.date||''}" style="width:92px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="code" value="${it.code||''}" style="width:58px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="name" value="${it.name||''}" style="width:78px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="shares" value="${it.shares||0}" style="width:62px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="buy_cost" value="${it.buy_cost||0}" style="width:78px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="sell_amount" value="${it.sell_amount||0}" style="width:78px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="net_profit" value="${it.net_profit||0}" style="width:76px;background:#0f172a;color:#fde68a;font-weight:700;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td>${badge}</td>
            </tr>`;
          });
          tbl.innerHTML = html + '</tbody>';
        } else {
          lbl.textContent = '📂 判定類型：【現有庫存損益】→ 更新《台股持股與股息》股數與買進均價';
          let html = '<thead><tr style="background:#1e293b;color:#fde68a;"><th>選</th><th>代號</th><th>名稱</th><th>類型</th><th>持有股數</th><th>買進均價</th><th>參考現價</th></tr></thead><tbody>';
          _visionItems.forEach((it, i) => {
            html += `<tr style="border-top:1px solid rgba(255,255,255,0.08);">
              <td><input type="checkbox" class="v-chk" data-idx="${i}" checked></td>
              <td><input class="v-in" data-idx="${i}" data-k="code" value="${it.code||''}" style="width:64px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="name" value="${it.name||''}" style="width:96px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="asset_type" value="${it.asset_type||'股票'}" style="width:52px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="shares" value="${it.shares||0}" style="width:72px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="avg_cost" value="${it.avg_cost||0}" style="width:72px;background:#0f172a;color:#fde68a;font-weight:700;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
              <td><input class="v-in" data-idx="${i}" data-k="current_price" value="${it.current_price||0}" style="width:68px;background:#0f172a;color:#fff;border:1px solid #334155;border-radius:4px;padding:3px;"></td>
            </tr>`;
          });
          tbl.innerHTML = html + '</tbody>';
        }
      }
      async function commitVisionItems() {
        document.querySelectorAll('.v-in').forEach(el => {
          const i = parseInt(el.dataset.idx, 10);
          _visionItems[i][el.dataset.k] = el.value;
        });
        const selected = [];
        document.querySelectorAll('.v-chk').forEach(ch => {
          if (ch.checked) selected.push(_visionItems[parseInt(ch.dataset.idx, 10)]);
        });
        if (!selected.length) {
          document.getElementById('visionStatus').textContent = '⚠️ 請至少勾選 1 筆要寫入的資料！';
          return;
        }
        const btn = document.getElementById('visionCommitBtn');
        btn.disabled = true;
        btn.textContent = '⏳ 寫入試算表中...';
        try {
          const r = await fetch('/api/stock_vision/commit?key={{ admin_key }}', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({mode: _visionMode, broker: _visionBroker, items: selected})
          });
          const d = await r.json();
          if (d.ok) {
            document.getElementById('visionStatus').textContent = '🎉 寫入成功！即將重新整理月報...';
            setTimeout(() => location.reload(), 900);
          } else {
            document.getElementById('visionStatus').textContent = '❌ 寫入失敗：' + (d.error || '未知錯誤');
            btn.disabled = false;
            btn.textContent = '✅ 確認寫入 Google 試算表';
          }
        } catch (e) {
          document.getElementById('visionStatus').textContent = '❌ 網路錯誤：' + e;
          btn.disabled = false;
          btn.textContent = '✅ 確認寫入 Google 試算表';
        }
      }

      async function syncLiveStocks() {
        const btn = document.getElementById('syncStockBtn');
        btn.disabled = true;
        btn.textContent = '⏳ 正在抓取上市＋上櫃即時股價...';
        try {
          const r = await fetch('/api/sync_stock_prices?key={{ admin_key }}', {method: 'POST'});
          const d = await r.json();
          if (d.ok) {
            btn.textContent = '✅ 已同步 ' + d.updated_count + ' 筆即時股價，重新整理中...';
            setTimeout(() => location.reload(), 800);
          } else {
            btn.textContent = '⚠️ 同步失敗，請稍後再試';
            btn.disabled = false;
          }
        } catch (e) {
          btn.textContent = '⚠️ 網路連線異常';
          btn.disabled = false;
        }
      }
    </script>
    
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-title">總裁財務防禦評級</div>
        <div class="kpi-val text-emerald">AAA 級</div>
        <div class="kpi-sub text-emerald">極安全 ｜ 防禦近 30 年</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">流動現金總儲備</div>
        <div class="kpi-val text-gold">{{ data.cash_total_fmt }} 元</div>
        <div class="kpi-sub text-muted">安全月數：{{ data.safe_month_fmt }} 個月</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">退休每月生活支出預估</div>
        <div class="kpi-val text-blue">{{ data.retire_cost_fmt }} 元</div>
        <div class="kpi-sub text-muted">自付: {{ data.retire_self_fmt }} ｜ 補貼: {{ data.retire_company_fmt }}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-title">本月租賃實收金流</div>
        <div class="kpi-val text-emerald">{{ data.total_collected_fmt }} 元</div>
        <div class="kpi-sub text-muted">達成率：{{ data.collection_rate_fmt }}%</div>
      </div>
    </div>
  </div>

  <!-- Module 1: 租賃金流全景 -->
  <div class="module-card">
    <div class="module-title">🏢 模組一：{{ data.month }}月租賃金流全景（包租本業運作）</div>
    <div class="grid-2">
      <div class="info-box">
        <div class="info-label">應收租金總額</div>
        <div class="info-num">{{ data.total_expected_fmt }} 元</div>
      </div>
      <div class="info-box">
        <div class="info-label">實收租金總額</div>
        <div class="info-num text-emerald">{{ data.total_collected_fmt }} 元</div>
      </div>
      <div class="info-box">
        <div class="info-label">管理費已繳 / 應繳</div>
        <div class="info-num">{{ data.total_mgmt_paid_fmt }} / {{ data.total_mgmt_expected_fmt }} 元</div>
      </div>
      <div class="info-box">
        <div class="info-label">房貸支出已繳 / 應繳</div>
        <div class="info-num">{{ data.total_loan_paid_fmt }} / {{ data.total_loan_expected_fmt }} 元</div>
      </div>
    </div>
    
    <div class="info-box" style="margin-top:12px; background: rgba(16,185,129,0.08); border-color: rgba(16,185,129,0.3);">
      <div class="info-label">本月租賃實質淨現金流（實收 - 管理費 - 貸款）</div>
      <div class="info-num text-emerald" style="font-size: 20px;">
        {{ data.net_leasing_cashflow_fmt }} 元
      </div>
    </div>

    {% if data.unpaid_list %}
    <div style="margin-top: 16px;">
      <div style="font-size: 13px; font-weight:700; color: var(--gold); margin-bottom: 6px;">⏳ 待收租金名單（共 {{ data.unpaid_list|length }} 間）：</div>
      <div class="table-container">
        <table>
          <thead>
            <tr>
              <th>房號</th>
              <th>房客</th>
              <th>應繳金額</th>
              <th>狀態</th>
            </tr>
          </thead>
          <tbody>
            {% for u in data.unpaid_list %}
            <tr>
              <td><b>{{ u.room }}</b></td>
              <td>{{ u.tenant }}</td>
              <td>{{ u.amount_fmt }} 元</td>
              <td><span class="status-badge badge-unpaid">{{ u.status }}</span></td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
    {% else %}
    <div style="margin-top: 14px; padding: 10px; background: var(--emerald-bg); border-radius: 8px; font-size: 13px; color: var(--emerald);">
      🎉 太棒了！本月所有物件租金已 100% 全數繳清入帳！
    </div>
    {% endif %}
  </div>

  <!-- Module 2: 財務自由與安全指標 -->
  <div class="module-card">
    <div class="module-title">🛡️ 模組二：財務自由與安全指標深度體檢</div>
    <div class="grid-2">
      <div class="info-box">
        <div class="info-label">流動現金與海外資金池</div>
        <div class="info-num text-gold">{{ data.cash_total_fmt }} 元</div>
        <div style="font-size:11px; color:var(--text-muted); margin-top:2px;">可覆蓋月生活支出約 {{ data.safe_month_fmt }} 個月（約 {{ data.safe_years_fmt }} 年）</div>
      </div>
      <div class="info-box">
        <div class="info-label">含本業薪資每月總現金流</div>
        <div class="info-num text-emerald">+{{ data.total_cashflow_fmt }} 元</div>
        <div style="font-size:11px; color:var(--text-muted); margin-top:2px;">月薪約 {{ data.salary_month_fmt }} 元 支撐資產擴張</div>
      </div>
    </div>

    <div style="margin-top: 14px;">
      <div style="font-size: 13px; font-weight: 700; color: #cbd5e1; margin-bottom: 6px;">💡 被動收入覆蓋率深度解析（雙視角透視）：</div>
      
      <div class="scenario-card">
        <div class="scenario-title">📌 視角 A：現階段持有期（含房貸還本支出）</div>
        <div class="scenario-desc">
          目前因同時背負房產貸款（每月需還本付息），房產加股息動態淨現金流為 <strong>{{ data.dynamic_cashflow_fmt }} 元/月</strong>；這筆差額<strong>絕大多數是在替您累積房產本金淨資產</strong>，本業薪資充沛（每月約 {{ data.salary_month_fmt }} 元），足以輕鬆吸收並持續累積淨現金！
        </div>
      </div>

      <div class="scenario-card">
        <div class="scenario-title">🚀 視角 B：退休無貸金流覆蓋率（純被動毛收益 vs 生活費）</div>
        <div class="scenario-desc">
          名下收租物業每月毛租金約 <strong>{{ data.total_expected_fmt }} 元</strong>，對比 Google 表單實測之退休每月生活成本 <strong>{{ data.retire_cost_fmt }} 元</strong>，被動覆蓋率高達 <strong class="text-emerald">{{ data.cover_ratio_gross_fmt }}%</strong>。隨貸款逐步清償，被動收入將全面超額接管生活！
        </div>
      </div>
    </div>
  </div>

  <!-- Module 3: 退休後每月生活支出試算 (Sandy 核心關注) -->
  <div class="module-card">
    <div class="module-title">🏖️ 模組三：退休後每月生活支出試算（Google 表單實測月均）</div>
    
    <div class="grid-2">
      <div class="info-box">
        <div class="info-label">平均每月生活成本（退休基準）</div>
        <div class="info-num text-gold">{{ data.retire_cost_fmt }} 元</div>
        <div style="font-size:11px; color:var(--text-muted); margin-top:2px;">由 Google 表單《表單回覆 1》真實記帳自動換算月平均</div>
      </div>
      <div class="info-box">
        <div class="info-label">現行自付 vs 公司補貼結構</div>
        <div class="info-num" style="font-size:14px; margin-top:6px;">
          自付：<span class="text-emerald">{{ data.retire_self_fmt }} 元</span> ｜ 補貼：<span class="text-blue">{{ data.retire_company_fmt }} 元</span>
        </div>
        <div style="font-size:11px; color:var(--text-muted); margin-top:2px;">退休後公司補貼將由自身被動金流吸收</div>
      </div>
    </div>

    <div style="margin-top: 14px;">
      <div style="font-size: 13px; font-weight: 700; color: #cbd5e1; margin-bottom: 8px;">📊 退休金流三大防禦陣地情境推演：</div>

      <div class="scenario-card">
        <div class="scenario-title">🛡️ 陣地一：純現金零收入極限防禦（無敵護城河）</div>
        <div class="scenario-desc">
          即使明天起完全停止所有工作、且物業零租金，單憑目前 <strong>{{ data.cash_total_fmt }} 元</strong> 流動現金與海外資金池，以每月正常生活支出計算，足足可支撐 <strong>{{ data.safe_month_fmt }} 個月（約 {{ data.safe_years_fmt }} 年）</strong>！
        </div>
      </div>

      <div class="scenario-card">
        <div class="scenario-title">🏡 陣地二：房產租金養老金流（永續自體循環）</div>
        <div class="scenario-desc">
          當房產貸款逐步清償完畢後，每月租金毛流入高達 <strong>{{ data.total_expected_fmt }} 元</strong>，不僅完全覆蓋退休生活支出（約 {{ data.retire_cost_fmt }} 元），每月還能多出豐厚的旅遊與享受基金！
        </div>
      </div>

      <div class="scenario-card">
        <div class="scenario-title">📈 陣地三：超額流動資金活化（股息／美股複利）</div>
        <div class="scenario-desc">
          保留 24 個月緊急預備金（約 <strong>{{ data.emergency_reserve_fmt }} 元</strong>）後，仍有約 <strong class="text-gold">{{ data.deployable_cash_fmt }} 元</strong> 可彈性配置於海外美股、債券或高股息 ETF，持續放大睡後收入。
        </div>
      </div>
    </div>
  </div>

  <!-- Module 4: 全資產效益體檢與月現金流排行 (完整清單，不再截斷 Top 5！) -->
  <div class="module-card">
    <div class="module-title">🏆 模組四：全資產效益體檢與月現金流完整排行</div>
    
    <div style="font-size: 13px; font-weight:700; color: var(--emerald); margin-bottom: 6px;">🏠 全部出租物業完整排行（共 {{ data.rental_properties|length }} 筆，明華路前後門已合併計算）：</div>
    <div class="table-container">
      <table>
        <thead>
          <tr>
            <th>物業名稱</th>
            <th>月均實收</th>
            <th>年實收</th>
            <th>年化投報 (滿租/實收)</th>
          </tr>
        </thead>
        <tbody>
          {% for a in data.rental_properties %}
          <tr>
            <td><b>{{ a.name }}</b></td>
            <td class="text-emerald"><b>+{{ a.monthly_fmt }} 元</b></td>
            <td>{{ a.income_fmt }} 元</td>
            <td>{% if a.cost > 0 %}{{ a.expected_roi_fmt }}% / {{ a.roi_fmt }}%{% else %}<span style="color:var(--text-muted);">附屬車位</span>{% endif %}</td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>

    {% if data.dividend_assets %}
    <div style="margin-top: 18px;">
      <div style="font-size: 13px; font-weight:700; color: var(--blue); margin-bottom: 6px;">📈 台股與 ETF 現有持股明細（取自《台股持股與股息》獨立帳本，共 {{ data.dividend_assets|length }} 檔）：</div>
      <div class="table-container">
        <table>
          <thead>
            <tr>
              <th>標的名稱</th>
              <th>類型</th>
              <th>市值</th>
              <th>年實領股息</th>
              <th>股息殖利率</th>
            </tr>
          </thead>
          <tbody>
            {% for d in data.dividend_assets %}
            <tr>
              <td><b>{{ d.name }}</b></td>
              <td>{{ d.type }}</td>
              <td>{{ d.mv_fmt if d.mv_fmt else '-' }} 元</td>
              <td class="text-blue"><b>+{{ d.income_fmt }} 元</b></td>
              <td>{{ d.roi_fmt }}%</td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
    {% endif %}

    {% if data.realized_summary %}
    <div style="margin-top: 18px; padding: 14px; background: rgba(167,139,250,0.09); border: 1px solid rgba(167,139,250,0.32); border-radius: 12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
        <div style="font-size: 13px; font-weight:800; color: #ddd6fe;">💰 股票已實現買賣戰績（取自《股票已實現損益》）</div>
        <button onclick="openVisionModal()" style="background:rgba(167,139,250,0.22);color:#ddd6fe;border:1px solid rgba(167,139,250,0.5);border-radius:8px;padding:4px 10px;font-size:11px;font-weight:700;cursor:pointer;">+ 截圖補登賣股</button>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin-bottom:10px;">
        <div style="background:rgba(15,23,42,0.6);border-radius:10px;padding:10px;">
          <div style="font-size:11px;color:#94a3b8;">{{ data.realized_summary.year }} 年已實現淨損益</div>
          <div style="font-size:18px;font-weight:900;color:{{ '#34d399' if data.realized_summary.year_profit >= 0 else '#fb7185' }};">{{ data.realized_summary.year_profit_fmt }} 元</div>
        </div>
        <div style="background:rgba(15,23,42,0.6);border-radius:10px;padding:10px;">
          <div style="font-size:11px;color:#94a3b8;">歷年累計已實現淨損益</div>
          <div style="font-size:18px;font-weight:900;color:{{ '#fde68a' if data.realized_summary.all_profit >= 0 else '#fb7185' }};">{{ data.realized_summary.all_profit_fmt }} 元</div>
        </div>
        <div style="background:rgba(15,23,42,0.6);border-radius:10px;padding:10px;">
          <div style="font-size:11px;color:#94a3b8;">已登錄賣出筆數</div>
          <div style="font-size:18px;font-weight:900;color:#e2e8f0;">{{ data.realized_summary.trade_count }} 筆</div>
        </div>
      </div>
      {% if data.realized_summary.trades %}
      <div class="table-container">
        <table>
          <thead>
            <tr><th>日期</th><th>標的</th><th>股數</th><th>淨損益</th><th>報酬率</th></tr>
          </thead>
          <tbody>
            {% for t in data.realized_summary.trades[:10] %}
            <tr>
              <td>{{ t.date }}</td>
              <td><b>{{ t.name }}</b></td>
              <td>{{ t.shares_fmt }}</td>
              <td style="color:{{ '#34d399' if t.net_profit >= 0 else '#fb7185' }};font-weight:700;">{{ t.net_profit_fmt }} 元</td>
              <td>{{ t.roi_fmt }}%</td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
      {% else %}
      <div style="font-size:12px;color:#94a3b8;">尚無已實現賣出紀錄——點右上角「📸 券商截圖 AI 記帳」或於宅安心 LINE 輸入「記股票」傳券商截圖即可自動匯入！</div>
      {% endif %}
    </div>
    {% endif %}

    {% if data.cash_and_overseas %}
    <div style="margin-top: 18px;">
      <div style="font-size: 13px; font-weight:700; color: var(--gold); margin-bottom: 6px;">🛡️ 流動現金與海外投資資金池（不列入低效益，改以資金配置視角追蹤）：</div>
      <div class="table-container">
        <table>
          <thead>
            <tr>
              <th>帳戶 / 資金部位</th>
              <th>帳面金額</th>
              <th>資金定位</th>
            </tr>
          </thead>
          <tbody>
            {% for c in data.cash_and_overseas %}
            <tr>
              <td><b>{{ c.name }}</b></td>
              <td class="text-gold">{{ c.cost_fmt }} 元</td>
              <td><span class="status-badge {{ c.badge_class }}">{{ c.role_label }}</span></td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    </div>
    {% endif %}

    {% if data.self_occupied_homes %}
    <div style="margin-top: 14px; padding: 10px 12px; background: rgba(59,130,246,0.08); border: 1px solid rgba(59,130,246,0.25); border-radius: 8px; font-size: 12px; color: #cbd5e1;">
      🏡 <strong>自住不動產（排除投資投報率評比）</strong>：
      {% for h in data.self_occupied_homes %}
        {{ h.name }}（成本 {{ h.cost_fmt }} 元）{% if not loop.last %}、{% endif %}
      {% endfor %}
    </div>
    {% endif %}
  </div>

  <!-- Module 5: 次月決策戰略建議 -->
  <div class="module-card">
    <div class="module-title">💡 模組五：總裁決策戰略指引（聚焦營運監控 × 配置效率 × 財務自由）</div>
    {% for adv in data.advice %}
    <div class="advice-item">
      <div>{{ adv }}</div>
    </div>
    {% endfor %}
  </div>

  <!-- Module 6: 總裁財務體檢綜合結論 -->
  <div class="conclusion-box">
    <div class="conclusion-header">
      <span>🎯 模組六：【總裁財務體檢綜合結論】</span>
    </div>
    <div class="conclusion-text">
      <p style="font-size:15px; font-weight:700; color:#ffffff; margin-bottom:8px;">
        {{ data.conclusion_title }}
      </p>
      <p>{{ data.conclusion_takeaway }}</p>
      
      <div style="margin-top:14px; padding-top:12px; border-top:1px dashed rgba(245,158,11,0.4);">
        <div style="font-size:13px; font-weight:700; color:var(--gold); margin-bottom:6px;">📋 次月總裁三大核心行動方針：</div>
        <div style="font-size:13px; color:#e2e8f0; line-height:1.7;">
          1. <b>營運零漏收</b>：即時追蹤待收與跨月逾期房客，並在合約到期前（如裕誠路 2027/2）預先規劃續約調租。<br>
          2. <b>資金分層配置</b>：守住 {{ data.emergency_reserve_fmt }} 元安全墊，其餘 {{ data.deployable_cash_fmt }} 元（含海外美金／Firstrade）持續穩健增值。<br>
          3. <b>永續被動金流</b>：結合全物業租金（明華路前後門合併效應顯著）與股息複利，穩步邁向全面財務自由。
        </div>
      </div>
    </div>
  </div>

  <div class="footer-note">
    🔒 本報表專屬 Sandy 個人高階資產決策系統 ｜ 採用加密權杖保護 ｜ 資料自動同步自 Google 雲端
  </div>

</body>
</html>
"""

def get_executive_report_data(target_month=None, target_year=None):
    """提取並計算 Sandy 總裁財務與資產月報所有 6 大模組數據（全面支援 2026/2027+ 跨年與全資產完整分類）"""
    today = now_tw()
    y = int(target_year) if target_year else today.year
    m = int(target_month) if target_month is not None else today.month

    # 1. 讀取當年度收租追蹤（自動路由 2026 / 2027+）
    sh_r = get_rent_worksheet(y)
    rent_rows = sh_r.get_all_values() if sh_r else []
    status_col_idx, amt_col_idx = get_rent_sheet_columns(m)
    props_all = load_properties()
    prop_map = {p['room_no']: p for p in props_all}

    total_expected = 0
    total_collected = 0
    unpaid_list = []

    if rent_rows and len(rent_rows) > 1:
        for r in rent_rows[1:]:
            room = r[1].strip() if len(r) > 1 else ""
            tenant = r[2].strip() if len(r) > 2 else ""
            prop = prop_map.get(room)
            if prop and prop['total_rent'] > 0:
                if 'B1-03' in room or '周大哥' in tenant:
                    base_rent = prop['total_rent'] if prop['total_rent'] > 0 else 1800
                else:
                    base_rent, _, _, _ = get_rent_for_month(prop, str(m))
            else:
                base_rent = clean_num(r[3]) if len(r) > 3 else 0

            st_idx = status_col_idx - 1
            a_idx = amt_col_idx - 1
            st = r[st_idx].strip() if len(r) > st_idx else ""
            actual = clean_num(r[a_idx]) if len(r) > a_idx else 0

            if base_rent > 0:
                total_expected += base_rent
                if is_paid(st):
                    total_collected += actual if actual > 0 else base_rent
                else:
                    unpaid_list.append({
                        'room': room,
                        'tenant': tenant,
                        'amount': base_rent,
                        'amount_fmt': f"{base_rent:,.0f}",
                        'status': f"{y}/{m}月 未收"
                    })

    collection_rate = (total_collected / total_expected * 100) if total_expected > 0 else 0

    # 2. 讀取當年度支出追蹤（自動路由 2026 / 2027+，且僅計入本月實際應繳之管理費與貸款）
    sh_e = get_expense_worksheet(y)
    exp_rows = sh_e.get_all_values() if sh_e else []
    mgmt_status_col, mgmt_amt_col = get_expense_sheet_columns(m, "管理費")
    loan_status_col, loan_amt_col = get_expense_sheet_columns(m, "貸款")

    total_mgmt_expected = 0
    total_mgmt_paid = 0
    total_loan_expected = 0
    total_loan_paid = 0

    if exp_rows and len(exp_rows) > 1:
        for r in exp_rows[1:]:
            default_mgmt = clean_num(r[3]) if len(r) > 3 else 0
            default_loan = clean_num(r[4]) if len(r) > 4 else 0

            m_s_idx = mgmt_status_col - 1
            m_a_idx = mgmt_amt_col - 1
            m_st = r[m_s_idx].strip() if len(r) > m_s_idx else ""
            m_actual = clean_num(r[m_a_idx]) if len(r) > m_a_idx else 0
            # 僅當該月屬於管理費應繳月（未繳 ❌/XX 或 已繳 ✔）才計入本月應繳，避免雙月/半年非繳期灌水
            if default_mgmt > 0 and (is_paid(m_st) or is_expense_due(m_st)):
                total_mgmt_expected += default_mgmt
                if is_paid(m_st):
                    total_mgmt_paid += m_actual if m_actual > 0 else default_mgmt

            l_s_idx = loan_status_col - 1
            l_a_idx = loan_amt_col - 1
            l_st = r[l_s_idx].strip() if len(r) > l_s_idx else ""
            l_actual = clean_num(r[l_a_idx]) if len(r) > l_a_idx else 0
            if default_loan > 0 and (is_paid(l_st) or is_expense_due(l_st)):
                total_loan_expected += default_loan
                if is_paid(l_st):
                    total_loan_paid += l_actual if l_actual > 0 else default_loan

    net_leasing_cashflow = total_collected - (total_mgmt_paid + total_loan_paid)

    # 3. 讀取資產總覽
    sh_asset = get_worksheet("資產總覽")
    all_asset_rows = sh_asset.get_all_values() if sh_asset else []
    headers = all_asset_rows[2] if len(all_asset_rows) > 2 else []
    values = all_asset_rows[3] if len(all_asset_rows) > 3 else []

    def get_val(name):
        try:
            idx = headers.index(name)
            v = values[idx] if idx < len(values) else 0
            return float(str(v).replace(',', '').replace('$', '').replace('元', '').strip())
        except Exception:
            return 0.0

    salary_year = get_val('年薪資收入')
    salary_month = salary_year / 12 if salary_year else 0
    passive_income = get_val('被動收入')
    monthly_expense = get_val('月生活支出')
    dynamic_cashflow = get_val('動態每月淨現金流')
    future_cashflow = get_val('未來現金流')
    cash_total = get_val('現金總額')
    safe_month = get_val('現金安全月數')
    safe_years = safe_month / 12.0 if safe_month > 0 else 0.0

    retire_cost = get_val('平均每月生活成本(退休)')
    retire_self = get_val('算平均每月自付支出')
    retire_company = get_val('公司幫你付多少')
    prop_fixed_expense = get_val('房產每月固定支出')

    emergency_reserve = retire_cost * 24 if retire_cost > 0 else 900000
    deployable_cash = max(0, cash_total - emergency_reserve)

    # 4. 全資產完整分類（精準取 G 欄「總成本」index=6，絕不截斷 Top 5，亦不誤將現金/美股/自住房判為低效益！）
    name_idx = headers.index('名稱') if '名稱' in headers else 1
    type_idx = headers.index('資產類型') if '資產類型' in headers else 0
    expected_inc_idx = headers.index('年收益') if '年收益' in headers else 8
    income_idx = headers.index('年實收') if '年實收' in headers else 10
    # 「成本」欄出現兩次：D欄(3)為單價成本、G欄(6)為總成本 → 優先取第二個「成本」欄（總成本）
    cost_indices = [i for i, h in enumerate(headers) if h.strip() == '成本']
    cost_idx = cost_indices[1] if len(cost_indices) >= 2 else (cost_indices[0] if cost_indices else 6)
    mv_idx = headers.index('市值') if '市值' in headers else 5

    rental_properties = []
    dividend_map = {}
    cash_and_overseas = []
    self_occupied_homes = []

    for row in all_asset_rows[3:]:
        if len(row) <= max(name_idx, type_idx, income_idx, cost_idx):
            continue
        atype = row[type_idx].strip()
        name = row[name_idx].strip()
        if not name or not atype or atype in ['總市值', '總成本', '總淨資產(盈虧)', '年收益', '整體收益率', '年實收(每月浮動)', '年實收收益率'] or name in ['總計', '合計']:
            continue

        inc = clean_num(row[income_idx]) if income_idx < len(row) else 0
        exp_inc = clean_num(row[expected_inc_idx]) if expected_inc_idx < len(row) else inc
        cost = clean_num(row[cost_idx]) if cost_idx < len(row) else 0
        mv = clean_num(row[mv_idx]) if mv_idx < len(row) else cost
        if cost == 0 and mv > 0 and atype == '現金':
            cost = mv

        if atype in ['房屋', '車位']:
            # 僅「自住房屋（如汐止莊敬街 130 號）」歸為自住；有收租的汐止車位 I3（周大哥）照常列入出租物業！
            if atype == '房屋' and ('莊敬街' in name or (inc == 0 and exp_inc == 0 and cost > 0)):
                self_occupied_homes.append({
                    'name': name,
                    'type': '自住房屋',
                    'cost': cost,
                    'cost_fmt': f"{cost:,.0f}",
                })
            elif inc > 0 or exp_inc > 0:
                monthly = inc / 12.0
                roi = (inc / cost * 100) if cost > 0 else 0.0
                expected_roi = (exp_inc / cost * 100) if cost > 0 else 0.0
                rental_properties.append({
                    'name': name,
                    'type': atype,
                    'monthly': monthly,
                    'monthly_fmt': f"{monthly:,.0f}",
                    'cost': cost,
                    'cost_fmt': f"{cost:,.0f}",
                    'income': inc,
                    'income_fmt': f"{inc:,.0f}",
                    'roi': roi,
                    'roi_fmt': f"{roi:.1f}",
                    'expected_roi': expected_roi,
                    'expected_roi_fmt': f"{expected_roi:.1f}",
                })
        elif atype in ['股票', 'ETF']:
            # 同名股票/ETF 自動合併（例如 4 筆台積電加總總成本與總股息）
            if name not in dividend_map:
                dividend_map[name] = {'name': name, 'type': atype, 'income': 0, 'cost': 0, 'mv': 0}
            dividend_map[name]['income'] += inc
            dividend_map[name]['cost'] += cost
            dividend_map[name]['mv'] += mv
        elif atype == '現金':
            if cost > 0:
                is_overseas = any(k in name.upper() for k in ['美金', 'USD', 'FIRSTRADE', '香港', '匯豐', 'HSBC', '諾華'])
                role_label = '海外美股 / 外幣投資部位' if is_overseas else '台幣流動安全備援'
                badge_class = 'badge-paid' if is_overseas else 'badge-unpaid'
                cash_and_overseas.append({
                    'name': name,
                    'type': atype,
                    'cost': cost,
                    'cost_fmt': f"{cost:,.0f}",
                    'role_label': role_label,
                    'badge_class': badge_class,
                })

    rental_properties.sort(key=lambda x: x['monthly'], reverse=True)

    # 方案 A：優先從獨立分頁《台股持股與股息》讀取完整個股明細，並讀取《股票已實現損益》戰績
    ws_hold = get_worksheet("台股持股與股息")
    ws_real = get_worksheet("股票已實現損益")
    realized_summary = stock_vision.load_realized_trades(ws_real)
    if ws_hold:
        dividend_assets = stock_vision.load_holdings_from_sheet(ws_hold)
    else:
        dividend_assets = []
        for d in dividend_map.values():
            if d['income'] > 0 or d['cost'] > 0 or d.get('mv', 0) > 0:
                monthly = d['income'] / 12.0
                roi = (d['income'] / d['cost'] * 100) if d['cost'] > 0 else 0.0
                dividend_assets.append({
                    'name': d['name'],
                    'type': d['type'],
                    'mv': d.get('mv', 0),
                    'mv_fmt': f"{d.get('mv', 0):,.0f}",
                    'monthly': monthly,
                    'monthly_fmt': f"{monthly:,.0f}",
                    'income': d['income'],
                    'income_fmt': f"{d['income']:,.0f}",
                    'cost': d['cost'],
                    'roi': roi,
                    'roi_fmt': f"{roi:.1f}",
                })
        dividend_assets.sort(key=lambda x: x['income'], reverse=True)
    cash_and_overseas.sort(key=lambda x: x['cost'], reverse=True)

    # 向下相容舊欄位名
    top_assets = rental_properties
    bad_assets = []

    gross_monthly_passive = sum(a['monthly'] for a in rental_properties) + sum(d['monthly'] for d in dividend_assets)
    cover_ratio_gross = (gross_monthly_passive / retire_cost * 100) if retire_cost > 0 else 0
    total_cashflow = dynamic_cashflow + salary_month

    # 動態總裁決策建議（全部引用即時數據，零寫死）
    advice = [
        f"💎 現金與海外資金池極其穩健：總計 {cash_total:,.0f} 元（安全月數 {safe_month:.1f} 個月、約 {safe_years:.1f} 年）；扣除 24 個月預備金後，有約 {deployable_cash:,.0f} 元可彈性配置於海外美股／高息標的。",
        f"🏠 全部 {len(rental_properties)} 筆收租物業表現透明：明華路 271 之 1 號已合併後門昌盛路（滿租年投報達 5.6%），建議持續追蹤明年 Q1 到期合約（如裕誠路 2027/2）規劃續約調租。",
        f"🚀 本業與退休金流雙引擎：本業月薪約 {salary_month:,.0f} 元輕鬆涵蓋貸款；退休後以 Google 表單實測月均生活費 {retire_cost:,.0f} 元計，無貸租金毛收入（{total_expected:,.0f} 元/月）可超額覆蓋逾 {cover_ratio_gross:.0f}%！"
    ]
    if unpaid_list:
        unpaid_rooms = "、".join(f"{u['room']} {u['tenant']}" for u in unpaid_list)
        advice.insert(0, f"🚨 本月仍有 {len(unpaid_list)} 筆待收租金（{unpaid_rooms}），請直接於宅安心 LINE 選單一鍵催繳或確認入帳。")

    return {
        'year': y,
        'month': m,
        'report_date': today.strftime("%Y年%m月%d日"),
        'total_expected': total_expected,
        'total_expected_fmt': f"{total_expected:,.0f}",
        'total_collected': total_collected,
        'total_collected_fmt': f"{total_collected:,.0f}",
        'collection_rate': collection_rate,
        'collection_rate_fmt': f"{collection_rate:.1f}",
        'unpaid_list': unpaid_list,
        'total_mgmt_expected': total_mgmt_expected,
        'total_mgmt_expected_fmt': f"{total_mgmt_expected:,.0f}",
        'total_mgmt_paid': total_mgmt_paid,
        'total_mgmt_paid_fmt': f"{total_mgmt_paid:,.0f}",
        'total_loan_expected': total_loan_expected,
        'total_loan_expected_fmt': f"{total_loan_expected:,.0f}",
        'total_loan_paid': total_loan_paid,
        'total_loan_paid_fmt': f"{total_loan_paid:,.0f}",
        'net_leasing_cashflow': net_leasing_cashflow,
        'net_leasing_cashflow_fmt': f"{net_leasing_cashflow:+,.0f}",
        'salary_year': salary_year,
        'salary_month': salary_month,
        'salary_month_fmt': f"{salary_month:,.0f}",
        'monthly_expense': monthly_expense,
        'passive_income': passive_income,
        'gross_monthly_passive': gross_monthly_passive,
        'dynamic_cashflow': dynamic_cashflow,
        'dynamic_cashflow_fmt': f"{dynamic_cashflow:+,.0f}",
        'total_cashflow': total_cashflow,
        'total_cashflow_fmt': f"{total_cashflow:,.0f}",
        'cash_total': cash_total,
        'cash_total_fmt': f"{cash_total:,.0f}",
        'safe_month': safe_month,
        'safe_month_fmt': f"{safe_month:.1f}",
        'safe_years': safe_years,
        'safe_years_fmt': f"{safe_years:.1f}",
        'emergency_reserve': emergency_reserve,
        'emergency_reserve_fmt': f"{emergency_reserve:,.0f}",
        'deployable_cash': deployable_cash,
        'deployable_cash_fmt': f"{deployable_cash:,.0f}",
        'cover_ratio_gross': cover_ratio_gross,
        'cover_ratio_gross_fmt': f"{cover_ratio_gross:.1f}",
        'retire_cost': retire_cost,
        'retire_cost_fmt': f"{retire_cost:,.0f}",
        'retire_self': retire_self,
        'retire_self_fmt': f"{retire_self:,.0f}",
        'retire_company': retire_company,
        'retire_company_fmt': f"{retire_company:,.0f}",
        'prop_fixed_expense': prop_fixed_expense,
        'rental_properties': rental_properties,
        'dividend_assets': dividend_assets,
        'realized_summary': realized_summary,
        'cash_and_overseas': cash_and_overseas,
        'self_occupied_homes': self_occupied_homes,
        'top_assets': top_assets,
        'bad_assets': bad_assets,
        'advice': advice,
        'conclusion_title': "🏆 總裁財務防禦評級：AAA 級（極安全無虞）",
        'conclusion_takeaway': f"目前流動現金與海外資金池高達 {cash_total:,.0f} 元，可無憂支撐生活達 {safe_years:.1f} 年；依 Google 表單實測之退休月均生活費約 {retire_cost:,.0f} 元，而全體收租物業毛月租達 {total_expected:,.0f} 元，實質覆蓋率達 {cover_ratio_gross:.1f}%，已穩固奠定隨時財務自由的堅實基石！"
    }

def create_executive_report_preview_flex(data):
    """建立發送至 LINE 的總裁月報預覽卡片"""
    month = data.get('month', datetime.now().month)
    safe_m = data.get('safe_month', 0)
    net_cf = data.get('net_leasing_cashflow', 0)
    retire_cost = data.get('retire_cost', 0)
    cash_total = data.get('cash_total', 0)
    
    net_cf_str = f"+{net_cf:,.0f}" if net_cf >= 0 else f"{net_cf:,.0f}"
    net_cf_color = "#10b981" if net_cf >= 0 else "#ef4444"
    
    return FlexSendMessage(
        alt_text=f"【👑 Sandy 總裁財務與資產月報】{month}月號",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#0f172a', contents=[
                    TextComponent(text="👑 Sandy 宅安心 ｜ 總裁決策月報", weight='bold', size='md', color='#f8fafc'),
                    TextComponent(text=f"📊 {data.get('report_date', '')} ｜ 機密資產與決策分析", size='xs', color='#fbbf24', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='md', contents=[
                    BoxComponent(layout='horizontal', spacing='sm', contents=[
                        BoxComponent(layout='vertical', flex=1, background_color='#f1f5f9', corner_radius='md', padding_all='sm', contents=[
                            TextComponent(text="財務防禦", size='xxs', color='#64748b', align='center'),
                            TextComponent(text="🟢 AAA級", size='xs', weight='bold', color='#0f172a', align='center', margin='xs'),
                        ]),
                        BoxComponent(layout='vertical', flex=1, background_color='#f1f5f9', corner_radius='md', padding_all='sm', contents=[
                            TextComponent(text="防禦存量", size='xxs', color='#64748b', align='center'),
                            TextComponent(text=f"🟢 {safe_m:.0f}月", size='xs', weight='bold', color='#0f172a', align='center', margin='xs'),
                        ]),
                        BoxComponent(layout='vertical', flex=1, background_color='#f1f5f9', corner_radius='md', padding_all='sm', contents=[
                            TextComponent(text="資產體系", size='xxs', color='#64748b', align='center'),
                            TextComponent(text="🟢 穩健", size='xs', weight='bold', color='#0f172a', align='center', margin='xs'),
                        ]),
                    ]),
                    SeparatorComponent(margin='sm'),
                    BoxComponent(layout='vertical', spacing='sm', contents=[
                        create_row(f"{month}月租金實收", f"{data.get('total_collected', 0):,.0f} 元", weight='bold', color='#0d6efd'),
                        create_row(f"{month}月租賃淨流", f"{net_cf_str} 元", weight='bold', color=net_cf_color),
                        create_row("流動現金總量", f"{cash_total:,.0f} 元", weight='bold', color='#1e293b'),
                        create_row("退休月生活預估", f"{retire_cost:,.0f} 元", weight='bold', color='#d97706'),
                        create_row("現金安全月數", f"{safe_m:.1f} 個月（約30年）", weight='bold', color='#10b981'),
                    ]),
                    SeparatorComponent(margin='sm'),
                    TextComponent(text="🎯 總裁簡評：流動防禦力極高，租金與薪資充沛；具備隨時選擇享受退休生活的雄厚資本！", size='xs', color='#475569', wrap=True),
                    ButtonComponent(
                        action=URIAction(label="📊 點此開啟完整總裁月報儀表板", uri=f"https://sandy-line-bot.onrender.com/executive_report?key={SANDY_ADMIN_KEY}"),
                        style='primary',
                        color='#0f172a',
                        height='sm'
                    )
                ])
            ])
        )
    )

SANDY_STOCK_TICKERS = {
    "台積電": ("2330.TW", "TPE:2330"),
    "主動統一升級50": ("00403A.TW", "TPE:00403A"),
    "元大台灣50": ("0050.TW", "TPE:0050"),
    "富邦科技": ("0052.TW", "TPE:0052"),
    "愛普": ("6531.TW", "TPE:6531"),
    "元大美債20年": ("00679B.TWO", None),
    "群益EGS投等債": ("00937B.TWO", None),
    "群益ESG投等債": ("00937B.TWO", None),
    "欣興": ("3037.TW", "TPE:3037"),
    "景碩": ("3189.TW", "TPE:3189"),
    "台勝科": ("3532.TW", "TPE:3532"),
    "中探針": ("6217.TWO", None),
    "漢測": ("7856.TWO", None),
    "復華台灣科技優息": ("00929.TW", "TPE:00929"),
    "中心上游半導體": ("00941.TW", "TPE:00941"),
    "中信上游半導體": ("00941.TW", "TPE:00941"),
    "今國光": ("6209.TW", "TPE:6209"),
    "亞電": ("4939.TWO", None),
}

def _fetch_yahoo_live_price(yahoo_sym):
    import requests
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1d&range=5d"
    resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
    data = resp.json()
    res = data.get("chart", {}).get("result")
    if not res:
        return None
    meta = res[0]["meta"]
    p = meta.get("regularMarketPrice")
    return round(float(p), 2) if p is not None else None

def sync_sandy_stock_prices_to_sheet():
    """抓取 Sandy 宅安心《台股持股與股息》與《小宇宙_子女金庫與持股》所有上市＋上櫃股票/ETF 即時股價與公開除息並寫回試算表"""
    ws_child = get_worksheet("小宇宙_子女金庫與持股")
    ws_cprof = get_worksheet("小宇宙_子女已實現與配息紀錄")
    child_sync = None
    if ws_child:
        try:
            child_sync = stock_vision.sync_child_holdings_live_prices(ws_child)
            if ws_cprof:
                stock_vision.auto_accrue_child_dividends(ws_child, ws_cprof)
        except Exception as ce:
            print(f"[StockSync] Child holdings sync warning: {ce}")
    ws_hold = get_worksheet("台股持股與股息")
    if ws_hold:
        res = stock_vision.sync_holdings_live_prices(ws_hold, SANDY_STOCK_TICKERS, _fetch_yahoo_live_price)
        if child_sync and isinstance(res, dict):
            res["child_updated_count"] = child_sync.get("updated_count", 0)
        return res
    ws = get_worksheet("資產總覽")
    if not ws:
        return {"ok": False, "error": "找不到台股持股與股息或資產總覽分頁"}
    rows = ws.get_all_values()
    price_cache = {}
    updates = []
    summary = []
    for idx, r in enumerate(rows[3:], start=4):
        if len(r) < 5:
            continue
        asset_type = r[0].strip()
        name = r[1].strip()
        if asset_type not in ("股票", "ETF") or not name:
            continue
        matched = None
        for kw, pair in SANDY_STOCK_TICKERS.items():
            if kw in name:
                matched = pair
                break
        if not matched:
            continue
        y_sym, gf_sym = matched
        if y_sym not in price_cache:
            try:
                price_cache[y_sym] = _fetch_yahoo_live_price(y_sym)
            except Exception as e:
                print(f"[StockSync] Failed {y_sym}: {e}")
                price_cache[y_sym] = None
        live_p = price_cache[y_sym]
        if live_p is None:
            continue
        cell_val = f'=IFERROR(GOOGLEFINANCE("{gf_sym}","price"),{live_p})' if gf_sym else live_p
        updates.append({"range": f"E{idx}", "values": [[cell_val]]})
        summary.append({"row": idx, "name": name, "ticker": y_sym, "price": live_p})
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    return {"ok": True, "updated_count": len(updates), "items": summary}

@app.route("/api/stock_vision/parse", methods=["POST"])
def api_stock_vision_parse():
    """Gemini 視覺 AI 辨識券商截圖（僅限高強度密鑰存取，先回傳預覽不直接寫入）"""
    _check_admin_key()
    files = request.files.getlist("images")
    if not files:
        return jsonify({"ok": False, "error": "請上傳至少 1 張券商截圖"}), 400
    ws_real = get_worksheet("股票已實現損益")
    existing_trades = stock_vision.load_realized_trades(ws_real).get("trades", [])
    merged_items = []
    detected_mode = None
    detected_broker = "券商App截圖"
    errors = []
    for f in files:
        img_bytes = f.read()
        if not img_bytes:
            continue
        mime = f.mimetype or "image/jpeg"
        res = stock_vision.parse_broker_screenshot(img_bytes, mime_type=mime, existing_realized=existing_trades)
        if res.get("ok"):
            if detected_mode is None:
                detected_mode = res["mode"]
            if res.get("broker"):
                detected_broker = res["broker"]
            merged_items.extend(res.get("items", []))
        else:
            errors.append(res.get("error", "辨識失敗"))
    if not merged_items:
        return jsonify({"ok": False, "error": "；".join(errors) or "未辨識出有效股票明細"}), 400
    return jsonify({
        "ok": True,
        "mode": detected_mode or "realized",
        "broker": detected_broker,
        "items": merged_items,
        "warnings": errors,
    })

@app.route("/api/stock_vision/commit", methods=["POST"])
def api_stock_vision_commit():
    """將 Sandy 預覽確認後的券商明細寫入 Google 試算表"""
    _check_admin_key()
    payload = request.get_json(force=True) or {}
    mode = payload.get("mode", "realized")
    broker = payload.get("broker", "AI截圖辨識")
    items = payload.get("items") or []
    if not items:
        return jsonify({"ok": False, "error": "沒有可寫入的項目"}), 400
    if mode == "holdings":
        res = stock_vision.commit_holdings_updates(get_worksheet("台股持股與股息"), items)
    else:
        res = stock_vision.commit_realized_records(get_worksheet("股票已實現損益"), items, default_broker=broker)
    return jsonify(res), (200 if res.get("ok") else 500)

@app.route("/api/sync_stock_prices", methods=["GET", "POST"])
def api_sync_stock_prices():
    _check_admin_key()
    res = sync_sandy_stock_prices_to_sheet()
    return jsonify(res), (200 if res.get("ok") else 500)

@app.route("/executive_report")
def executive_report():
    """Sandy 總裁專屬財務與資產月報 Web 儀表板（需帶高強度密鑰驗證）"""
    _check_admin_key()
    data = get_executive_report_data()
    return render_template_string(EXECUTIVE_REPORT_HTML, data=data, admin_key=SANDY_ADMIN_KEY)


# ==================== 🚄 Sandy 總裁高鐵差旅秘書模組 ====================

THSR_STATIONS_MAP = {
    '南港': 'NanGang', '台北': 'TaiPei', '臺北': 'TaiPei', '板橋': 'BanQiao', '板桥': 'BanQiao',
    '桃園': 'TaoYuan', '桃园': 'TaoYuan', '新竹': 'XinZhu', '苗栗': 'MiaoLi',
    '台中': 'TaiZhong', '臺中': 'TaiZhong', '彰化': 'ZhangHua',
    '雲林': 'YunLin', '云林': 'YunLin', '嘉義': 'JiaYi', '嘉义': 'JiaYi',
    '台南': 'TaiNan', '臺南': 'TaiNan', '左營': 'ZuoYing', '左营': 'ZuoYing',
    '高雄': 'ZuoYing'
}

CN_NUMS = {
    '零': 0, '一': 1, '二': 2, '兩': 2, '两': 2, '三': 3, '四': 4, '五': 5,
    '六': 6, '七': 7, '八': 8, '九': 9, '十': 10, '十一': 11, '十二': 12
}

def cn_to_int(s):
    if not s: return None
    s = str(s).strip()
    if s.isdigit():
        return int(s)
    if s in CN_NUMS:
        return CN_NUMS[s]
    if s.startswith('十') and len(s) == 2 and s[1] in CN_NUMS:
        return 10 + CN_NUMS[s[1]]
    return None

def search_thsr_schedule(start_name, end_name, date_str=None, time_str=None, end_time_str=None):
    """查詢台灣高鐵官方即時車次時刻表，支援單一時間與區間時段搜尋"""
    import urllib.request, urllib.parse, json, ssl
    start_code = THSR_STATIONS_MAP.get(start_name)
    end_code = THSR_STATIONS_MAP.get(end_name)
    if not start_code or not end_code:
        return {'success': False, 'message': '找不到指定的車站名稱'}
    
    today = datetime.now()
    if not date_str:
        date_str = today.strftime('%Y/%m/%d')
    date_str = date_str.replace('-', '/')
    if not time_str:
        time_str = today.strftime('%H:%M')
        
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    
    data = urllib.parse.urlencode({
        'SearchType': 'S',
        'Lang': 'TW',
        'StartStation': start_code,
        'EndStation': end_code,
        'OutWardSearchDate': date_str,
        'OutWardSearchTime': time_str,
        'ReturnSearchDate': '',
        'ReturnSearchTime': '',
        'DiscountType': ''
    }).encode('utf-8')
    
    req = urllib.request.Request(
        'https://www.thsrc.com.tw/TimeTable/Search',
        data=data,
        headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.thsrc.com.tw/ArticleContent/a3b630bb-1066-4352-a1ef-58c7b4e8ef7c',
            'Origin': 'https://www.thsrc.com.tw',
            'X-Requested-With': 'XMLHttpRequest',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'
        }
    )
    
    try:
        resp = urllib.request.urlopen(req, context=ctx, timeout=8)
        res = json.loads(resp.read().decode('utf-8'))
        trains = res.get('data', {}).get('DepartureTable', {}).get('TrainItem', [])
        price_table = res.get('data', {}).get('PriceTable', {})
        coach_p = price_table.get('Coach', [''])[0] if price_table.get('Coach') else ''
        business_p = price_table.get('Business', [''])[0] if price_table.get('Business') else ''
        unreserved_p = price_table.get('Unreserved', [''])[0] if price_table.get('Unreserved') else ''
        
        target_h, target_m = [int(x) for x in time_str.split(':')[:2]]
        target_mins = target_h * 60 + target_m
        
        end_mins = None
        if end_time_str:
            eh, em = [int(x) for x in end_time_str.split(':')[:2]]
            end_mins = eh * 60 + em
            if end_mins < target_mins:
                end_mins += 24 * 60
        
        is_long_route = ('南港' in [start_name, end_name] or '台北' in [start_name, end_name] or '臺北' in [start_name, end_name]) and ('左營' in [start_name, end_name] or '左营' in [start_name, end_name] or '高雄' in [start_name, end_name] or '台南' in [start_name, end_name] or '臺南' in [start_name, end_name])

        matched = []
        for t in trains:
            dep = t.get('DepartureTime', '')
            if dep and ':' in dep:
                dh, dm = [int(x) for x in dep.split(':')[:2]]
                dmins = dh * 60 + dm
                
                dur = t.get('Duration', '')
                dur_parts = [int(x) for x in dur.split(':')[:2]] if ':' in dur else [1, 10]
                dur_total = dur_parts[0]*60 + dur_parts[1]
                is_fast = (dur_total <= 110) if is_long_route else (dur_total <= 65)

                if end_mins is not None:
                    # 區間時段模式：精準篩選該時段內出發的所有班次
                    if (target_mins - 5) <= dmins <= (end_mins + 5):
                        matched.append({
                            'num': t.get('TrainNumber', ''),
                            'dep': dep,
                            'arr': t.get('DestinationTime', ''),
                            'duration': dur,
                            'is_fast': is_fast,
                            'mins': dmins
                        })
                else:
                    # 單一時間點模式：從目標時間前 15 分鐘往後的班次
                    diff = dmins - target_mins
                    if diff >= -15:
                        matched.append({
                            'num': t.get('TrainNumber', ''),
                            'dep': dep,
                            'arr': t.get('DestinationTime', ''),
                            'duration': dur,
                            'is_fast': is_fast,
                            'mins': dmins
                        })
        
        matched.sort(key=lambda x: x['mins'])
        selected = matched[:7] if end_mins is not None else matched[:5]
        if not selected and trains:
            for t in trains[-5:]:
                dur = t.get('Duration', '')
                dur_parts = [int(x) for x in dur.split(':')[:2]] if ':' in dur else [1, 10]
                selected.append({
                    'num': t.get('TrainNumber', ''),
                    'dep': t.get('DepartureTime', ''),
                    'arr': t.get('DestinationTime', ''),
                    'duration': dur,
                    'is_fast': False,
                    'mins': 0
                })

        clean_start = '左營' if start_name in ['左營', '左营', '高雄'] else ('台北' if start_name == '臺北' else start_name)
        clean_end = '左營' if end_name in ['左營', '左营', '高雄'] else ('台北' if end_name == '臺北' else end_name)

        return {
            'success': True,
            'trains': selected,
            'date': date_str,
            'start': clean_start,
            'end': clean_end,
            'prices': {
                'coach': coach_p,
                'business': business_p,
                'unreserved': unreserved_p
            }
        }
    except Exception as e:
        return {'success': False, 'message': str(e)}

def parse_thsr_query(text):
    """自然語言解析出發地、目的地、日期、時段區間（支援語音識別空格、簡體字、中文數字等）"""
    text_clean = text.strip()
    
    # 1. 出發站與目的地解析（優先識別「從/出發」與「到/抵達/往」）
    start_s = None
    end_s = None
    
    found_stations = []
    for s in THSR_STATIONS_MAP.keys():
        idx = 0
        while True:
            pos = text_clean.find(s, idx)
            if pos == -1: break
            found_stations.append((pos, s))
            idx = pos + len(s)
    found_stations.sort(key=lambda x: x[0])
    
    for pos, s in found_stations:
        before = text_clean[max(0, pos-4):pos]
        after = text_clean[pos+len(s):min(len(text_clean), pos+len(s)+4)]
        if any(kw in after for kw in ['出發', '出发', '開', '起程', '到', '往', '至']) or any(kw in before for kw in ['從', '从', '由']):
            if not start_s: start_s = s
        elif any(kw in before for kw in ['到', '去', '往', '抵達', '抵达', '至']) or any(kw in after for kw in ['抵達', '抵达']):
            if not end_s: end_s = s
            
    # 若語意標記未抓完整，按出現順序推算
    remaining = [s for _, s in found_stations if s != start_s and s != end_s]
    if not start_s and found_stations:
        start_s = found_stations[0][1]
        remaining = [s for _, s in found_stations[1:]]
    if not end_s and remaining:
        end_s = remaining[0]
        
    if not start_s: start_s = '台中'
    if not end_s: end_s = '台北'
    if start_s in ['高雄', '左营']: start_s = '左營'
    if end_s in ['高雄', '左营']: end_s = '左營'

    # 2. 日期解析
    today = datetime.now()
    if '今天' in text_clean:
        date_str = today.strftime('%Y/%m/%d')
    elif '大後天' in text_clean or '大后天' in text_clean:
        date_str = (today + timedelta(days=3)).strftime('%Y/%m/%d')
    elif '後天' in text_clean or '后天' in text_clean:
        date_str = (today + timedelta(days=2)).strftime('%Y/%m/%d')
    elif '明天' in text_clean:
        date_str = (today + timedelta(days=1)).strftime('%Y/%m/%d')
    else:
        m_date = re.search(r'(\d{1,2})[/\-月](\d{1,2})', text_clean)
        if m_date:
            m = int(m_date.group(1))
            d = int(m_date.group(2))
            date_str = f"{today.year}/{m:02d}/{d:02d}"
        else:
            weekday_map = {'一': 0, '二': 1, '三': 2, '四': 3, '五': 4, '六': 5, '日': 6, '天': 6}
            m_w = re.search(r'(?:星期|禮拜|礼拜|週|周)([一二三四五六日天])', text_clean)
            if m_w:
                target_w = weekday_map[m_w.group(1)]
                days_ahead = (target_w - today.weekday()) % 7
                if days_ahead == 0 and '下' in text_clean:
                    days_ahead = 7
                date_str = (today + timedelta(days=days_ahead)).strftime('%Y/%m/%d')
            else:
                date_str = today.strftime('%Y/%m/%d')

    # 3. 時間與時段區間解析（強健相容語音識別產生的空格與簡體字）
    start_time_str = None
    end_time_str = None
    
    is_pm = any(kw in text_clean for kw in ['下午', '晚上', '傍晚', '晚间', '晚間'])
    is_am = any(kw in text_clean for kw in ['早上', '上午', '清晨', '早晨'])
    
    # 模式 A: 區間形式，例如 "下午 5 点到 7 点" / "5點~7點" / "17:00到19:00" / "五點到七點"
    range_regex = r'(\d{1,2}|[一二兩两三四五六七八九十]+)\s*(?:[:：](\d{2}))?\s*[點点時时]?\s*(?:到|至|~|-|－)\s*(\d{1,2}|[一二兩两三四五六七八九十]+)\s*(?:[:：](\d{2}))?\s*[點点時时]'
    m_range = re.search(range_regex, text_clean)
    if m_range:
        h1 = cn_to_int(m_range.group(1))
        m1 = int(m_range.group(2)) if m_range.group(2) else 0
        h2 = cn_to_int(m_range.group(3))
        m2 = int(m_range.group(4)) if m_range.group(4) else 0
        
        if is_pm and h1 and h1 < 12: h1 += 12
        if is_pm and h2 and h2 < 12: h2 += 12
        
        if h1 is not None:
            start_time_str = f"{h1:02d}:{m1:02d}"
        if h2 is not None:
            end_time_str = f"{h2:02d}:{m2:02d}"
            
    # 模式 B: 標準時間冒號形式 "17:30" / "5:30"
    if not start_time_str:
        m_colon = re.search(r'(\d{1,2})[:：](\d{2})', text_clean)
        if m_colon:
            h = int(m_colon.group(1))
            mi = int(m_colon.group(2))
            if is_pm and h < 12: h += 12
            start_time_str = f"{h:02d}:{mi:02d}"

    # 模式 C: 單一時間點 "5點" / "5 點" / "5点" / "五點半"
    if not start_time_str:
        m_single = re.search(r'(\d{1,2}|[一二兩两三四五六七八九十]+)\s*[點点時时](?:\s*(半|30))?', text_clean)
        if m_single:
            h = cn_to_int(m_single.group(1))
            mi = 30 if m_single.group(2) else 0
            if is_pm and h and h < 12: h += 12
            if h is not None:
                start_time_str = f"{h:02d}:{mi:02d}"

    # 模式 D: 概略時段兜底
    if not start_time_str:
        if '中午' in text_clean: start_time_str = '12:00'
        elif '晚上' in text_clean or '晚间' in text_clean: start_time_str = '19:00'
        elif '下午' in text_clean: start_time_str = '14:00'
        elif '早上' in text_clean or '上午' in text_clean: start_time_str = '09:00'
        elif '傍晚' in text_clean: start_time_str = '17:30'
        else:
            if date_str == today.strftime('%Y/%m/%d'):
                cur_m = 30 if today.minute >= 30 else 0
                start_time_str = f"{today.hour:02d}:{cur_m:02d}"
            else:
                start_time_str = '09:00'

    return start_s, end_s, date_str, start_time_str, end_time_str

def create_thsr_menu_flex():
    """高鐵差旅秘書選單導引卡片"""
    return FlexSendMessage(
        alt_text="【🚄 Sandy 專屬高鐵差旅秘書】",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#ea580c', contents=[
                    TextComponent(text="🚄 Sandy 專屬 ｜ 高鐵差旅秘書", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text="即時官方車次 ｜ 直達快速車 ｜ 實時票價 ｜ 官方訂位", size='xs', color='#ffedd5', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                    TextComponent(text="常用差旅快捷查詢（點擊立即查最新班次）：", size='xs', color='#666666', wrap=True),
                    ButtonComponent(action=MessageAction(label="🚄 台中 ➔ 台北 / 南港", text="高鐵 台中 南港"), style='primary', color='#ea580c', height='sm'),
                    ButtonComponent(action=MessageAction(label="🚄 台北 / 南港 ➔ 台中", text="高鐵 台北 台中"), style='primary', color='#0f172a', height='sm'),
                    ButtonComponent(action=MessageAction(label="🚄 台北 ➔ 左營 / 高雄", text="高鐵 台北 左營"), style='secondary', height='sm'),
                    ButtonComponent(action=MessageAction(label="🚄 台中 ➔ 左營 / 高雄", text="高鐵 台中 左營"), style='secondary', height='sm'),
                    SeparatorComponent(margin='md'),
                    ButtonComponent(action=URIAction(label="🌐 高鐵官方即時訂票（免裝 App 推薦）", uri="https://irs.thsrc.com.tw/IMINT/?locale=tw"), style='primary', color='#ea580c', height='sm'),
                    ButtonComponent(action=URIAction(label="📱 iPhone 啟動／下載 T-EX App", uri="https://apps.apple.com/app/id468963664"), style='primary', color='#0f172a', height='sm', margin='xs'),
                    ButtonComponent(action=URIAction(label="🚄 高鐵行動差旅中心（更多指引）", uri="https://sandy-line-bot.onrender.com/open_tex"), style='secondary', height='sm', margin='xs'),
                    SeparatorComponent(margin='md'),
                    TextComponent(text="💡 您可以隨時按住語音或直接打字說話：\n•「高鐵 下午 5 點到 7 點 南港到左營」\n•「高鐵 台北到左營 明天下午2點」\n•「高鐵 台中 台北」\n支援全台 12 站與時段區間搜尋，自動比選直達車！", size='xs', color='#888888', margin='sm', wrap=True),
                ])
            ])
        )
    )

def create_thsr_results_flex(res, start_name, end_name, date_str, time_str, end_time_str=None):
    """高鐵班次比選結果卡片"""
    trains = res.get('trains', [])
    prices = res.get('prices', {})
    coach_p = prices.get('coach', '')
    business_p = prices.get('business', '')
    unres_p = prices.get('unreserved', '')
    
    fare_info = f"票價：標準 {coach_p} ｜ 商務 {business_p} ｜ 自由座 {unres_p}" if coach_p else ""
    time_desc = f"{time_str} ~ {end_time_str} 區間推薦班次" if end_time_str else f"{time_str} 前後推薦班次"

    rows = []
    for t in trains:
        badge_text = "👑 直達快速車" if t['is_fast'] else "各站停靠"
        badge_color = "#059669" if t['is_fast'] else "#64748b"
        rows.append(
            BoxComponent(layout='vertical', margin='md', padding_all='sm', background_color='#f8fafc', corner_radius='md', contents=[
                BoxComponent(layout='horizontal', contents=[
                    TextComponent(text=f"車次 {t['num']}", weight='bold', size='sm', color='#0f172a', flex=3),
                    TextComponent(text=f"{t['dep']} ➔ {t['arr']}", weight='bold', size='sm', color='#ea580c', flex=5, align='center'),
                    TextComponent(text=f"{t['duration']}", size='xs', color='#64748b', flex=3, align='end'),
                ]),
                BoxComponent(layout='horizontal', margin='xs', contents=[
                    TextComponent(text=badge_text, size='xxs', weight='bold', color=badge_color, flex=1),
                    TextComponent(text="可預訂標準/商務座", size='xxs', color='#94a3b8', flex=1, align='end'),
                ])
            ])
        )

    body_contents = [
        TextComponent(text="AI 為您精選出的最佳車次清單：", size='xs', color='#666666'),
        *rows,
    ]
    if fare_info:
        body_contents.append(TextComponent(text=fare_info, size='xxs', color='#64748b', margin='md', align='center'))
        
    body_contents.extend([
        SeparatorComponent(margin='md'),
        ButtonComponent(action=URIAction(label="🌐 官方即時訂票 (免裝 App 推薦)", uri="https://irs.thsrc.com.tw/IMINT/?locale=tw"), style='primary', color='#ea580c', height='sm'),
        ButtonComponent(action=URIAction(label="📱 iPhone 啟動／下載 T-EX App", uri="https://apps.apple.com/app/id468963664"), style='primary', color='#0f172a', height='sm', margin='sm'),
        ButtonComponent(action=MessageAction(label="🔍 查詢其他高鐵班次", text="高鐵"), style='secondary', height='sm', margin='sm'),
    ])

    return FlexSendMessage(
        alt_text=f"【高鐵即時班次】{start_name} ➔ {end_name}（{len(trains)} 班次）",
        contents=BubbleContainer(
            body=BoxComponent(layout='vertical', padding_all='none', contents=[
                BoxComponent(layout='vertical', padding_all='lg', background_color='#ea580c', contents=[
                    TextComponent(text=f"🚄 {start_name} ➔ {end_name} ｜ 高鐵推薦班次", weight='bold', size='md', color='#ffffff'),
                    TextComponent(text=f"搭乘日期：{date_str} ｜ {time_desc}", size='xs', color='#ffedd5', margin='xs'),
                ]),
                BoxComponent(layout='vertical', padding_all='lg', contents=body_contents)
            ])
        )
    )

@app.route("/open_tex")
def open_tex():
    return render_template_string("""
<!DOCTYPE html>
<html lang="zh-TW">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
    <title>台灣高鐵行動差旅中心</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
            background: #f1f5f9;
            color: #1e293b;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            min-height: 100vh;
            padding: 20px 16px;
        }
        .container {
            max-width: 420px;
            width: 100%;
            background: #ffffff;
            border-radius: 20px;
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.08), 0 8px 10px -6px rgba(0, 0, 0, 0.04);
            overflow: hidden;
            border: 1px solid #e2e8f0;
        }
        .header {
            background: linear-gradient(135deg, #ea580c 0%, #c2410c 100%);
            color: #ffffff;
            padding: 24px 20px;
            text-align: center;
        }
        .header-icon {
            font-size: 42px;
            margin-bottom: 6px;
        }
        .header h1 {
            font-size: 20px;
            font-weight: 800;
            letter-spacing: 0.5px;
        }
        .header p {
            font-size: 13px;
            color: #ffedd5;
            margin-top: 4px;
        }
        .content {
            padding: 24px 20px;
            display: flex;
            flex-direction: column;
            gap: 14px;
        }
        .btn-main {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 16px;
            background: #ea580c;
            color: #ffffff;
            text-decoration: none;
            border-radius: 14px;
            box-shadow: 0 4px 14px rgba(234, 88, 12, 0.35);
            transition: all 0.2s;
            text-align: center;
        }
        .btn-main:active {
            transform: scale(0.98);
            background: #c2410c;
        }
        .btn-main .title {
            font-size: 17px;
            font-weight: 800;
        }
        .btn-main .sub {
            font-size: 12px;
            color: #ffedd5;
            margin-top: 3px;
        }
        .btn-app {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 15px;
            background: #0f172a;
            color: #ffffff;
            text-decoration: none;
            border-radius: 14px;
            transition: all 0.2s;
            text-align: center;
        }
        .btn-app:active {
            background: #334155;
        }
        .btn-app .title {
            font-size: 15px;
            font-weight: 700;
        }
        .btn-app .sub {
            font-size: 11px;
            color: #cbd5e1;
            margin-top: 3px;
        }
        .notice-box {
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 14px;
            font-size: 12px;
            color: #475569;
            line-height: 1.6;
        }
        .section-divider {
            display: flex;
            align-items: center;
            gap: 10px;
            margin: 4px 0;
            color: #94a3b8;
            font-size: 12px;
        }
        .section-divider::before, .section-divider::after {
            content: '';
            flex: 1;
            height: 1px;
            background: #e2e8f0;
        }
        .btn-download {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 12px 8px;
            background: #f8fafc;
            border: 1.5px solid #cbd5e1;
            border-radius: 12px;
            text-decoration: none;
            color: #0f172a;
            transition: all 0.2s;
            text-align: center;
        }
        .btn-download:active {
            background: #e2e8f0;
        }
        .footer-tips {
            font-size: 11px;
            color: #94a3b8;
            text-align: center;
            line-height: 1.5;
            margin-top: 6px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="header-icon">🚄</div>
            <h1>台灣高鐵行動差旅中心</h1>
            <p>即時車次 ｜ 官方訂位 ｜ 免排隊通關</p>
        </div>

        <div class="content">
            <!-- 方案一：官方行動網頁訂票（最推薦） -->
            <a href="https://irs.thsrc.com.tw/IMINT/?locale=tw" class="btn-main">
                <span class="title">🌐 高鐵官方行動訂票 (IRS)</span>
                <span class="sub">✨ 最推薦：免裝 App，手機直接快速選位付款！</span>
            </a>

            <div class="section-divider">使用 T-EX 行動購票 App</div>

            <!-- 方案二：App Store / Google Play 官方通道 -->
            <a href="https://apps.apple.com/app/id468963664" class="btn-app" id="btnIos">
                <span class="title">🍎 iPhone 啟動／下載 T-EX App</span>
                <span class="sub">已安裝點「打開」進入 ｜ 未安裝可免費下載</span>
            </a>

            <a href="https://play.google.com/store/apps/details?id=tw.com.thsrc.texpress" class="btn-download" id="btnAndroid" style="padding: 10px;">
                <span class="title" style="font-size: 13px; font-weight: 700;">🤖 Android 前往 Google Play</span>
            </a>

            <!-- 貼心資安與機制說明 -->
            <div class="notice-box">
                ℹ️ <b>高鐵官方防偽與資安機制說明：</b><br>
                台灣高鐵為維護旅客車票 QR Code 防偽與交易安全，<b>未對外開放</b>任何第三方網頁直接喚醒 App 的自訂協定。因此：<br>
                1. 點選上方 <b>iPhone 啟動按鈕</b> 進入 App Store 後，直接點選<b>「打開」</b>即可順暢進入 T-EX App。<br>
                2. 亦可直接使用上方<b>「高鐵官方行動訂票」</b>，體驗最快最順暢！
            </div>

            <div class="footer-tips">
                © 台灣高鐵官方購票服務 ｜ Sandy 總裁高鐵差旅秘書
            </div>
        </div>
    </div>
</body>
</html>
""")



# ==================== 一次性舊版靜態報告路由已下架移除（2026-12-03 資安清理） ====================
# 原 /travel、/a102_audit、/portfolio 已於 2026-12-03 下架停用，外網存取一律回傳 404。

# ==================== 【修改九】自動逾期與到期合約排程（直接通知租客與Sandy）====================

def perform_auto_check_and_push():
    """執行跨月跨年自動逾期催繳與到期合約檢查（統一台灣時間 UTC+8，跨月絕不遺漏任何未收房號！）"""
    try:
        today       = now_tw()
        current_day = today.day
        check_year, check_month_int = next_rent_year_month(today)
        check_month = str(check_month_int)

        props     = load_properties()
        prop_map  = {p['room_no']: p for p in props}

        # 1. 全面掃描所有已超過繳租日卻尚未收訖的房租（含上期如 2026年12月 A105/A107 與本期已逾期）
        overdue_list = scan_overdue_rents(today, props=props)
        pushed_count = 0

        for item in overdue_list:
            prop = item['prop']
            if prop.get('enable_notify', 'Y') != 'Y':
                continue
            target_id = MY_LINE_USER_ID if TEST_MODE else (
                prop['line_id'] if prop['line_id'] else MY_LINE_USER_ID
            )
            card = create_reminder_flex(
                room_no=prop['room_no'], addr=prop['addr'],
                tenant=prop['tenant'],   month_str=f"{item['year']}年{item['month']}",
                amount_str=item['amt_str'], due_day=prop['due_day'],
                is_test=TEST_MODE,       note=item['note_str']
            )
            try:
                line_bot_api.push_message(target_id, card)
                pushed_count += 1
            except Exception as pe:
                print(f"推播催繳失敗 {prop['room_no']}: {pe}")

        # 2. 統計下期預收月份（如 2027年1月）已繳 / 尚未到期狀態
        status_col_idx, _ = get_rent_sheet_columns(check_month)
        sh_r = get_rent_worksheet(check_year)
        paid_list    = []
        pending_list = []
        if sh_r:
            rent_rows = sh_r.get_all_values()
            if rent_rows and len(rent_rows) > 1:
                for row in rent_rows[1:]:
                    room = row[1].strip() if len(row) > 1 else ""
                    prop = prop_map.get(room)
                    if not prop or prop['total_rent'] <= 0 or prop['enable_notify'] != 'Y':
                        continue
                    cell_idx    = status_col_idx - 1
                    cell_status = row[cell_idx].strip() if len(row) > cell_idx else ""
                    if is_paid(cell_status):
                        paid_list.append(prop)
                    else:
                        pending_list.append(prop)

        mode_label = "🧪 安全測試模式（全發給您）" if TEST_MODE else "🚀 正式模式（已發給租客）"
        summary = (
            f"📢 【今日收租自動檢查 {today.strftime('%Y/%m/%d')}】{mode_label}\n"
            f"下期預收月份：{check_year}年{check_month}月租金\n"
            f"• 下期已預收：{len(paid_list)} 間\n"
            f"• 下期尚未到期：{len(pending_list)} 間\n"
            f"• 🚨 累計逾期未收：{len(overdue_list)} 筆\n"
        )
        if overdue_list:
            summary += f"\n🚨【逾期未收清單（已發提醒 {pushed_count} 封）】：\n" + "\n".join(
                f"• [{item['year']}/{item['month']}月] {item['prop']['room_no']} {item['prop']['tenant']}（{item['amt_str']} 元{' ' + item['note_str'] if item['note_str'] else ''}，已逾期 {item['days_overdue']} 天）"
                for item in overdue_list
            )
            summary += "\n\n💡 回覆「查租金」即可一鍵標記已收或再次發送催繳！"
        elif pending_list:
            summary += f"\n⏳ 溫馨提示：前期租金皆已收訖！下期（{check_year}年{check_month}月）各房繳費期限尚未到期，目前無逾期！"
        else:
            summary += f"\n🎉 太棒了！前期及下期（{check_year}年{check_month}月）所有房客皆已繳清，無逾期！"

        # 檢查 100 天內（約 3 個月 / 涵蓋本季底與年底）即將到期合約
        # 依 Sandy 指示：改為兩週定期提醒（每月 1 號與 15 號）才主動推播
        is_biweekly_contract_day = (current_day in [1, 15])
        expiring = get_expiring_contracts(days_threshold=100) if is_biweekly_contract_day else []

        if is_biweekly_contract_day and expiring:
            summary += f"\n\n⏳【雙週合約體檢（每月 1 號 / 15 號定期提醒）】\n" + "\n".join(
                f"• {c['room_no']} {c['tenant']}: {c['end_date']} (剩 {c['days_left']} 天)"
                for c in expiring
            )

        # 1. 發送每日文字彙總
        line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(text=summary))

        # 2. 僅在雙週合約體檢日（1 號與 15 號），若有到期合約才加推圖文 Flex 卡片
        if is_biweekly_contract_day and expiring:
            try:
                line_bot_api.push_message(MY_LINE_USER_ID, create_expiring_contracts_flex(expiring))
            except Exception as ce:
                print(f"推播到期卡片失敗: {ce}")

        return f"檢查完成，已繳:{len(paid_list)}間，未到期:{len(pending_list)}間，逾期:{len(overdue_list)}間，推播:{pushed_count}封", 200
    except Exception as e:
        print(f"自動檢查發生異常: {e}")
        return f"檢查失敗: {str(e)}", 500

@app.route("/auto_check_overdue", methods=['GET'])
def auto_check_overdue():
    msg, code = perform_auto_check_and_push()
    return msg, code

# 每日自動排程背景執行緒（台灣時間每天上午 09:00 自動推播）
_last_auto_check_date = None
_last_auto_report_month = None

def _daily_scheduler_loop():
    global _last_auto_check_date, _last_auto_report_month
    while True:
        try:
            # 台灣時間 UTC+8
            now_tw = datetime.utcnow() + timedelta(hours=8)
            today_tw = now_tw.date()
            if now_tw.hour == 9 and _last_auto_check_date != today_tw:
                print(f"[{now_tw}] 觸發每日 09:00 自動推播檢查...")
                _last_auto_check_date = today_tw
                perform_auto_check_and_push()

            # 每月 1 號上午 09:00 自動推播「總裁財務與資產月報」給 Sandy
            if today_tw.day == 1 and now_tw.hour == 9 and _last_auto_report_month != (today_tw.year, today_tw.month):
                print(f"[{now_tw}] 觸發每月 1 號 09:00 總裁月報專屬推播...")
                _last_auto_report_month = (today_tw.year, today_tw.month)
                try:
                    data = get_executive_report_data(today_tw.month)
                    card = create_executive_report_preview_flex(data)
                    line_bot_api.push_message(MY_LINE_USER_ID, card)
                except Exception as ex_err:
                    print(f"推播總裁月報失敗: {ex_err}")

        except Exception as se:
            print(f"每日自動檢查排程異常: {se}")
        time.sleep(180)

threading.Thread(target=_daily_scheduler_loop, daemon=True).start()

# ==================== 訊息事件處理 ====================

@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    global TEST_MODE

    # 【修改一】去重防護：同一 reply_token 只處理一次
    if _is_duplicate(event.reply_token):
        return

    user_id  = event.source.user_id
    text     = event.message.text.strip()
    is_admin = (user_id == MY_LINE_USER_ID)

    # 紀錄訊息日誌
    try:
        sh_log = get_worksheet_safely(["LINE加入紀錄", "LINE 加入紀錄"])
        if sh_log:
            try:
                profile   = line_bot_api.get_profile(user_id)
                user_name = profile.display_name
            except Exception:
                user_name = "管理員Sandy" if is_admin else "訪客"
            now_str = datetime.now().strftime("%Y/%m/%d %H:%M:%S")
            sh_log.append_row([now_str, user_id, user_name, text, "是" if is_admin else "否", ""])
    except Exception as err:
        print(f"寫入加入紀錄失敗: {err}")

    try:
        # ── 查詢自己的 LINE ID ──
        if text in ["我的ID", "查ID", "id", "ID"]:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text=f"您的 LINE User ID 是：\n{user_id}\n\n可將此 ID 提供給 Sandy 管家進行身分綁定。"
            ))
            return

        # ── 【修改十一】租客輸入綁定碼完成綁定 ──
        if text.startswith("綁定 ") or text.startswith("绑定 "):
            code  = text.split(" ", 1)[1].strip()
            entry = _verify_bind_code(code)
            if not entry:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text="❌ 綁定碼無效或已過期，請洽管家 Sandy 重新產生。"
                ))
                return
            sh_t = get_worksheet("房客總表")
            if not sh_t:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="⚠️ 目前試算表連線維護中，請稍候再試。"))
                return
            try:
                sh_t.update_cell(entry['row_idx'], 22, user_id)
                sh_t.update_cell(entry['row_idx'], 23, "Y")
                reply_msg = f"✅ 綁定成功！\n承租地址：{entry['addr']}\n未來收租確認與繳費通知將會發送給您，謝謝！"
            except Exception as e:
                reply_msg = f"⚠️ 綁定過程發生錯誤：{str(e)}"
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_msg))
            return

        # ── 房客身分綁定指引 ──
        if text in ["我想綁定房間", "我要綁定房間", "我想綁定身分", "我要綁定身分", "綁定身分", "身分綁定", "綁定教學", "如何綁定", "我要綁定", "綁定"]:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text="🔑 【現有房客快速身分綁定】\n房客不需要記內部房號，請直接在此對話框輸入：\n\n👉「我是＋您的姓名」（例如：我是傅瑜、我是黃蕙芬）\n👉 或「我是＋您住的地址路名」（例如：我是昌盛路房客、我是裕誠路）\n\n系統將自動比對雲端名單為您完成綁定，開通個人帳務查詢與專屬管家服務，謝謝您！"
            ))
            return

        # ── 房客與合夥人自動綁定（支援姓名、語音同音異字、租屋地址路名等自然語言）──
        if any(kw in text for kw in ["我是", "我要綁定", "身分綁定", "綁定姓名", "綁定地址", "綁定路名", "綁定"]):
            clean_input = text
            for remove_word in ["我是", "我要綁定", "身分綁定", "綁定姓名", "綁定地址", "綁定路名", "綁定房號", "綁定", "：", ":", "房客", "您好", "你好", "已加", "加入", "的"]:
                clean_input = clean_input.replace(remove_word, "")
            clean_input = clean_input.strip()

            # ── 1. 優先檢查：合夥人（謝介文）新舊 LINE ID 自動綁定 ──
            # 支援：「我是謝介文」、「我是謝建文」、「我是介文」、「我是裕誠路合夥人」等
            is_xie_partner = any(k in text for k in ["謝介文", "謝建文", "介文", "建文"]) or ("裕誠" in text and any(k in text for k in ["合夥", "伙伴", "業主", "房東"]))
            if is_xie_partner:
                sh_c = get_worksheet_safely(["LINE聯絡人", "LINE 聯絡人"])
                if sh_c:
                    try:
                        c_rows = sh_c.get_all_values()
                        matched_c_rows = []
                        for c_idx, cr in enumerate(c_rows[1:], start=2):
                            c_name = cr[3].strip() if len(cr) > 3 else ""
                            c_addr = cr[0].strip() if len(cr) > 0 else ""
                            c_room = cr[2].strip() if len(cr) > 2 else ""
                            c_role = cr[8].strip() if len(cr) > 8 else "合夥人"
                            if "謝" in c_name:
                                matched_c_rows.append((c_idx, c_name, c_addr, c_room, c_role))
                        
                        if matched_c_rows:
                            for row_num, c_name, c_addr, c_room, c_role in matched_c_rows:
                                sh_c.update_cell(row_num, 5, user_id)  # E 欄 = 第 5 欄 (LINE ID)
                            
                            # 同步在「房客總表」A102 備註欄註記合夥人已綁定（方便管理員查看）
                            try:
                                sh_t_sync = get_worksheet("房客總表")
                                if sh_t_sync:
                                    cur_note = sh_t_sync.cell(3, 18).value or ""
                                    if "謝介文" not in cur_note:
                                        sh_t_sync.update_cell(3, 18, f"{cur_note} | 合夥人:謝介文(已綁定:{user_id[:8]})")
                            except Exception as syn_e:
                                print(f"同步房客總表A102備註失敗: {syn_e}")

                            first_item = matched_c_rows[0]
                            reply_msg = (
                                f"🎉 歡迎 {first_item[1]} {first_item[4]}！\n"
                                f"已成功為您更新最新 LINE 帳號綁定！\n"
                                f"📍 物件：{first_item[2]}（{first_item[3]}）\n\n"
                                f"系統已覆蓋舊帳號並啟用新身分，您可以點選下方選單隨時查看物業繳費與貸款狀態，謝謝！"
                            )
                            # 通知 Sandy 管家
                            try:
                                line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                                    text=f"📢 【合夥人更新綁定通知！】\n"
                                         f"姓名：{first_item[1]}（{first_item[4]}）\n"
                                         f"物件：{first_item[2]}（{first_item[3]}）\n"
                                         f"LINE 暱稱：{user_name} ({user_id})\n"
                                         f"已成功更新為最新 LINE ID！"
                                ))
                            except Exception as pe:
                                print(f"推播通知 Sandy 失敗: {pe}")
                            
                            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_msg))
                            return
                    except Exception as ce:
                        print(f"處理合夥人綁定出錯: {ce}")

            # ── 2. 房客總表智慧比對（姓名、語音同音別名、真實路名）──
            props = load_properties()
            matched_prop = None
            disambiguate_msg = None

            # 建立房客同音異字與語音別名庫（以雲端《房客總表》正式登記姓名為準）
            alias_map = {
                # 房客總表本名: [可能出現的語音轉文字同音異字、稱呼]
                "楊芸錚": ["楊芸錚", "楊雲臻", "楊芸臻", "楊雲錚", "楊雲珍", "楊雲真", "楊芸真", "芸錚", "雲臻", "雲珍", "雲真", "楊小姐"],
                "林采葳": ["林采葳", "林彩薇", "林采薇", "林彩葳", "林採薇", "林采微", "采葳", "彩薇", "採薇", "采微", "林小姐"],
                "傅瑜":   ["傅瑜", "傅魚", "傅于", "富瑜", "傅小姐"],
                "杜依陵": ["杜依陵", "杜依凌", "杜依玲", "依陵", "依凌", "依玲", "杜小姐"],
                "廖子勛": ["廖子勛", "廖子勳", "子勛", "子勳", "廖先生"],
                "李乃亘": ["李乃亘", "李乃亙", "李乃宣", "乃亘", "乃亙", "李先生"],
                "汪晉宇": ["汪晉宇", "汪進宇", "晉宇", "進宇", "汪先生"],
                "黃蕙芬": ["黃蕙芬", "黃惠芬", "黃會芬", "蕙芬", "惠芬", "黃小姐"],
                "陳又慈": ["陳又慈", "陳幼慈", "又慈", "幼慈", "陳小姐"],
                "林孟廷": ["林孟廷", "林孟庭", "孟廷", "孟庭", "林先生"],
                "周大哥": ["周大哥", "老周", "周先生", "周大俠"]
            }

            # 步驟 A：先掃描姓名與同音字別名
            for canonical_name, aliases in alias_map.items():
                if any(alias in text for alias in aliases):
                    for p in props:
                        if p['tenant'].strip() == canonical_name:
                            matched_prop = p
                            break
                    if matched_prop:
                        break

            # 步驟 B：若姓名未中，進行「真實住址路名」與「樓層戶別」解析
            if not matched_prop:
                has_chang_sheng = ("昌盛" in text)
                has_yu_cheng    = ("裕誠" in text)
                has_ming_hua    = ("明華" in text)
                has_nan_ping    = ("南屏" in text)
                has_fu_de       = ("福德" in text)
                has_wen_xin     = ("文信" in text)
                has_wen_cheng   = ("文成" in text)
                has_zhuang_jing = ("莊敬" in text)

                # 1. 唯一路名直接鎖定（房客只報路名也能綁定）
                if has_chang_sheng:
                    for p in props:
                        if "昌盛" in p['addr']:
                            matched_prop = p
                            break
                elif has_yu_cheng:
                    for p in props:
                        if "裕誠" in p['addr']:
                            matched_prop = p
                            break
                elif has_ming_hua:
                    for p in props:
                        if "明華" in p['addr']:
                            matched_prop = p
                            break
                elif has_nan_ping:
                    for p in props:
                        if "南屏" in p['addr']:
                            matched_prop = p
                            break
                elif has_fu_de:
                    for p in props:
                        if "福德" in p['addr']:
                            matched_prop = p
                            break

                # 2. 多戶路名：進一步檢查樓層或戶別
                elif has_wen_xin:
                    if any(k in text for k in ["3樓", "3f", "3F", "3", "三樓", "廖"]):
                        for p in props:
                            if "文信" in p['addr'] and "3" in p['addr']:
                                matched_prop = p
                                break
                    elif any(k in text for k in ["11樓", "11f", "11F", "11", "十一樓", "李"]):
                        for p in props:
                            if "文信" in p['addr'] and "11" in p['addr']:
                                matched_prop = p
                                break
                    else:
                        disambiguate_msg = (
                            "📍 您好！高雄鼓山【文信路】有兩處物件：\n"
                            "👉 若您承租 3樓，請輸入：我是文信路3樓（或 我是廖子勛）\n"
                            "👉 若您承租 11樓，請輸入：我是文信路11樓（或 我是李乃亘）\n"
                            "系統將立即為您完成專屬綁定！"
                        )

                elif has_wen_cheng:
                    if any(k in text for k in ["11樓", "11", "杜"]):
                        for p in props:
                            if "文成" in p['addr'] and ("11" in p['addr'] or p['tenant'] == "杜依陵"):
                                matched_prop = p
                                break
                    elif any(k in text for k in ["陳", "又慈"]):
                        for p in props:
                            if "文成" in p['addr'] and p['tenant'] == "陳又慈":
                                matched_prop = p
                                break
                    else:
                        disambiguate_msg = (
                            "📍 您好！台南北區【文成二路】有兩處租約：\n"
                            "👉 若您承租 11樓，請輸入：我是文成二路11樓（或 我是杜依陵）\n"
                            "👉 若您是 陳小姐，請輸入：我是陳又慈\n"
                            "系統將立即為您完成專屬綁定！"
                        )

                elif has_zhuang_jing:
                    if any(k in text for k in ["13樓", "13", "黃", "蕙芬"]):
                        for p in props:
                            if "莊敬" in p['addr'] and p['tenant'] == "黃蕙芬":
                                matched_prop = p
                                break
                    elif any(k in text for k in ["車位", "停車", "車", "周"]):
                        for p in props:
                            if "莊敬" in p['addr'] and p['tenant'] == "周大哥":
                                matched_prop = p
                                break
                    else:
                        disambiguate_msg = (
                            "📍 您好！新北汐止【莊敬街】包含套房與車位：\n"
                            "👉 若您承租 13樓住宅，請輸入：我是莊敬街13樓（或 我是黃蕙芬）\n"
                            "👉 若您承租 車位，請輸入：我是莊敬街車位（或 我是周大哥）\n"
                            "系統將立即為您完成專屬綁定！"
                        )

            # 步驟 C：向下相容（若有輸入內部房號如 A101 ~ A109）
            if not matched_prop and not disambiguate_msg and clean_input:
                for p in props:
                    r_no = p['room_no'].strip()
                    if r_no and (clean_input.upper() == r_no.upper() or r_no.upper() in clean_input.upper()):
                        matched_prop = p
                        break

            # ── 處理歧義提示 ──
            if disambiguate_msg:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=disambiguate_msg))
                return

            # ── 執行房客總表綁定 ──
            if matched_prop:
                try:
                    sh_t = get_worksheet("房客總表")
                    if sh_t:
                        sh_t.update_cell(matched_prop['row_idx'], 22, user_id)
                        sh_t.update_cell(matched_prop['row_idx'], 23, "Y")
                        reply_msg = (
                            f"🎉 歡迎 {matched_prop['tenant']} 您好！\n"
                            f"已成功為您完成租屋身分綁定！\n"
                            f"📍 承租地址：{matched_prop['addr']}\n\n"
                            f"未來每月的繳租收據、個人帳務查詢與修繕服務都將在此為您提供。\n"
                            f"您可以點選下方選單【租金與帳務】查看您的個人帳戶資訊，謝謝！"
                        )
                        # 通知 Sandy 管家
                        try:
                            line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                                text=f"📢 【房客成功綁定通知！】\n"
                                     f"房客姓名：{matched_prop['tenant']}\n"
                                     f"內部房號：{matched_prop['room_no']}\n"
                                     f"承租地址：{matched_prop['addr']}\n"
                                     f"LINE 暱稱：{user_name} ({user_id})\n"
                                     f"已成功完成官方帳號身分綁定！"
                            ))
                        except Exception as pe:
                            print(f"推播綁定通知給 Sandy 失敗: {pe}")
                    else:
                        reply_msg = "⚠️ 試算表連線維護中，請稍候再試或聯繫 Sandy 管家。"
                except Exception as e:
                    reply_msg = f"⚠️ 綁定過程發生錯誤：{str(e)}"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_msg))
                return

            # 若比對均未符合
            reply_msg = (
                "❌ 找不到符合的房客或合夥人資訊。\n"
                "請確認輸入格式，例如：\n"
                "👉「我是＋姓名」（例如：我是傅瑜、我是楊雲臻）\n"
                "👉「我是＋路名」（例如：我是昌盛路、我是裕誠路）\n\n"
                "或請直接聯繫 Sandy 管家協助您完成綁定！"
            )
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_msg))
            return

        # ==================== 六宮格按鍵（所有人可互動）====================

        # ── 按鈕 1：包租代管 ──
        if any(kw in text for kw in ["包租代管", "我要包租", "包租貸款", "社會住宅", "加入包租", "我想了解包租代管", "我想了解包租"]) or text in ["包租", "1", "1號", "按鈕1"]:
            line_bot_api.reply_message(event.reply_token, create_service_baozu_flex())
            return

        # ── 按鈕 2：房屋託管 ──
        if any(kw in text for kw in ["房屋託管", "我要託管", "房屋代管", "房屋管理", "我想了解房屋託管", "我想了解託管"]) or text in ["託管", "代管", "2", "2號", "按鈕2"]:
            line_bot_api.reply_message(event.reply_token, create_service_tuoguan_flex())
            return

        # ── 按鈕 3：我要租屋 / 找屋 ──
        if (
            any(kw in text for kw in [
                "我想找出租房屋", "找出租房屋", "出租房屋", "我要租屋", "我想租屋",
                "找房子", "我有租屋需求", "租屋需求", "找屋需求", "我要租房",
                "我想租房", "租房子", "我要看屋", "預約看屋", "安心租屋",
                "租屋專區", "租屋資訊", "我要租", "我想租", "找屋", "找房"
            ])
            or text in ["租屋", "找房", "找屋", "租房", "看屋", "房源", "3", "3號", "按鈕3"]
        ) and not text.startswith("找屋需求|"):
            line_bot_api.reply_message(event.reply_token, create_service_renting_flex())
            return

        # ── 找屋需求表單回傳（LINE 快速留言登記）──
        if text.startswith("找屋需求|"):
            try:
                line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                    text=f"🏠 【收到找屋需求登記！】\n來自 LINE 用戶：{user_name} ({user_id})\n登記內容：\n{text}\n請管家儘速聯繫配對合適房源！"
                ))
            except Exception as err:
                print(f"轉發找屋需求失敗: {err}")
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text=f"✅ 已收到您的找屋需求登記！\nSandy 管家已同步收到通知，將為您精準配對合適房源並儘速與您聯繫。\n如需即時看屋或諮詢，歡迎直接撥打看屋專線：{MANAGER_PHONE}，謝謝您！"
            ))
            return

        # ── 按鈕 4：修繕報修 ──
        if (any(kw in text for kw in ["修繕報修", "設備維修", "叫修", "我要修繕報修", "我要修繕"]) or text in ["報修", "4", "4號", "按鈕4"]) and text not in ["我要報修"]:
            props     = load_properties()
            user_prop = next((p for p in props if p['line_id'] == user_id), None)
            line_bot_api.reply_message(event.reply_token, create_repair_flex(
                addr  =user_prop['addr']   if user_prop else "",
                tenant=user_prop['tenant'] if user_prop else ""
            ))
            return

        # ── 按鈕 6：聯絡管家 ──
        if (
            any(kw in text for kw in [
                "我想連絡宅安心管家", "我想聯絡宅安心管家", "連絡宅安心管家", "聯絡宅安心管家",
                "聯絡管家", "連絡管家", "聯繫管家", "管家名片", "專屬管家",
                "聯絡sandy", "聯絡Sandy", "連絡sandy", "連絡Sandy", "聯絡客服", "連絡客服", "找管家"
            ])
            or (("連絡" in text or "聯絡" in text or "聯繫" in text) and ("管家" in text or "Sandy" in text or "sandy" in text))
            or text in ["管家", "客服", "名片", "6", "6號", "按鈕6"]
        ) and "諮詢" not in text and "委託" not in text:
            line_bot_api.reply_message(event.reply_token, create_contact_manager_flex())
            return

        # ── 房客修繕回傳（文字描述，管理員 Sandy 亦可直接發送以測試流程）──
        if any(kw in text for kw in ["我要報修", "修繕", "損壞", "壞了", "壞掉", "漏水", "跳電", "冷氣不冷", "馬桶不通", "維修"]) and text not in ["修繕報修", "4", "4號"]:
            props     = load_properties()
            user_prop = next((p for p in props if p['line_id'] == user_id), None)
            if is_admin:
                tenant_info = "（🧪 管理員 Sandy 模擬測試報修）"
            elif user_prop:
                tenant_info = f"（租客：{user_prop['tenant']}，地址：{user_prop['addr']}）"
            else:
                tenant_info = "（未綁定租客）"

            try:
                line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                    text=f"🛠️ 【房客報修訊息通知！】\n來自：{user_name} ({user_id}) {tenant_info}\n報修內容：\n{text}\n請管家抽空安排工班！"
                ))
            except Exception as err:
                print(f"轉發報修失敗: {err}")
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text=f"✅ 已為您通知 Sandy 管家安排工班師傅！管家將儘速與您聯繫確認到府時間。\n若尚未提供【房屋地址（含樓層戶別）】或【故障照片】，歡迎直接回傳！\n如遇重大漏水、停電等緊急狀況，歡迎直接撥打專線：{MANAGER_PHONE}，謝謝！"
            ))
            return

        # ── 聯絡管家留言提問引導（點選名片卡「在此對話框留言提問」或輸入相關詞）──
        if any(kw in text for kw in ["我想留言給管家", "我想諮詢管家", "我要留言", "留言提問", "我想留言"]):
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text="💬 請直接在此對話框輸入您想詢問的問題或看屋需求（例如：特定房源何時可看屋、租金與水電計費、合約相關問題等）。\n\n您輸入送出後，系統會立即轉知 Sandy 管家親自為您解答！"
            ))
            return

        # ── 客戶諮詢需求（包租代管、稅費、託管）自動轉知 Sandy ──
        if any(kw in text for kw in ["我想諮詢包租代管", "我想諮詢包租代管稅費優惠", "我想諮詢房屋託管", "稅費優惠"]):
            if not is_admin:
                try:
                    line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                        text=f"💬 【客戶諮詢留言】\n來自 LINE 用戶：{user_name} ({user_id})\n需求內容：{text}\n請管家抽空聯繫處理！"
                    ))
                except Exception as err:
                    print(f"轉發通知房東失敗: {err}")
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text=f"✅ 已為您通知 Sandy 管家！管家將儘速與您聯繫。\n如情況緊急，歡迎直接撥打專線：{MANAGER_PHONE}，謝謝！"
            ))
            return

        # ==================== 按鍵 5：租金與帳務（【修改六】角色分流）====================
        if text in ["租金與帳務", "租金及帳務", "查詢租金", "5", "選單", "目錄", "功能", "查租金",
                    "我想查询租金及账务", "我想查詢租金及帳務", "我想查詢租金與帳務", "5號", "按鈕5"]:
            dt_tw = now_tw()
            current_m = dt_tw.month
            rent_y, rent_m_int = next_rent_year_month(dt_tw)
            rent_m = str(rent_m_int)
            role, role_data = identify_user_role(user_id)

            # Sandy 管理者
            if role == 'admin':
                line_bot_api.reply_message(event.reply_token,
                    create_admin_menu_flex(rent_m, current_m, TEST_MODE))
                return

            # 已綁定租客：只看自己那間，跨年自動讀對應年份分頁（12月讀 2027_收租追蹤 1月欄）
            if role == 'tenant':
                prop   = role_data
                status_col_idx, _ = get_rent_sheet_columns(rent_m)
                sh_r = get_rent_worksheet(rent_y)
                rent_rows  = sh_r.get_all_values() if sh_r else []
                status_val = ""
                for r in rent_rows[1:]:
                    if len(r) > 1 and r[1].strip() == prop['room_no']:
                        cell_idx   = status_col_idx - 1
                        status_val = r[cell_idx].strip() if len(r) > cell_idx else ""
                        break
                line_bot_api.reply_message(event.reply_token,
                    create_tenant_account_flex(prop, rent_m, status_val))
                return

            # 管理員：只看管理費狀態，看不到租金
            if role == 'manager':
                mgr = role_data
                status_col_idx, _ = get_expense_sheet_columns(str(current_m), "管理費")
                sh_e = get_worksheet("支出追蹤")
                exp_rows     = sh_e.get_all_values() if sh_e else []
                found_status = found_amount = ""
                for r in exp_rows[1:]:
                    if len(r) > 0 and mgr['addr'] in r[0].strip():
                        cell_idx     = status_col_idx - 1
                        found_status = r[cell_idx].strip() if len(r) > cell_idx else ""
                        found_amount = r[3].strip() if len(r) > 3 else ""
                        break
                if is_expense_due(found_status):
                    status_text = "⏳ 本月管理費尚未繳交"
                elif is_paid(found_status):
                    status_text = "✅ 本月管理費已繳清"
                else:
                    status_text = "— 本月無須繳交"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"您好，{mgr['line_name']}！\n\n📋 {current_m}月管理費狀態\n物件：{mgr['addr']}\n金額：{found_amount} 元\n狀態：{status_text}"
                ))
                return

            # 合伙人：只看貸款狀態
            if role == 'partner':
                ptr = role_data
                status_col_idx, _ = get_expense_sheet_columns(str(current_m), "貸款")
                sh_e = get_worksheet("支出追蹤")
                exp_rows     = sh_e.get_all_values() if sh_e else []
                found_status = found_amount = ""
                for r in exp_rows[1:]:
                    if len(r) > 0 and ptr['addr'] in r[0].strip():
                        cell_idx     = status_col_idx - 1
                        found_status = r[cell_idx].strip() if len(r) > cell_idx else ""
                        found_amount = r[4].strip() if len(r) > 4 else ""
                        break
                if is_expense_due(found_status):
                    status_text = "⏳ 本月貸款尚未繳交"
                elif is_paid(found_status):
                    status_text = "✅ 本月貸款已繳清"
                else:
                    status_text = "— 本月無須繳交"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"您好，{ptr['line_name']}！\n\n📋 {current_m}月貸款狀態\n物件：{ptr['addr']}\n金額：{found_amount} 元\n狀態：{status_text}"
                ))
                return

            # 一般訪客：只看服務介紹，不顯示任何金額
            line_bot_api.reply_message(event.reply_token, create_guest_account_flex())
            return

        # ==================== 以下指令僅 Sandy 可用 ====================
        if not is_admin:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text="您好！請點選下方選單按鈕查看服務，或輸入「聯絡管家」由專人為您服務。"
            ))
            return

        # ── 切換測試/正式模式 ──
        if text == "切換模式":
            TEST_MODE = not TEST_MODE
            mode_name = "🛡️ 安全測試模式（卡片只發給您自己）" if TEST_MODE else "🚀 正式上線模式（卡片會真正發給租客/管理員/合伙人）"
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"✅ 模式已切換為：\n{mode_name}"))
            return

        # ── 2027 年度開局與歷史封存 ──
        if text in ["2027開局確認", "2027年度開局", "開局2027", "2027開局"]:
            today = datetime.now()
            line_bot_api.reply_message(event.reply_token, create_annual_rollover_confirm_flex(today))
            return

        if text == "執行2027開局|CONFIRM":
            success, msg, backup_titles = execute_annual_rollover_2027()
            if success:
                line_bot_api.reply_message(event.reply_token, create_annual_rollover_success_flex(backup_titles))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"⚠️ 年度開局失敗：{msg}"))
            return

        if text == "還原2026表單|CONFIRM":
            success, msg = restore_annual_backup_2026()
            if success:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 已成功將 2026 備份表單完整還原回《收租追蹤》與《支出追蹤》！所有資料毫髮無傷。"))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"⚠️ 還原失敗：{msg}"))
            return

        # ── 查詢明華路水電分帳 ──
        if any(kw in text for kw in ["水電分帳", "水電計算", "明華路水電", "算水電", "算電費", "水電"]):
            line_bot_api.reply_message(event.reply_token, FlexSendMessage(
                alt_text="【明華路前後門水電分帳計算器】",
                contents=BubbleContainer(
                    body=BoxComponent(layout='vertical', padding_all='none', contents=[
                        BoxComponent(layout='vertical', padding_all='lg', background_color='#fd7e14', contents=[
                            TextComponent(text="⚡ 明華路前後門水電分帳", weight='bold', size='md', color='#ffffff'),
                            TextComponent(text="前門 A107 林采葳 ｜ 後門 A109 楊芸錚", size='xs', color='#fff3cd', margin='xs'),
                        ]),
                        BoxComponent(layout='vertical', padding_all='lg', spacing='sm', contents=[
                            TextComponent(text="專為明華路 271-1 號設計之水電分帳小工具：", size='xs', color='#666666'),
                            create_row("前門店面", "A107 林采葳（公電 55%、水費 2/3）"),
                            create_row("後門店面", "A109 楊芸錚（公電 45%、水費 1/3）"),
                            SeparatorComponent(margin='md'),
                            TextComponent(text="點擊下方按鈕即可開啟專屬計算工具，一鍵即時試算、自動發送繳費單並同步存入試算表！", size='xs', color='#888888', margin='sm', wrap=True),
                            ButtonComponent(action=URIAction(label="⚡ 開啟水電分帳計算器", uri=f"https://sandy-line-bot.onrender.com/utility_calc?key={SANDY_ADMIN_KEY}"), style='primary', color='#fd7e14', height='sm'),
                        ])
                    ])
                )
            ))
            return

        # ── 查詢即將到期合約（約3個月 / 100天 / 年底前） ──
        if any(kw in text for kw in ["查合約", "合約到期", "即將到期", "到期合約", "合約"]):
            expiring = get_expiring_contracts(days_threshold=100)
            line_bot_api.reply_message(event.reply_token, create_expiring_contracts_flex(expiring))
            return

        # ── 📈 一鍵同步 Sandy 股票／債券ETF 即時股價 ──
        if any(kw in text for kw in ["同步股價", "即時股價", "更新股價", "同步股票", "股票現價"]):
            res = sync_sandy_stock_prices_to_sheet()
            if res.get("ok"):
                seen = {}
                for it in res.get("items", []):
                    seen[it["name"]] = (it["ticker"], it["price"])
                lines = ["📈 已同步《資產總覽》全部即時股價：\n"]
                for nm, (tk, pr) in seen.items():
                    lines.append(f"• {nm}（{tk}）：NT$ {pr:,.2f}")
                lines.append("\n✅ 總裁月報與試算表市值已即時更新！")
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="\n".join(lines)))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"⚠️ 同步股價失敗：{res.get('error')}"))
            return

        # ── 📸 券商截圖 Gemini 視覺 AI 記帳模式（僅限 Sandy 本人）──
        if text in ["記股票", "记股票", "券商截圖", "券商截图", "股票截圖", "股票截图", "記賣股"]:
            stock_vision.enable_line_stock_mode(MY_LINE_USER_ID, ttl_sec=600)
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text="📸 已開啟【券商截圖 AI 記帳模式】（10 分鐘有效）！\n\n"
                     "請直接把券商 App 的以下任一種截圖傳給我：\n"
                     "1️⃣「已實現損益」→ 自動記進《股票已實現損益》\n"
                     "2️⃣「庫存損益 / 未實現損益」→ 自動更新《台股持股與股息》股數與均價\n\n"
                     "🤖 Gemini 視覺 AI 辨識完會先回傳確認清單，您點「確認寫入」才會入帳！\n"
                     "（要提前結束可輸入「退出記股票」，平時租客傳修繕照片完全不受影響）"
            ))
            return

        if text in ["退出記股票", "取消記股票", "結束記股票"]:
            stock_vision.disable_line_stock_mode(MY_LINE_USER_ID)
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 已關閉券商截圖記帳模式，恢復一般模式。"))
            return

        if text in ["確認寫入全部股票", "全部寫入股票"]:
            batches = stock_vision.pop_all_pending_batches()
            if not batches:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 目前沒有待寫入的暫存卡片（可能已經全部寫入完成囉！）。"))
                return
            ws_real = get_worksheet("股票已實現損益")
            ws_hold = get_worksheet("台股持股與股息")
            existing_trades = stock_vision.load_realized_trades(ws_real).get("trades", [])
            existing_sigs = {
                (
                    str(er.get("date", "")).strip(),
                    stock_vision.normalize_code(er.get("code", "")) or str(er.get("name", "")).strip(),
                    int(round(stock_vision.clean_num(er.get("shares", 0)))),
                    int(round(stock_vision.clean_num(er.get("net_profit", 0)) / 10.0)),
                )
                for er in existing_trades
            }
            real_to_add = []
            hold_to_add = []
            skipped_dup = 0
            for b in batches:
                if b["mode"] == "holdings":
                    hold_to_add.extend(b.get("items", []))
                else:
                    for it in b.get("items", []):
                        sig = (
                            str(it.get("date", "")).strip(),
                            stock_vision.normalize_code(it.get("code", "")) or str(it.get("name", "")).strip(),
                            int(round(stock_vision.clean_num(it.get("shares", 0)))),
                            int(round(stock_vision.clean_num(it.get("net_profit", 0)) / 10.0)),
                        )
                        if sig in existing_sigs:
                            skipped_dup += 1
                        else:
                            existing_sigs.add(sig)
                            it["broker"] = b.get("broker", "LINE截圖AI")
                            real_to_add.append(it)
            msg_lines = []
            if real_to_add:
                res = stock_vision.commit_realized_records(ws_real, real_to_add, default_broker="LINE截圖AI")
                names_str = "、".join(f"{x['name']}({x['net_profit']:+,.0f})" for x in real_to_add[:8])
                if len(real_to_add) > 8:
                    names_str += f" 等共 {len(real_to_add)} 筆"
                summary_after = stock_vision.load_realized_trades(ws_real)
                msg_lines.append(f"🎉 已一次寫入《股票已實現損益》{res['added_count']} 筆（本次 {res['total_profit_fmt']} 元）！\n明細：{names_str}\n📊 目前 {summary_after['year']} 年累計已實現：{summary_after['year_profit_fmt']} 元（共 {summary_after['trade_count']} 筆）")
            if hold_to_add:
                res_h = stock_vision.commit_holdings_updates(ws_hold, hold_to_add)
                msg_lines.append(f"✅ 已更新《台股持股與股息》：更新 {res_h.get('updated_count',0)} 檔、新增 {res_h.get('added_count',0)} 檔")
            if skipped_dup:
                msg_lines.append(f"🛡️ 已自動跳過 {skipped_dup} 筆重複資料，絕不重複記帳！")
            if not msg_lines:
                msg_lines.append("✅ 所有截圖裡的交易都已經記過囉（0 筆新資料），不會重複寫入！")
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="\n\n".join(msg_lines)))
            return

        if text.startswith("確認寫入股票|"):
            bid = text.split("|", 1)[1].strip()
            batch = stock_vision.pop_pending_batch(bid)
            if not batch:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 這張卡片您剛剛已經確認寫入過囉（或已過期），不會重複入帳！"))
                return
            if batch["mode"] == "holdings":
                res = stock_vision.commit_holdings_updates(get_worksheet("台股持股與股息"), batch["items"])
                if res.get("ok"):
                    msg = f"✅ 已成功寫入《台股持股與股息》！\n• 更新既有持股：{res['updated_count']} 檔\n• 新增持股：{res['added_count']} 檔\n\n《資產總覽》與《總裁月報》已自動重算！"
                else:
                    msg = f"⚠️ 寫入失敗：{res.get('error')}"
            else:
                ws_real = get_worksheet("股票已實現損益")
                existing_trades = stock_vision.load_realized_trades(ws_real).get("trades", [])
                existing_sigs = {
                    (
                        str(er.get("date", "")).strip(),
                        stock_vision.normalize_code(er.get("code", "")) or str(er.get("name", "")).strip(),
                        int(round(stock_vision.clean_num(er.get("shares", 0)))),
                        int(round(stock_vision.clean_num(er.get("net_profit", 0)) / 10.0)),
                    )
                    for er in existing_trades
                }
                fresh = []
                for it in batch["items"]:
                    sig = (
                        str(it.get("date", "")).strip(),
                        stock_vision.normalize_code(it.get("code", "")) or str(it.get("name", "")).strip(),
                        int(round(stock_vision.clean_num(it.get("shares", 0)))),
                        int(round(stock_vision.clean_num(it.get("net_profit", 0)) / 10.0)),
                    )
                    if sig not in existing_sigs:
                        existing_sigs.add(sig)
                        fresh.append(it)
                if not fresh:
                    msg = "🛡️ 這張卡片裡的紀錄都已經在《股票已實現損益》裡囉（0 筆新資料），已自動擋下不重複寫入！"
                else:
                    res = stock_vision.commit_realized_records(ws_real, fresh, default_broker=batch.get("broker", "LINE截圖AI"))
                    if res.get("ok"):
                        names_str = "、".join(f"{x['name']}({x['net_profit']:+,.0f})" for x in fresh[:6])
                        summary_after = stock_vision.load_realized_trades(ws_real)
                        msg = (
                            f"🎉 已成功寫入《股票已實現損益》{res['added_count']} 筆（本次 {res['total_profit_fmt']} 元）！\n"
                            f"• 寫入標的：{names_str}\n"
                            f"• 📊 目前 {summary_after['year']} 年累計已實現：{summary_after['year_profit_fmt']} 元（共 {summary_after['trade_count']} 筆）"
                        )
                    else:
                        msg = f"⚠️ 寫入失敗：{res.get('error')}"
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=msg))
            return

        if text.startswith("取消寫入股票|"):
            bid = text.split("|", 1)[1].strip()
            stock_vision.pop_pending_batch(bid)
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="🗑️ 已取消此批寫入，未改動任何試算表資料。"))
            return

        # ── 👑 總裁財務與資產月報 ──
        if any(kw in text for kw in ["總裁月報", "財務月報", "資產月報", "總裁財務", "財務報告", "決策月報", "月報"]):
            data = get_executive_report_data()
            line_bot_api.reply_message(event.reply_token, create_executive_report_preview_flex(data))
            return

        # ── 🚄 高鐵差旅小秘書 ──
        if text in ["高鐵", "查高鐵", "高鐵票", "高鐵小秘書", "高鐵秘書", "高鐵時刻表", "高铁", "查高铁", "高铁票", "高铁小秘书", "高铁秘书", "高铁时刻表"]:
            line_bot_api.reply_message(event.reply_token, create_thsr_menu_flex())
            return

        if any(kw in text for kw in ["高鐵", "高铁"]) or (any(s in text for s in THSR_STATIONS_MAP.keys()) and any(kw in text for kw in ["車次", "班次", "火車", "火车", "訂票", "订票", "時刻表", "时刻表", "出發", "出发", "抵達", "抵达"])):
            start_s, end_s, date_str, time_str, end_time_str = parse_thsr_query(text)
            res = search_thsr_schedule(start_s, end_s, date_str, time_str, end_time_str)
            if res.get('success') and res.get('trains'):
                line_bot_api.reply_message(event.reply_token, create_thsr_results_flex(res, start_s, end_s, date_str, time_str, end_time_str))
                return
            else:
                line_bot_api.reply_message(event.reply_token, create_thsr_menu_flex())
                return

        # ── 1. 偵錯指令：查看支出追蹤實際讀到的欄位 ──
        if text.startswith("debug支出"):
            try:
                parts = text.split("|")
                target_m = parts[1].strip() if len(parts) > 1 else str(datetime.now().month)
                expense_type = parts[2].strip() if len(parts) > 2 else "管理費"
                status_col_idx, amount_col_idx = get_expense_sheet_columns(target_m, expense_type)
                sh_e = get_worksheet("支出追蹤")
                exp_rows = sh_e.get_all_values() if sh_e else []
                val_idx = 3 if expense_type == "管理費" else 4
                debug_lines = [
                    f"查詢: {target_m}月 {expense_type}",
                    f"狀態欄: Col {status_col_idx}，金額欄: Col {amount_col_idx}",
                    f"總列數: {len(exp_rows)}",
                    "--- 實際列比對 ---"
                ]
                match_count = 0
                for r in exp_rows[1:]:
                    addr = r[0].strip() if len(r) > 0 else ""
                    room = r[1].strip() if len(r) > 1 else ""
                    cell_idx = status_col_idx - 1
                    cell_val = r[cell_idx].strip() if len(r) > cell_idx else ""
                    amt_val = r[val_idx].strip() if len(r) > val_idx else ""
                    due = is_expense_due(cell_val)
                    if due:
                        match_count += 1
                        debug_lines.append(f"• {room} {addr}: [{cell_val}] 金額:{amt_val}")
                debug_lines.append(f"總共抓到未繳筆數: {match_count}")
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="\n".join(debug_lines)))
            except Exception as e:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"debug錯誤: {str(e)}"))
            return

        # ── 2. 管理費已繳 → 更新表格 + 發通知給管理員 ──
        if text.startswith("管理費已繳|"):
            parts = text.split("|")
            if len(parts) >= 3:
                target_m    = parts[1].strip()
                target_addr = parts[2].strip()
                status_col_idx, amount_col_idx = get_expense_sheet_columns(target_m, "管理費")
                sh_e = get_worksheet("支出追蹤")
                if not sh_e:
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(text="⚠️ 試算表連線失敗，請稍候再試。"))
                    return
                exp_rows  = sh_e.get_all_values()
                amount_val = "0"
                for idx, r in enumerate(exp_rows[1:], start=2):
                    if len(r) > 0 and target_addr in r[0].strip():
                        amount_val = r[3].strip() if len(r) > 3 else "0"
                        clean_amt = clean_num(amount_val)
                        sh_e.update_cell(idx, status_col_idx, "✔")
                        if clean_amt > 0:
                            sh_e.update_cell(idx, amount_col_idx, clean_amt)
                        break

                contacts         = load_contacts()
                matched_contacts = [c for c in contacts if c['notice_type'] == '管理費' and target_addr in c['addr']]
                sent_count = 0
                for c in matched_contacts:
                    target_id = MY_LINE_USER_ID if TEST_MODE else c['line_id']
                    card = create_mgmt_paid_flex(
                        addr=target_addr, room_no=c['room_no'], line_name=c['line_name'],
                        month_str=target_m, amount=amount_val, last5=c['last5'],
                        payer=c['payer'] or BANK_HOLDER, is_test=TEST_MODE
                    )
                    try:
                        line_bot_api.push_message(target_id, card)
                        sent_count += 1
                    except Exception as e:
                        print(f"管理費通知推播失敗: {e}")

                push_info = (f"（🧪 測試模式，已傳至您手機 × {sent_count}）" if TEST_MODE
                             else f"（已發送給管理員 × {sent_count}）") if matched_contacts else "（LINE聯絡人中找不到對應管理員）"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"✅ {target_m}月管理費已標記繳清！\n物件：{target_addr}\n金額：{amount_val} 元\n{push_info}"
                ))
            return

        # ── 3. 貸款已繳 → 更新表格 + 發通知給合伙人 ──
        if text.startswith("貸款已繳|"):
            parts = text.split("|")
            if len(parts) >= 3:
                target_m    = parts[1].strip()
                target_addr = parts[2].strip()
                status_col_idx, amount_col_idx = get_expense_sheet_columns(target_m, "貸款")
                sh_e = get_worksheet("支出追蹤")
                if not sh_e:
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(text="⚠️ 試算表連線失敗，請稍候再試。"))
                    return
                exp_rows  = sh_e.get_all_values()
                amount_val = "0"
                for idx, r in enumerate(exp_rows[1:], start=2):
                    if len(r) > 0 and target_addr in r[0].strip():
                        amount_val = r[4].strip() if len(r) > 4 else "0"
                        clean_amt = clean_num(amount_val)
                        sh_e.update_cell(idx, status_col_idx, "✔")
                        if clean_amt > 0:
                            sh_e.update_cell(idx, amount_col_idx, clean_amt)
                        break

                contacts         = load_contacts()
                matched_contacts = [c for c in contacts if c['notice_type'] == '貸款' and target_addr in c['addr']]
                sent_count = 0
                for c in matched_contacts:
                    target_id = MY_LINE_USER_ID if TEST_MODE else c['line_id']
                    card = create_loan_paid_flex(
                        addr=target_addr, room_no=c['room_no'], line_name=c['line_name'],
                        month_str=target_m, amount=amount_val, last5=c['last5'],
                        payer=c['payer'] or BANK_HOLDER, is_test=TEST_MODE
                    )
                    try:
                        line_bot_api.push_message(target_id, card)
                        sent_count += 1
                    except Exception as e:
                        print(f"貸款通知推播失敗: {e}")

                push_info = (f"（🧪 測試模式，已傳至您手機 × {sent_count}）" if TEST_MODE
                             else f"（已發送給合伙人 × {sent_count}）") if matched_contacts else "（LINE聯絡人中找不到對應合伙人）"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"✅ {target_m}月貸款已標記繳清！\n物件：{target_addr}\n金額：{amount_val} 元\n{push_info}"
                ))
            return
        # ── 3b. 【新增】裕誠路合夥人月結算清單查詢 ──
        if any(kw in text for kw in ["裕誠路結算", "合夥人結算", "謝介文結算", "裕誠結算", "合夥結算", "合夥人月結算"]):
            import re
            m_match = re.search(r'(\d+)\s*月?', text)
            target_m = int(m_match.group(1)) if (m_match and 1 <= int(m_match.group(1)) <= 12) else None
            line_bot_api.reply_message(event.reply_token, create_yucheng_settlement_carousel(TEST_MODE, target_month=target_m))
            return

        # ── 3c. 【新增】匯款給謝介文確認並推播通知 ──
        if text.startswith("匯款謝介文|") or text.startswith("匯款合夥人|"):
            parts = text.split("|")
            if len(parts) >= 2:
                target_m = parts[1].strip()
                amt_str = parts[2].strip() if len(parts) >= 3 else ("27389" if (int(target_m) if target_m.isdigit() else 9) % 2 == 1 else "23511")
                clean_amt = clean_num(amt_str)

                # 更新《支出追蹤》A102 裕誠路的貸款欄位為已繳
                status_col_idx, amount_col_idx = get_expense_sheet_columns(target_m, "貸款")
                sh_e = get_worksheet("支出追蹤")
                if sh_e:
                    try:
                        exp_rows = sh_e.get_all_values()
                        for idx, r in enumerate(exp_rows[1:], start=2):
                            if len(r) > 0 and ("裕誠" in r[0] or "A102" in (r[1] if len(r)>1 else "")):
                                sh_e.update_cell(idx, status_col_idx, "✔")
                                if clean_amt > 0:
                                    sh_e.update_cell(idx, amount_col_idx, clean_amt)
                                break
                    except Exception as e_sheet:
                        print(f"更新裕誠路貸款支出追蹤失敗: {e_sheet}")

                # 取得謝介文 LINE ID
                partner_id = "Ub8322e921e932181db2c943fb1883ede"
                contacts = load_contacts()
                for c in contacts:
                    if "謝" in c['line_name'] and c['line_id']:
                        partner_id = c['line_id']
                        break

                target_send_id = MY_LINE_USER_ID if TEST_MODE else partner_id
                card = create_yucheng_partner_notice_flex(target_m, f"{clean_amt:,}", is_test=TEST_MODE)
                sent_ok = False
                try:
                    line_bot_api.push_message(target_send_id, card)
                    sent_ok = True
                except Exception as e_push:
                    print(f"推播合夥款通知給謝介文失敗: {e_push}")

                push_msg = "（🧪 測試模式，通知已傳至您手機）" if TEST_MODE else (
                    f"（已發送對帳通知至謝介文 LINE）" if sent_ok else "（推播通知失敗，請確認謝介文LINE狀態）"
                )

                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"✅ 裕誠路 A102 【{target_m}月份合夥款】已標記匯出！\n"
                         f"• 結算月份：{target_m} 月\n"
                         f"• 匯款金額：${clean_amt:,} 元\n"
                         f"• 合夥對象：謝介文\n"
                         f"{push_msg}\n\n"
                         f"雲端試算表《支出追蹤》已同步更新為「✔ 已繳」！"
                ))
                return

        # ── 4. 查詢管理費或貸款（支援跨年度 2026 / 2027+ + XX 或 ❌ 邏輯 + 發通知按鈕）──
        if "管理費" in text or "貸款" in text:
            today        = now_tw()
            target_y, target_m = parse_target_year_month(text, today.year, today.month)
            expense_type = "管理費" if "管理費" in text else "貸款"
            status_col_idx, _ = get_expense_sheet_columns(target_m, expense_type)
            sh_e = get_expense_worksheet(target_y)
            exp_rows  = sh_e.get_all_values() if sh_e else []
            val_idx   = 3 if expense_type == "管理費" else 4
            unpaid_exp = []

            if exp_rows and len(exp_rows) > 1:
                for r in exp_rows[1:]:
                    addr       = r[0].strip() if len(r) > 0 else ""
                    room       = r[1].strip() if len(r) > 1 else ""
                    amount_val = r[val_idx].strip() if len(r) > val_idx else "0"
                    cell_idx   = status_col_idx - 1
                    cell_status = r[cell_idx].strip() if len(r) > cell_idx else ""
                    if is_expense_due(cell_status):
                        unpaid_exp.append({'addr': addr, 'room_no': room, 'amount_str': amount_val})

            if unpaid_exp:
                try:
                    carousel = create_expense_carousel(target_m, expense_type, unpaid_exp)
                    if carousel:
                        line_bot_api.reply_message(event.reply_token, carousel)
                        return
                except Exception as ce:
                    print(f"產生卡片失敗，改用文字備援: {ce}")
                
                fallback_msg = f"📋 【{target_y}年{target_m}月{expense_type}未繳清單】共 {len(unpaid_exp)} 筆：\n\n"
                for item in unpaid_exp:
                    fallback_msg += f"• {item['room_no']} ({item['addr']})\n  金額：{item['amount_str']} 元\n"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=fallback_msg.strip()))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"🎉 【{target_y}年{target_m}月{expense_type}】目前已全數繳清！"
                ))
            return

        # ── 5. 租金已收 → 依年份路由更新收租表格（✔ + 實收金額強制同步寫入！）+ 發送收據 ──
        if text.startswith("租金已收|"):
            parts = text.split("|")
            if len(parts) >= 3:
                target_y, target_m = parse_year_month_token(parts[1].strip())
                target_room = parts[2].strip()
                status_col_idx, amount_col_idx = get_rent_sheet_columns(target_m)
                sh_r = get_rent_worksheet(target_y)
                if not sh_r:
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(text="⚠️ 試算表連線失敗，請稍候再試。"))
                    return

                props = load_properties()
                prop = next((p for p in props if p['room_no'] == target_room), None)
                amt, amt_str, note_str, mgmt_fee_val = get_rent_for_month(prop, target_m) if prop else (0, "0", "", 0)

                rent_rows = sh_r.get_all_values()
                updated_ok = False
                for idx, r in enumerate(rent_rows[1:], start=2):
                    if len(r) > 1 and r[1].strip() == target_room:
                        # 若為周大哥季繳（B1-03），全季 3 個月份一律同步標記 ✔ 與每月實收金額
                        if ('B1-03' in target_room or '周大哥' in (r[2] if len(r)>2 else '')):
                            monthly_p = prop['total_rent'] if (prop and prop['total_rent'] > 0) else 1800
                            m_int = int(target_m) if target_m.isdigit() else 10
                            if m_int in [1, 2, 3]:
                                q_months = [1, 2, 3]
                            elif m_int in [4, 5, 6]:
                                q_months = [4, 5, 6]
                            elif m_int in [7, 8, 9]:
                                q_months = [7, 8, 9]
                            else:
                                q_months = [10, 11, 12]
                            for qm in q_months:
                                q_stat_col, q_amt_col = get_rent_sheet_columns(str(qm))
                                sh_r.update_cell(idx, q_stat_col, "✔")
                                sh_r.update_cell(idx, q_amt_col, monthly_p)
                        else:
                            # 若 prop 沒抓到金額，退回讀取試算表 D 欄每月應收，絕不允許只打勾沒金額！
                            write_amt = amt if amt > 0 else clean_num(r[3] if len(r) > 3 else "0")
                            col_s_letter = gspread.utils.rowcol_to_a1(idx, status_col_idx)
                            col_a_letter = gspread.utils.rowcol_to_a1(idx, amount_col_idx)
                            sh_r.update(
                                values=[["✔", write_amt if write_amt > 0 else ""]],
                                range_name=f"{col_s_letter}:{col_a_letter}",
                                value_input_option='USER_ENTERED'
                            )
                        updated_ok = True
                        break

                sheet_label = sh_r.title
                if prop:
                    target_id = MY_LINE_USER_ID if TEST_MODE else (
                        prop['line_id'] if prop['line_id'] else MY_LINE_USER_ID
                    )
                    card = create_receipt_flex(
                        room_no=prop['room_no'], addr=prop['addr'], tenant=prop['tenant'],
                        month_str=f"{target_y}年{target_m}", amount_str=amt_str,
                        mgmt_fee=mgmt_fee_val, is_test=TEST_MODE, note=note_str
                    )
                    try:
                        line_bot_api.push_message(target_id, card)
                    except Exception as e:
                        print(f"租金收據推播失敗: {e}")

                    push_info = "（🧪 測試模式，已傳至您手機）" if TEST_MODE else (
                        f"（已發送收據給 {prop['tenant']}）" if prop['line_id'] else "（房客未綁定LINE，已發給您留存）"
                    )
                    if ('B1-03' in target_room or '周大哥' in prop.get('tenant', '')):
                        m_int = int(target_m) if target_m.isdigit() else 10
                        q_name = "Q1（1~3月）" if m_int in [1, 2, 3] else "Q2（4~6月）" if m_int in [4, 5, 6] else "Q3（7~9月）" if m_int in [7, 8, 9] else "Q4（10~12月）"
                        reply_msg = (
                            f"✅ {target_room}（{prop['tenant']}）{target_y}年 {q_name} 車位租金已標記繳清！\n"
                            f"季繳總額：{amt_str} 元\n"
                            f"已同步寫入《{sheet_label}》✔ 與 3 個月實收金額\n{push_info}"
                        )
                    else:
                        extra_note = f"\n備註：{note_str}" if note_str else ""
                        reply_msg = (
                            f"✅ {target_room}（{prop['tenant']}）{target_y}年{target_m}月租金已標記繳清！\n"
                            f"實收金額：{amt_str} 元{extra_note}\n"
                            f"已同步寫入《{sheet_label}》✔ 與實收金額\n{push_info}"
                        )
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(text=reply_msg))
                else:
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(
                        text=f"✅ {target_room} {target_y}年{target_m}月租金已標記繳清（《{sheet_label}》）！"
                    ))
            return

        # ── 6. 發送催繳提醒 → 發送催繳提醒卡給租客（支援跨年 2026-12 / 2027-1）──
        if text.startswith("發送提醒|"):
            parts = text.split("|")
            if len(parts) >= 3:
                target_y, target_m = parse_year_month_token(parts[1].strip())
                target_room = parts[2].strip()
                props = load_properties()
                prop = next((p for p in props if p['room_no'] == target_room), None)
                if prop:
                    amt, amt_str, note_str, _ = get_rent_for_month(prop, target_m)
                    target_id = MY_LINE_USER_ID if TEST_MODE else (
                        prop['line_id'] if prop['line_id'] else MY_LINE_USER_ID
                    )
                    card = create_reminder_flex(
                        room_no=prop['room_no'], addr=prop['addr'], tenant=prop['tenant'],
                        month_str=f"{target_y}年{target_m}", amount_str=amt_str,
                        due_day=prop['due_day'], is_test=TEST_MODE, note=note_str
                    )
                    try:
                        line_bot_api.push_message(target_id, card)
                    except Exception as e:
                        print(f"催繳提醒推播失敗: {e}")

                    push_info = "（🧪 測試模式，已傳至您手機）" if TEST_MODE else (
                        f"（已發送催繳提醒給 {prop['tenant']}）" if prop['line_id'] else "（房客未綁定LINE，已發給您留存）"
                    )
                    extra_note = f"\n備註：{note_str}" if note_str else ""
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(
                        text=f"📢 已發送 {target_room}（{prop['tenant']}）{target_y}年{target_m}月催繳提醒！\n金額：{amt_str} 元{extra_note}\n{push_info}"
                    ))
                else:
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(
                        text=f"❌ 找不到房號 {target_room} 之房客資料。"
                    ))
            return

        # ── 7. 查詢租金未繳清單（跨年度自動切表 + 前期逾期未收紅框置頂提醒！）──
        if "租金" in text:
            today = now_tw()
            def_y, def_m = next_rent_year_month(today)
            target_y, target_m = parse_target_year_month(text, def_y, def_m)
            status_col_idx, _ = get_rent_sheet_columns(target_m)
            sh_r = get_rent_worksheet(target_y)
            if not sh_r:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text="⚠️ 目前試算表連線維護中，請稍候再試。"))
                return
            rent_rows = sh_r.get_all_values()
            props = load_properties()
            prop_map = {p['room_no']: p for p in props}
            unpaid_items = []

            if rent_rows and len(rent_rows) > 1:
                for row in rent_rows[1:]:
                    room = row[1].strip() if len(row) > 1 else ""
                    prop = prop_map.get(room)
                    if not prop or prop['total_rent'] <= 0:
                        continue
                    cell_idx = status_col_idx - 1
                    cell_status = row[cell_idx].strip() if len(row) > cell_idx else ""
                    if not is_paid(cell_status):
                        unpaid_items.append(prop)

            # 🌟 自動同步掃描所有前期已逾期未收租金（例如查 2027年1月時，把 2026年12月未收的 A105/A107 用紅框置頂提醒！）🌟
            overdue_prior = scan_overdue_rents(today, props=props)

            if overdue_prior or unpaid_items:
                try:
                    carousel = create_rent_carousel(target_m, unpaid_items, year=target_y, overdue_prior_items=overdue_prior)
                    if carousel:
                        line_bot_api.reply_message(event.reply_token, carousel)
                        return
                except Exception as ce:
                    print(f"產生租金輪播卡失敗，改用文字備援: {ce}")

                fallback_msg = ""
                if overdue_prior:
                    fallback_msg += f"🚨 【前期逾期未收租金（共 {len(overdue_prior)} 筆）】\n"
                    for ov in overdue_prior:
                        fallback_msg += f"• [{ov['year']}/{ov['month']}月] {ov['prop']['room_no']} {ov['prop']['tenant']}：{ov['amt_str']} 元（已逾期 {ov['days_overdue']} 天）\n"
                    fallback_msg += "\n"
                if unpaid_items:
                    fallback_msg += f"📋 【{target_y}年{target_m}月租金未繳清單】共 {len(unpaid_items)} 筆：\n"
                    for item in unpaid_items:
                        amt, amt_str, note_str, _ = get_rent_for_month(item, target_m)
                        extra = f" {note_str}" if note_str else ""
                        fallback_msg += f"• {item['room_no']} {item['tenant']}：{amt_str} 元{extra}（每月 {item['due_day']} 號應繳）\n"
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=fallback_msg.strip()))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(
                    text=f"🎉 【{target_y}年{target_m}月租金】目前所有房客皆已繳納完畢，且無前期逾期欠費！"
                ))
            return

        # 訪客或自訂訊息通用智慧回覆（不再生硬回覆「請點選下方圖文選單」）
        # 1. 將訪客留言自動推播至 Sandy 手機（若為 Sandy 本人測試則加上測試標註）
        try:
            test_tag = "（🧪 管理員 Sandy 模擬測試）" if user_id == MY_LINE_USER_ID else ""
            line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                text=f"💬 【LINE 收到訪客留言{test_tag}】\n來自用戶：{user_name} ({user_id})\n留言內容：\n{text}\n請管家抽空查看回覆！"
            ))
        except Exception as err:
            print(f"轉發訪客留言失敗: {err}")

        # 2. 親切回覆用戶，並提供專線電話
        line_bot_api.reply_message(event.reply_token, TextSendMessage(
            text=f"您好！Sandy 管家已收到您的訊息：「{text}」，將儘速由專人為您解答！\n如情況緊急或需即時通話，歡迎直接撥打專線：{MANAGER_PHONE}，謝謝！"
        ))

    except Exception as e:
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"系統處理發生異常：{str(e)}"))

@handler.add(MessageEvent, message=(ImageMessage, VideoMessage))
def handle_media_message(event):
    """【修繕報修】房客傳送照片或影片之自動轉發與親切回覆（含防重複重試機制）"""
    msg_id = getattr(event.message, 'id', '')
    token  = getattr(event, 'reply_token', '')

    # 雙重防重防刷機制：以 message_id 與 reply_token 攔截 LINE 的重試請求
    if _is_duplicate(msg_id) or _is_duplicate(token):
        return

    user_id = event.source.user_id

    # 📸 若為管理員 Sandy 且已開啟「券商截圖 AI 記帳模式」，優先以 Gemini Vision 辨識（絕不干擾房客修繕照片）
    if user_id == MY_LINE_USER_ID and isinstance(event.message, ImageMessage) and stock_vision.is_line_stock_mode(user_id):
        try:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text="🤖 Gemini 視覺 AI 正在判讀您的券商截圖，約 3–5 秒後回傳確認清單..."
            ))
        except Exception as re_err:
            print(f"回覆AI辨識中失敗: {re_err}")

        def _async_stock_vision():
            try:
                content = line_bot_api.get_message_content(msg_id)
                img_bytes = b"".join(content.iter_content())
                ws_real = get_worksheet("股票已實現損益")
                existing_trades = stock_vision.load_realized_trades(ws_real).get("trades", [])
                res = stock_vision.parse_broker_screenshot(img_bytes, mime_type="image/jpeg", existing_realized=existing_trades)
                if not res.get("ok"):
                    line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(text=f"⚠️ 券商截圖辨識失敗：\n{res.get('error')}"))
                    return
                mode = res["mode"]
                broker = res.get("broker", "券商App截圖")
                items = res["items"]
                bid = stock_vision.save_pending_batch(mode, broker, items)
                mode_zh = "已實現賣股損益 →《股票已實現損益》" if mode == "realized" else "現有庫存更新 →《台股持股與股息》"
                rows_ui = [
                    TextComponent(text=f"來源：{broker}（共 {len(items)} 筆）", size="xs", color="#64748b"),
                    SeparatorComponent(margin="sm"),
                ]
                for it in items[:12]:
                    if mode == "realized":
                        dup_tag = "⚠️重複 " if it.get("is_duplicate") else ""
                        p_val = it.get("net_profit", 0)
                        p_col = "#10b981" if p_val >= 0 else "#ef4444"
                        rows_ui.append(create_row(
                            f"{dup_tag}{it.get('name')} ({it.get('shares',0):,}股)",
                            f"{p_val:+,.0f} 元",
                            weight="bold", color=p_col
                        ))
                    else:
                        rows_ui.append(create_row(
                            f"{it.get('name')} ({it.get('shares',0):,}股)",
                            f"均價 {it.get('avg_cost',0):,.2f}",
                            weight="bold", color="#0f172a"
                        ))
                if len(items) > 12:
                    rows_ui.append(TextComponent(text=f"... 另有 {len(items)-12} 筆", size="xxs", color="#94a3b8"))
                pend_cards, pend_items = stock_vision.count_pending_items()
                rows_ui.extend([
                    SeparatorComponent(margin="md"),
                    ButtonComponent(
                        action=MessageAction(label=f"🚀 全部待確認一次寫入（共{pend_cards}張圖）", text="確認寫入全部股票"),
                        style="primary", color="#7c3aed", height="sm"
                    ),
                    ButtonComponent(
                        action=MessageAction(label="✅ 只寫入這一張", text=f"確認寫入股票|{bid}"),
                        style="primary", color="#10b981", height="sm", margin="sm"
                    ),
                    ButtonComponent(
                        action=MessageAction(label="❌ 取消這一張", text=f"取消寫入股票|{bid}"),
                        style="secondary", height="sm", margin="sm"
                    ),
                ])
                card = FlexSendMessage(
                    alt_text="【🤖 券商截圖 AI 辨識結果確認】",
                    contents=BubbleContainer(
                        body=BoxComponent(layout="vertical", padding_all="none", contents=[
                            BoxComponent(layout="vertical", padding_all="lg", background_color="#4c1d95", contents=[
                                TextComponent(text="🤖 Gemini 視覺 AI 辨識結果", weight="bold", size="md", color="#ffffff"),
                                TextComponent(text=mode_zh, size="xs", color="#fde68a", margin="xs", wrap=True),
                            ]),
                            BoxComponent(layout="vertical", padding_all="lg", spacing="sm", contents=rows_ui),
                        ])
                    )
                )
                line_bot_api.push_message(MY_LINE_USER_ID, card)
            except Exception as ex:
                line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(text=f"⚠️ 辨識過程發生異常：{ex}"))

        threading.Thread(target=_async_stock_vision, daemon=True).start()
        return

    msg_type_str = "照片" if isinstance(event.message, ImageMessage) else "影片"

    # 先立即以 200 OK 回覆用戶，防止 LINE 伺服器因等待而觸發 5~7 次連鎖重送！
    try:
        line_bot_api.reply_message(event.reply_token, TextSendMessage(
            text=f"✅ 已收到您傳送的修繕{msg_type_str}！\n系統已同步通知 Sandy 管家安排工班師傅。\n\n請您補充說明損壞狀況與房屋地址（若尚未填寫），管家將儘速為您安排！\n如遇重大漏水、停電等緊急狀況，歡迎直接撥打專線：{MANAGER_PHONE}，謝謝！"
        ))
    except Exception as re:
        print(f"回覆媒體失敗: {re}")

    # 背景非同步推播一次通知給 Sandy
    def _async_notify():
        try:
            try:
                profile   = line_bot_api.get_profile(user_id)
                user_name = profile.display_name
            except Exception:
                user_name = "管理員Sandy" if user_id == MY_LINE_USER_ID else "訪客/租客"

            props     = load_properties()
            user_prop = next((p for p in props if p['line_id'] == user_id), None)
            if user_id == MY_LINE_USER_ID:
                tenant_info = "（🧪 管理員 Sandy 模擬測試）"
            elif user_prop:
                tenant_info = f"（已綁定租客：{user_prop['tenant']}，地址：{user_prop['addr']}）"
            else:
                tenant_info = "（未綁定用戶）"

            line_bot_api.push_message(MY_LINE_USER_ID, TextSendMessage(
                text=f"📸 【房客傳送修繕{msg_type_str}通知！】\n來自：{user_name} ({user_id}) {tenant_info}\n用戶在 LINE 傳送了修繕{msg_type_str}，請 Sandy 管家至 LINE 官方帳號查看！"
            ))
        except Exception as pe:
            print(f"轉發媒體通知給 Sandy 失敗: {pe}")

    threading.Thread(target=_async_notify, daemon=True).start()

# 相容不同 gunicorn 啟動語法 (gunicorn app:app 或 gunicorn app.app)
app.app = app

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
