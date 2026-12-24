// ==================== Production Commercial Core: Real Auth, Beijing GIS Map, Dynamic Policy Engine, Ticket Loop, Smart QA 2.0 ====================

// ---------- 1. Real Token Authentication & Backend Hydration ----------
const prodAuth = {
  token: "",
  user: null,
  serverConnected: false,
  strictAuth: false
};

function authHeaders() {
  const h = typeof collabHeaders === "function" ? collabHeaders() : {"Content-Type": "application/json"};
  if (prodAuth.token) h["Authorization"] = "Bearer " + prodAuth.token;
  return h;
}

function loadAuthSession() {
  try {
    const raw = sessionStorage.getItem(storageKey + "-auth");
    if (raw) {
      const obj = JSON.parse(raw);
      prodAuth.token = obj.token || "";
      prodAuth.user = obj.user || null;
    }
  } catch {}
}
function saveAuthSession() {
  try {
    sessionStorage.setItem(storageKey + "-auth", JSON.stringify({token: prodAuth.token, user: prodAuth.user}));
  } catch {}
}

function openAuthModal() {
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  const hint = $("auth-mode-hint");
  if (hint) {
    hint.innerHTML = base
      ? `🟢 <b>生产鉴权模式（已连接后端 ${escapeText(base)}）</b>：请输入账号密码获取签名令牌，后端强制校验角色权限与数据脱敏。`
      : `ℹ️ <b>在线静态体验模式</b>：可选择以下试运行账号快速登录体验 4 级权限视图；部署生产后端（<code>docker compose up -d</code> 或 <code>./start_production.sh</code>）后自动切换为强制令牌鉴权。`;
  }
  const curBox = $("auth-current-box");
  if (curBox) {
    if (prodAuth.user) {
      curBox.style.display = "flex";
      curBox.innerHTML = `<span>当前已登录：<b>${escapeText(prodAuth.user.display_name || prodAuth.user.username)}</b>（角色：${ROLE_META[prodAuth.user.role]?.label || prodAuth.user.role}）</span>
        <button class="btn btn-sm btn-outline" onclick="authLogout()">退出登录</button>`;
    } else {
      curBox.style.display = "none";
    }
  }
  $("auth-modal")?.classList.add("open");
}
function closeAuthModal() { $("auth-modal")?.classList.remove("open"); }
function quickFillLogin(u, p) {
  if ($("auth-username")) $("auth-username").value = u;
  if ($("auth-password")) $("auth-password").value = p;
}

const PILOT_ACCOUNTS = {
  admin: {username: "admin", display_name: "系统管理员", role: "admin", district_scope: ""},
  reviewer: {username: "reviewer", display_name: "专家审核员", role: "reviewer", district_scope: ""},
  researcher: {username: "researcher", display_name: "产业研究员", role: "researcher", district_scope: ""},
  leader: {username: "leader", display_name: "分管领导(只读)", role: "viewer", district_scope: ""}
};

async function submitAuthLogin() {
  const u = ($("auth-username")?.value || "").trim();
  const p = $("auth-password")?.value || "";
  const msg = $("auth-err-msg");
  if (!u || !p) { if (msg) msg.textContent = "请输入账号与密码"; return; }
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (base && typeof fetch === "function") {
    try {
      const resp = await fetch(base + "/api/v1/auth/login", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({username: u, password: p})
      });
      const data = await resp.json();
      if (!resp.ok) { if (msg) msg.textContent = data.error || "登录失败"; return; }
      prodAuth.token = data.token;
      prodAuth.user = data.user;
      prodAuth.serverConnected = true;
      saveAuthSession();
      applyAuthenticatedUser(data.user, true);
      closeAuthModal();
      await syncFromProdBackend();
      return;
    } catch (err) {
      if (msg) msg.textContent = "后端登录请求失败：" + err.message;
      return;
    }
  }
  // Static preview verification against pilot accounts
  const acc = PILOT_ACCOUNTS[u];
  if (!acc || p !== "BeijingAI@2026") {
    if (msg) msg.textContent = "账号或密码错误（试运行默认密码：BeijingAI@2026，可点击下方快捷填入）";
    return;
  }
  prodAuth.token = "";
  prodAuth.user = acc;
  saveAuthSession();
  applyAuthenticatedUser(acc, true);
  closeAuthModal();
}

function applyAuthenticatedUser(user, notify = false) {
  if (!user) return;
  if ($("collab-role")) {
    $("collab-role").value = user.role;
    $("collab-role").disabled = Boolean(prodAuth.serverConnected && prodAuth.strictAuth);
  }
  if ($("collab-user")) $("collab-user").value = user.display_name || user.username;
  if (typeof applyRoleUI === "function") applyRoleUI(notify);
  if ($("hdr-role-btn")) {
    const meta = ROLE_META[user.role] || ROLE_META.viewer;
    $("hdr-role-btn").textContent = `${meta.icon} ${user.display_name || user.username}（${meta.label}）`;
  }
}

async function authLogout() {
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (base && prodAuth.token && typeof fetch === "function") {
    try { await fetch(base + "/api/v1/auth/logout", {method: "POST", headers: authHeaders(), body: "{}"}); } catch {}
  }
  prodAuth.token = "";
  prodAuth.user = null;
  try { sessionStorage.removeItem(storageKey + "-auth"); } catch {}
  if ($("collab-role")) { $("collab-role").disabled = false; $("collab-role").value = "viewer"; }
  if (typeof applyRoleUI === "function") applyRoleUI(false);
  closeAuthModal();
  showToast?.("已退出登录，当前切换为只读视图");
}

async function syncFromProdBackend() {
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (!base || typeof fetch !== "function") return;
  try {
    const hResp = await fetch(base + "/api/v1/health", {cache: "no-store"});
    if (!hResp.ok) return;
    const health = await hResp.json();
    prodAuth.serverConnected = true;
    prodAuth.strictAuth = Boolean(health.strict_auth);
    if (prodAuth.strictAuth && !prodAuth.token && $("collab-role")) {
      $("collab-role").value = "viewer";
      $("collab-role").disabled = true;
      if (typeof applyRoleUI === "function") applyRoleUI(false);
    }
    // Hydrate dynamic policies & tickets from real server DB
    const [pResp, tResp] = await Promise.all([
      fetch(base + "/api/v1/policies", {headers: authHeaders(), cache: "no-store"}),
      fetch(base + "/api/v1/tickets", {headers: authHeaders(), cache: "no-store"})
    ]);
    if (pResp.ok) {
      const pData = await pResp.json();
      if (Array.isArray(pData.policies) && pData.policies.length) saveDynamicPolicies(pData.policies);
    }
    if (tResp.ok) {
      const tData = await tResp.json();
      if (Array.isArray(tData.tickets)) saveTicketsStore(tData.tickets);
    }
    updateTicketBadge();
  } catch {}
}

// ---------- 2. Interactive Beijing 16-District + E-Town GIS Spatial Heat Map ----------
const BJ_MAP_POLYS = [
  {name:"延庆区", pts:"85,18 195,12 208,65 130,86 72,62", cx:142, cy:50},
  {name:"怀柔区", pts:"195,12 310,18 332,96 248,118 208,65", cx:262, cy:68},
  {name:"密云区", pts:"310,18 462,24 470,120 356,126 332,96", cx:394, cy:76},
  {name:"昌平区", pts:"130,86 248,118 258,176 168,176 124,132", cx:190, cy:140},
  {name:"顺义区", pts:"248,118 356,126 374,186 294,198 258,176", cx:314, cy:158},
  {name:"平谷区", pts:"356,126 470,120 478,196 374,186", cx:422, cy:158},
  {name:"门头沟区", pts:"32,145 124,132 168,176 154,238 66,246 28,202", cx:98, cy:196},
  {name:"海淀区", pts:"168,176 258,176 252,232 186,238 154,238", cx:206, cy:208},
  {name:"朝阳区", pts:"258,176 322,198 326,266 266,266 252,232", cx:292, cy:228},
  {name:"石景山区", pts:"154,238 198,238 198,266 154,266", cx:176, cy:254},
  {name:"西城区", pts:"198,236 228,236 228,266 198,266", cx:213, cy:252},
  {name:"东城区", pts:"228,236 256,236 256,266 228,266", cx:242, cy:252},
  {name:"丰台区", pts:"154,266 266,266 262,306 162,308", cx:210, cy:288},
  {name:"通州区", pts:"322,198 416,204 426,316 326,310 326,266", cx:374, cy:262},
  {name:"房山区", pts:"44,246 154,246 162,308 176,368 62,364 36,306", cx:106, cy:314},
  {name:"大兴区", pts:"162,308 278,306 318,376 176,378", cx:236, cy:348},
  {name:"经开区", pts:"266,276 326,276 326,322 278,322", cx:298, cy:300}
];

function buildBeijingMapSVG(rows, opts = {}) {
  const clickFn = opts.clickFn || "drillMapDistrict";
  const countMap = {}, highMap = {}, segMap = {};
  (rows || []).forEach(e => {
    const d = e.district || "";
    countMap[d] = (countMap[d] || 0) + 1;
    const isHi = e.highest_tier ? HIGH_TIERS.has(e.highest_tier) : (Array.isArray(e.qualifications) && e.qualifications.some(q => q.includes("小巨人") || q.includes("冠军")));
    if (isHi) highMap[d] = (highMap[d] || 0) + 1;
    const sn = e.segment_name || (SEGMENT_KEYWORDS[e.segment_code]?.name || "");
    if (!segMap[d]) segMap[d] = {};
    if (sn) segMap[d][sn] = (segMap[d][sn] || 0) + 1;
  });
  const maxC = Math.max(1, ...Object.values(countMap));
  const fillFor = c => {
    if (!c) return "#F1F5F9";
    const r = c / maxC;
    if (r >= 0.7) return "#1E3A8A";
    if (r >= 0.35) return "#2563EB";
    if (r >= 0.12) return "#60A5FA";
    return "#BFDBFE";
  };
  const polys = BJ_MAP_POLYS.map(p => {
    const c = countMap[p.name] || 0;
    const h = highMap[p.name] || 0;
    const topSeg = Object.entries(segMap[p.name] || {}).sort((a,b) => b[1] - a[1])[0]?.[0] || "暂无";
    const fill = fillFor(c);
    const txtColor = (c / maxC >= 0.35) ? "#FFFFFF" : "#0F172A";
    const tip = `<b>${p.name}</b><br>AI 企业数：<b>${c} 家</b> ｜ 高阶主体：<b>${h} 家</b><br>主导赛道：${topSeg}<br><i>点击下钻查看该区企业名单</i>`;
    return `<g style="cursor:pointer" onclick="${clickFn}('${p.name}')" onmousemove="showTip(event,'${tip.replace(/'/g, "\\'")}')" onmouseout="hideTip()">
      <polygon points="${p.pts}" fill="${fill}" stroke="#FFFFFF" stroke-width="1.6"/>
      <text x="${p.cx}" y="${p.cy - 2}" text-anchor="middle" font-size="${p.name.length > 3 ? 8.5 : 9.5}" font-weight="700" fill="${txtColor}">${p.name.replace("区","")}</text>
      <text x="${p.cx}" y="${p.cy + 10}" text-anchor="middle" font-size="9" font-weight="600" fill="${txtColor}">${c}家</text>
    </g>`;
  }).join("");
  return `<svg viewBox="0 0 500 395" style="width:100%;max-height:310px;background:#FAFCFF;border:1px solid var(--border-light);border-radius:8px;display:block;">
    ${polys}
    <g transform="translate(14,368)">
      <text x="0" y="0" font-size="9.5" fill="#475569">热力图例：</text>
      <rect x="52" y="-9" width="14" height="9" fill="#F1F5F9" stroke="#CBD5E1"/><text x="69" y="0" font-size="9" fill="#64748b">0</text>
      <rect x="84" y="-9" width="14" height="9" fill="#BFDBFE"/><text x="101" y="0" font-size="9" fill="#64748b">低</text>
      <rect x="118" y="-9" width="14" height="9" fill="#60A5FA"/><text x="135" y="0" font-size="9" fill="#64748b">中</text>
      <rect x="152" y="-9" width="14" height="9" fill="#2563EB"/><text x="169" y="0" font-size="9" fill="#64748b">高</text>
      <rect x="186" y="-9" width="14" height="9" fill="#1E3A8A"/><text x="203" y="0" font-size="9" fill="#64748b">核心极</text>
    </g>
  </svg>`;
}

function drillMapDistrict(distName) {
  if ($("demo") && !$("demo").hidden) {
    drillToDirectory(distName, "");
  } else {
    if ($("pub-d")) { $("pub-d").value = distName; renderPublic(); $("pub-list")?.scrollIntoView?.({block: "start"}); }
  }
}

function renderBeijingGISMap() {
  const box = $("beijing-gis-map");
  if (!box) return;
  const srcMode = $("gis-source-sel")?.value || "public";
  const rows = srcMode === "public" ? (DB.publicRows || []) : getScopedMaster();
  box.innerHTML = buildBeijingMapSVG(rows, {clickFn: srcMode === "public" ? "drillMapPublicFromDemo" : "drillMapDistrict"});
}
function drillMapPublicFromDemo(distName) {
  useMode(true);
  if ($("pub-d")) { $("pub-d").value = distName; renderPublic(); $("pub-list")?.scrollIntoView?.({block: "start"}); }
}

// ---------- 3. Dynamic Configurable Policy Matching Engine ----------
const DEFAULT_DYNAMIC_POLICIES = [
  {policy_id:"POL_COMPUTE", title:"北京市人工智能算力券专项补贴", dept:"市经信局 / 市科委", benefit:"最高按年度算力采购额 20% 给予补贴",
   rule_desc:"处于大模型/多模态/具身智能/智算云等核心赛道，且研发人员占比 ≥ 40%",
   rules:{segments:["L1-03","L2-01","L2-02","L2-03","L2-04"], min_rd:40, min_pat:0, tiers:[], need_no_rd_center:false, keyword:""}},
  {policy_id:"POL_FIRST_SW", title:"首版次软件与行业大模型示范应用奖励", dept:"市经信局", benefit:"纳入示范目录并优先对接政府采购场景",
   rule_desc:"位于行业应用或关键技术层，且具备有效发明专利 ≥ 15 项",
   rules:{segments:["L2-01","L2-02","L2-03","L2-04","L3-01","L3-02","L3-03","L3-04"], min_rd:0, min_pat:15, tiers:[], need_no_rd_center:false, keyword:""}},
  {policy_id:"POL_LG_AWARD", title:"国家级专精特新“小巨人”高质量奖励", dept:"工信部 / 市经信局", benefit:"重点资金奖补 + 金融授信绿色通道",
   rule_desc:"已获评国家级专精特新“小巨人”或制造业单项冠军企业",
   rules:{segments:[], min_rd:0, min_pat:0, tiers:["专精特新“小巨人”企业","制造业单项冠军企业"], need_no_rd_center:false, keyword:""}},
  {policy_id:"POL_RD_CTR", title:"市级企业技术中心 / 研发机构创建支持", dept:"市科委 / 市经信局", benefit:"研发设备后补助与重点实验室共建优先",
   rule_desc:"尚未获评市级研发机构，且发明专利 ≥ 20 项、研发占比 ≥ 45%",
   rules:{segments:[], min_rd:45, min_pat:20, tiers:[], need_no_rd_center:true, keyword:""}},
  {policy_id:"POL_STD_GREEN", title:"AI 国家/行业标准制定资助计划", dept:"市市场监管局 / 市经信局", benefit:"牵头/参与标准制定专项资金奖励",
   rule_desc:"有效发明专利 ≥ 10 项且研发占比 ≥ 35% 的标准起草核心梯队",
   rules:{segments:[], min_rd:35, min_pat:10, tiers:[], need_no_rd_center:false, keyword:""}}
];

function loadDynamicPolicies() {
  try {
    const raw = localStorage.getItem(storageKey + "-dyn-policies");
    if (raw) {
      const arr = JSON.parse(raw);
      if (Array.isArray(arr) && arr.length) return arr;
    }
  } catch {}
  return JSON.parse(JSON.stringify(DEFAULT_DYNAMIC_POLICIES));
}
function saveDynamicPolicies(list) {
  try { localStorage.setItem(storageKey + "-dyn-policies", JSON.stringify(list)); } catch {}
}
function evalPolicyRule(pol, e) {
  const r = pol.rules || {};
  if (Array.isArray(r.segments) && r.segments.length && !r.segments.includes(e.segment_code)) return false;
  if (Array.isArray(r.tiers) && r.tiers.length && !r.tiers.includes(e.highest_tier)) return false;
  if (Number(r.min_pat || 0) > 0 && (!e.hasPat || e.invention_patents < Number(r.min_pat))) return false;
  if (Number(r.min_rd || 0) > 0 && (!e.hasRD || e.rd_personnel_ratio_pct < Number(r.min_rd))) return false;
  if (r.need_no_rd_center && e.has_municipal_rd_center !== "否") return false;
  if (r.keyword && !`${e.enterprise_name} ${e.core_product} ${e.custom_tags} ${e.segment_name}`.toLowerCase().includes(String(r.keyword).toLowerCase())) return false;
  return true;
}

// Override renderPolicyMatchView with dynamic configurable policy engine
renderPolicyMatchView = function() {
  const box = $("policy-match-box"); if (!box) return;
  const policies = loadDynamicPolicies();
  const master = getScopedMaster();
  const canEdit = typeof canRole === "function" ? canRole("researcher") : true;
  const canDel = typeof canRole === "function" ? canRole("reviewer") : true;
  if (!policies.some(p => p.policy_id === activePolicyClauseId)) activePolicyClauseId = policies[0]?.policy_id || "";

  const cards = policies.map(p => {
    const hits = master.filter(e => evalPolicyRule(p, e));
    const active = activePolicyClauseId === p.policy_id;
    return `<div class="bn-item${active?" active":""}" style="background:${active?"#EFF6FF":"#fff"};border:1.5px solid ${active?"#2563EB":"#CBD5E1"};padding:10px 12px" onclick="activePolicyClauseId='${p.policy_id}';renderPolicyMatchView()">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
        <b style="color:#0f2942;font-size:13px">${escapeText(p.title)}</b>
        <div style="display:flex;gap:4px;align-items:center">
          <span class="badge b-green">免申即享 ${hits.length} 家</span>
          ${canDel && policies.length > 1 ? `<button class="btn btn-sm btn-outline" style="padding:1px 6px" onclick="event.stopPropagation();deleteDynamicPolicy('${p.policy_id}')">删除</button>` : ""}
        </div>
      </div>
      <div style="font-size:11.5px;color:#475569;margin-top:3px"><b>主管部门：</b>${escapeText(p.dept)} ｜ <b>红利：</b>${escapeText(p.benefit)}<br><b>匹配规则：</b>${escapeText(p.rule_desc)}</div>
    </div>`;
  }).join("");

  const cur = policies.find(p => p.policy_id === activePolicyClauseId) || policies[0];
  const matched = cur ? master.filter(e => evalPolicyRule(cur, e)) : [];
  box.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px">
    <div style="font-size:12px;color:#475569">支持后台动态新增与配置结构化政策条款，实时与企业标签和量化要素自动比对。</div>
    ${canEdit ? `<button class="btn btn-sm btn-primary" onclick="openPolicyBuilderModal()">＋ 新增/配置政策条款</button>` : ""}
  </div>
  <div style="display:grid;grid-template-columns:1fr 1.25fr;gap:12px">
    <div><div style="font-weight:700;color:#0f2942;margin-bottom:6px;font-size:12.5px">📋 动态政策条款库（共 ${policies.length} 项）</div>${cards}</div>
    <div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:6px;flex-wrap:wrap">
        <div style="font-weight:700;color:#0f2942;font-size:12.5px">🎯 【${escapeText(cur?.title || "")}】免申即享匹配名单（${matched.length} 家）</div>
        <button class="btn btn-sm btn-primary" onclick="exportDynamicPolicyCSV('${cur?.policy_id || ""}')">📥 导出拟享名单(.csv)</button>
      </div>
      <div class="table-wrap" style="max-height:380px"><table class="data-tbl">
        <thead><tr><th>企业</th><th>区域</th><th>培育梯队</th><th>细分环节</th><th>专利/研发占比</th></tr></thead>
        <tbody>${matched.map(e => `<tr class="clickable-row" onclick="openEnterpriseDrawer('${e.credit_code}')">
          <td><b>${escapeText(e.short_name)}</b><br><small>${e.credit_code}</small></td>
          <td>${escapeText(e.district)}</td><td><span class="badge b-blue">${e.highest_tier.replace("中小企业","")}</span></td>
          <td>${escapeText(e.segment_name.slice(0,8))}</td><td>${e.invention_patents}项 / ${e.rd_personnel_ratio_pct}%</td>
        </tr>`).join("") || `<tr><td colspan="5" style="text-align:center;color:#64748b">当前筛选范围内暂无匹配企业</td></tr>`}</tbody>
      </table></div>
    </div>
  </div>`;
};

function openPolicyBuilderModal() {
  if (typeof requireRole === "function" && !requireRole("researcher", "配置政策匹配条款")) return;
  const segBox = $("pb-segs");
  if (segBox) {
    segBox.innerHTML = DB.taxonomy.map(t => `<label style="display:inline-flex;align-items:center;gap:3px;font-size:11.5px;margin:2px 6px 2px 0"><input type="checkbox" class="pb-seg-chk" value="${t.segment_code}">${t.segment_code} ${t.segment_name.slice(0,7)}</label>`).join("");
  }
  $("policy-builder-modal")?.classList.add("open");
}
function closePolicyBuilderModal() { $("policy-builder-modal")?.classList.remove("open"); }

async function saveDynamicPolicy() {
  if (typeof requireRole === "function" && !requireRole("researcher", "保存政策条款")) return;
  const title = ($("pb-title")?.value || "").trim();
  if (!title) { showToast("请填写政策条款标题", true); return; }
  const dept = ($("pb-dept")?.value || "").trim() || "市经信局";
  const benefit = ($("pb-benefit")?.value || "").trim() || "资金奖补与示范场景优先";
  const segs = [...document.querySelectorAll(".pb-seg-chk:checked")].map(el => el.value);
  const minPat = Number($("pb-min-pat")?.value || 0);
  const minRd = Number($("pb-min-rd")?.value || 0);
  const tierVal = $("pb-tier")?.value || "";
  const needNoCtr = Boolean($("pb-no-ctr")?.checked);
  const kw = ($("pb-kw")?.value || "").trim();
  const descParts = [];
  if (segs.length) descParts.push(`环节限定(${segs.join("/")})`);
  if (tierVal) descParts.push(`梯队=${tierVal}`);
  if (minPat > 0) descParts.push(`发明专利≥${minPat}项`);
  if (minRd > 0) descParts.push(`研发占比≥${minRd}%`);
  if (needNoCtr) descParts.push("尚无市级研发中心");
  if (kw) descParts.push(`命中关键词「${kw}」`);
  const pol = {
    policy_id: "POL_" + Date.now().toString(36).toUpperCase(),
    title, dept, benefit,
    rule_desc: descParts.join(" 且 ") || "全量开放匹配",
    rules: {segments: segs, min_pat: minPat, min_rd: minRd, tiers: tierVal ? [tierVal] : [], need_no_rd_center: needNoCtr, keyword: kw}
  };
  const list = loadDynamicPolicies();
  list.unshift(pol);
  saveDynamicPolicies(list);
  activePolicyClauseId = pol.policy_id;
  pushAudit("POLICY_ADD", pol.policy_id, `新增动态政策条款[${title}]（${pol.rule_desc}）`);
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (base && typeof fetch === "function") {
    try { await fetch(base + "/api/v1/policies", {method: "POST", headers: authHeaders(), body: JSON.stringify(pol)}); } catch {}
  }
  closePolicyBuilderModal();
  renderPolicyMatchView();
  showToast(`✅ 已保存政策条款「${title}」并完成自动匹配`);
}

async function deleteDynamicPolicy(pid) {
  if (typeof requireRole === "function" && !requireRole("reviewer", "停用政策条款")) return;
  const list = loadDynamicPolicies().filter(p => p.policy_id !== pid);
  saveDynamicPolicies(list);
  pushAudit("POLICY_DEL", pid, `停用政策条款[${pid}]`);
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (base && typeof fetch === "function") {
    try { await fetch(base + "/api/v1/policies/delete", {method: "POST", headers: authHeaders(), body: JSON.stringify({policy_id: pid})}); } catch {}
  }
  renderPolicyMatchView();
  showToast("已停用该政策条款");
}

function exportDynamicPolicyCSV(pid) {
  const cur = loadDynamicPolicies().find(p => p.policy_id === pid); if (!cur) return;
  const matched = getScopedMaster().filter(e => evalPolicyRule(cur, e));
  const rows = [["政策名称","企业信用代码","企业简称","区域","培育梯队","产业链环节","发明专利","研发占比(%)"],
    ...matched.map(e => [cur.title, e.credit_code, e.short_name, e.district, e.highest_tier, e.segment_name, e.invention_patents, e.rd_personnel_ratio_pct])];
  download(new Blob(["\uFEFF" + rows.map(r => r.map(csvField).join(",")).join("\r\n")], {type:"text/csv;charset=utf-8;"}), `${cur.title}_免申即享名单.csv`);
  showToast(`✅ 已导出「${cur.title}」免申即享名单（${matched.length} 家）`);
}

// ---------- 4. Enterprise Visit & Risk Follow-up Work-Order Loop (走访调研与风险预警工单) ----------
const DEFAULT_LOCAL_TICKETS = [
  {ticket_id:"TK-2026-001", ticket_type:"重点企业走访", priority:"高", status:"跟进中", credit_code:"91110108MA01KP2T5U", enterprise_name:"北京智谱华章科技有限公司", district:"海淀区", title:"大模型算力券兑现与行业示范场景对接回访", assignee:"大模型研究组·张工", notes:"已完成首轮走访，企业反馈希望加快跨区智算中心高速互联协同。", resolution:"", updated_at:"2026-12-20"},
  {ticket_id:"TK-2026-002", ticket_type:"补链风险核查", priority:"高", status:"待分派", credit_code:"91110108MA0044ED5J", enterprise_name:"中科寒武纪科技股份有限公司", district:"海淀区", title:"国产训练芯片下游大模型生态适配进度核查", assignee:"算力设施组", notes:"处于产业链高中心性咽喉节点，建议季度跟踪下游 7 家骨干企业适配情况。", resolution:"", updated_at:"2026-12-21"},
  {ticket_id:"TK-2026-003", ticket_type:"梯队升格辅导", priority:"中", status:"已闭环", credit_code:"91110108MA01RWUG4Y", enterprise_name:"摩尔线程智能科技（北京）有限责任公司", district:"海淀区", title:"专精特新“小巨人”高质量复核及市级研发中心配套服务", assignee:"梯队培育组·李工", notes:"已核对发明专利与研发占比达标情况。", resolution:"已纳入重点培育库并完成政策红利定向推送。", updated_at:"2026-12-18"}
];

function loadTicketsStore() {
  try {
    const raw = localStorage.getItem(storageKey + "-tickets");
    if (raw) { const arr = JSON.parse(raw); if (Array.isArray(arr)) return arr; }
  } catch {}
  return JSON.parse(JSON.stringify(DEFAULT_LOCAL_TICKETS));
}
function saveTicketsStore(arr) {
  try { localStorage.setItem(storageKey + "-tickets", JSON.stringify(arr)); } catch {}
  updateTicketBadge();
}
function updateTicketBadge() {
  const btn = $("hdr-tickets-btn"); if (!btn) return;
  const openCnt = loadTicketsStore().filter(t => t.status !== "已闭环").length;
  btn.textContent = `📋 走访与工单${openCnt ? " (" + openCnt + ")" : ""}`;
}

function openTicketsModal(prefill = null) {
  if (prefill) {
    if ($("tk-ent-name")) $("tk-ent-name").value = prefill.name || "";
    if ($("tk-cc")) $("tk-cc").value = prefill.cc || "";
    if ($("tk-dist")) $("tk-dist").value = prefill.district || "";
    if ($("tk-title")) $("tk-title").value = `${prefill.name || ""} 专题走访与政策服务跟进`;
  }
  renderTicketsModal();
  $("tickets-modal")?.classList.add("open");
}
function closeTicketsModal() { $("tickets-modal")?.classList.remove("open"); }

function renderTicketsModal() {
  const box = $("tickets-list-box"); if (!box) return;
  const statusFilter = $("tk-filter-status")?.value || "";
  const all = loadTicketsStore();
  const rows = all.filter(t => !statusFilter || t.status === statusFilter);
  const canEdit = typeof canRole === "function" ? canRole("researcher") : true;
  if ($("tk-create-box")) $("tk-create-box").style.display = canEdit ? "block" : "none";
  const stBadge = s => s === "已闭环" ? "b-green" : (s === "跟进中" ? "b-blue" : "b-amber");

  // Auto-detected governance alerts (real data checks, no fabrication!)
  const master = getFullMaster();
  const missingDataCount = master.filter(e => e.missingMetrics.length > 0).length;
  const alertBar = `<div style="background:#FFFBEB;border:1px solid #FCD34D;border-radius:7px;padding:8px 11px;margin-bottom:10px;font-size:12px;color:#92400E;">
    🔔 <b>数据巡检自动提示：</b>当前在库待处理工单 <b>${all.filter(t=>t.status!=="已闭环").length}</b> 条（高优先级 ${all.filter(t=>t.priority==="高"&&t.status!=="已闭环").length} 条）｜ 监测到 <b>${missingDataCount}</b> 家企业存在待核补全指标，建议优先派单核查。
  </div>`;

  box.innerHTML = alertBar + (rows.length ? `<div class="table-wrap" style="max-height:330px"><table class="data-tbl">
    <thead><tr><th>工单号 / 类型</th><th>目标企业</th><th>事项与走访记录</th><th>责任人</th><th>状态</th><th>闭环操作</th></tr></thead>
    <tbody>${rows.map(t => `<tr>
      <td style="white-space:nowrap"><code>${escapeText(t.ticket_id)}</code><br><span class="badge ${t.priority==='高'?'b-red':'b-navy'}">${escapeText(t.ticket_type)}·${escapeText(t.priority)}</span></td>
      <td><b>${escapeText(t.enterprise_name)}</b><br><small style="color:#64748b">${escapeText(t.district)}</small></td>
      <td><b>${escapeText(t.title)}</b><div style="font-size:11px;color:#475569;margin-top:2px">${escapeText(t.notes||"")}${t.resolution?`<br><span style="color:#15803D">✅ 闭环结论：${escapeText(t.resolution)}</span>`:""}</div></td>
      <td style="white-space:nowrap">${escapeText(t.assignee||"-")}</td>
      <td><span class="badge ${stBadge(t.status)}">${escapeText(t.status)}</span></td>
      <td style="white-space:nowrap">${canEdit ? (t.status === "待分派"
        ? `<button class="btn btn-sm btn-primary" onclick="advanceTicketStatus('${t.ticket_id}','跟进中')">接单跟进</button>`
        : (t.status === "跟进中" ? `<button class="btn btn-sm btn-accent" onclick="closeTicketWithNote('${t.ticket_id}')">回访闭环</button>` : `<span style="color:#15803D;font-size:11px">已归档</span>`))
        : `<span style="color:#64748b;font-size:11px">只读</span>`}</td>
    </tr>`).join("")}</tbody></table></div>` : `<div style="padding:14px;color:#64748b;text-align:center">暂无对应状态工单</div>`);
}

async function submitNewTicket() {
  if (typeof requireRole === "function" && !requireRole("researcher", "发起走访/预警工单")) return;
  const ent = ($("tk-ent-name")?.value || "").trim();
  const title = ($("tk-title")?.value || "").trim();
  if (!ent || !title) { showToast("请填写企业名称与工单事项", true); return; }
  const tk = {
    ticket_id: "TK-" + new Date().toISOString().slice(0,10).replace(/-/g,"") + "-" + Math.floor(100 + Math.random()*900),
    ticket_type: $("tk-type")?.value || "重点企业走访",
    priority: $("tk-prio")?.value || "中",
    status: "待分派",
    credit_code: ($("tk-cc")?.value || "").trim(),
    enterprise_name: ent,
    district: ($("tk-dist")?.value || "").trim(),
    title,
    assignee: ($("tk-assignee")?.value || "").trim() || ($("collab-user")?.value || "规划所研究员"),
    notes: ($("tk-notes")?.value || "").trim(),
    resolution: "",
    updated_at: new Date().toISOString().slice(0,10)
  };
  const list = loadTicketsStore();
  list.unshift(tk);
  saveTicketsStore(list);
  pushAudit("TICKET_CREATE", tk.credit_code || tk.ticket_id, `发起${tk.ticket_type}工单[${ent}]：${title}`);
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (base && typeof fetch === "function") {
    try { await fetch(base + "/api/v1/tickets", {method: "POST", headers: authHeaders(), body: JSON.stringify(tk)}); } catch {}
  }
  if ($("tk-title")) $("tk-title").value = "";
  if ($("tk-notes")) $("tk-notes").value = "";
  renderTicketsModal();
  showToast(`✅ 已创建工单 ${tk.ticket_id}（${ent}）`);
}

async function advanceTicketStatus(tid, newStatus, resolution = "") {
  if (typeof requireRole === "function" && !requireRole("researcher", "更新工单进度")) return;
  const list = loadTicketsStore();
  const tk = list.find(t => t.ticket_id === tid); if (!tk) return;
  tk.status = newStatus;
  if (resolution) tk.resolution = resolution;
  tk.updated_at = new Date().toISOString().slice(0,10);
  saveTicketsStore(list);
  pushAudit("TICKET_UPDATE", tk.credit_code || tid, `更新工单[${tk.enterprise_name}]状态 → ${newStatus}`);
  const base = typeof detectSyncBase === "function" ? detectSyncBase() : "";
  if (base && typeof fetch === "function") {
    try { await fetch(base + "/api/v1/tickets/update", {method: "POST", headers: authHeaders(), body: JSON.stringify({ticket_id: tid, status: newStatus, resolution})}); } catch {}
  }
  renderTicketsModal();
  showToast(`✅ 工单 ${tid} 已更新为「${newStatus}」`);
}

function closeTicketWithNote(tid) {
  const note = prompt("请输入回访闭环结论（例如：已完成政策匹配并对接算力券申报）：", "已完成企业回访与政策服务对接，诉求已闭环");
  if (note === null) return;
  advanceTicketStatus(tid, "已闭环", note.trim() || "已回访闭环");
}

// ---------- 5. Smart QA 2.0 (Comparison, Rankings, Counts, Tickets + Optional Intranet LLM) ----------
const _origRunSmartQA = typeof runSmartQA === "function" ? runSmartQA : null;
runSmartQA = function(preset) {
  const inp = $("smart-qa-input"), out = $("smart-qa-output");
  if (!inp || !out) return;
  if (typeof preset === "string") inp.value = preset;
  const q = inp.value.trim();
  if (!q) { out.hidden = true; return; }
  const master = getFullMaster();
  const pub = DB.publicRows || [];

  // Multi-district comparison: e.g. "对比海淀和朝阳" / "海淀和经开区哪个多"
  const allDists = ["海淀","朝阳","经开","亦庄","昌平","丰台","石景山","门头沟","西城","东城","顺义","通州","大兴","房山","怀柔","密云","平谷","延庆"];
  const hitDists = [...new Set(allDists.filter(d => q.includes(d)).map(d => d === "亦庄" ? "经开区" : d + "区"))];
  if (hitDists.length >= 2 && /对比|比较|哪个多|差距|谁高/.test(q)) {
    const stats = hitDists.map(d => {
      const pRows = pub.filter(r => r.district === d);
      const mRows = master.filter(e => e.district === d);
      const hi = mRows.filter(e => HIGH_TIERS.has(e.highest_tier)).length;
      const medPat = mRows.length ? Math.round(medianArr(mRows.map(e => e.invention_patents))) : 0;
      return `<b>${d}</b>：公开核验 AI 企业 <b>${pRows.length}</b> 家（分析样本 ${mRows.length} 家，高阶主体 ${hi} 家，发明专利中位数 ${medPat} 项）`;
    });
    out.innerHTML = `<div><b>💡 智能问数（区域对比分析）：</b>${stats.join(" ｜ ")}。 <button class="btn btn-sm btn-outline" onclick="useMode(false);switchTab('tab-macro',document.querySelectorAll('.tab-btn')[0])">查看北京 16 区地图热力 →</button></div>`;
    out.hidden = false; return;
  }

  // Ranking queries: 专利前5 / 研发占比最高 / 创新尖兵
  if (/专利前|专利最多|创新尖兵|研发占比最高|研发最高/.test(q)) {
    const byRd = /研发/.test(q);
    const top5 = [...master].sort((a,b) => byRd ? (b.rd_personnel_ratio_pct - a.rd_personnel_ratio_pct) : (b.invention_patents - a.invention_patents)).slice(0, 5);
    out.innerHTML = `<div><b>💡 智能问数（${byRd?"研发强度":"有效发明专利"} Top 5）：</b>` +
      top5.map((e,i) => `<button class="tag-chip" style="cursor:pointer" onclick="useMode(false);openEnterpriseDrawer('${e.credit_code}')">#${i+1} ${escapeText(e.short_name)}（${byRd ? e.rd_personnel_ratio_pct + "%" : e.invention_patents + "项"}）</button>`).join(" ") +
      ` <button class="btn btn-sm btn-outline" onclick="useMode(false);switchTab('tab-pk',document.querySelectorAll('.tab-btn')[2]);switchPKSubView('boards')">查看四张重点榜单 →</button></div>`;
    out.hidden = false; return;
  }

  // Ticket status query
  if (/工单|走访|预警|待办/.test(q)) {
    const tks = loadTicketsStore();
    const open = tks.filter(t => t.status !== "已闭环");
    out.innerHTML = `<div><b>💡 智能问数（走访与预警工单）：</b>当前共有 <b>${tks.length}</b> 条工单，其中待处理/跟进中 <b>${open.length}</b> 条：` +
      open.slice(0,4).map(t => `<span class="tag-chip">${escapeText(t.enterprise_name)} · ${escapeText(t.status)}</span>`).join(" ") +
      ` <button class="btn btn-sm btn-primary" onclick="openTicketsModal()">打开工单工作台 →</button></div>`;
    out.hidden = false; return;
  }

  // Tier counts
  if (/小巨人有多少|多少家小巨人|龙头有多少/.test(q)) {
    const isLg = /小巨人/.test(q);
    const pCnt = pub.filter(r => r.qualifications.some(x => x.includes(isLg ? "小巨人" : "龙头"))).length;
    const mCnt = master.filter(e => e.highest_tier.includes(isLg ? "小巨人" : "龙头")).length;
    out.innerHTML = `<div><b>💡 智能问数（培育梯队统计）：</b>公开披露库中含「${isLg?"专精特新小巨人":"产业链龙头"}」身份的企业共 <b>${pCnt}</b> 家；深度分析样本中处于该梯队的共 <b>${mCnt}</b> 家。</div>`;
    out.hidden = false; return;
  }

  if (_origRunSmartQA) _origRunSmartQA(preset);
};

// Auto-init auth session, ticket badge, Beijing GIS map on DOM ready
if (typeof window !== "undefined") {
  window.addEventListener("DOMContentLoaded", () => {
    loadAuthSession();
    if (prodAuth.user) applyAuthenticatedUser(prodAuth.user, false);
    updateTicketBadge();
    syncFromProdBackend();
  });
}
