"""
迎力(盈利)小宇宙 — 一家三口（Sandy・迎昕・力宇）專屬理財與養家透明系統
掛載為 Flask Blueprint (url_prefix="/family")，服務 LINE 官方帳號 @077zggzv
"""

import os
import re
import json
import time
import uuid
import hashlib
import base64
import logging
import tempfile
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, abort, render_template_string, jsonify, send_file
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import (
    MessageEvent, TextMessage, ImageMessage, AudioMessage, TextSendMessage,
    FlexSendMessage, FollowEvent
)
import gspread
import stock_vision

from .templates import (
    VAULT_HTML, CALCULATOR_HTML, LEARNING_HTML,
    HOME_LEDGER_HTML, CHARTER_HTML, MOM_SECRET_HTML, SIGN_CONTRACT_HTML, GOALS_HTML
)
from . import goals_calendar as gc_mod

TW_TZ = timezone(timedelta(hours=8))
logger = logging.getLogger("family_home")

family_bp = Blueprint("family_home", __name__)

# ==================== 媽媽專屬子女券商截圖 AI 狀態（跨 Worker 共用檔）====================
_CHILD_SV_FILE = os.path.join(tempfile.gettempdir(), "family_child_stock_vision_state.json")


def _child_sv_load():
    try:
        if os.path.exists(_CHILD_SV_FILE):
            with open(_CHILD_SV_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    d.setdefault("mode", {})
                    d.setdefault("batches", {})
                    return d
    except Exception:
        pass
    return {"mode": {}, "batches": {}}


def _child_sv_save(d):
    try:
        tmp = f"{_CHILD_SV_FILE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, _CHILD_SV_FILE)
    except Exception as e:
        logger.warning(f"[Family] Save child sv state failed: {e}")


def _set_child_stock_mode(uid, member, ttl_sec=600):
    st = _child_sv_load()
    st["mode"][uid] = {"member": member, "until": time.time() + ttl_sec}
    _child_sv_save(st)


def _clear_child_stock_mode(uid):
    st = _child_sv_load()
    st["mode"].pop(uid, None)
    _child_sv_save(st)


def _get_child_stock_mode(uid):
    st = _child_sv_load()
    info = st["mode"].get(uid)
    if info and info.get("until", 0) > time.time():
        return info.get("member")
    if uid in st["mode"]:
        st["mode"].pop(uid, None)
        _child_sv_save(st)
    return None


def _save_child_batch(member, mode, broker, items):
    st = _child_sv_load()
    now = time.time()
    st["batches"] = {k: v for k, v in st["batches"].items() if now - v.get("ts", 0) <= 1800}
    bid = uuid.uuid4().hex[:8]
    st["batches"][bid] = {"ts": now, "member": member, "mode": mode, "broker": broker, "items": items}
    _child_sv_save(st)
    return bid, len(st["batches"])


def _pop_child_batch(bid):
    st = _child_sv_load()
    b = st["batches"].pop(bid, None)
    if b is not None:
        _child_sv_save(st)
    return b


def _pop_all_child_batches():
    st = _child_sv_load()
    now = time.time()
    valid = [v for v in st["batches"].values() if now - v.get("ts", 0) <= 1800]
    st["batches"] = {}
    _child_sv_save(st)
    return valid


def _commit_child_holdings(member, items):
    ws = get_ws("小宇宙_子女金庫與持股")
    if not ws:
        return {"ok": False, "error": "找不到小宇宙_子女金庫與持股分頁"}
    rows = ws.get_all_values()
    code_to_row = {}
    name_to_row = {}
    for idx, r in enumerate(rows[1:], start=2):
        if len(r) < 4 or r[0].strip() != member:
            continue
        tk = stock_vision.normalize_code(r[2].replace("TPE:", "").replace("TWO:", ""))
        nm = r[3].strip()
        if tk and tk != "CASH":
            code_to_row[tk] = idx
        if nm:
            name_to_row[nm] = idx

    updated, added = 0, 0
    updates = []
    next_row = len(rows) + 1
    for it in items:
        code = stock_vision.normalize_code(it.get("code", ""))
        name = str(it.get("name", "")).strip() or code
        shares = int(round(stock_vision.clean_num(it.get("shares", 0))))
        avg_cost = stock_vision.clean_num(it.get("avg_cost", 0))
        cur_p = stock_vision.clean_num(it.get("current_price", 0))
        total_cost = int(round(shares * avg_cost)) if avg_cost > 0 else 0
        if not name or shares <= 0:
            continue
        target_row = code_to_row.get(code) if code else None
        if not target_row:
            for ex_nm, ex_r in name_to_row.items():
                if name in ex_nm or ex_nm in name:
                    target_row = ex_r
                    break
        q = stock_vision.fetch_tw_quote_and_div(code, name, ttl_sec=60)
        live_p = q.get("price") if q.get("ok") else None
        gf_sym = q.get("gf_sym") if q.get("ok") else (f"TPE:{code}" if code and not code.endswith("B") else None)
        std_ticker = gf_sym if gf_sym else (f"TWO:{code}" if code and code.endswith("B") else (code or name))
        fallback_p = live_p or cur_p or avg_cost or 0
        price_cell = f'=IFERROR(GOOGLEFINANCE("{gf_sym}","price"),{fallback_p})' if gf_sym else fallback_p
        if target_row:
            updates.append({"range": f"C{target_row}", "values": [[std_ticker]]})
            updates.append({"range": f"E{target_row}:F{target_row}", "values": [[shares, total_cost if total_cost > 0 else ""]]})
            if fallback_p > 0:
                updates.append({"range": f"G{target_row}:H{target_row}", "values": [[price_cell, f"=ROUND(E{target_row}*G{target_row},0)"]]})
            updates.append({"range": f"J{target_row}", "values": [[f"媽媽已於 {tw_today()} 以AI截圖更新實際持股"]]})
            updated += 1
        else:
            r = next_row
            next_row += 1
            cat = "紅包ETF持股" if (it.get("asset_type") == "ETF" or code.startswith("00")) else "紅包股票持股"
            updates.append({
                "range": f"A{r}:K{r}",
                "values": [[
                    member, cat, std_ticker, name, shares, total_cost,
                    price_cell, f"=ROUND(E{r}*G{r},0)", 0, f"媽媽於 {tw_today()} 以AI截圖新增", tw_today()
                ]]
            })
            added += 1
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    return {"ok": True, "updated": updated, "added": added}


def _commit_child_realized(member, items, broker="AI截圖"):
    ws = get_ws("小宇宙_子女已實現與配息紀錄")
    if not ws:
        return {"ok": False, "error": "找不到小宇宙_子女已實現與配息紀錄分頁"}
    rows = ws.get_all_values()
    existing_sigs = set()
    next_row = 2
    for idx in range(1, len(rows)):
        r = rows[idx]
        if len(r) >= 8 and r[1].strip():
            next_row = idx + 2
            if r[1].strip() == member:
                existing_sigs.add((
                    r[0].strip(),
                    stock_vision.normalize_code(r[3]) or r[4].strip(),
                    int(round(stock_vision.clean_num(r[5], 0))),
                    int(round(stock_vision.clean_num(r[7], 0) / 10.0)),
                ))
    updates = []
    added, skipped = 0, 0
    total_profit = 0
    names = []
    for it in items:
        dt = str(it.get("date", tw_today())).strip() or tw_today()
        code = stock_vision.normalize_code(it.get("code", ""))
        name = str(it.get("name", "")).strip() or code
        shares = int(round(stock_vision.clean_num(it.get("shares", 0))))
        cost = int(round(stock_vision.clean_num(it.get("buy_cost", 0))))
        net_p = int(round(stock_vision.clean_num(it.get("net_profit", 0))))
        if not name:
            continue
        sig = (dt, code or name, shares, int(round(net_p / 10.0)))
        if sig in existing_sigs:
            skipped += 1
            continue
        existing_sigs.add(sig)
        r = next_row + added
        note = str(it.get("note", "")).strip() or f"媽媽代管操作（{broker}）"
        updates.append({
            "range": f"A{r}:J{r}",
            "values": [[
                dt, member, "賣股已實現", f"'{code}" if code else "", name,
                shares, cost, net_p,
                f'=IF(OR(G{r}="",G{r}=0,H{r}=""),"",H{r}/G{r})',
                note
            ]]
        })
        added += 1
        total_profit += net_p
        names.append(f"{name}({net_p:+,})")
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    return {"ok": True, "added": added, "skipped": skipped, "total_profit": total_profit, "names": names}


def _commit_child_dividends(member, items, broker="AI截圖"):
    ws = get_ws("小宇宙_子女已實現與配息紀錄")
    if not ws:
        return {"ok": False, "error": "找不到小宇宙_子女已實現與配息紀錄分頁"}
    rows = ws.get_all_values()
    existing_sigs = set()
    next_row = 2
    for idx in range(1, len(rows)):
        r = rows[idx]
        if len(r) >= 8 and r[1].strip():
            next_row = idx + 2
            if r[1].strip() == member and ("配息" in r[2] or "股息" in r[2]):
                existing_sigs.add((
                    r[0].strip(),
                    stock_vision.normalize_code(r[3]) or r[4].strip(),
                    int(round(stock_vision.clean_num(r[7], 0) / 5.0)),
                ))
    updates = []
    added, skipped = 0, 0
    total_div = 0
    names = []
    for it in items:
        dt = str(it.get("date", tw_today())).strip() or tw_today()
        code = stock_vision.normalize_code(it.get("code", ""))
        name = str(it.get("name", "")).strip() or code
        shares = int(round(stock_vision.clean_num(it.get("shares", 0))))
        net_div = int(round(stock_vision.clean_num(it.get("net_dividend", it.get("amount", 0)))))
        if not name or net_div <= 0:
            continue
        sig = (dt, code or name, int(round(net_div / 5.0)))
        if sig in existing_sigs:
            skipped += 1
            continue
        existing_sigs.add(sig)
        r = next_row + added
        note = str(it.get("note", "")).strip() or f"現金股利入帳（{broker}）"
        updates.append({
            "range": f"A{r}:J{r}",
            "values": [[
                dt, member, "ETF配息", f"'{code}" if code else "", name,
                shares, 0, net_div, "", note
            ]]
        })
        added += 1
        total_div += net_div
        names.append(f"{name}(+{net_div:,})")
    if updates:
        ws.batch_update(updates, value_input_option="USER_ENTERED")
    return {"ok": True, "added": added, "skipped": skipped, "total_dividend": total_div, "names": names}


_LAST_SHEET_SYNC_TS = 0.0
_SYNC_LOCK = threading.Lock()


def _run_full_stock_and_div_sync():
    ws_h = get_ws("小宇宙_子女金庫與持股")
    ws_p = get_ws("小宇宙_子女已實現與配息紀錄")
    p_res = stock_vision.sync_child_holdings_live_prices(ws_h)
    d_res = stock_vision.auto_accrue_child_dividends(ws_h, ws_p)
    if isinstance(p_res, dict) and isinstance(d_res, dict):
        p_res["auto_div_added"] = d_res.get("added_count", 0)
        p_res["auto_div_total"] = d_res.get("added_total", 0)
    return p_res


def _maybe_auto_sync_sheet_prices(force=False):
    """背景或手動同步《小宇宙_子女金庫與持股》即時現價＋公開除息日曆自動入帳"""
    global _LAST_SHEET_SYNC_TS
    now = time.time()
    if not force and (now - _LAST_SHEET_SYNC_TS) < 900:
        return None
    with _SYNC_LOCK:
        if not force and (time.time() - _LAST_SHEET_SYNC_TS) < 900:
            return None
        _LAST_SHEET_SYNC_TS = time.time()
    if force:
        return _run_full_stock_and_div_sync()

    def _bg():
        try:
            _run_full_stock_and_div_sync()
        except Exception as e:
            logger.warning(f"[Family] Auto price & div sync error: {e}")

    threading.Thread(target=_bg, daemon=True).start()
    return None

# ==================== 環境設定 ====================
FAMILY_LINE_ACCESS_TOKEN = os.environ.get(
    "FAMILY_LINE_CHANNEL_ACCESS_TOKEN",
    "mvPNDntah+ry3krkhP0XYN/Ex3952Fqo6H454nwYTwGPlyOPUcx8dhW/708V3nalXVLLWi8Sqt/zfiXZ/WkaBNftApzEbiN1n8XOTZoMvMKGTyYLtoG674w+dukYmjU52n/7Pe+FTmNc77Xymlx5FwdB04t89/1O/w1cDnyilFU="
)
FAMILY_LINE_SECRET = os.environ.get(
    "FAMILY_LINE_CHANNEL_SECRET",
    "f55dd65b985ddbf08b49e186c852807c"
)
FAMILY_SHEET_ID = os.environ.get(
    "FAMILY_SHEET_ID",
    "1s49ElQXNZxvUcBqWwY8QU_WB5P9pii8j35ts3TCs_gQ"
)
ADMIN_KEY = os.environ.get("FAMILY_ADMIN_KEY", "sandy_mom_0225")
MOM_PASSCODE = os.environ.get("FAMILY_MOM_PASSCODE", "0225")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

BASE_URL = os.environ.get("RENDER_EXTERNAL_URL", "https://sandy-line-bot.onrender.com").rstrip("/")
if not BASE_URL.startswith("https://"):
    BASE_URL = "https://" + BASE_URL.split("://")[-1]

line_bot_api = LineBotApi(FAMILY_LINE_ACCESS_TOKEN)
handler = WebhookHandler(FAMILY_LINE_SECRET)

# Webhook 去重
_seen_tokens = set()
_seen_lock = threading.Lock()


def _is_dup(token):
    if not token:
        return False
    with _seen_lock:
        if token in _seen_tokens:
            return True
        _seen_tokens.add(token)
        if len(_seen_tokens) > 500:
            _seen_tokens.clear()
        return False


def tw_now():
    return datetime.now(TW_TZ)


def tw_today():
    return tw_now().strftime("%Y-%m-%d")


def tw_month():
    return tw_now().strftime("%Y-%m")


def tw_now_str():
    return tw_now().strftime("%Y-%m-%d %H:%M")


def parse_num(v, default=0.0):
    if v is None:
        return default
    s = str(v).replace(",", "").replace("$", "").replace("NT", "").replace("%", "").strip()
    if not s or s.startswith("#"):
        return default
    try:
        return float(s)
    except Exception:
        return default


def parse_int(v, default=0):
    return int(round(parse_num(v, default)))


# ==================== Google Sheets 連線 ====================
_gc = None
_sh = None


def get_sheet():
    global _gc, _sh
    if _sh:
        return _sh
    try:
        if not _gc:
            env_creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS_JSON")
            if env_creds:
                from google.oauth2.service_account import Credentials
                creds = Credentials.from_service_account_info(
                    json.loads(env_creds),
                    scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
                )
                _gc = gspread.authorize(creds)
            else:
                root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                cred_path = os.path.join(root_dir, "credentials.json")
                _gc = gspread.service_account(filename=cred_path)
        _sh = _gc.open_by_key(FAMILY_SHEET_ID)
        return _sh
    except Exception as e:
        logger.error(f"[Family] Sheet connect error: {e}")
        return None


def get_ws(title):
    sh = get_sheet()
    if not sh:
        return None
    try:
        return sh.worksheet(title)
    except Exception as e:
        logger.error(f"[Family] Missing worksheet {title}: {e}")
        return None


# ==================== 資料讀取層 ====================
def load_config():
    cfg = {
        "brand": "迎力(盈利)小宇宙",
        "red_envelope": 350000,
        "yingxin_principal": 350000,
        "liyu_principal": 350000,
        "edu_quota": 868000,
        "dca_monthly": 18000,
        "dca_total": 48,
        "dca_done": 0,
        "liyu_home": 0,
        "yingxin_home": 0,
        "full_big": 0,
        "full_small": 0,
        "bank_name": "",
        "bank_code": "",
        "bank_account": "",
        "mortgage": 58900,
        "mgmt_fee": 7307,
        "reward_high": 30000,
        "reward_mid": 15000,
        "reward_low": 5000,
        "unlock_rule": "滿30歲，或買房頭期款／成家／進修創業經媽媽同意",
        "cagr": 7,
        "mirror_start": "2027-01-01",
    }
    ws = get_ws("小宇宙_成員與設定")
    if not ws:
        return cfg
    mapping = {
        "品牌名稱": ("brand", str),
        "每人紅包起跑本金": ("red_envelope", parse_int),
        "迎昕目前實放本金": ("yingxin_principal", parse_int),
        "力宇目前實放本金": ("liyu_principal", parse_int),
        "每人成年起跑額度": ("edu_quota", parse_int),
        "力宇起跑定期定額月金額": ("dca_monthly", parse_int),
        "力宇起跑總期數": ("dca_total", parse_int),
        "力宇起跑已完成期數": ("dca_done", parse_int),
        "力宇目前月家用": ("liyu_home", parse_int),
        "迎昕目前月家用": ("yingxin_home", parse_int),
        "全住大房月家用": ("full_big", parse_int),
        "全住小房月家用": ("full_small", parse_int),
        "汐止每月固定房貸": ("mortgage", parse_int),
        "汐止每月管理費": ("mgmt_fee", parse_int),
        "獎勵_大學畢業或高階證照": ("reward_high", parse_int),
        "獎勵_中階證照或語檢": ("reward_mid", parse_int),
        "獎勵_技能進修或初階證照": ("reward_low", parse_int),
        "帳戶解鎖條件": ("unlock_rule", str),
        "預計複利年化報酬率": ("cagr", parse_int),
        "媽媽收款銀行": ("bank_name", str),
        "媽媽收款銀行代號": ("bank_code", str),
        "媽媽收款帳號": ("bank_account", str),
        "家庭帳本同步起始日": ("mirror_start", str),
    }
    try:
        rows = ws.get_all_values()
        for r in rows[1:]:
            if len(r) >= 2 and r[0].strip() in mapping:
                k, fn = mapping[r[0].strip()]
                if r[1].strip():
                    cfg[k] = fn(r[1].strip())
    except Exception as e:
        logger.error(f"[Family] load_config error: {e}")
    return cfg


def get_member_principal(cfg, member):
    if member == "迎昕":
        return parse_int(cfg.get("yingxin_principal", 295439), 295439)
    return parse_int(cfg.get("liyu_principal", 320046), 320046) + parse_int(cfg.get("dca_done", 0), 0) * parse_int(cfg.get("dca_monthly", 18000), 18000)


def load_bindings():
    """回傳 {user_id: role}"""
    res = {}
    ws = get_ws("小宇宙_成員LINE綁定")
    if not ws:
        return res
    try:
        for r in ws.get_all_values()[1:]:
            if len(r) >= 2 and r[0].strip():
                res[r[0].strip()] = r[1].strip()
    except Exception as e:
        logger.error(f"[Family] load_bindings error: {e}")
    return res


def save_binding(user_id, role, display_name=""):
    ws = get_ws("小宇宙_成員LINE綁定")
    if not ws:
        return False
    try:
        rows = ws.get_all_values()
        for idx, r in enumerate(rows[1:], start=2):
            if r and r[0].strip() == user_id:
                ws.update(values=[[user_id, role, display_name or role, tw_now_str()]], range_name=f"A{idx}:D{idx}")
                return True
        ws.append_row([user_id, role, display_name or role, tw_now_str()], value_input_option="USER_ENTERED")
        return True
    except Exception as e:
        logger.error(f"[Family] save_binding error: {e}")
        return False


def get_mom_user_ids():
    bindings = load_bindings()
    return [uid for uid, role in bindings.items() if role == "Sandy"]


def get_member_user_ids(member_name):
    bindings = load_bindings()
    return [uid for uid, role in bindings.items() if role == member_name]


def load_holdings(member_filter=None):
    _maybe_auto_sync_sheet_prices(force=False)
    ws = get_ws("小宇宙_子女金庫與持股")
    items = []
    if not ws:
        return items
    try:
        rows = ws.get_all_values()
        for idx, r in enumerate(rows[1:], start=2):
            if len(r) < 6 or not r[0].strip():
                continue
            r = r + [""] * (10 - len(r))
            m = r[0].strip()
            if member_filter and m != member_filter:
                continue
            ticker = r[2].strip()
            name = r[3].strip()
            shares = parse_num(r[4], 0)
            cost = parse_int(r[5], 0)
            sheet_price = parse_num(r[6], 1 if ticker == "CASH" else 0)
            div = parse_int(r[8], 0)

            annual_div_per_share = 0.0
            div_freq = ""
            if ticker != "CASH" and "現金" not in name:
                q = stock_vision.fetch_tw_quote_and_div(ticker, name, ttl_sec=600)
                price = q["price"] if (q.get("ok") and q.get("price")) else sheet_price
                annual_div_per_share = float(q.get("annual_div", 0.0) or 0.0)
                div_freq = q.get("div_freq", "")
                val = int(round(shares * price)) if shares > 0 else parse_int(r[7], 0)
            else:
                price = 1
                val = parse_int(r[7], int(round(shares)))

            unrealized = (val - cost) if ticker != "CASH" else 0
            unrealized_pct = round((unrealized / cost) * 100, 1) if (ticker != "CASH" and cost > 0) else 0.0
            est_annual_div = stock_vision.calc_after_tax_annual_div(shares, annual_div_per_share, div_freq) if ticker != "CASH" else 0

            items.append({
                "row": idx,
                "member": m,
                "category": r[1].strip(),
                "ticker": ticker,
                "name": name,
                "shares": int(shares) if float(shares).is_integer() else round(shares, 2),
                "cost": cost,
                "price": round(price, 2),
                "value": val,
                "unrealized": unrealized,
                "unrealized_pct": unrealized_pct,
                "div": div,
                "annual_div_per_share": round(annual_div_per_share, 3),
                "div_freq": div_freq,
                "est_annual_div": est_annual_div,
                "note": r[9].strip(),
                "start_date": r[10].strip() if len(r) > 10 else "",
            })
    except Exception as e:
        logger.error(f"[Family] load_holdings error: {e}")
    return items


def load_child_profits(member_filter=None):
    """讀取《小宇宙_子女已實現與配息紀錄》：媽媽代管已實現賣股戰績＋ETF 配息紀錄"""
    ws = get_ws("小宇宙_子女已實現與配息紀錄")
    realized_list = []
    dividend_list = []
    realized_profit = 0
    realized_cost = 0
    etf_dividend = 0
    if ws:
        try:
            for r in ws.get_all_values()[1:]:
                if len(r) < 8 or not r[1].strip():
                    continue
                r = r + [""] * (10 - len(r))
                m = r[1].strip()
                if member_filter and m != member_filter:
                    continue
                rec_type = r[2].strip()
                code = r[3].strip()
                name = r[4].strip() or code
                shares = parse_int(r[5], 0)
                cost = parse_int(r[6], 0)
                amt = parse_int(r[7], 0)
                roi_val = round((amt / cost) * 100, 1) if cost > 0 else 0.0
                item = {
                    "date": r[0].strip(),
                    "member": m,
                    "type": rec_type,
                    "code": code,
                    "name": name,
                    "shares": shares,
                    "cost": cost,
                    "amount": amt,
                    "roi_pct": roi_val,
                    "note": r[9].strip(),
                }
                if "配息" in rec_type or "股息" in rec_type:
                    etf_dividend += amt
                    dividend_list.append(item)
                else:
                    realized_profit += amt
                    realized_cost += cost
                    realized_list.append(item)
        except Exception as e:
            logger.error(f"[Family] load_child_profits error: {e}")
    realized_list.sort(key=lambda x: x["date"], reverse=True)
    dividend_list.sort(key=lambda x: x["date"], reverse=True)
    div_grouped = {}
    for dv in dividend_list:
        k = stock_vision.normalize_code(dv["code"]) or dv["name"]
        if k not in div_grouped:
            div_grouped[k] = {"code": stock_vision.normalize_code(dv["code"]), "name": dv["name"], "count": 0, "total": 0}
        div_grouped[k]["count"] += 1
        div_grouped[k]["total"] += dv["amount"]
    div_by_stock = sorted(div_grouped.values(), key=lambda x: x["total"], reverse=True)
    realized_roi_pct = round((realized_profit / realized_cost) * 100, 1) if realized_cost > 0 else 0.0
    return {
        "realized_profit": realized_profit,
        "realized_cost": realized_cost,
        "realized_roi_pct": realized_roi_pct,
        "etf_dividend": etf_dividend,
        "realized_list": realized_list,
        "dividend_list": dividend_list,
        "div_by_stock": div_by_stock,
    }


def summarize_holdings(holdings, profits=None, base_principal=0):
    profits = profits or {}
    stock_val = sum(h["value"] for h in holdings if h["ticker"] != "CASH")
    cash_val = sum(h["value"] for h in holdings if h["ticker"] == "CASH")
    stock_cost = sum(h["cost"] for h in holdings if h["ticker"] != "CASH")
    total_val = stock_val + cash_val
    total_cost = stock_cost + cash_val
    unrealized_gain = stock_val - stock_cost
    unrealized_roi_pct = round((unrealized_gain / stock_cost) * 100, 1) if stock_cost > 0 else 0.0
    realized_profit = parse_int(profits.get("realized_profit", 0), 0)
    realized_cost = parse_int(profits.get("realized_cost", 0), 0)
    realized_roi_pct = float(profits.get("realized_roi_pct", 0.0) or 0.0)
    etf_div = parse_int(profits.get("etf_dividend", 0), 0)
    total_div = sum(h["div"] for h in holdings) + etf_div
    est_annual_div = sum(h.get("est_annual_div", 0) for h in holdings)
    est_yield_pct = round((est_annual_div / stock_cost) * 100, 2) if stock_cost > 0 else 0.0
    total_gain = unrealized_gain + realized_profit + total_div
    # 嚴格遵守帳戶資金守恆公式：媽媽實際投入本金 + 含息累積總獲利 == 目前帳上總資產
    net_principal = total_cost - realized_profit - total_div
    if net_principal <= 0:
        net_principal = base_principal if base_principal > 0 else total_cost
    roi_pct = round((total_gain / net_principal) * 100, 1) if net_principal > 0 else 0.0
    return {
        "stock_value": stock_val,
        "cash_value": cash_val,
        "stock_cost": stock_cost,
        "total_value": total_val,
        "total_cost": total_cost,
        "net_principal": net_principal,
        "unrealized_gain": unrealized_gain,
        "unrealized_roi_pct": unrealized_roi_pct,
        "realized_profit": realized_profit,
        "realized_cost": realized_cost,
        "realized_roi_pct": realized_roi_pct,
        "etf_dividend": etf_div,
        "total_div": total_div,
        "est_annual_div": est_annual_div,
        "est_yield_pct": est_yield_pct,
        "total_gain": total_gain,
        "roi_pct": roi_pct,
    }


def load_home_expenses(target_month=None):
    ws = get_ws("小宇宙_養家月度帳本")
    items = []
    months = set()
    cur_m = tw_month()
    months.add(cur_m)
    if not ws:
        return items, sorted(months, reverse=True)
    fixed_seen = set()
    try:
        for r in ws.get_all_values()[1:]:
            if len(r) < 5 or not r[0].strip():
                continue
            r = r + [""] * (11 - len(r))
            m = r[1].strip() or r[0].strip()[:7]
            months.add(m)
            if r[2].strip() in ("房屋貸款", "社區管理費"):
                fixed_seen.add((m, r[2].strip()))
            if target_month and m != target_month:
                continue
            items.append({
                "date": r[0].strip(),
                "month": m,
                "category": r[2].strip(),
                "item": r[3].strip(),
                "amount": parse_int(r[4], 0),
                "payer": r[5].strip() or "媽媽 Sandy",
                "note": r[6].strip(),
                "id": r[7].strip(),
                "recorder": r[8].strip(),
            })
        # 2027/01 起：房貸與管理費每月自動帶入（不需手動記，也不會重複寫入試算表）
        cfg = load_config()
        y, mo = 2027, 1
        while f"{y}-{mo:02d}" <= cur_m:
            mk = f"{y}-{mo:02d}"
            months.add(mk)
            if not target_month or mk == target_month:
                for cat, label, amt in (("房屋貸款", "汐止家每月房貸", cfg["mortgage"]), ("社區管理費", "汐止家每月管理費", cfg["mgmt_fee"])):
                    if (mk, cat) not in fixed_seen and amt > 0:
                        items.append({
                            "date": f"{mk}-01", "month": mk, "category": cat, "item": label,
                            "amount": amt, "payer": "媽媽 Sandy", "note": "每月固定・自動帶入",
                            "id": "", "recorder": "",
                        })
            mo += 1
            if mo > 12:
                y, mo = y + 1, 1
    except Exception as e:
        logger.error(f"[Family] load_home_expenses error: {e}")
    return items, sorted(months, reverse=True)


def load_checkins(include_secret=False):
    """STRICT PRIVACY: include_secret 僅在媽媽驗證通過時才能設為 True"""
    ws = get_ws("小宇宙_家用打卡與隱藏存摺")
    items = []
    if not ws:
        return items
    try:
        for idx, r in enumerate(ws.get_all_values()[1:], start=2):
            if len(r) < 5 or not r[0].strip():
                continue
            r = r + [""] * (11 - len(r))
            pub_amt = parse_int(r[3], 0)
            save_amt = parse_int(r[9], 0)
            rec = {
                "row": idx,
                "id": r[0].strip(),
                "month": r[1].strip(),
                "member": r[2].strip(),
                "public_amt": pub_amt,
                "save_amt": save_amt,
                "total_amt": pub_amt + save_amt,
                "status": r[4].strip(),
                "confirm_time": r[5].strip(),
                "public_note": r[10].strip(),
            }
            if include_secret:
                rec["secret_amt"] = parse_int(r[6], 0)
                rec["secret_dest"] = r[7].strip()
                rec["secret_note"] = r[8].strip()
            items.append(rec)
    except Exception as e:
        logger.error(f"[Family] load_checkins error: {e}")
    return items


def load_learning():
    ws = get_ws("小宇宙_學習獎勵紀錄")
    items = []
    if not ws:
        return items
    try:
        for idx, r in enumerate(ws.get_all_values()[1:], start=2):
            if len(r) < 5 or not r[0].strip():
                continue
            r = r + [""] * (11 - len(r))
            items.append({
                "row": idx,
                "id": r[0].strip(),
                "date": r[1].strip(),
                "member": r[2].strip(),
                "category": r[3].strip(),
                "title": r[4].strip(),
                "suggest_amt": parse_int(r[5], 0),
                "status": r[6].strip(),
                "approved_amt": parse_int(r[7], 0),
                "note": r[8].strip(),
                "pic_id": r[9].strip(),
                "encouragement": r[10].strip(),
            })
    except Exception as e:
        logger.error(f"[Family] load_learning error: {e}")
    return items


_IMG_WS_CACHE = None


def _get_or_create_img_ws():
    global _IMG_WS_CACHE
    if _IMG_WS_CACHE is not None:
        return _IMG_WS_CACHE
    sh = get_sheet()
    if not sh:
        return None
    title = "小宇宙_圖片暫存"
    try:
        _IMG_WS_CACHE = sh.worksheet(title)
        return _IMG_WS_CACHE
    except gspread.exceptions.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=200, cols=3)
        ws.update(range_name="A1:C1", values=[["圖片ID", "建立時間", "Base64內容"]], value_input_option="USER_ENTERED")
        _IMG_WS_CACHE = ws
        return ws


def _compress_to_jpeg_b64(image_bytes):
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    for max_dim, q in ((640, 68), (520, 58), (420, 48)):
        copy = im.copy()
        copy.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        copy.save(buf, format="JPEG", quality=q, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        if len(b64) <= 46000:
            return b64, buf.getvalue()
    return b64, buf.getvalue()


def save_cloud_image(image_bytes, prefix="CERT"):
    ws = _get_or_create_img_ws()
    if not ws:
        return "", b""
    b64, jpg_bytes = _compress_to_jpeg_b64(image_bytes)
    pic_id = f"{prefix}-{tw_now().strftime('%y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}"
    ws.append_row([pic_id, tw_now_str(), b64], value_input_option="RAW")
    return pic_id, jpg_bytes


def load_cloud_image(pic_id):
    ws = _get_or_create_img_ws()
    if not ws or not pic_id:
        return None
    try:
        for r in ws.get_all_values()[1:]:
            if r and r[0].strip() == pic_id and len(r) >= 3 and r[2].strip():
                return base64.b64decode(r[2].strip())
    except Exception as e:
        logger.error(f"[Family] load_cloud_image error: {e}")
    return None


def analyze_learning_cert(image_bytes, cfg=None):
    """使用 Gemini Vision 辨識證照、獎狀、成績單或進修課程照片"""
    cfg = cfg or load_config()
    if not GEMINI_API_KEY:
        return {"ok": False, "error": "尚未設定 GEMINI_API_KEY"}
    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    prompt = f"""
你是台灣學習與證照辨識專家。請看這張證照、成績單、畢業證書或進修課程照片，辨識：
1. title：證照／檢定／畢業／課程完整名稱（若有分數或級別請一併寫出，25字內，例如「多益 TOEIC 785 分」「丙級烘焙食品技術士」）
2. category：只能從以下 4 選 1：
   - 大學畢業或高階證照（大學畢業證書、碩士、高考、甲乙級證照、TOEIC 860+、日檢N1等高階）
   - 中階證照或語檢（多益、全民英檢、日檢、丙級以上證照、金融證照等）
   - 技能進修或初階證照（結業證書、研習證明、初階檢定、課程完課）
   - 自主進修提案（其餘學習成果或筆記心得）
3. summary：一句簡短的亮點說明（20字內）
請只回傳純 JSON，不要任何額外文字：
{{"title": "多益 TOEIC 785 分", "category": "中階證照或語檢", "summary": "英文聽讀能力表現優異"}}
"""
    body = {
        "contents": [{"parts": [
            {"text": prompt},
            {"inline_data": {"mime_type": "image/jpeg", "data": b64_img}},
        ]}],
        "generationConfig": {"temperature": 0.1, "response_mime_type": "application/json"},
    }
    tier_amt = {
        "大學畢業或高階證照": cfg["reward_high"],
        "中階證照或語檢": cfg["reward_mid"],
        "技能進修或初階證照": cfg["reward_low"],
        "自主進修提案": 10000,
    }
    last_err = "辨識失敗"
    for model in ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"```json\s*|\s*```", "", txt).strip()
            d = json.loads(txt)
            cat = str(d.get("category", "")).strip()
            if cat not in tier_amt:
                cat = "中階證照或語檢"
            title = (str(d.get("title", "")).strip() or "學習成果證照")[:40]
            return {
                "ok": True,
                "title": title,
                "category": cat,
                "suggest_amt": tier_amt[cat],
                "summary": str(d.get("summary", "")).strip()[:40],
            }
        except Exception as e:
            last_err = str(e)
            continue
    return {"ok": False, "error": last_err}


# ==================== 家庭透明帳本：記帳核心（拍照 / 一行字 / 網頁手填 共用）====================
EXP_GROCERY = "全聯家庭食材"
EXPENSE_CATEGORIES = [
    "全聯家庭食材", "電費", "水費", "瓦斯費", "網路電信費",
    "日用品採買", "家電修繕", "家庭聚餐", "其他家用",
]
# 這些分類一律視為「媽媽的卡／媽媽付」（全聯食材、水電瓦斯網路、房貸、管理費）
MOM_PAID_CATS = {
    "全聯家庭食材", "電費", "水費", "瓦斯費", "網路電信費",
    "水電瓦斯網路", "房屋貸款", "社區管理費",
}
# 房貸／管理費已另有《2027_支出追蹤》管理，不寫入生活開銷記錄，避免重複
MIRROR_EXCLUDE_CATS = {"房屋貸款", "社區管理費"}
# 家庭分類 → 妳《表單回覆 1》既有的類別（餐飲／生活用品／其他／娛樂／停車／交通／醫療）
PERSONAL_CAT_MAP = {
    "全聯家庭食材": "餐飲", "家庭聚餐": "餐飲",
    "電費": "其他", "水費": "其他", "瓦斯費": "其他", "網路電信費": "其他",
    "水電瓦斯網路": "其他",
    "日用品採買": "生活用品", "家電修繕": "生活用品", "其他家用": "生活用品",
}
_LEDGER_HEADER_OK = False


def is_mom_payer(payer):
    return str(payer or "").strip().startswith("媽媽")


def make_payer(recorder, mom_paid, category=""):
    """依登記人與是否媽媽付款，產生『付款人』顯示字串"""
    kid = recorder if recorder in ("迎昕", "力宇") else ""
    if mom_paid:
        if not kid:
            return "媽媽 Sandy"
        verb = "採買" if category in ("全聯家庭食材", "日用品採買", "家庭聚餐") else "代記"
        return f"媽媽({kid}{verb})"
    return kid or "媽媽 Sandy"


def default_payer(category, recorder):
    mom_paid = (recorder == "Sandy") or (category in MOM_PAID_CATS)
    return make_payer(recorder, mom_paid, category)


def _ledger_ws():
    global _LEDGER_HEADER_OK
    ws = get_ws("小宇宙_養家月度帳本")
    if ws and not _LEDGER_HEADER_OK:
        try:
            if ws.col_count < 11:
                ws.resize(cols=11)
            hdr = ws.row_values(1)
            if len(hdr) < 11 or hdr[7].strip() != "紀錄ID":
                ws.update(range_name="H1:K1", values=[["紀錄ID", "登記人", "圖片雜湊", "同步生活開銷"]], value_input_option="USER_ENTERED")
            _LEDGER_HEADER_OK = True
        except Exception as e:
            logger.warning(f"[Family] ledger header init failed: {e}")
    return ws


def _excel_serial(dt):
    base = datetime(1899, 12, 30)
    d = dt.replace(tzinfo=None) - base
    return d.days + d.seconds / 86400.0


def _clean_date(s):
    """驗證日期；不合理（空白、未來、超過 120 天前）一律回今天"""
    s = str(s or "").strip().replace("/", "-")
    try:
        d = datetime.strptime(s[:10], "%Y-%m-%d").date()
        today = tw_now().date()
        if d > today + timedelta(days=1) or d < today - timedelta(days=120):
            return tw_today()
        return d.strftime("%Y-%m-%d")
    except Exception:
        return tw_today()


def _mirror_should(category, payer, date_str, cfg):
    return (
        is_mom_payer(payer)
        and category not in MIRROR_EXCLUDE_CATS
        and str(date_str) >= str(cfg.get("mirror_start", "2027-01-01"))
    )


def _mirror_find_row(ws2, rec_id):
    try:
        for i, v in enumerate(ws2.col_values(5), start=1):
            if rec_id and rec_id in v:
                return i
    except Exception as e:
        logger.warning(f"[Family] mirror find failed: {e}")
    return 0


def _mirror_sync(rec_id, category, item, amount, payer, date_str, cfg=None):
    """把『媽媽付款』的家用支出，同步（新增／更新／刪除）到妳自己的《表單回覆 1》生活開銷記錄。回傳是否已同步"""
    cfg = cfg or load_config()
    ws2 = get_ws("表單回覆 1")
    if not ws2:
        return False
    want = _mirror_should(category, payer, date_str, cfg)
    row = _mirror_find_row(ws2, rec_id)
    pcat = PERSONAL_CAT_MAP.get(category, "生活用品")
    note = f"來自家庭帳本｜{item}｜{rec_id}"
    if want and not row:
        try:
            ts = datetime.strptime(date_str, "%Y-%m-%d").replace(hour=tw_now().hour, minute=tw_now().minute, second=tw_now().second)
        except Exception:
            ts = tw_now()
        res = ws2.append_row([_excel_serial(ts), amount, pcat, "自己", note, "是", amount], value_input_option="USER_ENTERED")
        try:
            m = re.search(r"!A(\d+)", str(res.get("updates", {}).get("updatedRange", "")))
            if m:
                ws2.format(f"A{m.group(1)}", {"numberFormat": {"type": "DATE_TIME", "pattern": "yyyy/m/d am/pm h:mm:ss"}})
        except Exception:
            pass
        return True
    if want and row:
        ws2.update(range_name=f"B{row}:G{row}", values=[[amount, pcat, "自己", note, "是", amount]], value_input_option="USER_ENTERED")
        return True
    if (not want) and row:
        ws2.delete_rows(row)
    return False


def record_family_expense(date_str, category, item, amount, payer, note, recorder, img_hash="", ledger_month=""):
    """寫入《小宇宙_養家月度帳本》（家庭一起記的主帳本），並依規則自動同步媽媽付款的部分到《表單回覆 1》"""
    ws = _ledger_ws()
    if not ws:
        return {"ok": False, "error": "試算表連線失敗"}
    date_str = _clean_date(date_str)
    month_col = (ledger_month or "").strip() or tw_month()
    amount = int(amount)
    rec_id = f"EXP-{tw_now().strftime('%y%m%d%H%M%S')}-{uuid.uuid4().hex[:3]}"
    mirrored = False
    try:
        mirrored = _mirror_sync(rec_id, category, item, amount, payer, date_str)
    except Exception as e:
        logger.error(f"[Family] mirror sync error: {e}")
    ws.append_row(
        [date_str, month_col, category, item, amount, payer, note, rec_id, recorder, img_hash, "是" if mirrored else "否"],
        value_input_option="USER_ENTERED",
    )
    return {
        "ok": True, "id": rec_id, "date": date_str, "category": category, "item": item,
        "amount": amount, "payer": payer, "mirrored": mirrored, "recorder": recorder,
    }


def _ledger_find(rec_id):
    ws = _ledger_ws()
    if not ws or not rec_id:
        return None, 0, None
    try:
        for i, v in enumerate(ws.col_values(8), start=1):
            if v.strip() == rec_id:
                return ws, i, ws.row_values(i) + [""] * 11
    except Exception as e:
        logger.warning(f"[Family] ledger find failed: {e}")
    return ws, 0, None


def undo_family_expense(rec_id, role):
    ws, row, vals = _ledger_find(rec_id)
    if not row:
        return False, "找不到這筆紀錄（可能已經撤銷過囉）"
    if role != "Sandy" and vals[8].strip() != role:
        return False, "只有登記人本人或媽媽可以撤銷這筆喔"
    try:
        _mirror_sync(rec_id, vals[2].strip(), vals[3].strip(), parse_int(vals[4], 0), "不同步", vals[0].strip())
    except Exception as e:
        logger.error(f"[Family] undo mirror error: {e}")
    ws.delete_rows(row)
    return True, f"🗑️ 已撤銷：{vals[3].strip()} NT$ {parse_int(vals[4], 0):,}"


def toggle_expense_payer(rec_id, role):
    ws, row, vals = _ledger_find(rec_id)
    if not row:
        return False, "找不到這筆紀錄", None
    recorder = vals[8].strip()
    if role != "Sandy" and recorder != role:
        return False, "只有登記人本人或媽媽可以修改付款人喔", None
    category, item = vals[2].strip(), vals[3].strip()
    amount, date_str = parse_int(vals[4], 0), vals[0].strip()
    new_payer = make_payer(recorder, not is_mom_payer(vals[5]), category)
    mirrored = False
    try:
        mirrored = _mirror_sync(rec_id, category, item, amount, new_payer, date_str)
    except Exception as e:
        logger.error(f"[Family] toggle mirror error: {e}")
    ws.update(range_name=f"F{row}", values=[[new_payer]], value_input_option="USER_ENTERED")
    ws.update(range_name=f"K{row}", values=[["是" if mirrored else "否"]], value_input_option="USER_ENTERED")
    return True, new_payer, {"id": rec_id, "category": category, "item": item, "amount": amount,
                              "date": date_str, "payer": new_payer, "mirrored": mirrored, "recorder": recorder}


def build_expense_card(rec, viewer_role, headline="🧾 已記進家庭透明帳本"):
    rows = [
        ("📝 品項", rec["item"], "#0F172A"),
        ("🏷️ 分類", rec["category"], "#D97706"),
        ("💰 金額", f"NT$ {rec['amount']:,}", "#BE123C"),
        ("📅 日期", rec["date"], "#334155"),
        ("💳 付款人", rec["payer"], "#059669" if is_mom_payer(rec["payer"]) else "#0284C7"),
    ]
    if viewer_role == "Sandy" and rec.get("mirrored"):
        rows.append(("📒 生活開銷記錄", "已同步（來自家庭帳本）", "#7C3AED"))
    rows.extend([
        ("---", "", ""),
        ("", "AI 辨識若有誤，可點下方「撤銷」重拍，或改付款人；沒有收據的支出請用「手動記帳」。", "#64748B"),
    ])
    other = "改成自己付" if is_mom_payer(rec["payer"]) else "改成媽媽付"
    btns = []
    if rec.get("recorder") in ("迎昕", "力宇"):
        btns.append({"type": "message", "label": f"🔁 {other}", "text": f"改付款人|{rec['id']}", "color": "#0284C7"})
    btns.extend([
        {"type": "message", "label": "🗑️ 撤銷這筆", "text": f"撤銷記帳|{rec['id']}", "style": "secondary", "color": "#E2E8F0"},
        {"type": "uri", "label": "📖 查看家庭透明帳本", "uri": f"{BASE_URL}/family/home_ledger?role={urllib.parse.quote(viewer_role or '迎昕')}", "color": "#059669"},
    ])
    return make_card(
        f"已記帳 {rec['item']} NT$ {rec['amount']:,}",
        headline,
        "#064E3B",
        rows,
        btns,
    )


# ==================== Gemini 發票／帳單辨識 ====================
def analyze_family_receipt(image_bytes, mime_type="image/jpeg"):
    """回傳 dict：ok / is_receipt / amount / item / category / date / period / error"""
    if not GEMINI_API_KEY:
        return {"ok": False, "error": "no_key"}
    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    today = tw_today()
    cats = "、".join(EXPENSE_CATEGORIES)
    prompt = f"""
你是台灣家庭記帳收據辨識專家。請判斷這張圖片是不是「收據／發票／電子發票載具截圖／水電瓦斯網路電信帳單／繳費證明」。
若是，請辨識：
- amount：最終實付總金額或帳單應繳總金額（正整數，不含千分位逗號；多個金額時取「實付／應付總計」）
- item：主要品項摘要（10 字內，例如「全聯水果青菜牛奶」「台電電費」）
- category：只能從這幾個選一個：{cats}
  （全聯、超市、菜市場、食材 → 全聯家庭食材；台電 → 電費；自來水 → 水費；瓦斯 → 瓦斯費；網路、電信、第四台 → 網路電信費；衛生紙清潔用品 → 日用品採買；修理、家電 → 家電修繕；餐廳 → 家庭聚餐；其餘 → 其他家用）
- date：消費日期或帳單日期，格式 YYYY-MM-DD（看不出來請填空字串，今天是 {today}）
- period：若是水電瓦斯等雙月帳單，填計費期間（例如 2027/01~2027/02），否則空字串
若不是收據或帳單（例如證照、風景、人物照），is_receipt 填 false，其餘填空。
請只回傳純 JSON，不要任何額外文字：
{{"is_receipt": true, "item": "全聯水果青菜牛奶", "amount": 850, "category": "全聯家庭食材", "date": "{today}", "period": ""}}
"""
    body = {
        "contents": [{"parts": [
            {"text": prompt},
            {"inline_data": {"mime_type": mime_type or "image/jpeg", "data": b64_img}},
        ]}],
        "generationConfig": {"temperature": 0.1, "response_mime_type": "application/json"},
    }
    last_err = "辨識失敗"
    for model in ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"```json\s*|\s*```", "", txt).strip()
            d = json.loads(txt)
            if not d.get("is_receipt", True):
                return {"ok": True, "is_receipt": False}
            amt = parse_int(d.get("amount"), 0)
            if amt <= 0:
                last_err = "看不出金額"
                continue
            cat = str(d.get("category", "")).strip()
            if cat not in EXPENSE_CATEGORIES:
                cat = "其他家用"
            return {
                "ok": True, "is_receipt": True, "amount": amt,
                "item": (str(d.get("item", "")).strip() or "家庭支出")[:20],
                "category": cat, "date": str(d.get("date", "")).strip(),
                "period": str(d.get("period", "")).strip(),
            }
        except Exception as e:
            last_err = str(e)
            continue
    logger.error(f"[Family] Gemini receipt OCR failed: {last_err}")
    return {"ok": False, "error": last_err}


def _guess_expense_category(item_name):
    s = str(item_name or "").strip()
    if any(k in s for k in ("全聯", "買菜", "食材", "水果", "超市", "家樂福", "好市多", "菜市場", "牛奶", "雞蛋")):
        return "全聯家庭食材"
    if any(k in s for k in ("水費", "自來水")):
        return "水費"
    if any(k in s for k in ("電費", "台電")):
        return "電費"
    if any(k in s for k in ("瓦斯", "天然氣")):
        return "瓦斯費"
    if any(k in s for k in ("網路", "電信", "寬頻", "第四台", "中華電信", "遠傳", "台灣大")):
        return "網路電信費"
    if any(k in s for k in ("管理費",)):
        return "社區管理費"
    if any(k in s for k in ("房貸",)):
        return "房屋貸款"
    if any(k in s for k in ("修繕", "修理", "家電", "水電工")):
        return "家電修繕"
    if any(k in s for k in ("日用品", "衛生紙", "洗衣", "清潔", "拖把", "牙膏")):
        return "日用品採買"
    if any(k in s for k in ("餐廳", "聚餐", "臭豆腐", "小吃", "便當", "火鍋", "麵", "飯", "早餐", "午餐", "晚餐", "宵夜", "飲料", "咖啡", "夜市", "滷味", "鹽酥雞", "麵包", "水餃", "點心")):
        return "家庭聚餐"
    return "其他家用"


def _analyze_expense_parts(parts, prompt_text):
    if not GEMINI_API_KEY:
        return {"ok": False, "error": "no_key"}
    body = {
        "contents": [{"parts": [{"text": prompt_text}] + parts}],
        "generationConfig": {"temperature": 0.1, "response_mime_type": "application/json"},
    }
    cats = "、".join(EXPENSE_CATEGORIES)
    last_err = "辨識失敗"
    for model in ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"```json\s*|\s*```", "", txt).strip()
            d = json.loads(txt)
            if not d.get("is_expense", False):
                return {"ok": True, "is_expense": False}
            amt = parse_int(d.get("amount"), 0)
            if amt <= 0:
                return {"ok": True, "is_expense": False}
            cat = str(d.get("category", "")).strip()
            if cat not in EXPENSE_CATEGORIES:
                cat = _guess_expense_category(d.get("item", ""))
            return {"ok": True, "is_expense": True, "item": (str(d.get("item", "")).strip() or "家用支出")[:20], "amount": amt, "category": cat}
        except Exception as e:
            last_err = str(e)
            continue
    return {"ok": False, "error": last_err}


def analyze_family_audio(audio_bytes):
    cats = "、".join(EXPENSE_CATEGORIES)
    prompt = f"""你是台灣家庭記帳語音助理。請聽這段語音，判斷說話者是否在記一筆花費（例如「臭豆腐 180」「全聯買菜 850」「電費一千二」）。
若是記帳，請回傳：{{"is_expense": true, "item": "臭豆腐", "amount": 180, "category": "家庭聚餐"}}
category 只能選：{cats}。
若不是記帳（只是打招呼或問問題），回傳：{{"is_expense": false, "item": "", "amount": 0, "category": ""}}
請只回傳純 JSON。"""
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    return _analyze_expense_parts([{"inline_data": {"mime_type": "audio/mp4", "data": b64}}], prompt)


def analyze_family_text_nl(text):
    cats = "、".join(EXPENSE_CATEGORIES)
    prompt = f"""你是台灣家庭記帳助理。判斷這句話是否在記一筆花費（例如「今天去買臭豆腐花了一百八十元」「買衛生紙兩百五」）：
句子：「{text}」
若是記帳，回傳：{{"is_expense": true, "item": "臭豆腐", "amount": 180, "category": "家庭聚餐"}}
category 只能選：{cats}。
若不是記帳，回傳：{{"is_expense": false, "item": "", "amount": 0, "category": ""}}
請只回傳純 JSON。"""
    return _analyze_expense_parts([], prompt)


# ==================== LINE Flex 卡片建構 ====================
def make_card(alt_text, header_title, header_bg, body_rows, buttons, hero_url=None):
    body_contents = []
    for label, val, color in body_rows:
        if label == "---":
            body_contents.append({"type": "separator", "margin": "md", "color": "#E2E8F0"})
            continue
        if not label:
            body_contents.append({
                "type": "text", "text": str(val), "wrap": True,
                "size": "sm", "color": color or "#334155", "margin": "sm"
            })
        else:
            body_contents.append({
                "type": "box", "layout": "baseline", "margin": "sm",
                "contents": [
                    {"type": "text", "text": str(label), "size": "sm", "color": "#64748B", "flex": 4},
                    {"type": "text", "text": str(val), "size": "sm", "weight": "bold", "color": color or "#0F172A", "flex": 6, "align": "end", "wrap": True},
                ]
            })
    footer_contents = []
    for btn in buttons:
        action = (
            {"type": "uri", "label": btn["label"], "uri": btn["uri"]}
            if btn["type"] == "uri"
            else {"type": "message", "label": btn["label"], "text": btn["text"]}
        )
        footer_contents.append({
            "type": "button",
            "style": btn.get("style", "primary"),
            "color": btn.get("color", "#D97706"),
            "height": "sm",
            "margin": "sm",
            "action": action,
        })
    bubble = {
        "type": "bubble",
        "header": {
            "type": "box", "layout": "vertical", "backgroundColor": header_bg, "paddingAll": "15px",
            "contents": [
                {"type": "text", "text": "✨ 迎力(盈利)小宇宙", "color": "#FDE68A", "size": "xs", "weight": "bold"},
                {"type": "text", "text": header_title, "color": "#FFFFFF", "size": "lg", "weight": "bold", "margin": "xs"},
            ]
        },
        "body": {"type": "box", "layout": "vertical", "paddingAll": "16px", "contents": body_contents},
        "footer": {"type": "box", "layout": "vertical", "paddingAll": "12px", "contents": footer_contents}
    }
    if hero_url:
        bubble["hero"] = {
            "type": "image",
            "url": hero_url,
            "size": "full",
            "aspectRatio": "16:9",
            "aspectMode": "cover",
        }
    return FlexSendMessage(alt_text=alt_text, contents=bubble)


def build_welcome_binding_card():
    return make_card(
        "歡迎加入迎力(盈利)小宇宙！請選擇您的身分",
        "歡迎來到我們一家三口的小宇宙 🚀",
        "#1E1B4B",
        [
            ("", "這裡記錄了迎昕與力宇的複利金庫、先存後花計算器、終身學習獎勵與汐止養家透明帳本！", "#1E293B"),
            ("---", "", ""),
            ("", "請先點選下方按鈕綁定您的專屬身分（綁定一次即可）：", "#475569"),
        ],
        [
            {"type": "message", "label": "👩 我是姊姊 迎昕", "text": "我是姊姊 迎昕", "color": "#0284C7"},
            {"type": "message", "label": "🧑 我是弟弟 力宇", "text": "我是弟弟 力宇", "color": "#059669"},
            {"type": "message", "label": "👑 我是媽媽 Sandy（需輸入密碼）", "text": "媽媽綁定說明", "style": "secondary", "color": "#E2E8F0"},
        ]
    )


def build_vault_card(role):
    cfg = load_config()
    if role == "Sandy":
        h_yx = summarize_holdings(load_holdings("迎昕"), load_child_profits("迎昕"), get_member_principal(cfg, "迎昕"))
        h_ly = summarize_holdings(load_holdings("力宇"), load_child_profits("力宇"), get_member_principal(cfg, "力宇"))
        return make_card(
            "迎力(盈利)小宇宙｜兩姐弟金庫總覽",
            "💰 媽媽總覽：兩姐弟即時金庫",
            "#1E1B4B",
            [
                ("👩 迎昕總資產", f"NT$ {h_yx['total_value']:,}", "#0F172A"),
                ("   含息總獲利", f"{'+' if h_yx['total_gain']>=0 else ''}{h_yx['total_gain']:,}（真實報酬 {h_yx['roi_pct']}%）", "#059669" if h_yx["total_gain"] >= 0 else "#E11D48"),
                ("   預估年股息", f"約 NT$ {h_yx['est_annual_div']:,}／年（殖利率 {h_yx['est_yield_pct']}%）", "#7C3AED"),
                ("---", "", ""),
                ("🧑 力宇總資產", f"NT$ {h_ly['total_value']:,}", "#0F172A"),
                ("   含息總獲利", f"{'+' if h_ly['total_gain']>=0 else ''}{h_ly['total_gain']:,}（真實報酬 {h_ly['roi_pct']}%）", "#059669" if h_ly["total_gain"] >= 0 else "#E11D48"),
                ("   預估年股息", f"約 NT$ {h_ly['est_annual_div']:,}／年（殖利率 {h_ly['est_yield_pct']}%）", "#7C3AED"),
                ("   起跑定期定額", f"已完成 {cfg['dca_done']}/{cfg['dca_total']} 期（每月$18,000）", "#D97706"),
            ],
            [
                {"type": "uri", "label": "📊 開啟兩姐弟金庫儀表板", "uri": f"{BASE_URL}/family/vault?role={urllib.parse.quote('迎昕')}&key={ADMIN_KEY}", "color": "#D97706"},
                {"type": "uri", "label": "🎁 媽媽秘密愛心存摺＆更新股數", "uri": f"{BASE_URL}/family/mom_secret?key={ADMIN_KEY}", "color": "#BE123C"},
            ]
        )
    target = role if role in ("迎昕", "力宇") else "迎昕"
    s = summarize_holdings(load_holdings(target), load_child_profits(target), get_member_principal(cfg, target))
    extra_row = (
        ("🎓 成年起跑支持", "大學4年全額支持中", "#0284C7")
        if target == "迎昕"
        else ("🚀 86.8萬起跑金", f"定期定額 {cfg['dca_done']}/{cfg['dca_total']} 期", "#D97706")
    )
    return make_card(
        f"{target}的複利金庫即時總覽",
        f"💰 {target}的金庫與複利成長",
        "#1E1B4B",
        [
            ("💎 證券戶總資產", f"NT$ {s['total_value']:,}", "#D97706"),
            ("📦 股票／現金", f"${s['stock_value']:,} ／ ${s['cash_value']:,}", "#334155"),
            ("🏆 含息總獲利", f"{'+' if s['total_gain']>=0 else ''}{s['total_gain']:,}（真實報酬 {s['roi_pct']}%）", "#059669" if s["total_gain"] >= 0 else "#E11D48"),
            ("💰 已實現／實領配息", f"{'+' if s['realized_profit']>=0 else ''}${s['realized_profit']:,} ／ +${s['total_div']:,}", "#7C3AED"),
            ("💵 預估稅後年息", f"約 NT$ {s['est_annual_div']:,}／年（殖利率 {s['est_yield_pct']}%）", "#0284C7"),
            extra_row,
            ("---", "", ""),
            ("", "🔒 由媽媽 Sandy 代管守護中・點擊下方查看即時現價、賣股戰績與配息明細！", "#475569"),
        ],
        [
            {"type": "uri", "label": "✨ 展開我的金庫與複利成長圖", "uri": f"{BASE_URL}/family/vault?role={urllib.parse.quote(target)}", "color": "#D97706"},
        ]
    )


def build_calc_card(role):
    cfg = load_config()
    target = role if role in ("迎昕", "力宇") else "力宇"
    return make_card(
        "領薪先存後花計算器",
        "📊 領薪先存後花・三桶金計算器",
        "#0C4A6E",
        [
            ("", "2027/01 正式啟動！發薪日最重要的第一個習慣：先存下未來的底氣、盡完對家的責任，剩下的每一塊錢都能開心安心花！", "#1E293B"),
            ("---", "", ""),
            ("🟦 第一桶先存", "目前 $0（2027/01 起依每月自訂存入）", "#0284C7"),
            ("🟧 第二桶家用", f"力宇 ${cfg['liyu_home']:,} ／ 迎昕 ${cfg['yingxin_home']:,}（2027/01 啟動）", "#D97706"),
            ("🟩 第三桶零用", "拉動滑桿試算每天可安心花多少錢！", "#059669"),
        ],
        [
            {"type": "uri", "label": "🧮 開啟先存後花互動計算器", "uri": f"{BASE_URL}/family/calculator?role={urllib.parse.quote(target)}", "color": "#0284C7"},
        ]
    )


def build_learning_card(role):
    cfg = load_config()
    target = role if role in ("迎昕", "力宇") else "迎昕"
    return make_card(
        "終身學習獎勵與進修基金",
        "🏆 終身學習獎勵與進修基金",
        "#7C2D12",
        [
            ("", "迎昕與力宇終身適用、不限證照類型！只要願意持續學習，媽媽永遠為你們加碼喝采：", "#1E293B"),
            ("🎓 大學畢業／高階", f"NT$ {cfg['reward_high']:,}", "#D97706"),
            ("📜 中階證照／語檢", f"NT$ {cfg['reward_mid']:,}", "#059669"),
            ("💡 技能進修／初階", f"NT$ {cfg['reward_low']:,}", "#0284C7"),
        ],
        [
            {"type": "uri", "label": "🏆 查看榮譽牆＆提出獎勵申請", "uri": f"{BASE_URL}/family/learning?role={urllib.parse.quote(target)}", "color": "#D97706"},
        ]
    )


def build_home_ledger_card(role):
    m = tw_month()
    items, _ = load_home_expenses(m)
    total = sum(i["amount"] for i in items)
    checkins = [c for c in load_checkins(include_secret=False) if c["month"] == m and c["status"] == "已確認"]
    ly_paid = sum(c["public_amt"] for c in checkins if c["member"] == "力宇")
    yx_paid = sum(c["public_amt"] for c in checkins if c["member"] == "迎昕")
    mom_share = max(0, total - ly_paid - yx_paid)
    return make_card(
        f"{m} 汐止養家透明帳本",
        f"🏡 汐止養家透明帳本（{m}）",
        "#064E3B",
        [
            ("🏠 本月養家總支出", f"NT$ {total:,}", "#0F172A"),
            ("👑 媽媽 Sandy 扛下", f"NT$ {mom_share:,}", "#D97706"),
            ("🧑 力宇本月分攤", f"NT$ {ly_paid:,}" if ly_paid else "待家庭會議討論", "#059669" if ly_paid else "#64748B"),
            ("👩 迎昕本月狀態", f"NT$ {yx_paid:,}" if yx_paid else "學生期免分攤✨", "#0284C7"),
            ("---", "", ""),
            ("", "📸【直接拍照就能記帳！】請直接在本聊天室拍／傳發票、全聯收據或水電瓦斯帳單，AI 會自動辨識分類並計入本月總額！", "#BE123C"),
        ],
        [
            {"type": "message", "label": "📸 拍照上傳／記帳說明", "text": "怎麼拍帳單", "color": "#D97706"},
            {"type": "uri", "label": "📖 查看完整明細＆手動記一筆", "uri": f"{BASE_URL}/family/home_ledger?month={m}&role={urllib.parse.quote(role or '迎昕')}", "color": "#059669"},
        ]
    )


def build_goals_card(role):
    sh = get_sheet()
    m = tw_month()
    events = gc_mod.load_calendar_events(sh, m)
    free_info = gc_mod.compute_free_days(events, m)
    goals = gc_mod.load_goals(sh, parse_int)
    all_cnt = len(free_info["all_day"])
    day_cnt = len(free_info["daytime"])
    free_preview = "、".join(d[5:] for d in free_info["all_day"][:4]) if all_cnt else "尚未標記空檔"
    latest_goal = f"{goals[0]['title']}（{goals[0]['status']}）" if goals else "尚無提案，快來提一個吧！"
    return make_card(
        "家庭共同行事曆及小目標提案",
        "📅 共同行事曆及小目標提案",
        "#312E81",
        [
            ("🟢 本月全天共同空檔", f"{all_cnt} 天" + (f"（{free_preview}…）" if all_cnt else ""), "#059669"),
            ("🌞 僅白天共同空檔", f"{day_cnt} 天（晚上有人有班）", "#0284C7"),
            ("🎯 最新共同小目標", latest_goal, "#D97706"),
            ("---", "", ""),
            ("", "迎昕班表／力宇值班／私人行程皆可公開標記，AI 拍班表辨識後還能先修改再寫入；揪出國、吃美食提案一起討論不給壓力 💛", "#475569"),
        ],
        [
            {"type": "uri", "label": "📅 開啟共同行事曆及提案板", "uri": f"{BASE_URL}/family/goals?month={m}&role={urllib.parse.quote(role or '迎昕')}", "color": "#4F46E5"},
        ]
    )


def build_report_card(role):
    btns = [
        {"type": "message", "label": "💸 我已轉帳本月家用（一鍵打卡）", "text": "我已轉帳本月家用", "color": "#059669"},
        {"type": "message", "label": "📸 拍全聯／帳單記帳說明", "text": "怎麼拍帳單", "color": "#0284C7"},
        {"type": "uri", "label": "📝 申請學習／證照獎勵", "uri": f"{BASE_URL}/family/learning?role={urllib.parse.quote(role or '迎昕')}", "color": "#D97706"},
    ]
    if role == "Sandy":
        btns.append({
            "type": "uri",
            "label": "🎁 媽媽秘密愛心存摺＆更新股數",
            "uri": f"{BASE_URL}/family/mom_secret?key={ADMIN_KEY}",
            "color": "#BE123C"
        })
    return make_card(
        "每月家用回報與拍帳單",
        "✅ 每月回報・拍全聯發票記帳",
        "#312E81",
        [
            ("", "1️⃣ 銀行自動轉帳家用後，點下方「我已轉帳本月家用」，媽媽確認即可累積盡責月數🔥", "#1E293B"),
            ("", "2️⃣ 幫家裡去全聯買菜或繳水電費？直接打字「全聯 850」或把發票拍照傳進聊天室，立刻記進養家公費帳本！", "#334155"),
        ],
        btns
    )


def build_charter_card():
    return make_card(
        "迎力(盈利)小宇宙理財公約",
        "📜 迎力(盈利)小宇宙・理財公約",
        "#451A03",
        [
            ("", "白紙黑字記錄媽媽對迎昕與力宇的公平承諾、先存後花三桶金公式、汐止家分攤標準與終身學習獎勵辦法。", "#1E293B"),
            ("⚖️ 公平起跑", "每人35萬紅包＋86.8萬成年支持", "#D97706"),
            ("🔒 帳戶守護", "媽媽代管複利，30歲／成家解鎖", "#7C3AED"),
        ],
        [
            {"type": "uri", "label": "📜 閱讀完整家族理財公約", "uri": f"{BASE_URL}/family/charter", "color": "#B45309"},
        ]
    )


def notify_mom(flex_or_text):
    for uid in get_mom_user_ids():
        try:
            line_bot_api.push_message(uid, flex_or_text)
        except Exception as e:
            logger.error(f"[Family] notify_mom failed ({uid}): {e}")


def notify_member(member_name, text_or_flex):
    msg_obj = text_or_flex if isinstance(text_or_flex, (TextSendMessage, FlexSendMessage)) else TextSendMessage(text=str(text_or_flex))
    sent_cnt = 0
    for uid in get_member_user_ids(member_name):
        try:
            line_bot_api.push_message(uid, msg_obj)
            sent_cnt += 1
        except Exception as e:
            logger.error(f"[Family] notify_member failed ({member_name}): {e}")
    return sent_cnt


def notify_all_family(text_or_flex, exclude_roles=None):
    """將公開分享喜悅的卡片推送給一家三口（Sandy、迎昕、力宇）"""
    msg_obj = text_or_flex if isinstance(text_or_flex, (TextSendMessage, FlexSendMessage)) else TextSendMessage(text=str(text_or_flex))
    excl = set(exclude_roles or [])
    sent_cnt = 0
    for uid, role in load_bindings().items():
        if role in ("Sandy", "迎昕", "力宇") and role not in excl:
            try:
                line_bot_api.push_message(uid, msg_obj)
                sent_cnt += 1
            except Exception as e:
                logger.error(f"[Family] notify_all_family failed ({role}): {e}")
    return sent_cnt


# ==================== LINE Webhook 路由 ====================
@family_bp.route("/health", methods=["GET"])
def family_health():
    return jsonify({"status": "ok", "brand": "迎力(盈利)小宇宙", "time": tw_now_str()}), 200


@family_bp.route("/avatar.jpg", methods=["GET"])
def family_avatar():
    av_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatar_family.jpg")
    if os.path.exists(av_path):
        return send_file(av_path, mimetype="image/jpeg")
    abort(404)


@family_bp.route("/callback", methods=["POST"])
def family_callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    except Exception as e:
        logger.error(f"[Family] Webhook error: {e}")
    return "OK"


@handler.add(FollowEvent)
def on_follow(event):
    line_bot_api.reply_message(event.reply_token, build_welcome_binding_card())


@handler.add(MessageEvent, message=ImageMessage)
def on_image(event):
    if _is_dup(event.reply_token):
        return
    uid = event.source.user_id
    role = load_bindings().get(uid, "家人")

    # 📸 若媽媽 Sandy 已開啟「記迎昕股票／記力宇股票」模式，優先以 Gemini Vision 辨識券商截圖！
    target_child = _get_child_stock_mode(uid) if role == "Sandy" else None
    if target_child:
        try:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(
                text=f"🤖 Gemini 視覺 AI 正在判讀【{target_child}】的券商截圖，約 3–5 秒後回傳確認卡片..."
            ))
        except Exception as re_err:
            logger.error(f"[Family] Reply child stock vision err: {re_err}")

        def _async_child_vision():
            try:
                content = line_bot_api.get_message_content(event.message.id)
                img_bytes = b"".join(content.iter_content())
                prof = load_child_profits(target_child)
                existing_r = [
                    {"date": x["date"], "code": x["code"], "name": x["name"], "shares": x["shares"], "net_profit": x["amount"]}
                    for x in prof.get("realized_list", [])
                ]
                existing_d = prof.get("dividend_list", [])
                res = stock_vision.parse_broker_screenshot(
                    img_bytes, mime_type="image/jpeg",
                    existing_realized=existing_r, allow_dividends=True, existing_dividends=existing_d
                )
                if not res.get("ok"):
                    line_bot_api.push_message(uid, TextSendMessage(text=f"⚠️ 【{target_child}】券商截圖辨識失敗：\n{res.get('error')}"))
                    return
                mode = res["mode"]
                broker = res.get("broker", "券商App截圖")
                items = res["items"]
                bid, pend_cnt = _save_child_batch(target_child, mode, broker, items)
                if mode == "realized":
                    mode_zh = f"【{target_child}】賣股已實現戰績 →《子女已實現與配息紀錄》"
                elif mode == "dividends":
                    mode_zh = f"【{target_child}】現金股利／配息入帳 →《子女已實現與配息紀錄》"
                else:
                    mode_zh = f"【{target_child}】現有庫存更新 →《子女金庫與持股》"
                body_rows = [("", f"來源：{broker}（共 {len(items)} 筆）", "#64748B"), ("---", "", "")]
                for it in items[:10]:
                    if mode == "realized":
                        dup = "⚠️重複 " if it.get("is_duplicate") else ""
                        pv = int(round(it.get("net_profit", 0)))
                        body_rows.append((f"{dup}{it.get('name')} ({it.get('shares',0):,}股)", f"{pv:+,} 元", "#059669" if pv >= 0 else "#E11D48"))
                    elif mode == "dividends":
                        dup = "⚠️重複 " if it.get("is_duplicate") else ""
                        dv = int(round(it.get("net_dividend", 0)))
                        sh_txt = f" ({it.get('shares',0):,}股)" if it.get("shares", 0) > 0 else ""
                        body_rows.append((f"{dup}{it.get('date','')} {it.get('name')}{sh_txt}", f"+{dv:,} 元", "#D97706"))
                    else:
                        body_rows.append((f"{it.get('name')} ({it.get('shares',0):,}股)", f"均價 {it.get('avg_cost',0):,.2f}", "#0F172A"))
                card = make_card(
                    f"{target_child}券商截圖辨識結果",
                    f"🤖 {mode_zh}",
                    "#4C1D95",
                    body_rows,
                    [
                        {"type": "message", "label": f"🚀 全部待確認一次寫入（共{pend_cnt}張圖）", "text": "小宇宙確認寫入全部", "color": "#7C3AED"},
                        {"type": "message", "label": "✅ 只寫入這一張", "text": f"小宇宙確認寫入|{bid}", "color": "#059669"},
                        {"type": "message", "label": "❌ 取消這一張", "text": f"小宇宙取消寫入|{bid}", "style": "secondary", "color": "#E2E8F0"},
                    ]
                )
                line_bot_api.push_message(uid, card)
            except Exception as ex:
                line_bot_api.push_message(uid, TextSendMessage(text=f"⚠️ 辨識異常：{ex}"))

        threading.Thread(target=_async_child_vision, daemon=True).start()
        return

    if role not in ("Sandy", "迎昕", "力宇"):
        line_bot_api.reply_message(event.reply_token, build_welcome_binding_card())
        return

    # 📸 收據／發票／水電瓦斯帳單：先立刻回覆，再由背景 AI 辨識後推送確認卡（避免 LINE 逾時）
    try:
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="📸 收到照片！AI 正在辨識收據／帳單，約 3～5 秒後回傳確認卡片…"))
    except Exception as re_err:
        logger.error(f"[Family] Reply receipt ack err: {re_err}")

    def _async_receipt():
        try:
            content = line_bot_api.get_message_content(event.message.id)
            img_bytes = b"".join(content.iter_content())
            img_hash = hashlib.sha1(img_bytes).hexdigest()[:16]

            # 同一張圖重複傳 → 提醒，不重複記帳
            ws_l = _ledger_ws()
            if ws_l:
                try:
                    if img_hash in ws_l.col_values(10):
                        line_bot_api.push_message(uid, TextSendMessage(text="🔁 這張收據已經記過囉，不會重複記帳！若要重記，請先到上一張確認卡按「撤銷這筆」。"))
                        return
                except Exception:
                    pass

            parsed = analyze_family_receipt(img_bytes)
            if not parsed.get("ok"):
                if parsed.get("error") == "no_key":
                    tip = "AI 辨識功能尚未啟用"
                else:
                    tip = "這次沒辨識成功"
                line_bot_api.push_message(uid, TextSendMessage(
                    text=f"⚠️ {tip}。\n沒關係，直接打字記帳最快：例如「全聯 850」「電費 1850」；沒有收據的支出，輸入「手動記帳」就能用網頁手填 ✏️"
                ))
                return
            if not parsed.get("is_receipt"):
                line_bot_api.push_message(uid, TextSendMessage(
                    text="📷 這張看起來不是收據或帳單，所以沒有記帳。\n如果是證照照片，請點「學習獎勵」送出申請喔 🏆"
                ))
                return

            category = parsed["category"]
            payer = default_payer(category, role)
            note_parts = []
            if is_mom_payer(payer) and role in ("迎昕", "力宇"):
                note_parts.append(f"{role}協助採買・刷媽媽卡" if category in ("全聯家庭食材", "日用品採買", "家庭聚餐") else f"{role}代為登記")
            else:
                note_parts.append("拍照 AI 辨識記帳")
            if parsed.get("period"):
                note_parts.append(f"計費期間 {parsed['period']}")
            rec = record_family_expense(
                parsed.get("date", ""), category, parsed["item"], parsed["amount"],
                payer, "｜".join(note_parts), role, img_hash,
            )
            if not rec.get("ok"):
                line_bot_api.push_message(uid, TextSendMessage(text=f"⚠️ 記帳失敗：{rec.get('error')}"))
                return
            line_bot_api.push_message(uid, build_expense_card(rec, role, "📸 AI 已自動記進家庭帳本"))
        except Exception as ex:
            logger.error(f"[Family] Receipt async error: {ex}")
            try:
                line_bot_api.push_message(uid, TextSendMessage(text="⚠️ 收據辨識發生問題，請直接打字記帳，例如：全聯 850；或輸入「手動記帳」手填。"))
            except Exception:
                pass

    threading.Thread(target=_async_receipt, daemon=True).start()


@handler.add(MessageEvent, message=AudioMessage)
def on_audio(event):
    if _is_dup(event.reply_token):
        return
    uid = event.source.user_id
    role = load_bindings().get(uid)
    if role not in ("Sandy", "迎昕", "力宇"):
        line_bot_api.reply_message(event.reply_token, build_welcome_binding_card())
        return
    try:
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="🎙️ 收到語音訊息！AI 正在聽寫並自動記進家庭帳本，約 2～3 秒後回傳確認卡片…"))
    except Exception as re_err:
        logger.error(f"[Family] Reply audio ack err: {re_err}")

    def _async_audio():
        try:
            content = line_bot_api.get_message_content(event.message.id)
            audio_bytes = b"".join(content.iter_content())
            parsed = analyze_family_audio(audio_bytes)
            if not parsed.get("ok") or not parsed.get("is_expense"):
                line_bot_api.push_message(uid, TextSendMessage(text="🎙️ 沒有聽出明確的記帳品項與金額，可直接打字「臭豆腐 180」或「全聯 850」1 秒入帳喔！"))
                return
            cat = parsed["category"]
            payer = default_payer(cat, role)
            note = f"{role}協助採買・刷媽媽卡" if (is_mom_payer(payer) and role in ("迎昕", "力宇")) else "LINE 語音 AI 記帳"
            rec = record_family_expense(tw_today(), cat, parsed["item"], parsed["amount"], payer, note, role)
            if rec.get("ok"):
                line_bot_api.push_message(uid, build_expense_card(rec, role, "🎙️ 語音 AI 已記進家庭帳本"))
            else:
                line_bot_api.push_message(uid, TextSendMessage(text=f"⚠️ 記帳失敗：{rec.get('error')}"))
        except Exception as ex:
            logger.error(f"[Family] Audio async error: {ex}")
            try:
                line_bot_api.push_message(uid, TextSendMessage(text="⚠️ 語音記帳發生問題，請直接打字「品項 金額」例如：臭豆腐 180"))
            except Exception:
                pass

    threading.Thread(target=_async_audio, daemon=True).start()


@handler.add(MessageEvent, message=TextMessage)
def on_text(event):
    if _is_dup(event.reply_token):
        return
    uid = event.source.user_id
    txt = (event.message.text or "").strip()
    bindings = load_bindings()
    role = bindings.get(uid)

    # 1. 身分綁定指令
    if txt in ("我是姊姊 迎昕", "我是迎昕", "綁定迎昕"):
        save_binding(uid, "迎昕", "姊姊 迎昕")
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text="✨ 歡迎迎昕加入「迎力(盈利)小宇宙」！\n你的專屬身分已綁定完成，現在點選下方六格圖文選單，就能隨時查看你的 0050 金庫、先存後花計算器與畢業學習獎勵倒數囉 💛")
        )
        return

    if txt in ("我是弟弟 力宇", "我是力宇", "綁定力宇"):
        save_binding(uid, "力宇", "弟弟 力宇")
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text="🚀 歡迎力宇加入「迎力(盈利)小宇宙」！\n你的專屬身分已綁定完成，現在點選下方六格圖文選單，就能查看你的 35 萬金庫、86.8 萬定期定額進度與先存後花計算器，加油 💪")
        )
        return

    if txt == "媽媽綁定說明":
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text="👑 請媽媽 Sandy 直接輸入：「我是媽媽 0225」即可完成管理員權限綁定並解鎖秘密愛心存摺！")
        )
        return

    if txt.startswith("我是媽媽") and MOM_PASSCODE in txt:
        save_binding(uid, "Sandy", "媽媽 Sandy")
        line_bot_api.reply_message(
            event.reply_token,
            make_card(
                "媽媽 Sandy 管理員綁定成功",
                "👑 歡迎媽媽 Sandy 登入總控台",
                "#881337",
                [
                    ("", "管理員權限已開啟！您可以同時檢視迎昕＆力宇的即時金庫、一鍵更新 0050 股數與現金，並管理僅限您可見的「🎁 媽媽秘密愛心存摺」。", "#1E293B"),
                ],
                [
                    {"type": "uri", "label": "🎁 開啟媽媽秘密愛心存摺＆更新股數", "uri": f"{BASE_URL}/family/mom_secret?key={ADMIN_KEY}", "color": "#BE123C"},
                    {"type": "uri", "label": "💰 檢視迎昕＆力宇金庫", "uri": f"{BASE_URL}/family/vault?role={urllib.parse.quote('迎昕')}&key={ADMIN_KEY}", "color": "#D97706"},
                ]
            )
        )
        return

    if txt in ("綁定", "切換身分", "重新綁定"):
        line_bot_api.reply_message(event.reply_token, build_welcome_binding_card())
        return

    # 若尚未綁定且輸入的不是公開六格指令，先溫柔引導綁定
    if not role and txt not in ("理財公約", "小宇宙公約", "公約"):
        line_bot_api.reply_message(event.reply_token, build_welcome_binding_card())
        return

    # 2. 六格圖文選單主指令
    if any(k in txt for k in ("我的成長金庫", "我的金庫", "複利成長", "金庫")):
        line_bot_api.reply_message(event.reply_token, build_vault_card(role))
        return

    if any(k in txt for k in ("薪水分配", "先存後花", "先存再花", "計算器", "領薪")):
        line_bot_api.reply_message(event.reply_token, build_calc_card(role))
        return

    if any(k in txt for k in ("學習獎勵", "進修基金", "證照")):
        line_bot_api.reply_message(event.reply_token, build_learning_card(role))
        return

    if any(k in txt for k in ("家庭透明帳本", "養家帳本", "汐止帳本", "家計", "透明帳本")):
        line_bot_api.reply_message(event.reply_token, build_home_ledger_card(role))
        return

    if any(k in txt for k in ("共同行事曆", "共同小目標", "行事曆", "小目標", "提案")):
        line_bot_api.reply_message(event.reply_token, build_goals_card(role))
        return

    if any(k in txt for k in ("家用回報", "回報與拍帳單", "回報", "拍帳單", "拍發票")):
        if txt == "怎麼拍帳單":
            line_bot_api.reply_message(
                event.reply_token,
                TextSendMessage(
                    text="📸【全聯／水電帳單 3 秒記帳法】\n\n方式一（最快！）：直接在聊天室打「品項 金額」\n例如：\n• 全聯 850\n• 買菜 620\n• 電費 1850\n• 水費 380\n• 日用品 450\n\n方式二：直接把發票或收據拍照傳進來，也可以點「🏡 家庭透明帳本」網頁登記喔！"
                )
            )
        else:
            line_bot_api.reply_message(event.reply_token, build_report_card(role))
        return

    if any(k in txt for k in ("家庭理財公約", "理財公約", "公約", "規則")):
        line_bot_api.reply_message(event.reply_token, build_charter_card())
        return

    # 3. 媽媽限定指令：秘密存摺 / 確認家用 / 孩子券商截圖 AI 記帳
    if role == "Sandy" and any(k in txt for k in ("記迎昕股票", "记迎昕股票", "迎昕股票", "記迎昕", "記力宇股票", "记力宇股票", "力宇股票", "記力宇")):
        target_child = "力宇" if "力宇" in txt else "迎昕"
        _set_child_stock_mode(uid, target_child, ttl_sec=600)
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(
                text=f"📸 已開啟【{target_child} 券商截圖 AI 記帳模式】（10 分鐘有效）！\n\n"
                     f"請直接把 {target_child} 帳戶的「庫存損益」、「已實現損益」或「股利／配息明細」截圖傳給我（可連傳多張）：\n"
                     f"• 傳完後滑到最後一張卡片點「🚀 全部待確認一次寫入」即可自動去重一次入帳！\n"
                     f"• 要切換對象可輸入「記力宇股票」或「記迎昕股票」，結束請輸入「退出記股票」（平時傳全聯收據不受影響）"
            )
        )
        return

    if role == "Sandy" and txt in ("退出記股票", "取消記股票", "結束記股票"):
        _clear_child_stock_mode(uid)
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 已關閉孩子券商截圖模式，恢復一般收據拍照記帳模式。"))
        return

    if role == "Sandy" and txt == "小宇宙確認寫入全部":
        batches = _pop_all_child_batches()
        if not batches:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 目前沒有待確認的截圖卡片（已全部寫入囉！）。"))
            return
        lines = []
        for b in batches:
            m_name = b["member"]
            if b["mode"] == "holdings":
                res = _commit_child_holdings(m_name, b["items"])
                if res.get("ok"):
                    lines.append(f"📦 【{m_name}】持股更新：更新 {res['updated']} 檔、新增 {res['added']} 檔")
            elif b["mode"] == "dividends":
                res = _commit_child_dividends(m_name, b["items"], broker=b.get("broker", "LINE截圖AI"))
                if res.get("ok"):
                    if res["added"] > 0:
                        lines.append(f"🎁 【{m_name}】配息入帳：新增 {res['added']} 筆（+{res['total_dividend']:,} 元）｜{'、'.join(res['names'][:6])}")
                    if res["skipped"] > 0:
                        lines.append(f"🛡️ 【{m_name}】自動跳過 {res['skipped']} 筆重複配息")
            else:
                res = _commit_child_realized(m_name, b["items"], broker=b.get("broker", "LINE截圖AI"))
                if res.get("ok"):
                    if res["added"] > 0:
                        lines.append(f"🏆 【{m_name}】賣股已實現：新增 {res['added']} 筆（{res['total_profit']:+,} 元）｜{'、'.join(res['names'][:6])}")
                    if res["skipped"] > 0:
                        lines.append(f"🛡️ 【{m_name}】自動跳過 {res['skipped']} 筆重複")
        msg = "\n".join(lines) if lines else "✅ 所有截圖皆已記過（0 筆新資料）！"
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=msg + "\n\n✨ 打開「我的成長金庫」就能看到最新含息真實報酬率！"))
        return

    if role == "Sandy" and txt.startswith("小宇宙確認寫入|"):
        bid = txt.split("|", 1)[1].strip()
        b = _pop_child_batch(bid)
        if not b:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✅ 這張卡片已經寫入過囉（不會重複記帳）！"))
            return
        m_name = b["member"]
        if b["mode"] == "holdings":
            res = _commit_child_holdings(m_name, b["items"])
            msg = f"📦 已更新【{m_name}】持股：更新 {res.get('updated',0)} 檔、新增 {res.get('added',0)} 檔！"
        elif b["mode"] == "dividends":
            res = _commit_child_dividends(m_name, b["items"], broker=b.get("broker", "LINE截圖AI"))
            if res.get("added", 0) == 0:
                msg = f"🛡️ 【{m_name}】這張卡片的配息紀錄都已記過囉，不會重複寫入！"
            else:
                msg = f"🎁 已寫入【{m_name}】現金股利 {res['added']} 筆（+{res['total_dividend']:,} 元）：{'、'.join(res['names'][:6])}"
        else:
            res = _commit_child_realized(m_name, b["items"], broker=b.get("broker", "LINE截圖AI"))
            if res.get("added", 0) == 0:
                msg = f"🛡️ 【{m_name}】這張卡片的紀錄都已記過囉，不會重複寫入！"
            else:
                msg = f"🏆 已寫入【{m_name}】賣股已實現 {res['added']} 筆（{res['total_profit']:+,} 元）：{'、'.join(res['names'][:6])}"
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=msg))
        return

    if role == "Sandy" and txt.startswith("小宇宙取消寫入|"):
        bid = txt.split("|", 1)[1].strip()
        _pop_child_batch(bid)
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="🗑️ 已取消此張截圖寫入。"))
        return

    if any(k in txt for k in ("秘密存摺", "隱藏帳本", "媽媽後台")):
        if role != "Sandy":
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text="✨ 請點選下方六格圖文選單使用迎力(盈利)小宇宙功能喔！"))
            return
        line_bot_api.reply_message(
            event.reply_token,
            make_card(
                "媽媽秘密愛心存摺",
                "🎁 媽媽秘密愛心存摺＆總控台",
                "#881337",
                [("", "僅限媽媽 Sandy 本人可見，包含孝親家用秘密回存統計與手機一鍵更新 0050 股數功能。", "#1E293B")],
                [{"type": "uri", "label": "🔐 立即開啟秘密存摺總控台", "uri": f"{BASE_URL}/family/mom_secret?key={ADMIN_KEY}", "color": "#BE123C"}]
            )
        )
        return

    if txt.startswith("確認家用|") and role == "Sandy":
        parts = txt.split("|")
        if len(parts) >= 3:
            rec_id, mode = parts[1].strip(), parts[2].strip()
            ok, detail = _confirm_checkin_record(rec_id, mode)
            if ok:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=detail))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"⚠️ 確認失敗：{detail}"))
            return

    # 4. 孩子一鍵回報本月家用已轉帳
    if txt == "我已轉帳本月家用":
        cfg = load_config()
        member = role if role in ("迎昕", "力宇") else "力宇"
        amt = cfg["liyu_home"] if member == "力宇" else (cfg["yingxin_home"] or cfg["full_big"])
        m = tw_month()
        rec_id = f"CHK-{m.replace('-','')}-{member}-{tw_now().strftime('%H%M%S')}"
        ws = get_ws("小宇宙_家用打卡與隱藏存摺")
        if ws:
            ws.append_row([rec_id, m, member, amt, "待媽媽確認", "", 0, "", ""], value_input_option="USER_ENTERED")
        # 計算歷史已確認月數
        done_cnt = sum(1 for c in load_checkins(False) if c["member"] == member and c["status"] == "已確認")
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(
                text=f"🙌 太棒了 {member}！已收到你 {m} 本月家用 NT$ {amt:,} 的轉帳回報！\n已通知媽媽 Sandy 確認，確認後就會點亮你本月「對家負責」紀錄（目前累積 {done_cnt} 個月 🔥），辛苦了！"
            )
        )
        # 推播通知媽媽 Sandy 一鍵確認（含秘密愛心回存按鈕！）
        notify_mom(make_card(
            f"{member}回報已轉帳本月家用",
            f"💸 {member}已轉帳 {m} 家用",
            "#881337",
            [
                ("成員", member, "#0F172A"),
                ("月份", m, "#334155"),
                ("公開家用金額", f"NT$ {amt:,}", "#D97706"),
                ("---", "", ""),
                ("", "請確認媽媽帳戶收到款項後，點選下方按鈕一鍵入帳（公開帶入透明帳本＋私下100%密存愛心存摺）：", "#475569"),
            ],
            [
                {"type": "message", "label": "🎁 已收足金額（入秘密存摺）", "text": f"確認家用|{rec_id}|secret", "color": "#BE123C"},
                {"type": "message", "label": "❌ 尚未收足金額（退回重填）", "text": f"確認家用|{rec_id}|reject", "style": "secondary", "color": "#E2E8F0"},
            ]
        ))
        return

    # 5. 一行字快速記帳（例如：全聯 850、水電 1200、買菜 630）
    if txt.startswith("撤銷記帳|") and role in ("Sandy", "迎昕", "力宇"):
        ok, msg = undo_family_expense(txt.split("|", 1)[1].strip(), role)
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text=msg if ok else f"⚠️ {msg}"))
        return

    if txt.startswith("改付款人|") and role in ("Sandy", "迎昕", "力宇"):
        ok, new_payer, rec = toggle_expense_payer(txt.split("|", 1)[1].strip(), role)
        if ok:
            line_bot_api.reply_message(event.reply_token, build_expense_card(rec, role, "🔁 已更新付款人"))
        else:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"⚠️ {new_payer}"))
        return

    if txt in ("手動記帳", "手动记帐", "記一筆", "手動記一筆", "沒有收據", "沒有發票") and role in ("Sandy", "迎昕", "力宇"):
        line_bot_api.reply_message(event.reply_token, make_card(
            "手動記帳",
            "✏️ 沒有收據？手動記一筆",
            "#064E3B",
            [("", "沒有收據或發票的支出，也可以在這裡手填金額、分類與日期，一樣會記進家庭透明帳本。", "#334155"),
             ("", "💡 也可以直接在聊天室打字：全聯 850、電費 1850、買菜 620", "#64748B")],
            [{"type": "uri", "label": "✏️ 開啟手動記帳表單", "uri": f"{BASE_URL}/family/home_ledger?role={urllib.parse.quote(role)}#manual", "color": "#059669"}],
        ))
        return

    m_exp = re.match(r"^([^\d\n]{1,22}?)\s*[:：]?\s*(\d{1,6})\s*(?:元|塊|NT)?[。！!？?]*$", txt)
    if m_exp and role in ("Sandy", "迎昕", "力宇"):
        item_name = m_exp.group(1).strip()
        amt = parse_int(m_exp.group(2), 0)
        if amt > 0 and item_name:
            cat = _guess_expense_category(item_name)
            payer = default_payer(cat, role)
            if is_mom_payer(payer) and role in ("迎昕", "力宇"):
                note = f"{role}協助採買・刷媽媽卡" if cat in ("全聯家庭食材", "日用品採買", "家庭聚餐") else f"{role}代為登記"
            else:
                note = "LINE 語音／快速記帳"
            rec = record_family_expense(tw_today(), cat, item_name, amt, payer, note, role)
            if rec.get("ok"):
                line_bot_api.reply_message(event.reply_token, build_expense_card(rec, role, "✅ 已記進家庭透明帳本"))
            else:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=f"⚠️ 記帳失敗：{rec.get('error')}"))
            return

    if role in ("Sandy", "迎昕", "力宇") and len(txt) <= 45 and re.search(r"[\d一二三四五六七八九十百千萬兩]", txt):
        nl_res = analyze_family_text_nl(txt)
        if nl_res.get("ok") and nl_res.get("is_expense"):
            cat = nl_res["category"]
            payer = default_payer(cat, role)
            note = f"{role}協助採買・刷媽媽卡" if (is_mom_payer(payer) and role in ("迎昕", "力宇")) else "LINE 語音 AI 記帳"
            rec = record_family_expense(tw_today(), cat, nl_res["item"], nl_res["amount"], payer, note, role)
            if rec.get("ok"):
                line_bot_api.reply_message(event.reply_token, build_expense_card(rec, role, "✅ AI 已聽懂並記進家庭帳本"))
                return

    # 預設友善指引
    line_bot_api.reply_message(
        event.reply_token,
        TextSendMessage(
            text="✨ 歡迎來到「迎力(盈利)小宇宙」！\n請點選下方六格圖文選單，或直接輸入：\n•「我的金庫」看 0050 即時市值與複利\n•「先存後花」開三桶金計算器\n•「全聯 850」1 秒記進養家公費帳本\n•「切換身分」重新選擇成員"
        )
    )


def _credit_child_self_save_to_vault(member, save_amt, month):
    """將孩子本月自存第一桶金加計入《小宇宙_子女金庫與持股》交割戶現金（待媽媽轉入元大證券戶配置滾利）"""
    if save_amt <= 0:
        return False, 0
    ws_h = get_ws("小宇宙_子女金庫與持股")
    if not ws_h:
        return False, 0
    rows = ws_h.get_all_values()
    for idx, r in enumerate(rows[1:], start=2):
        if len(r) < 5 or r[0].strip() != member:
            continue
        tk = r[2].strip()
        nm = r[3].strip()
        if tk == "CASH" or "現金" in nm:
            cur_cash = parse_int(r[4], 0)
            new_cash = cur_cash + save_amt
            ws_h.batch_update([
                {"range": f"E{idx}:F{idx}", "values": [[new_cash, new_cash]]},
                {"range": f"J{idx}", "values": [[f"實際交割戶餘額（含 {month} 自存第一桶金 +${save_amt:,}，待轉元大帳戶滾複利）"]]}
            ], value_input_option="USER_ENTERED")
            return True, new_cash
    return False, 0


def _confirm_checkin_record(rec_id, mode="secret"):
    ws = get_ws("小宇宙_家用打卡與隱藏存摺")
    if not ws:
        return False, "找不到打卡試算表"
    if ws.col_count < 11:
        ws.resize(cols=11)
    rows = ws.get_all_values()
    for idx, r in enumerate(rows[1:], start=2):
        if r and r[0].strip() == rec_id:
            r = r + [""] * (11 - len(r))
            if r[4].strip() == "已確認":
                return False, "這筆轉帳已經確認入帳過囉（系統防呆保護，不會重複加錢）！"
            month = r[1].strip()
            member = r[2].strip()
            pub_amt = parse_int(r[3], 0)
            save_amt = parse_int(r[9], 0)
            total_amt = pub_amt + save_amt
            user_note = r[10].strip()
            now_s = tw_now_str()

            if mode == "reject":
                ws.batch_update([
                    {"range": f"E{idx}:F{idx}", "values": [["未收足退回", now_s]]},
                    {"range": f"K{idx}", "values": [[f"媽媽帳戶尚未收足 NT$ {total_amt:,}，已退回請孩子確認"]]}
                ], value_input_option="USER_ENTERED")
                notify_member(
                    member,
                    f"⚠️ 媽媽剛剛核對銀行帳戶，尚未看到整筆 NT$ {total_amt:,} 入帳喔！\n\n"
                    f"📌 提醒：請將「第一桶存金 NT$ {save_amt:,} ＋ 第二桶家用 NT$ {pub_amt:,}」合併整筆先轉入【媽媽 Sandy 的銀行帳戶】，"
                    f"媽媽確認收足全額後，才會幫你把存金轉匯進證券戶買股滾複利喔！確認轉足後再重新回報一次 💛"
                )
                return True, f"⚠️ 已標記【未收足退回】（未入帳任何金額），並已發送 LINE 提醒 {member} 將整筆 NT$ {total_amt:,} 先轉入媽媽帳戶！"

            vault_ok, new_cash = (False, 0)
            if save_amt > 0:
                vault_ok, new_cash = _credit_child_self_save_to_vault(member, save_amt, month)

            if pub_amt > 0 and mode == "secret":
                secret_amt = pub_amt
                dest = "媽媽秘密愛心存摺（孝親回存）"
                note = "公開記家用抵扣開支，私下媽媽100%幫孩子偷偷存下來"
            elif pub_amt > 0:
                secret_amt = 0
                dest = "實際補貼汐止家用"
                note = "實際補貼汐止家庭開支"
            else:
                secret_amt = 0
                dest = "純自存第一桶金"
                note = "本月免家用・自存第一桶金入庫"

            pub_status_note = []
            if save_amt > 0:
                pub_status_note.append(f"存金+${save_amt:,}已入個人金庫")
            if pub_amt > 0:
                pub_status_note.append(f"家用+${pub_amt:,}已帶入透明帳本")
            if user_note:
                pub_status_note.append(user_note)

            ws.batch_update([
                {"range": f"E{idx}:I{idx}", "values": [["已確認", now_s, secret_amt, dest, note]]},
                {"range": f"K{idx}", "values": [["｜".join(pub_status_note)]]}
            ], value_input_option="USER_ENTERED")

            # 通知孩子（絕不提及隱藏存摺！）
            if save_amt > 0 and pub_amt > 0:
                child_msg = (
                    f"🎉 媽媽 Sandy 已對帳確認收到你 {month} 轉來的 NT$ {total_amt:,} 囉！\n"
                    f"• 🟦 第一桶存金 NT$ {save_amt:,}：已入帳你的「個人成長金庫」，媽媽會幫你轉入元大帳戶繼續滾複利 📈\n"
                    f"• 🟧 本月家用 NT$ {pub_amt:,}：已同步帶入「🏡 家庭透明帳本」點亮對家負責紀錄 ✅\n"
                    f"看著你一步步存下底氣又一起撐起這個家，媽媽超替你驕傲 💛"
                )
            elif save_amt > 0:
                child_msg = (
                    f"🎉 媽媽 Sandy 已確認收到你 {month} 自存的第一桶金 NT$ {save_amt:,}！\n"
                    f"已同步入帳你的「個人成長金庫」，媽媽會幫你轉入元大帳戶滾複利，繼續加油 💪"
                )
            else:
                child_msg = (
                    f"✅ 媽媽 Sandy 已確認收到你 {month} 的汐止家用 NT$ {pub_amt:,}，並已帶入「🏡 家庭透明帳本」！\n"
                    f"謝謝你一起承擔這個家的重量，你真的很棒 💛"
                )
            notify_member(member, child_msg)

            mom_lines = [f"✅ 已完成【{member}・{month}】一鍵連動入帳（共 NT$ {total_amt:,}）！"]
            if save_amt > 0:
                cash_tip = f"（目前金庫現金 NT$ {new_cash:,}）" if vault_ok else ""
                mom_lines.append(f"• 📈 個人成長金庫：已自動加計第一桶存金 +NT$ {save_amt:,}{cash_tip}，可轉入元大帳戶配置滾利")
            if pub_amt > 0:
                mom_lines.append(f"• 🏡 家庭透明帳本：已自動帶入 {member} 本月分攤 NT$ {pub_amt:,}（全家可見互相激勵）")
                if mode == "secret":
                    mom_lines.append(f"• 🎁 媽媽秘密愛心存摺：已悄悄幫 {member} 密存 +NT$ {secret_amt:,}")
            mom_lines.append(f"• 📲 已自動發送 LINE 確認通知給 {member} ✨")
            return True, "\n".join(mom_lines)
    return False, "找不到該筆打卡紀錄"


# ==================== Web 儀表板路由 ====================
@family_bp.route("/vault", methods=["GET"])
def page_vault():
    cfg = load_config()
    key = request.args.get("key", "")
    is_mom = (key == ADMIN_KEY)
    member = request.args.get("role", "迎昕")
    if member not in ("迎昕", "力宇"):
        member = "迎昕"
    holdings = load_holdings(member)
    profits = load_child_profits(member)
    mom_base = get_member_principal(cfg, member)
    summary = summarize_holdings(holdings, profits, mom_base)
    self_saved = max(0, summary["net_principal"] - mom_base)
    return render_template_string(
        VAULT_HTML,
        brand=cfg["brand"],
        cfg=cfg,
        member=member,
        holdings=holdings,
        profits=profits,
        summary=summary,
        mom_base=mom_base,
        self_saved=self_saved,
        is_mom=is_mom,
        admin_key=ADMIN_KEY if is_mom else "",
    )


@family_bp.route("/calculator", methods=["GET"])
def page_calculator():
    cfg = load_config()
    role = request.args.get("role", "力宇")
    return render_template_string(
        CALCULATOR_HTML,
        brand=cfg["brand"],
        cfg=cfg,
        role=role,
        cagr=cfg["cagr"],
    )


@family_bp.route("/learning", methods=["GET"])
def page_learning():
    cfg = load_config()
    role = request.args.get("role", "迎昕")
    records = load_learning()
    return render_template_string(
        LEARNING_HTML,
        brand=cfg["brand"],
        cfg=cfg,
        role=role,
        records=records,
    )


@family_bp.route("/home_ledger", methods=["GET"])
def page_home_ledger():
    cfg = load_config()
    role = request.args.get("role", "迎昕")
    req_m = request.args.get("month", tw_month())
    items, months = load_home_expenses(req_m)
    if req_m not in months:
        months.insert(0, req_m)
    total_cost = sum(i["amount"] for i in items)
    fixed_mortgage = sum(i["amount"] for i in items if i["category"] == "房屋貸款")
    fixed_mgmt = sum(i["amount"] for i in items if i["category"] == "社區管理費")
    fixed_total = fixed_mortgage + fixed_mgmt
    other_items = [i for i in items if i["category"] not in ("房屋貸款", "社區管理費")]
    mom_extra_items = [i for i in other_items if is_mom_payer(i["payer"])]
    yx_self_items = [i for i in other_items if i["payer"].strip() == "迎昕"]
    ly_self_items = [i for i in other_items if i["payer"].strip() == "力宇"]
    mom_extra_exp = sum(i["amount"] for i in mom_extra_items)
    yx_self_exp = sum(i["amount"] for i in yx_self_items)
    ly_self_exp = sum(i["amount"] for i in ly_self_items)
    # 嚴格僅讀公開欄位，絕不載入隱藏存摺
    checkins = [c for c in load_checkins(include_secret=False) if c["month"] == req_m and c["status"] == "已確認"]
    liyu_paid = sum(c["public_amt"] for c in checkins if c["member"] == "力宇")
    yingxin_paid = sum(c["public_amt"] for c in checkins if c["member"] == "迎昕")
    mom_share = max(0, total_cost - liyu_paid - yingxin_paid - yx_self_exp - ly_self_exp)
    mom_pct = round((mom_share / total_cost) * 100, 1) if total_cost > 0 else 100.0
    return render_template_string(
        HOME_LEDGER_HTML,
        brand=cfg["brand"],
        role=role,
        month=req_m,
        months=months,
        items=items,
        checkins=checkins,
        total_cost=total_cost,
        fixed_mortgage=fixed_mortgage,
        fixed_mgmt=fixed_mgmt,
        fixed_total=fixed_total,
        mom_extra_exp=mom_extra_exp,
        mom_extra_cnt=len(mom_extra_items),
        yx_assist_total=yingxin_paid + yx_self_exp,
        ly_assist_total=liyu_paid + ly_self_exp,
        mom_share=mom_share,
        mom_pct=mom_pct,
        liyu_paid=liyu_paid + ly_self_exp,
        liyu_status="✅ 已盡責分攤" if (liyu_paid + ly_self_exp) > 0 else (f"假日型 ${cfg['liyu_home']:,}" if cfg['liyu_home'] > 0 else "金額待討論"),
        yingxin_paid=yingxin_paid + yx_self_exp,
        yingxin_status="✅ 已盡責分攤" if (yingxin_paid + yx_self_exp) > 0 else "學生期免分攤✨",
    )


@family_bp.route("/charter", methods=["GET"])
def page_charter():
    cfg = load_config()
    return render_template_string(CHARTER_HTML, brand=cfg["brand"], cfg=cfg)


def _get_or_create_sign_ws():
    sh = get_sheet()
    if not sh:
        return None
    title = "小宇宙_家庭契約簽署紀錄"
    try:
        return sh.worksheet(title)
    except Exception:
        ws = sh.add_worksheet(title=title, rows=50, cols=6)
        ws.update(
            range_name="A1:F1",
            values=[["防偽簽署編號", "簽署人", "契約名稱", "簽署時間", "同意條款狀態", "備註"]],
            value_input_option="USER_ENTERED"
        )
        return ws


def load_contract_signatures():
    signed = {}
    ws = _get_or_create_sign_ws()
    if not ws:
        return signed
    try:
        for r in ws.get_all_values()[1:]:
            if len(r) >= 4 and r[1].strip():
                signed[r[1].strip()] = {
                    "cert_id": r[0].strip(),
                    "member": r[1].strip(),
                    "signed_at": r[3].strip(),
                }
    except Exception as e:
        logger.error(f"[Family] load_contract_signatures error: {e}")
    return signed


@family_bp.route("/sign", methods=["GET"])
def page_sign_contract():
    cfg = load_config()
    role = request.args.get("role", "迎昕")
    signed_map = load_contract_signatures()
    return render_template_string(
        SIGN_CONTRACT_HTML,
        brand=cfg["brand"],
        cfg=cfg,
        role=role,
        signed_map=signed_map,
    )


@family_bp.route("/api/sign_contract", methods=["POST"])
def api_sign_contract():
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "")).strip()
    if member not in ("Sandy", "迎昕", "力宇"):
        return jsonify({"ok": False, "error": "簽署人身分不正確"}), 400
    if not d.get("agreed"):
        return jsonify({"ok": False, "error": "請先勾選同意條款"}), 400
    ws = _get_or_create_sign_ws()
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    now_s = tw_now_str()
    cert_id = f"OKSIGN-FAM-{tw_now().strftime('%Y%m%d-%H%M%S')}"
    ws.append_row(
        [cert_id, member, "迎力(盈利)小宇宙｜附條件家庭理財贈與與代管契約", now_s, "已親簽同意（含禁止擅自動用條款）", "手機 OKSIGN 電子親簽"],
        value_input_option="USER_ENTERED"
    )
    if member in ("迎昕", "力宇"):
        notify_mom(TextSendMessage(
            text=f"✍️ 【OKSIGN 家庭契約簽署完成！】\n• 簽署人：{member}\n• 契約：附條件家庭理財贈與與代管契約\n• 簽署時間：{now_s}\n• 防偽編號：{cert_id}\n\n可至小宇宙「家庭理財公約 → OKSIGN」檢視三方簽署狀態 💛"
        ))
    return jsonify({"ok": True, "cert_id": cert_id, "signed_at": now_s})


# ==================== 媽媽專屬秘密愛心存摺與總控台（STRICT AUTH）====================
@family_bp.route("/mom_secret", methods=["GET"])
def page_mom_secret():
    if request.args.get("key", "") != ADMIN_KEY:
        abort(403)
    cfg = load_config()
    checkins = list(reversed(load_checkins(include_secret=True)))
    # 迎力小宇宙自 2027/01/01 正式啟動，預設統計年度自 2027 起算
    default_yr = str(max(int(tw_now().strftime("%Y")), 2027))
    years_set = {default_yr}
    for c in checkins:
        if len(c.get("month", "")) >= 4 and c["month"][:4].isdigit():
            years_set.add(c["month"][:4])
    years = sorted(years_set, reverse=True)
    sel_year = request.args.get("year", default_yr).strip()
    if sel_year not in years_set:
        sel_year = default_yr

    yr_confirmed = [c for c in checkins if c["status"] == "已確認" and c.get("month", "").startswith(sel_year)]
    yr_returned = [c for c in checkins if c["status"] == "年度回饋已匯回" and c.get("month", "").startswith(sel_year)]
    year_yx = sum(c["secret_amt"] for c in yr_confirmed if c["member"] == "迎昕")
    year_ly = sum(c["secret_amt"] for c in yr_confirmed if c["member"] == "力宇")
    ret_yx = sum(abs(c["secret_amt"]) for c in yr_returned if c["member"] == "迎昕")
    ret_ly = sum(abs(c["secret_amt"]) for c in yr_returned if c["member"] == "力宇")
    rem_yx = max(0, year_yx - ret_yx)
    rem_ly = max(0, year_ly - ret_ly)
    yx_months = len({c["month"] for c in yr_confirmed if c["member"] == "迎昕" and c["public_amt"] > 0})
    ly_months = len({c["month"] for c in yr_confirmed if c["member"] == "力宇" and c["public_amt"] > 0})

    secret_yx = max(0, sum(c["secret_amt"] for c in checkins if c["member"] == "迎昕" and c["status"] in ("已確認", "年度回饋已匯回")))
    secret_ly = max(0, sum(c["secret_amt"] for c in checkins if c["member"] == "力宇" and c["status"] in ("已確認", "年度回饋已匯回")))
    holdings = load_holdings()
    pending_learning = [r for r in load_learning() if r["status"] == "待審核"]
    return render_template_string(
        MOM_SECRET_HTML,
        brand=cfg["brand"],
        cfg=cfg,
        admin_key=ADMIN_KEY,
        checkins=checkins,
        sel_year=sel_year,
        years=years,
        year_yx=year_yx,
        year_ly=year_ly,
        year_total=year_yx + year_ly,
        ret_yx=ret_yx,
        ret_ly=ret_ly,
        rem_yx=rem_yx,
        rem_ly=rem_ly,
        yx_months=yx_months,
        ly_months=ly_months,
        secret_yx=secret_yx,
        secret_ly=secret_ly,
        secret_total=secret_yx + secret_ly,
        holdings=holdings,
        pending_learning=pending_learning,
    )


# ==================== JSON APIs ====================
@family_bp.route("/api/cert_img/<pic_id>", methods=["GET"])
def api_cert_img(pic_id):
    data = load_cloud_image(pic_id)
    if not data:
        abort(404)
    from flask import Response
    return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@family_bp.route("/api/learning_vision", methods=["POST"])
def api_learning_vision():
    f_img = request.files.get("image")
    if not f_img:
        return jsonify({"ok": False, "error": "請選擇或拍攝證照照片"}), 400
    raw = f_img.read()
    if not raw:
        return jsonify({"ok": False, "error": "圖片內容為空"}), 400
    pic_id, _ = save_cloud_image(raw, prefix="CERT")
    img_url = f"{BASE_URL}/family/api/cert_img/{pic_id}" if pic_id else ""
    res = analyze_learning_cert(raw)
    if not res.get("ok"):
        return jsonify({"ok": True, "pic_id": pic_id, "img_url": img_url, "ai_ok": False, "error": res.get("error", "AI 辨識失敗，請手動填寫名稱")})
    return jsonify({
        "ok": True,
        "ai_ok": True,
        "pic_id": pic_id,
        "img_url": img_url,
        "title": res["title"],
        "category": res["category"],
        "suggest_amt": res["suggest_amt"],
        "summary": res.get("summary", ""),
    })


@family_bp.route("/api/learning_apply", methods=["POST"])
def api_learning_apply():
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "迎昕")).strip()
    if member not in ("迎昕", "力宇"):
        member = "迎昕"
    category = str(d.get("category", "證照進修")).strip()
    title = str(d.get("title", "")).strip()
    amt = parse_int(d.get("amount", 0), 0)
    pic_id = str(d.get("pic_id", "")).strip()
    if not title:
        return jsonify({"ok": False, "error": "請填寫項目名稱"}), 400
    ws = get_ws("小宇宙_學習獎勵紀錄")
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    if ws.col_count < 11:
        ws.resize(cols=11)
    hdr = ws.row_values(1)
    if len(hdr) < 11 or not hdr[9].strip():
        ws.update(range_name="J1:K1", values=[["證照圖片ID", "媽媽鼓勵的話"]], value_input_option="USER_ENTERED")
    req_id = f"LRN-{tw_now().strftime('%m%d%H%M%S')}"
    ws.append_row([req_id, tw_today(), member, category, title, amt, "待審核", 0, "孩子線上申請", pic_id, ""], value_input_option="USER_ENTERED")

    hero_url = f"{BASE_URL}/family/api/cert_img/{pic_id}" if pic_id else None
    # 公開分享喜悅給全家人（媽媽、迎昕、力宇）
    notify_all_family(make_card(
        f"{member}分享學習成果：{title}",
        f"📸 {member}分享了新的學習成果！",
        "#7C2D12",
        [
            ("🌟 主角", member, "#0F172A"),
            ("🏷️ 類別", category, "#334155"),
            ("🏆 項目", title, "#D97706"),
            ("💰 參考獎勵", f"NT$ {amt:,}", "#059669"),
            ("", "大家一起在榮譽牆為他／她喝采！👏", "#64748B"),
        ],
        [
            {"type": "uri", "label": "🏆 查看公開學習榮譽牆", "uri": f"{BASE_URL}/family/learning?role={urllib.parse.quote(member)}", "color": "#D97706"}
        ],
        hero_url=hero_url,
    ), exclude_roles=["Sandy"])

    # 給媽媽的卡片附帶一鍵前往審核與寫鼓勵的話
    notify_mom(make_card(
        f"{member}申請學習獎勵：{title}",
        f"🏆 {member}提出學習獎勵申請",
        "#7C2D12",
        [
            ("申請人", member, "#0F172A"),
            ("類別", category, "#334155"),
            ("項目", title, "#D97706"),
            ("參考金額", f"NT$ {amt:,}", "#059669"),
            ("", "已同步分享至全家榮譽牆；請前往核定金額並寫下給孩子的鼓勵話語 💌", "#64748B"),
        ],
        [
            {"type": "uri", "label": "✅ 前往審核並寫鼓勵的話", "uri": f"{BASE_URL}/family/mom_secret?key={ADMIN_KEY}", "color": "#059669"},
            {"type": "uri", "label": "🏆 查看公開榮譽牆", "uri": f"{BASE_URL}/family/learning?role=Sandy", "color": "#D97706"},
        ],
        hero_url=hero_url,
    ))
    return jsonify({"ok": True, "id": req_id})


@family_bp.route("/api/add_expense", methods=["POST"])
def api_add_expense():
    d = request.get_json(silent=True) or {}
    category = str(d.get("category", EXP_GROCERY)).strip()
    if category not in EXPENSE_CATEGORIES:
        category = "其他家用"
    item = str(d.get("item", category)).strip() or category
    amount = parse_int(d.get("amount", 0), 0)
    payer = str(d.get("payer", "媽媽 Sandy")).strip() or "媽媽 Sandy"
    recorder = str(d.get("recorder", "")).strip()
    if recorder not in ("Sandy", "迎昕", "力宇"):
        recorder = "迎昕" if "迎昕" in payer else ("力宇" if "力宇" in payer else "Sandy")
    date_str = str(d.get("date", "")).strip() or tw_today()
    if amount <= 0:
        return jsonify({"ok": False, "error": "金額須大於 0"}), 400
    if is_mom_payer(payer) and recorder in ("迎昕", "力宇"):
        note = f"{recorder}協助採買・刷媽媽卡" if category in ("全聯家庭食材", "日用品採買", "家庭聚餐") else f"{recorder}代為登記"
    else:
        note = "網頁手動登記（無收據亦可）"
    rec = record_family_expense(date_str, category, item, amount, payer, note, recorder)
    if not rec.get("ok"):
        return jsonify(rec), 500
    return jsonify({"ok": True, "id": rec["id"]})


@family_bp.route("/api/calc_transfer_notify", methods=["POST"])
def api_calc_transfer_notify():
    """孩子於『先存後花計算器』確認轉帳（第一桶存金＋第二桶家用）後，一鍵回報通知媽媽對帳"""
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "")).strip()
    if member not in ("迎昕", "力宇"):
        return jsonify({"ok": False, "error": "請選擇正確的家庭成員身分"}), 400
    save_amt = max(0, parse_int(d.get("save_amt", 0), 0))
    home_amt = max(0, parse_int(d.get("home_amt", 0), 0))
    total_amt = save_amt + home_amt
    note = ""
    if total_amt <= 0:
        return jsonify({"ok": False, "error": "轉帳總金額須大於 0 元"}), 400

    ws = get_ws("小宇宙_家用打卡與隱藏存摺")
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    if ws.col_count < 11:
        ws.resize(cols=11)
    hdr = ws.row_values(1)
    if len(hdr) < 11 or not hdr[9].strip():
        ws.update(range_name="J1:K1", values=[["自存第一桶金", "公開備註與入庫狀態"]], value_input_option="USER_ENTERED")

    m = tw_month()
    rec_id = f"TRN-{m.replace('-','')}-{member}-{tw_now().strftime('%H%M%S')}"
    ws.append_row(
        [rec_id, m, member, home_amt, "待媽媽確認", "", 0, "", "", save_amt, note],
        value_input_option="USER_ENTERED"
    )

    body_rows = [
        ("成員／月份", f"{member}（{m}）", "#0F172A"),
        ("💰 媽媽帳戶應收總額", f"NT$ {total_amt:,}", "#BE123C"),
        ("🟦 第一桶（投資存金）", f"NT$ {save_amt:,}（收齊後代轉證券戶）", "#0284C7"),
        ("🟧 第二桶（汐止家用）", f"NT$ {home_amt:,}（帶入透明開支）", "#D97706"),
    ]
    if note:
        body_rows.append(("📝 轉帳備註", note, "#475569"))
    body_rows.extend([
        ("---", "", ""),
        ("", f"請先打開【媽媽自己的銀行帳戶】確認已收到整筆 NT$ {total_amt:,} 後再按確認（若未收足可點退回）：", "#475569"),
    ])

    if home_amt > 0:
        btns = [
            {"type": "message", "label": "🎁 已收足（入庫＋入秘密存摺）", "text": f"確認家用|{rec_id}|secret", "color": "#BE123C"},
            {"type": "message", "label": "❌ 尚未收足金額（退回重填）", "text": f"確認家用|{rec_id}|reject", "style": "secondary", "color": "#E2E8F0"},
        ]
    else:
        btns = [
            {"type": "message", "label": "🎁 已收足（存金入帳金庫）", "text": f"確認家用|{rec_id}|secret", "color": "#BE123C"},
            {"type": "message", "label": "❌ 尚未收足金額（退回重填）", "text": f"確認家用|{rec_id}|reject", "style": "secondary", "color": "#E2E8F0"},
        ]

    notify_mom(make_card(
        f"{member}回報已轉帳 NT$ {total_amt:,}（存金 ${save_amt:,}＋家用 ${home_amt:,}）",
        f"💸 {member}已轉帳 NT$ {total_amt:,}",
        "#881337",
        body_rows,
        btns
    ))
    return jsonify({"ok": True, "id": rec_id, "total_amt": total_amt})


@family_bp.route("/api/mom_confirm_checkin", methods=["POST"])
def api_mom_confirm_checkin():
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    ok, msg = _confirm_checkin_record(str(d.get("id", "")), str(d.get("mode", "secret")))
    return jsonify({"ok": ok, "message": msg})


@family_bp.route("/api/mom_add_secret", methods=["POST"])
def api_mom_add_secret():
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "力宇")).strip()
    amt = parse_int(d.get("amount", 0), 0)
    note = str(d.get("note", "媽媽秘密幫你回存")).strip()
    if amt <= 0:
        return jsonify({"ok": False, "error": "金額無效"}), 400
    ws = get_ws("小宇宙_家用打卡與隱藏存摺")
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    m = tw_month()
    rec_id = f"CHK-{m.replace('-','')}-{member}-{tw_now().strftime('%H%M%S')}"
    ws.append_row([rec_id, m, member, amt, "已確認", tw_now_str(), amt, "媽媽秘密愛心存摺（孝親回存）", note], value_input_option="USER_ENTERED")
    return jsonify({"ok": True, "id": rec_id})


@family_bp.route("/api/mom_annual_bonus_return", methods=["POST"])
def api_mom_annual_bonus_return():
    """媽媽一年一度將秘密愛心存摺累積金額（或加碼獎勵金）匯回孩子證券交割戶，自動連動增加股票帳戶現金餘額"""
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "力宇")).strip()
    if member not in ("迎昕", "力宇"):
        return jsonify({"ok": False, "error": "成員不正確"}), 400
    year = str(d.get("year", tw_now().strftime("%Y"))).strip() or tw_now().strftime("%Y")
    amt = parse_int(d.get("amount", 0), 0)
    note = str(d.get("note", "")).strip()
    send_line = bool(d.get("notify_line", True))
    if amt <= 0:
        return jsonify({"ok": False, "error": "請輸入大於 0 元的匯回獎勵金金額"}), 400

    # 1. 連動加計該成員在《小宇宙_子女金庫與持股》的證券交割戶現金餘額
    ws_h = get_ws("小宇宙_子女金庫與持股")
    if not ws_h:
        return jsonify({"ok": False, "error": "找不到子女金庫與持股分頁"}), 500
    new_cash = 0
    found_cash = False
    for idx, r in enumerate(ws_h.get_all_values()[1:], start=2):
        if len(r) >= 5 and r[0].strip() == member and (r[2].strip() == "CASH" or "現金" in r[3].strip()):
            cur_cash = parse_int(r[4], 0)
            new_cash = cur_cash + amt
            ws_h.batch_update([
                {"range": f"E{idx}:F{idx}", "values": [[new_cash, new_cash]]},
                {"range": f"J{idx}", "values": [[f"實際交割戶餘額（含 {year} 年度責任回饋獎勵金 +${amt:,} 入帳！）"]]}
            ], value_input_option="USER_ENTERED")
            found_cash = True
            break
    if not found_cash:
        return jsonify({"ok": False, "error": f"找不到 {member} 的交割戶現金列"}), 404

    # 2. 在《小宇宙_家用打卡與隱藏存摺》記下年度匯回結算紀錄（secret_amt 記負值沖銷待撥餘額，但保留達成月數）
    ws_c = get_ws("小宇宙_家用打卡與隱藏存摺")
    if ws_c:
        if ws_c.col_count < 11:
            ws_c.resize(cols=11)
        rec_id = f"RET-{year}-{member}-{tw_now().strftime('%H%M%S')}"
        ws_c.append_row([
            rec_id,
            f"{year}-年度回饋",
            member,
            0,
            "年度回饋已匯回",
            tw_now_str(),
            -amt,
            "已匯回孩子證券交割戶",
            note or f"{year}年度秘密存摺回饋獎勵金",
            0,
            f"{year}年度回饋金 +${amt:,} 已連動加入證券交割戶現金"
        ], value_input_option="USER_ENTERED")

    # 3. 選配發送 1 對 1 驚喜紅包卡片給孩子，並同步推播一張同款預覽卡片到媽媽 Sandy 的 LINE！
    bless_txt = note or "過去這一年你準時對家負責分攤的家用，媽媽其實捨不得花，全部幫你悄悄存下來了 ❤️"
    if send_line:
        bonus_card = make_card(
            f"🧧 {year} 年度責任回饋驚喜紅包 NT$ {amt:,}",
            f"🧧 媽媽的 {year} 年度驚喜紅包！",
            "#881337",
            [
                ("獲獎成員", f"親愛的 {member}", "#0F172A"),
                ("🧧 年度匯回獎勵金", f"+NT$ {amt:,}", "#BE123C"),
                ("💰 最新證券戶現金", f"NT$ {new_cash:,}", "#059669"),
                ("---", "", ""),
                ("", f"💌 媽媽給你的驚喜祝福：\n「{bless_txt}」", "#9F1239"),
                ("---", "", ""),
                ("", "✨ 這筆錢媽媽已直接匯回你的證券交割戶，繼續幫你買 ETF 滾複利邁向財務自由！", "#475569"),
            ],
            [
                {"type": "uri", "label": "💰 開啟我的成長金庫查看最新餘額", "uri": f"{BASE_URL}/family/vault?role={urllib.parse.quote(member)}", "color": "#BE123C"},
            ]
        )
        sent_child = notify_member(member, bonus_card)
        # 同步發送同款卡片到媽媽自己的 LINE，讓媽媽即時看見驚喜卡片與祝福字句彈出！
        notify_mom(bonus_card)
    else:
        sent_child = 0

    return jsonify({
        "ok": True,
        "member": member,
        "year": year,
        "amount": amt,
        "new_cash": new_cash,
        "bless": bless_txt,
        "sent_child": sent_child,
        "sent_mom_preview": send_line,
    })


@family_bp.route("/api/mom_update_holding", methods=["POST"])
def api_mom_update_holding():
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    row = parse_int(d.get("row", 0), 0)
    shares = parse_num(d.get("shares", 0), 0)
    cost = parse_int(d.get("cost", 0), 0)
    if row < 2:
        return jsonify({"ok": False, "error": "列號錯誤"}), 400
    ws = get_ws("小宇宙_子女金庫與持股")
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    ws.update(values=[[shares, cost]], range_name=f"E{row}:F{row}", value_input_option="USER_ENTERED")
    ws.update(values=[[f"媽媽已於 {tw_today()} 更新實際數值"]], range_name=f"J{row}", value_input_option="USER_ENTERED")
    return jsonify({"ok": True})


@family_bp.route("/api/mom_update_dca", methods=["POST"])
def api_mom_update_dca():
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    delta = parse_int(d.get("delta", 1), 1)
    ws = get_ws("小宇宙_成員與設定")
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    rows = ws.get_all_values()
    for idx, r in enumerate(rows[1:], start=2):
        if r and r[0].strip() == "力宇起跑已完成期數":
            new_done = max(0, min(48, parse_int(r[1], 1) + delta))
            ws.update(values=[[new_done]], range_name=f"B{idx}", value_input_option="USER_ENTERED")
            return jsonify({"ok": True, "done": new_done})
    return jsonify({"ok": False, "error": "找不到設定列"}), 404


@family_bp.route("/api/mom_approve_learning", methods=["POST"])
def api_mom_approve_learning():
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    req_id = str(d.get("id", "")).strip()
    amt = parse_int(d.get("amount", 0), 0)
    encouragement = str(d.get("encouragement", "")).strip() or "謝謝你一直這麼努力學習，媽媽超以你為榮！繼續加油 🏆"
    ws = get_ws("小宇宙_學習獎勵紀錄")
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    if ws.col_count < 11:
        ws.resize(cols=11)
    rows = ws.get_all_values()
    for idx, r in enumerate(rows[1:], start=2):
        if r and r[0].strip() == req_id:
            r = r + [""] * (11 - len(r))
            member = r[2].strip()
            title = r[4].strip()
            pic_id = r[9].strip()

            # 1. 連動加計該孩子《小宇宙_子女金庫與持股》的證券交割戶現金餘額
            new_cash = 0
            cash_linked = False
            if amt > 0:
                ws_h = get_ws("小宇宙_子女金庫與持股")
                if ws_h:
                    for h_idx, hr in enumerate(ws_h.get_all_values()[1:], start=2):
                        if len(hr) >= 5 and hr[0].strip() == member and (hr[2].strip() == "CASH" or "現金" in hr[3].strip()):
                            new_cash = parse_int(hr[4], 0) + amt
                            ws_h.batch_update([
                                {"range": f"E{h_idx}:F{h_idx}", "values": [[new_cash, new_cash]]},
                                {"range": f"J{h_idx}", "values": [[f"實際交割戶餘額（含學習獎勵「{title}」+${amt:,} 入帳！）"]]},
                            ], value_input_option="USER_ENTERED")
                            cash_linked = True
                            break

            # 2. 更新《小宇宙_學習獎勵紀錄》
            ws.update(
                values=[["已核發", amt, f"媽媽 Sandy 於 {tw_today()} 核准發放 🎉", pic_id, encouragement]],
                range_name=f"G{idx}:K{idx}",
                value_input_option="USER_ENTERED",
            )

            # 3. 推播全家三人同賀卡片（含證照圖＋核定金額＋媽媽的話）
            hero_url = f"{BASE_URL}/family/api/cert_img/{pic_id}" if pic_id else None
            cheer_card = make_card(
                f"🎉 恭喜 {member} 獲得學習獎勵 NT$ {amt:,}！",
                f"🏆 全家同賀・{member} 學習獎勵核發！",
                "#7C2D12",
                [
                    ("🌟 獲獎成員", member, "#0F172A"),
                    ("📜 學習項目", title, "#D97706"),
                    ("💰 核發獎金", f"NT$ {amt:,}（已入投資戶現金）" if cash_linked else f"NT$ {amt:,}", "#059669"),
                    ("---", "", ""),
                    ("", f"💌 媽媽 Sandy 的鼓勵：\n「{encouragement}」", "#7C2D12"),
                ],
                [
                    {"type": "uri", "label": "🏆 查看公開學習榮譽牆", "uri": f"{BASE_URL}/family/learning?role={urllib.parse.quote(member)}", "color": "#D97706"},
                ],
                hero_url=hero_url,
            )
            sent_cnt = notify_all_family(cheer_card)
            return jsonify({"ok": True, "member": member, "amount": amt, "new_cash": new_cash, "cash_linked": cash_linked, "sent_cnt": sent_cnt})
    return jsonify({"ok": False, "error": "找不到申請紀錄"}), 404


@family_bp.route("/api/mom_add_child_profit", methods=["POST"])
def api_mom_add_child_profit():
    """媽媽一鍵新增孩子的『賣股已實現獲利』或『ETF 配息』紀錄"""
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "迎昕")).strip()
    rec_type = str(d.get("type", "賣股已實現")).strip()
    dt = str(d.get("date", tw_today())).strip() or tw_today()
    code = str(d.get("code", "")).strip()
    name = str(d.get("name", "")).strip() or code
    shares = parse_int(d.get("shares", 0), 0)
    cost = parse_int(d.get("cost", 0), 0)
    amount = parse_int(d.get("amount", 0), 0)
    note = str(d.get("note", "")).strip()
    if not name or amount == 0:
        return jsonify({"ok": False, "error": "請填寫標的名稱與金額"}), 400
    ws = get_ws("小宇宙_子女已實現與配息紀錄")
    if not ws:
        return jsonify({"ok": False, "error": "找不到小宇宙_子女已實現與配息紀錄分頁"}), 500
    rows = ws.get_all_values()
    next_r = 2
    for idx in range(1, len(rows)):
        if len(rows[idx]) >= 5 and rows[idx][4].strip():
            next_r = idx + 2
    ws.update(
        range_name=f"A{next_r}:J{next_r}",
        values=[[dt, member, rec_type, f"'{code}" if code else "", name, shares, cost, amount, f'=IF(OR(G{next_r}="",G{next_r}=0,H{next_r}=""),"",H{next_r}/G{next_r})', note]],
        value_input_option="USER_ENTERED"
    )
    return jsonify({"ok": True, "row": next_r})


@family_bp.route("/api/mom_vision_parse", methods=["POST"])
def api_mom_vision_parse():
    """媽媽總控台：Gemini 視覺 AI 辨識孩子（迎昕/力宇）券商截圖"""
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    member = request.form.get("member", "迎昕").strip()
    files = request.files.getlist("images")
    if not files:
        return jsonify({"ok": False, "error": "請選擇至少 1 張截圖"}), 400
    prof = load_child_profits(member)
    existing_r = [
        {"date": x["date"], "code": x["code"], "name": x["name"], "shares": x["shares"], "net_profit": x["amount"]}
        for x in prof.get("realized_list", [])
    ]
    existing_d = prof.get("dividend_list", [])
    merged, errors = [], []
    mode, broker = None, "券商App截圖"
    for f in files:
        b = f.read()
        if not b:
            continue
        res = stock_vision.parse_broker_screenshot(
            b, mime_type=f.mimetype or "image/jpeg",
            existing_realized=existing_r, allow_dividends=True, existing_dividends=existing_d
        )
        if res.get("ok"):
            if not mode:
                mode = res["mode"]
            if res.get("broker"):
                broker = res["broker"]
            merged.extend(res.get("items", []))
        else:
            errors.append(res.get("error", "辨識失敗"))
    if not merged:
        return jsonify({"ok": False, "error": "；".join(errors) or "未辨識到股票明細"}), 400
    return jsonify({"ok": True, "member": member, "mode": mode or "realized", "broker": broker, "items": merged})


@family_bp.route("/api/mom_vision_commit", methods=["POST"])
def api_mom_vision_commit():
    """媽媽總控台：確認寫入孩子券商截圖辨識結果"""
    if request.args.get("key", "") != ADMIN_KEY:
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "迎昕")).strip()
    mode = str(d.get("mode", "realized")).strip()
    broker = str(d.get("broker", "AI截圖")).strip()
    items = d.get("items") or []
    if not items:
        return jsonify({"ok": False, "error": "沒有可寫入項目"}), 400
    if mode == "holdings":
        res = _commit_child_holdings(member, items)
    elif mode == "dividends":
        res = _commit_child_dividends(member, items, broker=broker)
    else:
        res = _commit_child_realized(member, items, broker=broker)
    return jsonify(res), (200 if res.get("ok") else 500)


@family_bp.route("/api/sync_prices", methods=["POST"])
def api_family_sync_prices():
    """手動一鍵強制刷新《小宇宙_子女金庫與持股》所有上市＋上櫃即時現價"""
    res = _maybe_auto_sync_sheet_prices(force=True) or {"ok": False, "error": "同步失敗"}
    return jsonify(res), (200 if res.get("ok") else 500)


# ==================== 第 5 格：共同行事曆及小目標提案板 ====================
@family_bp.route("/goals", methods=["GET"])
def page_goals():
    cfg = load_config()
    role = request.args.get("role", "迎昕")
    if role not in ("Sandy", "迎昕", "力宇"):
        role = "迎昕"
    req_m = request.args.get("month", tw_month())
    if not re.match(r"^\d{4}-\d{2}$", req_m):
        req_m = tw_month()

    import calendar as _cal
    y, mo = map(int, req_m.split("-"))
    first_wd, num_days = _cal.monthrange(y, mo)
    # 週日起算偏移 (Sunday=0 .. Saturday=6)
    lead_blanks = (first_wd + 1) % 7
    sh = get_sheet()
    all_events = gc_mod.load_calendar_events(sh)
    month_events = [e for e in all_events if e["date"].startswith(req_m)]
    ev_by_day = {}
    for e in month_events:
        ev_by_day.setdefault(e["date"], []).append(e)
    free_info = gc_mod.compute_free_days(month_events, req_m)
    all_free_set = set(free_info["all_day"])
    day_free_set = set(free_info["daytime"])

    cal_cells = [None] * lead_blanks
    for d in range(1, num_days + 1):
        ds = f"{req_m}-{d:02d}"
        cal_cells.append({
            "day": d,
            "date": ds,
            "events": ev_by_day.get(ds, []),
            "is_all_free": ds in all_free_set,
            "is_day_free": ds in day_free_set,
        })

    # 月份切換選項（當月前後各 3 個月 + 2027/01~03）
    m_opts = set()
    cur_y, cur_m = map(int, tw_month().split("-"))
    for delta in range(-1, 6):
        ny = cur_y + (cur_m - 1 + delta) // 12
        nm = (cur_m - 1 + delta) % 12 + 1
        m_opts.add(f"{ny}-{nm:02d}")
    m_opts.add(req_m)
    months = sorted(m_opts)

    goals = gc_mod.load_goals(sh, parse_int)
    # 為每個提案檢查目標日期是否與行事曆衝突
    for g in goals:
        td = g.get("target_date", "")
        g["conflicts"] = ev_by_day.get(td, []) if td and td.startswith(req_m) else [e for e in all_events if td and e["date"] == td and e["category"] in gc_mod.BUSY_CATEGORIES]

    return render_template_string(
        GOALS_HTML,
        brand=cfg["brand"],
        role=role,
        month=req_m,
        months=months,
        cal_cells=cal_cells,
        month_events=month_events,
        free_info=free_info,
        cal_categories=gc_mod.CAL_CATEGORIES,
        goals=goals,
    )


@family_bp.route("/api/calendar_vision", methods=["POST"])
def api_calendar_vision():
    f_img = request.files.get("image")
    if not f_img:
        return jsonify({"ok": False, "error": "請選擇班表或行事曆截圖"}), 400
    raw = f_img.read()
    default_ym = request.form.get("month", tw_month()).strip() or tw_month()
    res = gc_mod.analyze_schedule_screenshot(raw, GEMINI_API_KEY, default_ym, mime_type=f_img.mimetype or "image/jpeg")
    return jsonify(res), (200 if res.get("ok") else 400)


@family_bp.route("/api/calendar_batch_add", methods=["POST"])
def api_calendar_batch_add():
    d = request.get_json(silent=True) or {}
    member = str(d.get("member", "迎昕")).strip()
    if member not in ("Sandy", "迎昕", "力宇"):
        return jsonify({"ok": False, "error": "成員身分不正確"}), 400
    items = d.get("items") or []
    if not items:
        return jsonify({"ok": False, "error": "沒有可寫入的行程"}), 400
    ws = gc_mod.get_cal_ws(get_sheet())
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    rows_to_add = []
    now_s = tw_now_str()
    for it in items:
        dt = str(it.get("date", "")).strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", dt):
            continue
        start = str(it.get("start", "09:00")).strip()[:5] or "09:00"
        end = str(it.get("end", "18:00")).strip()[:5] or "18:00"
        cat = str(it.get("category", "打工／值班")).strip()
        if cat not in gc_mod.CAL_CATEGORIES:
            cat = "學校／其他"
        title = (str(it.get("title", "")).strip() or cat)[:40]
        ev_id = f"CAL-{tw_now().strftime('%y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}"
        rows_to_add.append([ev_id, dt, start, end, member, cat, title, now_s])
    if not rows_to_add:
        return jsonify({"ok": False, "error": "日期格式不正確（需 YYYY-MM-DD）"}), 400
    ws.append_rows(rows_to_add, value_input_option="USER_ENTERED")
    return jsonify({"ok": True, "added": len(rows_to_add)})


@family_bp.route("/api/calendar_delete", methods=["POST"])
def api_calendar_delete():
    d = request.get_json(silent=True) or {}
    ev_id = str(d.get("id", "")).strip()
    role = str(d.get("role", "")).strip()
    ws = gc_mod.get_cal_ws(get_sheet())
    if not ws or not ev_id:
        return jsonify({"ok": False, "error": "參數錯誤"}), 400
    rows = ws.get_all_values()
    for idx in range(len(rows), 1, -1):
        r = rows[idx - 1]
        if r and r[0].strip() == ev_id:
            owner = r[4].strip() if len(r) > 4 else ""
            if role and role != "Sandy" and owner and owner != role:
                return jsonify({"ok": False, "error": f"只有 {owner} 本人或媽媽可以刪除這筆行程喔"}), 403
            ws.delete_rows(idx)
            return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "找不到該筆行程"}), 404


@family_bp.route("/api/goal_vision", methods=["POST"])
def api_goal_vision():
    f_img = request.files.get("image")
    text_hint = request.form.get("text_hint", "").strip()
    raw = f_img.read() if f_img else b""
    pic_id = ""
    img_url = ""
    if raw:
        pic_id, _ = save_cloud_image(raw, prefix="GOAL")
        img_url = f"{BASE_URL}/family/api/cert_img/{pic_id}" if pic_id else ""
    res = gc_mod.analyze_goal_itinerary(raw, text_hint, GEMINI_API_KEY, mime_type=(f_img.mimetype if f_img else "image/jpeg"))
    if not res.get("ok"):
        return jsonify({"ok": False, "pic_id": pic_id, "img_url": img_url, "error": res.get("error", "AI 整理失敗")})
    res["pic_id"] = pic_id
    res["img_url"] = img_url
    return jsonify(res)


@family_bp.route("/api/goal_add", methods=["POST"])
def api_goal_add():
    d = request.get_json(silent=True) or {}
    kind = str(d.get("kind", "旅遊大事")).strip()
    title = str(d.get("title", "")).strip()
    proposer = str(d.get("proposer", "Sandy")).strip()
    if proposer not in ("Sandy", "迎昕", "力宇"):
        proposer = "Sandy"
    target_date = str(d.get("target_date", "")).strip()
    budget = max(0, parse_int(d.get("budget", 0), 0))
    plan = str(d.get("plan", "")).strip()
    pic_id = str(d.get("pic_id", "")).strip()
    if not title:
        return jsonify({"ok": False, "error": "請填寫提案標題"}), 400
    ws = gc_mod.get_goals_ws(get_sheet())
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    gid = f"GOAL-{tw_now().strftime('%y%m%d%H%M%S')}-{uuid.uuid4().hex[:3]}"
    reacts = json.dumps({proposer: "👍"}, ensure_ascii=False)
    ws.append_row([gid, kind, title, proposer, target_date, budget, plan, pic_id, "💡 提案中", "", reacts, "[]", tw_now_str()], value_input_option="USER_ENTERED")

    hero_url = f"{BASE_URL}/family/api/cert_img/{pic_id}" if pic_id else None
    rows = [
        ("💡 提案人", proposer, "#0F172A"),
        ("🏷️ 類型", kind, "#7C3AED"),
    ]
    if target_date:
        rows.append(("📅 目標日期", target_date, "#0284C7"))
    if budget > 0:
        rows.append(("💰 預估總金額", f"NT$ {budget:,}（僅供參考，不分攤）", "#D97706"))
    if plan:
        rows.append(("📝 計畫說明", plan[:120], "#334155"))
    rows.append(("", "快來看看並點 👍 想去 或留言討論吧！", "#64748B"))
    notify_all_family(make_card(
        f"{proposer}提出了共同小目標：{title}",
        f"🎯 新的共同小目標：{title}",
        "#312E81",
        rows,
        [{"type": "uri", "label": "👀 查看提案並表態討論", "uri": f"{BASE_URL}/family/goals?role={urllib.parse.quote(proposer)}", "color": "#4F46E5"}],
        hero_url=hero_url,
    ))
    return jsonify({"ok": True, "id": gid})


@family_bp.route("/api/goal_react", methods=["POST"])
def api_goal_react():
    d = request.get_json(silent=True) or {}
    gid = str(d.get("id", "")).strip()
    member = str(d.get("member", "")).strip()
    reaction = str(d.get("reaction", "👍")).strip()
    if member not in ("Sandy", "迎昕", "力宇") or reaction not in ("👍", "🤔"):
        return jsonify({"ok": False, "error": "參數不正確"}), 400
    ws = gc_mod.get_goals_ws(get_sheet())
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    for idx, r in enumerate(ws.get_all_values()[1:], start=2):
        if r and r[0].strip() == gid:
            r = r + [""] * 13
            try:
                reacts = json.loads(r[10]) if r[10].strip() else {}
            except Exception:
                reacts = {}
            reacts[member] = reaction
            new_status = r[8].strip()
            if new_status == "💡 提案中":
                new_status = "🗣️ 討論中"
            ws.batch_update([
                {"range": f"I{idx}", "values": [[new_status]]},
                {"range": f"K{idx}", "values": [[json.dumps(reacts, ensure_ascii=False)]]},
            ], value_input_option="USER_ENTERED")
            return jsonify({"ok": True, "reacts": reacts})
    return jsonify({"ok": False, "error": "找不到提案"}), 404


@family_bp.route("/api/goal_comment", methods=["POST"])
def api_goal_comment():
    d = request.get_json(silent=True) or {}
    gid = str(d.get("id", "")).strip()
    member = str(d.get("member", "")).strip()
    text = str(d.get("text", "")).strip()
    if member not in ("Sandy", "迎昕", "力宇") or not text:
        return jsonify({"ok": False, "error": "請填寫留言內容"}), 400
    ws = gc_mod.get_goals_ws(get_sheet())
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    for idx, r in enumerate(ws.get_all_values()[1:], start=2):
        if r and r[0].strip() == gid:
            r = r + [""] * 13
            try:
                comments = json.loads(r[11]) if r[11].strip() else []
            except Exception:
                comments = []
            comments.append({"member": member, "text": text[:120], "ts": tw_now_str()[5:]})
            new_status = "🗣️ 討論中" if r[8].strip() == "💡 提案中" else r[8].strip()
            ws.batch_update([
                {"range": f"I{idx}", "values": [[new_status]]},
                {"range": f"L{idx}", "values": [[json.dumps(comments, ensure_ascii=False)]]},
            ], value_input_option="USER_ENTERED")
            return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "找不到提案"}), 404


@family_bp.route("/api/goal_status", methods=["POST"])
def api_goal_status():
    d = request.get_json(silent=True) or {}
    gid = str(d.get("id", "")).strip()
    role = str(d.get("role", "")).strip()
    status = str(d.get("status", "✅ 全家通過")).strip()
    mom_note = str(d.get("mom_note", "")).strip()
    if role != "Sandy":
        return jsonify({"ok": False, "error": "只有媽媽可以拍板狀態喔"}), 403
    if status not in gc_mod.GOAL_STATUSES:
        return jsonify({"ok": False, "error": "狀態不正確"}), 400
    ws = gc_mod.get_goals_ws(get_sheet())
    if not ws:
        return jsonify({"ok": False, "error": "試算表連線失敗"}), 500
    for idx, r in enumerate(ws.get_all_values()[1:], start=2):
        if r and r[0].strip() == gid:
            r = r + [""] * 13
            title = r[2].strip()
            ws.update(range_name=f"I{idx}:J{idx}", values=[[status, mom_note]], value_input_option="USER_ENTERED")
            notify_all_family(make_card(
                f"共同小目標更新：{title} → {status}",
                f"👑 媽媽拍板：{status}",
                "#065F46" if "通過" in status or "完成" in status else "#312E81",
                [
                    ("🎯 提案", title, "#0F172A"),
                    ("📌 最新狀態", status, "#059669"),
                    ("", f"💌 媽媽的話：{mom_note or '大家一起期待吧！'}", "#334155"),
                ],
                [{"type": "uri", "label": "📅 查看共同行事曆及提案板", "uri": f"{BASE_URL}/family/goals?role=Sandy", "color": "#059669"}],
            ))
            return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "找不到提案"}), 404
