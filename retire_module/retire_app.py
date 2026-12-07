"""
退休決策精算（手機雲端密碼版）Blueprint，掛載於 /retire
- 所有個人資料（生日、入職日、本薪等）僅存於私人 Google 試算表《退休決策_個人參數》，程式碼不含任何個人隱私。
- 必須攜帶正確密碼 (?key=...) 才能進入與存取 API，並加上 X-Robots-Tag: noindex, nofollow。
"""

import os
import logging
from flask import Blueprint, request, jsonify, render_template, send_from_directory, make_response

logger = logging.getLogger("retire_module")

_HERE = os.path.dirname(os.path.abspath(__file__))
retire_bp = Blueprint("retire_module", __name__, template_folder=_HERE)

RETIRE_ADMIN_KEY = os.environ.get("RETIRE_ADMIN_KEY", os.environ.get("FAMILY_ADMIN_KEY", "sandy_mom_0225"))

_LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>🔒 退休決策精算｜密碼驗證</title>
  <style>
    body { margin:0; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:18px;
      font-family:-apple-system,BlinkMacSystemFont,"Microsoft JhengHei",sans-serif;
      background:radial-gradient(circle at 80% 10%,#1e1b4b,#080d1a 60%); color:#f8fafc; }
    .box { width:100%; max-width:380px; background:#11192c; border:1px solid rgba(251,191,36,0.4);
      border-radius:18px; padding:24px 20px; text-align:center; }
    input { width:100%; box-sizing:border-box; padding:11px 12px; border-radius:10px; border:1px solid rgba(255,255,255,0.2);
      background:#080d1a; color:#fef08a; font-size:15px; margin:12px 0; text-align:center; }
    button { width:100%; padding:11px; border:none; border-radius:10px; background:linear-gradient(135deg,#f59e0b,#d97706);
      color:#0b1120; font-size:14.5px; font-weight:900; cursor:pointer; }
  </style>
</head>
<body>
  <div class="box">
    <div style="font-size:28px;">🔒</div>
    <h2 style="margin:6px 0;color:#fde68a;font-size:18px;">私人退休決策精算密碼鎖</h2>
    <p style="font-size:12.5px;color:#94a3b8;margin:0 0 8px;">請輸入專屬密碼以開啟個人資料與試算儀表板</p>
    {% if bad %}<div style="color:#fda4af;font-size:12px;font-weight:700;">❌ 密碼錯誤，請重新輸入</div>{% endif %}
    <form method="GET" action="/retire">
      <input type="password" name="key" placeholder="請輸入專屬密碼" required autofocus>
      <button type="submit">🔓 解鎖開啟</button>
    </form>
  </div>
</body>
</html>"""


def _is_authed():
    k = (request.args.get("key") or request.headers.get("X-Admin-Key") or "").strip()
    return bool(RETIRE_ADMIN_KEY and k == RETIRE_ADMIN_KEY)


def _noindex(resp):
    r = make_response(resp)
    r.headers["X-Robots-Tag"] = "noindex, nofollow"
    return r


def _load_cloud_cfg():
    cfg = {}
    try:
        from family_home import family_app as f
        sh = f.get_sheet()
        if not sh:
            return cfg
        ws = sh.worksheet("退休決策_個人參數")
        for r in ws.get_all_values()[1:]:
            if len(r) >= 2 and r[0].strip():
                cfg[r[0].strip()] = r[1].strip()
    except Exception as e:
        logger.warning(f"[Retire] load cloud cfg failed: {e}")
    return cfg


@retire_bp.route("", methods=["GET"])
@retire_bp.route("/", methods=["GET"])
def retire_home():
    if not _is_authed():
        bad = bool(request.args.get("key"))
        from flask import render_template_string
        return _noindex(make_response(render_template_string(_LOGIN_HTML, bad=bad), 403 if bad else 401))
    cloud_cfg = _load_cloud_cfg()
    return _noindex(render_template("retire_template.html", cloud_cfg=cloud_cfg, admin_key=RETIRE_ADMIN_KEY))


@retire_bp.route("/assets/<path:filename>", methods=["GET"])
def retire_assets(filename):
    if not _is_authed():
        return _noindex(make_response("Forbidden", 403))
    if filename not in ("policy_db.js", "stage2_app.js", "stage2.css"):
        return _noindex(make_response("Not Found", 404))
    return _noindex(send_from_directory(_HERE, filename))


@retire_bp.route("/api/save", methods=["POST"])
def retire_save():
    if not _is_authed():
        return jsonify({"ok": False, "error": "無權限"}), 403
    d = request.get_json(silent=True) or {}
    try:
        from family_home import family_app as f
        sh = f.get_sheet()
        ws = sh.worksheet("退休決策_個人參數")
        rows = ws.get_all_values()
        updates = []
        for idx, r in enumerate(rows[1:], start=2):
            k = r[0].strip() if r else ""
            if k in d and d[k] is not None and str(d[k]).strip() != "":
                updates.append({"range": f"B{idx}", "values": [[str(d[k]).strip()]]})
        if updates:
            ws.batch_update(updates, value_input_option="USER_ENTERED")
        return jsonify({"ok": True, "updated": len(updates)})
    except Exception as e:
        logger.error(f"[Retire] save failed: {e}")
        return jsonify({"ok": False, "error": str(e)}), 500
