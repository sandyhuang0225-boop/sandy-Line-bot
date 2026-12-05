"""
第 5 格：家庭共同行事曆 ＋ 共同小目標提案板
- 全家三人公開可見（媽媽 Sandy、姊姊 迎昕、弟弟 力宇）
- 共同行事曆：支援手動新增、私人行程（可簡寫「🔒 私人行程」）、AI 拍班表截圖辨識（可先修改再寫入）、自動找出全家共同空檔
- 共同小目標：大事（旅遊）與小事（吃頓好吃的），只列預估總金額（不分攤、不連動金庫），表態（👍/🤔）＋留言＋媽媽拍板＋LINE 推播
"""

import calendar
import json
import logging
import re
import urllib.parse
import urllib.request
import uuid

logger = logging.getLogger("family_home")

CAL_CATEGORIES = [
    "打工／值班",
    "運動／比賽",
    "聚餐／私人",
    "回家／回南部",
    "放假／有空",
    "學校／其他",
]
BUSY_CATEGORIES = {"打工／值班", "運動／比賽", "聚餐／私人", "學校／其他"}
GOAL_STATUSES = ["💡 提案中", "🗣️ 討論中", "✅ 全家通過", "🎉 已完成"]


_WS_CACHE = {}


def _get_or_create_ws(sh, title, headers):
    import gspread
    if not sh:
        return None
    if title in _WS_CACHE:
        return _WS_CACHE[title]
    try:
        ws = sh.worksheet(title)
        _WS_CACHE[title] = ws
        return ws
    except gspread.exceptions.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=300, cols=len(headers))
        ws.update(range_name=f"A1:{chr(64 + len(headers))}1", values=[headers], value_input_option="USER_ENTERED")
        _WS_CACHE[title] = ws
        return ws


def get_cal_ws(sh):
    return _get_or_create_ws(
        sh,
        "小宇宙_共同行事曆",
        ["行程ID", "日期", "開始時間", "結束時間", "成員", "類型", "標題說明", "建立時間"],
    )


def get_goals_ws(sh):
    return _get_or_create_ws(
        sh,
        "小宇宙_共同小目標",
        ["提案ID", "類型", "標題", "提案人", "目標日期", "預估總金額", "計畫說明", "行程附件ID", "狀態", "媽媽拍板備註", "表態JSON", "留言JSON", "建立時間"],
    )


def load_calendar_events(sh, target_month=None):
    ws = get_cal_ws(sh)
    events = []
    if not ws:
        return events
    try:
        for idx, r in enumerate(ws.get_all_values()[1:], start=2):
            if len(r) < 5 or not r[0].strip():
                continue
            r = r + [""] * (8 - len(r))
            dt = r[1].strip()
            if target_month and not dt.startswith(target_month):
                continue
            events.append({
                "row": idx,
                "id": r[0].strip(),
                "date": dt,
                "start": r[2].strip() or "00:00",
                "end": r[3].strip() or "23:59",
                "member": r[4].strip(),
                "category": r[5].strip() or "學校／其他",
                "title": r[6].strip() or r[5].strip(),
                "created_at": r[7].strip(),
            })
    except Exception as e:
        logger.error(f"[Family] load_calendar_events error: {e}")
    events.sort(key=lambda x: (x["date"], x["start"]))
    return events


def compute_free_days(events, ym):
    """計算某月 (YYYY-MM) 三人皆有空的日期，區分「全天共同空檔」與「白天共同空檔（17:00 前皆無行程）」"""
    try:
        y, m = map(int, ym.split("-"))
        num_days = calendar.monthrange(y, m)[1]
    except Exception:
        return {"all_day": [], "daytime": []}
    by_day = {}
    for ev in events:
        if ev["date"].startswith(ym) and ev["category"] in BUSY_CATEGORIES:
            by_day.setdefault(ev["date"], []).append(ev)
    all_day, daytime = [], []
    for d in range(1, num_days + 1):
        ds = f"{ym}-{d:02d}"
        evs = by_day.get(ds, [])
        if not evs:
            all_day.append(ds)
        else:
            # 若所有忙碌行程都在 17:00 之後才開始，白天仍算共同空檔
            if all((e["start"] >= "17:00") for e in evs):
                daytime.append(ds)
    return {"all_day": all_day, "daytime": daytime}


def load_goals(sh, parse_int_fn):
    ws = get_goals_ws(sh)
    goals = []
    if not ws:
        return goals
    try:
        for idx, r in enumerate(ws.get_all_values()[1:], start=2):
            if len(r) < 4 or not r[0].strip():
                continue
            r = r + [""] * (13 - len(r))
            try:
                reacts = json.loads(r[10]) if r[10].strip() else {}
            except Exception:
                reacts = {}
            try:
                comments = json.loads(r[11]) if r[11].strip() else []
            except Exception:
                comments = []
            goals.append({
                "row": idx,
                "id": r[0].strip(),
                "kind": r[1].strip() or "旅遊大事",
                "title": r[2].strip(),
                "proposer": r[3].strip(),
                "target_date": r[4].strip(),
                "budget": parse_int_fn(r[5], 0),
                "plan": r[6].strip(),
                "pic_id": r[7].strip(),
                "status": r[8].strip() or "💡 提案中",
                "mom_note": r[9].strip(),
                "reacts": reacts if isinstance(reacts, dict) else {},
                "comments": comments if isinstance(comments, list) else [],
                "created_at": r[12].strip(),
            })
    except Exception as e:
        logger.error(f"[Family] load_goals error: {e}")
    goals.reverse()
    return goals


def analyze_schedule_screenshot(image_bytes, gemini_key, default_ym, mime_type="image/jpeg"):
    """Gemini Vision 辨識班表／排班／行程截圖（僅回傳預覽清單，不直接寫入月曆）"""
    if not gemini_key:
        return {"ok": False, "error": "尚未設定 GEMINI_API_KEY"}
    import base64
    b64_img = base64.b64encode(image_bytes).decode("utf-8")
    cats = "、".join(CAL_CATEGORIES)
    prompt = f"""
你是台灣排班表與行程截圖辨識專家。請仔細判讀這張工作班表、值班表、或手機行事曆截圖，列出每一筆日期與時段。
⚠️ 注意：絕對不要預設所有班都是晚班，請完全依照圖片實際顯示的時間判讀。
若年份未寫出，請預設使用「{default_ym[:4]}」（若截圖只有日期數字沒有月份，月份預設「{default_ym}」）。
若某天是「休／公休／放假」，category 填「放假／有空」，start="00:00", end="23:59"。
若沒有明確結束時間，請合理留白或依班別推測；全天事件填 start="00:00", end="23:59"。
category 只能選以下其中一個：{cats}

請只回傳純 JSON，不要任何額外文字：
{{
  "items": [
    {{"date": "{default_ym}-10", "start": "18:00", "end": "22:00", "category": "打工／值班", "title": "餐廳打工"}}
  ]
}}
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
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"```json\s*|\s*```", "", txt).strip()
            d = json.loads(txt)
            items = []
            for it in (d.get("items") or []):
                dt = str(it.get("date", "")).strip()
                if not re.match(r"^\d{4}-\d{2}-\d{2}$", dt):
                    continue
                cat = str(it.get("category", "打工／值班")).strip()
                if cat not in CAL_CATEGORIES:
                    cat = "打工／值班"
                items.append({
                    "date": dt,
                    "start": str(it.get("start", "09:00")).strip()[:5] or "09:00",
                    "end": str(it.get("end", "18:00")).strip()[:5] or "18:00",
                    "category": cat,
                    "title": (str(it.get("title", "")).strip() or cat)[:30],
                })
            if items:
                return {"ok": True, "items": items}
            last_err = "截圖中找不到明確日期或班表項目"
        except Exception as e:
            last_err = str(e)
            continue
    return {"ok": False, "error": last_err}


def analyze_goal_itinerary(image_bytes, text_hint, gemini_key, mime_type="image/jpeg"):
    """Gemini 協助整理旅遊行程截圖或貼上的計畫文字，萃取標題、日期、預估總金額與精簡行程"""
    if not gemini_key:
        return {"ok": False, "error": "尚未設定 GEMINI_API_KEY"}
    parts = []
    prompt = f"""
你是台灣家庭旅遊與聚餐計畫小幫手。請根據提供的截圖或文字內容，整理成一個共同小目標提案：
- title：精簡標題（20字內，例如「2027 過年沖繩 5 天 4 夜家族旅遊」）
- target_date：預計出發或聚餐日期 YYYY-MM-DD（看不出來請填空字串）
- budget：預估全家總金額（正整數台幣，看不出來填 0；不需計算每人分攤）
- plan：整理後的行程亮點與住宿／美食摘要（120字內，條列式）
補充文字：{text_hint or "（無）"}
請只回傳純 JSON：
{{"title": "...", "target_date": "", "budget": 0, "plan": "..."}}
"""
    parts.append({"text": prompt})
    if image_bytes:
        import base64
        parts.append({"inline_data": {"mime_type": mime_type or "image/jpeg", "data": base64.b64encode(image_bytes).decode("utf-8")}})
    body = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0.2, "response_mime_type": "application/json"},
    }
    last_err = "整理失敗"
    for model in ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash", "gemini-flash-latest"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"]
            txt = re.sub(r"```json\s*|\s*```", "", txt).strip()
            d = json.loads(txt)
            return {
                "ok": True,
                "title": str(d.get("title", "")).strip()[:40],
                "target_date": str(d.get("target_date", "")).strip()[:10],
                "budget": int(round(float(str(d.get("budget", 0)).replace(",", "") or 0))),
                "plan": str(d.get("plan", "")).strip()[:300],
            }
        except Exception as e:
            last_err = str(e)
            continue
    return {"ok": False, "error": last_err}
