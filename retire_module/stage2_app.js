/**
 * 退休人生計畫 — 第二階段：退休後社會保險與家庭風險管理 (R01–R06)
 * 獨立運作於 #tabStage2，絕不修改原公司退休金與優退模組。
 */
(function (global) {
  'use strict';

  const S2_KEY = 'sandy_retire_stage2_v1';

  const DEFAULT_STATE = {
    activeTopTab: 'stage1', // 'stage1' | 'stage2'
    activeMod: 'R01',       // 'R01'..'R06' | 'POLICY'
    unit: 'yuan',           // 'yuan' | 'wan'
    profile: {
      birthDate: (window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.birthDate) || '1980-01-01',
      hireDate: (window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.hireDate) || '2005-01-01',
      baseSalary: Number((window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.baseSalary) || 60000),
      leaveAge: Number((window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.leaveAge) || 55),
      laborYearsAtLeave: Number((window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.laborYearsAtLeave) || 25),
      avg60: Number((window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.avg60) || 45800),
      avg36: Number((window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.avg36) || 45800),
      childrenCount: Number((window.RETIRE_CLOUD_CFG && window.RETIRE_CLOUD_CFG.childrenCount) || 1),
      newPensionBalance: 0,
      inflationRate: 2.0
    },
    r01: [
      { id: 'np', name: '完全退休參加國保', cls: 'st-np', dot: 'dot-np', type: 'NP', startAge: 55, endAge: 65, salary: 19761, rate: 10.0, selfShare: 60, legal: '✅ 合法（無勞保自動納保）', legalOk: true },
      { id: 'pt', name: '部分工時兼職（勞保）', cls: 'st-pt', dot: 'dot-pt', type: 'LI_EMP', startAge: 55, endAge: 65, salary: 28590, rate: 12.5, selfShare: 20, legal: '✅ 合法（須有實際兼職受僱事實）', legalOk: true },
      { id: 'ft', name: '全職低薪工作（勞保）', cls: 'st-ft', dot: 'dot-ft', type: 'LI_EMP', startAge: 55, endAge: 65, salary: 34800, rate: 12.5, selfShare: 20, legal: '✅ 合法（須有實際全職受僱事實）', legalOk: true },
      { id: 'un', name: '職業工會（自營/無一定雇主）', cls: 'st-un', dot: 'dot-un', type: 'LI_UNION', startAge: 55, endAge: 65, salary: 45800, rate: 11.5, selfShare: 60, legal: '⚠️ 限實際自營/接案者（嚴禁無工作掛名）', legalOk: true },
      { id: 'bz', name: '自行創業／負責人投保', cls: 'st-bz', dot: 'dot-bz', type: 'LI_BIZ', startAge: 55, endAge: 65, salary: 45800, rate: 11.5, selfShare: 100, legal: '✅ 合法（須實際設立商號/公司營運）', legalOk: true }
    ],
    r02: {
      claimAge: 65,
      npYearsBeforeClaim: 10,
      selectedStrategyId: 'np'
    },
    r03: {
      eventAge: 58,
      status: 'LI', // 'LI' | 'NP' | 'NONE'
      accidentType: 'ORD', // 'ORD' | 'OCC'
      grade: 1,
      monthlyCareCost: 45000,
      hospDays: 14
    },
    r04: {
      deathAge: 72,
      scenario: '4', // '1'..'6'
      strategyId: 'np',
      claimAge: 65,
      eligibleChildren: 0 // 假設身故時兩名子女已滿 25 歲或非在學可調整
    },
    r05: {
      eventType: 'critical', // 'critical' | 'disability' | 'incapacity' | 'death'
      insuredStatus: 'LI',   // 'LI' | 'NP' | 'NONE'
      checks: {}
    },
    r06: {
      scenario: 'longlife', // 'longlife' | 'early_death' | 'disability'
      longLifeAge: 90,
      earlyDeathAge: 68,
      disabilityAge: 58,
      claimAge: 65
    },
    r07: {
      settleAmount: 4000000,
      settleDate: '2027-01-15',
      claimAge: 60,
      empContribOn: true,
      selfContribOn: true,
      officialFundRate: 5.5,
      year1NegTest: false,
      twoYrDepositRate: 1.7,
      selfInvestRate: 7.0
    }
  };

  let state = loadState();

  function deepClone(o) { return JSON.parse(JSON.stringify(o)); }

  function loadState() {
    try {
      const raw = JSON.parse(localStorage.getItem(S2_KEY) || 'null');
      if (!raw) return deepClone(DEFAULT_STATE);
      const merged = deepClone(DEFAULT_STATE);
      Object.assign(merged, raw);
      merged.profile = Object.assign({}, DEFAULT_STATE.profile, raw.profile || {});
      merged.r02 = Object.assign({}, DEFAULT_STATE.r02, raw.r02 || {});
      merged.r03 = Object.assign({}, DEFAULT_STATE.r03, raw.r03 || {});
      merged.r04 = Object.assign({}, DEFAULT_STATE.r04, raw.r04 || {});
      merged.r05 = Object.assign({}, DEFAULT_STATE.r05, raw.r05 || {});
      merged.r06 = Object.assign({}, DEFAULT_STATE.r06, raw.r06 || {});
      merged.r07 = Object.assign({}, DEFAULT_STATE.r07, raw.r07 || {});
      if (Array.isArray(raw.r01) && raw.r01.length === 5) merged.r01 = raw.r01;
      return merged;
    } catch (e) {
      return deepClone(DEFAULT_STATE);
    }
  }

  function saveState() {
    try { localStorage.setItem(S2_KEY, JSON.stringify(state)); } catch (e) {}
  }

  function fmtMoney(n) {
    if (n === null || n === undefined || Number.isNaN(n)) return '待確認';
    if (state.unit === 'wan') {
      return (n / 10000).toFixed(2).replace(/\.00$/, '') + ' 萬';
    }
    return Math.round(n).toLocaleString('zh-TW') + ' 元';
  }

  function fmtExact(n) {
    if (n === null || n === undefined || Number.isNaN(n)) return '待確認';
    return Math.round(n).toLocaleString('zh-TW') + ' 元';
  }

  function vBadge(status) {
    if (status === '已確認' || status === '已核實') return '<span class="v-badge v-ok">已確認</span>';
    if (status === '情境假設') return '<span class="v-badge v-hyp">情境假設</span>';
    return '<span class="v-badge v-tbd">待確認</span>';
  }

  function calcStrategyMetrics(st) {
    const p = state.profile;
    const yrs = Math.max(0, st.endAge - st.startAge);
    const monthlyPrem = Math.round(st.salary * (st.rate / 100) * (st.selfShare / 100));
    const annualPrem = monthlyPrem * 12;
    const totalPrem = annualPrem * yrs;
    const addLaborY = st.type === 'NP' ? 0 : yrs;
    const addNpY = st.type === 'NP' ? yrs : 0;
    const totalLaborY = p.laborYearsAtLeave + addLaborY;

    // 依勞保年資計算月領老年年金增量（假設 65 歲領取，採 max(avg60) 基準；若低薪工作拉低 avg60 的影響另外提示）
    const baseAnnuity65 = Stage2Policy.calcLaborOldAnnuity(p.avg60, p.laborYearsAtLeave, 65).monthly;
    let newAnnuity65 = baseAnnuity65;
    let addedMonthly = 0;
    if (st.type === 'NP') {
      const npRes = Stage2Policy.calcNpOldAnnuity(addNpY, true); // 領過勞保老年年金者採 B 式
      addedMonthly = npRes.monthly;
      newAnnuity65 = baseAnnuity65 + addedMonthly;
    } else {
      // 勞保最高 60 個月已經滿 45,800 者，低薪投保不影響最高 60 個月平均，但可增加年資
      const effAvg60 = Math.max(p.avg60, st.salary);
      newAnnuity65 = Stage2Policy.calcLaborOldAnnuity(effAvg60, totalLaborY, 65).monthly;
      addedMonthly = Math.max(0, newAnnuity65 - baseAnnuity65);
    }
    const paybackYears = addedMonthly > 0 ? +(totalPrem / (addedMonthly * 12)).toFixed(1) : null;
    return {
      yrs, monthlyPrem, annualPrem, totalPrem,
      addLaborY, addNpY, totalLaborY,
      baseAnnuity65, newAnnuity65, addedMonthly, paybackYears
    };
  }

  function renderPolicyBox(modId) {
    const rules = Stage2Policy.getRulesByModule(modId);
    if (!rules.length) return '';
    return `
      <details class="s2-policy-details">
        <summary>📜 查看本頁政策依據、公式與驗證狀態（共 ${rules.length} 條）</summary>
        <div style="margin-top:10px;display:flex;flex-direction:column;gap:8px;">
          ${rules.map(r => `
            <div style="background:rgba(15,23,42,0.7);border:1px solid rgba(255,255,255,0.08);border-radius:10px;padding:10px 12px;font-size:12px;">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
                <b style="color:#fde68a;">[${r.rule_id}] ${r.政策名稱}</b>
                ${vBadge(r.驗證狀態)}
              </div>
              <div style="color:#a7f3d0;margin-top:4px;"><b>法規依據：</b>${r.法規依據 || '—'}</div>
              <div style="color:#cbd5e1;margin-top:3px;"><b>適用資格：</b>${r.適用條件}</div>
              <div style="color:#fde68a;margin-top:3px;"><b>可否併領：</b>${r.可否併領 || r.互斥給付規則}</div>
              <div style="color:#7dd3fc;margin-top:3px;font-family:Consolas,monospace;"><b>公式：</b>${r.公式}</div>
              <div style="color:#fda4af;margin-top:3px;"><b>互斥／例外：</b>${r.互斥給付規則}；${r.例外條件}</div>
              <div style="color:#94a3b8;margin-top:3px;">官方來源：${r.官方來源}｜生效：${r.生效日期}｜最後更新：${r.更新日期}</div>
            </div>
          `).join('')}
        </div>
      </details>
    `;
  }

  function renderSharedProfile() {
    const p = state.profile;
    return `
      <div class="card">
        <h2>
          <span>👤 共用個人基本參數（v1.1・R01–R06 即時連動）</span>
          <button class="btn btn-ghost btn-sm" onclick="Stage2App.resetProfile()">↺ 恢復預設值</button>
        </h2>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px;font-size:11.5px;">
          <span class="badge gold">2028 年滿 55 歲</span>
          <span class="badge">2033 年滿 60 歲</span>
          <span class="badge green">2038 年滿 65 歲</span>
          <span class="badge">勞保年資已逾 30 年（可自訂）</span>
        </div>
        <div class="s2-profile-grid">
          <div class="fld">
            <label>出生日期</label>
            <input type="text" value="${p.birthDate}" onchange="Stage2App.setProf('birthDate', this.value)" style="width:100%;padding:7px 9px;border-radius:9px;border:1px solid rgba(255,255,255,0.14);background:#09101f;color:#fef08a;font-weight:800;">
          </div>
          <div class="fld">
            <label>公司入職日期</label>
            <input type="text" value="${p.hireDate}" onchange="Stage2App.setProf('hireDate', this.value)" style="width:100%;padding:7px 9px;border-radius:9px;border:1px solid rgba(255,255,255,0.14);background:#09101f;color:#fef08a;font-weight:800;">
          </div>
          <div class="fld">
            <label>參考本薪（元）</label>
            <input type="number" value="${p.baseSalary}" step="1000" onchange="Stage2App.setProf('baseSalary', +this.value)">
          </div>
          <div class="fld">
            <label>離職年齡（歲）</label>
            <input type="number" value="${p.leaveAge}" min="50" max="65" onchange="Stage2App.setProf('leaveAge', +this.value)">
          </div>
          <div class="fld">
            <label>離職時勞保年資（年）</label>
            <input type="number" value="${p.laborYearsAtLeave}" min="1" max="45" onchange="Stage2App.setProf('laborYearsAtLeave', +this.value)">
          </div>
          <div class="fld">
            <label>最高60個月平均薪資</label>
            <input type="number" value="${p.avg60}" step="500" max="45800" onchange="Stage2App.setProf('avg60', +this.value)">
          </div>
          <div class="fld">
            <label>退保前36個月平均薪資</label>
            <input type="number" value="${p.avg36}" step="500" max="45800" onchange="Stage2App.setProf('avg36', +this.value)">
          </div>
          <div class="fld">
            <label>子女數（名）</label>
            <input type="number" value="${p.childrenCount}" min="0" max="10" onchange="Stage2App.setProf('childrenCount', +this.value)">
          </div>
          <div class="fld">
            <label>勞退新制專戶剩餘金額（元）</label>
            <input type="number" value="${p.newPensionBalance || 0}" step="50000" min="0" onchange="Stage2App.setProf('newPensionBalance', +this.value)">
          </div>
          <div class="fld">
            <label>預估年通膨率（%）</label>
            <input type="number" value="${p.inflationRate !== undefined ? p.inflationRate : 2.0}" step="0.2" min="0" max="10" onchange="Stage2App.setProf('inflationRate', +this.value)">
          </div>
        </div>
      </div>
    `;
  }

  function renderR01() {
    const rows = state.r01.map(st => ({ st, m: calcStrategyMetrics(st) }));
    return `
      <div class="card">
        <h2><span>🛡️ R01｜退休後投保策略比較（5 種合法資格路徑）</span>${vBadge('已核實')}</h2>
        <div class="s2-warn">
          ⚖️ <b>合法加保紅線：</b>「職業工會」僅限實際從事無一定雇主或自營作業者；<b>無實際工作而掛名職業工會屬違法掛保</b>，經查獲將取消年資且保費不退還，本系統不將掛名列為合法方案。
        </div>

        <div class="s2-table-wrap">
          <table class="s2-table">
            <thead>
              <tr>
                <th>比較指標</th>
                ${rows.map(r => `<th class="${r.st.cls}"><span class="tag-dot ${r.st.dot}"></span>${r.st.name}</th>`).join('')}
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>合法加保資格</td>
                ${rows.map(r => `<td style="white-space:normal;min-width:165px;text-align:left;font-size:11.5px;">${r.st.legal}</td>`).join('')}
              </tr>
              <tr>
                <td>起訖年齡（歲）</td>
                ${rows.map((r, i) => `<td><input type="number" value="${r.st.startAge}" min="50" max="64" style="width:52px;padding:3px;background:#09101f;color:#fef08a;border:1px solid #334155;border-radius:6px;" onchange="Stage2App.setR01(${i},'startAge',+this.value)"> ~ <input type="number" value="${r.st.endAge}" min="55" max="70" style="width:52px;padding:3px;background:#09101f;color:#fef08a;border:1px solid #334155;border-radius:6px;" onchange="Stage2App.setR01(${i},'endAge',+this.value)"></td>`).join('')}
              </tr>
              <tr>
                <td>月投保薪資（元）</td>
                ${rows.map((r, i) => `<td><input type="number" value="${r.st.salary}" step="500" style="width:88px;padding:4px;background:#09101f;color:#fef08a;border:1px solid #334155;border-radius:6px;text-align:right;" onchange="Stage2App.setR01(${i},'salary',+this.value)"></td>`).join('')}
              </tr>
              <tr>
                <td>費率(%) ／ 自負(%)</td>
                ${rows.map((r, i) => `<td><input type="number" value="${r.st.rate}" step="0.5" style="width:52px;padding:3px;background:#09101f;color:#cbd5e1;border:1px solid #334155;border-radius:6px;" onchange="Stage2App.setR01(${i},'rate',+this.value)">% / <input type="number" value="${r.st.selfShare}" step="5" style="width:48px;padding:3px;background:#09101f;color:#cbd5e1;border:1px solid #334155;border-radius:6px;" onchange="Stage2App.setR01(${i},'selfShare',+this.value)">%</td>`).join('')}
              </tr>
              <tr><td>每月保費</td>${rows.map(r => `<td style="color:#fda4af;font-weight:800;">${fmtMoney(r.m.monthlyPrem)}</td>`).join('')}</tr>
              <tr><td>年度保費</td>${rows.map(r => `<td>${fmtMoney(r.m.annualPrem)}</td>`).join('')}</tr>
              <tr><td>累計保費（${rows[0].m.yrs}年）</td>${rows.map(r => `<td style="color:#fb7185;font-weight:800;">${fmtMoney(r.m.totalPrem)}</td>`).join('')}</tr>
              <tr><td>新增勞保／國保年資</td>${rows.map(r => `<td>勞+${r.m.addLaborY}年 / 國+${r.m.addNpY}年</td>`).join('')}</tr>
              <tr><td>65歲每月新增年金</td>${rows.map(r => `<td style="color:#6ee7b7;font-weight:900;">+${fmtMoney(r.m.addedMonthly)}/月</td>`).join('')}</tr>
              <tr><td>65歲合計月領年金</td>${rows.map(r => `<td style="color:#fde68a;font-weight:900;">${fmtMoney(r.m.newAnnuity65)}/月</td>`).join('')}</tr>
              <tr><td>新增年金回本年數</td>${rows.map(r => `<td>${r.m.paybackYears !== null ? r.m.paybackYears + ' 年' : '—'}</td>`).join('')}</tr>
              <tr>
                <td>保障差異（傷病/失能/死亡）</td>
                ${rows.map(r => `<td style="white-space:normal;text-align:left;font-size:11.5px;color:#cbd5e1;">${r.st.type === 'NP' ? '無傷病給付；身障年金/喪葬9.88萬' : (r.st.type === 'LI_EMP' ? '含普通/職災傷病、失能、遺屬+就保' : '含傷病、失能、遺屬（無就保失業）')}</td>`).join('')}
              </tr>
            </tbody>
          </table>
        </div>

        <div style="margin-top:14px;">
          <div style="font-size:13px;font-weight:800;color:#7dd3fc;margin-bottom:6px;">📅 兩階段路線比較：55～60 歲（2028–2033） vs 60～65 歲（2033–2038）</div>
          <div class="s2-table-wrap">
            <table class="s2-table">
              <thead>
                <tr><th>階段</th><th>方案 A：60 歲提前領勞保(-20%)</th><th>方案 B：65 歲領全額勞保（中間續保國保/勞保）</th></tr>
              </thead>
              <tbody>
                <tr>
                  <td>第一階段：55～60 歲<br>(2028～2033)</td>
                  <td style="white-space:normal;text-align:left;">尚未達 60 歲，無法請領勞保老年年金；可參加國保（年費約 14,232 元）或合法受僱加保勞保。</td>
                  <td style="white-space:normal;text-align:left;">同左，累積 5 年國保或勞保年資；若為國保，累計保費約 71,160 元，同時保有 55–59 歲國保/勞保失能與死亡保障。</td>
                </tr>
                <tr>
                  <td>第二階段：60～65 歲<br>(2033～2038)</td>
                  <td style="white-space:normal;text-align:left;color:#fda4af;"><b>60 歲起領勞保年金並退保！</b>此 5 年<b>不可再參加國保或勞保普通事故</b>，免繳保費，但亦無勞/國保失能或加保死亡給付。</td>
                  <td style="white-space:normal;text-align:left;color:#6ee7b7;">繼續累積後 5 年國保（共 10 年）或勞保年資（共 45 年），65 歲起領全額勞保年金＋國保雙年金，且保有完整失能/死亡保障。</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        ${renderPolicyBox('R01')}
      </div>
    `;
  }

  function renderR02() {
    const p = state.profile;
    const r2 = state.r02;
    const st = state.r01.find(x => x.id === r2.selectedStrategyId) || state.r01[0];
    const m = calcStrategyMetrics(st);
    const lump = Stage2Policy.calcLaborOldLump(p.avg36, m.totalLaborY);

    const ages = [60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70];
    const ageRows = ages.map(a => {
      const li = Stage2Policy.calcLaborOldAnnuity(p.avg60, m.totalLaborY, a);
      // 國保僅能於 65 歲起領；且若在 60 歲就先領勞保老年年金，國保年資只能累到 60 歲為止
      const effNpYears = st.type === 'NP' ? Math.max(0, Math.min(a, 65) - st.startAge) : r2.npYearsBeforeClaim;
      const np = a >= 65 ? Stage2Policy.calcNpOldAnnuity(effNpYears, true) : { monthly: 0, mode: '65歲起領' };
      const dual = li.monthly + np.monthly;
      const breakEvenAge = dual > 0 ? +(a + lump.amount / (dual * 12)).toFixed(1) : null;
      return { age: a, li, np, dual, effNpYears, breakEvenAge };
    });

    // SVG 累計給付曲線（比較：一次領固定線 vs 60歲提前 vs 65歲全額 vs 70歲展延）
    const c60 = ageRows.find(x => x.age === 60);
    const c65 = ageRows.find(x => x.age === 65);
    const c70 = ageRows.find(x => x.age === 70);
    const ptsAges = [60, 65, 70, 75, 80, 85, 90, 95];
    const cumVal = (row, atAge) => {
      if (atAge < row.age) return 0;
      return (atAge - row.age) * 12 * row.li.monthly + (atAge >= 65 ? (atAge - 65) * 12 * row.np.monthly : 0);
    };
    const maxV = Math.max(lump.amount, ...ptsAges.map(a => Math.max(cumVal(c60, a), cumVal(c65, a), cumVal(c70, a))), 1000000);
    const W = 680, H = 220, padL = 55, padR = 20, padT = 18, padB = 28;
    const xPos = a => padL + ((a - 60) / 35) * (W - padL - padR);
    const yPos = v => (H - padB) - (v / maxV) * (H - padT - padB);
    const mkPath = (fn, color) => {
      const d = ptsAges.map((a, i) => `${i === 0 ? 'M' : 'L'}${xPos(a).toFixed(1)},${yPos(fn(a)).toFixed(1)}`).join(' ');
      return `<path d="${d}" fill="none" stroke="${color}" stroke-width="2.5"/>`;
    };

    return `
      <div class="card">
        <h2><span>📈 R02｜勞保及國保老年給付（雙薪資基準分開試算）</span>${vBadge('已核實')}</h2>
        <div class="s2-grid-2" style="margin-bottom:12px;">
          <div class="fld">
            <label>搭配 R01 退休後投保方案</label>
            <select onchange="Stage2App.setR02('selectedStrategyId', this.value)">
              ${state.r01.map(s => `<option value="${s.id}" ${s.id === r2.selectedStrategyId ? 'selected' : ''}>${s.name}</option>`).join('')}
            </select>
          </div>
          <div class="fld">
            <label><span>試算請領年齡</span><span class="val-tag">${r2.claimAge} 歲</span></label>
            <input type="range" min="60" max="70" step="1" value="${r2.claimAge}" oninput="Stage2App.setR02('claimAge', +this.value)">
          </div>
        </div>

        <div class="s2-grid-3" style="margin-bottom:14px;">
          <div class="s2-kpi">
            <div class="l">一次請領老年給付（退保前36個月 ${fmtExact(p.avg36)}）</div>
            <div class="v">${fmtMoney(lump.amount)}</div>
            <div class="s">${m.totalLaborY} 年資 → ${lump.units} 個基數</div>
          </div>
          <div class="s2-kpi">
            <div class="l">勞保老年年金（最高60個月 ${fmtExact(p.avg60)}・${r2.claimAge}歲領）</div>
            <div class="v" style="color:#6ee7b7;">${fmtMoney(Stage2Policy.calcLaborOldAnnuity(p.avg60, m.totalLaborY, r2.claimAge).monthly)} / 月</div>
            <div class="s">調整比例 ${Stage2Policy.calcLaborOldAnnuity(p.avg60, m.totalLaborY, r2.claimAge).adjRate}%</div>
          </div>
          <div class="s2-kpi">
            <div class="l">65歲後雙年金合計（勞保＋國保 B 式）</div>
            <div class="v" style="color:#7dd3fc;">${fmtMoney(ageRows.find(x => x.age === r2.claimAge).dual)} / 月</div>
            <div class="s">已領勞保老年給付者，國保固定採 B 式</div>
          </div>
        </div>

        <div class="s2-ok-box">
          🧭 <b>國保納保與退保規則：</b>55 歲離職無勞保時自動納保國保；<b>一旦請領勞保老年給付（例如 60 歲提前領）即永久退出國保</b>，無法再累積國保年資，且國保老年年金僅能採 B 式（19,761 × 年資 × 1.3%）。
        </div>

        <div style="background:rgba(8,13,26,0.75);border:1px solid rgba(255,255,255,0.1);border-radius:12px;padding:12px;margin-bottom:14px;">
          <div style="font-size:12.5px;font-weight:800;color:#fde68a;margin-bottom:6px;">📊 累計領取金額曲線（60～95 歲）｜橫線：一次領 ${fmtMoney(lump.amount)}</div>
          <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
            <line x1="${padL}" y1="${yPos(lump.amount).toFixed(1)}" x2="${W - padR}" y2="${yPos(lump.amount).toFixed(1)}" stroke="#fb7185" stroke-dasharray="5,4" stroke-width="2"/>
            ${mkPath(a => cumVal(c60, a), '#38bdf8')}
            ${mkPath(a => cumVal(c65, a), '#10b981')}
            ${mkPath(a => cumVal(c70, a), '#f59e0b')}
            ${ptsAges.map(a => `<text x="${xPos(a).toFixed(1)}" y="${H - 8}" fill="#94a3b8" font-size="10" text-anchor="middle">${a}歲</text>`).join('')}
          </svg>
          <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:11.5px;margin-top:4px;">
            <span style="color:#fb7185;">--- 一次請領 (${fmtMoney(lump.amount)})</span>
            <span style="color:#38bdf8;">━ 60歲提前領 (損益平衡 ${c60.breakEvenAge || '—'}歲)</span>
            <span style="color:#10b981;">━ 65歲全額領 (損益平衡 ${c65.breakEvenAge || '—'}歲)</span>
            <span style="color:#f59e0b;">━ 70歲展延領 (損益平衡 ${c70.breakEvenAge || '—'}歲)</span>
          </div>
        </div>

        <div class="s2-table-wrap">
          <table class="s2-table">
            <thead>
              <tr><th>請領年齡</th><th>加減給比例</th><th>勞保月領</th><th>國保月領(65+)</th><th>雙年金合計/月</th><th>對比一次領損益平衡</th></tr>
            </thead>
            <tbody>
              ${ageRows.map(r => `
                <tr style="${r.age === r2.claimAge ? 'background:rgba(245,158,11,0.12);' : ''}">
                  <td>${r.age} 歲 ${r.age === 65 ? '(法定全額)' : ''}</td>
                  <td>${r.li.adjRate}%</td>
                  <td style="color:#6ee7b7;font-weight:800;">${fmtMoney(r.li.monthly)}</td>
                  <td>${fmtMoney(r.np.monthly)}</td>
                  <td style="color:#fde68a;font-weight:900;">${fmtMoney(r.dual)}</td>
                  <td>${r.breakEvenAge ? r.breakEvenAge + ' 歲回本' : '—'}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
        ${renderPolicyBox('R02')}
      </div>
    `;
  }

  function renderR03() {
    const p = state.profile;
    const r3 = state.r03;
    const dailyBase = p.avg60 / 30;
    const waitDays = Math.max(0, r3.hospDays - 3);
    const injuryBenefit = r3.status === 'LI' && r3.accidentType === 'ORD'
      ? Math.round(dailyBase * 0.5 * waitDays)
      : (r3.status === 'NP' ? 0 : null);

    const laborDisMonthly = r3.status === 'LI' && r3.grade <= 3
      ? Math.max(4000, Math.round(p.avg60 * p.laborYearsAtLeave * 0.0155))
      : null;
    const npDisMonthly = r3.status === 'NP' && r3.grade <= 2
      ? Math.max(5437, Math.round(19761 * Math.max(1, r3.eventAge - p.leaveAge) * 0.013))
      : null;

    return `
      <div class="card">
        <h2><span>🏥 R03｜傷病及失能風險（含未核實細項標註）</span>${vBadge('待確認')}</h2>
        <div class="s2-warn">
          ⚠️ <b>誠實標註原則：</b>尚未經官方逐級表核實之項目（如 1～15 級失能一次金確切日數表、職災加發細則、長照 2.0 實際核定補助額度）一律顯示<b>「待確認」</b>，絕不以 0 元代替未知金額，待後續由 ChatGPT 提供核實規則後補入。
        </div>

        <div class="s2-grid-3" style="margin-bottom:12px;">
          <div class="fld">
            <label><span>事故發生年齡</span><span class="val-tag">${r3.eventAge} 歲</span></label>
            <input type="range" min="55" max="85" value="${r3.eventAge}" oninput="Stage2App.setR03('eventAge', +this.value)">
          </div>
          <div class="fld">
            <label>事故時投保身分</label>
            <select onchange="Stage2App.setR03('status', this.value)">
              <option value="LI" ${r3.status === 'LI' ? 'selected' : ''}>勞保在保期間</option>
              <option value="NP" ${r3.status === 'NP' ? 'selected' : ''}>國保在保期間</option>
              <option value="NONE" ${r3.status === 'NONE' ? 'selected' : ''}>無加保空窗期</option>
            </select>
          </div>
          <div class="fld">
            <label>事故性質</label>
            <select onchange="Stage2App.setR03('accidentType', this.value)">
              <option value="ORD" ${r3.accidentType === 'ORD' ? 'selected' : ''}>普通傷病／普通事故</option>
              <option value="OCC" ${r3.accidentType === 'OCC' ? 'selected' : ''}>職業災害（須有受僱/工作事實）</option>
            </select>
          </div>
          <div class="fld">
            <label>假設住院天數（天）</label>
            <input type="number" min="0" max="365" value="${r3.hospDays}" onchange="Stage2App.setR03('hospDays', +this.value)">
          </div>
          <div class="fld">
            <label>失能等級（1～15 級）</label>
            <select onchange="Stage2App.setR03('grade', +this.value)">
              ${Array.from({ length: 15 }, (_, i) => i + 1).map(g => `<option value="${g}" ${g === r3.grade ? 'selected' : ''}>第 ${g} 級失能 ${g <= 3 ? '(較重度)' : ''}</option>`).join('')}
            </select>
          </div>
          <div class="fld">
            <label>預估每月照護費用（元）</label>
            <input type="number" step="5000" min="0" value="${r3.monthlyCareCost}" onchange="Stage2App.setR03('monthlyCareCost', +this.value)">
          </div>
        </div>

        <div class="s2-table-wrap">
          <table class="s2-table">
            <thead>
              <tr><th>風險給付／負擔項目</th><th>狀態</th><th>試算金額／說明</th></tr>
            </thead>
            <tbody>
              <tr>
                <td>傷病給付（住院第4日起）</td>
                <td>${r3.status === 'LI' && r3.accidentType === 'ORD' ? vBadge('已核實') : (r3.status === 'NP' ? vBadge('已核實') : vBadge('待確認'))}</td>
                <td>${r3.status === 'NP' ? '國保無傷病給付（0 元）' : (r3.status === 'NONE' ? '無加保無給付' : (injuryBenefit !== null ? fmtMoney(injuryBenefit) + '（計 ' + waitDays + ' 日）' : '待確認（職災比例依官方核實後填入）'))}</td>
              </tr>
              <tr>
                <td>失能一次金（第 ${r3.grade} 級）</td>
                <td>${vBadge('待確認')}</td>
                <td style="color:#fda4af;font-weight:800;">待確認（須依 1～15 級官方日數對照表與職災加給規則核實）</td>
              </tr>
              <tr>
                <td>勞保失能年金（終身無工作能力）</td>
                <td>${r3.status === 'LI' && r3.grade <= 3 ? vBadge('情境假設') : vBadge('待確認')}</td>
                <td>${laborDisMonthly !== null ? fmtMoney(laborDisMonthly) + ' / 月（含年資銜接細節待確認）' : (r3.status === 'LI' ? '第 4～15 級通常請領一次金，不符年金資格' : '非勞保在保（年資銜接依待確認規則）')}</td>
              </tr>
              <tr>
                <td>國保身心障礙年金（重度以上無工作能力）</td>
                <td>${r3.status === 'NP' ? vBadge('情境假設') : vBadge('已核實')}</td>
                <td>${npDisMonthly !== null ? fmtMoney(npDisMonthly) + ' / 月（基本保障 5,437 元）' : '須國保在保且符合重度以上身障基準'}</td>
              </tr>
              <tr>
                <td>健保重大傷病、長照 2.0 與身障福利補助</td>
                <td>${vBadge('待確認')}</td>
                <td style="color:#fda4af;">待確認（長照 CMS 2～8 級補助依實際核定額度計入）</td>
              </tr>
              <tr>
                <td>家庭每月照護總費用（扣除待確認補助前）</td>
                <td>${vBadge('情境假設')}</td>
                <td style="color:#fde68a;font-weight:900;">${fmtMoney(r3.monthlyCareCost)} / 月（政府補助額度標註「待確認」）</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div style="margin-top:14px;">
          <div style="font-size:13px;font-weight:800;color:#fde68a;margin-bottom:6px;">⏱️ 三大年齡區間失能情境比較（55～59 歲 vs 60～64 歲 vs 65 歲以上）</div>
          <div class="s2-table-wrap">
            <table class="s2-table">
              <thead>
                <tr><th>比較項目</th><th>55～59 歲失能（未領老年）</th><th>60～64 歲失能（未領 vs 已提前領）</th><th>65 歲以上失能（通常已領老年）</th></tr>
              </thead>
              <tbody>
                <tr>
                  <td>老年與失能擇領限制</td>
                  <td style="white-space:normal;text-align:left;">尚未領老年給付，可依法請領失能給付（一次金或年金）。</td>
                  <td style="white-space:normal;text-align:left;"><b>關鍵分水嶺：</b>若尚未領老年給付，可請領失能；<b>若已在 60 歲提前領勞保老年年金，即不得再請領失能給付！</b></td>
                  <td style="white-space:normal;text-align:left;color:#fda4af;">已領取老年給付退保後發生失能，<b>不可再請領勞保失能或國保身障年金</b>，僅續領原老年年金。</td>
                </tr>
                <tr>
                  <td>勞保失能 / 國保身障</td>
                  <td style="white-space:normal;text-align:left;">勞保失能年金約 ${fmtMoney(Math.max(4000, Math.round(p.avg60 * p.laborYearsAtLeave * 0.0155)))}/月（若仍加保）；國保身障年金至少 5,437 元/月。一次金日數「待確認」。</td>
                  <td style="white-space:normal;text-align:left;">未領老年且仍加保者同左；若已 60 歲領老年年金者，只剩原 80% 減額老年年金（約 ${fmtMoney(Stage2Policy.calcLaborOldAnnuity(p.avg60, p.laborYearsAtLeave, 60).monthly)}/月）。</td>
                  <td style="white-space:normal;text-align:left;">無新增失能/身障給付，以原領雙年金支應。</td>
                </tr>
                <tr>
                  <td>長照支出與現金流缺口</td>
                  <td style="white-space:normal;text-align:left;">照護 ${fmtMoney(r3.monthlyCareCost)}/月 − 可確認年金 − 長照補助（待確認）</td>
                  <td style="white-space:normal;text-align:left;">照護 ${fmtMoney(r3.monthlyCareCost)}/月 − 年金 − 長照補助（待確認）</td>
                  <td style="white-space:normal;text-align:left;">照護 ${fmtMoney(r3.monthlyCareCost)}/月 − 雙年金(${fmtMoney(Stage2Policy.calcLaborOldAnnuity(p.avg60, p.laborYearsAtLeave, 65).monthly + Stage2Policy.calcNpOldAnnuity(10, true).monthly)}/月) − 長照（待確認）</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
        ${renderPolicyBox('R03')}
      </div>
    `;
  }

  function calcR04Summary() {
    const p = state.profile;
    const r4 = state.r04;
    const st = state.r01.find(x => x.id === r4.strategyId) || state.r01[0];
    const m = calcStrategyMetrics(st);
    const lump = Stage2Policy.calcLaborOldLump(p.avg36, m.totalLaborY);
    const liAnnuity = Stage2Policy.calcLaborOldAnnuity(p.avg60, m.totalLaborY, r4.claimAge);
    const npYears = st.type === 'NP' ? Math.max(0, Math.min(r4.deathAge, 65) - st.startAge) : 0;
    const npAnnuity = Stage2Policy.calcNpOldAnnuity(npYears, true);

    const paidMonthsLI = Math.max(0, r4.deathAge - r4.claimAge) * 12;
    const paidMonthsNP = Math.max(0, r4.deathAge - 65) * 12;
    const lifetimeAnnuityLI = (r4.scenario === '4') ? paidMonthsLI * liAnnuity.monthly : 0;
    const lifetimeAnnuityNP = (r4.scenario === '6') ? paidMonthsNP * npAnnuity.monthly : 0;
    const lifetimeLump = (r4.scenario === '5') ? lump.amount : 0;

    // 遺屬年金加計（2名符合資格子女：1人50%, +25% = +1人）
    const survCount = Math.max(0, r4.eligibleChildren);
    const addFactor = survCount >= 2 ? 1.25 : (survCount === 1 ? 1.0 : 0);
    const liSurvMonthly = survCount > 0 ? Math.max(3000, Math.round(liAnnuity.monthly * 0.5 * addFactor)) : 0;
    const npSurvMonthly = survCount > 0 ? Math.max(4049, Math.round(npAnnuity.monthly * 0.5)) : 0;

    let funeral = 0, oldDiff = 0, npDeath = 0, survNote = '', familyTotal = 0, statusBadge = '已核實';
    if (r4.scenario === '1') { // 勞保投保期間死亡
      funeral = Math.round(p.avg60 * 5);
      const optionA = funeral + lump.amount; // 一次領遺屬津貼/老年概念
      const optionB = funeral + liSurvMonthly * 60; // 僅示範 5 年累計
      familyTotal = Math.max(optionA, optionB);
      survNote = survCount > 0 ? `可擇優：喪葬5個月 + 遺屬年金(${fmtExact(liSurvMonthly)}/月) 或 一次給付` : '無符合遺屬年金子女時，請領喪葬5個月＋一次遺屬津貼(符合順位)';
    } else if (r4.scenario === '2') { // 勞保退保後未請領死亡
      statusBadge = '情境假設';
      oldDiff = lump.amount;
      survNote = '依勞保條例§63-1：符合年資條件者，遺屬得擇領一次老年給付差額或遺屬年金（無5個月喪葬津貼，細節待確認）';
      familyTotal = oldDiff;
    } else if (r4.scenario === '3') { // 國保投保期間死亡
      npDeath = 19761 * 5; // 98,805
      survNote = survCount > 0 ? `國保喪葬 98,805 元 + 國保遺屬年金 (${fmtExact(Math.max(4049, Math.round(19761 * Math.max(1, npYears) * 0.013)))}/月)` : '國保喪葬給付 98,805 元（無符合資格遺屬年金時）';
      familyTotal = npDeath;
    } else if (r4.scenario === '4') { // 已領勞保老年年金後死亡
      oldDiff = Math.max(0, lump.amount - lifetimeAnnuityLI);
      survNote = survCount > 0 ? `遺屬年金(${fmtExact(liSurvMonthly)}/月) 與 老年差額金(${fmtExact(oldDiff)}) 擇一請領（不得重複）` : `無符合遺屬年金對象 → 領取老年差額金 ${fmtExact(oldDiff)}`;
      familyTotal = lifetimeAnnuityLI + oldDiff;
    } else if (r4.scenario === '5') { // 已領取一次老年給付後死亡
      statusBadge = '已核實';
      survNote = '已一次領取老年給付並退保，日後死亡無新增勞/國保死亡給付（除非另有有效在保）';
      familyTotal = lifetimeLump;
    } else { // 6 已領國保年金後死亡
      survNote = survCount > 0 ? `國保遺屬年金 ${fmtExact(npSurvMonthly)}/月（無國保喪葬給付）` : '無符合遺屬年金對象，領至身故當月止';
      familyTotal = lifetimeAnnuityNP;
    }

    const newPen = Math.max(0, p.newPensionBalance || 0);
    const netAfterPrem = familyTotal + newPen - m.totalPrem;
    return {
      m, lump, liAnnuity, npAnnuity, newPen,
      lifetimeAnnuity: lifetimeAnnuityLI + lifetimeAnnuityNP,
      lifetimeLump, funeral, oldDiff, npDeath, liSurvMonthly, npSurvMonthly,
      familyTotal: familyTotal + newPen, netAfterPrem, survNote, statusBadge
    };
  }

  function renderR04() {
    const r4 = state.r04;
    const res = calcR04Summary();
    const scenarios = [
      ['1', '1. 勞保投保期間死亡'],
      ['2', '2. 勞保退保後、未請領老年給付死亡'],
      ['3', '3. 國保投保期間死亡'],
      ['4', '4. 已開始領取勞保老年年金後死亡'],
      ['5', '5. 已領取一次老年給付後死亡'],
      ['6', '6. 已領取國保年金後死亡']
    ];
    return `
      <div class="card">
        <h2><span>🕊️ R04｜死亡及遺屬保障（6 大情境・互斥不重複加總）</span>${vBadge(res.statusBadge)}</h2>
        <div class="s2-grid-3" style="margin-bottom:12px;">
          <div class="fld">
            <label><span>假設死亡年齡</span><span class="val-tag">${r4.deathAge} 歲</span></label>
            <input type="range" min="55" max="100" value="${r4.deathAge}" oninput="Stage2App.setR04('deathAge', +this.value)">
          </div>
          <div class="fld">
            <label>符合遺屬年金資格子女人數</label>
            <select onchange="Stage2App.setR04('eligibleChildren', +this.value)">
              <option value="0" ${r4.eligibleChildren === 0 ? 'selected' : ''}>0 名（兩名子女皆已成年且非在學）</option>
              <option value="1" ${r4.eligibleChildren === 1 ? 'selected' : ''}>1 名符合（未成年或25歲以下在學）</option>
              <option value="2" ${r4.eligibleChildren === 2 ? 'selected' : ''}>2 名符合（加發 25%）</option>
            </select>
          </div>
          <div class="fld">
            <label>死亡情境切換</label>
            <select onchange="Stage2App.setR04('scenario', this.value)">
              ${scenarios.map(([v, t]) => `<option value="${v}" ${r4.scenario === v ? 'selected' : ''}>${t}</option>`).join('')}
            </select>
          </div>
        </div>

        <div class="s2-ok-box">
          ⚖️ <b>互斥說明：</b>${res.survNote}（法定遺屬順位：1.配偶及子女 → 2.父母 → 3.祖父母 → 4.孫子女 → 5.兄弟姊妹）
        </div>

        <div class="s2-table-wrap">
          <table class="s2-table">
            <thead><tr><th>給付項目</th><th>金額 / 狀態</th></tr></thead>
            <tbody>
              <tr><td>本人生前累計領取年金</td><td>${fmtMoney(res.lifetimeAnnuity)}</td></tr>
              <tr><td>生前一次領老年給付</td><td>${fmtMoney(res.lifetimeLump)}</td></tr>
              <tr><td>老年給付差額金（一次領 - 已領年金）</td><td>${fmtMoney(res.oldDiff)}</td></tr>
              <tr><td>遺屬年金（月領参考・與差額金擇一）</td><td>${r4.eligibleChildren > 0 ? fmtMoney(res.liSurvMonthly) + ' / 月' : '0 元（子女不符未成年/在學條件）'}</td></tr>
              <tr><td>勞保喪葬津貼（5個月）</td><td>${fmtMoney(res.funeral)}</td></tr>
              <tr><td>國保死亡相關給付（喪葬 98,805）</td><td>${fmtMoney(res.npDeath)}</td></tr>
              <tr><td>勞退新制個人專戶剩餘金額（✅ 可完全併領）</td><td style="color:#7dd3fc;">${fmtMoney(res.newPen)}</td></tr>
              <tr><td style="color:#fde68a;">家庭累計總給付（依法互斥不重複加總＋勞退專戶）</td><td style="color:#fde68a;font-weight:900;">${fmtMoney(res.familyTotal)}</td></tr>
              <tr><td style="color:#6ee7b7;">扣除退休後累計保費淨給付</td><td style="color:#6ee7b7;font-weight:900;">${fmtMoney(res.netAfterPrem)}</td></tr>
            </tbody>
          </table>
        </div>

        <div style="margin-top:14px;">
          <div style="font-size:13px;font-weight:800;color:#ddd6fe;margin-bottom:6px;">⚖️ 四大死亡情境權益與互斥對照矩陣（不得直接全部加總）</div>
          <div class="s2-table-wrap">
            <table class="s2-table">
              <thead>
                <tr><th>給付項目／是否可併領</th><th>1. 勞保加保期間死亡</th><th>2. 國保加保期間死亡</th><th>3. 退保後未請領死亡</th><th>4. 已領勞保年金後死亡</th></tr>
              </thead>
              <tbody>
                <tr><td>勞保喪葬津貼（5個月）</td><td style="color:#6ee7b7;">✅ ${fmtMoney(state.profile.avg60 * 5)}（可併領）</td><td>0 元</td><td>0 元（已退保）</td><td>0 元（已退保）</td></tr>
                <tr><td>勞保遺屬津貼(30個月) vs 年金</td><td style="color:#fde68a;">擇一：${fmtMoney(state.profile.avg60 * 30)} 或年金</td><td>無</td><td style="color:#fde68a;">依§63-1 擇領差額/年金</td><td style="color:#fde68a;">擇一：差額金或遺屬年金</td></tr>
                <tr><td>國保喪葬給付（98,805元）</td><td>0 元</td><td style="color:#6ee7b7;">✅ 98,805 元（可併國保年金）</td><td>0 元（非國保加保中）</td><td>0 元</td></tr>
                <tr><td>國保遺屬年金</td><td>與勞保遺屬年金互斥擇一</td><td>✅ 至少 4,049 元/月</td><td>曾有國保年資者擇一</td><td>與勞保互斥擇一</td></tr>
                <tr><td>勞退新制專戶剩餘金額</td><td style="color:#7dd3fc;">✅ 100% 領回（可併領）</td><td style="color:#7dd3fc;">✅ 100% 領回（可併領）</td><td style="color:#7dd3fc;">✅ 100% 領回（可併領）</td><td style="color:#7dd3fc;">✅ 100% 領回（可併領）</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        ${renderPolicyBox('R04')}
      </div>
    `;
  }

  const R05_DATA = {
    critical: {
      title: '🏥 重大傷病（癌症／重大器官／住院手術）',
      benefits: {
        LI: '1. 健保重大傷病卡（免門診/住院部分負擔）\n2. 勞保普通事故傷病給付（住院第4日起 50% 日投保薪資）\n3. 商業醫療險／重大傷病險',
        NP: '1. 健保重大傷病卡（免部分負擔）\n2. 國保無傷病給付\n3. 商業醫療險／重大傷病險',
        NONE: '1. 健保重大傷病卡（只要有健保皆可辦）\n2. 商業保險理賠'
      },
      order: '本人親自申請；若本人住院不便，可由親屬持委託書與身分證代辦。',
      docs: ['重大傷病證明申請書（主治醫師開立，醫院常可代辦）', '身分證正反面影本', '勞保傷病給付申請書＋住院診斷證明書（勞保在保者）', '本人存摺封面影本'],
      deadline: '健保重大傷病：確診即可申請；勞保傷病給付：請求權時效 5 年內。',
      agency: '衛生福利部中央健康保險署（或就診醫院代辦）、勞動部勞工保險局',
      url: 'https://www.nhi.gov.tw/ ｜ https://www.bli.gov.tw/',
      caution: '勞保傷病給付僅限「住院診療期間且未領全薪」，單純門診治療不給付。'
    },
    disability: {
      title: '🦽 永久失能（中風／重度失能／需長期照護）',
      benefits: {
        LI: '1. 勞保失能給付（一次金或失能年金擇一）\n2. 衛福部身心障礙證明＋長照 2.0 服務（撥打 1966）',
        NP: '1. 國保身心障礙年金（重度以上無工作能力，基本保障 5,437 元/月）\n2. 身障證明＋長照 2.0（撥打 1966）',
        NONE: '1. 身心障礙證明＋長照 2.0（1966 專線評估）\n2. 若原勞保退保1年內同一傷病致失能，請立即詢問勞保局'
      },
      order: '本人；若無法自理，由法定代理人／監護人（子女）代辦。',
      docs: ['勞保／國保失能診斷書（由合格醫院醫師開立並由醫院逕寄勞保局）', '失能給付申請書及給付收據', '戶口名簿或身分證影本', '本人存摺封面（需未凍結帳戶）'],
      deadline: '經治療症狀固定、醫師開立失能診斷書後儘速送件（請求權時效 5 年）。',
      agency: '勞工保險局（02-2396-1266）、各縣市長期照顧管理中心（撥打 1966）',
      url: 'https://www.bli.gov.tw/ ｜ https://1966.gov.tw/',
      caution: '切勿在尚未確認是否改領「老年給付」前貿然退保；先撥打 1966 啟動長照評估。'
    },
    incapacity: {
      title: '🧠 失去意思能力（昏迷／失智／無法簽名管理財產）',
      benefits: {
        LI: '1. 若已預立「意定監護契約」→ 向法院聲請意定監護生效\n2. 若無預立 → 向法院聲請「法定監護宣告」\n3. 同步申請長照 2.0（1966）與健保重大傷病',
        NP: '同左：法院監護宣告（或意定監護）後，子女才可合法動用媽媽銀行與證券帳戶支付醫療費！',
        NONE: '同左：沒有監護宣告前，銀行與證券戶依法無法由子女代領大筆資金，務必提早確認意定監護！'
      },
      order: '法定順位／聲請人：本人（預立意定監護）、配偶、四親等內親屬。',
      docs: ['向住所地法院遞交「監護宣告聲請狀」', '醫院精神科／神經內科診斷證明書（法院會另派鑑定）', '全戶戶籍謄本、親屬系統表', '財產清冊（存摺、不動產、證券明細）'],
      deadline: '發生失去意思能力事實後立即向地方法院家事庭聲請（法院審理約需 2～4 個月）。',
      agency: '臺灣士林／台北地方法院家事法庭、公證處（預立意定監護）',
      url: 'https://www.judicial.gov.tw/（司法院家事事件專區）',
      caution: '⭐ 極重要提醒：在媽媽健康清醒時先做「意定監護公證」＋讓子女知道緊急備用金位置，可避免帳號凍結期間無錢可用！'
    },
    death: {
      title: '🕊️ 身故後處理（遺屬給付＋喪葬＋繼承清單）',
      benefits: {
        LI: '1. 勞保喪葬津貼（5個月）＋ 遺屬年金／一次遺屬津貼／老年差額金（擇一）\n2. 勞退個人專戶餘額（若有新制）由遺屬領回',
        NP: '1. 國保喪葬給付（98,805 元）\n2. 國保遺屬年金（依遺屬資格請領）',
        NONE: '1. 確認是否曾有已領勞保老年年金之「差額金」可領\n2. 銀行存款、不動產與投資專戶（含小宇宙專戶）依法辦理遺產申報與繼承'
      },
      order: '法定遺屬順位：1.配偶及子女（第一順位均分） → 2.父母 → 3.祖父母 → 4.孫子女 → 5.兄弟姊妹。',
      docs: ['死亡證明書（或相驗屍體證明書）正本數份', '除戶戶籍謄本（含死亡記事）', '全體繼承人印鑑證明、身分證、存摺影本', '勞保／國保死亡給付申請書', '國稅局遺產稅申報書（死亡日起 6 個月內）'],
      deadline: '戶政死亡登記：30 日內｜國稅局遺產稅申報：6 個月內｜勞保／國保給付：5 年內。',
      agency: '戶政事務所、國稅局、勞工保險局、地政事務所與往來銀行券商',
      url: 'https://www.bli.gov.tw/ ｜ https://www.etax.nat.gov.tw/',
      caution: '遺屬年金與老年差額金僅能擇一；若子女皆已滿 25 歲或非在學，請優先核算「一次請領差額金」。'
    }
  };

  function renderR05() {
    const r5 = state.r05;
    const item = R05_DATA[r5.eventType] || R05_DATA.critical;
    const tabs = [
      ['critical', '🏥 重大傷病'],
      ['disability', '🦽 永久失能'],
      ['incapacity', '🧠 失去意思能力'],
      ['death', '🕊️ 死亡處理']
    ];
    const stepsMap = {
      critical: 'Step 1 請主治醫師開立重大傷病卡申請書（由醫院代辦） → Step 2 出院後備齊住院診斷書向勞保局申請傷病給付 → Step 3 同步送件商業醫療險理賠',
      disability: 'Step 1 先撥打 1966 申請長照評估 → Step 2 請醫師開立失能診斷書並確認「是否已領老年給付」再送勞保局 → Step 3 申請身心障礙證明與福利補助',
      incapacity: 'Step 1 確認媽媽是否已預立「意定監護公證」 → Step 2 向法院家事庭聲請監護生效／法定監護宣告 → Step 3 持法院裁定書辦理銀行證券帳戶醫療費動支與 1966 長照',
      death: 'Step 1 取得死亡證明書並於 30 日內辦妥戶政死亡登記 → Step 2 向勞保局擇優申請勞/國保死亡給付＋勞退新制專戶餘額 → Step 3 死亡日起 6 個月內向國稅局申報遺產稅並辦理銀行/不動產繼承'
    };
    return `
      <div class="card">
        <h2>
          <span>👨‍👩‍👧 R05｜子女緊急因應指南 v1.1（子女緊急操作手冊）</span>
          <button class="btn btn-gold btn-sm no-print" onclick="window.print()">🖨️ 列印指南給子女</button>
        </h2>
        <div class="s2-ok-box" style="margin-bottom:10px;">
          📋 <b>建議申請順序：</b>${stepsMap[r5.eventType] || stepsMap.critical}
        </div>
        <div class="s2-subnav no-print">
          ${tabs.map(([k, lbl]) => `<button class="s2-pill ${r5.eventType === k ? 'active' : ''}" onclick="Stage2App.setR05('eventType', '${k}')">${lbl}</button>`).join('')}
        </div>
        <div class="fld no-print" style="max-width:300px;margin-bottom:12px;">
          <label>當時媽媽的投保身分</label>
          <select onchange="Stage2App.setR05('insuredStatus', this.value)">
            <option value="LI" ${r5.insuredStatus === 'LI' ? 'selected' : ''}>勞保在保中</option>
            <option value="NP" ${r5.insuredStatus === 'NP' ? 'selected' : ''}>國保在保中</option>
            <option value="NONE" ${r5.insuredStatus === 'NONE' ? 'selected' : ''}>已領老年給付／無加保</option>
          </select>
        </div>

        <div class="s2-child-card">
          <div style="font-size:17px;font-weight:900;color:#fde68a;margin-bottom:10px;">${item.title}</div>
          <div class="s2-grid-2">
            <div>
              <div style="color:#6ee7b7;font-weight:800;margin-bottom:4px;">1. 可申請的政府給付</div>
              <div style="white-space:pre-line;font-size:13px;color:#e2e8f0;margin-bottom:10px;">${item.benefits[r5.insuredStatus]}</div>
              <div style="color:#7dd3fc;font-weight:800;margin-bottom:4px;">2. 申請人資格與法定順位</div>
              <div style="font-size:13px;color:#e2e8f0;margin-bottom:10px;">${item.order}</div>
              <div style="color:#fbbf24;font-weight:800;margin-bottom:4px;">3. 申請期限與單位</div>
              <div style="font-size:13px;color:#e2e8f0;margin-bottom:6px;">⏰ ${item.deadline}<br>🏢 ${item.agency}<br>🔗 ${item.url}</div>
            </div>
            <div>
              <div style="color:#ddd6fe;font-weight:800;margin-bottom:4px;">4. 申請文件與辦理進度勾選（自動儲存）</div>
              ${item.docs.map((doc, idx) => {
                const ckKey = `${r5.eventType}_${idx}`;
                const checked = !!r5.checks[ckKey];
                return `<label class="s2-chk-item"><input type="checkbox" ${checked ? 'checked' : ''} onchange="Stage2App.toggleR05Check('${ckKey}', this.checked)"><span style="${checked ? 'text-decoration:line-through;color:#94a3b8;' : ''}">${doc}</span></label>`;
              }).join('')}
              <div class="s2-warn" style="margin-top:10px;margin-bottom:0;">⚠️ <b>重要提醒：</b>${item.caution}</div>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  function renderR06() {
    const p = state.profile;
    const r6 = state.r06;
    const strategies = state.r01.slice(0, 4); // 至少比較四個方案（國保、兼職、全職、合法工會/創業）

    const rows = strategies.map(st => {
      const m = calcStrategyMetrics(st);
      const claimAge = r6.claimAge;
      const li = Stage2Policy.calcLaborOldAnnuity(p.avg60, m.totalLaborY, claimAge);
      const effNpYears = st.type === 'NP' ? Math.max(0, Math.min(claimAge, 65) - st.startAge) : 0;
      const np = Stage2Policy.calcNpOldAnnuity(effNpYears, true);
      const dualMonthly = li.monthly + np.monthly;

      let personalCum = 0, childCanClaim = 0, familyTotal = 0;
      if (r6.scenario === 'longlife') {
        const yrsLI = Math.max(0, r6.longLifeAge - claimAge);
        const yrsNP = Math.max(0, r6.longLifeAge - 65);
        personalCum = yrsLI * 12 * li.monthly + yrsNP * 12 * np.monthly;
        childCanClaim = 0;
        familyTotal = personalCum;
      } else if (r6.scenario === 'early_death') {
        const yrsLI = Math.max(0, r6.earlyDeathAge - claimAge);
        const yrsNP = Math.max(0, r6.earlyDeathAge - 65);
        personalCum = yrsLI * 12 * li.monthly + yrsNP * 12 * np.monthly;
        const lump = Stage2Policy.calcLaborOldLump(p.avg36, m.totalLaborY);
        const diff = Math.max(0, lump.amount - personalCum);
        const funeral = (st.type !== 'NP' && r6.earlyDeathAge < st.endAge) ? p.avg60 * 5 : (st.type === 'NP' && r6.earlyDeathAge < 65 ? 98805 : 0);
        childCanClaim = diff + funeral;
        familyTotal = personalCum + childCanClaim;
      } else { // disability
        personalCum = 0;
        childCanClaim = 0;
        familyTotal = null; // 失能情境涉及待確認級距
      }

      const yrsForInf = Math.max(0, (r6.scenario === 'longlife' ? r6.longLifeAge : (r6.scenario === 'early_death' ? r6.earlyDeathAge : 75)) - p.leaveAge);
      const infRate = Math.max(0, (p.inflationRate !== undefined ? p.inflationRate : 2.0) / 100);
      const infFactor = Math.pow(1 + infRate, yrsForInf);
      const realPowerMonthly = Math.round(dualMonthly / Math.pow(1 + infRate, Math.max(0, claimAge - p.leaveAge)));
      const realPowerTotal = familyTotal === null ? null : Math.round(familyTotal / infFactor);

      return { st, m, li, np, dualMonthly, personalCum, childCanClaim, familyTotal, realPowerMonthly, realPowerTotal };
    });

    return `
      <div class="card">
        <h2><span>🏆 R06｜綜合退休策略比較 Dashboard（四大路徑總決策）</span>${vBadge('情境假設')}</h2>
        <div class="s2-grid-3" style="margin-bottom:12px;">
          <div class="fld">
            <label>情境模擬切換</label>
            <select onchange="Stage2App.setR06('scenario', this.value)">
              <option value="longlife" ${r6.scenario === 'longlife' ? 'selected' : ''}>🌟 健康長壽（領到 ${r6.longLifeAge} 歲）</option>
              <option value="early_death" ${r6.scenario === 'early_death' ? 'selected' : ''}>🕯️ 提前死亡（假設 ${r6.earlyDeathAge} 歲）</option>
              <option value="disability" ${r6.scenario === 'disability' ? 'selected' : ''}>🦽 中途失能（假設 ${r6.disabilityAge} 歲）</option>
            </select>
          </div>
          <div class="fld">
            <label><span>年金請領年齡</span><span class="val-tag">${r6.claimAge} 歲</span></label>
            <input type="range" min="60" max="70" value="${r6.claimAge}" oninput="Stage2App.setR06('claimAge', +this.value)">
          </div>
          <div class="fld">
            <label><span>${r6.scenario === 'longlife' ? '長壽假設年齡' : (r6.scenario === 'early_death' ? '提前死亡年齡' : '失能發生年齡')}</span><span class="val-tag">${r6.scenario === 'longlife' ? r6.longLifeAge : (r6.scenario === 'early_death' ? r6.earlyDeathAge : r6.disabilityAge)} 歲</span></label>
            <input type="range" min="56" max="100" value="${r6.scenario === 'longlife' ? r6.longLifeAge : (r6.scenario === 'early_death' ? r6.earlyDeathAge : r6.disabilityAge)}" oninput="Stage2App.setR06('${r6.scenario === 'longlife' ? 'longLifeAge' : (r6.scenario === 'early_death' ? 'earlyDeathAge' : 'disabilityAge')}', +this.value)">
          </div>
        </div>

        <div class="s2-table-wrap">
          <table class="s2-table">
            <thead>
              <tr>
                <th>綜合對比指標</th>
                ${rows.map(r => `<th class="${r.st.cls}"><span class="tag-dot ${r.st.dot}"></span>${r.st.name}</th>`).join('')}
              </tr>
            </thead>
            <tbody>
              <tr><td>離職年齡</td>${rows.map(() => `<td>${p.leaveAge} 歲</td>`).join('')}</tr>
              <tr><td>投保方式</td>${rows.map(r => `<td>${r.st.type === 'NP' ? '國保' : '勞保'}</td>`).join('')}</tr>
              <tr><td>月投保薪資</td>${rows.map(r => `<td>${fmtMoney(r.st.salary)}</td>`).join('')}</tr>
              <tr><td>累計保費</td>${rows.map(r => `<td style="color:#fda4af;">${fmtMoney(r.m.totalPrem)}</td>`).join('')}</tr>
              <tr><td>勞保總年資</td>${rows.map(r => `<td>${r.m.totalLaborY} 年</td>`).join('')}</tr>
              <tr><td>國保年資</td>${rows.map(r => `<td>${r.m.addNpY} 年</td>`).join('')}</tr>
              <tr><td>年金請領年齡</td>${rows.map(() => `<td>${r6.claimAge} 歲</td>`).join('')}</tr>
              <tr><td>每月雙年金(65+)</td>${rows.map(r => `<td style="color:#6ee7b7;font-weight:900;">${fmtMoney(r.dualMonthly)}/月</td>`).join('')}</tr>
              <tr><td>本人累計給付</td>${rows.map(r => `<td>${r.familyTotal === null ? '待確認' : fmtMoney(r.personalCum)}</td>`).join('')}</tr>
              <tr><td>失能保障</td>${rows.map(r => `<td style="font-size:11.5px;">${r.st.type === 'NP' ? '國保身障年金 (細項待確認)' : '勞保失能一次金/年金 (細項待確認)'}</td>`).join('')}</tr>
              <tr><td>死亡保障</td>${rows.map(r => `<td style="font-size:11.5px;">${r.st.type === 'NP' ? '國保喪葬9.88萬+遺屬' : '勞保喪葬5月+差額/遺屬'}</td>`).join('')}</tr>
              <tr><td>子女可請領金額</td>${rows.map(r => `<td>${r.familyTotal === null ? '待確認' : fmtMoney(r.childCanClaim)}</td>`).join('')}</tr>
              <tr><td style="color:#fde68a;">家庭總給付（名目）</td>${rows.map(r => `<td style="color:#fde68a;font-weight:900;">${r.familyTotal === null ? '待確認' : fmtMoney(r.familyTotal)}</td>`).join('')}</tr>
              <tr><td style="color:#7dd3fc;">通膨調整後起領月實質購買力(${p.inflationRate ?? 2}%)</td>${rows.map(r => `<td style="color:#7dd3fc;font-weight:800;">${fmtMoney(r.realPowerMonthly)}/月</td>`).join('')}</tr>
              <tr><td style="color:#c4b5fd;">通膨調整後總給付購買力</td>${rows.map(r => `<td style="color:#c4b5fd;font-weight:800;">${r.realPowerTotal === null ? '待確認' : fmtMoney(r.realPowerTotal)}</td>`).join('')}</tr>
            </tbody>
          </table>
        </div>
        ${renderPolicyBox('R06')}
      </div>
    `;
  }

  function renderR07() {
    const p = state.profile;
    const r7 = state.r07;
    const sd = new Date((r7.settleDate || '2027-01-15') + 'T00:00:00');
    const y0 = Number.isNaN(sd.getTime()) ? 2027 : sd.getFullYear();
    const endOfY0 = new Date(y0, 11, 31);
    const daysHeldY0 = Math.max(1, Math.min(365, Math.round((endOfY0 - sd) / 86400000) + 1));
    const y0Frac = daysHeldY0 / 365;

    // 依出生年計算滿 claimAge 之年度
    const birthY = parseInt(String(p.birthDate || '1980-01-01').slice(0, 4), 10) || 1980;
    const claimYear = birthY + Math.max(60, r7.claimAge);
    const leaveYear = birthY + Math.max(50, p.leaveAge);
    const totalYears = Math.max(1, claimYear - y0 + 1);

    const wage = Math.max(0, p.baseSalary || 60000);
    const mEmp = r7.empContribOn ? Math.round(wage * 0.06) : 0;
    const mSelf = r7.selfContribOn ? Math.round(wage * 0.06) : 0;

    let bal = Math.max(0, r7.settleAmount || 0);
    let cumSettle = bal;
    let cumEmp = 0;
    let cumSelf = 0;
    let cumActualGain = 0;
    let cumMinGuarantee = 0; // 兩年定存單利累計（非每年保證正報酬）
    const timeline = [];

    for (let i = 0; i < totalYears; i++) {
      const yr = y0 + i;
      const isWorking = yr <= leaveYear;
      const monthsInYr = !isWorking ? 0 : (i === 0 ? Math.max(0, Math.round(y0Frac * 12)) : 12);
      const addEmp = mEmp * monthsInYr;
      const addSelf = mSelf * monthsInYr;
      cumEmp += addEmp;
      cumSelf += addSelf;

      // 專戶每日結餘累計加權（第一年依入帳日期存放天數比例，新提繳依年中平均 0.5 權重）
      const startBal = i === 0 ? bal * y0Frac : bal;
      const avgWeightedBal = startBal + (addEmp + addSelf) * 0.5;
      const officialRate = (i === 0 && r7.year1NegTest) ? -0.035 : ((r7.officialFundRate || 0) / 100);
      const yrGain = Math.round(avgWeightedBal * officialRate);

      // 單利最低保證收益累計（存放期間按兩年定存利率單利計算）
      const principalBase = cumSettle + cumEmp + cumSelf;
      const minYrSimple = Math.round((i === 0 ? (cumSettle * y0Frac + (addEmp + addSelf) * 0.5) : (principalBase - (addEmp + addSelf) * 0.5)) * ((r7.twoYrDepositRate || 1.7) / 100));
      cumMinGuarantee += minYrSimple;

      const prevTotal = bal + addEmp + addSelf;
      bal = prevTotal + yrGain;
      cumActualGain += yrGain;
      const effRatePct = prevTotal > 0 ? ((yrGain / (i === 0 ? (r7.settleAmount + addEmp + addSelf) : prevTotal)) * 100).toFixed(2) : '0.00';

      timeline.push({
        yr, addEmp, addSelf,
        officialPct: (officialRate * 100).toFixed(2),
        effPct: effRatePct,
        yrGain, cumActualGain, cumMinGuarantee, endBal: bal
      });
    }

    const guaranteedFinalGain = Math.max(cumActualGain, cumMinGuarantee);
    const guaranteeTriggered = cumMinGuarantee > cumActualGain;
    const finalLaborPensionBal = cumSettle + cumEmp + cumSelf + guaranteedFinalGain;

    // 自行投資對照（假設同等本金與月提繳按 selfInvestRate 複利）
    let selfBal = Math.max(0, r7.settleAmount || 0);
    for (let i = 0; i < totalYears; i++) {
      const yr = y0 + i;
      const isWorking = yr <= leaveYear;
      const monthsInYr = !isWorking ? 0 : (i === 0 ? Math.max(0, Math.round(y0Frac * 12)) : 12);
      const addM = (mEmp + mSelf) * monthsInYr;
      const wBal = (i === 0 ? selfBal * y0Frac : selfBal) + addM * 0.5;
      selfBal = selfBal + addM + Math.round(wBal * ((r7.selfInvestRate || 7) / 100));
    }

    const y1 = timeline[0] || { officialPct: '0', effPct: '0', yrGain: 0 };

    return `
      <div class="card">
        <h2><span>💹 R07｜勞退基金收益分配（全額參與＋每日結餘權重＋單利最低保證）</span>${vBadge('已確認')}</h2>
        <div class="s2-ok-box">
          ⚖️ <b>三大已查證法規原則：</b>① 舊制結清金移入專戶後<b>100% 全額參與基金收益分配</b>（不限股票部位）；② 依「<b>實際入帳日期</b>」與每日結餘累計數占比分配，故第一年「個人有效報酬率」與「官方公告收益率」不同；③ 最低保證收益僅於請領時就<b>整個存放期間單利比較</b>，非每年保證正報酬。
        </div>

        <div class="s2-grid-3" style="margin-bottom:12px;">
          <div class="fld">
            <label>結清入帳本金（元）</label>
            <input type="number" step="100000" value="${r7.settleAmount}" onchange="Stage2App.setR07('settleAmount', +this.value)">
          </div>
          <div class="fld">
            <label>實際結清金入帳日期（計第一年存放期）</label>
            <input type="date" value="${r7.settleDate}" onchange="Stage2App.setR07('settleDate', this.value)" style="width:100%;padding:8px 10px;border-radius:9px;border:1px solid rgba(255,255,255,0.14);background:#09101f;color:#fef08a;font-weight:800;">
          </div>
          <div class="fld">
            <label><span>請領勞退專戶年齡</span><span class="val-tag">${r7.claimAge} 歲 (${claimYear}年)</span></label>
            <input type="range" min="60" max="70" value="${r7.claimAge}" oninput="Stage2App.setR07('claimAge', +this.value)">
          </div>
          <div class="fld">
            <label><span>假設官方公告基金收益率（情境假設）</span><span class="val-tag">${r7.officialFundRate}%</span></label>
            <input type="range" min="-5" max="12" step="0.5" value="${r7.officialFundRate}" oninput="Stage2App.setR07('officialFundRate', +this.value)">
          </div>
          <div class="fld">
            <label>銀行二年定存利率（單利最低保證 %）</label>
            <input type="number" step="0.1" value="${r7.twoYrDepositRate}" onchange="Stage2App.setR07('twoYrDepositRate', +this.value)">
          </div>
          <div class="fld">
            <label>自行投資預期年化報酬率（%）</label>
            <input type="number" step="0.5" value="${r7.selfInvestRate}" onchange="Stage2App.setR07('selfInvestRate', +this.value)">
          </div>
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:12px;">
          <label class="toggle-row" style="margin-top:0;"><input type="checkbox" ${r7.empContribOn ? 'checked' : ''} onchange="Stage2App.setR07('empContribOn', this.checked)">計入公司提繳 6% (${fmtExact(mEmp)}/月 至 ${p.leaveAge}歲)</label>
          <label class="toggle-row" style="margin-top:0;"><input type="checkbox" ${r7.selfContribOn ? 'checked' : ''} onchange="Stage2App.setR07('selfContribOn', this.checked)">計入個人自提 6% (${fmtExact(mSelf)}/月 至 ${p.leaveAge}歲)</label>
          <label class="toggle-row" style="margin-top:0;"><input type="checkbox" ${r7.year1NegTest ? 'checked' : ''} onchange="Stage2App.setR07('year1NegTest', this.checked)">模擬第 1 年金融負報酬 (-3.5%) 驗證非每年保證正報酬</label>
        </div>

        <div class="s2-grid-3" style="margin-bottom:12px;">
          <div class="s2-kpi">
            <div class="l">第 1 年 (${y0}) 存放 ${daysHeldY0} 天</div>
            <div class="v" style="color:#7dd3fc;">${y1.effPct}% <span style="font-size:12px;color:#94a3b8;">(官方 ${y1.officialPct}%)</span></div>
            <div class="s">第一年實際分配收益：${fmtMoney(y1.yrGain)}</div>
          </div>
          <div class="s2-kpi">
            <div class="l">最低保證單利累積 vs 實際累積收益</div>
            <div class="v" style="color:${guaranteeTriggered ? '#fde68a' : '#6ee7b7'};">${fmtMoney(guaranteedFinalGain)}</div>
            <div class="s">實際 ${fmtMoney(cumActualGain)} ／ 定存單利下限 ${fmtMoney(cumMinGuarantee)} ${guaranteeTriggered ? '（✅ 啟動補差額！）' : ''}</div>
          </div>
          <div class="s2-kpi">
            <div class="l">${r7.claimAge} 歲請領勞退專戶總額</div>
            <div class="v" style="color:#fde68a;">${fmtMoney(finalLaborPensionBal)}</div>
            <div class="s">結清 ${fmtMoney(cumSettle)} + 雇6% ${fmtMoney(cumEmp)} + 自6% ${fmtMoney(cumSelf)} + 收益 ${fmtMoney(guaranteedFinalGain)}</div>
          </div>
        </div>

        <div class="s2-table-wrap" style="margin-bottom:14px;">
          <table class="s2-table">
            <thead>
              <tr><th>比較項目</th><th class="st-ft">留在勞退新制專戶 (${r7.officialFundRate}%情境)</th><th class="st-pt">自行投資 (${r7.selfInvestRate}%情境)</th></tr>
            </thead>
            <tbody>
              <tr><td>期末累積總額（${r7.claimAge} 歲）</td><td style="color:#6ee7b7;font-weight:900;">${fmtMoney(finalLaborPensionBal)}</td><td style="color:#7dd3fc;font-weight:900;">${fmtMoney(selfBal)}</td></tr>
              <tr><td>本金組成明細</td><td style="white-space:normal;text-align:left;">結清 ${fmtMoney(cumSettle)}＋公司6% ${fmtMoney(cumEmp)}＋自提6% ${fmtMoney(cumSelf)}＋收益 ${fmtMoney(guaranteedFinalGain)}</td><td style="white-space:normal;text-align:left;">同等資金累積投資</td></tr>
              <tr><td>流動性</td><td style="white-space:normal;text-align:left;">🔒 鎖定至滿 60 歲始得請領（避免中途花掉）</td><td style="white-space:normal;text-align:left;">🔓 隨時可變現動用（考驗紀律）</td></tr>
              <tr><td>投資風險與最低保證</td><td style="white-space:normal;text-align:left;">✅ 政府代操＋請領時兩年定存單利最低保證（單年可負報酬）</td><td style="white-space:normal;text-align:left;">⚠️ 自負市場波動與虧損風險，無保本保證</td></tr>
            </tbody>
          </table>
        </div>

        <details class="s2-policy-details">
          <summary>📅 展開逐年複利累積與最低保證試算明細（共 ${timeline.length} 年）</summary>
          <div class="s2-table-wrap" style="margin-top:8px;">
            <table class="s2-table">
              <thead><tr><th>年度</th><th>公司+自提</th><th>官方收益率</th><th>個人有效報酬率</th><th>當年度分配收益</th><th>累計實際收益</th><th>單利最低保證</th><th>年底專戶餘額</th></tr></thead>
              <tbody>
                ${timeline.map(t => `
                  <tr>
                    <td>${t.yr}</td>
                    <td>${fmtMoney(t.addEmp + t.addSelf)}</td>
                    <td>${t.officialPct}%</td>
                    <td>${t.effPct}%</td>
                    <td style="color:${t.yrGain >= 0 ? '#6ee7b7' : '#fda4af'};">${fmtMoney(t.yrGain)}</td>
                    <td>${fmtMoney(t.cumActualGain)}</td>
                    <td>${fmtMoney(t.cumMinGuarantee)}</td>
                    <td style="font-weight:800;">${fmtMoney(t.endBal)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </details>
        ${renderPolicyBox('R07')}
      </div>
    `;
  }

  function renderPolicyPage() {
    const db = Stage2Policy.POLICY_DB;
    return `
      <div class="card">
        <h2><span>📚 獨立政策知識庫與公式驗證清單（共 ${db.length} 條）</span></h2>
        <div class="s2-table-wrap">
          <table class="s2-table" style="min-width:900px;">
            <thead>
              <tr><th>代碼</th><th>模組</th><th>政策名稱</th><th>驗證狀態</th><th>公式</th><th>更新日期</th></tr>
            </thead>
            <tbody>
              ${db.map(r => `
                <tr>
                  <td>${r.rule_id}</td>
                  <td>${r.module_id}</td>
                  <td style="white-space:normal;text-align:left;min-width:200px;">${r.政策名稱}</td>
                  <td>${vBadge(r.驗證狀態)}</td>
                  <td style="white-space:normal;text-align:left;font-family:Consolas,monospace;font-size:11.5px;min-width:220px;">${r.公式}</td>
                  <td>${r.更新日期}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    `;
  }

  function renderStage2() {
    const host = document.getElementById('tabStage2');
    if (!host) return;
    const mods = [
      ['R01', 'R01 投保策略'],
      ['R02', 'R02 勞國保老年給付'],
      ['R03', 'R03 傷病與失能'],
      ['R04', 'R04 死亡遺屬保障'],
      ['R05', 'R05 子女緊急指南'],
      ['R06', 'R06 綜合比較'],
      ['R07', 'R07 勞退收益分配'],
      ['POLICY', '📚 政策知識庫']
    ];
    let bodyHtml = '';
    if (state.activeMod === 'R01') bodyHtml = renderR01();
    else if (state.activeMod === 'R02') bodyHtml = renderR02();
    else if (state.activeMod === 'R03') bodyHtml = renderR03();
    else if (state.activeMod === 'R04') bodyHtml = renderR04();
    else if (state.activeMod === 'R05') bodyHtml = renderR05();
    else if (state.activeMod === 'R06') bodyHtml = renderR06();
    else if (state.activeMod === 'R07') bodyHtml = renderR07();
    else bodyHtml = renderPolicyPage();

    host.innerHTML = `
      <div class="s2-toolbar no-print">
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
          <button class="btn btn-ghost btn-sm" onclick="Stage2App.toggleUnit()">💱 金額單位：<b>${state.unit === 'yuan' ? '元' : '萬元'}</b></button>
          <button class="btn btn-ghost btn-sm" onclick="window.print()">🖨️ A4 橫式列印 / 存PDF</button>
          <button class="btn btn-ghost btn-sm" onclick="Stage2App.exportCSV()">📥 匯出 CSV</button>
          <button class="btn btn-ghost btn-sm" onclick="Stage2App.exportJSON()">💾 備份設定 JSON</button>
          <button class="btn btn-ghost btn-sm" onclick="document.getElementById('s2ImpFile').click()">📂 還原設定</button>
          <input type="file" id="s2ImpFile" accept=".json" style="display:none" onchange="Stage2App.importJSON(this)">
        </div>
      </div>
      ${renderSharedProfile()}
      <div class="s2-subnav no-print">
        ${mods.map(([id, label]) => `<button class="s2-pill ${state.activeMod === id ? 'active' : ''}" onclick="Stage2App.switchMod('${id}')">${label}</button>`).join('')}
      </div>
      ${bodyHtml}
    `;
  }

  function applyTopTab() {
    const s1 = document.getElementById('tabStage1');
    const s2 = document.getElementById('tabStage2');
    const b1 = document.getElementById('btnTopStage1');
    const b2 = document.getElementById('btnTopStage2');
    if (!s1 || !s2) return;
    const isS2 = state.activeTopTab === 'stage2';
    s1.style.display = isS2 ? 'none' : 'block';
    s2.style.display = isS2 ? 'block' : 'none';
    if (b1) b1.classList.toggle('active', !isS2);
    if (b2) b2.classList.toggle('active', isS2);
    if (isS2) renderStage2();
  }

  global.Stage2App = {
    init() { applyTopTab(); },
    switchTop(t) { state.activeTopTab = t; saveState(); applyTopTab(); },
    switchMod(m) { state.activeMod = m; saveState(); renderStage2(); },
    toggleUnit() { state.unit = state.unit === 'yuan' ? 'wan' : 'yuan'; saveState(); renderStage2(); },
    setProf(k, v) { state.profile[k] = v; saveState(); renderStage2(); },
    resetProfile() { state.profile = deepClone(DEFAULT_STATE.profile); saveState(); renderStage2(); },
    setR01(idx, k, v) { state.r01[idx][k] = v; saveState(); renderStage2(); },
    setR02(k, v) { state.r02[k] = v; saveState(); renderStage2(); },
    setR03(k, v) { state.r03[k] = v; saveState(); renderStage2(); },
    setR04(k, v) { state.r04[k] = v; saveState(); renderStage2(); },
    setR05(k, v) { state.r05[k] = v; saveState(); renderStage2(); },
    toggleR05Check(k, v) { state.r05.checks[k] = v; saveState(); renderStage2(); },
    setR06(k, v) { state.r06[k] = v; saveState(); renderStage2(); },
    setR07(k, v) { state.r07[k] = v; saveState(); renderStage2(); },
    exportCSV() {
      const headers = ['策略名稱', '投保起訖', '月投保薪資', '每月保費', '累計保費', '新增勞保年資', '新增國保年資', '65歲每月新增年金', '65歲合計月領', '回本年數'];
      const lines = [headers.join(',')];
      state.r01.forEach(st => {
        const m = calcStrategyMetrics(st);
        lines.push([`"${st.name}"`, `${st.startAge}-${st.endAge}`, st.salary, m.monthlyPrem, m.totalPrem, m.addLaborY, m.addNpY, m.addedMonthly, m.newAnnuity65, m.paybackYears || ''].join(','));
      });
      const blob = new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'Sandy_退休後社會保險比較.csv';
      a.click();
    },
    exportJSON() {
      const blob = new Blob([JSON.stringify(state, null, 2)], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'Sandy_退休人生計畫_第二階段備份.json';
      a.click();
    },
    importJSON(inp) {
      if (!inp.files || !inp.files.length) return;
      const reader = new FileReader();
      reader.onload = () => {
        try {
          const parsed = JSON.parse(reader.result);
          localStorage.setItem(S2_KEY, JSON.stringify(parsed));
          state = loadState();
          renderStage2();
          if (typeof showToast === 'function') showToast('✅ 已還原第二階段設定！');
        } catch (e) { alert('JSON 格式不正確'); }
      };
      reader.readAsText(inp.files[0]);
    }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => Stage2App.init());
  } else {
    Stage2App.init();
  }
})(window);
