let DB = JSON.parse(JSON.stringify(RAW_DATA));
let pureSmeOnly = false;
let activeDisrupted = new Set(["91110108MA0044ED5J", "91110108799022234R"]);
let pkNames = ["寒武纪", "摩尔线程", "昆仑芯", "清微智能"];

const TIER_ORDER = ["科技型中小企业","创新型中小企业","专精特新中小企业","专精特新“小巨人”企业","制造业单项冠军企业","产业链龙头企业"];
const HIGH_TIERS = new Set(["专精特新“小巨人”企业","制造业单项冠军企业","产业链龙头企业"]);
const NON_SME_TIERS = new Set(["制造业单项冠军企业","产业链龙头企业"]);

const GB_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY";
const GB_WEIGHTS = [1,3,9,27,19,26,16,17,20,29,25,13,8,24,10,30,28];

function verifyGB32100(code) {
  const c = String(code || "").trim().toUpperCase();
  if (c.length !== 18) return {ok:false, msg:`长度非法(${c.length}位，需18位)`};
  if (!/^[0-9A-HJ-NPQRTUWXY]{2}\d{6}[0-9A-HJ-NPQRTUWXY]{10}$/.test(c)) {
    return {ok:false, msg:"含GB32100禁用字母(I/O/Z/S/V)或行政区码非数字"};
  }
  let sum = 0;
  for (let i = 0; i < 17; i++) sum += GB_CHARS.indexOf(c[i]) * GB_WEIGHTS[i];
  const exp = GB_CHARS[(31 - (sum % 31)) % 31];
  if (c[17] !== exp) return {ok:false, msg:`GB32100 MOD-31校验位错误(第18位应为 '${exp}'，实际为 '${c[17]}')`};
  return {ok:true, msg:"GB32100-MOD31通过"};
}

// RFC-4180 Compliant CSV State-Machine Parser (handles quoted fields containing commas & newlines)
function parseRFC4180CSV(text) {
  const src = String(text || "").replace(/^\uFEFF/, "").trim();
  const rows = [];
  let row = [], field = "", inQuotes = false;
  for (let i = 0; i < src.length; i++) {
    const ch = src[i], nxt = src[i+1];
    if (inQuotes) {
      if (ch === '"' && nxt === '"') { field += '"'; i++; }
      else if (ch === '"') { inQuotes = false; }
      else { field += ch; }
    } else {
      if (ch === '"') { inQuotes = true; }
      else if (ch === ',') { row.push(field.trim()); field = ""; }
      else if (ch === '\n' || (ch === '\r' && nxt === '\n')) {
        if (ch === '\r') i++;
        row.push(field.trim()); rows.push(row); row = []; field = "";
      } else { field += ch; }
    }
  }
  if(inQuotes) return {valid:[],errors:["引号未闭合"]};
  if (field.length || row.length) { row.push(field.trim()); rows.push(row); }
  if (rows.length < 2) return {valid:[], errors:["CSV无有效数据行"]};
  const headers = rows[0];
  const valid = [], errors = [];
  for (let r = 1; r < rows.length; r++) {
    if (!rows[r].some(Boolean)) continue;
    if(rows[r].length!==headers.length||new Set(headers).size!==headers.length){errors.push("列数或表头不合法");continue}
    const obj=Object.create(null);
    headers.forEach((h, idx) => { obj[h] = rows[r][idx] ?? ""; });
    const cc = String(obj.credit_code || obj["统一社会信用代码"] || "").trim().toUpperCase();
    const chk = verifyGB32100(cc);
    if (!chk.ok) { errors.push(`第${r+1}行[${cc||'空'}]拦截: ${chk.msg}`); continue; }
    obj.credit_code = cc;
    obj.enterprise_name=obj.enterprise_name||obj["企业法定全称"]||obj.short_name; if(!obj.enterprise_name){errors.push("缺企业名称");continue} valid.push(obj);
  }
  return {valid, errors};
}

const SEGMENT_KEYWORDS=RAW_DATA.keywords;
let entropy=true;
function pushAudit(actionType, targetCC, detail, persist=true) {
  const now = new Date().toISOString().slice(0,19).replace("T"," ")+" UTC";
  const opRole = typeof currentRoleLabel === "function" ? currentRoleLabel() : "规划所研究员";
  DB.auditLogs.unshift({
    log_id: DB.auditLogs.length + 1,
    event_time: now,
    action_type: actionType,
    target_credit_code: targetCC,
    operator_role: opRole,
    change_detail: detail
  });
  if(persist)saveState();
}

function getFullMaster() {
  const metMap = {}, mainMap = {};
  DB.metrics.forEach(m => { metMap[m.credit_code] = m; });
  DB.chainMappings.forEach(cm => { if (cm.role_type === "主环节") mainMap[cm.credit_code] = cm; });
  return DB.enterprises.map(e => {
    const m = metMap[e.credit_code] || {};
    const c = mainMap[e.credit_code] || {segment_code:"L3-04", chain_layer:"行业应用层", segment_name:"AI+数字政务、金融与企服", core_product:e.business_scope||"", llm_confidence:0.92, evidence_snippet:"", review_status:"已确认", map_id:""};
    return {
      ...e, missingMetrics:["invention_patents","software_copyrights","trademarks_count","standards_count","tech_awards_count","rd_personnel_ratio_pct","gov_bid_count"].filter(k=>m[k]==null),
      hasPat:m.invention_patents!=null,hasRD:m.rd_personnel_ratio_pct!=null,
      is_sme: NON_SME_TIERS.has(e.highest_tier) ? "否" : "是",
      segment_code: c.segment_code, chain_layer: c.chain_layer, segment_name: c.segment_name,
      core_product: c.core_product, benchmark_tag: c.benchmark_tag || "",
      llm_confidence: Number(c.llm_confidence || 0.92), evidence_snippet: c.evidence_snippet || "",
      review_status: c.review_status || "已人工确认", map_id: c.map_id || "",
      is_high_tech: m.is_high_tech || "是",
      invention_patents: Number(m.invention_patents || 0),
      software_copyrights: Number(m.software_copyrights || 0),
      trademarks_count: Number(m.trademarks_count ?? 0),
      standards_count: Number(m.standards_count || 0),
      tech_awards_count: Number(m.tech_awards_count ?? 0),
      has_municipal_rd_center: m.has_municipal_rd_center || "未知",
      revenue_2025_yi: m.revenue_2025_yi,
      revenue_band: m.revenue_band || "1亿元以下(成长培育期)",
      growth_signal: m.growth_signal || "快速扩张期",
      gov_bid_count: Number(m.gov_bid_count || 0),
      rd_personnel_ratio_pct: Number(m.rd_personnel_ratio_pct ?? 0),
      has_talent_workstation: m.has_talent_workstation || "否",
      core_team_tag: m.core_team_tag || "产业资深AI研发团队"
    };
  });
}

function getScopedMaster() {
  const gDist = document.getElementById("g-dist").value;
  const gLayer = document.getElementById("g-layer").value;
  return getFullMaster().filter(e => {
    if (pureSmeOnly && e.is_sme !== "是") return false;
    if (gDist && e.district !== gDist) return false;
    if (gLayer && e.chain_layer !== gLayer) return false;
    return true;
  });
}

function setGlobalScope(smeFlag) {
  pureSmeOnly = smeFlag;
  document.getElementById("btn-scope-all").classList.toggle("active", !smeFlag);
  document.getElementById("btn-scope-sme").classList.toggle("active", smeFlag);
  refreshAllViews();
}
function resetGlobalScopeFilters() {
  pureSmeOnly = false;
  document.getElementById("btn-scope-all").classList.add("active");
  document.getElementById("btn-scope-sme").classList.remove("active");
  document.getElementById("g-dist").value = "";
  document.getElementById("g-layer").value = "";
  refreshAllViews();
}

let toastTimer = null;
function hideToast() {
  const bar = document.getElementById("toast-bar");
  if (bar) bar.classList.remove("show");
  if (toastTimer) { clearTimeout(toastTimer); toastTimer = null; }
}
function showToast(msg, isErr=false, action=null) {
  const bar = document.getElementById("toast-bar");
  const msgEl = document.getElementById("toast-msg");
  const actEl = document.getElementById("toast-action");
  if (!bar || !msgEl) return;
  msgEl.textContent = msg;
  if (actEl) {
    actEl.innerHTML = action && action.label
      ? `<button class="btn btn-sm btn-gold" onclick="${action.onClick}">${escapeText(action.label)}</button>`
      : "";
  }
  bar.classList.toggle("err", isErr);
  bar.classList.add("show");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { bar.classList.remove("show"); toastTimer = null; }, action ? 7000 : 4500);
}
function showTip(evt, html) {
  const tip = document.getElementById("svg-tooltip");
  tip.innerHTML = html; tip.style.display = "block";
  tip.style.left = Math.min(window.innerWidth - 320, evt.clientX + 14) + "px";
  tip.style.top = Math.min(window.innerHeight - 140, evt.clientY + 14) + "px";
}
function hideTip() { document.getElementById("svg-tooltip").style.display = "none"; }
function switchTab(paneId, btn) {
  document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
  document.getElementById(paneId).classList.add("active");
  if (btn) btn.classList.add("active");current=paneId;renderActive();
}

function medianArr(arr) {
  if (!arr.length) return 0;
  const s = [...arr].sort((a,b)=>a-b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m-1] + s[m]) / 2;
}

// ==================== KPIs ====================
function renderKPIs() {
  const master = getScopedMaster();
  const ccs = new Set(master.map(e => e.credit_code));
  const total = master.length;
  const distCnt = new Set(master.map(e => e.district)).size;
  const qualCnt = DB.qualifications.filter(q => ccs.has(q.credit_code)).length;
  const lgChamp = master.filter(e => e.highest_tier === "专精特新“小巨人”企业" || e.highest_tier === "制造业单项冠军企业").length;
  const highAll = master.filter(e => HIGH_TIERS.has(e.highest_tier)).length;
  const pats = master.filter(e=>e.hasPat).map(e => e.invention_patents);
  const rd=master.filter(e=>e.hasRD);
  const patSum = pats.reduce((a,b)=>a+b, 0);
  const patMean = pats.length ? (patSum / pats.length).toFixed(1) : "0.0";
  const patMed = medianArr(pats).toFixed(1);
  const avgRd = rd.length ? (rd.reduce((s,e)=>s+e.rd_personnel_ratio_pct,0)/rd.length).toFixed(1) : "—";
  const edgeCnt = DB.supplyEdges.filter(ed => ccs.has(ed.upstream_credit_code) && ccs.has(ed.downstream_credit_code)).length;

  const cards = [
    {lbl:`模拟主体 (${pureSmeOnly?'纯中小企业口径':'全产业链口径'})`, val:`${total} 家`, sub:`覆盖北京市 ${distCnt} 个行政区/经开区`},
    {lbl:"梯度资质认定总记录", val:`${qualCnt} 条`, sub:"历史记录允许多重身份"},
    {lbl:"国家级小巨人+单项冠军", val:`${lgChamp} 家`, sub:`高阶主体占比 ${(highAll/Math.max(total,1)*100).toFixed(1)}%`},
    {lbl:"发明专利总储备 (均值/中位数)", val:`${patSum.toLocaleString()} 项`, sub:`户均 ${patMean} 项 ｜ 中位数 ${patMed} 项`},
    {lbl:"平均研发人员密度", val:`${avgRd}%`, sub:"已披露或填报 "+rd.length+" 家"},
    {lbl:"口径内上下游模拟关联边", val:`${edgeCnt} 条`, sub:`全库总计 ${DB.supplyEdges.length} 条有向赋能边`}
  ];
  document.getElementById("kpi-strip").innerHTML = cards.map(c => `
    <div class="kpi-card"><div class="kpi-lbl">${c.lbl}</div><div class="kpi-val">${c.val}</div><div class="kpi-sub">${c.sub}</div></div>
  `).join("");
}

// ==================== Tab 1: Regional, Segment, Type, Sankey, LQ & HHI ====================
function scopedTaxonomy() {
  const layer = document.getElementById("g-layer").value;
  return DB.taxonomy.filter(t => !layer || t.chain_layer === layer);
}

function renderThreeDistributions() {
  const master = getScopedMaster();
  const ccs = new Set(master.map(e => e.credit_code));

  // 1. Regional Distribution (12 Districts)
  const dMap = {}, dHigh = {};
  master.forEach(e => {
    dMap[e.district] = (dMap[e.district]||0) + 1;
    if (HIGH_TIERS.has(e.highest_tier)) dHigh[e.district] = (dHigh[e.district]||0) + 1;
  });
  const dOrder = Object.keys(dMap).sort((a,b)=>dMap[b]-dMap[a]);
  const maxD = Math.max(...Object.values(dMap), 1);
  document.getElementById("regional-dist-box").innerHTML = dOrder.map(d => {
    const tot = dMap[d], hi = dHigh[d] || 0;
    return `<div style="margin-bottom:6.5px;cursor:pointer;" onclick="drillToDirectory('${d}','')">
      <div style="display:flex;justify-content:space-between;font-size:11.5px;">
        <span><b>${d}</b></span><span style="color:var(--muted);">共 <b>${tot}</b> 家 (高阶 ${hi} 家)</span>
      </div>
      <div style="background:#F1F5F9;height:9px;border-radius:4px;position:relative;overflow:hidden;">
        <div style="width:${(tot/maxD*100).toFixed(1)}%;height:100%;background:#1B365D;"></div>
        <div style="position:absolute;left:0;top:0;width:${(hi/maxD*100).toFixed(1)}%;height:100%;background:#0D9488;"></div>
      </div>
    </div>`;
  }).join("");

  // 2. Chain Segment Distribution (12 Segments: Main + Cross-domain)
  const segMain = {}, segCross = {};
  scopedTaxonomy().forEach(t => { segMain[t.segment_code] = 0; segCross[t.segment_code] = 0; });
  master.forEach(e => { segMain[e.segment_code] = (segMain[e.segment_code]||0) + 1; });
  DB.chainMappings.forEach(m => { if (m.role_type !== "主环节" && ccs.has(m.credit_code)) segCross[m.segment_code] = (segCross[m.segment_code]||0) + 1; });
  const maxSeg = Math.max(...scopedTaxonomy().map(t => (segMain[t.segment_code]||0) + (segCross[t.segment_code]||0)), 1);
  const layerColors = {"基础支撑层":"#1E40AF", "关键技术层":"#0F766E", "行业应用层":"#B45309"};

  document.getElementById("segment-dist-box").innerHTML = scopedTaxonomy().map(t => {
    const mCnt = segMain[t.segment_code]||0, cCnt = segCross[t.segment_code]||0;
    const col = layerColors[t.chain_layer] || "#1B365D";
    return `<div style="margin-bottom:6.5px;cursor:pointer;" onclick="drillToDirectory('','${t.segment_code}')">
      <div style="display:flex;justify-content:space-between;font-size:11px;">
        <span><b>${t.segment_code}</b> ${t.segment_name}</span><span style="color:var(--muted);">主 <b>${mCnt}</b> + 跨界 ${cCnt}</span>
      </div>
      <div style="display:flex;background:#F1F5F9;height:9px;border-radius:4px;overflow:hidden;">
        <div style="width:${(mCnt/maxSeg*100).toFixed(1)}%;background:${col};"></div>
        <div style="width:${(cCnt/maxSeg*100).toFixed(1)}%;background:#93C5FD;"></div>
      </div>
    </div>`;
  }).join("");

  // 3. Entity Type Stock vs Positive-Pyramid Historical Funnel
  const curr = {}, hist = {};
  TIER_ORDER.forEach(t => { curr[t] = 0; hist[t] = 0; });
  master.forEach(e => { curr[e.highest_tier] = (curr[e.highest_tier]||0) + 1; });
  DB.qualifications.filter(q => ccs.has(q.credit_code)).forEach(q => { hist[q.qualification_type] = (hist[q.qualification_type]||0) + 1; });
  $("identity-totals").textContent=`当前 ${ccs.size} 家 · 历史 ${Object.values(hist).reduce((a,b)=>a+b,0)} 家次，点击按当前身份筛选`;
  const maxT = Math.max(...Object.values(hist), ...Object.values(curr), 1);

  document.getElementById("tier-bar-box").innerHTML = TIER_ORDER.map(t => {
    const cv = curr[t]||0, hv = hist[t]||0;
    return `<div style="margin-bottom:9px;cursor:pointer;" onclick="drillToTier('${t}')">
      <div style="display:flex;justify-content:space-between;font-size:11.5px;margin-bottom:2px;">
        <span style="font-weight:600;">${t}</span>
        <span style="color:var(--muted);">当前 <b>${cv}</b> 家 ｜ 累计认定 <b>${hv}</b> 家次</span>
      </div>
      <div style="display:flex;flex-direction:column;gap:2.5px;background:#F1F5F9;padding:3px;border-radius:4px;">
        <div style="height:7px;width:${Math.max(2, cv/maxT*100).toFixed(1)}%;background:#1B365D;border-radius:2px;"></div>
        <div style="height:7px;width:${Math.max(2, hv/maxT*100).toFixed(1)}%;background:#60A5FA;border-radius:2px;"></div>
      </div>
    </div>`;
  }).join("");
}

function renderSankey() {
  const master = getScopedMaster();
  if (!master.length) { document.getElementById("sankey-box").innerHTML = ""; return; }
  const distCounts = {};
  master.forEach(e => { distCounts[e.district] = (distCounts[e.district]||0) + 1; });
  const districts = Object.keys(distCounts).sort((a,b) => distCounts[b] - distCounts[a]);
  const layers = ["基础支撑层", "关键技术层", "行业应用层"].filter(l => master.some(e => e.chain_layer === l));
  const tiers = TIER_ORDER.filter(t => master.some(e => e.highest_tier === t));

  const W = 1080, H = 305, padY = 14, nodeW = 16;
  const colX = [95, 500, 880];
  const total = Math.max(master.length, 1);

  function layoutCol(names, countFn, colIdx, palette) {
    const availH = H - 2*padY - Math.max(0, names.length - 1)*6;
    let curY = padY;
    const map = {};
    names.forEach((n, idx) => {
      const cnt = countFn(n);
      const h = Math.max(8, (cnt / total) * availH);
      map[n] = {name:n, cnt, x:colX[colIdx], y:curY, h, inY:curY, outY:curY, color:palette[idx % palette.length]};
      curY += h + 6;
    });
    return map;
  }

  const cDist = layoutCol(districts, n => distCounts[n], 0, ["#1B365D","#2563EB","#0D9488","#3B82F6","#6366F1","#0284C7","#059669","#D97706","#64748B","#94A3B8"]);
  const cLayer = layoutCol(layers, n => master.filter(e => e.chain_layer===n).length, 1, ["#1E40AF","#0F766E","#B45309"]);
  const cTier = layoutCol(tiers, n => master.filter(e => e.highest_tier===n).length, 2, ["#94A3B8","#60A5FA","#3B82F6","#0D9488","#D97706","#1B365D"]);

  const l1 = {}, l2 = {};
  master.forEach(e => {
    l1[e.district+"||"+e.chain_layer] = (l1[e.district+"||"+e.chain_layer]||0) + 1;
    l2[e.chain_layer+"||"+e.highest_tier] = (l2[e.chain_layer+"||"+e.highest_tier]||0) + 1;
  });

  let paths = "";
  Object.entries(l1).forEach(([k,v]) => {
    const [d,l] = k.split("||"); const s = cDist[d], t = cLayer[l]; if(!s||!t) return;
    const th1 = Math.max(1.5, (v/s.cnt)*s.h), th2 = Math.max(1.5, (v/t.cnt)*t.h);
    const y0 = s.outY + th1/2, y1 = t.inY + th2/2; s.outY += th1; t.inY += th2;
    const x0 = s.x + nodeW, x1 = t.x, mx = (x0+x1)/2;
    paths += `<path d="M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1}" stroke="${s.color}" stroke-width="${Math.max(1.8,(th1+th2)/2)}" stroke-opacity="0.26" fill="none"
      onmousemove="showTip(event,'<b>${d} → ${l}</b><br>企业数：${v} 家')" onmouseout="hideTip()" onmouseover="this.setAttribute('stroke-opacity','0.7')" onmouseleave="this.setAttribute('stroke-opacity','0.26')"/>`;
  });
  Object.entries(l2).forEach(([k,v]) => {
    const [l,tr] = k.split("||"); const s = cLayer[l], t = cTier[tr]; if(!s||!t) return;
    const th1 = Math.max(1.5, (v/s.cnt)*s.h), th2 = Math.max(1.5, (v/t.cnt)*t.h);
    const y0 = s.outY + th1/2, y1 = t.inY + th2/2; s.outY += th1; t.inY += th2;
    const x0 = s.x + nodeW, x1 = t.x, mx = (x0+x1)/2;
    paths += `<path d="M${x0},${y0} C${mx},${y0} ${mx},${y1} ${x1},${y1}" stroke="${s.color}" stroke-width="${Math.max(1.8,(th1+th2)/2)}" stroke-opacity="0.26" fill="none"
      onmousemove="showTip(event,'<b>${l} → ${tr}</b><br>企业数：${v} 家')" onmouseout="hideTip()" onmouseover="this.setAttribute('stroke-opacity','0.7')" onmouseleave="this.setAttribute('stroke-opacity','0.26')"/>`;
  });

  let rects = "";
  [cDist, cLayer, cTier].forEach((grp, idx) => {
    Object.values(grp).forEach(n => {
      const lx = idx===0 ? n.x-6 : (idx===1 ? n.x+nodeW/2 : n.x+nodeW+6);
      const anc = idx===0 ? "end" : (idx===1 ? "middle" : "start");
      const ly = idx===1 ? Math.max(11, n.y-3) : (n.y+n.h/2+3.5);
      rects += `<rect x="${n.x}" y="${n.y}" width="${nodeW}" height="${n.h}" rx="3" fill="${n.color}"/><text x="${lx}" y="${ly}" text-anchor="${anc}" font-size="10.5" font-weight="600" fill="#1E293B">${n.name}(${n.cnt})</text>`;
    });
  });
  document.getElementById("sankey-box").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-height:300px;">${paths}${rects}</svg>`;
}

function computeSpatialLQHHI() {
  const taxonomy = scopedTaxonomy();
  const master = getScopedMaster();
  const total = Math.max(master.length, 1);
  const dTot = {}, sTot = {}, mat = {};
  taxonomy.forEach(t => { sTot[t.segment_code] = 0; });
  master.forEach(e => {
    dTot[e.district] = (dTot[e.district]||0) + 1;
    sTot[e.segment_code] = (sTot[e.segment_code]||0) + 1;
    mat[e.district+"||"+e.segment_code] = (mat[e.district+"||"+e.segment_code]||0) + 1;
  });
  const districts = Object.keys(dTot).sort((a,b)=>dTot[b]-dTot[a]);
  const lqVals = {}, poles = [];
  districts.forEach(d => {
    taxonomy.forEach(t => {
      const cnt = mat[d+"||"+t.segment_code] || 0;
      const lq = (sTot[t.segment_code] > 0) ? ((cnt / dTot[d]) / (sTot[t.segment_code] / total)) : null;
      lqVals[d+"||"+t.segment_code] = {cnt, lq};
      if (cnt >= 2 && lq >= 1.25) poles.push({district:d, segCode:t.segment_code, segName:t.segment_name, cnt, lq});
    });
  });
  poles.sort((a,b)=>b.lq - a.lq || b.cnt - a.cnt);

  const hhiRows = taxonomy.map(t => {
    const st = sTot[t.segment_code] || 0;
    let hhi = 0, topD = "-", topSh = 0, leaders=[], squares=0, smallest=Infinity, largest=0;
    if (st > 0) {
      districts.forEach(d => {
        const c = mat[d+"||"+t.segment_code] || 0;
        const sh = c / st;
        hhi += sh * sh;
        squares+=c*c;
        if(c>0)smallest=Math.min(smallest,c);
        largest=Math.max(largest,c);
        if (sh > topSh) { topSh = sh; leaders = [d]; }
        else if (sh === topSh && sh > 0) leaders.push(d);
      });
    }
    if(leaders.length)topD=leaders.sort().join("、");
    const band=(s,n)=>100*s>=52*n*n?"高度集中":100*s>=30*n*n?"中度集中":"相对分散";
    const pat=st<2||districts.length<2?"不足以比较":band(squares,st);
    let influence="样本不足",loo_low=null,loo_high=null;
    if(st>=3&&districts.length>=2){
      const a=squares-2*largest+1,b=squares-2*smallest+1,n=st-1;
      loo_low=a/(n*n);loo_high=b/(n*n);
      influence=band(a,n)===pat&&band(b,n)===pat?"档位不变":"可能变档";
    }
    const cr4 = st > 0 ? +(districts.map(d => (mat[d+"||"+t.segment_code]||0) / st).sort((a,b)=>b-a).slice(0,4).reduce((a,b)=>a+b,0)*100).toFixed(1) : 0;
    return {code:t.segment_code, name:t.segment_name, cnt:st, hhi:+hhi.toFixed(3), cr4, topD, topSh:+(topSh*100).toFixed(1), pat,influence,loo_low,loo_high};
  });
  return {taxonomy, districts, dTot, lqVals, poles, hhiRows};
}

function renderLQAndHHI() {
  const mode = document.getElementById("lq-mode-sel").value;
  const {taxonomy, districts, dTot, lqVals, poles, hhiRows} = computeSpatialLQHHI();
  let ths = `<th>区域(合计)</th>` + taxonomy.map(t => `<th title="${t.segment_name}">${t.segment_code}<br><span style="font-weight:400;font-size:9.5px;">${t.segment_name.slice(0,5)}</span></th>`).join("");
  let trs = districts.map(d => {
    let tds = `<td style="font-weight:700;white-space:nowrap;">${d}(${dTot[d]})</td>`;
    taxonomy.forEach(t => {
      const {cnt, lq} = lqVals[d+"||"+t.segment_code];
      if (!cnt) {
        const value = lq === null ? "—" : "0.00";
        const text = mode === "cnt" ? "0家" : mode === "lq" ? value : value + "(0)";
        tds += `<td style="color:#52647a" title="${lq === null ? "所选范围无该环节样本" : "本区为零"}">${text}</td>`;
      }
      else {
        let bg = "#EFF6FF", fg = "#1E3A8A";
        if (lq >= 2.5) { bg = "#1B365D"; fg = "#fff"; }
        else if (lq >= 1.25) { bg = "#2563EB"; fg = "#fff"; }
        else if (lq >= 0.85) { bg = "#BFDBFE"; fg = "#1E3A8A"; }
        const txt = mode==="lq" ? lq.toFixed(2) : (mode==="cnt" ? `${cnt}家` : `${lq.toFixed(2)}(${cnt})`);
        tds += `<td><div class="lq-cell" style="background:${bg};color:${fg};" onclick="drillToDirectory('${d}','${t.segment_code}')" title="${d}·${t.segment_name}: ${cnt}家, LQ=${lq.toFixed(2)}">${txt}</div></td>`;
      }
    });
    return `<tr>${tds}</tr>`;
  }).join("");
  document.getElementById("lq-matrix-box").innerHTML = `<table class="data-tbl lq-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
  document.getElementById("lq-poles-box").innerHTML = districts.length<2?"当前范围不足两个区域，不能据此比较区际集聚。":`<span style="font-size:11.5px;font-weight:700;color:var(--navy);align-self:center;">📌 特色专业化集聚极 (≥2家且LQ≥1.25)：</span>` +
    poles.slice(0,6).map(p => `<div class="pole-card"><b>${p.district}·${p.segName}</b> (LQ=<b>${p.lq.toFixed(2)}</b>, ${p.cnt}家)</div>`).join("");

  document.getElementById("hhi-table-box").innerHTML = `<p>固定当前区域范围，逐户剔除本环节一家企业，按未舍入的 HHI 检查是否跨过 0.30 或 0.52（同时展示前四区集中度 CR4）。少于两区或环节不足三家时不判断稳定性。</p><table class="data-tbl">
    <thead><tr><th>环节</th><th>企业数</th><th>空间HHI</th><th>CR4</th><th>首位区(各自占比)</th><th>集中度</th><th>剔除一家</th></tr></thead>
    <tbody>${hhiRows.map(r => `<tr class="clickable-row" onclick="drillToDirectory('','${r.code}')">
      <td><b>${r.code}</b> ${r.name.slice(0,8)}</td><td>${r.cnt}</td><td><b>${r.cnt?r.hhi:"—"}</b></td><td>${r.cnt?r.cr4+"%":"—"}</td><td>${r.cnt?r.topD+"("+r.topSh+"%)":"—"}</td>
      <td><span class="badge ${r.pat==='高度集中'?'b-navy':(r.pat==='中度集中'?'b-blue':'')}">${r.pat}</span></td>
      <td><span class="${r.influence==='可能变档'?'badge b-amber':''}">${r.influence}</span>
      ${r.loo_low===null?'':'<br>'+r.loo_low.toFixed(3)+'–'+r.loo_high.toFixed(3)}</td>
    </tr>`).join("")}</tbody></table>`;
}

function drillToDirectory(dist, segCode) {resetDirFilters();
  document.getElementById("f-dist").value = dist || "";
  document.getElementById("f-seg").value = segCode || "";
  renderDirectory();
  switchTab("tab-dir", document.querySelectorAll(".tab-btn")[5]);
}
function drillToTier(tierName) {resetDirFilters();
  document.getElementById("f-tier").value = tierName || "";
  renderDirectory();
  switchTab("tab-dir", document.querySelectorAll(".tab-btn")[5]);
}

// ==================== Tab 2: 5D Monte Carlo Weak-Link Assessment ====================
function sampleGamma(shape, rngFn) {
  if (shape < 1) return sampleGamma(shape + 1, rngFn) * Math.pow(rngFn(), 1 / shape);
  const d = shape - 1/3, c = 1 / Math.sqrt(9 * d);
  while (true) {
    let x, v;
    do {
      const u1 = Math.max(1e-9, rngFn()), u2 = rngFn();
      x = Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
      v = 1 + c * x;
    } while (v <= 0);
    v = v * v * v;
    const u = rngFn();
    if (u < 1 - 0.0331 * x * x * x * x) return d * v;
    if (Math.log(u) < 0.5 * x * x + d * (1 - v + Math.log(v))) return d * v;
  }
}

function computeWeakLinksMC() {
  const master = getScopedMaster();
  const ccs = new Set(master.map(e => e.credit_code));
  const coupled = new Set();
  DB.supplyEdges.forEach(ed => {
    if (ccs.has(ed.upstream_credit_code) && ccs.has(ed.downstream_credit_code)) {
      coupled.add(ed.upstream_credit_code); coupled.add(ed.downstream_credit_code);
    }
  });

  const rows = DB.taxonomy.filter(seg=>master.some(e=>e.segment_code===seg.segment_code)).map(seg => {
    const sub = master.filter(e => e.segment_code === seg.segment_code);
    const crossCnt = DB.chainMappings.filter(m => m.segment_code === seg.segment_code && m.role_type !== "主环节" && ccs.has(m.credit_code)).length;
    const nm = sub.length;
    const nh = sub.filter(e => HIGH_TIERS.has(e.highest_tier)).length;
    const pats = sub.map(e => e.invention_patents);
    const medP = medianArr(pats);
    const meanP = nm ? pats.reduce((a,b)=>a+b,0)/nm : 0;
    const meanStd = nm ? sub.reduce((s,e)=>s+e.standards_count,0)/nm : 0;
    const meanAwd = nm ? sub.reduce((s,e)=>s+e.tech_awards_count,0)/nm : 0;
    const meanBid = nm ? sub.reduce((s,e)=>s+e.gov_bid_count,0)/nm : 0;
    const meanRd = nm ? sub.reduce((s,e)=>s+e.rd_personnel_ratio_pct,0)/nm : 0;
    const lcr = nm ? sub.filter(e => coupled.has(e.credit_code)).length / nm : 0;

    return {
      code: seg.segment_code, layer: seg.chain_layer, name: seg.segment_name,
      nm, crossCnt, nh, medP: +medP.toFixed(1), lcrPct: +(lcr*100).toFixed(1),
      rep: sub.slice(0,3).map(e=>e.short_name).join("、") || "暂无",
      rawS: nm + 0.30 * crossCnt,
      rawH: 0.55 * nh + 0.45 * ((nm ? nh/nm : 0) * 6.0),
      rawI: 0.40 * Math.log1p(medP) + 0.30 * Math.log1p(meanP) + 0.30 * Math.log1p(meanStd * 1.5 + meanAwd),
      rawC: 0.55 * Math.log1p(meanBid) + 0.45 * (meanRd / 25.0),
      rawT: lcr
    };
  });

  ["rawS","rawH","rawI","rawC","rawT"].forEach((rk, di) => {
    const vals = rows.map(r => r[rk]);
    const mn = Math.min(...vals), mx = Math.max(...vals);
    const nk = ["S","H","I","C","T"][di];
    rows.forEach(r => { r[nk] = (mx - mn < 1e-9) ? 0.5 : (r[rk]-mn)/(mx-mn); });
  });

  const rw = [1,2,3,4,5].map(i => Number(document.getElementById(`sl-w${i}`).value));
  const wSum = rw.reduce((a,b)=>a+b, 0);
  if (!entropy && (!Number.isFinite(wSum) || wSum <= 0 || rw.some(v=>v<0))) throw Error("权重必须非负且和大于零");
  const w = entropy && rows.length ? entropyWeights(rows) : rw.map(v => v / wSum);

  // Deterministic PRNG for reproducible 1000-trial Dirichlet Monte Carlo
  let seed = 2026;
  const rng = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return (seed + 0.5) / 4294967296; };

  const TRIALS = 1000;
  const mcScores = rows.map(() => new Float64Array(TRIALS));
  const top3Hits = new Int32Array(rows.length);

  for (let t = 0; t < TRIALS; t++) {
    const g = w.map(wi => wi>0 ? sampleGamma(Math.max(0.4, wi * 20.0), rng) : 0);
    const gs = g.reduce((a,b)=>a+b, 0);
    const wt = g.map(v => v / gs);
    const trialV = new Float64Array(rows.length);
    for (let i = 0; i < rows.length; i++) {
      const r = rows[i];
      const v = (1 - (wt[0]*r.S + wt[1]*r.H + wt[2]*r.I + wt[3]*r.C + wt[4]*r.T)) * 100;
      mcScores[i][t] = v; trialV[i] = v;
    }
    const sorted = [...trialV].sort((a,b)=>b-a);
    const thresh = sorted[Math.min(2, sorted.length-1)];
    for (let i = 0; i < rows.length; i++) if (trialV[i] >= thresh - 1e-9) top3Hits[i]++;
  }

  rows.forEach((r, i) => {
    const h = w[0]*r.S + w[1]*r.H + w[2]*r.I + w[3]*r.C + w[4]*r.T;
    r.vuln = +((1 - h) * 100).toFixed(1);
    r.health = +(h * 100).toFixed(1);
    const arr = [...mcScores[i]].sort((a,b)=>a-b);
    const pct=p=>{let x=p*(TRIALS-1),j=Math.floor(x);return +(arr[j]+(x-j)*(arr[j+1]-arr[j])).toFixed(1)}; r.ciLo=pct(.05);
    r.ciHi=pct(.95);
    r.top3Prob = +(top3Hits[i] / TRIALS * 100).toFixed(1);
  });

  rows.sort((a,b) => b.vuln - a.vuln || a.code.localeCompare(b.code));
  rows.forEach((r, idx) => {
    r.rank = idx && rows[idx-1].vuln === r.vuln ? rows[idx-1].rank : idx + 1;
    if (rows.length<=3 || r.nm<3) { r.tag="样本不足";r.cls="b-amber";r.action="先补采样本"; } else if (r.top3Prob >= 65) {
      r.tag = "优先核查(权重稳健Top3)"; r.cls = "b-red";
      r.action = "补核主环节企业及配套关系，排查样本覆盖偏差";
    } else if (r.rank <= 4 || r.top3Prob >= 25) {
      r.tag = "结构敏感潜在薄弱"; r.cls = "b-amber";
      r.action = "加大算力券/语料券与市级AI基金接力投资，加速腰部科小与创新型主体向专精特新跃迁";
    } else if (r.health >= 62) {
      r.tag = "样本内相对领先"; r.cls = "b-green";
      r.action = "发挥链主与单项冠军外溢效应，牵头组建跨区创新联合体与国家标准研制工作组";
    } else {
      r.tag = "稳健成长协同环节"; r.cls = "b-blue";
      r.action = "开放首版次/首台(套)政采示范场景，辅导专精特新补齐市级研发机构与标准研制短板";
    }
  });
  return {rows, w};
}

function resetEntropyWeights() {
  entropy=true; [22,23,26,20,9].forEach((v,i) => { document.getElementById(`sl-w${i+1}`).value = v; });
  renderWeakLinks();
}
function applyWeakPreset(w1, w2, w3, w4, w5) {
  entropy = false;
  [w1, w2, w3, w4, w5].forEach((v, i) => {
    const el = document.getElementById(`sl-w${i+1}`);
    if (el) el.value = String(v);
  });
  renderWeakLinks();
}

function renderWeakLinks() {
  const {rows, w} = computeWeakLinksMC();
  w.forEach((wi, i) => { document.getElementById(`lbl-w${i+1}`).textContent = wi.toFixed(2); });

  // Chart 1: Dual-Axis Bar + 90% CI Error Bars + Top3 Robustness Line
  const W = 580, H = 315, pL = 42, pR = 42, pT = 22, pB = 64;
  const pw = W - pL - pR, ph = H - pT - pB;
  const stepX = pw / rows.length;
  let barsSvg = "", linePts = [];

  rows.forEach((r, i) => {
    const cx = pL + stepX * (i + 0.5);
    const yVal = pT + (1 - r.vuln/100) * ph;
    const yLo = pT + (1 - r.ciLo/100) * ph;
    const yHi = pT + (1 - r.ciHi/100) * ph;
    const yProb = pT + (1 - r.top3Prob/100) * ph;
    linePts.push(`${cx},${yProb}`);
    const col = r.tag === "样本不足" ? "#64748B" : r.top3Prob >= 65 ? "#DC2626" : (r.top3Prob >= 25 ? "#D97706" : "#1B365D");
    barsSvg += `<g style="cursor:pointer" onclick="drillToDirectory('','${r.code}')"
      onmousemove="showTip(event,'<b>${r.code} ${r.name}</b><br>五维薄弱分：<b>${r.vuln}</b> [扰动区间: ${r.ciLo}~${r.ciHi}]<br>1000次权重扰动Top-3稳健率：<b>${r.top3Prob}%</b><br>本地链上耦合率：${r.lcrPct}%')" onmouseout="hideTip()">
      <rect x="${cx-11}" y="${yVal}" width="22" height="${pT+ph-yVal}" fill="${col}" opacity="0.86" rx="2"/>
      <line x1="${cx}" y1="${yHi}" x2="${cx}" y2="${yLo}" stroke="#0F172A" stroke-width="1.5"/>
      <line x1="${cx-4}" y1="${yHi}" x2="${cx+4}" y2="${yHi}" stroke="#0F172A" stroke-width="1.5"/>
      <line x1="${cx-4}" y1="${yLo}" x2="${cx+4}" y2="${yLo}" stroke="#0F172A" stroke-width="1.5"/>
      <text x="${cx}" y="${pT+ph+13}" transform="rotate(-28 ${cx},${pT+ph+13})" text-anchor="end" font-size="9.5" fill="#1E293B" font-weight="600">${r.code} ${r.name.slice(0,4)}</text>
    </g>`;
  });
  const polyLine = `<polyline points="${linePts.join(" ")}" fill="none" stroke="#059669" stroke-width="2.2"/>` +
    linePts.map(pt => { const [x,y] = pt.split(","); return `<circle cx="${x}" cy="${y}" r="3.2" fill="#059669"/>`; }).join("");

  document.getElementById("weak-mc-svg").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;background:#FAFCFF;border:1px solid var(--border-light);border-radius:7px;">
    <rect x="${pL}" y="${pT}" width="${pw}" height="${ph}" fill="none" stroke="#CBD5E1"/>
    ${barsSvg}${polyLine}
    <text x="${pL+6}" y="${pT+13}" font-size="10" fill="#1B365D" font-weight="700">柱+误差棒：薄弱分[扰动区间] ｜ 绿线：Top-3薄弱上榜率(%)</text>
  </svg>`;

  // Chart 2: 4-Quadrant Bubble
  const midX = pL + 0.45 * pw, midY = pT + 0.55 * ph;
  let bubs = "";
  rows.forEach(r => {
    const cx = pL + r.S * pw, cy = pT + (1 - r.H) * ph;
    const rad = Math.max(8, Math.min(21, 7 + Math.sqrt(r.medP) * 0.8));
    const fill = r.tag === "样本不足" ? "#64748B" : r.top3Prob >= 65 ? "#DC2626" : (r.health >= 62 ? "#16A34A" : "#D97706");
    bubs += `<g style="cursor:pointer" onclick="drillToDirectory('','${r.code}')"
      onmousemove="showTip(event,'<b>${r.code} ${r.name}</b><br>主环节：${r.nm}家 | 高阶：${r.nh}家<br>专利中位数：${r.medP}项 | 薄弱分：${r.vuln}')" onmouseout="hideTip()">
      <circle cx="${cx}" cy="${cy}" r="${rad}" fill="${fill}" fill-opacity="0.75" stroke="#fff" stroke-width="1.4"/>
      <text x="${cx}" y="${cy-rad-3}" text-anchor="middle" font-size="9.5" font-weight="600" fill="#1E293B">${r.name.slice(0,6)}</text>
    </g>`;
  });
  document.getElementById("weak-quad-svg").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;background:#FAFCFF;border:1px solid var(--border-light);border-radius:7px;">
    <rect x="${pL}" y="${midY}" width="${midX-pL}" height="${pT+ph-midY}" fill="#FEF2F2" opacity="0.7"/>
    <rect x="${midX}" y="${pT}" width="${pL+pw-midX}" height="${midY-pT}" fill="#ECFDF5" opacity="0.7"/>
    <line x1="${midX}" y1="${pT}" x2="${midX}" y2="${pT+ph}" stroke="#94A3B8" stroke-dasharray="4,4"/>
    <line x1="${pL}" y1="${midY}" x2="${pL+pw}" y2="${midY}" stroke="#94A3B8" stroke-dasharray="4,4"/>
    <rect x="${pL}" y="${pT}" width="${pw}" height="${ph}" fill="none" stroke="#CBD5E1"/>
    <text x="${pL+8}" y="${pT+ph-8}" font-size="10" fill="#B91C1C" font-weight="700">左下：样本规模与高阶密度较低</text>
    <text x="${pL+pw-8}" y="${pT+14}" text-anchor="end" font-size="10" fill="#15803D" font-weight="700">右上：样本内两项相对较高</text>
    <text x="${pL+pw/2}" y="${H-14}" text-anchor="middle" font-size="11" fill="#334155" font-weight="600">企业规模度 S_k →</text>
    ${bubs}
  </svg>`;

  document.getElementById("weak-table-box").innerHTML = `<table class="data-tbl">
    <thead><tr><th>排序</th><th>细分环节</th><th>主环节/跨界</th><th>高阶主体</th><th>专利中位</th><th>本地耦合率</th><th>薄弱分 [扰动区间]</th><th>Top3稳健率</th><th>定性</th><th>强链补链建议</th></tr></thead>
    <tbody>${rows.map(r => `<tr class="clickable-row" onclick="drillToDirectory('','${r.code}')">
      <td><b>TOP ${r.rank}</b></td><td><b>${r.code}</b> ${r.name}</td><td>${r.nm}家 (+${r.crossCnt})</td><td>${r.nh}家</td>
      <td>${r.medP}项</td><td>${r.lcrPct}%</td><td><b>${r.vuln}</b> <span style="color:var(--subtle);font-size:11px;">[${r.ciLo}-${r.ciHi}]</span></td>
      <td><b>${r.top3Prob}%</b></td><td><span class="badge ${r.cls}">${r.tag}</span></td><td style="font-size:11px;color:var(--muted);">${r.action}</td>
    </tr>`).join("")}</tbody></table>`;
  if (typeof renderWeakActionList === "function") renderWeakActionList();
}

// ==================== Tab 3: Multi-Enterprise 6D Radar PK Arena ====================
function presetCode(all,name) {
  const hits=all.filter(e=>e.short_name===name);
  return hits.length===1 ? hits[0].credit_code : "";
}
let manualPK = false;
function pkLabels(all) {
  const counts = new Map();
  const short = e => e.short_name + " · " + e.credit_code.slice(-4);
  for (const e of all) counts.set(short(e), (counts.get(short(e)) || 0) + 1);
  return e => counts.get(short(e)) === 1 ? short(e) : e.short_name + " · " + e.credit_code;
}
function initPKSelectors() {
  const all = getScopedMaster();
  const names = new Set(all.map(e => e.credit_code));
  const label = pkLabels(all);
  [1,2,3,4].forEach(idx => {
    const sel = document.getElementById(`pk-s${idx}`);
    const prev = manualPK ? sel.value : presetCode(all,pkNames[idx-1]);
    sel.onchange = () => { manualPK=true; renderPKArena(); };
    sel.innerHTML = `<option value="">-- 按信用代码选择 --</option>` +
      all.map(e => `<option value="${e.credit_code}">${label(e)}</option>`).join("");
    sel.value=names.has(prev) ? prev : "";
  });
}
function setPKPreset(arr) {
  manualPK = true;
  pkNames = arr;
  if(arr.some(n=>!presetCode(getScopedMaster(),n))) showToast("预设缺席或简称重名，请按代码选择");
  [1,2,3,4].forEach((idx, i) => { document.getElementById(`pk-s${idx}`).value = presetCode(getScopedMaster(),arr[i]); });
  renderPKArena();
}
function renderPKArena() {
  const all = getScopedMaster();
  const label = pkLabels(all);
  const picked = [...new Set([1,2,3,4].map(i => document.getElementById(`pk-s${i}`).value).filter(Boolean))];
  const ents = picked.map(n => all.find(e => e.credit_code === n)).filter(Boolean);
  if (!ents.length) { $("pk-table-box").innerHTML="";$("pk-radar-svg").textContent="当前范围无唯一匹配，请按信用代码选择";return; }

  const colors = ["#2563EB", "#DC2626", "#059669", "#D97706"];
  const dims = ["梯度资质能级", "专利与标准", "软著与商标", "研发人才密度", "政采活跃度", "科技奖项背书"];
  const tierMap = {"产业链龙头企业":96,"制造业单项冠军企业":94,"专精特新“小巨人”企业":88,"专精特新中小企业":75,"创新型中小企业":62,"科技型中小企业":54};

  const cx = 195, cy = 165, R = 112;
  const pt = (i, ratio) => {
    const a = -Math.PI/2 + i * 2 * Math.PI / 6;
    return [cx + R*ratio*Math.cos(a), cy + R*ratio*Math.sin(a)];
  };
  let grid = [0.25,0.5,0.75,1].map(r => `<polygon points="${[0,1,2,3,4,5].map(i=>pt(i,r).join(",")).join(" ")}" fill="none" stroke="#CBD5E1"/>`).join("");
  let axes = dims.map((d,i) => {
    const [x,y] = pt(i,1), [lx,ly] = pt(i,1.22);
    return `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#CBD5E1"/><text x="${lx}" y="${ly+4}" text-anchor="middle" font-size="11" font-weight="700" fill="#1E293B">${d}</text>`;
  }).join("");

  let polys = "", legend = "";
  ents.forEach((e, idx) => {
    const scores = [
      tierMap[e.highest_tier] || 65,
      Math.min(98, Math.round(24 + Math.log1p(e.invention_patents)*10 + e.standards_count*1.5)),
      Math.min(96, Math.round(22 + Math.log1p(e.software_copyrights + e.trademarks_count)*9.5)),
      Math.min(98, Math.round(e.rd_personnel_ratio_pct * 1.12)),
      Math.min(96, Math.round(24 + Math.log1p(e.gov_bid_count)*13.5)),
      Math.min(96, Math.round(35 + e.tech_awards_count*7))
    ];
    const col = colors[idx % colors.length];
    polys += `<polygon points="${scores.map((s,i)=>pt(i,s/100).join(",")).join(" ")}" fill="${col}" fill-opacity="0.14" stroke="${col}" stroke-width="2.2"/>`;
    legend += `<span style="font-size:12px;font-weight:700;color:${col};margin:0 8px;">● ${label(e)}${e.missingMetrics.length?"（含待核项，缺值按零估算）":""}</span>`;
  });

  document.getElementById("pk-radar-svg").innerHTML = `<div style="margin-bottom:4px;">${legend}</div><svg viewBox="0 0 390 330" style="width:100%;max-width:390px;">${grid}${axes}${polys}</svg>`;

  const observed=(e,k)=>e.missingMetrics.includes(k)?"待核":e[k];
  const metricRows = [
    ["统一社会信用代码", e => `<span style="font-family:monospace;font-size:11px;">${e.credit_code}</span>`],
    ["所属行政区 / 园区", e => `${e.district} · ${e.industrial_park}`],
    ["当前培育梯度身份", e => `<span class="badge b-navy">${e.highest_tier}</span>`],
    ["所属主产业链环节", e => `${e.segment_code} ${e.segment_name}`],
    ["有效发明专利 (项)", e => observed(e,"invention_patents"), true],
    ["软件著作权 / 注册商标", e => `${observed(e,"software_copyrights")} / ${observed(e,"trademarks_count")}`],
    ["参与国标/行标制定 (项)", e => observed(e,"standards_count"), true],
    ["省部级科技奖/典型案例", e => observed(e,"tech_awards_count"), true],
    ["研发人员占比 (%)", e => observed(e,"rd_personnel_ratio_pct"), true],
    ["政采与国央企中标 (次)", e => observed(e,"gov_bid_count"), true],
    ["资本阶段 / 成长信号", e => `${e.capital_stage} (${e.growth_signal})`],
    ["核心研发团队背景", e => e.core_team_tag]
  ];

  let trs = metricRows.map(([label, fn, isNum]) => {
    const vals = ents.map(fn);
    const maxV = isNum ? Math.max(...vals.filter(Number.isFinite)) : null;
    return `<tr><td style="font-weight:700;color:var(--navy);">${label}</td>` +
      ents.map((e, i) => {
        const v = vals[i];
        const best = isNum && v === maxV && maxV > 0;
        return `<td style="${best?'background:#ECFDF5;font-weight:800;color:#15803D;':''}">${v}${best?' 🏆':''}</td>`;
      }).join("") + `</tr>`;
  }).join("");

  document.getElementById("pk-table-box").innerHTML = `<table class="data-tbl">
    <thead><tr><th>六维12项核心对标要素</th>${ents.map(e=>`<th>${e.short_name}</th>`).join("")}</tr></thead>
    <tbody>${trs}</tbody></table>`;
}

// ==================== Tab 4: 16-Combination Pareto Policy Sandbox ====================
function renderSandbox() {
  const minPat = Number(document.getElementById("sl-sb-pat").value);
  const minRd = Number(document.getElementById("sl-sb-rd").value);
  const pA = document.getElementById("chk-pol-a").checked;
  const pB = document.getElementById("chk-pol-b").checked;
  const pC = document.getElementById("chk-pol-c").checked;
  const pD = document.getElementById("chk-pol-d").checked;
  document.getElementById("lbl-sb-pat").textContent = minPat + "项";
  document.getElementById("lbl-sb-rd").textContent = minRd + "%";

  const cands = getScopedMaster().filter(e => !HIGH_TIERS.has(e.highest_tier));
  function checkEnt(e, fa, fb, fc, fd) {
    const age = e.founded_year?2026 - Number(e.founded_year):-1;
    const c1 = age >= (fc ? 2 : 3);
    const c2 = (e.invention_patents + (fd ? 1 : 0)) >= minPat;
    const c3 = (e.has_municipal_rd_center === "是") || (fa && e.invention_patents >= 25);
    const c4 = (e.standards_count >= 1) || (fb && e.invention_patents >= 20 && e.rd_personnel_ratio_pct >= 50);
    const c5 = e.rd_personnel_ratio_pct >= minRd;
    const cTier = (e.highest_tier === "专精特新中小企业") || (fc && e.highest_tier === "创新型中小企业" && e.invention_patents >= 35);
    return e.hasPat && e.hasRD && c1 && c2 && c3 && c4 && c5 && cTier;
  }

  const baseCnt = cands.filter(e => checkEnt(e,false,false,false,false)).length;
  const simCnt = cands.filter(e => checkEnt(e,pA,pB,pC,pD)).length;

  // Exhaustive 2^4 = 16 combinations
  const singleG = {};
  const combos = [];
  for (let b = 0; b < 16; b++) {
    const fa = !!(b&1), fb = !!(b&2), fc = !!(b&4), fd = !!(b&8);
    const k = (fa?1:0)+(fb?1:0)+(fc?1:0)+(fd?1:0);
    const cnt = cands.filter(e => checkEnt(e,fa,fb,fc,fd)).length;
    if (k === 1) singleG[b] = cnt - baseCnt;
    combos.push({b, k, cnt, gain: cnt - baseCnt});
  }
  const selectedBits=Number(pA)+2*Number(pB)+4*Number(pC)+8*Number(pD);
  let maxSynergy = 0;
  const maxByK = {};
  combos.forEach(c => {
    maxByK[c.k] = Math.max(maxByK[c.k]||0, c.cnt);
    c.synergy=0;
    if (c.k >= 2) {
      let ind = 0;
      for (let i=0;i<4;i++) if (c.b & (1<<i)) ind += (singleG[1<<i]||0);
      c.synergy=c.gain-ind;
      maxSynergy = Math.max(maxSynergy, c.synergy);
    }
  });

  const selectedSynergy=combos[selectedBits].synergy;
  const deltaUnlock = simCnt - baseCnt;
  document.getElementById("sandbox-kpis").innerHTML = `
    <div class="kpi-card"><div class="kpi-lbl">后备中小企业池</div><div class="kpi-val">${cands.length} 家</div><div class="kpi-sub">不含已认定小巨人、冠军及龙头</div></div>
    <div class="kpi-card"><div class="kpi-lbl">无政策基准已达标</div><div class="kpi-val">${baseCnt} 家</div><div class="kpi-sub">固定基准（不随下方政策勾选变化）</div></div>
    <div class="kpi-card" style="border-left-color:#16A34A;"><div class="kpi-lbl">本次政策新增解锁</div><div class="kpi-val" style="color:#15803D;">+${deltaUnlock} 家</div><div class="kpi-sub">叠加基准后达标合计 <b>${simCnt} 家</b></div></div>
    <div class="kpi-card" style="border-left-color:#2563EB;"><div class="kpi-lbl">多政策协同增量</div><div class="kpi-val" style="color:#1D4ED8;">${selectedSynergy>=0?"+":""}${selectedSynergy} 家</div><div class="kpi-sub">组合净增超出各单项之和 · 16 组合最高 ${maxSynergy} 家</div></div>
  `;

  lastPolicy={combos,selectedSynergy,selectedBits,simCnt,baseCnt,candidates:cands.length};
  // Pareto SVG
  const W = 450, H = 205, pL = 42, pR = 22, pT = 22, bottomMargin = 34;
  const pw = W-pL-pR, ph = H-pT-bottomMargin;
  const minY = Math.max(0, baseCnt - 2), maxY = Math.max(baseCnt + 5, ...combos.map(c=>c.cnt)) + 2;
  const xOf = k => pL + (k / 4) * pw;
  const yOf = v => pT + (1 - (v - minY)/(maxY - minY)) * ph;

  const paretoPts = [0,1,2,3,4].filter(k=>!k||maxByK[k]>maxByK[k-1]).map(k => `${xOf(k)},${yOf(maxByK[k])}`);
  let dots = combos.map(c => {
    const isOpt = c.cnt === maxByK[c.k] && (!c.k||c.cnt>maxByK[c.k-1]);
    return `<circle cx="${xOf(c.k)}" cy="${yOf(c.cnt)}" r="${isOpt?5.5:3.8}" fill="${isOpt?'#16A34A':'#94A3B8'}"/>`;
  }).join("");
  let lbls = [0,1,2,3,4].map(k => `<text x="${xOf(k)}" y="${yOf(maxByK[k])-8}" text-anchor="middle" font-size="10" font-weight="700" fill="#166534">${maxByK[k]}家</text>
    <text x="${xOf(k)}" y="${H-10}" text-anchor="middle" font-size="10" fill="#334155">${k}项杠杆</text>`).join("");

  document.getElementById("pareto-svg").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;background:#FAFCFF;border:1px solid var(--border-light);border-radius:7px;">
    <rect x="${pL}" y="${pT}" width="${pw}" height="${ph}" fill="none" stroke="#CBD5E1"/>
    <polyline points="${paretoPts.join(" ")}" fill="none" stroke="#16A34A" stroke-width="2.2"/>
    ${dots}${lbls}
  </svg>`;

  const bnGroups = {
    "缺自建市级以上研发机构": cands.filter(e=>e.has_municipal_rd_center==="否"),
    "尚处科小/创新型(需逐级晋升)": cands.filter(e=>e.highest_tier!=="专精特新中小企业"),
    "尚未参与国标/行标制定": cands.filter(e=>!e.missingMetrics.includes("standards_count")&&e.standards_count<1),
    "成立未满3年": cands.filter(e=>e.founded_year>2023&&e.founded_year<=2026),
    "研发占比低于门槛": cands.filter(e=>e.hasRD&&e.rd_personnel_ratio_pct<minRd),
    "存在待核要素": cands.filter(e=>!e.hasRD||!e.hasPat||!e.founded_year||e.founded_year>2026||e.missingMetrics.includes("standards_count")||!["是","否"].includes(e.has_municipal_rd_center))
  };
  if (typeof window !== "undefined") window._lastBnGroups = bnGroups;
  const bn = Object.fromEntries(Object.entries(bnGroups).map(([k,arr])=>[k,arr.length]));
  const mxB = Math.max(...Object.values(bn), 1);
  if (activeBottleneckKey && !bnGroups[activeBottleneckKey]) activeBottleneckKey = null;
  document.getElementById("bottleneck-bars").innerHTML = Object.entries(bn).map(([k,v]) => {
    const isAct = activeBottleneckKey === k;
    return `<div class="bn-item${isAct?' active':''}" role="button" tabindex="0" onclick="selectBottleneck('${k}')" title="点击查看符合「${k}」的企业名单">
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;margin-bottom:3px;">
        <span>${isAct?'🔽 ':'▸ '}${k}</span>
        <span><b style="color:#B91C1C;">${v} 家</b> <small style="color:#2563EB;margin-left:4px">${v?'查看名单 →':'无'}</small></span>
      </div>
      <div style="background:#F1F5F9;height:8px;border-radius:4px;"><div style="height:100%;width:${(v/mxB*100).toFixed(1)}%;background:${isAct?'#B91C1C':'#EF4444'};border-radius:4px;"></div></div>
    </div>`;
  }).join("");

  const drillBox = document.getElementById("bottleneck-drill-box");
  const clearBtn = document.getElementById("bn-clear-btn");
  const tblTitle = document.getElementById("sandbox-table-title");
  const activeSet = activeBottleneckKey ? new Set((bnGroups[activeBottleneckKey]||[]).map(e=>e.credit_code)) : null;
  if (drillBox) {
    if (activeBottleneckKey) {
      const matched = bnGroups[activeBottleneckKey] || [];
      drillBox.innerHTML = `<div style="background:#FEF2F2;border:1px solid #FECACA;border-radius:7px;padding:9px 11px;font-size:12px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
          <b style="color:#991B1B;">🎯 【${escapeText(activeBottleneckKey)}】命中企业（${matched.length} 家 · 点击企业打开 360° 画像）</b>
          <button class="btn btn-sm btn-outline" onclick="selectBottleneck(null)">收起</button>
        </div>
        ${matched.length
          ? `<div style="display:flex;flex-wrap:wrap;gap:5px;max-height:140px;overflow-y:auto;">${matched.map(e=>`<button class="btn btn-sm btn-outline" style="padding:2px 7px;font-size:11.5px;background:#fff" onclick="openEnterpriseDrawer('${e.credit_code}')">${escapeText(e.short_name)}（${escapeText(e.district)}）</button>`).join("")}</div>`
          : `<div style="color:#64748b;">当前条件下没有存在「${escapeText(activeBottleneckKey)}」短板的企业。</div>`}
      </div>`;
    } else {
      drillBox.innerHTML = "";
    }
  }
  if (clearBtn) clearBtn.style.display = activeBottleneckKey ? "inline-flex" : "none";
  if (tblTitle) tblTitle.textContent = activeBottleneckKey
    ? `🎯 已按短板筛选【${activeBottleneckKey}】（${(bnGroups[activeBottleneckKey]||[]).length} 家 · 点击行打开 360° 画像）`
    : "后备重点企业逐户《冲刺“小巨人”差距诊断卡》（点击行查看 360° 画像）";

  const choices = combos.filter(c => (c.b & selectedBits) === selectedBits)
    .sort((a,b) => a.k-b.k || a.b-b.b);
  const diagList = cands.filter(e => !activeSet || activeSet.has(e.credit_code)).map(e => {
    const baseOk = checkEnt(e,false,false,false,false);
    const simOk = checkEnt(e,pA,pB,pC,pD);
    const gaps = [];
    if (!e.founded_year||e.founded_year>2026) gaps.push("成立年份待核");
    else if ((2026-e.founded_year) < (pC?2:3)) gaps.push("年限不足");
    if (!e.hasPat) gaps.push("专利待核");
    else if ((e.invention_patents+(pD?1:0)) < minPat) gaps.push("专利待补");
    if (!(e.has_municipal_rd_center==="是" || (pA && e.invention_patents>=25))) gaps.push(e.has_municipal_rd_center==="否"?"缺市级研发机构":"研发机构待核");
    if (!(e.standards_count>=1 || (pB && e.invention_patents>=20 && e.rd_personnel_ratio_pct>=50))) gaps.push(e.missingMetrics.includes("standards_count")?"标准待核":"缺国标/行标");
    if (!e.hasRD) gaps.push("研发占比待核");
    else if (e.rd_personnel_ratio_pct < minRd) gaps.push("研发占比待提");
    if (!(e.highest_tier==="专精特新中小企业" || (pC && e.highest_tier==="创新型中小企业" && e.invention_patents>=35))) gaps.push(`现为${e.highest_tier.slice(0,4)}`);
    const score = Math.min(100, +((6-gaps.length)*14.5 + Math.min(13, Math.log1p(e.invention_patents)*2.5)).toFixed(1));
    const best = choices.find(({b}) => checkEnt(e, !!(b&1), !!(b&2), !!(b&4), !!(b&8)));
    const minimum = best
      ? ([..."ABCD"].filter((_,j) => (best.b ^ selectedBits) & (1<<j)).join("+") || "已达标")
      : (gaps.some(g => g.includes("待核")) ? "待核" : "现有措施不足");
    return {...e, minimum, baseOk, simOk, unlocked:(!baseOk && simOk), gaps, score,
      probPct: Math.min(96, Math.max(12, Math.round(score * 0.92 + (simOk ? 10 : 0)))),
      pathHint: e.highest_tier === "专精特新中小企业" ? "专精特新 → 小巨人" : (e.highest_tier === "创新型中小企业" ? "创新型 → 专精特新 → 小巨人" : "科小 → 创新型 → 专精特新")
    };
  }).sort((a,b)=>(b.simOk-a.simOk)||(b.unlocked-a.unlocked)||(b.score-a.score));

  document.getElementById("sandbox-table-box").innerHTML = `<p>保留已选项，最少追加措施按模拟门槛计算。A 联合研发中心 · B 标准通道 · C 年限与梯度放宽 · D 专利预审。</p><table class="data-tbl">
    <thead><tr><th>企业及信用代码</th><th>最少追加</th><th>区域</th><th>当前梯度</th><th>细分环节</th><th>专利/标准</th><th>市级研发</th><th>升格概率与路径</th><th>达标诊断卡</th></tr></thead>
    <tbody>${diagList.map(r => `<tr data-code="${r.credit_code}" class="clickable-row" onclick="openEnterpriseDrawer('${r.credit_code}')">
      <td><b>${r.short_name}</b><br><small>${r.credit_code}</small></td><td class="minimum">${r.minimum}</td><td>${r.district}</td><td><span class="badge b-blue">${r.highest_tier.replace("中小企业","")}</span></td>
      <td>${r.segment_name.slice(0,9)}</td><td>${r.hasPat?r.invention_patents:"待核"}/${r.missingMetrics.includes("standards_count")?"待核":r.standards_count}</td>
      <td>${r.has_municipal_rd_center==="是"?'<span class="badge b-green">是</span>':r.has_municipal_rd_center==="否"?'<span class="badge b-red">否</span>':"待核"}</td>
      <td><b>${r.probPct}%</b><br><small style="color:#475569">${r.pathHint}</small></td>
      <td>${r.unlocked?'<span class="badge b-green">情景新增达标</span> ':(r.baseOk?'<span class="badge b-navy">现状全达标</span> ':'')}
        <span style="font-size:11px;color:${r.gaps.length?'#B45309':'#15803D'}">${r.gaps.length?r.gaps.join("；"):"硬门槛全满足"}</span></td>
    </tr>`).join("")}</tbody></table>`;
}

// ==================== Tab 5: Chain-Leader Ego Graph, Burt Structural Holes & Stress Test ====================
let activeBottleneckKey = null;
function selectBottleneck(key) {
  activeBottleneckKey = (key && activeBottleneckKey !== key) ? key : null;
  renderSandbox();
}

function initGraphSelectors() {
  const all = getScopedMaster();
  const egoSel = document.getElementById("ego-sel");
  const curEgo = egoSel.value;
  const degMap = {};
  (DB.supplyEdges || []).forEach(ed => {
    degMap[ed.upstream_credit_code] = (degMap[ed.upstream_credit_code] || 0) + 1;
    degMap[ed.downstream_credit_code] = (degMap[ed.downstream_credit_code] || 0) + 1;
  });
  const leaders = [...all].sort((a,b) => (degMap[b.credit_code]||0) - (degMap[a.credit_code]||0) || a.short_name.localeCompare(b.short_name));
  egoSel.innerHTML = `<option value="">全景视图：展示范围内企业与上下游关联网络</option>` +
    leaders.map(e => {
      const d = degMap[e.credit_code] || 0;
      return `<option value="${e.credit_code}">🎯 ${e.short_name}（${d ? d + "条关联" : "暂无配套边"} · ${e.chain_layer} · ${e.segment_name.slice(0,8)}）</option>`;
    }).join("");
  if ([...egoSel.options||[]].some(o => o.value === curEgo)) egoSel.value = curEgo;
  else egoSel.value = "";

  const opts = all.map(e => `<option value="${e.credit_code}">${e.short_name} · ${e.credit_code} (${e.segment_code})</option>`).join("");
  const upEl = document.getElementById("add-edge-up");
  const dnEl = document.getElementById("add-edge-dn");
  if (upEl) upEl.innerHTML = opts;
  if (dnEl) {
    dnEl.innerHTML = opts;
    if (all.length > 1) dnEl.selectedIndex = Math.min(13, all.length - 1);
  }
}

function openEdgeEditorModal(focusCC=null) {
  if (typeof requireRole === "function" && !requireRole("researcher", "维护上下游产业链关系")) return;
  initGraphSelectors();
  if (focusCC && $("add-edge-up")) $("add-edge-up").value = focusCC;
  switchEdgeModalTab("single");
  renderEdgeModalList();
  document.getElementById("edge-editor-modal")?.classList.add("open");
}
function closeEdgeEditorModal() {
  document.getElementById("edge-editor-modal")?.classList.remove("open");
}
function switchEdgeModalTab(tab) {
  const s = $("edge-tab-single"), b = $("edge-tab-batch");
  if (s) s.hidden = tab !== "single";
  if (b) b.hidden = tab !== "batch";
  $("edge-tab-btn-single")?.setAttribute("aria-pressed", String(tab === "single"));
  $("edge-tab-btn-batch")?.setAttribute("aria-pressed", String(tab === "batch"));
}
function renderEdgeModalList() {
  const box = $("edge-modal-list"); if (!box) return;
  const rows = [...(DB.supplyEdges || [])].slice(-25).reverse();
  box.innerHTML = rows.length ? `<table class="data-tbl">
    <thead><tr><th>上游企业</th><th>下游企业</th><th>关系描述</th><th>来源</th><th>操作</th></tr></thead>
    <tbody>${rows.map(ed => `<tr>
      <td><b>${escapeText(ed.upstream_short_name||ed.upstream_credit_code)}</b></td>
      <td><b>${escapeText(ed.downstream_short_name||ed.downstream_credit_code)}</b></td>
      <td>${escapeText(ed.relation_type||"")}</td>
      <td style="font-size:11px;color:#64748b">${escapeText(ed.evidence_source||"")}</td>
      <td><button class="btn btn-sm btn-outline" onclick="deleteSupplyEdgeOnline('${escapeText(ed.upstream_credit_code)}','${escapeText(ed.downstream_credit_code)}')">删除</button></td>
    </tr>`).join("")}</tbody></table>` : "<p style='padding:10px;color:#64748b'>暂无关联边</p>";
}
function deleteSupplyEdgeOnline(u, v) {
  if (typeof requireRole === "function" && !requireRole("researcher", "删除上下游关系")) return;
  const idx = DB.supplyEdges.findIndex(e => e.upstream_credit_code === u && e.downstream_credit_code === v);
  if (idx < 0) return;
  const removed = DB.supplyEdges.splice(idx, 1)[0];
  pushAudit("EDGE_DEL", u, `删除上下游关系: [${removed.upstream_short_name}] -> [${removed.downstream_short_name}]`);
  refreshAllViews();
  renderEdgeModalList();
  showToast(`已移除 [${removed.upstream_short_name} → ${removed.downstream_short_name}] 关联关系`);
}
function submitBatchEdgesModal() {
  if (typeof requireRole === "function" && !requireRole("researcher", "批量导入上下游关系")) return;
  const txt = ($("edge-batch-text")?.value || "").trim();
  if (!txt) { showToast("请先输入或上传上下游关系数据", true); return; }
  const fullMap = Object.fromEntries(getFullMaster().map(e => [e.credit_code, e]));
  let added = 0, updated = 0, skipped = 0;
  for (const rawLine of txt.split(/\r?\n/)) {
    const line = rawLine.trim(); if (!line || line.startsWith("upstream_")) continue;
    const parts = line.split(/[,\t，]+/).map(s => s.trim().replace(/^"|"$/g, ""));
    const [u, v, relRaw] = parts;
    const rel = relRaw || "产业链上下游配套";
    if (!u || !v || u === v || !fullMap[u] || !fullMap[v] || !safeField(rel)) { skipped++; continue; }
    const ex = DB.supplyEdges.find(e => e.upstream_credit_code === u && e.downstream_credit_code === v);
    if (ex) { ex.relation_type = rel; ex.evidence_source = "批量导入修订"; updated++; }
    else {
      DB.supplyEdges.push({
        edge_id: "E" + crypto.randomUUID(),
        upstream_credit_code: u, upstream_short_name: fullMap[u].short_name,
        downstream_credit_code: v, downstream_short_name: fullMap[v].short_name,
        relation_type: rel, dependency_weight: 0.85, evidence_source: "批量导入新增"
      });
      added++;
    }
  }
  if (added || updated) {
    pushAudit("EDGE_BATCH", "BATCH", `批量导入关系：新增 ${added} 条、更新 ${updated} 条、跳过 ${skipped} 条（保留全部已有关系）`);
    refreshAllViews();
    renderEdgeModalList();
  }
  const msg = `导入完成：新增 ${added} 条、更新 ${updated} 条、跳过 ${skipped} 条（原有关系已全部保留）。`;
  if ($("edge-batch-msg")) $("edge-batch-msg").textContent = msg;
  showToast(msg, !(added || updated));
}
function loadBatchEdgesCSV(evt) {
  const f = evt.target?.files?.[0]; if (!f) return;
  const r = new FileReader();
  r.onload = e => { if ($("edge-batch-text")) $("edge-batch-text").value = String(e.target.result || "").replace(/^\uFEFF/, ""); };
  r.readAsText(f, "utf-8");
  evt.target.value = "";
}
function downloadEdgeTemplateCSV() {
  const tpl = "\uFEFFupstream_credit_code,downstream_credit_code,relation_type\n91110108MA0044ED5J,91110108MA01KP2T5U,国产AI芯片算力适配\n";
  download(new Blob([tpl], {type:"text/csv;charset=utf-8;"}), "上下游关系批量导入模板.csv");
}

function addSupplyEdgeOnline() {
  if (typeof requireRole === "function" && !requireRole("researcher", "新增或修订上下游关系")) return;
  const u = document.getElementById("add-edge-up").value;
  const v = document.getElementById("add-edge-dn").value;
  const rel = document.getElementById("add-edge-rel").value.trim() || "技术与供应链配套";
  const wVal = Number(document.getElementById("add-edge-weight")?.value || 0.85);
  const weight = (wVal >= 0.1 && wVal <= 1) ? wVal : 0.85;
  if(!safeField(rel))return alert("关系含不支持的字符");
  if (!u || !v || u === v) { showToast("请选择两家不同的上下游企业！", true); return; }
  const all = getScopedMaster();
  const uEnt = all.find(x=>x.credit_code===u), vEnt = all.find(x=>x.credit_code===v);
  if(!uEnt || !vEnt || !verifyGB32100(u).ok || !verifyGB32100(v).ok) return showToast("请重新选择范围内的企业",true);
  if (!DB.supplyEdges.some(e => e.upstream_credit_code===u && e.downstream_credit_code===v)) {
    DB.supplyEdges.push({
      edge_id: "E" + crypto.randomUUID(),
      upstream_credit_code: u, upstream_short_name: uEnt.short_name,
      downstream_credit_code: v, downstream_short_name: vEnt.short_name,
      relation_type: rel, dependency_weight: weight, evidence_source: "研究员工作台在线新增"
    });
    pushAudit("EDGE_ADD", u, `新增上下游关联边: [${uEnt.short_name}] -> [${vEnt.short_name}] (${rel})`);
    refreshAllViews();
    renderEdgeModalList();
    showToast(`✅ 已新增 [${uEnt.short_name} → ${vEnt.short_name}] 关联关系，图谱已实时刷新`);
  } else {
    Object.assign(DB.supplyEdges.find(e=>e.upstream_credit_code===u&&e.downstream_credit_code===v),{relation_type:rel,dependency_weight:weight,evidence_source:"研究员修订"});
    pushAudit("EDGE_UPSERT",u,"修订关系 "+u+" 到 "+v+" "+rel);refreshAllViews();renderEdgeModalList();showToast("已更新已有关系");
  }
}

function computeNetworkV4() {
  const all = getScopedMaster();
  const nodeMap = {}, adj = {}, revAdj = {}, undir = {};
  all.forEach(e => { nodeMap[e.credit_code] = e; adj[e.credit_code] = []; revAdj[e.credit_code] = []; undir[e.credit_code] = {}; });

  const edgeKw = document.getElementById("edge-cat-sel").value;
  const activeEdges = DB.supplyEdges.filter(ed => {
    if (!nodeMap[ed.upstream_credit_code] || !nodeMap[ed.downstream_credit_code]) return false;
    if (edgeKw && !`${ed.relation_type} ${ed.evidence_source}`.includes(edgeKw)) return false;
    return true;
  });

  activeEdges.forEach(ed => {
    const u = ed.upstream_credit_code, v = ed.downstream_credit_code, w = Number(ed.dependency_weight||0.8);
    adj[u].push(ed); revAdj[v].push(ed);
    undir[u][v] = (undir[u][v]||0) + w;
    undir[v][u] = (undir[v][u]||0) + w;
  });

  const V = Object.keys(nodeMap);
  // Brandes Betweenness
  const CB = {}; V.forEach(v => { CB[v] = 0; });
  V.forEach(s => {
    const S = [], P = {}, sigma = {}, d = {};
    V.forEach(w => { P[w] = []; sigma[w] = 0; d[w] = -1; });
    sigma[s] = 1; d[s] = 0;
    const Q = [s];
    while (Q.length) {
      const v = Q.shift(); S.push(v);
      adj[v].forEach(ed => {
        const w = ed.downstream_credit_code;
        if (d[w] < 0) { Q.push(w); d[w] = d[v] + 1; }
        if (d[w] === d[v] + 1) { sigma[w] += sigma[v]; P[w].push(v); }
      });
    }
    const delta = {}; V.forEach(v => { delta[v] = 0; });
    while (S.length) {
      const w = S.pop();
      P[w].forEach(v => { delta[v] += (sigma[v]/sigma[w]) * (1 + delta[w]); });
      if (w !== s) CB[w] += delta[w];
    }
  });
  const norm = V.length > 2 ? (V.length-1)*(V.length-2) : 1;
  V.forEach(v => { CB[v] /= norm; });

  // Burt Structural Hole Constraint
  const burt = {};
  V.forEach(u => {
    const nbrs = Object.keys(undir[u]);
    if (!nbrs.length) { burt[u] = null; return; }
    const tot = nbrs.reduce((s,v)=>s+undir[u][v], 0);
    let cSum = 0;
    nbrs.forEach(v => {
      let ind = 0;
      nbrs.forEach(q => {
        if (q !== v && undir[q][v]) {
          const qTot = Object.values(undir[q]).reduce((a,b)=>a+b, 0);
          ind += (undir[u][q]/tot) * (undir[q][v]/qTot);
        }
      });
      const puv = undir[u][v]/tot;
      cSum += (puv + ind) * (puv + ind);
    });
    burt[u] = +cSum.toFixed(4);
  });

  const maxCB = Math.max(...Object.values(CB), 1e-6);
  const pr=reversePageRank(V,revAdj,activeEdges.length);
  const maxPR=Math.max(...Object.values(pr))||1;

  const centList = V.map(cc => {
    const outD = adj[cc].length, inD = revAdj[cc].length;
    const bv = burt[cc];
    const holeScore = (bv !== null && (outD+inD) >= 2) ? +((1 - Math.min(1, bv))*100).toFixed(1) : 0;
    const choke = +((0.45*(CB[cc]/maxCB) + 0.35*(pr[cc]/maxPR) + 0.20*(holeScore/100))*100).toFixed(1);
    return {...nodeMap[cc], outD, inD, pr:+pr[cc].toFixed(4),cb:+CB[cc].toFixed(4), burt:bv, holeScore, choke};
  }).sort((a,b)=>b.choke - a.choke || b.outD - a.outD);

  // BFS Disruption Cascade
  const directSet = new Set(), cascadeSet = new Set();
  // Sorted multi-source BFS. An equal-length path is chosen by credit code sequence.
  const queue = [...activeDisrupted].filter(cc => nodeMap[cc]).sort();
  const paths = new Map(queue.map(cc => [cc, [cc]]));
  for (let pos=0; pos<queue.length; pos++) {
    const u=queue[pos], prefix=paths.get(u);
    for (const v of adj[u].map(ed => ed.downstream_credit_code).sort()) {
      if (paths.has(v)) continue;
      paths.set(v, [...prefix,v]);
      (prefix.length === 1 ? directSet : cascadeSet).add(v);
      queue.push(v);
    }
  }
  const allHit = new Set([...directSet, ...cascadeSet]);

  // Ego subgraph (cross-layer / cross-district aware so focusing any connected enterprise never renders empty!)
  const egoCC = document.getElementById("ego-sel").value;
  let egoSet = null, egoExpanded = false, egoDisplayNodes = nodeMap, egoDisplayEdges = activeEdges;
  if (egoCC && nodeMap[egoCC]) {
    egoSet = new Set([egoCC]);
    revAdj[egoCC].forEach(e1 => { egoSet.add(e1.upstream_credit_code); revAdj[e1.upstream_credit_code].forEach(e2=>egoSet.add(e2.upstream_credit_code)); });
    adj[egoCC].forEach(e1 => { egoSet.add(e1.downstream_credit_code); adj[e1.downstream_credit_code].forEach(e2=>egoSet.add(e2.downstream_credit_code)); });
    if (egoSet.size <= 1) {
      const fullMap = Object.fromEntries(getFullMaster().map(e => [e.credit_code, e]));
      const fAdj = {}, fRev = {};
      Object.keys(fullMap).forEach(k => { fAdj[k] = []; fRev[k] = []; });
      const fullEdges = DB.supplyEdges.filter(ed => fullMap[ed.upstream_credit_code] && fullMap[ed.downstream_credit_code]);
      fullEdges.forEach(ed => { fAdj[ed.upstream_credit_code].push(ed); fRev[ed.downstream_credit_code].push(ed); });
      const fSet = new Set([egoCC]);
      (fRev[egoCC]||[]).forEach(e1 => { fSet.add(e1.upstream_credit_code); (fRev[e1.upstream_credit_code]||[]).forEach(e2=>fSet.add(e2.upstream_credit_code)); });
      (fAdj[egoCC]||[]).forEach(e1 => { fSet.add(e1.downstream_credit_code); (fAdj[e1.downstream_credit_code]||[]).forEach(e2=>fSet.add(e2.downstream_credit_code)); });
      if (fSet.size > 1) {
        egoSet = fSet; egoExpanded = true;
        egoDisplayNodes = fullMap;
        egoDisplayEdges = fullEdges.filter(ed => fSet.has(ed.upstream_credit_code) && fSet.has(ed.downstream_credit_code));
      }
    }
  }

  // Multi-criteria Substitutes
  const tierPts = {"产业链龙头企业":34,"制造业单项冠军企业":32,"专精特新“小巨人”企业":30,"专精特新中小企业":22,"创新型中小企业":15,"科技型中小企业":12};
  const backups = [];
  new Set([...activeDisrupted].filter(c=>nodeMap[c]).map(c=>nodeMap[c].segment_code)).forEach(sc => {
    const cands = all.filter(e => e.segment_code===sc && !activeDisrupted.has(e.credit_code) && !allHit.has(e.credit_code))
      .map(e => ({...e, matchScore: Math.min(99.5, +(40 + (tierPts[e.highest_tier]||10) + Math.min(20, Math.log1p(e.invention_patents)*3.1) + Math.min(5.5, adj[e.credit_code].length*1.1)).toFixed(1))}))
      .sort((a,b)=>b.matchScore - a.matchScore || a.credit_code.localeCompare(b.credit_code));
    cands.slice(0,3).forEach(c => backups.push(c));
  });

  return {paths, nodeMap, activeEdges, centList, directSet, cascadeSet, allHit, egoCC, egoSet, egoExpanded, egoDisplayNodes, egoDisplayEdges, backups, totalV:V.length, adj, revAdj};
}

function setDisruptionPreset(arr) { activeDisrupted = new Set(arr); renderSupplyGraph(); }
function toggleNodeDisruption(cc) {
  if (activeDisrupted.has(cc)) activeDisrupted.delete(cc); else activeDisrupted.add(cc);
  renderSupplyGraph();
}

function renderSupplyGraph() {
  const net = computeNetworkV4();
  const activeList=[...activeDisrupted].filter(x=>net.nodeMap[x]);
  const activeCount=activeList.length;
  const pct = (net.allHit.size / Math.max(net.totalV,1) * 100).toFixed(1);
  const srcChips = activeCount
    ? activeList.map(cc => {
        const nm = net.nodeMap[cc].short_name;
        const hiddenTag = (net.egoSet && !net.egoSet.has(cc)) ? "（当前视角外）" : "";
        return `<span class="tag-chip" style="background:#fee2e2;color:#b91c1c;cursor:pointer;margin:2px 2px 0 0" onclick="toggleNodeDisruption('${cc}')" title="点击取消该受阻源">${escapeText(nm)}${hiddenTag} ×</span>`;
      }).join("") + ` <button class="btn btn-sm btn-outline" style="padding:1px 6px;font-size:11px;margin-top:2px" onclick="setDisruptionPreset([])">一键清空</button>`
    : "当前无受阻节点 · 点击下方任意圆点可模拟断链";

  document.getElementById("graph-kpis").innerHTML = `
    <div class="kpi-card" style="border-left-color:#DC2626;"><div class="kpi-lbl">模拟受阻源头节点</div><div class="kpi-val" style="color:#DC2626;">${activeCount} 家</div><div class="kpi-sub" style="line-height:1.5">${srcChips}</div></div>
    <div class="kpi-card" style="border-left-color:#EA580C;"><div class="kpi-lbl">1阶直接下游</div><div class="kpi-val" style="color:#EA580C;">${net.directSet.size} 家</div><div class="kpi-sub">直接芯片/算力/语料/模型依赖</div></div>
    <div class="kpi-card" style="border-left-color:#D97706;"><div class="kpi-lbl">2阶+多阶级联波及</div><div class="kpi-val" style="color:#D97706;">${net.cascadeSet.size} 家</div><div class="kpi-sub">跨层级传导至行业应用端</div></div>
    <div class="kpi-card"><div class="kpi-lbl">全链受波及企业占比</div><div class="kpi-val">${pct}%</div><div class="kpi-sub">累计影响 ${net.allHit.size} / ${net.totalV} 家主体</div></div>
  `;

  const impacts = [...net.allHit].sort((a,b) => net.paths.get(a).length-net.paths.get(b).length || a.localeCompare(b));
  document.getElementById("impact-body").innerHTML = impacts.map(cc => {
    const path = net.paths.get(cc), codes = path.join(" → ");
    const names = path.map(c => net.nodeMap[c].short_name).join(" → ");
    return `<tr data-code="${cc}" data-path="${codes}"><td>${path.length-1}</td>
      <td>${net.nodeMap[cc].short_name}</td><td>${names}<br><small>${codes}</small></td></tr>`;
  }).join("");

  const banner = document.getElementById("ego-summary-banner");
  const drawNodesMap = net.egoExpanded ? net.egoDisplayNodes : net.nodeMap;
  const drawEdgesList = net.egoExpanded ? net.egoDisplayEdges : net.activeEdges;
  if (net.egoCC && drawNodesMap[net.egoCC]) {
    const ce = drawNodesMap[net.egoCC];
    const ups = drawEdgesList.filter(e => e.downstream_credit_code === net.egoCC).map(e => e.upstream_short_name).join("、") || "无";
    const dns = drawEdgesList.filter(e => e.upstream_credit_code === net.egoCC).map(e => e.downstream_short_name).join("、") || "无";
    banner.style.display = "block";
    const expandNote = net.egoExpanded ? ` <span class="badge b-blue">已自动穿透跨区/跨层展示完整上下游伙伴</span>` : "";
    const zeroHint = net.egoSet.size <= 1
      ? `<div style="margin-top:6px;color:#92400e">提示：该企业当前暂无录入的上下游连边。<button class="btn btn-sm btn-outline" style="margin-left:6px" onclick="$('ego-sel').value='91110108MA01KP2T5U';renderSupplyGraph()">查看核心枢纽（智谱华章）</button> <button data-role-min="researcher" class="btn btn-sm btn-primary" onclick="openEdgeEditorModal('${net.egoCC}')">＋ 为其维护上下游关系</button></div>`
      : "";
    banner.innerHTML = `🎯 <b>【${ce.short_name}】1～2 阶配套生态圈：</b>共 <b>${net.egoSet.size}</b> 家关联主体${expandNote} ｜ <b>1阶直接上游：</b>${ups} ｜ <b>1阶直接下游：</b>${dns}${zeroHint}`;
  } else {
    banner.style.display = "none";
  }

  const visNodes = Object.values(drawNodesMap).filter(n => !net.egoSet || net.egoSet.has(n.credit_code));
  const W = 1180, H = net.egoSet ? 400 : 590;
  const lanes = {
    "基础支撑层": {xBase: 185, title: "上游：基础支撑层 (芯片/传感器/智算云/语料)"},
    "关键技术层": {xBase: 590, title: "中游：关键技术层 (基座大模型/框架安全/视觉/具身)"},
    "行业应用层": {xBase: 995, title: "下游：行业应用层 (自动驾驶/医疗科学/工业/政务企服)"}
  };

  const pos = {}, ckMap = {};
  net.centList.forEach(c => { ckMap[c.credit_code] = c; });

  Object.entries(lanes).forEach(([lname, cfg]) => {
    const lnodes = visNodes.filter(e => e.chain_layer === lname).sort((a,b)=>a.segment_code.localeCompare(b.segment_code));
    const cols = net.egoSet ? (lnodes.length <= 5 ? 1 : 2) : 3;
    const rowsCnt = Math.ceil(lnodes.length / cols);
    const stepY = net.egoSet ? Math.min(54, (H - 80) / Math.max(rowsCnt, 1)) : Math.min(30, (H - 64) / Math.max(rowsCnt, 1));
    const startY = net.egoSet ? Math.max(58, (H - (rowsCnt - 1) * stepY) / 2) : 50;
    lnodes.forEach((n, idx) => {
      const col = idx % cols, row = Math.floor(idx / cols);
      const xOff = cols === 1 ? 0 : (cols === 3 ? (col - 1) * 95 : (col === 0 ? -72 : 72));
      pos[n.credit_code] = {x: cfg.xBase + xOff, y: startY + row * stepY};
    });
  });

  const hitOrSrc = new Set([...activeDisrupted, ...net.allHit]);
  let edgesSvg = "";
  drawEdgesList.forEach(ed => {
    const p1 = pos[ed.upstream_credit_code], p2 = pos[ed.downstream_credit_code];
    if (!p1 || !p2) return;
    const hit = hitOrSrc.has(ed.upstream_credit_code) && net.allHit.has(ed.downstream_credit_code);
    const isDirectEgo = net.egoCC && (ed.upstream_credit_code === net.egoCC || ed.downstream_credit_code === net.egoCC);
    const mx = (p1.x + p2.x) / 2;
    const stroke = hit ? "#EA580C" : (isDirectEgo ? "#2563EB" : (net.egoSet ? "#64748B" : "#CBD5E1"));
    const sw = hit ? 2.3 : (isDirectEgo ? 2.0 : (net.egoSet ? 1.35 : 0.85));
    const op = hit ? 0.92 : (isDirectEgo ? 0.85 : (net.egoSet ? 0.65 : 0.42));
    edgesSvg += `<path d="M${p1.x},${p1.y} C${mx},${p1.y} ${mx},${p2.y} ${p2.x},${p2.y}" fill="none" stroke="${stroke}" stroke-width="${sw}" stroke-opacity="${op}" marker-end="url(#${hit?'arr-hit':(isDirectEgo?'arr-ego':'arr-def')})"/>`;
  });

  let nodesSvg = "";
  visNodes.forEach(n => {
    const p = pos[n.credit_code]; if (!p) return;
    const ck = ckMap[n.credit_code] || {choke:10, holeScore:0, outD:0, inD:0};
    const isFocus = net.egoCC === n.credit_code;
    const r = isFocus ? 12.5 : Math.max(net.egoSet ? 7.5 : 5.8, Math.min(11.5, 5.8 + ck.choke * 0.06));
    let fill = HIGH_TIERS.has(n.highest_tier) ? "#1B365D" : "#3B82F6", st = "正常运行";
    if (activeDisrupted.has(n.credit_code)) { fill = "#DC2626"; st = "⚠️ 断链受阻源头"; }
    else if (net.directSet.has(n.credit_code)) { fill = "#EA580C"; st = "🔸 1阶直接断供"; }
    else if (net.cascadeSet.has(n.credit_code)) { fill = "#F59E0B"; st = "⚡ 2阶+级联波及"; }
    else if (isFocus) { fill = "#059669"; st = "🎯 当前聚焦中心企业"; }

    const halo = isFocus ? `<circle cx="${p.x}" cy="${p.y}" r="${r+5}" fill="none" stroke="#10B981" stroke-width="2.2" stroke-dasharray="4 3"/>` : "";
    nodesSvg += `<g style="cursor:pointer" onclick="toggleNodeDisruption('${n.credit_code}')"
      onmousemove="showTip(event,'<b>${n.short_name}</b> (${st})<br>区域：${n.district} | 梯度：${n.highest_tier}<br>环节：${n.segment_code} ${n.segment_name}<br>下游出度：${ck.outD} | 上游入度：${ck.inD}<br>复合瓶颈分：<b>${ck.choke}</b> | 结构洞桥梁分：<b>${ck.holeScore}</b><br><i>点击切换断链模拟状态</i>')" onmouseout="hideTip()">
      ${halo}
      <circle cx="${p.x}" cy="${p.y}" r="${r}" fill="${fill}" stroke="#fff" stroke-width="1.5"/>
      <text x="${p.x+r+3.5}" y="${p.y+3.5}" font-size="${net.egoSet?11:9.5}" font-weight="${isFocus||activeDisrupted.has(n.credit_code)||ck.choke>=45?'700':'500'}" fill="${isFocus?'#047857':(activeDisrupted.has(n.credit_code)?'#B91C1C':'#1E293B')}">${n.short_name.slice(0,7)}</text>
    </g>`;
  });

  const defs = `<defs>
    <marker id="arr-def" viewBox="0 0 10 10" refX="14" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0,1 L10,5 L0,9 z" fill="#94A3B8"/></marker>
    <marker id="arr-ego" viewBox="0 0 10 10" refX="15" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,1 L10,5 L0,9 z" fill="#2563EB"/></marker>
    <marker id="arr-hit" viewBox="0 0 10 10" refX="15" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,1 L10,5 L0,9 z" fill="#EA580C"/></marker>
  </defs>`;
  const hdrs = Object.values(lanes).map(c => `<rect x="${c.xBase-155}" y="8" width="310" height="23" rx="5" fill="#E2E8F0"/><text x="${c.xBase}" y="23.5" text-anchor="middle" font-size="11" font-weight="700" fill="#1B365D">${c.title}</text>`).join("");
  document.getElementById("supply-graph-svg").innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="${H}" style="display:block;min-width:960px;">${defs}${hdrs}${edgesSvg}${nodesSvg}</svg>`;

  document.getElementById("backup-table-box").innerHTML = net.backups.length ? `<table class="data-tbl">
    <thead><tr><th>受阻环节</th><th>同城替代企业</th><th>区域</th><th>培育梯度</th><th>匹配得分</th></tr></thead>
    <tbody>${net.backups.map(b => `<tr class="clickable-row" onclick="openEnterpriseDrawer('${b.credit_code}')">
      <td>${b.segment_code} ${b.segment_name.slice(0,7)}</td><td><b>${b.backup_short_name||b.short_name}</b></td><td>${b.district}</td>
      <td><span class="badge b-green">${b.highest_tier.replace("企业","")}</span></td><td><b>${b.matchScore}</b></td>
    </tr>`).join("")}</tbody></table>` : `<div style="padding:16px;color:var(--subtle);">点击图谱任意上游节点即可计算同城替代方案。</div>`;

  document.getElementById("choke-table-box").innerHTML = `<table class="data-tbl">
    <thead><tr><th>排名</th><th>企业</th><th>环节</th><th>出/入度</th><th>结构洞桥梁分</th><th>复合瓶颈分</th></tr></thead>
    <tbody>${net.centList.slice(0,12).map((c,i) => `<tr class="clickable-row" onclick="openEnterpriseDrawer('${c.credit_code}')">
      <td><b>#${i+1}</b></td><td><b>${c.short_name}</b></td><td>${c.segment_name.slice(0,8)}</td><td>${c.outD} / ${c.inD}</td>
      <td>${c.holeScore}</td><td><span class="badge ${c.choke>=50?'b-red':'b-navy'}">${c.choke}</span></td>
    </tr>`).join("")}</tbody></table>`;
}

// ==================== Tab 6: Multi-Dim Classification, Batch Tagging, Online Edit, Upsert & Audit ====================
function populateFilters() {
  const full = getFullMaster();
  const gDist = document.getElementById("g-dist");
  const fDist = document.getElementById("f-dist");
  const fSeg = document.getElementById("f-seg");
  const fTier = document.getElementById("f-tier");
  const fTag = document.getElementById("f-tag");

  const gdV = gDist.value, fdV = fDist.value, fsV = fSeg.value, ftV = fTier.value, fgV = fTag.value;
  const dists = [...new Set(full.map(e=>e.district))].sort();
  gDist.innerHTML = `<option value="">全部北京市${dists.length}个区</option>` + dists.map(d=>`<option value="${d}">${d}</option>`).join("");
  fDist.innerHTML = `<option value="">全部${dists.length}个区</option>` + dists.map(d=>`<option value="${d}">${d}</option>`).join("");
  fSeg.innerHTML = `<option value="">全部12个细分环节</option>` + DB.taxonomy.map(t=>`<option value="${t.segment_code}">${t.segment_code} ${t.segment_name}</option>`).join("");
  fTier.innerHTML = `<option value="">全部6类培育类型</option>` + TIER_ORDER.map(t=>`<option value="${t}">${t}</option>`).join("");

  const tags = new Set();
  full.forEach(e => (e.custom_tags||"").split(";").map(s=>s.trim()).filter(Boolean).forEach(t=>tags.add(t)));
  fTag.innerHTML = `<option value="">全部自定义标签(${tags.size})</option>` + [...tags].sort().map(t=>`<option value="${t}">${t}</option>`).join("");

  gDist.value = gdV; fDist.value = fdV; fSeg.value = fsV; fTier.value = ftV; fTag.value = fgV;
}

function getFilteredDirectoryList() {
  const kw = document.getElementById("f-kw").value.trim().toLowerCase();
  const d = document.getElementById("f-dist").value;
  const s = document.getElementById("f-seg").value;
  const t = document.getElementById("f-tier").value;
  const tg = document.getElementById("f-tag").value;
  return getScopedMaster().filter(e => {
    if (d && e.district !== d) return false;
    if (s && e.segment_code !== s) return false;
    if (t && e.highest_tier !== t) return false;
    if (tg && !(e.custom_tags||"").split(";").map(x=>x.trim()).includes(tg)) return false;
    if (kw) {
      const fields=[e.credit_code,e.enterprise_name,e.short_name,e.core_product,e.custom_tags,e.industrial_park,e.core_team_tag];
      if (!fields.some(x=>String(x??"").toLowerCase().includes(kw))) return false;
    }
    return true;
  });
}

function resetDirFilters() {
  ["f-kw","f-dist","f-seg","f-tier","f-tag"].forEach(id => { document.getElementById(id).value = ""; });
  renderDirectory();
}

function applyBatchTag() {
  if (typeof requireRole === "function" && !requireRole("researcher", "批量追加标签")) return;
  const newTag = mergeTags(document.getElementById("batch-tag-input").value);
  if (!safeField(newTag)) return alert("标签包含不支持的字符");
  if (!newTag) { showToast("请输入要批量追加的标签名称！", true); return; }
  const targets = new Set(getFilteredDirectoryList().map(e => e.credit_code));
  let cnt = 0;
  DB.enterprises.forEach(e => {
    if (targets.has(e.credit_code)) {
      const tags=mergeTags(e.custom_tags,newTag);
      if(tags!==e.custom_tags){
        pushAudit("TAG_UPDATE",e.credit_code,`批量标签 [${e.custom_tags||""}] → [${tags}]`,false);
        e.custom_tags=tags;cnt++;
      }
    }
  });
  if(cnt)pushAudit("BATCH_TAG", `FILTERED_${cnt}`, `对筛选命中的 ${cnt} 家企业批量追加研究标签 [${newTag}]`);
  document.getElementById("batch-tag-input").value = "";
  refreshAllViews();
  showToast(`✅ 已成功为当前筛选的 ${cnt} 家企业批量打上标签【${newTag}】，审计流水已记录！`);
}

function renderDirectory() {
  const list = getFilteredDirectoryList();
  document.getElementById("dir-count-lbl").textContent = `当前筛选命中 ${list.length} 家企业（点击任意行可查看 360° 画像并在线修改企业的培育类型、所属环节、专利研发指标与自定义标签）`;
  document.getElementById("dir-table-box").innerHTML = `<table class="data-tbl">
    <thead><tr><th>18位统一社会信用代码</th><th>企业简称</th><th>区域/园区</th><th>当前培育类型</th><th>所属主产业链环节</th><th>专利/标准</th><th>研发占比</th><th>自定义业务标签</th><th>操作</th></tr></thead>
    <tbody>${list.map(e => `<tr class="clickable-row" onclick="openEnterpriseDrawer('${e.credit_code}')">
      <td style="font-family:monospace;font-size:11px;">${e.credit_code}</td>
      <td><b>${e.short_name}</b></td>
      <td>${e.district}<br><span style="font-size:10px;color:var(--subtle);">${e.industrial_park}</span></td>
      <td><span class="badge ${HIGH_TIERS.has(e.highest_tier)?'b-navy':'b-blue'}">${e.highest_tier}</span></td>
      <td>${e.segment_code} ${e.segment_name}</td>
      <td>${e.missingMetrics.includes('invention_patents')?'待核':e.invention_patents} / ${e.missingMetrics.includes('standards_count')?'待核':e.standards_count}</td>
      <td>${e.missingMetrics.includes('rd_personnel_ratio_pct')?'待核':e.rd_personnel_ratio_pct+'%'}</td>
      <td>${(e.custom_tags||"").split(";").filter(Boolean).map(t=>`<span class="tag-chip">${t}</span>`).join("")}</td>
      <td><button class="btn btn-sm btn-outline" onclick="event.stopPropagation();openEnterpriseDrawer('${e.credit_code}')">画像/编辑</button></td>
    </tr>`).join("")}</tbody></table>`;
}

function openEnterpriseDrawer(cc) {
  const e = getScopedMaster().find(x => x.credit_code === cc);
  if (!e) return;
  const quals = DB.qualifications.filter(q => q.credit_code === cc);
  const maps = DB.chainMappings.filter(m => m.credit_code === cc);
  const allowed=new Set(getScopedMaster().map(x=>x.credit_code));
  const ups = DB.supplyEdges.filter(ed => ed.downstream_credit_code === cc&&allowed.has(ed.upstream_credit_code));
  const dns = DB.supplyEdges.filter(ed => ed.upstream_credit_code === cc&&allowed.has(ed.downstream_credit_code));
  const tagsArr = (e.custom_tags||"").split(";").map(s=>s.trim()).filter(Boolean);

  const tierOpts = TIER_ORDER.map(t => `<option value="${t}" ${t===e.highest_tier?'selected':''}>${t}</option>`).join("");
  const segOpts = DB.taxonomy.map(t => `<option value="${t.segment_code}" ${t.segment_code===e.segment_code?'selected':''}>${t.segment_code} ${t.segment_name}</option>`).join("");

  const canEdit = typeof canRole === "function" ? canRole("researcher") : true;
  document.getElementById("drawer-content").innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:flex-start;border-bottom:1px solid var(--border-light);padding-bottom:9px;margin-bottom:11px;">
      <div>
        <h2 style="font-size:17.5px;color:var(--navy);">${e.enterprise_name} <span class="badge b-navy">${e.highest_tier}</span></h2>
        <div style="font-size:11.5px;color:var(--subtle);margin-top:2px;">统一社会信用代码：<b style="font-family:monospace;color:var(--text);">${e.credit_code}</b> ｜ ${e.chain_layer} · ${e.segment_name}</div>
      </div>
      <div style="display:flex;gap:5px;flex-wrap:wrap">
        ${canEdit ? `<button class="btn btn-sm btn-outline" onclick="openTicketsModal({cc:'${e.credit_code}',name:'${escapeText(e.enterprise_name)}',district:'${escapeText(e.district)}'})">📝 发起走访工单</button>` : ""}
        <button class="btn btn-sm btn-outline" onclick="closeDrawer()">✕ 关闭</button>
      </div>
    </div>

    <div class="info-kv">
      <div><b>区域/产业载体：</b>${e.district} · ${e.industrial_park}</div>
      <div><b>成立日期/注册资本：</b>${e.founded_date} / ${Number(e.reg_capital_wan).toLocaleString()}万元</div>
      <div><b>主导 AI 产品：</b>${escapeText(e.core_product||"见业务简介")}</div>
      <div><b>资本阶段/成长评级：</b>${e.capital_stage} (${e.growth_signal})</div>
      <div><b>公开营收口径：</b>${e.revenue_2025_yi ? e.revenue_2025_yi+'亿元(年报)' : e.revenue_band}</div>
      <div><b>创新全要素：</b>专利 <b>${e.missingMetrics.includes('invention_patents')?'待核':e.invention_patents}</b> ｜ 软著 ${e.missingMetrics.includes('software_copyrights')?'待核':e.software_copyrights} ｜ 商标 ${e.missingMetrics.includes('trademarks_count')?'待核':e.trademarks_count} ｜ 标准 ${e.missingMetrics.includes('standards_count')?'待核':e.standards_count} ｜ 科技奖 ${e.missingMetrics.includes('tech_awards_count')?'待核':e.tech_awards_count}</div>
      <div><b>人才团队要素：</b>研发占比 <b>${e.missingMetrics.includes('rd_personnel_ratio_pct')?'待核':e.rd_personnel_ratio_pct+'%'}</b> ｜ 博后站:${e.has_talent_workstation} ｜ ${e.core_team_tag}</div>
      <div><b>产业链角色映射：</b>${maps.map(m=>`${m.role_type}：${m.segment_name}`).join(" ｜ ")}</div>
    </div>

    ${canEdit ? `<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:7px;padding:10px;margin-bottom:11px;">
      <div style="font-weight:700;color:var(--navy);font-size:12.5px;margin-bottom:7px;">✏️ 在线修订企业分类与关键指标（保存后全站图表即时重算）</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:7px;margin-bottom:7px;">
        <div><label style="font-size:11px;color:var(--muted);">企业培育梯度类型</label><select id="ed-tier" style="width:100%;">${tierOpts}</select></div>
        <div><label style="font-size:11px;color:var(--muted);">所属主产业链环节</label><select id="ed-seg" style="width:100%;">${segOpts}</select></div>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:7px;margin-bottom:7px;">
        <div><label style="font-size:11px;color:var(--muted);">有效发明专利(项)</label><input type="number" id="ed-pat" placeholder="待核" value="${e.missingMetrics.includes('invention_patents')?'':e.invention_patents}" style="width:100%;"></div>
        <div><label style="font-size:11px;color:var(--muted);">研发人员占比(%)</label><input type="number" id="ed-rd" placeholder="待核" value="${e.missingMetrics.includes('rd_personnel_ratio_pct')?'':e.rd_personnel_ratio_pct}" style="width:100%;"></div>
        <div><label style="font-size:11px;color:var(--muted);">市级以上研发机构</label><select id="ed-ctr" style="width:100%;"><option value="是" ${e.has_municipal_rd_center==='是'?'selected':''}>是</option><option value="否" ${e.has_municipal_rd_center==='否'?'selected':''}>否</option><option value="未知" ${!["是","否"].includes(e.has_municipal_rd_center)?'selected':''}>未知</option></select></div>
      </div>
      <button class="btn btn-sm btn-primary" onclick="saveDrawerClassificationEdit('${e.credit_code}')" style="width:100%;justify-content:center;margin-bottom:7px;">💾 保存修订并刷新全平台分析</button>
      <div style="display:flex;gap:5px;flex-wrap:wrap;border-top:1px dashed #93C5FD;padding-top:7px;">
        <button class="btn btn-sm btn-accent" onclick="promoteEnterpriseTier('${e.credit_code}')">🚀 培育梯队升格</button>
        <button class="btn btn-sm btn-outline" onclick="recordQualEvent('${e.credit_code}','高新技术企业','有效')">＋ 入库高企/瞪羚</button>
        <button class="btn btn-sm btn-outline" onclick="recordQualEvent('${e.credit_code}','${escapeText(e.highest_tier)}','已退出')">📤 培育库退出</button>
        <select id="ed-cross-seg" style="font-size:11px;padding:2px 5px;max-width:165px">${segOpts}</select>
        <button class="btn btn-sm btn-outline" onclick="addCrossSegmentOnline('${e.credit_code}',$('ed-cross-seg').value)">＋ 挂接兼营环节</button>
      </div>
    </div>` : `<div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:7px;padding:8px 10px;margin-bottom:10px;font-size:12px;color:#475569;">👁️ 当前为只读浏览视图；如需在线修订指标与标签，请点击顶部切换为「研究员」及以上身份。</div>`}

    <div style="margin-bottom:10px;">
      <div style="font-weight:700;color:var(--navy);font-size:12.5px;margin-bottom:4px;">🏷️ 自定义业务标签</div>
      <div style="margin-bottom:6px;">${tagsArr.length ? tagsArr.map(t=>`<span class="tag-chip">${t}${canEdit?` <b style="cursor:pointer;color:#DC2626;" onclick="removeCustomTag('${e.credit_code}','${t}')">×</b>`:""}</span>`).join("") : "<span style='color:#64748b;font-size:11.5px'>暂无自定义标签</span>"}</div>
      ${canEdit ? `<div style="display:flex;gap:6px;">
        <input type="text" id="drawer-new-tag" placeholder="新增自定义标签..." style="flex:1;">
        <button class="btn btn-sm btn-accent" onclick="addCustomTag('${e.credit_code}')">+ 添加标签</button>
      </div>` : ""}
    </div>

    <div style="margin-bottom:10px;">
      <div style="font-weight:700;color:var(--navy);font-size:12.5px;margin-bottom:4px;">🔗 产业链上下游配套穿透（点击伙伴切换画像）</div>
      <div style="margin-bottom:5px;font-size:11.5px;"><b>⬆ 上游供应商 (${ups.length})：</b>${ups.length ? ups.map(u=>`<span class="tag-chip" style="cursor:pointer" onclick="openEnterpriseDrawer('${u.upstream_credit_code}')">⬆ ${u.upstream_short_name} (${u.relation_type})</span>`).join("") : '<span style="color:#64748b">处于产业链上游起始端</span>'}</div>
      <div style="font-size:11.5px;"><b>⬇ 下游应用客户 (${dns.length})：</b>${dns.length ? dns.map(d=>`<span class="tag-chip" style="cursor:pointer;background:#ECFDF5;border-color:#A7F3D0;color:#065F46" onclick="openEnterpriseDrawer('${d.downstream_credit_code}')">⬇ ${d.downstream_short_name} (${d.relation_type})</span>`).join("") : '<span style="color:#64748b">处于产业链终端应用侧</span>'}</div>
    </div>

    <div style="margin-bottom:10px;">
      <div style="font-weight:700;color:var(--navy);font-size:12.5px;margin-bottom:4px;">📅 企业全生命周期成长时间轴（创立申报 → 梯度跃迁 → 至今动态）</div>
      <div class="timeline-list">
        <div class="timeline-item"><b>【创立登记】${e.founded_date}</b> 工商注册成立 ｜ 落户 ${e.district} · ${e.industrial_park} ｜ 注册资本 ${Number(e.reg_capital_wan||0).toLocaleString()} 万元</div>
        ${[...quals].sort((a,b)=>String(a.valid_from).localeCompare(String(b.valid_from))).map(q=>`<div class="timeline-item"><b>【申报认定】${q.valid_from} ${q.qualification_type}</b>（${q.batch_name}）｜ 状态：${q.status}</div>`).join("")}
        ${DB.auditLogs.filter(l=>l.target_credit_code===cc).slice(0,5).map(l=>`<div class="timeline-item"><b>【动态维护】${escapeText(l.event_time||l.action_time||"")} ${escapeText(l.action_type)}</b>（${escapeText(l.operator_role||"研究员")}）｜ ${escapeText(l.change_detail)}</div>`).join("")}
        <div class="timeline-item" style="border-left-color:#16A34A;"><b>【2026 至今综合状态】</b>当前最高身份：<b>${e.highest_tier}</b> ｜ 主环节：${e.segment_code} ${e.segment_name} ｜ 资本阶段：${e.capital_stage} ｜ 上下游关联：上游 ${ups.length} 家 / 下游 ${dns.length} 家</div>
      </div>
    </div>
  `;
  document.getElementById("drawer-backdrop").classList.add("open");
}
function closeDrawer() { document.getElementById("drawer-backdrop").classList.remove("open"); }

function saveDrawerClassificationEdit(cc) {
  if (typeof requireRole === "function" && !requireRole("researcher", "修订企业分类与指标")) return;
  const newTier = document.getElementById("ed-tier").value;
  const newSeg = document.getElementById("ed-seg").value;
  const metric = id => {
    const field = document.getElementById(id);
    if (field.validity?.badInput) return NaN;
    return field.value === "" ? null : Number(field.value);
  };
  const newPat = metric("ed-pat"), newRd = metric("ed-rd");
  const newCtr = document.getElementById("ed-ctr").value;

  const ent = DB.enterprises.find(e => e.credit_code === cc);
  const met = DB.metrics.find(m => m.credit_code === cc);
  const cmap = DB.chainMappings.find(m => m.credit_code === cc && m.role_type === "主环节");
  if (!ent || !met || !cmap) return;

  if((newPat!==null&&(!Number.isInteger(newPat)||newPat<0||newPat>1e9))||(newRd!==null&&!(newRd>=0&&newRd<=100)))return alert("请检查专利数和研发比例");
  const snapshot=structuredClone(DB);
  const oldTier = ent.highest_tier, oldSeg = cmap.segment_code;
  ent.highest_tier = newTier;
  ent.is_sme = NON_SME_TIERS.has(newTier) ? "否" : "是";
  met.highest_tier = newTier; met.invention_patents = newPat; met.rd_personnel_ratio_pct = newRd; met.has_municipal_rd_center = newCtr;
  if(newSeg!==oldSeg){cmap.review_status="研究员已人工复核锁定";cmap.llm_confidence=.98;}
  cmap.segment_code = newSeg; cmap.chain_layer = SEGMENT_KEYWORDS[newSeg].layer; cmap.segment_name = SEGMENT_KEYWORDS[newSeg].name;

  removeCross(cc,newSeg);
  if (newTier !== oldTier) {
    DB.qualifications.push({
      qual_id: "Q" + (DB.qualifications.length + 101), credit_code: cc, short_name: ent.short_name,
      qualification_type: newTier, qualification_level: newTier.includes("小巨人")?"国家级":"省级(市级)",
      batch_name: "研究修订", valid_from: "待核", valid_to: null, status: "模拟", issuing_authority: "研究工作台修订"
    });
  }
  if(!validState(DB)){DB=snapshot;return alert("梯度或关联冲突，已撤销")}
  pushAudit("PROFILE_EDIT", cc, `修订[${ent.short_name}]: 梯度[${oldTier}→${newTier}], 环节[${oldSeg}→${newSeg}], 专利=${newPat}, 研发占比=${newRd}%`);
  refreshAllViews();
  openEnterpriseDrawer(cc);
  showToast(`✅ 已保存【${ent.short_name}】的分类与画像指标修订，全平台统计图表、蒙特卡洛薄弱度及沙盘已实时动态更新！`);
}

function addCustomTag(cc) {
  if (typeof requireRole === "function" && !requireRole("researcher", "添加自定义标签")) return;
  const v = document.getElementById("drawer-new-tag").value.trim(); if (!v || !safeField(v)) return;
  const ent = DB.enterprises.find(e => e.credit_code === cc); if (!ent) return;
  const tags=mergeTags(ent.custom_tags,v);
  if(tags===ent.custom_tags)return;
  ent.custom_tags=tags;
  pushAudit("TAG_ADD", cc, `为[${ent.short_name}]新增标签 [${v}]`);
  refreshAllViews(); openEnterpriseDrawer(cc);
}
function removeCustomTag(cc, tg) {
  if (typeof requireRole === "function" && !requireRole("researcher", "移除自定义标签")) return;
  const ent = DB.enterprises.find(e => e.credit_code === cc); if (!ent) return;
  ent.custom_tags = (ent.custom_tags||"").split(";").map(x=>x.trim()).filter(x=>x && x!==tg).join(";");
  pushAudit("TAG_DEL", cc, `移除[${ent.short_name}]标签 [${tg}]`);
  refreshAllViews(); openEnterpriseDrawer(cc);
}

// Smart Tagger + Transactional Batch Upsert
function smartTag(prod, scope) {
  const scored = [];
  for (const [code, meta] of Object.entries(SEGMENT_KEYWORDS)) {
    let sc = 0; const hits = [];
    meta.kw.forEach(k => {
      if ((prod||"").toLowerCase().includes(k.toLowerCase())) { sc += 2.4; hits.push(k); }
      else if ((scope||"").toLowerCase().includes(k.toLowerCase())) { sc += 1.3; hits.push(k); }
    });
    if (sc > 0) scored.push({code, sc, hits});
  }
  scored.sort((a,b)=>b.sc - a.sc);
  if (!scored.length) return {pCode:"L3-04", sCode:null, conf:0.74, ev:"未命中高专指词，转人工复核", st:"待人工专家复核"};
  const top = scored[0];
  let sCode = null, conf = Math.min(0.97, +(0.87 + 0.02*Math.min(top.sc,5)).toFixed(2));
  let ev = `主导产品命中[${top.hits.slice(0,3).join(",")}] → [${SEGMENT_KEYWORDS[top.code].name}]`;
  if (scored.length >= 2 && scored[1].sc >= top.sc * 0.25) {
    sCode = scored[1].code;
    conf = +Math.max(0.75, 0.86 - 0.14*(scored[1].sc/top.sc)).toFixed(2);
    ev = `主命中[${top.hits.slice(0,2).join(",")}]；同时跨界命中[${scored[1].hits.slice(0,2).join(",")}]`;
  }
  if (top.code==="L1-02" && (prod||"").includes("机器人")) {
    conf=Math.min(conf,0.84);
    ev="机器人与感知硬件同时出现，请核对整机或部件。"+ev;
  }
  return {pCode:top.code, sCode, conf, ev, st: conf<0.85?"待人工专家复核":"规则匹配"};
}

function loadDemoIncrementalBatch() { executeBatchUpsert(RAW_DATA.demoIncremental); }
function resetBaselineData() {
  const pub=DB.publicRows;
  DB=structuredClone(RAW_DATA);DB.publicRows=pub;
  try{localStorage.removeItem(storageKey)}catch{}
  activeDisrupted=new Set(["91110108MA0044ED5J","91110108799022234R"]);
  resetDirFilters();resetGlobalScopeFilters();showToast("已恢复模拟基准");
}
function submitManualUpsert() {
  if (typeof requireRole === "function" && !requireRole("researcher", "手动录入企业数据")) return;
  const cc = document.getElementById("in-cc").value.trim().toUpperCase();
  const chk = verifyGB32100(cc);
  if (!chk.ok) { showToast(`❌ GB 32100-2015 门禁拦截：${chk.msg}`, true); return; }
  const nm = document.getElementById("in-name").value.trim();
  const pr = document.getElementById("in-prod").value.trim();
  if (!nm || !pr) { showToast("请填写企业简称与主导AI产品描述！", true); return; }
  executeBatchUpsert([{
    credit_code:cc, enterprise_name:nm, short_name:nm,
    district:document.getElementById("in-dist").value,
    highest_tier:document.getElementById("in-tier").value,
    invention_patents:document.getElementById("in-pat").value,
    rd_personnel_ratio_pct:document.getElementById("in-rd").value,
    core_product:pr, business_scope:pr
  }]);
}

function handleCSVFileUpload(evt) {
  const f = evt.target.files[0]; if (!f) return;
  const reader = new FileReader();
  reader.onload = function(e) {
    const {valid, errors} = parseRFC4180CSV(e.target.result);
    evt.target.value="";
    if (errors.length && !valid.length) { showToast(`❌ CSV校验未通过：${errors[0]}`, true); return; }
    const res=executeBatchUpsert(valid);
    if (res && errors.length) showToast(`已处理 ${res.ins+res.upd} 条，跳过关系 ${res.skippedEdges} 条，拦截 ${res.rejected.length+errors.length} 条（${errors[0]}）`,true);
  };
  reader.readAsText(f, "utf-8");
}

function downloadCSVTemplate() {
  const tpl = "\uFEFFcredit_code,enterprise_name,short_name,district,highest_tier,invention_patents,rd_personnel_ratio_pct,core_product,business_scope\n" +
    "91110108MA00CXTFXM,北京硅心科技有限公司,硅心科技,海淀区,专精特新中小企业,36,74.5,\"aiXcoder企业级代码大模型, 智能编程工具链\",人工智能代码生成大模型与软件工程工具链开发\n";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([tpl], {type:"text/csv;charset=utf-8;"}));
  a.download = "北京市AI产业链动态增量导入标准模板.csv"; a.click();
}

function renderReviewAndAudit() {
  const eligible=new Set(getScopedMaster().map(e=>e.credit_code));
  const pend = DB.chainMappings.filter(m =>eligible.has(m.credit_code)&& m.role_type==="主环节" && Number(m.llm_confidence) < 0.85);
  const canApprove = typeof canRole === "function" ? canRole("reviewer") : true;
  const canViewAudit = typeof canRole === "function" ? canRole("researcher") : true;
  const rBox = document.getElementById("review-queue-box");
  if (!pend.length) {
    rBox.innerHTML = `<div style="background:#F8FAFC;border:1px solid var(--border-light);border-radius:7px;padding:12px;font-size:11.5px;color:var(--subtle);">
      ✅ 当前范围内暂无待确认企业。${canApprove ? "<br><br>💡 点击顶部 <b>【载入 4 条样例】</b> 可体验跨界企业复核锁定流程。" : ""}
    </div>`;
  } else {
    const opts = Object.entries(SEGMENT_KEYWORDS).map(([k,v])=>`<option value="${k}">${k} ${v.name}</option>`).join("");
    rBox.innerHTML = pend.map(p => `<div style="background:#FFFBEB;border:1px solid #FCD34D;border-radius:7px;padding:9px;margin-bottom:7px;">
      <div style="display:flex;justify-content:space-between;font-size:11.5px;margin-bottom:3px;"><b>⚠️ ${p.short_name}</b><span class="badge b-amber">匹配度 ${p.llm_confidence}</span></div>
      <div style="font-size:11px;color:#78350F;margin-bottom:6px;">依据：${p.evidence_snippet}</div>
      ${canApprove
        ? `<div style="display:flex;gap:5px;"><select id="rv-${p.map_id}" style="flex:1;">${opts}</select><button class="btn btn-sm btn-accent" onclick="confirmReview('${p.map_id}')">复核锁定</button></div>`
        : `<div style="font-size:11px;color:#92400E;">🔒 需「专家审核员」或「系统管理员」身份方可锁定归类</div>`}
    </div>`).join("");
    if (canApprove) pend.forEach(p => { const el = document.getElementById(`rv-${p.map_id}`); if(el) el.value = p.segment_code; });
  }

  const auditBox = document.getElementById("audit-log-box");
  if (!canViewAudit) {
    auditBox.innerHTML = `<div style="padding:14px;font-size:12px;color:#64748b;background:#F8FAFC;">🔒 当前身份为【领导只读】，数据变更审计流水仅对研究员、审核员及管理员开放查看。</div>`;
  } else {
    const roleNow = typeof getCurrentRole === "function" ? getCurrentRole() : "admin";
    const subEl = document.getElementById("audit-role-sub");
    if (subEl) subEl.textContent = roleNow === "admin"
      ? "管理员视图：完整记录每次导入、修订、打标与审批（支持导出审计流水）"
      : (roleNow === "reviewer" ? "审核员视图：可审阅全站数据变更与复核轨迹" : "研究员视图：展示近期数据变更记录（导出需管理员权限）");
    auditBox.innerHTML = `<table class="data-tbl">
      <thead><tr><th>时间</th><th>操作身份</th><th>类型</th><th>变更详情</th></tr></thead>
      <tbody>${DB.auditLogs.slice(0,20).map(l => `<tr>
        <td style="font-size:10.5px;white-space:nowrap;">${escapeText((l.event_time||"").slice(5))}</td>
        <td style="font-size:10.5px;white-space:nowrap;">${escapeText(l.operator_role||"研究员")}</td>
        <td><span class="badge b-navy">${escapeText(l.action_type)}</span></td>
        <td style="font-size:11px;">${escapeText(l.change_detail)}</td>
      </tr>`).join("")}</tbody></table>`;
  }
}

function exportAuditLogCSV() {
  if (typeof requireRole === "function" && !requireRole("admin", "导出数据治理审计流水")) return;
  const rows = [["时间","操作身份","动作类型","目标信用代码","变更详情"],
    ...DB.auditLogs.map(l => [l.event_time||"", l.operator_role||"", l.action_type||"", l.target_credit_code||"", l.change_detail||""])];
  download(new Blob(["\uFEFF" + rows.map(r => r.map(csvField).join(",")).join("\r\n")], {type:"text/csv;charset=utf-8;"}), "数据治理变更审计流水.csv");
  showToast("✅ 已导出数据治理变更审计流水 CSV");
}

function confirmReview(mapId) {
  if (typeof requireRole === "function" && !requireRole("reviewer", "执行专家复核锁定")) return;
  const m = DB.chainMappings.find(x => x.map_id === mapId); if (!m) return;
  const tc = document.getElementById(`rv-${mapId}`).value;
  m.segment_code = tc; m.chain_layer = SEGMENT_KEYWORDS[tc].layer; m.segment_name = SEGMENT_KEYWORDS[tc].name;
  removeCross(m.credit_code,tc);m.llm_confidence = 0.98; m.review_status = "研究员已人工复核锁定";
  pushAudit("HUMAN_REVIEW", m.credit_code, `人工专家复核[${m.short_name}]锁定至 [${tc} ${m.segment_name}]`);
  refreshAllViews();
  showToast(`✅ 已完成对【${m.short_name}】的人工专家复核，全站产业链统计已同步刷新！`);
}

function exportCurrentCSV() {
  const list = getFilteredDirectoryList();
  const cols = ["credit_code","enterprise_name","short_name","district","highest_tier","segment_code","segment_name","invention_patents","standards_count","rd_personnel_ratio_pct","custom_tags"];
  const csv = "\uFEFF" + cols.join(",") + "\n" + list.map(r => cols.map(c => csvField(r[c])).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], {type:"text/csv;charset=utf-8;"}));
  a.download = `北京市AI产业链筛选导出_${list.length}家.csv`; a.click();
}

