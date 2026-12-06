"""
迎力(盈利)小宇宙 — 手機版互動儀表板 HTML 模板集合
"""

BASE_STYLE = """
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<style>
  :root {
    --bg: #0f172a;
    --bg2: #1e293b;
    --card: #1e293b;
    --card-light: #ffffff;
    --gold: #f59e0b;
    --gold-soft: #fde68a;
    --amber: #d97706;
    --mint: #10b981;
    --sky: #38bdf8;
    --rose: #fb7185;
    --purple: #a78bfa;
    --text: #f8fafc;
    --muted: #94a3b8;
    --border: rgba(255,255,255,0.10);
  }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif;
    background: radial-gradient(circle at top right, #1e1b4b 0%, #0f172a 55%, #090d1a 100%);
    color: var(--text);
    min-height: 100vh;
    padding-bottom: 48px;
  }
  .wrap { max-width: 540px; margin: 0 auto; padding: 16px 14px 32px; }
  .brand-bar {
    display: flex; align-items: center; justify-content: space-between;
    margin-bottom: 14px; padding: 4px 2px;
  }
  .brand-title {
    font-size: 16px; font-weight: 800; letter-spacing: .5px;
    background: linear-gradient(90deg, #fde68a, #f59e0b, #fbbf24);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }
  .badge {
    display: inline-flex; align-items: center; gap: 4px;
    padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700;
    background: rgba(245,158,11,0.16); color: #fde68a; border: 1px solid rgba(245,158,11,0.35);
  }
  .badge-mint { background: rgba(16,185,129,0.16); color: #6ee7b7; border-color: rgba(16,185,129,0.35); }
  .badge-sky { background: rgba(56,189,248,0.16); color: #7dd3fc; border-color: rgba(56,189,248,0.35); }
  .badge-rose { background: rgba(251,113,133,0.16); color: #fda4af; border-color: rgba(251,113,133,0.35); }
  .badge-purple { background: rgba(167,139,250,0.18); color: #ddd6fe; border-color: rgba(167,139,250,0.4); }
  .card {
    background: rgba(30,41,59,0.88);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 16px;
    margin-bottom: 14px;
    backdrop-filter: blur(8px);
    box-shadow: 0 10px 28px rgba(0,0,0,0.28);
  }
  .card-gold {
    background: linear-gradient(135deg, rgba(245,158,11,0.20) 0%, rgba(30,41,59,0.95) 65%);
    border: 1px solid rgba(251,191,36,0.42);
  }
  .card-secret {
    background: linear-gradient(135deg, rgba(244,63,94,0.20) 0%, rgba(88,28,135,0.45) 55%, rgba(30,41,59,0.95) 100%);
    border: 1px solid rgba(251,113,133,0.45);
  }
  .sec-title {
    font-size: 15px; font-weight: 800; color: #fde68a;
    margin: 0 0 12px; display: flex; align-items: center; gap: 6px;
  }
  .hero-num { font-size: 32px; font-weight: 900; letter-spacing: -0.5px; color: #fff; margin: 4px 0; }
  .sub-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 12px; }
  .sub-grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px; margin-top: 10px; }
  .mini-box {
    background: rgba(15,23,42,0.55); border: 1px solid rgba(255,255,255,0.07);
    border-radius: 12px; padding: 10px 12px;
  }
  .mini-label { font-size: 11px; color: var(--muted); margin-bottom: 4px; }
  .mini-val { font-size: 16px; font-weight: 800; color: #f8fafc; }
  .pos { color: #34d399; }
  .neg { color: #fb7185; }
  .gold-txt { color: #fbbf24; }
  .muted { color: var(--muted); font-size: 12px; line-height: 1.55; }
  .progress-wrap {
    width: 100%; height: 12px; background: rgba(15,23,42,0.75);
    border-radius: 999px; overflow: hidden; margin: 8px 0; border: 1px solid rgba(255,255,255,0.08);
  }
  .progress-fill {
    height: 100%; border-radius: 999px;
    background: linear-gradient(90deg, #f59e0b, #fde047);
    transition: width .4s ease;
  }
  .row-item {
    display: flex; justify-content: space-between; align-items: center;
    padding: 10px 0; border-bottom: 1px solid rgba(255,255,255,0.07);
  }
  .row-item:last-child { border-bottom: none; padding-bottom: 0; }
  .pill-nav { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
  .pill-btn {
    flex: 1; min-width: 90px; text-align: center; text-decoration: none;
    padding: 9px 10px; border-radius: 12px; font-size: 13px; font-weight: 700;
    background: rgba(30,41,59,0.9); color: #cbd5e1; border: 1px solid var(--border);
  }
  .pill-btn.active {
    background: linear-gradient(135deg, #f59e0b, #d97706); color: #0f172a; border-color: #fbbf24;
  }
  .pill-btn.secret-pill {
    background: linear-gradient(135deg, #ec4899, #9333ea); color: #fff; border-color: #f472b6;
  }
  .btn {
    display: inline-block; width: 100%; padding: 12px 16px; border: none; border-radius: 12px;
    font-size: 15px; font-weight: 800; cursor: pointer; text-align: center; text-decoration: none;
    background: linear-gradient(135deg, #f59e0b, #d97706); color: #0f172a;
    box-shadow: 0 6px 18px rgba(245,158,11,0.28);
  }
  .btn-mint { background: linear-gradient(135deg, #10b981, #059669); color: #fff; }
  .btn-rose { background: linear-gradient(135deg, #f43f5e, #be123c); color: #fff; }
  .btn-ghost {
    background: rgba(255,255,255,0.07); color: #e2e8f0; border: 1px solid rgba(255,255,255,0.14);
    box-shadow: none;
  }
  .btn-sm { padding: 8px 12px; font-size: 13px; width: auto; }
  input, select, textarea {
    width: 100%; padding: 11px 12px; border-radius: 11px; border: 1px solid rgba(255,255,255,0.16);
    background: rgba(15,23,42,0.85); color: #fff; font-size: 15px; outline: none;
    font-family: inherit;
  }
  input:focus, select:focus, textarea:focus { border-color: #fbbf24; }
  label.fld-label { display: block; font-size: 12px; color: #cbd5e1; margin: 10px 0 5px; font-weight: 700; }
  .toast {
    position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%);
    background: #10b981; color: #fff; padding: 10px 18px; border-radius: 999px;
    font-size: 13px; font-weight: 700; box-shadow: 0 8px 24px rgba(0,0,0,0.4);
    display: none; z-index: 999;
  }
  .nav-footer {
    display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin-top: 18px;
  }
  .nav-footer a {
    text-decoration: none; text-align: center; padding: 9px 4px; border-radius: 10px;
    background: rgba(30,41,59,0.75); border: 1px solid rgba(255,255,255,0.08);
    color: #cbd5e1; font-size: 12px; font-weight: 700;
  }
</style>
"""

VAULT_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>💰 我的金庫與複利成長｜{{ brand }}</title>
  """ + BASE_STYLE + """
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div style="display:flex;align-items:center;gap:8px;">
      <img src="/family/avatar.jpg?v=2" alt="迎力小宇宙" style="width:36px;height:36px;border-radius:50%;border:2px solid #fbbf24;object-fit:cover;">
      <div class="brand-title">✨ {{ brand }}</div>
    </div>
    <span class="badge">💰 {{ member }}的專屬金庫</span>
  </div>

  {% if is_mom %}
  <div class="pill-nav">
    <a class="pill-btn {% if member=='迎昕' %}active{% endif %}" href="/family/vault?role=迎昕&key={{ admin_key }}">👩 迎昕金庫</a>
    <a class="pill-btn {% if member=='力宇' %}active{% endif %}" href="/family/vault?role=力宇&key={{ admin_key }}">🧑 力宇金庫</a>
    <a class="pill-btn secret-pill" href="/family/mom_secret?key={{ admin_key }}">🎁 媽媽秘密存摺</a>
  </div>
  {% endif %}

  <!-- Hero 總資產 -->
  <div class="card card-gold">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
      <span class="muted" style="color:#fde68a;font-weight:700;">{{ member }}・證券投資總資產（即時股價）</span>
      <div style="display:flex;gap:6px;align-items:center;">
        <button id="syncBtn" onclick="syncLivePrices()" style="background:rgba(16,185,129,0.2);color:#6ee7b7;border:1px solid rgba(16,185,129,0.45);border-radius:999px;padding:4px 10px;font-size:11px;font-weight:800;cursor:pointer;">🔄 同步現價與配息</button>
        <span class="badge badge-purple">🔒 媽媽代管守護中</span>
      </div>
    </div>
    <div class="hero-num">NT$ {{ "{:,}".format(summary.total_value) }}</div>
    <div class="muted" style="color:#e2e8f0;">
      含股票現值 NT$ {{ "{:,}".format(summary.stock_value) }} ＋ 交割戶現金 NT$ {{ "{:,}".format(summary.cash_value) }}
    </div>
    <div class="sub-grid">
      <div class="mini-box">
        <div class="mini-label">累計投入總本金</div>
        <div class="mini-val">NT$ {{ "{:,}".format(summary.net_principal) }}</div>
        {% if self_saved and self_saved > 0 %}
        <div class="muted" style="font-size:10.5px;margin-top:2px;color:#6ee7b7;font-weight:700;">🌟 媽媽起跑 ${{ "{:,}".format(mom_base) }} ＋ 自存與回饋 ${{ "{:,}".format(self_saved) }}</div>
        {% else %}
        <div class="muted" style="font-size:10.5px;margin-top:2px;">現股＋現金成本 ${{ "{:,}".format(summary.total_cost) }}</div>
        {% endif %}
      </div>
      <div class="mini-box">
        <div class="mini-label">🏆 含息累積總獲利（真實報酬率）</div>
        <div class="mini-val {% if summary.total_gain >= 0 %}pos{% else %}neg{% endif %}">
          {% if summary.total_gain >= 0 %}+{% endif %}{{ "{:,}".format(summary.total_gain) }}
          <span style="font-size:12px;">({% if summary.roi_pct >= 0 %}+{% endif %}{{ summary.roi_pct }}%)</span>
        </div>
        <div class="muted" style="font-size:10.5px;margin-top:2px;">未實現＋已實現＋實領配息</div>
      </div>
    </div>
    <div class="sub-grid-3">
      <div class="mini-box">
        <div class="mini-label">📈 現股未實現 ({{ summary.unrealized_roi_pct }}%)</div>
        <div class="mini-val {% if summary.unrealized_gain >= 0 %}pos{% else %}neg{% endif %}" style="font-size:14px;">
          {% if summary.unrealized_gain >= 0 %}+{% endif %}{{ "{:,}".format(summary.unrealized_gain) }}
        </div>
      </div>
      <div class="mini-box">
        <div class="mini-label">💰 賣股已實現{% if summary.realized_cost > 0 %} ({{ summary.realized_roi_pct }}%){% endif %}</div>
        <div class="mini-val {% if summary.realized_profit >= 0 %}pos{% else %}neg{% endif %}" style="font-size:14px;">
          {% if summary.realized_profit >= 0 %}+{% endif %}{{ "{:,}".format(summary.realized_profit) }}
        </div>
      </div>
      <div class="mini-box">
        <div class="mini-label">🎁 累積實領配息</div>
        <div class="mini-val gold-txt" style="font-size:14px;">+{{ "{:,}".format(summary.total_div) }}</div>
      </div>
    </div>
    <div style="margin-top:10px;background:rgba(15,23,42,0.55);border:1px solid rgba(56,189,248,0.28);border-radius:11px;padding:9px 12px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
      <span style="font-size:12px;color:#bae6fd;font-weight:700;">💵 現有持股預估年領股息（稅後收入）</span>
      <span style="font-size:13.5px;color:#fde68a;font-weight:900;">約 NT$ {{ "{:,}".format(summary.est_annual_div) }}／年（稅後殖利率 {{ summary.est_yield_pct }}%）</span>
    </div>
    <div class="muted" style="margin-top:10px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.12);color:#fef3c7;">
      🔓 解鎖條件：{{ cfg.unlock_rule }}
    </div>
  </div>

  <!-- 持股明細 -->
  <div class="card">
    <div class="sec-title">📦 我的股票戶頭明細（上市／上櫃即時現價）</div>
    {% for h in holdings %}
    <div class="row-item">
      <div style="padding-right:8px;">
        <div style="font-weight:800;font-size:14px;">
          {{ h.name }}
          <span class="badge {% if h.ticker=='CASH' %}badge-sky{% else %}badge-mint{% endif %}" style="font-size:10px;padding:2px 7px;margin-left:4px;">{{ h.category }}</span>
        </div>
        <div class="muted">
          {% if h.ticker=='CASH' %}
            尚未投入股市之現金餘額
          {% else %}
            {{ h.ticker }}｜{{ "{:,}".format(h.shares) }} 股 × 現價 ${{ h.price }}
          {% endif %}
        </div>
        {% if h.est_annual_div and h.est_annual_div > 0 %}
        <div class="muted" style="font-size:11px;color:#7dd3fc;">🎁 預估稅後年息：約 ${{ "{:,}".format(h.est_annual_div) }}／年（{{ h.div_freq }}・近1年 ${{ h.annual_div_per_share }}/股）</div>
        {% endif %}
        {% if h.note %}
        <div class="muted" style="font-size:11px;color:#fbbf24;">※ {{ h.note }}</div>
        {% endif %}
      </div>
      <div style="text-align:right;white-space:nowrap;">
        <div style="font-weight:900;font-size:15px;">${{ "{:,}".format(h.value) }}</div>
        <div class="muted" style="font-size:11px;">成本 ${{ "{:,}".format(h.cost) }}</div>
        {% if h.ticker != 'CASH' and h.cost > 0 %}
        <div class="{% if h.unrealized >= 0 %}pos{% else %}neg{% endif %}" style="font-size:11px;font-weight:800;">
          {% if h.unrealized >= 0 %}+{% endif %}${{ "{:,}".format(h.unrealized) }} ({{ h.unrealized_pct }}%)
        </div>
        {% endif %}
      </div>
    </div>
    {% endfor %}
  </div>

  <!-- 🏆 媽媽代管已實現賣股戰績 -->
  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
      <div class="sec-title" style="margin:0;">🏆 媽媽代管・賣股已實現戰績</div>
      {% if profits and profits.realized_cost > 0 %}
      <span class="badge badge-mint">報酬率 {{ profits.realized_roi_pct }}%</span>
      {% endif %}
    </div>
    {% if profits and profits.realized_list %}
      {% for p in profits.realized_list %}
      <div class="row-item">
        <div>
          <div style="font-weight:800;font-size:14px;">{{ p.name }} <span class="muted" style="font-size:11px;">{{ p.code }}</span></div>
          <div class="muted">{{ p.date }}｜{{ "{:,}".format(p.shares) }} 股{% if p.cost > 0 %}｜原本金 ${{ "{:,}".format(p.cost) }}{% endif %}</div>
          {% if p.note %}<div class="muted" style="font-size:11px;color:#fbbf24;">※ {{ p.note }}</div>{% endif %}
        </div>
        <div style="text-align:right;">
          <div class="{% if p.amount >= 0 %}pos{% else %}neg{% endif %}" style="font-weight:900;font-size:15px;">{% if p.amount >= 0 %}+{% endif %}${{ "{:,}".format(p.amount) }}</div>
          {% if p.cost > 0 %}<div class="muted" style="font-size:11px;color:#6ee7b7;">{% if p.roi_pct >= 0 %}+{% endif %}{{ p.roi_pct }}%</div>{% endif %}
        </div>
      </div>
      {% endfor %}
    {% else %}
      <div class="muted">目前尚未登記賣股已實現戰績，待媽媽匯入歷史操盤獲利後即會完整顯示 ✨</div>
    {% endif %}
  </div>

  <!-- 🎁 ETF 配息入帳紀錄 -->
  <div class="card">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
      <div class="sec-title" style="margin:0;">🎁 ETF 配息入帳紀錄（除息自動入帳）</div>
      <span class="badge">累計實領 +${{ "{:,}".format(summary.total_div) }}</span>
    </div>
    {% if profits and profits.div_by_stock %}
    <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px;">
      {% for ds in profits.div_by_stock %}
      <span style="background:rgba(15,23,42,0.7);border:1px solid rgba(251,191,36,0.3);border-radius:999px;padding:4px 10px;font-size:11.5px;color:#fde68a;font-weight:700;">
        {{ ds.name }}（{{ ds.count }}次）+${{ "{:,}".format(ds.total) }}
      </span>
      {% endfor %}
    </div>
    {% endif %}
    {% if profits and profits.dividend_list %}
      {% for dv in profits.dividend_list %}
      <div class="row-item {% if loop.index > 6 %}div-extra{% endif %}" {% if loop.index > 6 %}style="display:none;"{% endif %}>
        <div>
          <div style="font-weight:800;font-size:14px;">{{ dv.name }} <span class="muted" style="font-size:11px;">{{ dv.code }}</span></div>
          <div class="muted">{{ dv.date }}{% if dv.shares > 0 %}｜{{ "{:,}".format(dv.shares) }} 股{% endif %}{% if dv.note %}｜{{ dv.note }}{% endif %}</div>
        </div>
        <div style="text-align:right;">
          <div class="gold-txt" style="font-weight:900;font-size:15px;">+${{ "{:,}".format(dv.amount) }}</div>
        </div>
      </div>
      {% endfor %}
      {% if profits.dividend_list|length > 6 %}
      <button id="toggleDivBtn" class="btn btn-ghost btn-sm" style="width:100%;margin-top:10px;" onclick="toggleAllDivs()">
        🔽 展開查看全部 {{ profits.dividend_list|length }} 筆歷史除息明細
      </button>
      {% endif %}
    {% else %}
      <div class="muted">系統已開啟公開除息日曆自動派息引擎，每次除息皆會自動入帳並計入真實報酬率 🌱</div>
    {% endif %}
  </div>

  <!-- 媽媽的公平起跑線（字體與完成度放大醒目版） -->
  <div class="card" style="border-color:rgba(251,191,36,0.38);">
    <div class="sec-title" style="font-size:17px;">⚖️ 媽媽一碗水端平・成年起跑支持</div>
    <div class="row-item" style="padding:12px 0;">
      <div style="padding-right:10px;">
        <div style="font-weight:900;font-size:16.5px;color:#fff;">🧧 紅包投資起跑本金</div>
        <div class="muted" style="font-size:13px;margin-top:3px;">迎昕 & 力宇每人同等 35 萬元，已全額到位複利滾動</div>
      </div>
      <span class="badge badge-mint" style="font-size:16px;padding:6px 13px;font-weight:900;white-space:nowrap;">NT$ {{ "{:,}".format(cfg.red_envelope) }}</span>
    </div>

    <div style="padding-top:14px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
        <div style="font-weight:900;font-size:16.5px;color:#fff;">🎓 86.8 萬成年起跑額度</div>
        {% if member == '迎昕' %}
          <span class="badge badge-mint" style="font-size:14px;padding:6px 12px;font-weight:900;">大學 4 年支持中（85%）</span>
        {% else %}
          <span class="badge" style="font-size:14.5px;padding:6px 13px;font-weight:900;">已完成 {{ cfg.dca_done }} / {{ cfg.dca_total }} 期{% if cfg.dca_done == 0 %}（2027/01 啟動）{% endif %}</span>
        {% endif %}
      </div>

      {% if member == '迎昕' %}
        <div class="muted" style="margin-top:8px;font-size:13px;line-height:1.6;">
          對照大學四年學雜費（8學期）＋生活住宿費（48個月）共 <b>NT$ {{ "{:,}".format(cfg.edu_quota) }}</b>，媽媽全額支持妳安心完成學業，2027/07 畢業還可領取終身學習獎勵金 NT$ {{ "{:,}".format(cfg.reward_high) }}！
        </div>
        <div class="progress-wrap" style="height:18px;margin:10px 0;"><div class="progress-fill" style="width:85%;"></div></div>
        <div style="display:flex;justify-content:space-between;font-size:14px;font-weight:800;color:#fde68a;">
          <span>大學就讀完成度 85%</span><span>目標 NT$ {{ "{:,}".format(cfg.edu_quota) }} 🎓</span>
        </div>
      {% else %}
        <div class="muted" style="margin-top:8px;font-size:13px;line-height:1.6;">
          與姊姊大學四年同等額度 <b style="color:#fde68a;">NT$ {{ "{:,}".format(cfg.edu_quota) }}</b>！自 2027 年起媽媽每月固定定期定額撥款 <b>NT$ {{ "{:,}".format(cfg.dca_monthly) }}</b>（共 {{ cfg.dca_total }} 期）幫你存入股票戶頭複利；日後想升學進修也可核銷學費！
        </div>
        {% set pct = ((cfg.dca_done / cfg.dca_total) * 100) | round(1) %}
        <div class="progress-wrap" style="height:18px;margin:10px 0;"><div class="progress-fill" style="width:{{ [pct, 2] | max if cfg.dca_done > 0 else 0 }}%;"></div></div>
        <div style="display:flex;justify-content:space-between;font-size:14px;font-weight:800;color:#fde68a;">
          <span>已累積撥款 NT$ {{ "{:,}".format(cfg.dca_done * cfg.dca_monthly) }}</span>
          <span>總額 NT$ {{ "{:,}".format(cfg.edu_quota) }}（{{ pct }}%）</span>
        </div>
      {% endif %}
    </div>
  </div>

  <!-- 複利魔法模擬器 -->
  <div class="card">
    <div class="sec-title">📈 複利魔法成長模擬（年化 {{ cfg.cagr }}%）</div>
    <div class="muted">拖動下方滑桿，看看如果你每個月從薪水「先存」一筆錢進投資戶，加上現在的金庫本金，未來會變出多少錢！</div>

    <label class="fld-label">我每個月自己多存：<span id="mSaveTxt" class="gold-txt" style="font-size:16px;">NT$ 8,000</span></label>
    <input type="range" id="mSave" min="0" max="30000" step="1000" value="8000" oninput="calcCompound()" style="padding:0;accent-color:#f59e0b;">

    <div class="sub-grid-3" style="margin-top:12px;">
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">5 年後</div>
        <div class="mini-val pos" id="y5Val">-</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">10 年後</div>
        <div class="mini-val gold-txt" id="y10Val">-</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">15 年後</div>
        <div class="mini-val" style="color:#c4b5fd;" id="y15Val">-</div>
      </div>
    </div>

    <div id="chartBox" style="margin-top:14px;background:rgba(15,23,42,0.6);border-radius:12px;padding:12px;">
      <svg id="compSvg" viewBox="0 0 360 150" style="width:100%;height:auto;display:block;"></svg>
    </div>
    <div class="muted" style="margin-top:8px;text-align:center;">
      💡 只要不中途領出來花掉，時間就是你最強的「盈利小宇宙」引擎！
    </div>
  </div>

  <div style="margin-top:16px;">
    <a class="btn btn-ghost" href="/family/calculator?role={{ member }}">📊 前往「領薪先存後花」計算器試算薪水分配</a>
  </div>
</div>

<script>
async function syncLivePrices() {
  const btn = document.getElementById('syncBtn');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 同步中...'; }
  try {
    const r = await fetch('/family/api/sync_prices', {method: 'POST'});
    const d = await r.json();
    if (d.ok) location.reload();
    else { alert(d.error || '同步失敗'); if (btn) { btn.disabled = false; btn.textContent = '🔄 同步現價與配息'; } }
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = '🔄 同步現價與配息'; }
  }
}
let _divExpanded = false;
function toggleAllDivs() {
  _divExpanded = !_divExpanded;
  document.querySelectorAll('.div-extra').forEach(el => { el.style.display = _divExpanded ? 'flex' : 'none'; });
  const b = document.getElementById('toggleDivBtn');
  if (b) b.textContent = _divExpanded ? '🔼 收合歷史配息明細' : '🔽 展開查看全部 {{ profits.dividend_list|length if profits else 0 }} 筆歷史除息明細';
}
const BASE_VAL = {{ summary.total_value }};
const EXTRA_DCA = {% if member == '力宇' %}{{ cfg.dca_monthly }}{% else %}0{% endif %};
const DCA_REM_MONTHS = {% if member == '力宇' %}{{ [cfg.dca_total - cfg.dca_done, 0] | max }}{% else %}0{% endif %};
const ANNUAL_R = {{ cfg.cagr }} / 100.0;

function simulate(years, monthlySelf) {
  let r = ANNUAL_R / 12.0;
  let val = BASE_VAL;
  let totalMonths = years * 12;
  for (let m = 1; m <= totalMonths; m++) {
    let momAdd = (m <= DCA_REM_MONTHS) ? EXTRA_DCA : 0;
    val = val * (1 + r) + monthlySelf + momAdd;
  }
  return Math.round(val);
}

function fmtWan(n) {
  return (n / 10000).toFixed(1) + ' 萬';
}

function calcCompound() {
  const mSave = parseInt(document.getElementById('mSave').value, 10) || 0;
  document.getElementById('mSaveTxt').textContent = 'NT$ ' + mSave.toLocaleString();
  const y5 = simulate(5, mSave);
  const y10 = simulate(10, mSave);
  const y15 = simulate(15, mSave);
  document.getElementById('y5Val').textContent = fmtWan(y5);
  document.getElementById('y10Val').textContent = fmtWan(y10);
  document.getElementById('y15Val').textContent = fmtWan(y15);

  const pts = [];
  for (let y = 0; y <= 15; y += 3) {
    pts.push({y: y, v: simulate(y, mSave)});
  }
  const maxV = Math.max(...pts.map(p => p.v), 100000);
  const W = 360, H = 150, padL = 18, padR = 18, padT = 24, padB = 26;
  const coords = pts.map((p, i) => {
    const x = padL + (i / (pts.length - 1)) * (W - padL - padR);
    const y = (H - padB) - (p.v / maxV) * (H - padT - padB);
    return {x, y, label: p.y + '年', val: fmtWan(p.v)};
  });
  const linePath = coords.map((c, i) => (i === 0 ? 'M' : 'L') + c.x.toFixed(1) + ',' + c.y.toFixed(1)).join(' ');
  const areaPath = linePath + ` L${coords[coords.length-1].x.toFixed(1)},${H-padB} L${coords[0].x.toFixed(1)},${H-padB} Z`;
  let svg = `
    <defs>
      <linearGradient id="gArea" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.45"/>
        <stop offset="100%" stop-color="#f59e0b" stop-opacity="0.02"/>
      </linearGradient>
    </defs>
    <path d="${areaPath}" fill="url(#gArea)"/>
    <path d="${linePath}" fill="none" stroke="#fbbf24" stroke-width="3" stroke-linecap="round"/>
  `;
  coords.forEach(c => {
    svg += `<circle cx="${c.x.toFixed(1)}" cy="${c.y.toFixed(1)}" r="4.5" fill="#fde68a" stroke="#0f172a" stroke-width="2"/>`;
    svg += `<text x="${c.x.toFixed(1)}" y="${(c.y - 9).toFixed(1)}" text-anchor="middle" fill="#fde68a" font-size="10" font-weight="700">${c.val}</text>`;
    svg += `<text x="${c.x.toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="#94a3b8" font-size="10">${c.label}</text>`;
  });
  document.getElementById('compSvg').innerHTML = svg;
}
calcCompound();
</script>
</body>
</html>
"""

CALCULATOR_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>📊 領薪先存後花計算器｜{{ brand }}</title>
  """ + BASE_STYLE + """
  <style>
    .bar-stack { display: flex; height: 18px; border-radius: 999px; overflow: hidden; margin: 12px 0; background: #0f172a; }
    .bar-save { background: linear-gradient(90deg, #38bdf8, #0284c7); transition: width .3s; }
    .bar-home { background: linear-gradient(90deg, #f59e0b, #d97706); transition: width .3s; }
    .bar-free { background: linear-gradient(90deg, #10b981, #059669); transition: width .3s; }
    .quick-chips { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
    .chip {
      padding: 6px 10px; border-radius: 999px; font-size: 12px; font-weight: 700;
      background: rgba(255,255,255,0.08); color: #e2e8f0; border: 1px solid rgba(255,255,255,0.12);
      cursor: pointer;
    }
    .chip:active { background: #f59e0b; color: #0f172a; }
  </style>
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div class="brand-title">✨ {{ brand }}</div>
    <span class="badge badge-sky">📊 先存後花計算器</span>
  </div>

  <div class="card card-gold">
    <div class="sec-title">💡 鐵律：薪水一入帳，先存投資＋盡責家用，剩下的再安心花！</div>
    <div class="muted" style="margin-bottom:8px;color:#fef3c7;">✨ 本制度自 <b>2027 年 1 月 1 日</b> 正式啟動！目前第一桶存金與第二桶家用預設為 $0，可自由拉動滑桿試算規劃：</div>
    <label class="fld-label">1. 選擇成員身分（家用金額 2027 年家庭會議討論後再確認）</label>
    <select id="modeSel" onchange="onModeChange()">
      <option value="力宇|{{ cfg.liyu_home }}" {% if role!='迎昕' %}selected{% endif %}>🧑 力宇（目前家用 ${{ "{:,}".format(cfg.liyu_home) }}・2027/01 啟動）</option>
      <option value="迎昕|{{ cfg.yingxin_home }}" {% if role=='迎昕' %}selected{% endif %}>👩 迎昕（目前家用 ${{ "{:,}".format(cfg.yingxin_home) }}・2027/01 啟動）</option>
    </select>

    <label class="fld-label">2. 輸入本月實領薪水（元）</label>
    <input type="number" id="salaryInp" value="0" min="0" step="500" oninput="onSalaryOrSlider()">

    <label class="fld-label">3. 先存進股票投資戶的比例：<span id="pctLbl" class="gold-txt" style="font-size:16px;">0%</span> <span id="pctMood" class="badge badge-sky" style="margin-left:6px;">拉動滑桿開始試算</span></label>
    <input type="range" id="savePct" min="0" max="75" step="5" value="0" oninput="onSalaryOrSlider()" style="padding:0;accent-color:#38bdf8;">

    <label class="fld-label" style="margin-top:8px;">4. 本月決定投入「第一桶存金」金額（可拉上方滑桿或直接打整數）：</label>
    <input type="number" id="saveInp" value="0" min="0" step="1000" oninput="onDirectSaveInput()">
  </div>

  <!-- 三桶金結果 -->
  <div class="card">
    <div class="sec-title">🪣 發薪日隔天・自動分流三桶金</div>
    <div class="bar-stack">
      <div id="bSave" class="bar-save" style="width:30%"></div>
      <div id="bHome" class="bar-home" style="width:16%"></div>
      <div id="bFree" class="bar-free" style="width:54%"></div>
    </div>

    <div class="row-item">
      <div>
        <div style="font-weight:800;color:#7dd3fc;">🟦 第一桶：先存投資金（與家用合併先轉媽媽帳戶）</div>
        <div class="muted">先整筆轉入媽媽帳戶核對，確認收足後再由媽媽轉匯至你的證券戶買股滾複利！</div>
      </div>
      <div style="font-size:18px;font-weight:900;color:#38bdf8;" id="saveAmt">$0</div>
    </div>

    <div class="row-item">
      <div>
        <div style="font-weight:800;color:#fde68a;">🟧 第二桶：汐止家共同分攤（同筆轉入媽媽帳戶）</div>
        <div class="muted">與第一桶存金加總「一筆轉給媽媽」最清楚，對帳後即點亮透明帳本！</div>
      </div>
      <div style="font-size:18px;font-weight:900;color:#fbbf24;" id="homeAmt">$0</div>
    </div>

    <div class="row-item">
      <div>
        <div style="font-weight:800;color:#6ee7b7;">🟩 第三桶：本月可安心自由花用</div>
        <div class="muted" id="dailyTxt">平均每天可安心花 $0 元，完全沒有罪惡感！</div>
      </div>
      <div style="font-size:18px;font-weight:900;color:#34d399;" id="freeAmt">$0</div>
    </div>
  </div>

  <!-- 複利激勵 -->
  <div class="card" style="border-color:rgba(56,189,248,0.4);">
    <div class="sec-title" style="color:#7dd3fc;">🚀 照你現在這樣先存，未來會長出多少錢？</div>
    <div class="muted">以年化報酬率 {{ cagr }}% 複利計算（還不含你原本的 35 萬金庫喔！）：</div>
    <div class="sub-grid">
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">堅持 5 年多出</div>
        <div class="mini-val pos" id="f5">-</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">堅持 10 年多出</div>
        <div class="mini-val gold-txt" id="f10">-</div>
      </div>
    </div>
    <div class="muted" style="margin-top:10px;">
      💡 銀行設定小技巧：在你的薪轉銀行 App 把第一桶存金＋第二桶家用一次轉給媽媽帳戶，剩下留在戶頭的就能放心花！
    </div>
  </div>

  <!-- 💸 本月轉帳確認與一鍵通知媽媽 -->
  <div class="card" style="border-color:rgba(245,158,11,0.55);background:linear-gradient(145deg,rgba(245,158,11,0.16),rgba(30,41,59,0.96));">
    <div class="sec-title">💸 合併轉入媽媽帳戶・一鍵通知媽媽對帳</div>
    <div style="background:rgba(245,158,11,0.14);border:1px solid rgba(251,191,36,0.4);border-radius:10px;padding:9px 11px;margin-bottom:10px;font-size:12px;color:#fef3c7;line-height:1.55;">
      📌 <b>轉帳規則（必讀）</b>：請將「<b>第一桶存金 ＋ 第二桶家用</b>」合併成<b>一整筆總金額</b>，直接轉入<b>【媽媽 Sandy 的銀行帳戶】</b>！<br>
      媽媽核對帳戶確實收足全額後，才會按下確認，並由媽媽再轉匯至你的證券戶買股滾複利喔！
    </div>
    <div style="background:rgba(15,23,42,0.65);border:1px solid rgba(255,255,255,0.10);border-radius:12px;padding:10px 12px;margin-bottom:10px;font-size:13px;">
      <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
        <span style="color:#7dd3fc;font-weight:700;">🟦 第一桶存金（媽媽對帳後代轉證券戶）</span>
        <b id="sumSaveTxt" style="color:#38bdf8;">$0</b>
      </div>
      <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
        <span style="color:#fde68a;font-weight:700;">🟧 第二桶家用（對帳後帶入透明開支）</span>
        <b id="sumHomeTxt" style="color:#fbbf24;">$0</b>
      </div>
      <div style="display:flex;justify-content:space-between;padding-top:6px;border-top:1px solid rgba(255,255,255,0.12);font-size:15px;">
        <span style="font-weight:800;color:#fff;">💰 應轉入媽媽帳戶總額</span>
        <b id="sumTotalTxt" style="color:#34d399;font-size:17px;">NT$ 0</b>
      </div>
    </div>
    <div style="background:rgba(15,23,42,0.65);border:1px solid rgba(251,191,36,0.45);border-radius:12px;padding:11px 12px;margin-bottom:10px;">
      <div style="font-size:12px;color:#fde68a;font-weight:700;margin-bottom:4px;">🏦 媽媽收款帳戶</div>
      <div style="font-size:15px;font-weight:800;color:#fff;">{{ cfg.bank_name }}{% if cfg.bank_code %}（代號 {{ cfg.bank_code }}）{% endif %}</div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-top:6px;">
        <b id="bankAcct" style="font-size:19px;letter-spacing:1px;color:#fbbf24;word-break:break-all;">{{ cfg.bank_account }}</b>
        <button type="button" class="btn btn-ghost btn-sm" style="width:auto;flex-shrink:0;" onclick="copyAcct()">📋 複製帳號</button>
      </div>
    </div>
    <button id="trBtn" class="btn" type="button" onclick="submitTransferNotify()">
      💸 我已轉入媽媽帳戶 0 元（0 存金 ＋ 0 家用）
    </button>
    <div id="trDoneBox" style="display:none;margin-top:10px;background:rgba(16,185,129,0.16);border:1px solid rgba(16,185,129,0.45);border-radius:12px;padding:11px 12px;font-size:13px;color:#d1fae5;line-height:1.6;"></div>
  </div>

  <div style="margin-top:16px;">
    <a class="btn btn-ghost" href="/family/vault?role={{ role }}">💰 返回我的成長金庫</a>
  </div>
</div>

<div id="toast" class="toast"></div>
<script>
const R_ANNUAL = {{ cagr }} / 100.0;
let _curMember = '{{ "迎昕" if role=="迎昕" else "力宇" }}';
let _curSave = 0;
let _curHome = 0;

function showCalcToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.style.display = 'block';
  setTimeout(() => t.style.display = 'none', 3000);
}
function parseMode() {
  const raw = document.getElementById('modeSel').value || '力宇|0';
  const parts = raw.split('|');
  _curMember = parts[0] || '力宇';
  _curHome = parseInt(parts[1], 10) || 0;
}
async function copyAcct() {
  const acct = (document.getElementById('bankAcct').textContent || '').trim();
  try {
    await navigator.clipboard.writeText(acct);
  } catch (e) {
    const ta = document.createElement('textarea');
    ta.value = acct; document.body.appendChild(ta); ta.select();
    document.execCommand('copy'); document.body.removeChild(ta);
  }
  showCalcToast('📋 已複製帳號 ' + acct);
}
function setSal(v) {
  document.getElementById('salaryInp').value = v;
  onSalaryOrSlider();
}
function onModeChange() {
  parseMode();
  renderAll();
}
function onSalaryOrSlider() {
  parseMode();
  const sal = Math.max(0, parseInt(document.getElementById('salaryInp').value, 10) || 0);
  const pct = parseInt(document.getElementById('savePct').value, 10) || 0;
  _curSave = Math.round(sal * pct / 100);
  document.getElementById('saveInp').value = _curSave;
  renderAll();
}
function onDirectSaveInput() {
  parseMode();
  const sal = Math.max(0, parseInt(document.getElementById('salaryInp').value, 10) || 0);
  _curSave = Math.max(0, parseInt(document.getElementById('saveInp').value, 10) || 0);
  const pct = sal > 0 ? Math.round((_curSave / sal) * 100) : 0;
  document.getElementById('savePct').value = Math.min(75, Math.max(0, pct));
  renderAll(pct);
}
function fv(pmt, years) {
  const r = R_ANNUAL / 12.0;
  const n = years * 12;
  if (r === 0) return pmt * n;
  return Math.round(pmt * ((Math.pow(1 + r, n) - 1) / r));
}
function renderAll(overridePct) {
  const sal = Math.max(0, parseInt(document.getElementById('salaryInp').value, 10) || 0);
  const home = _curHome;
  const save = _curSave;
  const pct = (overridePct !== undefined) ? overridePct : (parseInt(document.getElementById('savePct').value, 10) || 0);

  document.getElementById('pctLbl').textContent = pct + '%';
  const mood = document.getElementById('pctMood');
  if (pct === 0) {
    mood.textContent = '👉 拉動滑桿開始試算';
    mood.className = 'badge badge-sky';
  } else if (pct < 20) {
    mood.textContent = '⚠️ 建議至少 20% 喔';
    mood.className = 'badge badge-rose';
  } else if (pct < 35) {
    mood.textContent = '👍 穩健黃金比例';
    mood.className = 'badge badge-mint';
  } else {
    mood.textContent = '🔥 財富自由加速模式！';
    mood.className = 'badge';
  }

  const free = sal - save - home;
  const daily = Math.round(Math.max(free, 0) / 30);
  const totalTransfer = save + home;

  document.getElementById('saveAmt').textContent = '$' + save.toLocaleString();
  document.getElementById('homeAmt').textContent = '$' + home.toLocaleString();
  const freeEl = document.getElementById('freeAmt');
  freeEl.textContent = (free < 0 ? '-$' : '$') + Math.abs(free).toLocaleString();
  freeEl.style.color = free < 0 ? '#fb7185' : '#34d399';
  document.getElementById('dailyTxt').textContent = free < 0
    ? '⚠️ 超出本月薪資了，可微調先存金額'
    : `平均每天可安心花 $${daily.toLocaleString()} 元，完全不用有罪惡感！`;

  const totalBar = Math.max(sal, save + home, 1);
  document.getElementById('bSave').style.width = Math.min(100, save / totalBar * 100).toFixed(1) + '%';
  document.getElementById('bHome').style.width = Math.min(100, home / totalBar * 100).toFixed(1) + '%';
  document.getElementById('bFree').style.width = Math.max(0, free / totalBar * 100).toFixed(1) + '%';

  document.getElementById('f5').textContent = (fv(save, 5) / 10000).toFixed(1) + ' 萬';
  document.getElementById('f10').textContent = (fv(save, 10) / 10000).toFixed(1) + ' 萬';

  document.getElementById('sumSaveTxt').textContent = '$' + save.toLocaleString();
  document.getElementById('sumHomeTxt').textContent = '$' + home.toLocaleString();
  document.getElementById('sumTotalTxt').textContent = 'NT$ ' + totalTransfer.toLocaleString();
  const btn = document.getElementById('trBtn');
  if (!btn.dataset.sent) {
    btn.textContent = `💸 我已轉入媽媽帳戶 ${totalTransfer.toLocaleString()} 元（存金 ${save.toLocaleString()} ＋ 家用 ${home.toLocaleString()}）`;
  }
}
async function submitTransferNotify() {
  const totalTransfer = _curSave + _curHome;
  if (totalTransfer <= 0) {
    alert('請先設定大於 0 元的存金或家用金額喔！');
    return;
  }
  if (!confirm(`請確認是否已將整筆 NT$ ${totalTransfer.toLocaleString()} 元轉入【媽媽 Sandy 的銀行帳戶】？\n• 第一桶存金：$${_curSave.toLocaleString()}（媽媽收齊後代轉你的證券戶）\n• 第二桶家用：$${_curHome.toLocaleString()}\n\n按下確定後將立即通知媽媽核對帳戶！`)) {
    return;
  }
  const btn = document.getElementById('trBtn');
  btn.disabled = true;
  btn.textContent = '⏳ 正在傳送通知給媽媽...';
  try {
    const res = await fetch('/family/api/calc_transfer_notify', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        member: _curMember,
        save_amt: _curSave,
        home_amt: _curHome
      })
    });
    const d = await res.json();
    if (d.ok) {
      btn.dataset.sent = '1';
      btn.textContent = '✅ 已通知媽媽 Sandy 對帳！';
      const box = document.getElementById('trDoneBox');
      box.style.display = 'block';
      box.innerHTML = `🎉 <b>太棒了 ${_curMember}！已送出 NT$ ${totalTransfer.toLocaleString()} 元轉帳通知！</b><br>• 存金 $${_curSave.toLocaleString()}：媽媽對帳確認後會自動加入你的「成長金庫」並轉入元大滾複利。<br>• 家用 $${_curHome.toLocaleString()}：確認後將自動點亮「家庭透明帳本」本月盡責紀錄！`;
      showCalcToast('🎉 已發送 LINE 通知給媽媽！');
    } else {
      alert(d.error || '送出失敗，請稍後再試');
      btn.disabled = false;
      renderAll();
    }
  } catch (e) {
    alert('網路連線異常，請稍後再試');
    btn.disabled = false;
    renderAll();
  }
}
onSalaryOrSlider();
</script>
</body>
</html>
"""

LEARNING_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>🏆 終身學習獎勵與進修基金｜{{ brand }}</title>
  """ + BASE_STYLE + """
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div class="brand-title">✨ {{ brand }}</div>
    <span class="badge">🏆 終身學習獎勵基金</span>
  </div>

  <div class="card card-gold">
    <div class="sec-title">🌟 只要你願意持續學習，媽媽永遠為你喝采！</div>
    <div class="muted" style="color:#fef3c7;">
      這筆獎勵金獨立於 86.8 萬起跑額度之外，<b>迎昕與力宇終身適用、不限證照類型</b>！不論是完成大學學業、考取專業證照、語言檢定、金融／技能課程，只要值得鼓勵都可以隨時申請！
    </div>
    <div class="sub-grid-3" style="margin-top:12px;">
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">大學畢業／高階證照</div>
        <div class="mini-val gold-txt">${{ "{:,}".format(cfg.reward_high) }}</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">中階證照／語檢</div>
        <div class="mini-val pos">${{ "{:,}".format(cfg.reward_mid) }}</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">技能課程／初階</div>
        <div class="mini-val" style="color:#7dd3fc;">${{ "{:,}".format(cfg.reward_low) }}</div>
      </div>
    </div>
    <div class="muted" style="margin-top:10px;">
      💡 <b>力宇專屬提醒</b>：未來若你想去念書、進修或考專業執照，也可以隨時向媽媽申請動用你的 <b>86.8 萬成年起跑基金</b> 作為學費支持！
    </div>
  </div>

  <!-- 榮譽紀錄（全家三人公開可見） -->
  <div class="card">
    <div class="sec-title">🎖️ 小宇宙學習榮譽牆（全家三人公開分享）</div>
    {% for r in records %}
    <div class="row-item" style="flex-direction:column;align-items:stretch;gap:8px;">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
        <div>
          <div style="font-weight:800;font-size:14px;">
            {{ r.member }}・{{ r.title }}
          </div>
          <div class="muted">{{ r.date }}｜{{ r.category }}｜{{ r.note }}</div>
        </div>
        <div style="text-align:right;min-width:88px;flex-shrink:0;">
          {% if r.status == '已核發' %}
            <span class="badge badge-mint">已核發 ${{ "{:,}".format(r.approved_amt) }}</span>
          {% elif r.status == '待審核' %}
            <span class="badge badge-rose">審核中</span>
          {% else %}
            <span class="badge">{{ r.status }}</span>
          {% endif %}
        </div>
      </div>
      {% if r.pic_id %}
      <div>
        <a href="/family/api/cert_img/{{ r.pic_id }}" target="_blank">
          <img src="/family/api/cert_img/{{ r.pic_id }}" alt="證照照片" style="max-width:100%;max-height:180px;border-radius:10px;border:1px solid rgba(251,191,36,0.35);object-fit:cover;">
        </a>
      </div>
      {% endif %}
      {% if r.encouragement %}
      <div style="background:rgba(245,158,11,0.14);border-left:3px solid #fbbf24;border-radius:8px;padding:7px 10px;font-size:12.5px;color:#fef3c7;">
        💌 <b>媽媽的鼓勵：</b>{{ r.encouragement }}
      </div>
      {% endif %}
    </div>
    {% endfor %}
  </div>

  <!-- 線上提出申請 -->
  <div class="card">
    <div class="sec-title">📝 提出學習獎勵／證照申請</div>
    <label class="fld-label">申請人</label>
    <select id="apMember">
      <option value="迎昕" {% if role=='迎昕' %}selected{% endif %}>👩 迎昕</option>
      <option value="力宇" {% if role=='力宇' %}selected{% endif %}>🧑 力宇</option>
    </select>
    <label class="fld-label">獎勵級距（參考，媽媽會依難度核定）</label>
    <select id="apTier">
      <option value="大學畢業或高階證照|{{ cfg.reward_high }}">大學畢業／高階證照（建議 ${{ "{:,}".format(cfg.reward_high) }}）</option>
      <option value="中階證照或語檢|{{ cfg.reward_mid }}">中階證照／語言檢定（建議 ${{ "{:,}".format(cfg.reward_mid) }}）</option>
      <option value="技能進修或初階證照|{{ cfg.reward_low }}">技能課程／初階證照（建議 ${{ "{:,}".format(cfg.reward_low) }}）</option>
      <option value="自主進修提案|10000">其他值得鼓勵的證照／學習計畫（媽媽彈性核定）</option>
    </select>
    <label class="fld-label">證照／課程名稱與心得</label>
    <input type="text" id="apTitle" placeholder="例：多益 750 分、丙級證照、投資理財實戰課...">
    <input type="hidden" id="apPicId" value="">
    <button class="btn" style="margin-top:14px;" onclick="submitApply()">🚀 送出申請並通知媽媽＆分享給全家</button>

    <!-- AI 視覺拍照上傳證照按鍵（直接位於送出申請下方） -->
    <div style="margin-top:14px;padding:12px;border-radius:12px;border:1.5px dashed rgba(167,139,250,0.65);background:rgba(124,58,237,0.12);">
      <div style="font-weight:800;font-size:13.5px;color:#ddd6fe;margin-bottom:6px;">📸 AI 視覺拍照上傳證照／成績單</div>
      <div class="muted" style="margin-bottom:8px;">直接拍照或選取證照照片，AI 會自動辨識名稱與級距填入上方欄位，照片也會公開留在榮譽牆上給全家看！</div>
      <input type="file" id="certFile" accept="image/*" style="display:none;" onchange="uploadCertVision(this)">
      <button type="button" id="certAiBtn" class="btn" style="background:linear-gradient(135deg,#8b5cf6,#6d28d9);color:#fff;" onclick="document.getElementById('certFile').click()">🤖 拍照／上傳證照（AI 自動辨識）</button>
      <div id="certStatus" class="muted" style="margin-top:8px;color:#fde68a;font-weight:700;"></div>
      <div id="certPreview" style="display:none;margin-top:8px;text-align:center;">
        <img id="certThumb" src="" alt="預覽" style="max-width:100%;max-height:170px;border-radius:10px;border:1px solid rgba(251,191,36,0.45);">
      </div>
    </div>
  </div>

</div>
<div id="toast" class="toast"></div>
<script>
function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.style.display = 'block';
  setTimeout(() => t.style.display = 'none', 3000);
}
async function uploadCertVision(inp) {
  if (!inp.files || !inp.files.length) return;
  const btn = document.getElementById('certAiBtn');
  const st = document.getElementById('certStatus');
  btn.disabled = true; btn.textContent = '⏳ Gemini AI 正在判讀證照...';
  st.textContent = '📤 上傳並辨識中，請稍候 3～5 秒...';
  const fd = new FormData();
  fd.append('image', inp.files[0]);
  try {
    const r = await fetch('/family/api/learning_vision', {method: 'POST', body: fd});
    const d = await r.json();
    if (d.ok) {
      if (d.pic_id) document.getElementById('apPicId').value = d.pic_id;
      if (d.img_url) {
        document.getElementById('certThumb').src = d.img_url;
        document.getElementById('certPreview').style.display = 'block';
      }
      if (d.ai_ok) {
        if (d.title) document.getElementById('apTitle').value = d.title;
        const sel = document.getElementById('apTier');
        for (let i = 0; i < sel.options.length; i++) {
          if (sel.options[i].value.startsWith(d.category + '|')) { sel.selectedIndex = i; break; }
        }
        st.textContent = '✅ AI 已辨識並填入！確認上方內容後，按下「🚀 送出申請」即可分享給全家！';
        showToast('🤖 AI 證照辨識完成！');
      } else {
        st.textContent = '📸 照片已上傳保存！AI 未能看清文字，請手動填寫上方證照名稱後送出。';
      }
    } else {
      st.textContent = '⚠️ ' + (d.error || '上傳失敗');
    }
  } catch (e) {
    st.textContent = '⚠️ 上傳異常，請稍後再試';
  }
  btn.disabled = false; btn.textContent = '🤖 拍照／上傳證照（AI 自動辨識）';
}
async function submitApply() {
  const title = document.getElementById('apTitle').value.trim();
  if (!title) { alert('請先填寫證照或學習項目名稱喔！'); return; }
  const member = document.getElementById('apMember').value;
  const [category, amt] = document.getElementById('apTier').value.split('|');
  const pic_id = document.getElementById('apPicId').value.trim();
  const res = await fetch('/family/api/learning_apply', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({member, category, title, amount: parseInt(amt, 10), pic_id})
  });
  const data = await res.json();
  if (data.ok) {
    showToast('🎉 已送出申請並同步分享給全家＆通知媽媽！');
    document.getElementById('apTitle').value = '';
    document.getElementById('apPicId').value = '';
    setTimeout(() => location.reload(), 1200);
  } else {
    alert('送出失敗：' + (data.error || '請稍後再試'));
  }
}
</script>
</body>
</html>
"""

HOME_LEDGER_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>🏡 汐止養家透明帳本｜{{ brand }}</title>
  """ + BASE_STYLE + """
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div class="brand-title">✨ {{ brand }}</div>
    <span class="badge badge-mint">🏡 汐止養家透明帳本</span>
  </div>

  <div class="card card-gold">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="muted" style="color:#fde68a;font-weight:700;">{{ month }} 汐止家真實維持成本</span>
      <select id="mSel" onchange="location.href='/family/home_ledger?month='+this.value+'&role={{ role }}'" style="width:auto;padding:5px 10px;font-size:13px;">
        {% for m in months %}
        <option value="{{ m }}" {% if m==month %}selected{% endif %}>{{ m }}</option>
        {% endfor %}
      </select>
    </div>
    <div class="hero-num">NT$ {{ "{:,}".format(total_cost) }}</div>
    <div class="muted" style="color:#fef3c7;">
      經營一個溫暖的家，每個月光是房貸、管理費、水電與全家伙食就要花費近七、八萬元。把帳目公開透明，讓一家三口一起看見家的重量 💛
    </div>

    <div class="sub-grid-3" style="margin-top:12px;">
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">媽媽 Sandy 扛下</div>
        <div class="mini-val gold-txt">${{ "{:,}".format(mom_share) }}</div>
        <div class="muted" style="font-size:10px;">約 {{ mom_pct }}%</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">力宇本月分攤</div>
        <div class="mini-val {% if liyu_paid > 0 %}pos{% else %}muted{% endif %}">${{ "{:,}".format(liyu_paid) }}</div>
        <div class="muted" style="font-size:10px;">{{ liyu_status }}</div>
      </div>
      <div class="mini-box" style="text-align:center;">
        <div class="mini-label">迎昕本月狀態</div>
        <div class="mini-val" style="color:#7dd3fc;">${{ "{:,}".format(yingxin_paid) }}</div>
        <div class="muted" style="font-size:10px;">{{ yingxin_status }}</div>
      </div>
    </div>
  </div>

  <!-- 🙌 本月家人責任分攤入帳紀錄（全家可見・互相激勵） -->
  <div class="card" style="border-color:rgba(16,185,129,0.4);">
    <div class="sec-title" style="color:#6ee7b7;">🙌 {{ month }} 家人家用分攤入帳紀錄（共同撐起這個家）</div>
    {% set home_checkins = checkins | selectattr('public_amt', 'gt', 0) | list if checkins else [] %}
    {% if home_checkins %}
      {% for ck in home_checkins %}
      <div class="row-item">
        <div>
          <div style="font-weight:800;font-size:14px;color:#f8fafc;">
            {{ ck.member }} <span class="badge badge-mint" style="font-size:10px;padding:2px 7px;">✅ 已確認入帳</span>
          </div>
          <div class="muted">{{ ck.confirm_time or ck.month }}｜本月家用責任分攤已到位 🔥</div>
        </div>
        <div class="pos" style="font-weight:900;font-size:15px;">NT$ {{ "{:,}".format(ck.public_amt) }}</div>
      </div>
      {% endfor %}
    {% else %}
      <div class="muted">本月尚未有家用分攤入帳紀錄。從「📊 領薪先存後花」確認轉帳並經媽媽核對後，就會自動點亮在這裡互相激勵喔 ✨</div>
    {% endif %}
  </div>

  <!-- 三人協助家用支出總表（細項保留於雲端試算表） -->
  <div class="card">
    <div class="sec-title">📊 {{ month }} 家用支出分列（明細保留於雲端）</div>
    <div class="row-item">
      <div>
        <div style="font-weight:800;font-size:14px;color:#fde68a;">🏠 固定家用：房貸 ＋ 管理費</div>
        <div class="muted">房貸 ${{ "{:,}".format(fixed_mortgage) }} ＋ 管理費 ${{ "{:,}".format(fixed_mgmt) }}（預設固定）</div>
      </div>
      <div class="gold-txt" style="font-weight:900;font-size:16px;">NT$ {{ "{:,}".format(fixed_total) }}</div>
    </div>
    <div class="row-item">
      <div>
        <div style="font-weight:800;font-size:14px;">👑 媽媽 Sandy 協助家用支出</div>
        <div class="muted">全聯食材／水電瓦斯／日常支出{% if mom_extra_cnt %}（共 {{ mom_extra_cnt }} 筆・細項存於雲端）{% else %}（本月尚無額外支出）{% endif %}</div>
      </div>
      <div style="font-weight:900;font-size:16px;color:#fbbf24;">NT$ {{ "{:,}".format(mom_extra_exp) }}</div>
    </div>
    <div class="row-item">
      <div>
        <div style="font-weight:800;font-size:14px;color:#7dd3fc;">👩 迎昕協助家用支出</div>
        <div class="muted">本月分攤入帳 ＋ 自付家用支出</div>
      </div>
      <div style="font-weight:900;font-size:16px;color:#7dd3fc;">NT$ {{ "{:,}".format(yx_assist_total) }}</div>
    </div>
    <div class="row-item">
      <div>
        <div style="font-weight:800;font-size:14px;color:#6ee7b7;">🧑 力宇協助家用支出</div>
        <div class="muted">本月分攤入帳 ＋ 自付家用支出</div>
      </div>
      <div style="font-weight:900;font-size:16px;color:#34d399;">NT$ {{ "{:,}".format(ly_assist_total) }}</div>
    </div>
  </div>

  <!-- 快速記一筆家用 / 全聯採買 -->
  <div class="card" id="manual">
    <div class="sec-title">✏️ 手動記一筆（沒有收據或發票也可以）</div>
    <div class="muted" style="margin-bottom:8px;">📸 有收據、發票或水電瓦斯帳單？最快的方法是直接在 LINE 拍照傳給「迎力小宇宙」，AI 會自動辨識金額、分類和付款人。沒有收據的支出，就在這裡手填。</div>
    <label class="fld-label">分類</label>
    <select id="exCat">
      <option value="全聯家庭食材">🛒 全聯／食材採買（全家共食公費）</option>
      <option value="電費">⚡ 電費</option>
      <option value="水費">💧 水費</option>
      <option value="瓦斯費">🔥 瓦斯費</option>
      <option value="網路電信費">🌐 網路／電信費</option>
      <option value="日用品採買">🧻 日用品採買</option>
      <option value="家電修繕">🔧 家電／房屋修繕</option>
      <option value="家庭聚餐">🍽️ 家庭聚餐</option>
      <option value="其他家用">📦 其他家用</option>
    </select>
    <label class="fld-label">品項說明</label>
    <input type="text" id="exItem" placeholder="例：全聯買水果青菜牛奶、台電電費...">
    <label class="fld-label">金額（元）</label>
    <input type="number" id="exAmt" placeholder="850" min="1">
    <label class="fld-label">日期</label>
    <input type="date" id="exDate">
    <label class="fld-label">誰付的款？</label>
    <select id="exPayer">
      <option value="媽媽 Sandy" {% if role=='Sandy' %}selected{% endif %}>👑 媽媽 Sandy 付</option>
      <option value="媽媽(迎昕採買)" {% if role=='迎昕' %}selected{% endif %}>👩 迎昕幫忙採買（刷媽媽卡）</option>
      <option value="媽媽(力宇採買)" {% if role=='力宇' %}selected{% endif %}>🧑 力宇幫忙採買（刷媽媽卡）</option>
      <option value="迎昕">👩 迎昕自己付</option>
      <option value="力宇">🧑 力宇自己付</option>
    </select>
    <div class="muted" style="margin-top:6px;">💡 媽媽付款的家用支出，會自動同步到媽媽自己的生活開銷記錄，不用重複記帳。</div>
    <button class="btn btn-mint" style="margin-top:14px;" onclick="addExpense()">💾 記進汐止養家帳本</button>
  </div>

</div>
<div id="toast" class="toast"></div>
<script>
document.getElementById('exDate').value = new Date(new Date().getTime() - new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
async function addExpense() {
  const category = document.getElementById('exCat').value;
  const item = document.getElementById('exItem').value.trim() || category;
  const amount = parseInt(document.getElementById('exAmt').value, 10) || 0;
  const payer = document.getElementById('exPayer').value;
  const date = document.getElementById('exDate').value;
  if (amount <= 0) { alert('請輸入正確金額喔！'); return; }
  const res = await fetch('/family/api/add_expense', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({category, item, amount, payer, date})
  });
  const data = await res.json();
  if (data.ok) {
    const t = document.getElementById('toast');
    t.textContent = '✅ 已記進透明帳本！'; t.style.display = 'block';
    setTimeout(() => location.reload(), 900);
  } else {
    alert('記錄失敗：' + (data.error || '請稍後再試'));
  }
}
</script>
</body>
</html>
"""

CHARTER_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>📜 迎力(盈利)小宇宙理財公約</title>
  """ + BASE_STYLE + """
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div class="brand-title">✨ {{ brand }}</div>
    <span class="badge">📜 家族理財公約</span>
  </div>

  <div class="card card-gold" style="text-align:center;">
    <img src="/family/avatar.jpg?v=2" alt="迎力(盈利)小宇宙" style="width:116px;height:116px;border-radius:50%;border:3px solid #fde68a;object-fit:cover;box-shadow:0 8px 24px rgba(0,0,0,0.4);margin-bottom:10px;">
    <div style="font-size:20px;font-weight:900;color:#fde68a;margin-bottom:8px;">💛 寫給迎昕與力宇的話</div>
    <div class="muted" style="color:#f1f5f9;font-size:13.5px;line-height:1.75;text-align:left;">
      這個「迎力(盈利)小宇宙」，是媽媽 Sandy 為我們一家三口打造的成長基地。
      立下這份公約，不是為了跟你們斤斤計較，而是希望你們在出社會的第一天就學會：<b>「先存後花、認識複利、看見養家的重量」</b>，同時讓你們清清楚楚知道——<b>媽媽對姊弟倆的愛與支持，永遠公平、公開、透明。</b>
    </div>
  </div>

  <div class="card">
    <div class="sec-title">⚖️ 一、兩姐弟完全平等的起跑支持</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      1. <b>紅包投資本金</b>：迎昕、力宇每人各 <b>NT$ {{ "{:,}".format(cfg.red_envelope) }}</b>，全數存放於各自名下的股票戶頭投資累積。<br>
      2. <b>成年起跑額度</b>：每人同等 <b>NT$ {{ "{:,}".format(cfg.edu_quota) }}</b>。<br>
      &nbsp;&nbsp;&nbsp;• <b>迎昕</b>：媽媽全力支持大學四年學雜費與生活住宿費。<br>
      &nbsp;&nbsp;&nbsp;• <b>力宇</b>：媽媽以每月固定 <b>NT$ {{ "{:,}".format(cfg.dca_monthly) }}</b>（共 {{ cfg.dca_total }} 期，尾款補足 {{ "{:,}".format(cfg.edu_quota) }}）定期定額幫你存入投資戶；若未來想念書進修，隨時可由本額度核銷學費。
    </div>
  </div>

  <div class="card">
    <div class="sec-title">🔒 二、附條件贈與代管與「禁止擅自動用」鐵律</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      • <b>附條件贈與精神（民法第 412 條）</b>：專戶內的股票、ETF、配息、已實現獲利與交割戶現金，皆為媽媽贈與之<b>「長期複利與成家立業專款」</b>，<b>絕不可當作零用錢隨意消費</b>。<br>
      • <b>🚫 嚴禁未經同意擅自動用</b>：於正式解鎖前，由媽媽 Sandy 統一保管與操作；<b>未經媽媽明確同意，嚴禁擅自提領、轉出、購買 3C／娛樂等個人消費，亦不得動用媽媽暫放於帳戶之任何款項</b>。<br>
      • <b>⚖️ 違反約定處理</b>：若擅自動用，除須<b>全額無息歸還</b>外，媽媽有權暫停或撤銷尚未撥付之「86.8 萬成年起跑基金」與「終身學習獎勵金」。<br>
      • <b>🔓 正式解鎖交棒條件</b>：<b>{{ cfg.unlock_rule }}</b>。
    </div>
  </div>

  <div class="card">
    <div class="sec-title">📊 三、領薪「先存後花」三桶金習慣</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      發薪隔天透過銀行預約自動轉帳，把錢分成三桶：<br>
      1. <b>先存投資桶</b>（建議 25%～35%）→ 轉進自己的股票交割戶定期定額。<br>
      2. <b>家用責任桶</b> → 依居住型態固定轉帳盡責。<br>
      3. <b>安心零用錢桶</b> → 留在薪轉戶，開心花、無負擔！
    </div>
  </div>

  <div class="card">
    <div class="sec-title">🏡 四、汐止家共同分攤標準</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      • <b>學生就讀期（迎昕目前打工中）</b>：<b>NT$ 0</b>（免分攤家用；回汐止刷媽媽卡去全聯買全家食材歸家庭公費，感謝採買貢獻！）。<br>
      • <b>假日回家型（力宇目前隔週回家）</b>：<b>待家庭會議討論確認</b>。<br>
      • <b>全住汐止家・大房（迎昕畢業上班後）</b>：<b>待家庭會議討論確認</b>。<br>
      • <b>全住汐止家・小房（未來力宇退伍全住）</b>：<b>待家庭會議討論確認</b>（考量房間面積較小）。<br>
      • 💬 所有家用金額都會等 2027 年一家人討論過、取得共識後才決定，不會單方面訂定。
    </div>
  </div>

  <div class="card">
    <div class="sec-title">🏆 五、終身學習獎勵金（兩姐弟皆適用）</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      學習是一輩子的事，此獎金額外加碼、不設證照種類限制：<br>
      • 大學畢業／高階專業證照：<b>NT$ {{ "{:,}".format(cfg.reward_high) }}</b><br>
      • 中階證照／語言檢定：<b>NT$ {{ "{:,}".format(cfg.reward_mid) }}</b><br>
      • 技能進修／初階證照：<b>NT$ {{ "{:,}".format(cfg.reward_low) }}</b><br>
      只要有學習動力與成果，隨時都能拍照向媽媽提出申請！
    </div>
  </div>

  <div class="card">
    <div class="sec-title">🧹 六、家的照顧，是每個人的責任</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      這個家是我們三個人的。<b>家務的整理與維持整潔，是我們每個人都要一起承擔的責任。</b><br>
      誰負責做什麼、每個人照顧哪些區域，會由全家人一起討論後，再寫進這份公約。
      <div style="margin-top:10px;background:rgba(15,23,42,0.6);border:1px dashed rgba(251,191,36,0.55);border-radius:12px;padding:10px 12px;">
        <div style="font-weight:800;color:#fde68a;margin-bottom:4px;">📋 家務分工表（待家庭會議討論後填入）</div>
        <div>👑 媽媽 Sandy：<span style="color:#94a3b8;">待討論</span></div>
        <div>👩 迎昕：<span style="color:#94a3b8;">待討論</span></div>
        <div>🧑 力宇：<span style="color:#94a3b8;">待討論</span></div>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="sec-title">👀 七、公開透明，互相看見</div>
    <div class="muted" style="font-size:13.5px;color:#e2e8f0;line-height:1.75;">
      家庭帳本、學習榮譽牆、共同行事曆與共同小目標，<b>一家三口都看得到</b>，讓我們看見彼此的付出與時間，一起吃飯、聊天、出去玩。<br>
      每個人的證券專戶，只有本人與媽媽可以查看。<br>
      媽媽也會依一年來每個人對家的責任感，在年度給予一份回饋 💛
    </div>
  </div>

  <div class="card card-gold" style="text-align:center;">
    <div style="font-size:15px;font-weight:900;color:#fde68a;margin-bottom:6px;">✍️ 正式三方線上簽約（OKSIGN）</div>
    <div class="muted" style="color:#e2e8f0;margin-bottom:12px;">
      一家三口充分溝通並認同本公約後，請點擊下方按鈕進入專屬 OKSIGN 頁面完成手機親筆簽署：
    </div>
    <a class="btn" href="/family/sign">✍️ 進入 OKSIGN 線上簽署《附條件理財贈與與代管契約》</a>
  </div>

</div>
</body>
</html>
"""

SIGN_CONTRACT_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>✍️ OKSIGN｜迎力(盈利)小宇宙・附條件理財贈與與代管契約</title>
  """ + BASE_STYLE + """
  <style>
    .contract-paper {
      background: #ffffff; color: #1e293b; border-radius: 16px;
      padding: 18px 16px; margin-bottom: 14px; line-height: 1.7; font-size: 13px;
      border-top: 5px solid #7c3aed;
    }
    .contract-paper h3 { color: #4c1d95; font-size: 14.5px; margin: 14px 0 6px; border-bottom: 1px solid #ede9fe; padding-bottom: 3px; }
    .contract-warn {
      background: #fff1f2; border: 1.5px solid #fda4af; border-radius: 10px;
      padding: 10px 12px; color: #881337; margin: 8px 0;
    }
    .sig-pad-wrap {
      background: #ffffff; border: 2px dashed #a78bfa; border-radius: 12px;
      overflow: hidden; touch-action: none; position: relative;
    }
    canvas#sigCanvas { display: block; width: 100%; height: 170px; cursor: crosshair; touch-action: none; }
    .seal-row { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 10px; }
    .seal-box {
      background: rgba(15,23,42,0.7); border: 1px solid rgba(255,255,255,0.12);
      border-radius: 12px; padding: 10px 8px; text-align: center; font-size: 12px;
    }
    .seal-ok { border-color: rgba(16,185,129,0.55); background: rgba(16,185,129,0.14); }
    @media print {
      body { background: #fff !important; color: #000 !important; }
      .no-print { display: none !important; }
      .wrap { max-width: 100% !important; padding: 0 !important; }
    }
  </style>
</head>
<body>
<div class="wrap">
  <div class="brand-bar no-print">
    <div style="display:flex;align-items:center;gap:8px;">
      <img src="/family/avatar.jpg?v=2" alt="迎力小宇宙" style="width:34px;height:34px;border-radius:50%;border:2px solid #fbbf24;object-fit:cover;">
      <div class="brand-title">✍️ OKSIGN｜{{ brand }}</div>
    </div>
    <span class="badge badge-purple">附條件贈與代管契約</span>
  </div>

  <!-- 三方簽署進度燈號 -->
  <div class="card">
    <div class="sec-title">📋 三方簽署即時狀態（一式三份）</div>
    <div class="seal-row">
      {% for m in ['Sandy', '迎昕', '力宇'] %}
        {% set rec = signed_map.get(m) %}
        <div class="seal-box {% if rec %}seal-ok{% endif %}">
          <div style="font-weight:800;font-size:13px;color:#fff;">{% if m=='Sandy' %}👑 媽媽 Sandy{% elif m=='迎昕' %}👩 姊姊 迎昕{% else %}🧑 弟弟 力宇{% endif %}</div>
          {% if rec %}
            <div style="color:#6ee7b7;font-weight:800;margin-top:4px;">✅ 已親簽同意</div>
            <div style="font-size:10px;color:#cbd5e1;margin-top:2px;">{{ rec.signed_at }}</div>
            <div style="font-size:9.5px;color:#fde68a;margin-top:2px;">{{ rec.cert_id }}</div>
          {% else %}
            <div style="color:#94a3b8;margin-top:4px;">⏳ 待簽署</div>
          {% endif %}
        </div>
      {% endfor %}
    </div>
  </div>

  <!-- 正式契約全文 -->
  <div class="contract-paper">
    <div style="text-align:center;border-bottom:2px solid #ede9fe;padding-bottom:10px;margin-bottom:10px;">
      <div style="font-size:11px;font-weight:800;color:#7c3aed;letter-spacing:1.5px;">✨ 迎力（盈利）小宇宙 ｜ OKSIGN 數位契約</div>
      <div style="font-size:18px;font-weight:900;color:#0f172a;margin:4px 0;">附條件家庭理財贈與與代管契約</div>
      <div style="font-size:11px;color:#64748b;">依中華民國民法第 412 條「附負擔贈與」精神，一家三口公平、公開、透明共同訂立</div>
    </div>

    <h3>第一條｜一碗水端平之贈與與支持內容</h3>
    <div>
      1. <b>紅包投資起跑本金（每人 NT$ {{ "{:,}".format(cfg.red_envelope) }}）</b>：全數存放各自證券戶頭長期複利。迎昕與力宇兩人之 350,000 元紅包起跑本金皆已由媽媽全額補足撥付到位（另媽媽代操累積之賣股獲利與配息全數留於專戶複利滾動；惟媽媽先前暫放於力宇富邦帳戶之 100,000 元非屬贈與款項，力宇須全額歸還媽媽）。<br>
      2. <b>成年起跑額度（每人同等 NT$ {{ "{:,}".format(cfg.edu_quota) }}）</b>：迎昕由媽媽全額支持大學四年學雜與生活住宿費；力宇於簽署並遵守本契約後，啟動每月固定 NT$ {{ "{:,}".format(cfg.dca_monthly) }} × {{ cfg.dca_total }} 期定期定額（加尾款 4,000 元）存入專戶買 ETF，未來進修升學可核銷學費。<br>
      3. <b>終身學習獎勵金</b>：兩姐弟一體適用（大學畢業／高階證照 ${{ "{:,}".format(cfg.reward_high) }}、中階證照／語檢 ${{ "{:,}".format(cfg.reward_mid) }}、初階證照／技能進修 ${{ "{:,}".format(cfg.reward_low) }}）。
    </div>

    <h3>第二條｜【核心鐵律】專款專用與禁止擅自動用（附贈與負擔）</h3>
    <div class="contract-warn">
      <b>1. 嚴禁擅自動用專戶資金：</b>本契約所述專戶內之股票、ETF、配息、已實現獲利及交割戶現金，皆屬媽媽贈與之「長期複利與成家立業專款」。於達成第三條解鎖條件前，<b>未經媽媽書面或 LINE 明確同意，絕不得擅自提領、轉出、質借，或用於購買 3C、娛樂、旅遊及任何個人消費</b>。<br>
      <b>2. 嚴禁動用暫存款項：</b>名下銀行帳戶若有任何來自媽媽暫放或未確認用途之款項，須先向媽媽確認，<b>未經同意嚴禁自行花用</b>。
    </div>

    <h3>第三條｜代管權限與正式解鎖交棒條件</h3>
    <div>
      • 解鎖前證券專戶由媽媽 Sandy 統一保管與操作，受贈人隨時可於「迎力(盈利)小宇宙」即時查閱持股、已實現戰績與 ETF 配息。<br>
      • <b>正式解鎖條件</b>：<b>{{ cfg.unlock_rule }}</b>。
    </div>

    <h3>第四條｜違反約定之處理方式</h3>
    <div>
      若任一受贈人未經同意擅自動用專戶資金或媽媽暫存款項：<br>
      1. 須於約定期限內<b>全額無息歸還</b>動用款項；<br>
      2. 依民法第 412 條附負擔贈與精神，媽媽有權立即<b>暫停、調整或撤銷尚未撥付之「86.8 萬成年起跑基金」與「終身學習獎勵金」</b>。
    </div>

    <h3>第五條｜家庭共同責任（汐止家透明帳本）</h3>
    <div>
      汐止家開支公開透明，依階段共同分攤家用：學生打工期 $0／月；假日回家型（力宇）、全住小房、全住大房（迎昕畢業後）之金額，待一家三口於家庭會議討論取得共識後另行確認；代買全家食材歸家庭公費。<br>
      <b>家的照顧，是每個人的責任：</b>家務的整理與維持整潔，是全家每個人都要一起承擔的責任，家務分工與各人負責區域，待家庭會議討論後補充。<br>
      <b>公開透明：</b>家庭帳本、學習榮譽牆、共同行事曆與共同小目標，全家人皆可查看；個人證券專戶僅本人與媽媽可見。
    </div>
  </div>

  <!-- 線上親筆簽署區 -->
  <div class="card card-gold no-print">
    <div class="sec-title">✍️ OKSIGN 手機親筆簽署</div>
    <label class="fld-label">選擇簽署人身分</label>
    <select id="sigMember">
      <option value="迎昕" {% if role=='迎昕' %}selected{% endif %}>👩 受贈人：姊姊 迎昕</option>
      <option value="力宇" {% if role=='力宇' %}selected{% endif %}>🧑 受贈人：弟弟 力宇</option>
      <option value="Sandy" {% if role=='Sandy' %}selected{% endif %}>👑 贈與人兼代管人：媽媽 Sandy（黃蕙芬）</option>
    </select>

    <label class="fld-label">請在下方白色區域以手指或滑鼠親筆簽名</label>
    <div class="sig-pad-wrap">
      <canvas id="sigCanvas"></canvas>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;">
      <span class="muted">簽名將產生專屬 OKSIGN 時間戳記與防偽編號</span>
      <button type="button" class="btn btn-ghost btn-sm" onclick="clearSig()">🗑️ 清除重簽</button>
    </div>

    <label style="display:flex;align-items:flex-start;gap:8px;margin:14px 0;font-size:13px;color:#fef3c7;line-height:1.5;cursor:pointer;">
      <input type="checkbox" id="agreeChk" style="width:18px;height:18px;margin-top:2px;flex-shrink:0;">
      <span>我已詳閱上述全部五條契約內容，完全理解並同意「嚴禁未經媽媽同意擅自動用專戶或暫存款項」及附條件贈與之約定。</span>
    </label>

    <button id="submitSigBtn" class="btn btn-mint" onclick="submitSignature()">✅ 送出正式 OKSIGN 簽署並存檔</button>
    <button type="button" class="btn btn-ghost" style="margin-top:8px;" onclick="window.print()">🖨️ 列印／存成 PDF 留存</button>
  </div>

  <div class="no-print" style="margin-top:16px;">
    <a class="btn btn-ghost" href="/family/charter">📜 返回家庭理財公約</a>
  </div>
</div>

<div id="toast" class="toast"></div>
<script>
const canvas = document.getElementById('sigCanvas');
const ctx = canvas.getContext('2d');
let drawing = false, hasStroke = false;

function resizeCanvas() {
  const ratio = Math.max(window.devicePixelRatio || 1, 1);
  const rect = canvas.getBoundingClientRect();
  canvas.width = rect.width * ratio;
  canvas.height = rect.height * ratio;
  ctx.scale(ratio, ratio);
  ctx.lineWidth = 2.8;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  ctx.strokeStyle = '#1e1b4b';
}
resizeCanvas();
window.addEventListener('resize', resizeCanvas);

function getPos(e) {
  const rect = canvas.getBoundingClientRect();
  const t = e.touches ? e.touches[0] : e;
  return { x: t.clientX - rect.left, y: t.clientY - rect.top };
}
function startDraw(e) {
  e.preventDefault();
  drawing = true;
  hasStroke = true;
  const p = getPos(e);
  ctx.beginPath();
  ctx.moveTo(p.x, p.y);
}
function moveDraw(e) {
  if (!drawing) return;
  e.preventDefault();
  const p = getPos(e);
  ctx.lineTo(p.x, p.y);
  ctx.stroke();
}
function endDraw() { drawing = false; }

canvas.addEventListener('mousedown', startDraw);
canvas.addEventListener('mousemove', moveDraw);
window.addEventListener('mouseup', endDraw);
canvas.addEventListener('touchstart', startDraw, {passive: false});
canvas.addEventListener('touchmove', moveDraw, {passive: false});
canvas.addEventListener('touchend', endDraw);

function clearSig() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  hasStroke = false;
}

async function submitSignature() {
  if (!document.getElementById('agreeChk').checked) {
    alert('請先勾選「我已詳閱並同意契約內容」喔！');
    return;
  }
  if (!hasStroke) {
    alert('請先在白色簽名區親筆簽名喔！');
    return;
  }
  const member = document.getElementById('sigMember').value;
  const btn = document.getElementById('submitSigBtn');
  btn.disabled = true;
  btn.textContent = '⏳ 正在寫入 OKSIGN 數位簽署紀錄...';
  try {
    const res = await fetch('/family/api/sign_contract', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ member: member, agreed: true, sig_preview: canvas.toDataURL('image/png').slice(0, 120) })
    });
    const d = await res.json();
    if (d.ok) {
      const t = document.getElementById('toast');
      t.textContent = '🎉 ' + member + ' OKSIGN 簽約完成！編號：' + d.cert_id;
      t.style.display = 'block';
      setTimeout(() => location.reload(), 1200);
    } else {
      alert('簽署失敗：' + (d.error || '請稍後再試'));
      btn.disabled = false;
      btn.textContent = '✅ 送出正式 OKSIGN 簽署並存檔';
    }
  } catch (err) {
    alert('網路異常：' + err);
    btn.disabled = false;
    btn.textContent = '✅ 送出正式 OKSIGN 簽署並存檔';
  }
}
</script>
</body>
</html>
"""

MOM_SECRET_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>🎁 媽媽秘密愛心存摺與總控台｜{{ brand }}</title>
  """ + BASE_STYLE + """
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div class="brand-title">🔐 Sandy 媽媽專屬總控台</div>
    <span class="badge badge-rose">僅媽媽可見・孩子無權限</span>
  </div>

  <div class="pill-nav">
    <a class="pill-btn" href="/family/vault?role=迎昕&key={{ admin_key }}">👩 迎昕金庫</a>
    <a class="pill-btn" href="/family/vault?role=力宇&key={{ admin_key }}">🧑 力宇金庫</a>
    <a class="pill-btn secret-pill" href="/family/mom_secret?key={{ admin_key }}">🎁 秘密愛心存摺</a>
  </div>

  <!-- 隱藏愛心存摺總覽（年度責任感達成＆年終回饋金統計） -->
  <div class="card card-secret">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <span style="font-size:14px;font-weight:800;color:#fecdd3;">🎁 媽媽秘密愛心存摺（{{ sel_year }} 年度責任感＆回饋金）</span>
      <select onchange="location.href='/family/mom_secret?key={{ admin_key }}&year='+this.value" style="width:auto;padding:4px 10px;font-size:12px;background:rgba(15,23,42,0.75);border-color:rgba(251,113,133,0.5);">
        {% for y in years %}
        <option value="{{ y }}" {% if y==sel_year %}selected{% endif %}>{{ y }} 年度</option>
        {% endfor %}
      </select>
    </div>
    <div class="hero-num">NT$ {{ "{:,}".format(year_total) }}</div>
    <div class="muted" style="color:#ffe4e6;">
      自動幫媽媽計算兩姐弟 <b>{{ sel_year }} 年度的「對家負責達成月數」與累積金額</b>——年底或過年時可用下方第 4 格一鍵匯回他們的證券戶！（未匯回總餘額：NT$ {{ "{:,}".format(secret_total) }}）
    </div>
    <div class="sub-grid">
      <div class="mini-box">
        <div class="mini-label">👩 迎昕 {{ sel_year }} 年責任達成</div>
        <div class="mini-val gold-txt">NT$ {{ "{:,}".format(year_yx) }}</div>
        <div class="muted" style="font-size:11px;margin-top:3px;color:#fde68a;">🔥 達成 {{ yx_months }} / 12 個月{% if ret_yx > 0 %}｜已回饋 ${{ "{:,}".format(ret_yx) }}{% endif %}</div>
      </div>
      <div class="mini-box">
        <div class="mini-label">🧑 力宇 {{ sel_year }} 年責任達成</div>
        <div class="mini-val pos">NT$ {{ "{:,}".format(year_ly) }}</div>
        <div class="muted" style="font-size:11px;margin-top:3px;color:#6ee7b7;">🔥 達成 {{ ly_months }} / 12 個月{% if ret_ly > 0 %}｜已回饋 ${{ "{:,}".format(ret_ly) }}{% endif %}</div>
      </div>
    </div>
  </div>

  <!-- 待媽媽確認的轉帳通知（嚴格僅在 status=='待媽媽確認' 時顯示） -->
  {% set pend_cks = checkins | selectattr('status', 'equalto', '待媽媽確認') | list if checkins else [] %}
  {% if pend_cks %}
  <div class="card" style="border-color:rgba(251,113,133,0.55);">
    <div class="sec-title" style="color:#fda4af;">🔔 待媽媽對帳確認（共 {{ pend_cks|length }} 筆）</div>
    {% for c in pend_cks %}
    <div class="row-item" style="flex-direction:column;align-items:stretch;gap:8px;">
      <div>
        <b>{{ c.month }}｜{{ c.member }}</b>（應收合計 <span class="gold-txt">${{ "{:,}".format(c.total_amt) }}</span>）
        <div class="muted">🟦 第一桶存金：${{ "{:,}".format(c.save_amt) }} ｜ 🟧 公開家用：${{ "{:,}".format(c.public_amt) }}{% if c.public_note %}｜{{ c.public_note }}{% endif %}</div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        {% if c.public_amt > 0 %}
        <button class="btn btn-rose btn-sm" style="flex:1;" onclick="confirmCheckin('{{ c.id }}','secret')">🎁 已收足 ${{ "{:,}".format(c.total_amt) }}（入庫＋入秘密存摺）</button>
        {% else %}
        <button class="btn btn-rose btn-sm" style="flex:1;" onclick="confirmCheckin('{{ c.id }}','secret')">🎁 已收足 ${{ "{:,}".format(c.save_amt) }}（存金入帳金庫）</button>
        {% endif %}
        <button class="btn btn-ghost btn-sm" style="color:#fda4af;border-color:rgba(251,113,133,0.4);" onclick="confirmCheckin('{{ c.id }}','reject')">❌ 尚未收足退回</button>
      </div>
    </div>
    {% endfor %}
  </div>
  {% endif %}

  <!-- 第二格：力宇 18,000 起跑定期定額進度控制 -->
  <div class="card">
    <div class="sec-title">🚀 力宇 86.8 萬起跑定期定額（每月 $18,000・2027 啟動）</div>
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <div>
        <div style="font-weight:800;font-size:16px;">目前已完成：<span id="dcaDoneTxt" class="gold-txt">{{ cfg.dca_done }}</span> / {{ cfg.dca_total }} 期</div>
        <div class="muted">累積撥款 NT$ {{ "{:,}".format(cfg.dca_done * cfg.dca_monthly) }}（目標 $868,000）</div>
      </div>
      <div style="display:flex;gap:6px;">
        {% if cfg.dca_done > 0 %}
        <button class="btn btn-ghost btn-sm" onclick="bumpDca(-1)">↩️ -1期</button>
        {% endif %}
        <button class="btn btn-mint btn-sm" onclick="bumpDca(1)">➕ 本月已撥款 (+1期)</button>
      </div>
    </div>
  </div>

  <!-- 第三格：孩子券商截圖 Gemini 視覺 AI 批次匯入 -->
  <div class="card" style="border-color:rgba(167,139,250,0.45);background:linear-gradient(135deg,rgba(124,58,237,0.16),rgba(30,41,59,0.94));">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
      <div class="sec-title" style="color:#ddd6fe;margin:0;">📸 孩子券商截圖 Gemini AI 批次匯入</div>
      <button class="btn btn-ghost btn-sm" style="font-size:11.5px;padding:5px 10px;" onclick="momSyncPrices(this)">🔄 同步現價與配息</button>
    </div>
    <div class="muted" style="margin-bottom:10px;">
      選好孩子後可一次勾選多張券商「庫存損益」、「已實現損益」或「股利查詢」截圖，AI 自動辨識去重、1 次寫入！（股價與公開除息平時皆會自動更新）
    </div>
    <label class="fld-label">選擇孩子帳戶</label>
    <select id="mvMember"><option value="迎昕">👩 迎昕的證券帳戶</option><option value="力宇">🧑 力宇的證券帳戶</option></select>
    <label class="fld-label">選擇券商截圖（可一次多選）</label>
    <input type="file" id="mvFiles" accept="image/*" multiple style="border-style:dashed;border-color:rgba(167,139,250,0.6);">
    <button id="mvParseBtn" class="btn" style="margin-top:10px;background:linear-gradient(135deg,#8b5cf6,#6d28d9);color:#fff;" onclick="parseChildVision()">🤖 開始 AI 辨識截圖</button>
    <div id="mvStatus" class="muted" style="margin-top:8px;color:#fde68a;font-weight:700;"></div>
    <div id="mvPreview" style="display:none;margin-top:10px;">
      <div id="mvModeTxt" style="font-size:12px;color:#6ee7b7;font-weight:700;margin-bottom:6px;"></div>
      <div id="mvRows" style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;"></div>
      <button id="mvCommitBtn" class="btn btn-mint" onclick="commitChildVision()">✅ 確認全部寫入孩子金庫</button>
    </div>
  </div>

  <!-- 第四格：年度秘密帳戶匯回獎勵金（連動股票帳戶現金餘額） -->
  <div class="card" style="border-color:rgba(245,158,11,0.5);background:linear-gradient(135deg,rgba(245,158,11,0.14),rgba(30,41,59,0.95));">
    <div class="sec-title">🧧 年度秘密帳戶匯回獎勵金（連動證券戶現金）</div>
    <div class="muted" style="margin-bottom:10px;">
      一年操作一次！當媽媽把今年幫孩子存下的秘密家用匯回他的證券交割戶後，在這裡按確認，系統會<b>自動加進他的股票帳戶「交割戶現金餘額」</b>並沖銷待回饋金額！
    </div>
    <div class="sub-grid" style="margin-top:0;">
      <div>
        <label class="fld-label" style="margin-top:0;">回饋對象</label>
        <select id="abMember" onchange="onAnnualBonusMemberChange()">
          <option value="力宇" data-rem="{{ rem_ly }}">🧑 力宇（待回饋 ${{ "{:,}".format(rem_ly) }}）</option>
          <option value="迎昕" data-rem="{{ rem_yx }}">👩 迎昕（待回饋 ${{ "{:,}".format(rem_yx) }}）</option>
        </select>
      </div>
      <div>
        <label class="fld-label" style="margin-top:0;">匯回證券戶金額（元）</label>
        <input type="number" id="abAmt" value="{{ rem_ly if rem_ly > 0 else '' }}" placeholder="例：72000" min="1" step="1000">
      </div>
    </div>
    <input type="text" id="abNote" placeholder="選填給孩子的驚喜祝福（例：今年全勤對家負責超棒，媽媽幫你存回證券戶滾複利！）" style="margin-top:8px;">
    <label style="display:flex;align-items:center;gap:8px;margin-top:9px;font-size:12.5px;color:#fde68a;cursor:pointer;">
      <input type="checkbox" id="abNotify" checked style="width:auto;">
      <span>📲 同時發送「🧧 驚喜紅包卡片（含祝福字句）」給孩子與媽媽 LINE 留存</span>
    </label>
    <button class="btn" style="margin-top:10px;" onclick="submitAnnualBonusReturn()">🧧 確認已匯入證券戶・連動加計現金＆發送驚喜卡</button>
    <div id="abDoneBox" style="display:none;margin-top:10px;background:rgba(244,63,94,0.16);border:1px solid rgba(251,113,133,0.45);border-radius:12px;padding:11px 12px;font-size:13px;color:#ffe4e6;line-height:1.6;"></div>
  </div>

  <!-- 第五格：待審核學習獎勵 -->
  <div class="card">
    <div class="sec-title">🏆 學習獎勵申請審核（核發後自動入證券戶現金＆全家同賀）</div>
    {% if pending_learning %}
      {% for r in pending_learning %}
      <div class="row-item" style="flex-direction:column;align-items:stretch;gap:8px;">
        <div><b>{{ r.member }}・{{ r.title }}</b>（{{ r.category }}｜建議 ${{ "{:,}".format(r.suggest_amt) }}）</div>
        {% if r.pic_id %}
        <div>
          <a href="/family/api/cert_img/{{ r.pic_id }}" target="_blank">
            <img src="/family/api/cert_img/{{ r.pic_id }}" alt="證照照片" style="max-width:100%;max-height:160px;border-radius:10px;border:1px solid rgba(251,191,36,0.35);">
          </a>
        </div>
        {% endif %}
        <input type="text" id="lrn_msg_{{ r.id }}" placeholder="💌 寫給孩子的謝謝與鼓勵的話（全家三人 LINE 都看得到！）">
        <div style="display:flex;gap:8px;align-items:center;">
          <input type="number" id="lrn_{{ r.id }}" value="{{ r.suggest_amt }}" style="width:130px;padding:8px;">
          <button class="btn btn-mint btn-sm" style="flex:1;" onclick="approveLearning('{{ r.id }}')">✅ 核准入證券戶＆全家同賀</button>
        </div>
      </div>
      {% endfor %}
    {% else %}
      <div class="muted">目前沒有待審核的學習獎勵申請。</div>
    {% endif %}
  </div>

  <!-- 歷次轉帳對帳紀錄（收合備查） -->
  {% if checkins %}
  <details class="card" style="cursor:pointer;">
    <summary style="font-weight:800;font-size:14px;color:#cbd5e1;outline:none;">📜 查看歷次轉帳對帳紀錄（共 {{ checkins|length }} 筆）</summary>
    <div style="margin-top:10px;">
      {% for c in checkins %}
      <div class="row-item">
        <div>
          <b>{{ c.month }}｜{{ c.member }}</b>
          {% if c.status == '年度回饋已匯回' %}
          （年度回饋匯回證券戶 <span class="pos">+${{ "{:,}".format(c.secret_amt|abs) }}</span>）
          <div class="muted">{{ c.public_note or c.secret_note }}</div>
          {% else %}
          （合計 ${{ "{:,}".format(c.total_amt) }}）
          <div class="muted">存金 ${{ "{:,}".format(c.save_amt) }} ＋ 家用 ${{ "{:,}".format(c.public_amt) }}｜秘密回存 ${{ "{:,}".format(c.secret_amt) }}</div>
          {% endif %}
        </div>
        {% if c.status == '已確認' %}
          <span class="badge badge-mint">已確認</span>
        {% elif c.status == '年度回饋已匯回' %}
          <span class="badge">🧧 已匯回證券戶</span>
        {% elif c.status == '未收足退回' %}
          <span class="badge" style="background:rgba(148,163,184,0.2);color:#cbd5e1;">已退回</span>
        {% else %}
          <span class="badge badge-rose">待確認</span>
        {% endif %}
      </div>
      {% endfor %}
    </div>
  </details>
  {% endif %}

  <!-- 最底部低頻備用區：手動調整持股與現金（預設收合，不佔主畫面） -->
  <details class="card" style="cursor:pointer;">
    <summary style="font-weight:800;font-size:14px;color:#94a3b8;outline:none;">🔧 進階備用：手動微調持股／交割戶現金（少用・點此展開）</summary>
    <div style="margin-top:12px;">
      <div class="muted" style="margin-bottom:10px;">平時直接用上方「AI 截圖匯入」即可；僅在單獨轉入現金或需手動微調數字時使用（股息已由系統公開除息日曆全自動計算，無需手填）：</div>
      {% for h in holdings %}
      <div style="background:rgba(15,23,42,0.55);border-radius:12px;padding:10px;margin-bottom:10px;border:1px solid rgba(255,255,255,0.08);">
        <div style="font-weight:800;font-size:13.5px;color:#fde68a;margin-bottom:6px;">
          {{ h.member }}・{{ h.category }}（{{ h.ticker }} {{ h.name }}）
        </div>
        <div class="sub-grid" style="margin-top:0;">
          <div>
            <div class="mini-label">{% if h.ticker=='CASH' %}現金餘額{% else %}實際股數{% endif %}</div>
            <input type="number" id="sh_{{ h.row }}" value="{{ h.shares }}" style="padding:7px 8px;font-size:14px;">
          </div>
          <div>
            <div class="mini-label">投入總本金</div>
            <input type="number" id="co_{{ h.row }}" value="{{ h.cost }}" style="padding:7px 8px;font-size:14px;">
          </div>
        </div>
        <button class="btn btn-sm" style="margin-top:8px;width:100%;" onclick="saveHolding({{ h.row }}, '{{ h.member }} {{ h.category }}')">💾 更新這筆持股／現金</button>
      </div>
      {% endfor %}
    </div>
  </details>
</div>

<div id="toast" class="toast"></div>
<script>
const ADMIN_KEY = '{{ admin_key }}';
const SEL_YEAR = '{{ sel_year }}';
function onAnnualBonusMemberChange() {
  const sel = document.getElementById('abMember');
  const rem = parseInt(sel.options[sel.selectedIndex].getAttribute('data-rem') || '0', 10) || 0;
  document.getElementById('abAmt').value = rem > 0 ? rem : '';
}
async function submitAnnualBonusReturn() {
  const member = document.getElementById('abMember').value;
  const amount = parseInt(document.getElementById('abAmt').value, 10) || 0;
  const note = document.getElementById('abNote').value.trim();
  const notify_line = document.getElementById('abNotify').checked;
  if (amount <= 0) { alert('請輸入大於 0 元的匯回獎勵金金額！'); return; }
  if (!confirm(`確認已將 ${SEL_YEAR} 年度回饋獎勵金 NT$ ${amount.toLocaleString()} 匯入【${member}】的證券交割戶嗎？\n\n系統將自動幫 ${member} 的股票帳戶「交割戶現金餘額」加計 +$${amount.toLocaleString()}！`)) return;
  const res = await fetch('/family/api/mom_annual_bonus_return?key=' + ADMIN_KEY, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({member, year: SEL_YEAR, amount, note, notify_line})
  });
  const d = await res.json();
  if (d.ok) {
    const box = document.getElementById('abDoneBox');
    box.style.display = 'block';
    box.innerHTML = `🧧 <b>已成功匯回【${member}】證券戶 +$${amount.toLocaleString()}（最新現金 $${(d.new_cash||0).toLocaleString()}）！</b><br>`
      + (notify_line ? `📲 <b>驚喜紅包卡片已推播至 LINE（含媽媽預覽副本）：</b><br>「${d.bless||''}」` : `（未勾選發送 LINE 卡片，僅更新帳戶餘額）`);
    toast(`🧧 已連動加計 ${member} 證券戶現金並發送驚喜卡片！`);
    setTimeout(() => location.reload(), 2600);
  } else {
    alert(d.error || '操作失敗');
  }
}
function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.style.display = 'block';
  setTimeout(() => t.style.display = 'none', 2600);
}
async function confirmCheckin(id, mode) {
  const res = await fetch('/family/api/mom_confirm_checkin?key=' + ADMIN_KEY, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({id, mode})
  });
  const d = await res.json();
  if (d.ok) { toast('✅ 已確認並同步更新！'); setTimeout(() => location.reload(), 900); }
  else alert(d.error || '更新失敗');
}
async function saveHolding(row, label) {
  const shares = parseFloat(document.getElementById('sh_' + row).value) || 0;
  const cost = parseInt(document.getElementById('co_' + row).value, 10) || 0;
  const res = await fetch('/family/api/mom_update_holding?key=' + ADMIN_KEY, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({row, shares, cost})
  });
  const d = await res.json();
  if (d.ok) { toast('✅ 已更新 ' + label); }
  else alert(d.error || '更新失敗');
}
async function bumpDca(delta) {
  const res = await fetch('/family/api/mom_update_dca?key=' + ADMIN_KEY, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({delta})
  });
  const d = await res.json();
  if (d.ok) { toast('✅ 已更新為第 ' + d.done + ' 期！'); setTimeout(() => location.reload(), 900); }
  else alert(d.error || '更新失敗');
}
async function momSyncPrices(btn) {
  btn.disabled = true; btn.textContent = '⏳ 同步中...';
  try {
    const r = await fetch('/family/api/sync_prices', {method: 'POST'});
    const d = await r.json();
    if (d.ok) { toast('✅ 已同步 ' + (d.updated_count || 0) + ' 檔最新現價寫回試算表！'); setTimeout(() => location.reload(), 900); }
    else alert(d.error || '同步失敗');
  } catch (e) { alert('同步異常'); }
  btn.disabled = false; btn.textContent = '🔄 同步現價與配息';
}
let _mvMode = 'realized', _mvBroker = 'AI截圖', _mvItems = [], _mvMember = '迎昕';
async function parseChildVision() {
  const input = document.getElementById('mvFiles');
  if (!input.files || !input.files.length) { alert('請先選擇至少 1 張截圖'); return; }
  _mvMember = document.getElementById('mvMember').value;
  _mvMode = null; _mvBroker = 'AI截圖'; _mvItems = [];
  const btn = document.getElementById('mvParseBtn');
  btn.disabled = true; btn.textContent = '⏳ Gemini AI 判讀中...';
  const files = Array.from(input.files);
  const seen = new Set();
  for (let i = 0; i < files.length; i++) {
    document.getElementById('mvStatus').textContent = '🤖 正在判讀第 ' + (i+1) + ' / ' + files.length + ' 張截圖...';
    const fd = new FormData();
    fd.append('member', _mvMember);
    fd.append('images', files[i]);
    try {
      const r = await fetch('/family/api/mom_vision_parse?key=' + ADMIN_KEY, {method:'POST', body:fd});
      const d = await r.json();
      if (d.ok) {
        if (!_mvMode) _mvMode = d.mode;
        if (d.broker) _mvBroker = d.broker;
        for (const it of (d.items || [])) {
          let sig = '';
          if (_mvMode === 'realized') sig = [it.date, it.code||it.name, it.shares, Math.round((it.net_profit||0)/10)].join('|');
          else if (_mvMode === 'dividends') sig = [it.date, it.code||it.name, Math.round((it.net_dividend||0)/5)].join('|');
          else sig = [it.code||it.name, it.shares].join('|');
          if (seen.has(sig)) it.is_duplicate = true; else seen.add(sig);
          _mvItems.push(it);
        }
      }
    } catch (e) {}
  }
  btn.disabled = false; btn.textContent = '🤖 開始 AI 辨識截圖';
  if (!_mvItems.length) {
    document.getElementById('mvStatus').textContent = '⚠️ 未辨識出有效明細，請確認截圖清晰且含金額。';
    return;
  }
  document.getElementById('mvStatus').textContent = '✅ 辨識完成！共 ' + _mvItems.length + ' 筆（對象：' + _mvMember + '），確認無誤後點下方寫入：';
  if (_mvMode === 'realized') document.getElementById('mvModeTxt').textContent = '📂 判定：賣股已實現戰績 →《子女已實現與配息紀錄》';
  else if (_mvMode === 'dividends') document.getElementById('mvModeTxt').textContent = '📂 判定：現金股利／配息入帳 →《子女已實現與配息紀錄》';
  else document.getElementById('mvModeTxt').textContent = '📂 判定：現有持股庫存 →《子女金庫與持股》';
  const box = document.getElementById('mvRows');
  box.innerHTML = _mvItems.map((it, idx) => {
    const chk = it.is_duplicate ? '' : 'checked';
    const dup = it.is_duplicate ? ' <span style="color:#fda4af;">⚠️疑似重複</span>' : '';
    let detail = '';
    if (_mvMode === 'realized') {
      detail = `${it.date||''}｜${it.name} (${it.shares}股)｜淨損益 <b>${it.net_profit>=0?'+':''}${it.net_profit}</b>${dup}`;
    } else if (_mvMode === 'dividends') {
      detail = `${it.date||''}｜${it.name}${it.shares?(' ('+it.shares+'股)'):''}｜實領股息 <b style="color:#fde68a;">+${it.net_dividend}</b>${dup}`;
    } else {
      detail = `${it.name} (${it.code||''})｜${it.shares}股｜均價 <b>${it.avg_cost}</b>`;
    }
    return `<label style="display:flex;align-items:center;gap:8px;background:rgba(15,23,42,0.7);padding:8px 10px;border-radius:10px;font-size:12px;">
      <input type="checkbox" class="mv-chk" data-i="${idx}" ${chk} style="width:auto;">
      <span>${detail}</span>
    </label>`;
  }).join('');
  document.getElementById('mvPreview').style.display = 'block';
}
async function commitChildVision() {
  const chosen = [];
  document.querySelectorAll('.mv-chk').forEach(c => { if (c.checked) chosen.push(_mvItems[parseInt(c.dataset.i, 10)]); });
  if (!chosen.length) { alert('請至少勾選 1 筆資料'); return; }
  const btn = document.getElementById('mvCommitBtn');
  btn.disabled = true; btn.textContent = '⏳ 寫入試算表中...';
  const r = await fetch('/family/api/mom_vision_commit?key=' + ADMIN_KEY, {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({member: _mvMember, mode: _mvMode, broker: _mvBroker, items: chosen})
  });
  const d = await r.json();
  if (d.ok) { toast('🎉 已成功寫入【' + _mvMember + '】的金庫！'); setTimeout(() => location.reload(), 900); }
  else { alert(d.error || '寫入失敗'); btn.disabled = false; btn.textContent = '✅ 確認全部寫入孩子金庫'; }
}
async function addChildProfit() {
  const payload = {
    member: document.getElementById('cpMember').value,
    type: document.getElementById('cpType').value,
    date: document.getElementById('cpDate').value.trim(),
    name: document.getElementById('cpName').value.trim(),
    shares: parseInt(document.getElementById('cpShares').value, 10) || 0,
    cost: parseInt(document.getElementById('cpCost').value, 10) || 0,
    amount: parseInt(document.getElementById('cpAmt').value, 10) || 0,
    note: document.getElementById('cpNote').value.trim(),
  };
  if (!payload.name || payload.amount === 0) { alert('請填寫標的名稱與金額'); return; }
  const res = await fetch('/family/api/mom_add_child_profit?key=' + ADMIN_KEY, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify(payload)
  });
  const d = await res.json();
  if (d.ok) { toast('🏆 已寫入孩子金庫戰績！'); setTimeout(() => location.reload(), 900); }
  else alert(d.error || '寫入失敗');
}
async function approveLearning(id) {
  const amt = parseInt(document.getElementById('lrn_' + id).value, 10) || 0;
  const encouragement = (document.getElementById('lrn_msg_' + id)?.value || '').trim();
  const res = await fetch('/family/api/mom_approve_learning?key=' + ADMIN_KEY, {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({id, amount: amt, encouragement})
  });
  const d = await res.json();
  if (d.ok) { toast('🏆 已核准、連動入證券戶現金並推播全家同賀！'); setTimeout(() => location.reload(), 1000); }
  else alert(d.error || '核准失敗');
}
</script>
</body>
</html>
"""


GOALS_HTML = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <title>📅 共同行事曆及提案｜{{ brand }}</title>
  """ + BASE_STYLE + """
  <style>
    .cal-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; margin-top: 8px; }
    .cal-hdr { text-align: center; font-size: 11px; font-weight: 800; color: #94a3b8; padding: 4px 0; }
    .cal-cell {
      min-height: 62px; background: rgba(15,23,42,0.65); border: 1px solid rgba(255,255,255,0.08);
      border-radius: 8px; padding: 4px 3px; font-size: 10px; overflow: hidden; cursor: pointer;
    }
    .cal-cell.cal-picked { border: 2px solid #fbbf24 !important; box-shadow: 0 0 0 1px #fbbf24 inset; background: rgba(245,158,11,0.18) !important; }
    .cal-cell.all-free { border-color: rgba(16,185,129,0.55); background: rgba(16,185,129,0.10); }
    .cal-cell.day-free { border-color: rgba(56,189,248,0.45); }
    .cal-day { font-weight: 800; font-size: 11px; color: #e2e8f0; margin-bottom: 2px; display: flex; justify-content: space-between; }
    .ev-chip { border-radius: 4px; padding: 1px 3px; margin-top: 2px; font-size: 9.5px; line-height: 1.25; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .ev-Sandy { background: rgba(251,191,36,0.22); color: #fde68a; }
    .ev-迎昕 { background: rgba(56,189,248,0.22); color: #bae6fd; }
    .ev-力宇 { background: rgba(52,211,153,0.22); color: #a7f3d0; }
    .tab-row { display: flex; gap: 8px; margin-bottom: 10px; }
    .tab-btn { flex: 1; padding: 8px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.14); background: rgba(15,23,42,0.55); color: #cbd5e1; font-weight: 800; font-size: 13px; cursor: pointer; }
    .tab-btn.active { background: linear-gradient(135deg,#6366f1,#4338ca); color: #fff; border-color: #818cf8; }
    .pv-row { background: rgba(15,23,42,0.75); border: 1px solid rgba(167,139,250,0.35); border-radius: 10px; padding: 8px; margin-bottom: 8px; }
  </style>
</head>
<body>
<div class="wrap">
  <div class="brand-bar">
    <div class="brand-title">✨ {{ brand }}</div>
    <span class="badge badge-purple">📅 共同行事曆及提案</span>
  </div>

  <!-- 身分切換（方便確認目前以誰的身分標記／提案） -->
  <div class="card" style="padding:10px 14px;">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
      <span class="muted" style="color:#e2e8f0;font-weight:700;">目前操作身分：</span>
      <select id="roleSel" onchange="location.href='/family/goals?month={{ month }}&role='+encodeURIComponent(this.value)" style="width:auto;padding:6px 12px;font-size:13px;">
        <option value="Sandy" {% if role=='Sandy' %}selected{% endif %}>👑 媽媽 Sandy</option>
        <option value="迎昕" {% if role=='迎昕' %}selected{% endif %}>👩 姊姊 迎昕</option>
        <option value="力宇" {% if role=='力宇' %}selected{% endif %}>🧑 弟弟 力宇</option>
      </select>
    </div>
  </div>

  <!-- 一、家庭共同行事曆 -->
  <div class="card card-gold">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
      <div class="sec-title" style="margin:0;">📅 {{ month }} 家庭共同行事曆（全家公開）</div>
      <select onchange="location.href='/family/goals?month='+this.value+'&role={{ role }}'" style="width:auto;padding:5px 10px;font-size:13px;">
        {% for m in months %}
        <option value="{{ m }}" {% if m==month %}selected{% endif %}>{{ m }}</option>
        {% endfor %}
      </select>
    </div>
    <div class="muted" style="margin-top:6px;color:#fef3c7;">
      迎昕打工／力宇值班／私人行程皆可標記，三個人都看得到，方便喬出一起吃飯、出去玩的時間！
    </div>

    <!-- 自動算出全家共同空檔 -->
    <div style="background:rgba(15,23,42,0.68);border-radius:12px;padding:10px 12px;margin-top:10px;font-size:12.5px;line-height:1.6;">
      <div>
        <b style="color:#6ee7b7;">🟢 全天共同空檔（{{ free_info.all_day|length }} 天）：</b>
        {% if free_info.all_day %}
          <span style="color:#d1fae5;">{{ free_info.all_day[:10] | map('replace', month + '-', month[-2:] + '/') | join('、') }}{% if free_info.all_day|length > 10 %}…{% endif %}</span>
        {% else %}
          <span class="muted">本月每天都有人排行程</span>
        {% endif %}
      </div>
      <div style="margin-top:4px;">
        <b style="color:#7dd3fc;">🌞 僅白天有空（{{ free_info.daytime|length }} 天）：</b>
        {% if free_info.daytime %}
          <span style="color:#bae6fd;">{{ free_info.daytime[:10] | map('replace', month + '-', month[-2:] + '/') | join('、') }}</span>
        {% else %}
          <span class="muted">無（或皆屬全天有空）</span>
        {% endif %}
      </div>
    </div>

    <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:8px;font-size:11px;">
      <span class="ev-chip ev-Sandy">👑 媽媽</span>
      <span class="ev-chip ev-迎昕">👩 迎昕</span>
      <span class="ev-chip ev-力宇">🧑 力宇</span>
      <span style="color:#6ee7b7;">□ 綠框＝全天都有空</span>
      <span style="color:#7dd3fc;">□ 藍框＝白天有空</span>
    </div>

    <!-- 七欄月曆 -->
    <div class="cal-grid">
      {% for w in ['日','一','二','三','四','五','六'] %}
      <div class="cal-hdr">{{ w }}</div>
      {% endfor %}
      {% for cell in cal_cells %}
        {% if cell is none %}
          <div></div>
        {% else %}
          <div class="cal-cell {% if cell.is_all_free %}all-free{% elif cell.is_day_free %}day-free{% endif %}" data-date="{{ cell.date }}" onclick="toggleDayPick('{{ cell.date }}', this)">
            <div class="cal-day">
              <span>{{ cell.day }}</span>
              {% if cell.is_all_free %}<span style="color:#6ee7b7;font-size:9px;">空</span>{% elif cell.is_day_free %}<span style="color:#7dd3fc;font-size:9px;">日</span>{% endif %}
            </div>
            {% for ev in cell.events[:3] %}
            <div class="ev-chip ev-{{ ev.member }}" title="{{ ev.member }} {{ ev.start }}-{{ ev.end }} {{ ev.title }}">
              {% if ev.member=='Sandy' %}媽{% elif ev.member=='迎昕' %}迎{% else %}力{% endif %}:{{ ev.title }}
            </div>
            {% endfor %}
            {% if cell.events|length > 3 %}
            <div style="font-size:9px;color:#94a3b8;">+{{ cell.events|length - 3 }}筆</div>
            {% endif %}
          </div>
        {% endif %}
      {% endfor %}
    </div>

    <!-- 點選任一天立即查看當日完整明細 -->
    <div id="dayDetailBox" style="display:none;margin-top:10px;background:rgba(15,23,42,0.82);border:1px solid rgba(251,191,36,0.45);border-radius:12px;padding:10px 12px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
        <b id="dayDetailTitle" style="color:#fde68a;font-size:13.5px;"></b>
        <button type="button" class="btn btn-ghost btn-sm" style="width:auto;padding:2px 8px;" onclick="document.getElementById('dayDetailBox').style.display='none'">✕</button>
      </div>
      <div id="dayDetailBody" style="font-size:12.5px;color:#e2e8f0;"></div>
    </div>
  </div>

  <!-- 新增行程（手動 ＋ AI 拍班表可先修改） -->
  <div class="card">
    <div class="sec-title">➕ 標記我的行程／班表／有空時間</div>
    <div class="tab-row">
      <button type="button" id="tabManBtn" class="tab-btn active" onclick="switchCalTab('manual')">✏️ 手動新增</button>
      <button type="button" id="tabAiBtn" class="tab-btn" onclick="switchCalTab('ai')">🤖 AI 拍班表（可先修改）</button>
    </div>

    <div id="calManualBox">
      <div id="pickedDaysBar" style="display:none;margin-bottom:8px;padding:8px 10px;border-radius:10px;background:rgba(245,158,11,0.15);border:1px solid rgba(251,191,36,0.45);font-size:12px;color:#fde68a;">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
          <span id="pickedDaysTxt"></span>
          <button type="button" class="btn btn-ghost btn-sm" style="width:auto;padding:3px 8px;" onclick="clearPickedDays()">清除</button>
        </div>
      </div>
      <div class="sub-grid" style="margin-top:0;">
        <div>
          <label class="fld-label" style="margin-top:0;">開始日期（或直接點上方月曆連選多天）</label>
          <input type="date" id="cDate" onchange="syncEndDate()">
        </div>
        <div>
          <label class="fld-label" style="margin-top:0;">結束日期（連假選多天）</label>
          <input type="date" id="cEndDate">
        </div>
      </div>
      <label class="fld-label">類型</label>
      <select id="cCat">
        {% for cat in cal_categories %}
        <option value="{{ cat }}">{{ cat }}</option>
        {% endfor %}
      </select>
      <div class="sub-grid">
        <div>
          <label class="fld-label">開始時間</label>
          <input type="time" id="cStart" value="18:00">
        </div>
        <div>
          <label class="fld-label">結束時間</label>
          <input type="time" id="cEnd" value="22:00">
        </div>
      </div>
      <label class="fld-label">標題說明（不想寫太細可直接點「🔒 私人行程」）</label>
      <input type="text" id="cTitle" placeholder="例：餐廳打工、值班、打球、🔒 私人行程...">
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;">
        <button type="button" class="btn btn-ghost btn-sm" onclick="quickCal('聚餐／私人','🔒 私人行程')">🔒 私人行程</button>
        <button type="button" class="btn btn-ghost btn-sm" onclick="quickCal('回家／回南部','🏠 回南部／回家')">🏠 回家／回南部</button>
        <button type="button" class="btn btn-ghost btn-sm" onclick="quickCal('放假／有空','🟢 放假有空')">🟢 放假有空</button>
      </div>
      <button type="button" class="btn btn-mint" style="margin-top:12px;" onclick="addManualEvent()">💾 寫入家庭共同行事曆</button>
    </div>

    <div id="calAiBox" style="display:none;">
      <div class="muted" style="margin-bottom:8px;">
        上傳班表或行事曆截圖後，AI 會先列出辨識結果；<b>妳可以自由修改錯的日期、時段或刪除／補加</b>，按「確認寫入」才會真正放進月曆！
      </div>
      <input type="file" id="calAiFile" accept="image/*" style="border-style:dashed;border-color:rgba(167,139,250,0.6);">
      <button type="button" id="calAiBtn" class="btn" style="margin-top:10px;background:linear-gradient(135deg,#8b5cf6,#6d28d9);color:#fff;" onclick="parseScheduleAi()">🤖 開始 AI 辨識班表截圖</button>
      <div id="calAiStatus" class="muted" style="margin-top:8px;color:#fde68a;font-weight:700;"></div>
      <div id="calAiPreview" style="display:none;margin-top:10px;">
        <div id="calAiRows"></div>
        <div style="display:flex;gap:8px;margin-top:8px;">
          <button type="button" class="btn btn-ghost btn-sm" onclick="addBlankPreviewRow()">➕ 補加一筆</button>
          <button type="button" class="btn btn-mint" style="flex:1;" onclick="commitScheduleAi()">✅ 確認無誤，寫入行事曆</button>
        </div>
      </div>
    </div>
  </div>

  <!-- 當月行程列表（可刪除自己的紀錄） -->
  {% if month_events %}
  <details class="card" style="cursor:pointer;">
    <summary style="font-weight:800;font-size:14px;color:#fde68a;outline:none;">📋 查看 {{ month }} 全部行程明細（共 {{ month_events|length }} 筆・可刪除）</summary>
    <div style="margin-top:10px;">
      {% for ev in month_events %}
      <div class="row-item">
        <div>
          <div style="font-weight:800;font-size:13.5px;">{{ ev.date }}（{{ ev.start }}–{{ ev.end }}）｜{{ ev.member }}</div>
          <div class="muted">{{ ev.category }}・{{ ev.title }}</div>
        </div>
        {% if role == 'Sandy' or ev.member == role %}
        <button type="button" class="btn btn-ghost btn-sm" style="width:auto;padding:4px 9px;" onclick="delEvent('{{ ev.id }}')">🗑️</button>
        {% endif %}
      </div>
      {% endfor %}
    </div>
  </details>
  {% endif %}

  <!-- 二、共同小目標提案板（不分攤金額・表態＋媽媽拍板） -->
  <div class="card" style="border-color:rgba(167,139,250,0.45);">
    <div class="sec-title" style="color:#ddd6fe;">🎯 共同小目標提案板（旅遊／聚餐一起討論・不分攤金額）</div>
    <div class="muted" style="margin-bottom:10px;">
      不管是 2027 過年全家出國旅遊，還是週末一起去吃頓好吃的，歡迎隨時提案！<b>只列預估總金額供參考，不會算每人分攤，也不動用任何人的投資金庫。</b>
    </div>
    {% if goals %}
      {% for g in goals %}
      <div style="background:rgba(15,23,42,0.7);border:1px solid rgba(255,255,255,0.12);border-radius:14px;padding:12px;margin-bottom:12px;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
          <div>
            <span class="badge" style="font-size:10px;padding:2px 7px;">{{ g.kind }}</span>
            <div style="font-weight:900;font-size:15.5px;color:#fff;margin-top:4px;">{{ g.title }}</div>
            <div class="muted">提案人：{{ g.proposer }}{% if g.target_date %}｜預計日期：{{ g.target_date }}{% endif %}{% if g.budget > 0 %}｜預估總金額：NT$ {{ "{:,}".format(g.budget) }}{% endif %}</div>
          </div>
          <span class="badge badge-sky" style="flex-shrink:0;">{{ g.status }}</span>
        </div>

        {% if g.conflicts %}
        <div style="margin-top:8px;background:rgba(244,63,94,0.16);border:1px solid rgba(251,113,133,0.45);border-radius:8px;padding:6px 10px;font-size:12px;color:#fecdd3;">
          ⚠️ <b>行程撞期提醒：</b>
          {% for c in g.conflicts %}{{ c.member }} {{ c.start }}-{{ c.end }}（{{ c.title }}）{% if not loop.last %}；{% endif %}{% endfor %}
        </div>
        {% endif %}

        {% if g.plan %}
        <div style="margin-top:8px;font-size:13px;color:#e2e8f0;line-height:1.6;white-space:pre-line;">{{ g.plan }}</div>
        {% endif %}
        {% if g.pic_id %}
        <div style="margin-top:8px;">
          <a href="/family/api/cert_img/{{ g.pic_id }}" target="_blank">
            <img src="/family/api/cert_img/{{ g.pic_id }}" alt="行程附件" style="max-width:100%;max-height:180px;border-radius:10px;border:1px solid rgba(251,191,36,0.35);">
          </a>
        </div>
        {% endif %}
        {% if g.mom_note %}
        <div style="margin-top:8px;background:rgba(245,158,11,0.14);border-left:3px solid #fbbf24;border-radius:6px;padding:6px 10px;font-size:12.5px;color:#fef3c7;">
          👑 <b>媽媽拍板備註：</b>{{ g.mom_note }}
        </div>
        {% endif %}

        <!-- 三人表態狀態 + 按鈕 -->
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:10px;flex-wrap:wrap;">
          <div style="font-size:12px;color:#cbd5e1;">
            {% for m_name in ['Sandy','迎昕','力宇'] %}
              <span style="margin-right:8px;">{{ m_name }}：{{ g.reacts.get(m_name, '⏳') }}</span>
            {% endfor %}
          </div>
          <div style="display:flex;gap:6px;">
            <button type="button" class="btn btn-mint btn-sm" style="width:auto;" onclick="reactGoal('{{ g.id }}','👍')">👍 想去</button>
            <button type="button" class="btn btn-ghost btn-sm" style="width:auto;" onclick="reactGoal('{{ g.id }}','🤔')">🤔 再想想</button>
          </div>
        </div>

        <!-- 留言區 -->
        {% if g.comments %}
        <div style="margin-top:8px;padding-top:8px;border-top:1px solid rgba(255,255,255,0.08);font-size:12px;">
          {% for cm in g.comments %}
          <div style="margin-bottom:3px;"><b style="color:#fde68a;">{{ cm.member }}：</b><span style="color:#e2e8f0;">{{ cm.text }}</span> <span class="muted">({{ cm.ts }})</span></div>
          {% endfor %}
        </div>
        {% endif %}
        <div style="display:flex;gap:6px;margin-top:8px;">
          <input type="text" id="cmt_{{ g.id }}" placeholder="留句想法（如：幾號我比較有空、想吃什麼...）" style="padding:7px 10px;font-size:12.5px;">
          <button type="button" class="btn btn-ghost btn-sm" style="width:auto;flex-shrink:0;" onclick="commentGoal('{{ g.id }}')">💬 送出</button>
        </div>

        {% if role == 'Sandy' %}
        <div style="display:flex;gap:6px;margin-top:8px;padding-top:8px;border-top:1px dashed rgba(251,191,36,0.3);flex-wrap:wrap;">
          <input type="text" id="mnote_{{ g.id }}" placeholder="媽媽拍板一句話..." style="flex:1;min-width:140px;padding:7px 10px;font-size:12px;">
          <button type="button" class="btn btn-sm" style="width:auto;" onclick="setGoalStatus('{{ g.id }}','✅ 全家通過')">✅ 媽媽拍板通過</button>
          <button type="button" class="btn btn-ghost btn-sm" style="width:auto;" onclick="setGoalStatus('{{ g.id }}','🎉 已完成')">🎉 已完成</button>
        </div>
        {% endif %}
      </div>
      {% endfor %}
    {% else %}
      <div class="muted">目前還沒有提案，快在下方新增第一個共同小目標吧！</div>
    {% endif %}
  </div>

  <!-- 新增共同小目標 -->
  <div class="card">
    <div class="sec-title">💡 提出新的共同小目標</div>
    <label class="fld-label">提案類型</label>
    <select id="gKind" onchange="onGoalKindChange()">
      <option value="旅遊大事">✈️ 旅遊大事（出國／家族旅行）</option>
      <option value="吃頓好吃的">🍽️ 吃頓好吃的（快速提案）</option>
    </select>
    <label class="fld-label">目標標題</label>
    <input type="text" id="gTitle" placeholder="例：2027 過年沖繩家族旅遊、週末去吃燒肉">
    <div class="sub-grid">
      <div>
        <label class="fld-label">預計日期（選填）</label>
        <input type="date" id="gDate">
      </div>
      <div>
        <label class="fld-label">預估總金額（選填，不分攤）</label>
        <input type="number" id="gBudget" placeholder="0" min="0">
      </div>
    </div>
    <div id="gBigBox">
      <label class="fld-label">計畫說明（目的地、天數、想法）</label>
      <textarea id="gPlan" rows="3" placeholder="例：初二～初六五天四夜，想找有海景的飯店，大家看看哪幾天放假..."></textarea>
      <div style="margin-top:8px;padding:10px;border-radius:10px;border:1px dashed rgba(167,139,250,0.55);background:rgba(124,58,237,0.10);">
        <div style="font-size:12px;font-weight:700;color:#ddd6fe;margin-bottom:6px;">🤖 AI 幫忙整理行程（可上傳旅遊截圖，自動填入標題／預算／摘要）</div>
        <input type="file" id="gAiFile" accept="image/*">
        <button type="button" id="gAiBtn" class="btn btn-ghost btn-sm" style="margin-top:6px;" onclick="parseGoalAi()">✨ 用 AI 整理截圖或計畫文字</button>
      </div>
    </div>
    <input type="hidden" id="gPicId" value="">
    <button type="button" class="btn" style="margin-top:14px;" onclick="submitGoal()">🚀 送出提案並通知全家人</button>
  </div>
</div>

<div id="toast" class="toast"></div>
<script>
const CUR_ROLE = '{{ role }}';
const CUR_MONTH = '{{ month }}';
const todayStr = new Date(new Date().getTime() - new Date().getTimezoneOffset()*60000).toISOString().slice(0,10);
document.getElementById('cDate').value = todayStr;
document.getElementById('cEndDate').value = todayStr;
const _pickedDays = new Set();

function syncEndDate() {
  const s = document.getElementById('cDate').value;
  const e = document.getElementById('cEndDate').value;
  if (s && (!e || e < s)) document.getElementById('cEndDate').value = s;
}
const MONTH_EVENTS = {{ month_events | tojson }};
function showDayDetail(ds) {
  const box = document.getElementById('dayDetailBox');
  const title = document.getElementById('dayDetailTitle');
  const body = document.getElementById('dayDetailBody');
  const list = MONTH_EVENTS.filter(e => e.date === ds);
  title.textContent = `🔍 ${ds} 當日行程明細（共 ${list.length} 筆）`;
  if (!list.length) {
    body.innerHTML = '<div style="color:#6ee7b7;">🟢 這天目前三個人都沒有排行程，全天共同有空！</div>';
  } else {
    body.innerHTML = list.map(ev => {
      const canDel = (CUR_ROLE === 'Sandy' || ev.member === CUR_ROLE);
      const delBtn = canDel ? `<button type="button" class="btn btn-ghost btn-sm" style="width:auto;padding:2px 7px;" onclick="event.stopPropagation();delEvent('${ev.id}')">🗑️</button>` : '';
      return `<div class="row-item" style="padding:6px 0;">
        <div><b>${ev.member}</b>（${ev.start}–${ev.end}）｜<span style="color:#fde68a;">${ev.category}</span>・${ev.title}</div>
        ${delBtn}
      </div>`;
    }).join('');
  }
  box.style.display = 'block';
}
function toggleDayPick(ds, el) {
  showDayDetail(ds);
  if (_pickedDays.has(ds)) { _pickedDays.delete(ds); el.classList.remove('cal-picked'); }
  else { _pickedDays.add(ds); el.classList.add('cal-picked'); }
  const bar = document.getElementById('pickedDaysBar');
  if (_pickedDays.size > 0) {
    const arr = Array.from(_pickedDays).sort();
    bar.style.display = 'block';
    document.getElementById('pickedDaysTxt').textContent = `📌 已在月曆點選 ${arr.length} 天：` + arr.map(d => d.slice(5).replace('-', '/')).join('、');
  } else {
    bar.style.display = 'none';
  }
}
function clearPickedDays() {
  _pickedDays.clear();
  document.querySelectorAll('.cal-cell.cal-picked').forEach(el => el.classList.remove('cal-picked'));
  document.getElementById('pickedDaysBar').style.display = 'none';
}

function showToast(m) {
  const t = document.getElementById('toast');
  t.textContent = m; t.style.display = 'block';
  setTimeout(() => t.style.display = 'none', 2800);
}
function switchCalTab(tab) {
  document.getElementById('calManualBox').style.display = tab === 'manual' ? 'block' : 'none';
  document.getElementById('calAiBox').style.display = tab === 'ai' ? 'block' : 'none';
  document.getElementById('tabManBtn').classList.toggle('active', tab === 'manual');
  document.getElementById('tabAiBtn').classList.toggle('active', tab === 'ai');
}
function quickCal(cat, title) {
  document.getElementById('cCat').value = cat;
  document.getElementById('cTitle').value = title;
  if (cat === '放假／有空' || cat === '回家／回南部') {
    document.getElementById('cStart').value = '00:00';
    document.getElementById('cEnd').value = '23:59';
  }
}
function expandDateRange(s, e) {
  if (!s) return [];
  if (!e || e < s) return [s];
  const out = [];
  let cur = new Date(s + 'T00:00:00');
  const end = new Date(e + 'T00:00:00');
  while (cur <= end && out.length < 31) {
    const y = cur.getFullYear(), m = String(cur.getMonth() + 1).padStart(2, '0'), d = String(cur.getDate()).padStart(2, '0');
    out.push(`${y}-${m}-${d}`);
    cur.setDate(cur.getDate() + 1);
  }
  return out;
}
async function addManualEvent() {
  const dates = _pickedDays.size > 0
    ? Array.from(_pickedDays).sort()
    : expandDateRange(document.getElementById('cDate').value, document.getElementById('cEndDate').value);
  if (!dates.length) { alert('請先選擇日期或在月曆上點選日子'); return; }
  const start = document.getElementById('cStart').value || '09:00';
  const end = document.getElementById('cEnd').value || '18:00';
  const category = document.getElementById('cCat').value;
  const title = document.getElementById('cTitle').value.trim() || category;
  const items = dates.map(date => ({ date, start, end, category, title }));
  const r = await fetch('/family/api/calendar_batch_add', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({member: CUR_ROLE, items})
  });
  const d = await r.json();
  if (d.ok) { showToast(`✅ 已寫入 ${d.added} 天行程到共同行事曆！`); setTimeout(() => location.reload(), 800); }
  else alert(d.error || '寫入失敗');
}

let _calAiItems = [];
const CAL_CATS = {{ cal_categories | tojson }};
function renderCalPreview() {
  const box = document.getElementById('calAiRows');
  box.innerHTML = _calAiItems.map((it, i) => `
    <div class="pv-row">
      <div style="display:flex;gap:6px;margin-bottom:5px;align-items:center;">
        <input type="date" value="${it.date}" onchange="_calAiItems[${i}].date=this.value" style="padding:6px;font-size:12px;">
        <button type="button" class="btn btn-ghost btn-sm" style="width:auto;padding:5px 9px;" onclick="_calAiItems.splice(${i},1);renderCalPreview()">🗑️</button>
      </div>
      <div style="display:flex;gap:6px;margin-bottom:5px;">
        <input type="time" value="${it.start}" onchange="_calAiItems[${i}].start=this.value" style="padding:6px;font-size:12px;">
        <input type="time" value="${it.end}" onchange="_calAiItems[${i}].end=this.value" style="padding:6px;font-size:12px;">
      </div>
      <div style="display:flex;gap:6px;">
        <select onchange="_calAiItems[${i}].category=this.value" style="padding:6px;font-size:12px;width:45%;">
          ${CAL_CATS.map(c => `<option value="${c}" ${c===it.category?'selected':''}>${c}</option>`).join('')}
        </select>
        <input type="text" value="${(it.title||'').replace(/"/g,'&quot;')}" onchange="_calAiItems[${i}].title=this.value" placeholder="說明" style="padding:6px;font-size:12px;">
      </div>
    </div>
  `).join('');
}
function addBlankPreviewRow() {
  _calAiItems.push({date: document.getElementById('cDate').value || (CUR_MONTH + '-01'), start:'09:00', end:'18:00', category:'打工／值班', title:''});
  renderCalPreview();
}
async function parseScheduleAi() {
  const f = document.getElementById('calAiFile');
  if (!f.files || !f.files.length) { alert('請先選擇班表或行事曆截圖'); return; }
  const btn = document.getElementById('calAiBtn');
  btn.disabled = true; btn.textContent = '⏳ AI 判讀班表中...';
  const fd = new FormData();
  fd.append('image', f.files[0]);
  fd.append('month', CUR_MONTH);
  try {
    const r = await fetch('/family/api/calendar_vision', {method:'POST', body: fd});
    const d = await r.json();
    if (d.ok && d.items && d.items.length) {
      _calAiItems = d.items;
      renderCalPreview();
      document.getElementById('calAiStatus').textContent = `✅ 辨識到 ${d.items.length} 筆！請檢查以下日期與時段，若有誤差可直接修改後再寫入：`;
      document.getElementById('calAiPreview').style.display = 'block';
    } else {
      document.getElementById('calAiStatus').textContent = '⚠️ ' + (d.error || '未能辨識出班表，請改用手動新增');
    }
  } catch (e) {
    document.getElementById('calAiStatus').textContent = '⚠️ 網路異常，請稍後再試';
  }
  btn.disabled = false; btn.textContent = '🤖 開始 AI 辨識班表截圖';
}
async function commitScheduleAi() {
  if (!_calAiItems.length) { alert('目前沒有可寫入的項目'); return; }
  const r = await fetch('/family/api/calendar_batch_add', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({member: CUR_ROLE, items: _calAiItems})
  });
  const d = await r.json();
  if (d.ok) { showToast(`🎉 已寫入 ${d.added} 筆行程！`); setTimeout(() => location.reload(), 900); }
  else alert(d.error || '寫入失敗');
}
async function delEvent(id) {
  if (!confirm('確定要刪除這筆行程嗎？')) return;
  const r = await fetch('/family/api/calendar_delete', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id, role: CUR_ROLE})
  });
  const d = await r.json();
  if (d.ok) { showToast('🗑️ 已刪除'); setTimeout(() => location.reload(), 700); }
  else alert(d.error || '刪除失敗');
}

function onGoalKindChange() {
  const k = document.getElementById('gKind').value;
  document.getElementById('gBigBox').style.display = k === '旅遊大事' ? 'block' : 'none';
}
async function parseGoalAi() {
  const f = document.getElementById('gAiFile');
  const planTxt = document.getElementById('gPlan').value.trim();
  if ((!f.files || !f.files.length) && !planTxt) { alert('請先選擇行程截圖或在上方貼上計畫文字'); return; }
  const btn = document.getElementById('gAiBtn');
  btn.disabled = true; btn.textContent = '⏳ AI 整理中...';
  const fd = new FormData();
  if (f.files && f.files.length) fd.append('image', f.files[0]);
  fd.append('text_hint', planTxt);
  try {
    const r = await fetch('/family/api/goal_vision', {method:'POST', body: fd});
    const d = await r.json();
    if (d.pic_id) document.getElementById('gPicId').value = d.pic_id;
    if (d.ok) {
      if (d.title) document.getElementById('gTitle').value = d.title;
      if (d.target_date) document.getElementById('gDate').value = d.target_date;
      if (d.budget) document.getElementById('gBudget').value = d.budget;
      if (d.plan) document.getElementById('gPlan').value = d.plan;
      showToast('✨ AI 已幫忙整理好提案欄位！');
    } else {
      alert(d.error || 'AI 整理失敗，可手動填寫');
    }
  } catch (e) { alert('連線異常'); }
  btn.disabled = false; btn.textContent = '✨ 用 AI 整理截圖或計畫文字';
}
async function submitGoal() {
  const title = document.getElementById('gTitle').value.trim();
  if (!title) { alert('請填寫目標標題喔！'); return; }
  const r = await fetch('/family/api/goal_add', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({
      kind: document.getElementById('gKind').value,
      title,
      proposer: CUR_ROLE,
      target_date: document.getElementById('gDate').value,
      budget: parseInt(document.getElementById('gBudget').value, 10) || 0,
      plan: document.getElementById('gPlan').value.trim(),
      pic_id: document.getElementById('gPicId').value.trim(),
    })
  });
  const d = await r.json();
  if (d.ok) { showToast('🎉 已送出提案並通知全家人！'); setTimeout(() => location.reload(), 1000); }
  else alert(d.error || '送出失敗');
}
async function reactGoal(id, reaction) {
  const r = await fetch('/family/api/goal_react', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id, member: CUR_ROLE, reaction})
  });
  const d = await r.json();
  if (d.ok) location.reload(); else alert(d.error || '操作失敗');
}
async function commentGoal(id) {
  const inp = document.getElementById('cmt_' + id);
  const text = (inp.value || '').trim();
  if (!text) return;
  const r = await fetch('/family/api/goal_comment', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id, member: CUR_ROLE, text})
  });
  const d = await r.json();
  if (d.ok) location.reload(); else alert(d.error || '留言失敗');
}
async function setGoalStatus(id, status) {
  const mom_note = (document.getElementById('mnote_' + id)?.value || '').trim();
  const r = await fetch('/family/api/goal_status', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id, role: CUR_ROLE, status, mom_note})
  });
  const d = await r.json();
  if (d.ok) { showToast('✅ 已更新並通知全家人！'); setTimeout(() => location.reload(), 900); }
  else alert(d.error || '更新失敗');
}
</script>
</body>
</html>
"""
