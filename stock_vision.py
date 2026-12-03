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
    if c.isdigit() and len(c) <= 2:
        c = c.zfill(4)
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
def parse_broker_screenshot(image_bytes, mime_type="image/jpeg", existing_realized=None):
    """
    使用 Gemini Vision 自動判讀台灣券商 App（富邦/元大/中信/國泰/永豐等）的
    「已實現損益」或「庫存損益/未實現損益」截圖，回傳結構化明細。
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {
            "ok": False,
            "error": "尚未在 Render 環境變數設定 GEMINI_API_KEY（請至 Render → Environment 新增 GEMINI_API_KEY 即可啟用 AI 截圖辨識）。"
        }

    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    today_str = tw_today()
    prompt = f"""你是台灣證券對帳單與券商 App 截圖辨識專家（熟悉富邦 e點通/AI PRO、元大投資先生、國泰、中信、永豐大戶投、玉山、凱基等介面）。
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

請只回傳純 JSON（不要任何 markdown 標記或額外解釋），格式如下：
{{
  "mode": "realized" 或 "holdings",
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
            if mode not in ("realized", "holdings"):
                mode = "realized"
            broker = str(parsed.get("broker", "券商App截圖")).strip() or "券商App截圖"
            raw_items = parsed.get("items") or []

            # 建立防重複比對集合（針對已實現損益）
            dup_sigs = set()
            if existing_realized:
                for er in existing_realized:
                    dup_sigs.add((
                        str(er.get("date", "")).strip(),
                        normalize_code(er.get("code", "")) or str(er.get("name", "")).strip(),
                        int(round(clean_num(er.get("shares", 0)))),
                        int(round(clean_num(er.get("net_profit", 0)) / 10.0)),  # 容許 ±5 元四捨五入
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
