// ==================== Module 1 & 2 Completions + High-Value Analytics & Governance Plus ====================

// 1. Governance Dictionaries: Tag System, Classification Axes, 3-Level Chain Taxonomy, Metric Dictionary
const DEFAULT_TAG_SCHEMA = [
  {code:"TAG_CORE_LLM", name:"基座大模型", domain:"枚举/布尔", def:"自研参数级通用或行业大语言/多模态模型并通过公开验证", owner:"大模型研究组", version:"v2.1", updated:"2026-11-15"},
  {code:"TAG_COMPUTE_DOM", name:"国产算力替代", domain:"枚举/布尔", def:"具备自主AI加速芯片、智算集群或异构混训国产化适配能力", owner:"算力设施组", version:"v2.0", updated:"2026-11-10"},
  {code:"TAG_EMBODIED", name:"具身智能与机器人", domain:"枚举/布尔", def:"聚焦人形机器人本体、灵巧手、运动控制或具身世界模型", owner:"智能硬件组", version:"v1.8", updated:"2026-10-28"},
  {code:"TAG_CAC_FILED", name:"网信办AI备案", domain:"关联/自动", def:"在国家网信办北京属地生成式AI服务清单中有正式备案/登记编号", owner:"数据治理组", version:"v2.4", updated:"2026-11-01"},
  {code:"TAG_CHAIN_HUB", name:"产业链关键枢纽", domain:"计算/自动", def:"在配套网络中处于高中心性或结构洞桥梁位置，带动多家上下游企业", owner:"图谱分析组", version:"v1.5", updated:"2026-10-20"},
  {code:"TAG_SEED_LG", name:"小巨人重点储备", domain:"计算/自动", def:"距国家级专精特新“小巨人”仅差1~2项指标的高潜成长型中小企业", owner:"梯队培育组", version:"v1.9", updated:"2026-11-18"}
];

const DEFAULT_CLASS_AXES = [
  {axis:"所属行政区/经开区", multi:false, values:"海淀区、朝阳区、经开区、昌平区、丰台区、石景山区等16区", source:"工商注册/经信局公告", configurable:true},
  {axis:"产业园区/载体", multi:false, values:"中关村软件园、亦庄信创园、京西智谷、东升科技园等", source:"企业档案与园区名录", configurable:true},
  {axis:"培育梯队类型", multi:true, values:"科技型中小企业、创新型中小企业、专精特新、小巨人、制造业单项冠军、产业链龙头", source:"工信部/市经信局认定", configurable:true},
  {axis:"产业链主/兼营环节", multi:true, values:"3大层 × 12核心环节（主环节唯一 + 兼营环节可多挂）", source:"规则初判+专家复核", configurable:true},
  {axis:"国民经济行业分类", multi:false, values:"GB/T 4754 门类/大类（支持市监/企查CSV批量补全）", source:"工商登记/市监共享", configurable:true},
  {axis:"资本与上市阶段", multi:false, values:"科创板/主板/港股/北交所上市、独角兽、成长期融资、未上市", source:"交易所年报/公开披露", configurable:true},
  {axis:"登记存续状态", multi:false, values:"存续/在营、迁入待核、退出培育库", source:"市场监管登记库", configurable:true}
];

const DEFAULT_SUBNODES = {
  "L1-01":["GPU/GPGPU训练芯片","NPU/ASIC推理加速卡","存算一体与可重构芯片","高速互连与存储硬件"],
  "L1-02":["激光雷达与毫米波雷达","光学动捕与空间计算感知","MEMS与智能工业传感器","视觉成像模组"],
  "L1-03":["万卡智算集群与算力租赁","异构混训调度平台","算力池化与云原生底座"],
  "L1-04":["多模态高质量语料库","专业数据采集与众包标注","向量数据库与合成数据"],
  "L2-01":["通用基座大语言模型","多模态视觉/视频生成模型","代码与端侧轻量化模型"],
  "L2-02":["AI深度学习框架","大模型推理加速引擎","AI安全护栏与内容鉴伪"],
  "L2-03":["计算机视觉与三维重建","智能语音交互与声学","跨模态检索与数字人"],
  "L2-04":["人形机器人整机与本体","具身操作大模型与仿真","移动底盘与特种机器人"],
  "L3-01":["L2+/L4自动驾驶方案","智能网联座舱与车路协同","仿真测试与高精定位"],
  "L3-02":["AI辅助诊疗与影像识别","AI制药与生命科学计算","科学计算AI4S平台"],
  "L3-03":["工业质检与预测性维护","数字孪生与智能排产","电力/能源智能调度"],
  "L3-04":["智慧政务与城市治理","智能金融风控与投研","企业级AI Agent与办公协同"]
};

const METRIC_DICTIONARY = [
  {name:"区位熵 (LQ_ij)", formula:"(i区j环节企业数 / i区总企业数) ÷ (全市j环节数 / 全市总数)", threshold:"LQ ≥ 1.25 且本区≥2家为专业化集聚极；LQ ≥ 2.5 为强高地", owner:"空间结构组"},
  {name:"赫芬达尔指数 (HHI_j)", formula:"Σ (各区占j环节企业数比例)²，取值 0～1", threshold:"≥0.52 高度集中；0.30–0.52 中度集中；<0.30 相对分散", owner:"空间结构组"},
  {name:"前四区集中度 (CR4)", formula:"该环节企业数排名前 4 个行政区的企业数之和 ÷ 该环节总数", threshold:"CR4 ≥ 80% 高度聚集；60%–80% 中度聚集", owner:"空间结构组"},
  {name:"本地配套耦合率 (LCR)", formula:"存在本地上下游关联的企业数 ÷ 范围内企业总数", threshold:"衡量北京市域内产业链本地循环与自我配套紧密度", owner:"产业链图谱组"},
  {name:"五维薄弱度 (V_j)", formula:"[1 − (w1·S + w2·H + w3·I + w4·C + w5·T)] × 100（0–100分）", threshold:"Top-3稳健率≥65%为优先核查硬短板；健康度≥62为相对领先", owner:"产业评估组"},
  {name:"6 维能力雷达分", formula:"梯度资质、专利标准、软著商标、研发密度、政采活跃、科技奖项（0–100分）", threshold:"专利/软著/政采取对数平滑，避免单一极值掩盖短板", owner:"重点企业组"},
  {name:"Burt 结构洞桥梁分", formula:"(1 − min(1, Σ(p_uv + Σ p_uq·p_qv)²)) × 100", threshold:"分数越高代表企业跨环节桥接能力越强，属关键枢纽节点", owner:"图谱分析组"},
  {name:"小巨人升格概率预测", formula:"基于硬门槛满足度、发明专利动量、研发强度与梯度阶梯的综合评分", threshold:"≥75% 近期冲刺主力；50%–75% 重点补短板梯队；<50% 长期孵化", owner:"梯度培育组"}
];

function loadGovStore(key, fallback) {
  try {
    const raw = localStorage.getItem(storageKey + "-gov-" + key);
    if (raw) return JSON.parse(raw);
  } catch {}
  return JSON.parse(JSON.stringify(fallback));
}
function saveGovStore(key, val) {
  try { localStorage.setItem(storageKey + "-gov-" + key, JSON.stringify(val)); } catch {}
}

let govModalTab = "tags";
function openGovDictModal(tab = "tags") {
  govModalTab = tab;
  renderGovDictModal();
  document.getElementById("gov-dict-modal")?.classList.add("open");
}
function closeGovDictModal() {
  document.getElementById("gov-dict-modal")?.classList.remove("open");
}
function switchGovDictTab(tab) {
  govModalTab = tab;
  renderGovDictModal();
}
function renderGovDictModal() {
  const canEdit = typeof canRole === "function" ? canRole("researcher") : true;
  for (const k of ["tags", "axes", "chain", "metrics"]) {
    const btn = document.getElementById("gov-tab-btn-" + k);
    if (btn) btn.setAttribute("aria-pressed", String(govModalTab === k));
  }
  const box = document.getElementById("gov-dict-body");
  if (!box) return;

  if (govModalTab === "tags") {
    const tags = loadGovStore("tags", DEFAULT_TAG_SCHEMA);
    const form = canEdit ? `<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:7px;padding:10px;margin-bottom:10px;">
      <div style="font-weight:700;font-size:12.5px;color:#0f2942;margin-bottom:6px">＋ 新增或更新标签定义（自动版本递增并记入审计流水）</div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:6px;margin-bottom:6px">
        <input id="gov-tag-code" type="text" placeholder="标签编码如 TAG_VOICE">
        <input id="gov-tag-name" type="text" placeholder="标签名称如 智能语音">
        <input id="gov-tag-owner" type="text" placeholder="责任组/人" value="${escapeText($("collab-user")?.value||"规划所研究员")}">
        <select id="gov-tag-domain"><option value="枚举/布尔">枚举/布尔</option><option value="数值分级">数值分级</option><option value="规则自动">规则自动</option><option value="人工标注">人工标注</option></select>
      </div>
      <div style="display:flex;gap:6px">
        <input id="gov-tag-def" type="text" placeholder="口径定义与判定标准说明..." style="flex:1">
        <button class="btn btn-sm btn-primary" onclick="saveGovTagSchema()">保存标签定义</button>
      </div>
    </div>` : "";
    box.innerHTML = form + `<div class="table-wrap" style="max-height:360px"><table class="data-tbl">
      <thead><tr><th>标签编码</th><th>标签名称</th><th>值域</th><th>口径定义</th><th>责任人</th><th>版本</th><th>更新日期</th></tr></thead>
      <tbody>${tags.map(t => `<tr>
        <td><code>${escapeText(t.code)}</code></td><td><b>${escapeText(t.name)}</b></td><td><span class="badge b-blue">${escapeText(t.domain)}</span></td>
        <td>${escapeText(t.def)}</td><td>${escapeText(t.owner)}</td><td><span class="badge b-navy">${escapeText(t.version)}</span></td><td>${escapeText(t.updated)}</td>
      </tr>`).join("")}</tbody></table></div>`;
  } else if (govModalTab === "axes") {
    const axes = loadGovStore("axes", DEFAULT_CLASS_AXES);
    const form = canEdit ? `<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:7px;padding:10px;margin-bottom:10px;display:flex;gap:6px;flex-wrap:wrap">
      <input id="gov-axis-name" type="text" placeholder="新增分类维度名（如：所有制结构）" style="flex:1;min-width:160px">
      <input id="gov-axis-vals" type="text" placeholder="可选值域（如：国有、民营、外资、混合所有制）" style="flex:1.6;min-width:220px">
      <label style="display:flex;align-items:center;gap:4px;font-size:12px"><input id="gov-axis-multi" type="checkbox"> 支持一企多值</label>
      <button class="btn btn-sm btn-primary" onclick="addGovAxis()">＋ 添加分类维度</button>
    </div>` : "";
    box.innerHTML = form + `<div class="table-wrap" style="max-height:360px"><table class="data-tbl">
      <thead><tr><th>分类维度轴</th><th>取值模式</th><th>值域说明</th><th>数据来源</th></tr></thead>
      <tbody>${axes.map(a => `<tr>
        <td><b>${escapeText(a.axis)}</b></td>
        <td><span class="badge ${a.multi?"b-green":"b-navy"}">${a.multi?"一企多值":"单值主归属"}</span></td>
        <td>${escapeText(a.values)}</td><td>${escapeText(a.source)}</td>
      </tr>`).join("")}</tbody></table></div>`;
  } else if (govModalTab === "chain") {
    const subnodes = loadGovStore("subnodes", DEFAULT_SUBNODES);
    const layers = ["基础支撑层", "关键技术层", "行业应用层"];
    const form = canEdit ? `<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:7px;padding:10px;margin-bottom:10px;display:flex;gap:6px;flex-wrap:wrap">
      <select id="gov-sub-seg" style="min-width:200px">${DB.taxonomy.map(t=>`<option value="${t.segment_code}">${t.segment_code} ${t.segment_name}</option>`).join("")}</select>
      <input id="gov-sub-name" type="text" placeholder="新增三级细分节点名称（如：AI端侧推理芯片）" style="flex:1;min-width:200px">
      <button class="btn btn-sm btn-primary" onclick="addChainSubnode()">＋ 添加三级节点</button>
    </div>` : "";
    box.innerHTML = form + layers.map(ly => {
      const segs = DB.taxonomy.filter(t => t.chain_layer === ly);
      return `<div style="margin-bottom:10px;border:1px solid #cbd5e1;border-radius:8px;padding:10px;background:#f8fafc">
        <div style="font-weight:700;color:#0f2942;margin-bottom:6px">📂 一级链层：${ly}（${segs.length} 个核心环节）</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px">
          ${segs.map(s => {
            const nodes = subnodes[s.segment_code] || [];
            return `<div style="background:#fff;border:1px solid #e2e8f0;border-radius:6px;padding:8px">
              <div style="font-weight:700;font-size:12px;color:#1e3a8a">${s.segment_code} ${escapeText(s.segment_name)}</div>
              <div style="margin-top:5px;display:flex;flex-wrap:wrap;gap:4px">${nodes.map(n=>`<span class="tag-chip">${escapeText(n)}</span>`).join("")}</div>
            </div>`;
          }).join("")}
        </div>
      </div>`;
    }).join("");
  } else {
    box.innerHTML = `<div class="table-wrap" style="max-height:400px"><table class="data-tbl">
      <thead><tr><th>指标名称</th><th>计算公式与定义</th><th>研判标准 / 用途</th><th>口径维护</th></tr></thead>
      <tbody>${METRIC_DICTIONARY.map(m => `<tr>
        <td style="white-space:nowrap"><b>${escapeText(m.name)}</b></td>
        <td><code>${escapeText(m.formula)}</code></td>
        <td>${escapeText(m.threshold)}</td>
        <td style="white-space:nowrap">${escapeText(m.owner)}</td>
      </tr>`).join("")}</tbody></table></div>`;
  }
}
function saveGovTagSchema() {
  if (typeof requireRole === "function" && !requireRole("researcher", "维护标签体系字典")) return;
  const code = ($("gov-tag-code")?.value || "").trim().toUpperCase();
  const name = ($("gov-tag-name")?.value || "").trim();
  const owner = ($("gov-tag-owner")?.value || "").trim() || "规划所研究员";
  const domain = $("gov-tag-domain")?.value || "枚举/布尔";
  const def = ($("gov-tag-def")?.value || "").trim();
  if (!code || !name || !def) { showToast("请填写标签编码、名称与口径定义", true); return; }
  const tags = loadGovStore("tags", DEFAULT_TAG_SCHEMA);
  const idx = tags.findIndex(t => t.code === code);
  const today = new Date().toISOString().slice(0, 10);
  if (idx >= 0) {
    const oldV = parseFloat(String(tags[idx].version || "v1.0").replace(/^v/i, "")) || 1.0;
    tags[idx] = {code, name, domain, def, owner, version: "v" + (oldV + 0.1).toFixed(1), updated: today};
    pushAudit("TAG_SCHEMA_UPDATE", code, `修订标签体系[${name}]至 ${tags[idx].version}（责任人：${owner}）`);
  } else {
    tags.unshift({code, name, domain, def, owner, version: "v1.0", updated: today});
    pushAudit("TAG_SCHEMA_ADD", code, `新增标签定义[${name}]（值域：${domain}，责任人：${owner}）`);
  }
  saveGovStore("tags", tags);
  renderGovDictModal();
  if (typeof renderReviewAndAudit === "function") renderReviewAndAudit();
  showToast(`✅ 已保存标签定义「${name}」并记录版本变更`);
}
function addGovAxis() {
  if (typeof requireRole === "function" && !requireRole("researcher", "配置分类维度")) return;
  const axis = ($("gov-axis-name")?.value || "").trim();
  const values = ($("gov-axis-vals")?.value || "").trim();
  const multi = Boolean($("gov-axis-multi")?.checked);
  if (!axis || !values) { showToast("请填写分类维度名称与值域", true); return; }
  const axes = loadGovStore("axes", DEFAULT_CLASS_AXES);
  axes.push({axis, multi, values, source: "研究工作台自定义", configurable: true});
  saveGovStore("axes", axes);
  pushAudit("AXIS_ADD", "TAXONOMY", `新增分类维度轴[${axis}]（${multi?"一企多值":"单值"}）`);
  renderGovDictModal();
  showToast(`✅ 已新增分类维度「${axis}」`);
}
function addChainSubnode() {
  if (typeof requireRole === "function" && !requireRole("researcher", "维护产业链三级字典")) return;
  const seg = $("gov-sub-seg")?.value;
  const name = ($("gov-sub-name")?.value || "").trim();
  if (!seg || !name) { showToast("请选择所属环节并填写细分节点名称", true); return; }
  const subnodes = loadGovStore("subnodes", DEFAULT_SUBNODES);
  if (!subnodes[seg]) subnodes[seg] = [];
  if (!subnodes[seg].includes(name)) subnodes[seg].push(name);
  saveGovStore("subnodes", subnodes);
  pushAudit("TAXONOMY_SUBNODE", seg, `在环节[${seg}]新增三级细分节点[${name}]`);
  renderGovDictModal();
  showToast(`✅ 已在 ${seg} 新增三级细分节点「${name}」`);
}

// 2. Cultivation Pool Lifecycle (Enroll / Upgrade / Exit) & Cross-Segment Management
function promoteEnterpriseTier(cc) {
  if (typeof requireRole === "function" && !requireRole("researcher", "执行培育梯队升格")) return;
  const ent = DB.enterprises.find(e => e.credit_code === cc);
  const met = DB.metrics.find(m => m.credit_code === cc);
  if (!ent || !met) return;
  const idx = TIER_ORDER.indexOf(ent.highest_tier);
  if (idx < 0 || idx >= TIER_ORDER.length - 1) { showToast("该企业已处于最高梯队层级", false); return; }
  const oldTier = ent.highest_tier, nextTier = TIER_ORDER[idx + 1];
  ent.highest_tier = nextTier;
  ent.is_sme = NON_SME_TIERS.has(nextTier) ? "否" : "是";
  met.highest_tier = nextTier;
  const today = new Date().toISOString().slice(0, 10);
  DB.qualifications.push({
    qual_id: "Q" + (DB.qualifications.length + 101), credit_code: cc, short_name: ent.short_name,
    qualification_type: nextTier, qualification_level: HIGH_TIERS.has(nextTier) ? "国家级" : "省市级",
    batch_name: "培育库升格", valid_from: today, valid_to: null, status: "有效", issuing_authority: "培育库动态管理"
  });
  pushAudit("TIER_PROMOTE", cc, `培育梯队升格[${ent.short_name}]: ${oldTier} → ${nextTier}`);
  refreshAllViews();
  openEnterpriseDrawer(cc);
  showToast(`🚀 已将「${ent.short_name}」升格至【${nextTier}】`);
}
function recordQualEvent(cc, qualType, statusLabel) {
  if (typeof requireRole === "function" && !requireRole("researcher", "维护培育库入库/退出")) return;
  const ent = DB.enterprises.find(e => e.credit_code === cc); if (!ent) return;
  const today = new Date().toISOString().slice(0, 10);
  DB.qualifications.push({
    qual_id: "Q" + (DB.qualifications.length + 101), credit_code: cc, short_name: ent.short_name,
    qualification_type: qualType, qualification_level: qualType.includes("小巨人") || qualType.includes("高新技术") ? "国家级" : "省市级",
    batch_name: statusLabel === "已退出" ? "培育库退出" : "培育库入库", valid_from: today, valid_to: statusLabel === "已退出" ? today : null,
    status: statusLabel, issuing_authority: "培育库动态管理"
  });
  pushAudit(statusLabel === "已退出" ? "TIER_EXIT" : "TIER_ENROLL", cc, `培育库${statusLabel}[${ent.short_name}]: ${qualType}`);
  refreshAllViews();
  openEnterpriseDrawer(cc);
  showToast(`✅ 已登记「${ent.short_name}」${qualType}（${statusLabel}）`);
}
function addCrossSegmentOnline(cc, segCode) {
  if (typeof requireRole === "function" && !requireRole("researcher", "维护兼营环节挂接")) return;
  const ent = DB.enterprises.find(e => e.credit_code === cc);
  const seg = SEGMENT_KEYWORDS[segCode];
  if (!ent || !seg) return;
  if (DB.chainMappings.some(m => m.credit_code === cc && m.segment_code === segCode)) {
    showToast("该企业已挂接该产业链环节", true); return;
  }
  DB.chainMappings.push({
    map_id: "M" + (DB.chainMappings.length + 200), credit_code: cc, short_name: ent.short_name,
    segment_code: segCode, chain_layer: seg.layer, segment_name: seg.name,
    role_type: "跨界协同", core_product: ent.business_scope || "", llm_confidence: 0.96,
    evidence_snippet: "研究员人工挂接兼营环节", review_status: "研究员已确认"
  });
  pushAudit("CROSS_SEG_ADD", cc, `为[${ent.short_name}]新增兼营环节 [${segCode} ${seg.name}]`);
  refreshAllViews();
  openEnterpriseDrawer(cc);
  showToast(`✅ 已为「${ent.short_name}」新增兼营环节【${seg.name}】`);
}

// 3. Module 2 Enhancements: Cross-Matrix Toggle, Time Trends & Park Ranking, CR4, Summary CSV
function renderCrossMatrixExtra() {
  const mode = $("cross-matrix-axis")?.value || "dist-seg";
  if (mode === "dist-seg") {
    if ($("lq-mode-sel")) $("lq-mode-sel").style.display = "";
    if ($("lq-poles-box")) $("lq-poles-box").style.display = "";
    renderLQAndHHI();
    return;
  }
  if ($("lq-mode-sel")) $("lq-mode-sel").style.display = "none";
  if ($("lq-poles-box")) $("lq-poles-box").style.display = "none";
  const master = getScopedMaster();
  const tax = scopedTaxonomy();
  if (mode === "tier-seg") {
    const tiers = TIER_ORDER.filter(t => master.some(e => e.highest_tier === t));
    const ths = `<th>培育类型(合计)</th>` + tax.map(t => `<th title="${t.segment_name}">${t.segment_code}<br><span style="font-weight:400;font-size:9.5px">${t.segment_name.slice(0,5)}</span></th>`).join("");
    const trs = tiers.map(tr => {
      const sub = master.filter(e => e.highest_tier === tr);
      const tds = tax.map(t => {
        const cnt = sub.filter(e => e.segment_code === t.segment_code).length;
        const bg = cnt >= 5 ? "#1B365D" : (cnt >= 2 ? "#2563EB" : (cnt ? "#DBEAFE" : "transparent"));
        const fg = cnt >= 2 ? "#fff" : (cnt ? "#1E3A8A" : "#94A3B8");
        return cnt
          ? `<td><div class="lq-cell" style="background:${bg};color:${fg}" onclick="resetDirFilters();$('f-tier').value='${tr}';$('f-seg').value='${t.segment_code}';renderDirectory();switchTab('tab-dir',document.querySelectorAll('.tab-btn')[5])">${cnt}</div></td>`
          : `<td style="color:#94A3B8">0</td>`;
      }).join("");
      return `<tr><td style="font-weight:700;white-space:nowrap">${tr.replace("中小企业","")}(${sub.length})</td>${tds}</tr>`;
    }).join("");
    $("lq-matrix-box").innerHTML = `<table class="data-tbl lq-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
  } else if (mode === "dist-tier") {
    const dists = [...new Set(master.map(e => e.district))].sort((a,b) => master.filter(e=>e.district===b).length - master.filter(e=>e.district===a).length);
    const tiers = TIER_ORDER.filter(t => master.some(e => e.highest_tier === t));
    const ths = `<th>区域(合计)</th>` + tiers.map(t => `<th>${t.replace("中小企业","").replace("企业","")}</th>`).join("");
    const trs = dists.map(d => {
      const sub = master.filter(e => e.district === d);
      const tds = tiers.map(tr => {
        const cnt = sub.filter(e => e.highest_tier === tr).length;
        const bg = cnt >= 8 ? "#1B365D" : (cnt >= 3 ? "#2563EB" : (cnt ? "#DBEAFE" : "transparent"));
        const fg = cnt >= 3 ? "#fff" : (cnt ? "#1E3A8A" : "#94A3B8");
        return cnt
          ? `<td><div class="lq-cell" style="background:${bg};color:${fg}" onclick="resetDirFilters();$('f-dist').value='${d}';$('f-tier').value='${tr}';renderDirectory();switchTab('tab-dir',document.querySelectorAll('.tab-btn')[5])">${cnt}</div></td>`
          : `<td style="color:#94A3B8">0</td>`;
      }).join("");
      return `<tr><td style="font-weight:700;white-space:nowrap">${d}(${sub.length})</td>${tds}</tr>`;
    }).join("");
    $("lq-matrix-box").innerHTML = `<table class="data-tbl lq-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table>`;
  }
}

function renderTimeTrendsAndParks() {
  const tBox = $("time-trend-box"), pBox = $("park-dist-box");
  if (!tBox && !pBox) return;
  const master = getScopedMaster();

  // Time trends from real founded_year + qualification valid_from years
  if (tBox) {
    const years = [2016,2017,2018,2019,2020,2021,2022,2023,2024,2025,2026];
    const foundedByY = {}, qualByY = {};
    years.forEach(y => { foundedByY[y] = 0; qualByY[y] = 0; });
    master.forEach(e => {
      const fy = Number(e.founded_year || String(e.founded_date || "").slice(0, 4));
      if (fy >= 2016 && fy <= 2026) foundedByY[fy]++;
    });
    const scopedSet = new Set(master.map(e => e.credit_code));
    (DB.qualifications || []).forEach(q => {
      if (!scopedSet.has(q.credit_code)) return;
      const y = Number(String(q.valid_from || "").slice(0, 4));
      if (y >= 2016 && y <= 2026) qualByY[y]++;
    });
    const maxV = Math.max(1, ...years.map(y => Math.max(foundedByY[y], qualByY[y])));
    const W = 520, H = 195, pL = 36, pR = 14, pT = 22, pB = 28;
    const bw = (W - pL - pR) / years.length;
    const bars = years.map((y, i) => {
      const x = pL + i * bw + 4;
      const h1 = (foundedByY[y] / maxV) * (H - pT - pB);
      const h2 = (qualByY[y] / maxV) * (H - pT - pB);
      return `<rect x="${x}" y="${H-pB-h1}" width="${bw*0.36}" height="${h1}" rx="2" fill="#2563EB"><title>${y}年新设企业：${foundedByY[y]} 家</title></rect>
        <rect x="${x+bw*0.38}" y="${H-pB-h2}" width="${bw*0.36}" height="${h2}" rx="2" fill="#0D9488"><title>${y}年梯队认定/升格：${qualByY[y]} 次</title></rect>
        <text x="${x+bw*0.36}" y="${H-10}" text-anchor="middle" font-size="9.5" fill="#475569">${String(y).slice(2)}年</text>`;
    }).join("");
    const promotes = (DB.auditLogs || []).filter(l => ["TIER_PROMOTE","TIER_ENROLL","TIER_EXIT","BATCH_UPSERT"].includes(l.action_type)).length;
    tBox.innerHTML = `<div style="display:flex;gap:12px;font-size:11.5px;color:#475569;margin-bottom:6px;flex-wrap:wrap">
      <span><i style="display:inline-block;width:10px;height:10px;background:#2563EB;border-radius:2px;margin-right:4px"></i>当年新设企业</span>
      <span><i style="display:inline-block;width:10px;height:10px;background:#0D9488;border-radius:2px;margin-right:4px"></i>梯队认定/升格频次</span>
      <span style="margin-left:auto">近期动态变更记录：<b>${promotes}</b> 次</span>
    </div>
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;background:#FAFCFF;border:1px solid var(--border-light);border-radius:7px;">
      <line x1="${pL}" y1="${H-pB}" x2="${W-pR}" y2="${H-pB}" stroke="#CBD5E1"/>${bars}
    </svg>`;
  }

  // Industrial park distribution ranking
  if (pBox) {
    const map = {};
    master.forEach(e => {
      const pk = e.industrial_park || (e.district + "重点产业载体");
      if (!map[pk]) map[pk] = {park: pk, dist: e.district, cnt: 0, high: 0, segs: {}};
      map[pk].cnt++;
      if (HIGH_TIERS.has(e.highest_tier)) map[pk].high++;
      map[pk].segs[e.segment_name] = (map[pk].segs[e.segment_name] || 0) + 1;
    });
    const list = Object.values(map).sort((a,b) => b.cnt - a.cnt || b.high - a.high).slice(0, 12);
    pBox.innerHTML = `<div class="table-wrap" style="max-height:225px"><table class="data-tbl">
      <thead><tr><th>产业园区 / 重点载体</th><th>所属区</th><th>企业数</th><th>高阶主体</th><th>主导赛道</th></tr></thead>
      <tbody>${list.map(p => {
        const topSeg = Object.entries(p.segs).sort((a,b)=>b[1]-a[1])[0]?.[0] || "-";
        return `<tr class="clickable-row" onclick="resetDirFilters();$('f-kw').value='${escapeText(p.park)}';renderDirectory();switchTab('tab-dir',document.querySelectorAll('.tab-btn')[5])">
          <td><b>${escapeText(p.park)}</b></td><td>${escapeText(p.dist)}</td><td><b>${p.cnt}</b></td>
          <td><span class="badge b-navy">${p.high}</span></td><td>${escapeText(topSeg.slice(0,9))}</td>
        </tr>`;
      }).join("")}</tbody></table></div>`;
  }
}

function exportSummaryReportCSV() {
  const {hhiRows} = computeSpatialLQHHI();
  const master = getScopedMaster();
  const rows = [["细分环节代码","细分环节名称","企业数","高阶主体数","空间HHI","首位聚集区","首位占比(%)","集聚特征"],
    ...hhiRows.map(r => {
      const hi = master.filter(e => e.segment_code === r.code && HIGH_TIERS.has(e.highest_tier)).length;
      return [r.code, r.name, r.cnt, hi, r.cnt ? r.hhi : "", r.topD, r.cnt ? r.topSh : "", r.pat];
    })];
  download(new Blob(["\uFEFF" + rows.map(r => r.map(csvField).join(",")).join("\r\n")], {type:"text/csv;charset=utf-8;"}), "北京AI产业链结构统计汇总报表.csv");
  showToast("✅ 已导出多维结构统计汇总报表 (.csv)");
}

// 4. Bonus #2 Local Coupling Rate + Bonus #4 Weak-Link Action & Investment Attraction List
function renderWeakActionList() {
  const box = $("weak-action-box"); if (!box) return;
  const master = getScopedMaster();
  const ccs = new Set(master.map(e => e.credit_code));
  const coupled = new Set();
  (DB.supplyEdges || []).forEach(ed => {
    if (ccs.has(ed.upstream_credit_code) && ccs.has(ed.downstream_credit_code)) {
      coupled.add(ed.upstream_credit_code); coupled.add(ed.downstream_credit_code);
    }
  });
  const totalLcr = master.length ? (coupled.size / master.length * 100).toFixed(1) : "0.0";
  const layerStats = ["基础支撑层","关键技术层","行业应用层"].map(ly => {
    const sub = master.filter(e => e.chain_layer === ly);
    const c = sub.filter(e => coupled.has(e.credit_code)).length;
    return {ly, total: sub.length, c, rate: sub.length ? (c / sub.length * 100).toFixed(1) : "0.0"};
  });
  const {rows} = computeWeakLinksMC();
  const weakTop = rows.filter(r => r.nm >= 3).slice(0, 5);
  const adviceOf = r => {
    const gaps = [];
    if (r.nh < 2) gaps.push("缺国家级小巨人/链主龙头");
    if (Number(r.lcrPct) < 50) gaps.push("本地上下游配套偏低");
    if (r.medP < 25) gaps.push("核心发明专利储备偏薄");
    if (!gaps.length) gaps.push("腰部高成长梯队待增厚");
    const target = r.layer === "基础支撑层"
      ? "靶向招引国产芯片/高端传感/高质量语料标杆企业，配套算力券与首台套订单"
      : (r.layer === "关键技术层" ? "推动链主联合高校院所共建研发中心，加速框架/具身本体梯队升格" : "开放政务/医疗/工业示范场景，以订单牵引本地模型与软件企业落地");
    return {gap: gaps.join("；"), target};
  };
  box.innerHTML = `<div style="margin-top:12px;padding:12px 14px;background:#F8FAFC;border:1px solid #CBD5E1;border-radius:8px;">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
      <div>
        <div style="font-weight:700;color:#0f2942;font-size:13.5px;">🔗 产业链本地配套率测算 &amp; 精准补链招商建议清单</div>
        <div style="font-size:11.5px;color:#475569;">全链本地配套耦合率：<b>${totalLcr}%</b>（${coupled.size}/${master.length} 家已形成本地上下游协同）｜ ${layerStats.map(x=>`${x.ly} <b>${x.rate}%</b>`).join(" · ")}</div>
      </div>
      <button class="btn btn-sm btn-outline" onclick="exportWeakAttractionCSV()">📥 导出补链招商清单(.csv)</button>
    </div>
    <div class="table-wrap" style="max-height:240px;"><table class="data-tbl">
      <thead><tr><th>优先补链环节</th><th>所属层</th><th>薄弱分</th><th>本地配套率</th><th>核心缺口诊断</th><th>建议招引与培育举措</th></tr></thead>
      <tbody>${weakTop.map(r => {
        const adv = adviceOf(r);
        return `<tr class="clickable-row" onclick="drillToDirectory('','${r.code}')">
          <td><b>${r.code} ${escapeText(r.name)}</b></td><td>${escapeText(r.layer)}</td>
          <td><span class="badge ${r.vuln>=60?"b-red":"b-amber"}">${r.vuln}</span></td>
          <td><b>${r.lcrPct}%</b></td>
          <td style="color:#991B1B">${adv.gap}</td><td>${adv.target}</td>
        </tr>`;
      }).join("")}</tbody></table></div>
  </div>`;
}
function exportWeakAttractionCSV() {
  const {rows} = computeWeakLinksMC();
  const data = [["环节代码","环节名称","所属层","薄弱风险分","企业数","高阶主体数","本地配套率(%)","Top3稳健率(%)"],
    ...rows.map(r => [r.code, r.name, r.layer, r.vuln, r.nm, r.nh, r.lcrPct, r.top3Prob])];
  download(new Blob(["\uFEFF" + data.map(r => r.map(csvField).join(",")).join("\r\n")], {type:"text/csv;charset=utf-8;"}), "北京AI产业链精准补链招商清单.csv");
  showToast("✅ 已导出精准补链招商清单 (.csv)");
}

// 5. Bonus #3 Four Key Enterprise Leaderboards (inside tab-pk)
let pkSubView = "radar";
function switchPKSubView(view) {
  pkSubView = view;
  const rBox = $("pk-view-radar"), bBox = $("pk-view-boards");
  if (rBox) rBox.hidden = view !== "radar";
  if (bBox) bBox.hidden = view !== "boards";
  $("pk-sub-radar")?.setAttribute("aria-pressed", String(view === "radar"));
  $("pk-sub-boards")?.setAttribute("aria-pressed", String(view === "boards"));
  if (view === "boards") renderFourLeaderboards();
}
function renderFourLeaderboards() {
  const box = $("four-boards-box"); if (!box) return;
  const segSel = $("boards-seg-sel");
  if (segSel && segSel.options.length <= 1) {
    segSel.innerHTML = `<option value="">全部产业链环节</option>` + DB.taxonomy.map(t => `<option value="${t.segment_code}">${t.segment_code} ${t.segment_name}</option>`).join("");
  }
  const segF = segSel?.value || "";
  const list = getScopedMaster().filter(e => !segF || e.segment_code === segF);
  const tierVal = {"产业链龙头企业":6,"制造业单项冠军企业":5,"专精特新“小巨人”企业":4,"专精特新中小企业":3,"创新型中小企业":2,"科技型中小企业":1};
  const deg = {};
  (DB.supplyEdges || []).forEach(ed => { deg[ed.upstream_credit_code] = (deg[ed.upstream_credit_code]||0)+1; deg[ed.downstream_credit_code] = (deg[ed.downstream_credit_code]||0)+1; });

  const b1 = [...list].sort((a,b) => (tierVal[b.highest_tier]||0) - (tierVal[a.highest_tier]||0) || Number(b.revenue_2025_yi||0) - Number(a.revenue_2025_yi||0) || b.invention_patents - a.invention_patents).slice(0, 8);
  const b2 = [...list].sort((a,b) => {
    const score = e => (String(e.capital_stage||"").includes("独角兽")?40:0) + (String(e.growth_signal||"").includes("爆发")||String(e.growth_signal||"").includes("高速")?25:10) + (e.founded_year>=2020?20:0) + Math.min(20, e.rd_personnel_ratio_pct*0.25);
    return score(b) - score(a);
  }).slice(0, 8);
  const b3 = [...list].sort((a,b) => (b.invention_patents + b.standards_count*15 + b.tech_awards_count*20) - (a.invention_patents + a.standards_count*15 + a.tech_awards_count*20)).slice(0, 8);
  const b4 = [...list].sort((a,b) => (b.gov_bid_count*4 + (deg[b.credit_code]||0)*3 + (b.has_municipal_rd_center==="是"?8:0)) - (a.gov_bid_count*4 + (deg[a.credit_code]||0)*3 + (a.has_municipal_rd_center==="是"?8:0))).slice(0, 8);

  const mkCard = (title, sub, arr, metricFn) => `<div style="background:#fff;border:1px solid #cbd5e1;border-radius:8px;padding:10px 12px;">
    <div style="font-weight:700;color:#0f2942;font-size:13px">${title}</div>
    <div style="font-size:11px;color:#64748b;margin-bottom:6px">${sub}</div>
    <table class="data-tbl"><thead><tr><th>#</th><th>企业</th><th>环节</th><th>核心指标</th></tr></thead><tbody>
      ${arr.map((e,i)=>`<tr class="clickable-row" onclick="openEnterpriseDrawer('${e.credit_code}')">
        <td><b>${i+1}</b></td><td><b>${escapeText(e.short_name)}</b><br><small style="color:#64748b">${escapeText(e.district)}</small></td>
        <td>${escapeText(e.segment_name.slice(0,7))}</td><td>${metricFn(e)}</td>
      </tr>`).join("")}
    </tbody></table></div>`;

  box.innerHTML = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:10px">
    ${mkCard("👑 规模龙头榜", "按梯队等级、链主地位与公开营收排序", b1, e => `<span class="badge b-navy">${e.highest_tier.replace("企业","")}</span>${e.revenue_2025_yi?`<br><small>${e.revenue_2025_yi}亿</small>`:""}`)}
    ${mkCard("🚀 成长新锐榜", "按独角兽融资、高成长信号与新生代爆发力排序", b2, e => `<span class="badge b-green">${escapeText((e.capital_stage||"成长期").slice(0,8))}</span><br><small>研发${e.rd_personnel_ratio_pct}%</small>`)}
    ${mkCard("💡 创新尖兵榜", "按发明专利、标准制定与科技奖项综合排序", b3, e => `<b>${e.invention_patents}</b> 专利<br><small>${e.standards_count}标 / ${e.tech_awards_count}奖</small>`)}
    ${mkCard("🏛️ 产业生态贡献榜", "按政采示范订单、上下游带动与研发中心排序", b4, e => `政采<b>${e.gov_bid_count}</b>次<br><small>链上关联 ${deg[e.credit_code]||0} 家</small>`)}
  </div>`;
}

// 6. Module 1 #11 (3-Layer Chain Tree) + Bonus #7 (Link Prediction: Suspected Upstream/Downstream)
let graphSubView = "net";
const ignoredPredPairs = new Set();
function switchGraphSubView(view) {
  graphSubView = view;
  for (const k of ["net", "tree", "pred"]) {
    const sec = $("graph-sub-" + k), btn = $("graph-btn-" + k);
    if (sec) sec.hidden = view !== k;
    if (btn) btn.setAttribute("aria-pressed", String(view === k));
  }
  if (view === "tree") renderChainThreeLayerTree();
  if (view === "pred") renderLinkPredictions();
}
function renderChainThreeLayerTree() {
  const box = $("chain-tree-box"); if (!box) return;
  const master = getScopedMaster();
  const layers = [
    {name:"基础支撑层", desc:"上游底座：芯片、传感器、智算云与训练语料", color:"#1d4ed8"},
    {name:"关键技术层", desc:"中游引擎：基座大模型、框架安全、多模态与具身智能", color:"#0f766e"},
    {name:"行业应用层", desc:"下游赋能：自动驾驶、医疗科研、工业制造与智慧政务", color:"#b45309"}
  ];
  box.innerHTML = layers.map(ly => {
    const segs = DB.taxonomy.filter(t => t.chain_layer === ly.name);
    const lEnts = master.filter(e => e.chain_layer === ly.name);
    return `<div style="border:1.5px solid #cbd5e1;border-left:5px solid ${ly.color};border-radius:8px;padding:10px 12px;margin-bottom:10px;background:#fff">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap">
        <div><b style="font-size:14px;color:${ly.color}">${ly.name}</b> <span style="font-size:12px;color:#475569;margin-left:6px">${ly.desc}</span></div>
        <span class="badge b-navy">共 ${lEnts.length} 家 · 高阶龙头/小巨人 ${lEnts.filter(e=>HIGH_TIERS.has(e.highest_tier)).length} 家</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:8px">
        ${segs.map(s => {
          const ents = lEnts.filter(e => e.segment_code === s.segment_code)
            .sort((a,b) => (HIGH_TIERS.has(b.highest_tier)?1:0) - (HIGH_TIERS.has(a.highest_tier)?1:0) || b.invention_patents - a.invention_patents);
          return `<details open style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:6px;padding:7px 9px">
            <summary style="cursor:pointer;font-weight:700;font-size:12px;color:#0f2942">${s.segment_code} ${escapeText(s.segment_name)}（${ents.length} 家）</summary>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:6px">
              ${ents.map(e => {
                const isLead = e.highest_tier === "产业链龙头企业" || e.highest_tier === "制造业单项冠军企业";
                const isLg = e.highest_tier === "专精特新“小巨人”企业";
                const icon = isLead ? "👑" : (isLg ? "⭐" : "🔧");
                const bg = isLead ? "background:#fef3c7;border-color:#f59e0b;color:#92400e" : (isLg ? "background:#dbeafe;border-color:#93c5fd;color:#1e3a8a" : "");
                return `<button class="tag-chip" style="cursor:pointer;${bg}" onclick="openEnterpriseDrawer('${e.credit_code}')" title="${escapeText(e.highest_tier)} · 点击查看 360° 画像">${icon} ${escapeText(e.short_name)}</button>`;
              }).join("") || "<span style='color:#94a3b8;font-size:11px'>当前筛选范围内暂无企业</span>"}
            </div>
          </details>`;
        }).join("")}
      </div>
    </div>`;
  }).join("");
}

function computePredictedLinks() {
  const master = getScopedMaster();
  const byCode = Object.fromEntries(master.map(e => [e.credit_code, e]));
  const existing = new Set((DB.supplyEdges || []).map(ed => ed.upstream_credit_code + "->" + ed.downstream_credit_code));
  const nbrs = {};
  master.forEach(e => { nbrs[e.credit_code] = new Set(); });
  (DB.supplyEdges || []).forEach(ed => {
    if (nbrs[ed.upstream_credit_code] && nbrs[ed.downstream_credit_code]) {
      nbrs[ed.upstream_credit_code].add(ed.downstream_credit_code);
      nbrs[ed.downstream_credit_code].add(ed.upstream_credit_code);
    }
  });
  const layerOrd = {"基础支撑层":1, "关键技术层":2, "行业应用层":3};
  const preds = [];
  for (const u of master) {
    for (const v of master) {
      if (u.credit_code === v.credit_code) continue;
      if (layerOrd[v.chain_layer] !== layerOrd[u.chain_layer] + 1) continue;
      const key = u.credit_code + "->" + v.credit_code;
      if (existing.has(key) || ignoredPredPairs.has(key)) continue;
      let common = 0, aa = 0;
      for (const w of nbrs[u.credit_code]) {
        if (nbrs[v.credit_code].has(w)) {
          common++;
          aa += 1 / Math.log(Math.max(2, nbrs[w].size + 1));
        }
      }
      const sameDist = u.district === v.district ? 0.35 : 0;
      const tierBonus = (HIGH_TIERS.has(u.highest_tier) ? 0.25 : 0) + (HIGH_TIERS.has(v.highest_tier) ? 0.2 : 0);
      const score = +(aa * 1.4 + common * 0.4 + sameDist + tierBonus).toFixed(2);
      if (common >= 1 || score >= 0.8) {
        const reasons = [];
        if (common) reasons.push(`共享 ${common} 家共同生态伙伴`);
        if (sameDist) reasons.push(`同处${u.district}近地配套`);
        reasons.push(`${u.segment_name.slice(0,6)} → ${v.segment_name.slice(0,6)} 跨层互补`);
        preds.push({u, v, score, rel: `${u.segment_name.slice(0,6)}向${v.segment_name.slice(0,6)}赋能配套（待核实）`, reason: reasons.join(" · ")});
      }
    }
  }
  preds.sort((a,b) => b.score - a.score);
  return preds.slice(0, 12);
}
function renderLinkPredictions() {
  const box = $("link-pred-box"); if (!box) return;
  const preds = computePredictedLinks();
  const canEdit = typeof canRole === "function" ? canRole("researcher") : true;
  if (!preds.length) {
    box.innerHTML = `<div style="padding:14px;color:#64748b;background:#f8fafc;border-radius:7px">当前筛选范围内暂无新的潜在上下游推荐线索。</div>`;
    return;
  }
  box.innerHTML = `<div class="table-wrap" style="max-height:380px"><table class="data-tbl">
    <thead><tr><th>疑似上游企业</th><th>疑似下游企业</th><th>预测得分</th><th>算法推荐理由（标注：待核实）</th><th>操作</th></tr></thead>
    <tbody>${preds.map(p => `<tr>
      <td><b>${escapeText(p.u.short_name)}</b><br><small style="color:#64748b">${escapeText(p.u.segment_name.slice(0,8))}</small></td>
      <td><b>${escapeText(p.v.short_name)}</b><br><small style="color:#64748b">${escapeText(p.v.segment_name.slice(0,8))}</small></td>
      <td><span class="badge b-blue">${p.score.toFixed(2)}</span></td>
      <td><span class="badge b-amber">待核实</span> ${escapeText(p.reason)}</td>
      <td style="white-space:nowrap">${canEdit
        ? `<button class="btn btn-sm btn-primary" onclick="acceptPredictedLink('${p.u.credit_code}','${p.v.credit_code}','${escapeText(p.rel)}')">✅ 核实入图</button>
           <button class="btn btn-sm btn-outline" onclick="ignorePredictedLink('${p.u.credit_code}','${p.v.credit_code}')">忽略</button>`
        : `<span style="font-size:11px;color:#64748b">只读</span>`}</td>
    </tr>`).join("")}</tbody></table></div>`;
}
function acceptPredictedLink(u, v, rel) {
  if (typeof requireRole === "function" && !requireRole("researcher", "确认潜在上下游关系入图")) return;
  const all = getFullMaster();
  const uEnt = all.find(x => x.credit_code === u), vEnt = all.find(x => x.credit_code === v);
  if (!uEnt || !vEnt) return;
  DB.supplyEdges.push({
    edge_id: "E" + crypto.randomUUID(), upstream_credit_code: u, upstream_short_name: uEnt.short_name,
    downstream_credit_code: v, downstream_short_name: vEnt.short_name,
    relation_type: rel.replace("（待核实）", ""), dependency_weight: 0.78, evidence_source: "链路预测经人工核实采纳"
  });
  pushAudit("PRED_EDGE_ACCEPT", u, `核实并采纳潜在关系: [${uEnt.short_name}] → [${vEnt.short_name}]`);
  refreshAllViews();
  renderLinkPredictions();
  showToast(`✅ 已确认并将 [${uEnt.short_name} → ${vEnt.short_name}] 纳入产业链图谱`);
}
function ignorePredictedLink(u, v) {
  ignoredPredPairs.add(u + "->" + v);
  renderLinkPredictions();
}

// 7. Bonus #11 Policy Matching ("免申即享") inside tab-sandbox
const POLICY_CLAUSES = [
  {id:"POL_COMPUTE", title:"北京市人工智能算力券专项补贴", dept:"市经信局 / 市科委", benefit:"最高按年度算力采购额 20% 给予补贴",
   ruleDesc:"处于大模型/多模态/具身智能/智算云等核心赛道，且研发人员占比 ≥ 40%",
   match: e => ["L1-03","L2-01","L2-02","L2-03","L2-04"].includes(e.segment_code) && e.hasRD && e.rd_personnel_ratio_pct >= 40},
  {id:"POL_FIRST_SW", title:"首版次软件与行业大模型示范应用奖励", dept:"市经信局", benefit:"纳入示范目录并优先对接政府采购场景",
   ruleDesc:"位于行业应用或关键技术层，且具备有效发明专利 ≥ 15 项或政采订单 ≥ 2 项",
   match: e => (e.chain_layer === "行业应用层" || e.chain_layer === "关键技术层") && ((e.hasPat && e.invention_patents >= 15) || e.gov_bid_count >= 2)},
  {id:"POL_LG_AWARD", title:"国家级专精特新“小巨人”高质量奖励", dept:"工信部 / 市经信局", benefit:"重点资金奖补 + 金融授信绿色通道",
   ruleDesc:"已获评国家级专精特新“小巨人”或制造业单项冠军企业",
   match: e => e.highest_tier === "专精特新“小巨人”企业" || e.highest_tier === "制造业单项冠军企业"},
  {id:"POL_RD_CTR", title:"市级企业技术中心 / 研发机构创建支持", dept:"市科委 / 市经信局", benefit:"研发设备后补助与重点实验室共建优先",
   ruleDesc:"尚未获评市级研发机构，但发明专利 ≥ 20 项且研发人员占比 ≥ 45% 的高潜主体",
   match: e => e.has_municipal_rd_center === "否" && e.hasPat && e.invention_patents >= 20 && e.hasRD && e.rd_personnel_ratio_pct >= 45},
  {id:"POL_STD_GREEN", title:"AI 国家/行业标准制定资助计划", dept:"市市场监管局 / 市经信局", benefit:"牵头/参与标准制定专项资金奖励",
   ruleDesc:"已参与国标/行标制定（≥1项）或获省部级以上科技奖励",
   match: e => (!e.missingMetrics.includes("standards_count") && e.standards_count >= 1) || e.tech_awards_count >= 1}
];
let sandboxSubView = "sim", activePolicyClauseId = "POL_COMPUTE";
function switchSandboxSubView(view) {
  sandboxSubView = view;
  const s = $("sb-sub-sim"), m = $("sb-sub-match");
  if (s) s.hidden = view !== "sim";
  if (m) m.hidden = view !== "match";
  $("sb-btn-sim")?.setAttribute("aria-pressed", String(view === "sim"));
  $("sb-btn-match")?.setAttribute("aria-pressed", String(view === "match"));
  if (view === "match") renderPolicyMatchView();
}
function renderPolicyMatchView() {
  const box = $("policy-match-box"); if (!box) return;
  const master = getScopedMaster();
  const cards = POLICY_CLAUSES.map(p => {
    const hits = master.filter(p.match);
    const active = activePolicyClauseId === p.id;
    return `<div class="bn-item${active?" active":""}" style="background:${active?"#EFF6FF":"#fff"};border:1.5px solid ${active?"#2563EB":"#CBD5E1"};padding:10px 12px" onclick="activePolicyClauseId='${p.id}';renderPolicyMatchView()">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
        <b style="color:#0f2942;font-size:13px">${p.title}</b>
        <span class="badge b-green">免申即享 ${hits.length} 家</span>
      </div>
      <div style="font-size:11.5px;color:#475569;margin-top:3px"><b>政策红利：</b>${p.benefit} ｜ <b>匹配条件：</b>${p.ruleDesc}</div>
    </div>`;
  }).join("");
  const cur = POLICY_CLAUSES.find(p => p.id === activePolicyClauseId) || POLICY_CLAUSES[0];
  const matched = master.filter(cur.match);
  box.innerHTML = `<div style="display:grid;grid-template-columns:1fr 1.25fr;gap:12px">
    <div><div style="font-weight:700;color:#0f2942;margin-bottom:6px;font-size:12.5px">📋 结构化北京 AI 政策条款库（点击自动比对符合名单）</div>${cards}</div>
    <div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;gap:6px;flex-wrap:wrap">
        <div style="font-weight:700;color:#0f2942;font-size:12.5px">🎯 【${cur.title}】免申即享匹配名单（${matched.length} 家）</div>
        <button class="btn btn-sm btn-primary" onclick="exportPolicyMatchCSV('${cur.id}')">📥 导出拟享名单(.csv)</button>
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
}
function exportPolicyMatchCSV(polId) {
  const cur = POLICY_CLAUSES.find(p => p.id === polId); if (!cur) return;
  const matched = getScopedMaster().filter(cur.match);
  const rows = [["政策名称","企业信用代码","企业简称","区域","培育梯队","产业链环节","发明专利","研发占比(%)"],
    ...matched.map(e => [cur.title, e.credit_code, e.short_name, e.district, e.highest_tier, e.segment_name, e.invention_patents, e.rd_personnel_ratio_pct])];
  download(new Blob(["\uFEFF" + rows.map(r => r.map(csvField).join(",")).join("\r\n")], {type:"text/csv;charset=utf-8;"}), `${cur.title}_免申即享名单.csv`);
  showToast(`✅ 已导出「${cur.title}」免申即享名单（${matched.length} 家）`);
}

// 8. Bonus #12 Local Zero-Hallucination Natural-Language QA ("智能问数")
function runSmartQA(preset) {
  const inp = $("smart-qa-input"), out = $("smart-qa-output");
  if (!inp || !out) return;
  if (typeof preset === "string") inp.value = preset;
  const q = inp.value.trim();
  if (!q) { out.hidden = true; return; }
  const master = getFullMaster();
  const pub = DB.publicRows || [];

  // Intent 1: Weakest links
  if (/薄弱|短板|缺什么|补链/.test(q)) {
    const {rows} = computeWeakLinksMC();
    const top3 = rows.filter(r => r.nm >= 3).slice(0, 3);
    out.innerHTML = `<div><b>💡 智能问数回答（薄弱环节诊断）：</b>按当前五维综合评估，最需优先强链补链的前 3 个环节为：` +
      top3.map((r,i) => `<b>${i+1}. ${r.name}</b>（薄弱分 ${r.vuln}，企业 ${r.nm} 家，本地配套率 ${r.lcrPct}%）`).join("；") +
      `。 <button class="btn btn-sm btn-outline" style="margin-left:6px" onclick="useMode(false);switchTab('tab-weak',document.querySelectorAll('.tab-btn')[1])">前往薄弱环节详情 →</button></div>`;
    out.hidden = false; return;
  }

  // Intent 2: Policy match
  if (/政策|补贴|算力券|免申|小巨人奖励/.test(q)) {
    const matchedPol = POLICY_CLAUSES.find(p => q.includes("算力") ? p.id==="POL_COMPUTE" : (q.includes("首版") ? p.id==="POL_FIRST_SW" : (q.includes("研发") ? p.id==="POL_RD_CTR" : p.id==="POL_LG_AWARD"))) || POLICY_CLAUSES[0];
    const hits = master.filter(matchedPol.match);
    out.innerHTML = `<div><b>💡 智能问数回答（政策条款匹配）：</b>符合「<b>${matchedPol.title}</b>」条件的企业共 <b>${hits.length}</b> 家（${matchedPol.benefit}）。代表企业：` +
      hits.slice(0,8).map(e => `<button class="tag-chip" style="cursor:pointer" onclick="useMode(false);openEnterpriseDrawer('${e.credit_code}')">${escapeText(e.short_name)}</button>`).join(" ") +
      ` <button class="btn btn-sm btn-outline" onclick="useMode(false);switchTab('tab-sandbox',document.querySelectorAll('.tab-btn')[3]);switchSandboxSubView('match')">查看全部免申即享名单 →</button></div>`;
    out.hidden = false; return;
  }

  // Intent 3: Specific enterprise upstream/downstream or lookup
  const hitSim = master.find(e => q.includes(e.short_name) || q.includes(e.enterprise_name) || q.includes(e.credit_code));
  const hitPub = pub.find(r => q.includes(r.enterprise_name) || q.includes(r.credit_code) || (hitSim && r.enterprise_name.includes(hitSim.short_name)));
  if (hitSim || hitPub) {
    const name = hitPub?.enterprise_name || hitSim?.enterprise_name;
    const ups = hitSim ? (DB.supplyEdges||[]).filter(ed => ed.downstream_credit_code === hitSim.credit_code) : [];
    const dns = hitSim ? (DB.supplyEdges||[]).filter(ed => ed.upstream_credit_code === hitSim.credit_code) : [];
    out.innerHTML = `<div><b>💡 智能问数回答（企业定位与上下游）：</b><b>${escapeText(name)}</b> 位于 <b>${escapeText(hitPub?.district||hitSim?.district)}</b>，属 <b>${escapeText(hitSim?.segment_name || SEGMENT_KEYWORDS[hitPub.segment_code]?.name)}</b>。` +
      (ups.length || dns.length ? `上游供应（${ups.length}家）：${ups.map(u=>u.upstream_short_name).join("、")||"无"}；下游配套（${dns.length}家）：${dns.map(d=>d.downstream_short_name).join("、")||"无"}。` : "") +
      ` ${hitPub ? `<button class="btn btn-sm btn-primary" onclick="useMode(true);openProfile360('${hitPub.credit_code}')">打开公开 360° 画像 →</button>` : ""}` +
      ` ${hitSim ? `<button class="btn btn-sm btn-outline" onclick="useMode(false);openEnterpriseDrawer('${hitSim.credit_code}')">打开深度分析档案 →</button>` : ""}</div>`;
    out.hidden = false; return;
  }

  // Intent 4: District + Segment / Keyword search across 224 public & 125 sim
  const dists = ["海淀","朝阳","经开","亦庄","昌平","丰台","石景山","门头沟","西城","东城","顺义","通州","大兴"];
  const hitDist = dists.find(d => q.includes(d));
  const distNorm = hitDist === "亦庄" ? "经开区" : (hitDist ? hitDist + "区" : "");
  const kwClean = q.replace(/(海淀区?|朝阳区?|经开区?|亦庄|昌平区?|丰台区?|石景山区?|门头沟区?|西城区?|东城区?|顺义区?|通州区?|大兴区?|企业|有哪些|帮我找|查一下|查询|的|北京|市)/g, "").trim();
  const pubHits = pub.filter(r => (!distNorm || r.district === distNorm) && (!kwClean || `${r.enterprise_name} ${r.product} ${SEGMENT_KEYWORDS[r.segment_code]?.name||""} ${r.tags}`.toLowerCase().includes(kwClean.toLowerCase())));
  out.innerHTML = `<div><b>💡 智能问数回答：</b>在 224 家公开披露 AI 企业中，共匹配到 <b>${pubHits.length}</b> 家符合「${escapeText(q)}」的主体：` +
    (pubHits.slice(0,10).map(r => `<button class="tag-chip" style="cursor:pointer" onclick="useMode(true);openProfile360('${r.credit_code}')">${escapeText(r.enterprise_name)}（${escapeText(r.district)}）</button>`).join(" ") || "暂未直接命中，可尝试输入区名+赛道词如「海淀 大模型」或「朝阳 机器人」。") +
    `</div>`;
  out.hidden = false;
}

// 9. Bonus #13 Executive Cockpit Overlay (领导驾驶舱一屏总览)
function openCockpitOverlay() {
  const ov = $("cockpit-overlay"), body = $("cockpit-body");
  if (!ov || !body) return;
  const pub = DB.publicRows || [];
  const master = getFullMaster();
  const ccs = new Set(master.map(e => e.credit_code));
  const coupled = new Set();
  (DB.supplyEdges||[]).forEach(ed => { if (ccs.has(ed.upstream_credit_code) && ccs.has(ed.downstream_credit_code)) { coupled.add(ed.upstream_credit_code); coupled.add(ed.downstream_credit_code); } });
  const lcr = master.length ? (coupled.size / master.length * 100).toFixed(1) : "0.0";
  const {rows: weakRows} = computeWeakLinksMC();
  const topWeak = weakRows.filter(r => r.nm >= 3).slice(0, 4);
  const distCounts = [...new Set(pub.map(r => r.district))].map(d => [d, pub.filter(r => r.district === d).length]).sort((a,b)=>b[1]-a[1]).slice(0, 6);
  const segCounts = DB.taxonomy.map(t => [t.segment_name, pub.filter(r => r.segment_code === t.segment_code).length]).sort((a,b)=>b[1]-a[1]).slice(0, 6);
  const topInnov = [...master].sort((a,b)=>b.invention_patents - a.invention_patents).slice(0, 5);
  const topHub = [...master].sort((a,b)=> (DB.supplyEdges.filter(e=>e.upstream_credit_code===b.credit_code||e.downstream_credit_code===b.credit_code).length) - (DB.supplyEdges.filter(e=>e.upstream_credit_code===a.credit_code||e.downstream_credit_code===a.credit_code).length)).slice(0, 5);
  const maxD = Math.max(1, ...distCounts.map(x=>x[1])), maxS = Math.max(1, ...segCounts.map(x=>x[1]));

  body.innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin-bottom:14px">
      <div class="kpi-card"><div class="kpi-lbl">公开核验 AI 企业</div><div class="kpi-val">${pub.length} 家</div><div class="kpi-sub">覆盖 12 个核心细分环节</div></div>
      <div class="kpi-card"><div class="kpi-lbl">市级专精特新全名录</div><div class="kpi-val">${typeof ROSTER!=="undefined"?new Set(ROSTER.rows.map(x=>x[3])).size.toLocaleString():"9,881"} 家</div><div class="kpi-sub">经信局 14 批次全行业底库</div></div>
      <div class="kpi-card"><div class="kpi-lbl">北京属地 AI 服务备案</div><div class="kpi-val">${typeof FILINGS!=="undefined"?FILINGS.events.length:572} 条</div><div class="kpi-sub">国家网信办公开备案/登记</div></div>
      <div class="kpi-card"><div class="kpi-lbl">本地产业链配套率</div><div class="kpi-val">${lcr}%</div><div class="kpi-sub">${coupled.size}/${master.length} 家形成市内上下游协同</div></div>
      <div class="kpi-card"><div class="kpi-lbl">小巨人/单项冠军/龙头</div><div class="kpi-val">${master.filter(e=>HIGH_TIERS.has(e.highest_tier)).length} 家</div><div class="kpi-sub">高阶梯队占比 ${(master.filter(e=>HIGH_TIERS.has(e.highest_tier)).length/Math.max(1,master.length)*100).toFixed(1)}%</div></div>
      <div class="kpi-card" style="border-left-color:#DC2626"><div class="kpi-lbl">头号优先补链环节</div><div class="kpi-val" style="font-size:15px;color:#B91C1C">${escapeText(topWeak[0]?.name||"-")}</div><div class="kpi-sub">薄弱分 ${topWeak[0]?.vuln||"-"} · 稳健率 ${topWeak[0]?.top3Prob||"-"}%</div></div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;margin-bottom:12px">
      <div class="panel" style="margin-bottom:0"><div class="panel-title" style="margin-bottom:8px">📍 公开 AI 企业区域集聚 Top 6</div>
        ${distCounts.map(([d,n])=>`<div style="margin-bottom:6px"><div style="display:flex;justify-content:space-between;font-size:12px"><span>${escapeText(d)}</span><b>${n} 家</b></div><div style="background:#E2E8F0;height:8px;border-radius:4px"><div style="height:100%;width:${(n/maxD*100).toFixed(1)}%;background:#2563EB;border-radius:4px"></div></div></div>`).join("")}
      </div>
      <div class="panel" style="margin-bottom:0"><div class="panel-title" style="margin-bottom:8px">🧩 产业链核心细分环节分布 Top 6</div>
        ${segCounts.map(([s,n])=>`<div style="margin-bottom:6px"><div style="display:flex;justify-content:space-between;font-size:12px"><span>${escapeText(s)}</span><b>${n} 家</b></div><div style="background:#E2E8F0;height:8px;border-radius:4px"><div style="height:100%;width:${(n/maxS*100).toFixed(1)}%;background:#0D9488;border-radius:4px"></div></div></div>`).join("")}
      </div>
      <div class="panel" style="margin-bottom:0"><div class="panel-title" style="margin-bottom:8px">⚠️ 强链补链优先短板清单</div>
        ${topWeak.map((r,i)=>`<div style="padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:12px;display:flex;justify-content:space-between"><span><b>#${i+1} ${escapeText(r.name)}</b> (${r.nm}家)</span><span class="badge b-red">薄弱分 ${r.vuln}</span></div>`).join("")}
      </div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px">
      <div class="panel" style="margin-bottom:0"><div class="panel-title" style="margin-bottom:6px">💡 创新尖兵 Top 5（有效发明专利）</div>
        <table class="data-tbl"><thead><tr><th>企业</th><th>区域</th><th>环节</th><th>发明专利</th></tr></thead><tbody>
          ${topInnov.map(e=>`<tr class="clickable-row" onclick="closeCockpitOverlay();useMode(false);openEnterpriseDrawer('${e.credit_code}')"><td><b>${escapeText(e.short_name)}</b></td><td>${escapeText(e.district)}</td><td>${escapeText(e.segment_name.slice(0,7))}</td><td><b>${e.invention_patents} 项</b></td></tr>`).join("")}
        </tbody></table>
      </div>
      <div class="panel" style="margin-bottom:0"><div class="panel-title" style="margin-bottom:6px">🔗 产业链生态枢纽 Top 5（上下游带动）</div>
        <table class="data-tbl"><thead><tr><th>企业</th><th>梯队</th><th>环节</th><th>关联数</th></tr></thead><tbody>
          ${topHub.map(e=>{const c=DB.supplyEdges.filter(ed=>ed.upstream_credit_code===e.credit_code||ed.downstream_credit_code===e.credit_code).length;return `<tr class="clickable-row" onclick="closeCockpitOverlay();jumpToGraphEgo('${e.credit_code}')"><td><b>${escapeText(e.short_name)}</b></td><td>${escapeText(e.highest_tier.replace("企业",""))}</td><td>${escapeText(e.segment_name.slice(0,7))}</td><td><b>${c} 条</b></td></tr>`;}).join("")}
        </tbody></table>
      </div>
    </div>
  `;
  ov.classList.add("open");
}
function closeCockpitOverlay() {
  document.getElementById("cockpit-overlay")?.classList.remove("open");
}
