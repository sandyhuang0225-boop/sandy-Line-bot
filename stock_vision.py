"""
Sandy 宅安心 — 方案 A 獨立台股帳本＆Gemini 視覺 AI 券商截圖記帳模組
服務分頁：《台股持股與股息》、《股票已實現損益》
"""

import os
import re
import json
import time
import uuid
import base64
import logging
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone

TW_TZ = timezone(timedelta(hours=8))
logger = logging.getLogger("stock_vision")

# 跨 Gunicorn Worker 共用暫存檔（避免多進程各自記記憶體導致 LINE 記股票狀態或待確認批次遺失）
_STATE_FILE = os.path.join(tempfile.gettempdir(), "sandy_stock_vision_state.json")


def _load_state():
    try:
        if os.path.exists(_STATE_FILE):
            with open(_STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    data.setdefault("mode_until", {})
                    data.setdefault("batches", {})
                    return data
    except Exception:
        pass
    return {"mode_until": {}, "batches": {}}


def _save_state(data):
    try:
        tmp = f"{_STATE_FILE}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, _STATE_FILE)
    except Exception as e:
        logger.warning(f"[StockVision] Save state failed: {e}")


def tw_today():
    return datetime.now(TW_TZ).strftime("%Y-%m-%d")


def tw_year():
    return datetime.now(TW_TZ).year


def clean_num(v, default=0.0):
    if v is None:
        return default
    s = str(v).replace(",", "").replace("$", "").replace("NT", "").replace("元", "").replace("%", "").replace("+", "").strip()
    if not s or s.startswith("#") or s in ("-", "--", "N/A"):
        return default
    try:
        return float(s)
    except Exception:
        return default


def normalize_code(code):
    c = str(code or "").strip().lstrip("'").upper()
    c = re.sub(r"\.(TW|TWO)$", "", c)
    if c.isdigit():
        if len(c) <= 2:
            c = c.zfill(4)
        elif len(c) == 3:
            c = c.zfill(5)
    return c


def enable_line_stock_mode(user_id, ttl_sec=600):
    st = _load_state()
    st["mode_until"][user_id] = time.time() + ttl_sec
    _save_state(st)


def disable_line_stock_mode(user_id):
    st = _load_state()
    st["mode_until"].pop(user_id, None)
    _save_state(st)


def is_line_stock_mode(user_id):
    st = _load_state()
    exp = st["mode_until"].get(user_id, 0)
    if exp > time.time():
        return True
    if user_id in st["mode_until"]:
        st["mode_until"].pop(user_id, None)
        _save_state(st)
    return False


def save_pending_batch(mode, broker, items):
    st = _load_state()
    now = time.time()
    st["batches"] = {k: v for k, v in st["batches"].items() if now - v.get("ts", 0) <= 1800}
    bid = uuid.uuid4().hex[:8]
    st["batches"][bid] = {
        "ts": now,
        "mode": mode,
        "broker": broker,
        "items": items,
    }
    _save_state(st)
    return bid


def get_pending_batch(bid):
    return _load_state()["batches"].get(bid)


def pop_pending_batch(bid):
    st = _load_state()
    batch = st["batches"].pop(bid, None)
    if batch is not None:
        _save_state(st)
    return batch


def pop_all_pending_batches():
    """一次取出並清空所有待確認的 LINE 截圖批次（解決多張卡片不知道點過哪張的痛點）"""
    st = _load_state()
    now = time.time()
    valid = [v for v in st["batches"].values() if now - v.get("ts", 0) <= 1800]
    st["batches"] = {}
    _save_state(st)
    return valid


def count_pending_items():
    st = _load_state()
    now = time.time()
    batches = [v for v in st["batches"].values() if now - v.get("ts", 0) <= 1800]
    return len(batches), sum(len(b.get("items", [])) for b in batches)


# ==================== Gemini 視覺 AI 辨識券商截圖 ====================
def parse_broker_screenshot(image_bytes, mime_type="image/jpeg", existing_realized=None, allow_dividends=False, existing_dividends=None):
    """
    使用 Gemini Vision 自動判讀台灣券商 App（富邦/元大/中信/國泰/永豐/集保e存摺等）的
    「已實現損益」、「庫存損益/未實現損益」或（選配）「股利查詢/配息入帳明細」截圖，回傳結構化明細。
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "ok": False,
            "error": "尚未在 Render 環境變數設定 GEMINI_API_KEY（請至 Render → Environment 新增 GEMINI_API_KEY 即可啟用 AI 截圖辨識）。"
        }

    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    today_str = tw_today()
    div_prompt_block = ""
    mode_hint = '"realized" 或 "holdings"'
    if allow_dividends:
        mode_hint = '"realized"、"holdings" 或 "dividends"'
        div_prompt_block = f"""
3. mode = "dividends"（現金股利 / 配息查詢 / 歷年股利明細 / 股息入帳通知 / 集保e存摺股利）：
   畫面通常包含「除息日/發放日」、「現金股利/配息金額/實領金額」、「參與配息股數/持有股數」、「每股配息」等欄位。
   每筆請輸出：
   - date: "YYYY-MM-DD"（優先取發放日或除息日；若只有 MM/DD 年份補 {today_str[:4]}；若完全無日期填 "{today_str}"）
   - code: 股票/ETF代號（如 "0050"、"00679B"、"00919"、"0056"；無則 ""）
   - name: 股票/ETF名稱（繁體中文，如 "元大台灣50"）
   - shares: 參與配息股數（整數，無則填 0；若寫 2張 換算為 2000）
   - net_dividend: 實領現金股利金額（正整數；若有「實領金額/入帳金額」優先採用，否則取現金股利總額）
   - per_share_div: 每股配息金額（浮點數，無則填 0）
   - note: 補充說明（如 "季配息"、"半年配"，沒有就空字串）
"""

    prompt = f"""你是台灣證券對帳單與券商 App 截圖辨識專家（熟悉富邦 e點通/AI PRO、元大投資先生、國泰、中信、永豐大戶投、玉山、凱基、集保e存摺等介面）。
請仔細閱讀這張截圖，判斷它屬於以下哪一種畫面，並精準擷取每一檔股票的數字（絕對不要漏掉負號 `-`，也不要把千分位逗號算錯）：

1. mode = "realized"（已實現損益 / 賣出損益 / 對帳單賣出明細）：
   畫面通常包含「已實現損益」、「賣出日期/成交日」、「買進成本/付出成本」、「賣出收入/淨收付」、「損益/淨損益」等欄位。
   ⚠️ 極重要防呆規則：若截圖為「歷史對帳單 / 成交明細」同時混合了「現買／買進／定期定額買進」與「賣出」，請**嚴格忽略所有僅為『買進』、尚未賣出的紀錄**（絕對不可把買進付出金額當成賣出收入 0、虧損 -100%！），只輸出真正「已賣出／有已實現損益」的項目！
   每筆請輸出：
   - date: "YYYY-MM-DD"（若圖上只有 MM/DD，年份請補上 {today_str[:4]}；若完全沒日期，填 "{today_str}"）
   - code: 股票代號（純字串，如 "3037"、"0050"、"00679B"；若圖上沒寫代號可留空 ""）
   - name: 股票名稱（繁體中文，如 "欣興"、"元大台灣50"）
   - shares: 賣出股數（整數，如 1000；若圖上寫「1張」請換算為 1000）
   - buy_cost: 買進總成本（數字，無則填 0）
   - sell_amount: 賣出總收入/淨收付（數字，無則填 0）
   - net_profit: 已實現淨損益（數字，虧損務必帶負號如 -12500；若圖上有直接列出淨損益請優先採用，否則用 sell_amount - buy_cost）
   - note: 其他補充（如現股/當沖，沒有就空字串）

2. mode = "holdings"（庫存損益 / 未實現損益 / 證券庫存明細）：
   畫面通常包含「庫存股數/現股餘額」、「成交均價/成本均價」、「市價/現價」、「未實現損益」等欄位。
   每筆請輸出：
   - code: 股票代號（如 "3189"、"0050"；無則 ""）
   - name: 股票名稱（繁體中文）
   - asset_type: "ETF"（代號以 00 開頭或名稱含 ETF/債/台灣50/升級50）或 "股票"
   - shares: 持有股數（整數，1張=1000股）
   - avg_cost: 每股買進均價（浮點數，如 580.5）
   - current_price: 目前現價（浮點數，無則 0）
{div_prompt_block}
請只回傳純 JSON（不要任何 markdown 標記或額外解釋），格式如下：
{{
  "mode": {mode_hint},
  "broker": "偵測到的券商名稱，看不出來就填 券商App截圖",
  "items": [ ... ]
}}
"""

    body = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type or "image/jpeg", "data": b64_img}}
            ]
        }],
        "generationConfig": {
            "temperature": 0.1,
            "response_mime_type": "application/json"
        }
    }

    last_err = None
    for model in ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            req = urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"```json\s*|\s*```", "", txt).strip()
            parsed = json.loads(txt)
            mode = str(parsed.get("mode", "realized")).strip().lower()
            allowed_modes = ("realized", "holdings", "dividends") if allow_dividends else ("realized", "holdings")
            if mode not in allowed_modes:
                mode = "realized"
            broker = str(parsed.get("broker", "券商App截圖")).strip() or "券商App截圖"
            raw_items = parsed.get("items") or []

            # 建立防重複比對集合（針對已實現損益與股息）
            dup_sigs = set()
            if existing_realized:
                for er in existing_realized:
                    dup_sigs.add((
                        str(er.get("date", "")).strip(),
                        normalize_code(er.get("code", "")) or str(er.get("name", "")).strip(),
                        int(round(clean_num(er.get("shares", 0)))),
                        int(round(clean_num(er.get("net_profit", 0)) / 10.0)),  # 容許 ±5 元四捨五入
                    ))
            div_dup_sigs = set()
            if existing_dividends:
                for ed in existing_dividends:
                    div_dup_sigs.add((
                        str(ed.get("date", "")).strip(),
                        normalize_code(ed.get("code", "")) or str(ed.get("name", "")).strip(),
                        int(round(clean_num(ed.get("amount", ed.get("net_dividend", 0))) / 5.0)),
                    ))

            clean_items = []
            for it in raw_items:
                if not isinstance(it, dict):
                    continue
                code = normalize_code(it.get("code", ""))
                name = str(it.get("name", "")).strip()
                if not name and not code:
                    continue
                if mode == "realized":
                    dt = str(it.get("date", today_str)).strip() or today_str
                    shares = int(round(clean_num(it.get("shares", 0))))
                    buy_cost = round(clean_num(it.get("buy_cost", 0)), 2)
                    sell_amt = round(clean_num(it.get("sell_amount", 0)), 2)
                    net_p = round(clean_num(it.get("net_profit", sell_amt - buy_cost)), 2)
                    if shares <= 0 and buy_cost == 0 and net_p == 0:
                        continue
                    # 過濾 AI 誤把「買進明細」當成 -100% 虧損的假賣出；若僅漏掉賣出收入欄但有真實損益則保留並反推
                    if sell_amt <= 0 and buy_cost > 0:
                        if abs(net_p + buy_cost) <= 5 or net_p == 0:
                            continue
                        sell_amt = round(buy_cost + net_p, 2)
                    sig = (dt, code or name, shares, int(round(net_p / 10.0)))
                    clean_items.append({
                        "date": dt,
                        "code": code,
                        "name": name or code,
                        "shares": shares,
                        "buy_cost": buy_cost,
                        "sell_amount": sell_amt,
                        "net_profit": net_p,
                        "note": str(it.get("note", "")).strip(),
                        "is_duplicate": sig in dup_sigs,
                    })
                elif mode == "dividends":
                    dt = str(it.get("date", today_str)).strip() or today_str
                    shares = int(round(clean_num(it.get("shares", 0))))
                    per_div = round(clean_num(it.get("per_share_div", 0)), 4)
                    net_div = int(round(clean_num(it.get("net_dividend", shares * per_div))))
                    if net_div <= 0:
                        continue
                    sig = (dt, code or name, int(round(net_div / 5.0)))
                    note_txt = str(it.get("note", "")).strip()
                    if per_div > 0 and f"{per_div}" not in note_txt:
                        note_txt = f"每股配 {per_div} 元" + (f"｜{note_txt}" if note_txt else "")
                    clean_items.append({
                        "date": dt,
                        "code": code,
                        "name": name or code,
                        "shares": shares,
                        "per_share_div": per_div,
                        "net_dividend": net_div,
                        "note": note_txt,
                        "is_duplicate": sig in div_dup_sigs,
                    })
                else:
                    shares = int(round(clean_num(it.get("shares", 0))))
                    avg_cost = round(clean_num(it.get("avg_cost", 0)), 2)
                    cur_p = round(clean_num(it.get("current_price", 0)), 2)
                    atype = str(it.get("asset_type", "")).strip()
                    if atype not in ("股票", "ETF"):
                        atype = "ETF" if (code.startswith("00") or "ETF" in name.upper() or "債" in name) else "股票"
                    if shares <= 0 and avg_cost == 0:
                        continue
                    clean_items.append({
                        "code": code,
                        "name": name or code,
                        "asset_type": atype,
                        "shares": shares,
                        "avg_cost": avg_cost,
                        "current_price": cur_p,
                    })

            if not clean_items:
                return {"ok": False, "error": "圖片中沒有辨識到股票明細，請確認截圖是否清晰並包含股票名稱與金額。"}
            return {
                "ok": True,
                "mode": mode,
                "broker": broker,
                "model_used": model,
                "items": clean_items,
            }
        except Exception as e:
            last_err = str(e)
            logger.warning(f"[StockVision] Model {model} failed: {e}")
            continue

    return {"ok": False, "error": f"Gemini 視覺辨識暫時失敗：{last_err}"}


# ==================== Google 試算表讀寫層 ====================
def load_realized_trades(ws_real):
    """讀取《股票已實現損益》所有已記錄交易與統計"""
    if not ws_real:
        return {"year_profit": 0.0, "all_profit": 0.0, "trade_count": 0, "trades": []}
    rows = ws_real.get_all_values()
    cur_y = tw_year()
    trades = []
    all_profit = 0.0
    year_profit = 0.0
    for r in rows[3:]:
        if len(r) < 8:
            continue
        name = r[3].strip()
        if not name:
            continue
        dt = r[0].strip()
        y_val = int(clean_num(r[1], 0))
        if y_val == 0 and len(dt) >= 4 and dt[:4].isdigit():
            y_val = int(dt[:4])
        code = normalize_code(r[2])
        shares = int(round(clean_num(r[4], 0)))
        buy_cost = clean_num(r[5], 0)
        sell_amt = clean_num(r[6], 0)
        net_p = clean_num(r[7], 0)
        roi = (net_p / buy_cost * 100.0) if buy_cost > 0 else 0.0
        broker = r[9].strip() if len(r) > 9 else ""
        note = r[10].strip() if len(r) > 10 else ""
        all_profit += net_p
        if y_val == cur_y:
            year_profit += net_p
        trades.append({
            "date": dt,
            "year": y_val,
            "code": code,
            "name": name,
            "shares": shares,
            "shares_fmt": f"{shares:,}",
            "buy_cost": buy_cost,
            "buy_cost_fmt": f"{buy_cost:,.0f}",
            "sell_amount": sell_amt,
            "sell_amount_fmt": f"{sell_amt:,.0f}",
            "net_profit": net_p,
            "net_profit_fmt": f"{net_p:+,.0f}",
            "roi": roi,
            "roi_fmt": f"{roi:+.1f}",
            "broker": broker,
            "note": note,
        })
    trades.sort(key=lambda x: x["date"], reverse=True)
    return {
        "year": cur_y,
        "year_profit": year_profit,
        "year_profit_fmt": f"{year_profit:+,.0f}" if year_profit != 0 else "0",
        "all_profit": all_profit,
        "all_profit_fmt": f"{all_profit:+,.0f}" if all_profit != 0 else "0",
        "trade_count": len(trades),
        "trades": trades,
    }


def load_holdings_from_sheet(ws_hold):
    """從《台股持股與股息》讀取所有持股明細（shares > 0 或有股息）"""
    if not ws_hold:
        return []
    rows = ws_hold.get_all_values()
    items = []
    for idx, r in enumerate(rows[3:], start=4):
        if len(r) < 15:
            continue
        code = normalize_code(r[0])
        name = r[1].strip()
        atype = r[2].strip() or "股票"
        if not name or atype not in ("股票", "ETF"):
            continue
        shares = int(round(clean_num(r[3], 0)))
        avg_cost = clean_num(r[4], 0)
        price = clean_num(r[5], 0)
        mv = clean_num(r[6], shares * price)
        cost = clean_num(r[7], shares * avg_cost)
        unreal = clean_num(r[8], mv - cost)
        div_net = clean_num(r[14], 0)
        if shares <= 0 and mv <= 0 and div_net <= 0:
            continue
        monthly = div_net / 12.0
        div_roi = (div_net / cost * 100.0) if cost > 0 else 0.0
        price_roi = (unreal / cost * 100.0) if cost > 0 else 0.0
        items.append({
            "row": idx,
            "code": code,
            "name": name,
            "type": atype,
            "shares": shares,
            "shares_fmt": f"{shares:,}",
            "avg_cost": avg_cost,
            "price": price,
            "mv": mv,
            "mv_fmt": f"{mv:,.0f}",
            "cost": cost,
            "cost_fmt": f"{cost:,.0f}",
            "unrealized": unreal,
            "unrealized_fmt": f"{unreal:+,.0f}",
            "price_roi": price_roi,
            "price_roi_fmt": f"{price_roi:+.1f}",
            "income": div_net,
            "income_fmt": f"{div_net:,.0f}",
            "monthly": monthly,
            "monthly_fmt": f"{monthly:,.0f}",
            "roi": div_roi,
            "roi_fmt": f"{div_roi:.1f}",
        })
    items.sort(key=lambda x: x["mv"], reverse=True)
    return items


def commit_realized_records(ws_real, items, default_broker="AI截圖辨識"):
    """寫入已確認的已實現賣股損益到《股票已實現損益》"""
    if not ws_real:
        return {"ok": False, "error": "找不到《股票已實現損益》分頁"}
    rows = ws_real.get_all_values()
    # 找出第一個 D 欄（股票名稱）為空的列號（從第 4 列起）
    next_row = 4
    for idx in range(3, len(rows)):
        if len(rows[idx]) >= 4 and rows[idx][3].strip():
            next_row = idx + 2
    if next_row < 4:
        next_row = 4

    updates = []
    added = 0
    total_profit = 0.0
    for it in items:
        name = str(it.get("name", "")).strip()
        code = normalize_code(it.get("code", ""))
        if not name and not code:
            continue
        r = next_row + added
        dt = str(it.get("date", tw_today())).strip() or tw_today()
        shares = int(round(clean_num(it.get("shares", 0))))
        buy_cost = round(clean_num(it.get("buy_cost", 0)), 2)
        sell_amt = round(clean_num(it.get("sell_amount", 0)), 2)
        net_p = round(clean_num(it.get("net_profit", sell_amt - buy_cost)), 2)
        broker = str(it.get("broker", default_broker)).strip() or default_broker
        note = str(it.get("note", "")).strip()

        updates.append({
            "range": f"A{r}:K{r}",
            "values": [[
                dt,
                f'=IF(A{r}="","",IFERROR(YEAR(A{r}),VALUE(LEFT(A{r},4))))',
                f"'{code}" if code else "",
                name or code,
                shares,
                buy_cost,
                sell_amt,
                net_p,
                f'=IF(OR(F{r}="",F{r}=0,H{r}=""),"",H{r}/F{r})',
                broker,
                note,
            ]]
        })
        added += 1
        total_profit += net_p

    if updates:
        ws_real.batch_update(updates, value_input_option="USER_ENTERED")
    return {
        "ok": True,
        "mode": "realized",
        "added_count": added,
        "total_profit": total_profit,
        "total_profit_fmt": f"{total_profit:+,.0f}",
    }


def commit_holdings_updates(ws_hold, items):
    """依券商庫存截圖更新《台股持股與股息》的持有股數與買進均價（新股自動追加）"""
    if not ws_hold:
        return {"ok": False, "error": "找不到《台股持股與股息》分頁"}
    rows = ws_hold.get_all_values()
    code_to_row = {}
    name_to_row = {}
    last_used_row = 3
    for idx, r in enumerate(rows[3:], start=4):
        c = normalize_code(r[0]) if len(r) > 0 else ""
        nm = r[1].strip() if len(r) > 1 else ""
        if c or nm:
            last_used_row = idx
            if c:
                code_to_row[c] = idx
            if nm:
                name_to_row[nm] = idx

    updates = []
    updated_names = []
    added_names = []
    next_row = last_used_row + 1

    for it in items:
        code = normalize_code(it.get("code", ""))
        name = str(it.get("name", "")).strip()
        if not name and not code:
            continue
        shares = int(round(clean_num(it.get("shares", 0))))
        avg_cost = round(clean_num(it.get("avg_cost", 0)), 2)
        cur_p = round(clean_num(it.get("current_price", 0)), 2)
        atype = str(it.get("asset_type", "")).strip()
        if atype not in ("股票", "ETF"):
            atype = "ETF" if (code.startswith("00") or "ETF" in name.upper() or "債" in name) else "股票"

        # 尋找既有列
        target_row = code_to_row.get(code) if code else None
        if not target_row and name:
            target_row = name_to_row.get(name)
            if not target_row:
                for ex_name, ex_r in name_to_row.items():
                    if name in ex_name or ex_name in name:
                        target_row = ex_r
                        break

        if target_row:
            updates.append({"range": f"D{target_row}", "values": [[shares]]})
            if avg_cost > 0:
                updates.append({"range": f"E{target_row}", "values": [[avg_cost]]})
            status_txt = "持有中" if shares > 0 else "已清倉"
            updates.append({"range": f"P{target_row}", "values": [[status_txt]]})
            updated_names.append(f"{name or code}({shares:,}股)")
        else:
            r = next_row
            next_row += 1
            price_cell = cur_p if cur_p > 0 else (f'=IFERROR(GOOGLEFINANCE("TPE:{code}","price"),0)' if code else "")
            updates.append({
                "range": f"A{r}:P{r}",
                "values": [[
                    f"'{code}" if code else "",
                    name or code,
                    atype,
                    shares,
                    avg_cost if avg_cost > 0 else "",
                    price_cell,
                    f'=IF(OR(D{r}="",D{r}=0),0,D{r}*F{r})',
                    f'=IF(OR(D{r}="",D{r}=0),0,D{r}*E{r})',
                    f'=IF(B{r}="","",G{r}-H{r})',
                    f'=IF(OR(B{r}="",H{r}=0),0,I{r}/H{r})',
                    "", "",
                    f'=IF(OR(D{r}="",D{r}=0),0,D{r}*K{r}*IF(L{r}="每月",12,IF(L{r}="季配",4,IF(L{r}="半年配",2,1))))',
                    f'=IF(M{r}="","",M{r}*0.0211)',
                    f'=IF(M{r}="","",M{r}-N{r})',
                    "持有中（AI截圖新增）",
                ]]
            })
            added_names.append(f"{name or code}({shares:,}股)")

    if updates:
        ws_hold.batch_update(updates, value_input_option="USER_ENTERED")
    return {
        "ok": True,
        "mode": "holdings",
        "updated_count": len(updated_names),
        "added_count": len(added_names),
        "updated_names": updated_names,
        "added_names": added_names,
    }


def sync_holdings_live_prices(ws_hold, ticker_map, fetch_yahoo_fn):
    """同步《台股持股與股息》所有持有中股票/ETF（D 欄 > 0）即時股價到 F 欄"""
    if not ws_hold:
        return {"ok": False, "error": "找不到《台股持股與股息》分頁"}
    rows = ws_hold.get_all_values()
    price_cache = {}
    updates = []
    summary = []
    for idx, r in enumerate(rows[3:], start=4):
        if len(r) < 4:
            continue
        code = normalize_code(r[0])
        name = r[1].strip()
        atype = r[2].strip()
        shares = clean_num(r[3], 0)
        if atype not in ("股票", "ETF") or not name or shares <= 0:
            continue
        matched = None
        for kw, pair in ticker_map.items():
            if kw in name:
                matched = pair
                break
        if not matched and code:
            for suffix, gf_prefix in ((".TW", f"TPE:{code}"), (".TWO", None)):
                cand = f"{code}{suffix}"
                if cand not in price_cache:
                    try:
                        price_cache[cand] = fetch_yahoo_fn(cand)
                    except Exception:
                        price_cache[cand] = None
                if price_cache[cand] is not None:
                    matched = (cand, gf_prefix)
                    break
        if not matched:
            continue
        y_sym, gf_sym = matched
        if y_sym not in price_cache:
            try:
                price_cache[y_sym] = fetch_yahoo_fn(y_sym)
            except Exception as e:
                logger.warning(f"[StockSync] Failed {y_sym}: {e}")
                price_cache[y_sym] = None
        live_p = price_cache[y_sym]
        if live_p is None:
            continue
        cell_val = f'=IFERROR(GOOGLEFINANCE("{gf_sym}","price"),{live_p})' if gf_sym else live_p
        updates.append({"range": f"F{idx}", "values": [[cell_val]]})
        summary.append({"row": idx, "name": name, "ticker": y_sym, "price": live_p})
    if updates:
        ws_hold.batch_update(updates, value_input_option="USER_ENTERED")
    return {"ok": True, "updated_count": len(updates), "items": summary}


# ==================== 台股上市/上櫃即時現價＋近一年配息快取模組 ====================
TW_KNOWN_TICKERS = {
    "2330": ("2330.TW", "TPE:2330"),
    "台積電": ("2330.TW", "TPE:2330"),
    "00403A": ("00403A.TW", "TPE:00403A"),
    "主動統一升級50": ("00403A.TW", "TPE:00403A"),
    "0050": ("0050.TW", "TPE:0050"),
    "元大台灣50": ("0050.TW", "TPE:0050"),
    "0052": ("0052.TW", "TPE:0052"),
    "富邦科技": ("0052.TW", "TPE:0052"),
    "0056": ("0056.TW", "TPE:0056"),
    "元大高股息": ("0056.TW", "TPE:0056"),
    "00878": ("00878.TW", "TPE:00878"),
    "國泰永續高股息": ("00878.TW", "TPE:00878"),
    "00919": ("00919.TW", "TPE:00919"),
    "群益台灣精選高息": ("00919.TW", "TPE:00919"),
    "00929": ("00929.TW", "TPE:00929"),
    "復華台灣科技優息": ("00929.TW", "TPE:00929"),
    "00679B": ("00679B.TWO", None),
    "元大美債20年": ("00679B.TWO", None),
    "00687B": ("00687B.TWO", None),
    "國泰20年美債": ("00687B.TWO", None),
    "00937B": ("00937B.TWO", None),
    "群益ESG投等債": ("00937B.TWO", None),
    "群益EGS投等債": ("00937B.TWO", None),
    "6531": ("6531.TW", "TPE:6531"),
    "愛普": ("6531.TW", "TPE:6531"),
    "3037": ("3037.TW", "TPE:3037"),
    "欣興": ("3037.TW", "TPE:3037"),
    "3189": ("3189.TW", "TPE:3189"),
    "景碩": ("3189.TW", "TPE:3189"),
    "3532": ("3532.TW", "TPE:3532"),
    "台勝科": ("3532.TW", "TPE:3532"),
    "6217": ("6217.TWO", None),
    "中探針": ("6217.TWO", None),
    "7856": ("7856.TWO", None),
    "漢測": ("7856.TWO", None),
}

# 保底近一年每股配息（萬一外部網路瞬斷時仍可精準試算）
FALLBACK_ANNUAL_DIV = {
    "0050": (1.60, "半年配"),
    "0052": (1.199, "年配"),
    "00679B": (1.12, "季配"),
    "00403A": (0.0, "季配(新掛牌)"),
    "0056": (3.63, "季配"),
    "00919": (2.80, "季配"),
    "00937B": (0.864, "月配"),
    "2330": (24.0, "季配"),
}

_QUOTE_CACHE = {}


def resolve_tw_symbol(code="", name=""):
    """回傳 (clean_code, yahoo_sym, gf_sym)，若未知則回傳 (clean_code, None, None)"""
    raw_c = str(code or "").strip().upper()
    clean_c = normalize_code(raw_c.replace("TPE:", "").replace("TWO:", ""))
    nm = str(name or "").strip()
    if clean_c in TW_KNOWN_TICKERS:
        y_sym, gf_sym = TW_KNOWN_TICKERS[clean_c]
        return clean_c, y_sym, gf_sym
    for kw, pair in TW_KNOWN_TICKERS.items():
        if kw and kw in nm:
            c2 = pair[0].split(".")[0]
            return clean_c or c2, pair[0], pair[1]
    if raw_c.startswith("TWO:") and clean_c:
        return clean_c, f"{clean_c}.TWO", None
    if raw_c.startswith("TPE:") and clean_c:
        return clean_c, f"{clean_c}.TW", f"TPE:{clean_c}"
    return clean_c, None, None


def _query_yahoo_chart_1y(yahoo_sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{yahoo_sym}?interval=1d&range=1y&events=div"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    res = (data.get("chart") or {}).get("result")
    if not res:
        return None
    meta = res[0].get("meta") or {}
    p = meta.get("regularMarketPrice")
    if p is None:
        return None
    divs = (res[0].get("events") or {}).get("dividends") or {}
    # 統計近 370 天內除息金額（避免跨年度邊界漏算最後一季）
    cutoff_ts = time.time() - 370 * 86400
    div_vals = [float(v.get("amount", 0)) for v in divs.values() if float(v.get("date", 0)) >= cutoff_ts and float(v.get("amount", 0)) > 0]
    cnt = len(div_vals)
    annual_div = round(sum(div_vals), 4)
    if cnt >= 10:
        freq = "月配"
    elif cnt >= 3:
        freq = "季配"
    elif cnt == 2:
        freq = "半年配"
    elif cnt == 1:
        freq = "年配"
    else:
        freq = ""
    # 計算稅後年股息（台股單次配息達 20,000 元扣繳 2.11% 二代健保補充保費與 10 元匯費；未達 20,000 元免扣二代健保）
    return {
        "price": round(float(p), 2),
        "annual_div": annual_div,
        "div_count": cnt,
        "div_freq": freq,
    }


def calc_after_tax_annual_div(shares, annual_div_per_share, div_freq=""):
    """依台股二代健保補充保費規則（單次給付 >= 20,000 元扣 2.11%）計算預估全年稅後實領股息"""
    if shares <= 0 or annual_div_per_share <= 0:
        return 0
    payouts_per_year = 12 if "月" in div_freq else (4 if "季" in div_freq else (2 if "半年" in div_freq else 1))
    gross_annual = shares * annual_div_per_share
    single_payout = gross_annual / payouts_per_year
    if single_payout >= 20000:
        net_single = single_payout * (1.0 - 0.0211) - 10
        return max(0, int(round(net_single * payouts_per_year)))
    return int(round(gross_annual))


def fetch_tw_quote_and_div(code="", name="", ttl_sec=600):
    """取得台股上市/上櫃標的之即時現價與近一年每股配息（含 10 分鐘記憶體快取）"""
    clean_c, y_sym, gf_sym = resolve_tw_symbol(code, name)
    cache_key = y_sym or clean_c or name
    if not cache_key or cache_key == "CASH":
        return {"ok": False}

    now = time.time()
    cached = _QUOTE_CACHE.get(cache_key)
    if cached and (now - cached.get("ts", 0)) < ttl_sec:
        return cached["data"]

    candidates = []
    if y_sym:
        candidates.append((y_sym, gf_sym))
    elif clean_c:
        # 債券 ETF（字尾 B）多為上櫃 .TWO，優先探測 .TWO 再 .TW
        if clean_c.endswith("B"):
            candidates = [(f"{clean_c}.TWO", None), (f"{clean_c}.TW", f"TPE:{clean_c}")]
        else:
            candidates = [(f"{clean_c}.TW", f"TPE:{clean_c}"), (f"{clean_c}.TWO", None)]

    for cand_y, cand_gf in candidates:
        try:
            q = _query_yahoo_chart_1y(cand_y)
            if q and q.get("price") is not None:
                fb = FALLBACK_ANNUAL_DIV.get(clean_c)
                ann_div = q["annual_div"] if q["annual_div"] > 0 else (fb[0] if fb else 0.0)
                freq = q["div_freq"] or (fb[1] if fb else "")
                out = {
                    "ok": True,
                    "code": clean_c,
                    "yahoo_sym": cand_y,
                    "gf_sym": cand_gf,
                    "price": q["price"],
                    "annual_div": ann_div,
                    "div_freq": freq,
                }
                _QUOTE_CACHE[cache_key] = {"ts": now, "data": out}
                return out
        except Exception as e:
            logger.warning(f"[QuoteDiv] Failed {cand_y}: {e}")

    fb = FALLBACK_ANNUAL_DIV.get(clean_c, (0.0, ""))
    return {
        "ok": False,
        "code": clean_c,
        "yahoo_sym": y_sym,
        "gf_sym": gf_sym,
        "price": None,
        "annual_div": fb[0],
        "div_freq": fb[1],
    }


def sync_child_holdings_live_prices(ws_child):
    """同步《小宇宙_子女金庫與持股》所有上市＋上櫃股票/ETF 即時現價與市值公式"""
    if not ws_child:
        return {"ok": False, "error": "找不到《小宇宙_子女金庫與持股》分頁"}
    rows = ws_child.get_all_values()
    updates = []
    summary = []
    for idx, r in enumerate(rows[1:], start=2):
        if len(r) < 5 or not r[0].strip():
            continue
        raw_ticker = r[2].strip()
        name = r[3].strip()
        if raw_ticker == "CASH" or "現金" in name:
            continue
        q = fetch_tw_quote_and_div(raw_ticker, name, ttl_sec=60)
        if not q.get("ok") or q.get("price") is None:
            continue
        live_p = q["price"]
        gf_sym = q.get("gf_sym")
        std_ticker = gf_sym if gf_sym else (f"TWO:{q['code']}" if q.get("code") else raw_ticker)
        price_cell = f'=IFERROR(GOOGLEFINANCE("{gf_sym}","price"),{live_p})' if gf_sym else live_p
        if raw_ticker != std_ticker:
            updates.append({"range": f"C{idx}", "values": [[std_ticker]]})
        updates.append({"range": f"G{idx}:H{idx}", "values": [[price_cell, f"=ROUND(E{idx}*G{idx},0)"]]})
        summary.append({
            "row": idx,
            "member": r[0].strip(),
            "name": name,
            "ticker": q["yahoo_sym"],
            "price": live_p,
            "annual_div": q.get("annual_div", 0.0),
        })
    if updates:
        ws_child.batch_update(updates, value_input_option="USER_ENTERED")
    return {"ok": True, "updated_count": len(summary), "items": summary}


# ==================== 公開除息日曆・全自動派息引擎（過去回補＋2027起自動入帳）====================
_DIV_HIST_CACHE = {}

CANONICAL_STOCK_NAMES = {
    "0050": "元大台灣50",
    "0052": "富邦科技",
    "0056": "元大高股息",
    "00878": "國泰永續高股息",
    "00919": "群益台灣精選高息",
    "00929": "復華台灣科技優息",
    "00679B": "元大美債20年",
    "00937B": "群益ESG投等債",
    "00403A": "主動統一升級50",
    "2330": "台積電",
}


def calc_after_tax_single_div(shares, per_share_div):
    """計算單次除息稅後實領現金股利（單次給付達 20,000 元扣 2.11% 二代健保補充保費與 10 元匯費）"""
    if shares <= 0 or per_share_div <= 0:
        return 0, False
    gross = shares * per_share_div
    if gross >= 20000:
        return max(0, int(round(gross * (1.0 - 0.0211))) - 10), True
    return int(round(gross)), False


def fetch_tw_dividend_history(code="", name="", range_str="5y", ttl_sec=3600):
    """查詢台股/ETF 公開歷史與最新除息日曆（回傳依日期排序之 [{'date': 'YYYY-MM-DD', 'per_share': float}]）"""
    clean_c, y_sym, _ = resolve_tw_symbol(code, name)
    cache_key = f"{y_sym or clean_c or name}:{range_str}"
    if not cache_key or clean_c == "CASH":
        return clean_c, []

    now = time.time()
    cached = _DIV_HIST_CACHE.get(cache_key)
    if cached and (now - cached.get("ts", 0)) < ttl_sec:
        return clean_c, cached["events"]

    candidates = []
    if y_sym:
        candidates.append(y_sym)
    elif clean_c:
        candidates = [f"{clean_c}.TWO", f"{clean_c}.TW"] if clean_c.endswith("B") else [f"{clean_c}.TW", f"{clean_c}.TWO"]

    for cand_y in candidates:
        try:
            url = f"https://query1.finance.yahoo.com/v8/finance/chart/{cand_y}?interval=1d&range={range_str}&events=div"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            res = (data.get("chart") or {}).get("result")
            if not res:
                continue
            divs = (res[0].get("events") or {}).get("dividends") or {}
            ev_map = {}
            for v in divs.values():
                amt = float(v.get("amount", 0) or 0)
                ts = float(v.get("date", 0) or 0)
                if amt > 0 and ts > 0:
                    dt_str = datetime.fromtimestamp(ts, TW_TZ).strftime("%Y-%m-%d")
                    ev_map[dt_str] = round(amt, 6)
            events = [{"date": k, "per_share": ev_map[k]} for k in sorted(ev_map.keys())]
            _DIV_HIST_CACHE[cache_key] = {"ts": now, "events": events}
            return clean_c, events
        except Exception as e:
            logger.warning(f"[DivHistory] Failed {cand_y}: {e}")

    return clean_c, []


def auto_accrue_child_dividends(ws_hold, ws_profit, cash_credit_after_date="2026-12-06"):
    """
    對照公開除息日曆自動派息與回補：
    1. 現有庫存（《小宇宙_子女金庫與持股》K 欄計息起算日）：凡滿足 start_date < ex_date <= today 且尚未入帳者，自動寫入《小宇宙_子女已實現與配息紀錄》。
    2. 已賣出持股（《小宇宙_子女已實現與配息紀錄》賣股已實現 K 欄買進起算日）：凡滿足 start_date < ex_date <= sell_date 且尚未入帳者，自動回補寫入。
    3. 未來新發生之除息（ex_date >= cash_credit_after_date）：同步自動加計至該成員交割戶現金餘額，確保除息日總資產與報酬率零失真。
    """
    if not ws_hold or not ws_profit:
        return {"ok": False, "error": "找不到持股或配息分頁"}

    today_str = tw_today()
    hold_rows = ws_hold.get_all_values()
    prof_rows = ws_profit.get_all_values()

    hold_updates = []
    # 確保 K1 欄位標題存在
    if hold_rows and (len(hold_rows[0]) < 11 or not hold_rows[0][10].strip()):
        hold_updates.append({"range": "K1", "values": [["計息起算日"]]})

    prof_header_update = False
    if prof_rows and (len(prof_rows[0]) < 11 or not prof_rows[0][10].strip()):
        prof_header_update = True

    # 記錄每位成員的交割戶現金列（供 2027+ 新除息自動入帳現金）
    cash_rows = {}
    active_lots = []
    for idx, r in enumerate(hold_rows[1:], start=2):
        if len(r) < 5 or not r[0].strip():
            continue
        r = r + [""] * (11 - len(r))
        member = r[0].strip()
        raw_ticker = r[2].strip()
        name = r[3].strip()
        shares = int(round(clean_num(r[4], 0)))
        if raw_ticker == "CASH" or "現金" in name:
            cash_rows[member] = {"row": idx, "cash": int(round(clean_num(r[4], 0)))}
            continue
        if shares <= 0:
            continue
        start_dt = r[10].strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", start_dt):
            start_dt = today_str
            hold_updates.append({"range": f"K{idx}", "values": [[start_dt]]})
        clean_c, _, _ = resolve_tw_symbol(raw_ticker, name)
        active_lots.append({
            "member": member,
            "code": clean_c,
            "name": CANONICAL_STOCK_NAMES.get(clean_c, name),
            "shares": shares,
            "start_date": start_dt,
            "end_date": today_str,
            "source": "庫存持股",
        })

    # 讀取既有配息防重複集合，並彙整有填「買進起算日(K欄)」之已賣出部位
    existing_div_sigs = set()
    sold_grouped = {}
    next_prof_row = 2
    for idx, r in enumerate(prof_rows[1:], start=2):
        r = r + [""] * (11 - len(r))
        if r[1].strip() or r[4].strip():
            next_prof_row = idx + 1
        member = r[1].strip()
        rec_type = r[2].strip()
        raw_c = r[3].strip()
        name = r[4].strip()
        if not member or (not raw_c and not name):
            continue
        clean_c, _, _ = resolve_tw_symbol(raw_c, name)
        key_sym = clean_c or name
        if "配息" in rec_type or "股息" in rec_type:
            existing_div_sigs.add((member, r[0].strip(), key_sym))
        else:
            buy_dt = r[10].strip()
            sell_dt = r[0].strip()
            shares = int(round(clean_num(r[5], 0)))
            if shares > 0 and re.match(r"^\d{4}-\d{2}-\d{2}$", buy_dt) and re.match(r"^\d{4}-\d{2}-\d{2}$", sell_dt):
                g_key = (member, clean_c, buy_dt, sell_dt)
                if g_key not in sold_grouped:
                    sold_grouped[g_key] = {
                        "member": member,
                        "code": clean_c,
                        "name": CANONICAL_STOCK_NAMES.get(clean_c, name),
                        "shares": 0,
                        "start_date": buy_dt,
                        "end_date": sell_dt,
                        "source": "已賣出持股回補",
                    }
                sold_grouped[g_key]["shares"] += shares

    # 若同成員、同標的、同除息日同時在「已賣出」與「現有庫存」重疊（極少見），以各自持有區間精準切分不重疊
    all_lots = list(sold_grouped.values()) + active_lots
    pending_new_divs = {}

    for lot in all_lots:
        code = lot["code"]
        name = lot["name"]
        if not code and not name:
            continue
        clean_c, events = fetch_tw_dividend_history(code, name, range_str="5y", ttl_sec=3600)
        key_sym = clean_c or name
        for ev in events:
            ex_dt = ev["date"]
            # 台股除息規則：買進日必須早於除息日（start_date < ex_dt），且除息日當日仍持有（ex_dt <= end_date）
            if not (lot["start_date"] < ex_dt <= lot["end_date"]):
                continue
            sig = (lot["member"], ex_dt, key_sym)
            if sig in existing_div_sigs:
                continue
            if sig not in pending_new_divs:
                pending_new_divs[sig] = {
                    "date": ex_dt,
                    "member": lot["member"],
                    "code": clean_c,
                    "name": CANONICAL_STOCK_NAMES.get(clean_c, name),
                    "shares": 0,
                    "per_share": ev["per_share"],
                    "sources": set(),
                }
            pending_new_divs[sig]["shares"] += lot["shares"]
            pending_new_divs[sig]["sources"].add(lot["source"])

    new_records = sorted(pending_new_divs.values(), key=lambda x: (x["date"], x["member"], x["code"]))
    prof_updates = []
    if prof_header_update:
        prof_updates.append({"range": "K1", "values": [["買進起算日"]]})

    cash_deltas = {}
    added_summary = []
    for offset, rec in enumerate(new_records):
        r_num = next_prof_row + offset
        net_amt, nhi_deducted = calc_after_tax_single_div(rec["shares"], rec["per_share"])
        if net_amt <= 0:
            continue
        per_s_str = f"{rec['per_share']:g}"
        src_tag = "已賣出回補" if "已賣出持股回補" in rec["sources"] and "庫存持股" not in rec["sources"] else "自動派息"
        tax_tag = "・已扣2.11%補充保費" if nhi_deducted else ""
        note = f"公開除息{src_tag}（每股 {per_s_str} 元{tax_tag}）"
        prof_updates.append({
            "range": f"A{r_num}:K{r_num}",
            "values": [[
                rec["date"],
                rec["member"],
                "ETF配息",
                f"'{rec['code']}" if rec["code"] else "",
                rec["name"],
                rec["shares"],
                0,
                net_amt,
                "",
                note,
                "",
            ]]
        })
        if rec["date"] >= cash_credit_after_date:
            cash_deltas[rec["member"]] = cash_deltas.get(rec["member"], 0) + net_amt
        added_summary.append({
            "date": rec["date"],
            "member": rec["member"],
            "name": rec["name"],
            "shares": rec["shares"],
            "amount": net_amt,
        })

    for m_name, delta in cash_deltas.items():
        if delta > 0 and m_name in cash_rows:
            c_info = cash_rows[m_name]
            new_cash = c_info["cash"] + delta
            r_c = c_info["row"]
            hold_updates.append({
                "range": f"E{r_c}:F{r_c}",
                "values": [[new_cash, new_cash]]
            })

    if hold_updates:
        ws_hold.batch_update(hold_updates, value_input_option="USER_ENTERED")
    if prof_updates:
        ws_profit.batch_update(prof_updates, value_input_option="USER_ENTERED")

    return {
        "ok": True,
        "added_count": len(added_summary),
        "added_total": sum(x["amount"] for x in added_summary),
        "items": added_summary,
    }
