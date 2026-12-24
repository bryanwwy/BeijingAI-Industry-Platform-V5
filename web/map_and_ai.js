// ==================== Interactive Beijing Enterprise-Location GIS Map & AI QA / Custom Report Engine ====================

// ---------- 1. Accurate Beijing 16-District + E-Town Real Lat/Lon Polygons & Industrial Park Anchors ----------
const BJ_GEO_DISTRICTS = [
  {name:"延庆区", center:[115.98, 40.46], poly:[[115.73,40.46],[115.90,40.62],[116.25,40.63],[116.52,40.58],[116.45,40.36],[116.12,40.31],[115.86,40.33]]},
  {name:"怀柔区", center:[116.63, 40.42], poly:[[116.45,40.36],[116.52,40.58],[116.42,40.88],[116.68,41.04],[116.86,40.82],[116.82,40.45],[116.68,40.27],[116.50,40.28]]},
  {name:"密云区", center:[116.95, 40.48], poly:[[116.86,40.82],[117.16,40.76],[117.46,40.62],[117.34,40.33],[116.96,40.26],[116.75,40.32],[116.82,40.45]]},
  {name:"平谷区", center:[117.13, 40.17], poly:[[116.96,40.26],[117.34,40.33],[117.45,40.14],[117.24,40.02],[116.92,40.07]]},
  {name:"昌平区", center:[116.25, 40.19], poly:[[115.90,40.28],[116.12,40.31],[116.45,40.36],[116.50,40.28],[116.48,40.07],[116.28,40.08],[116.06,40.12]]},
  {name:"顺义区", center:[116.66, 40.14], poly:[[116.48,40.07],[116.50,40.28],[116.68,40.27],[116.96,40.26],[116.92,40.07],[116.82,39.98],[116.56,40.00]]},
  {name:"门头沟区", center:[115.95, 39.96], poly:[[115.44,40.00],[115.72,40.18],[116.06,40.12],[116.16,39.97],[116.12,39.88],[115.86,39.86],[115.56,39.88]]},
  {name:"海淀区", center:[116.29, 39.99], poly:[[116.06,40.12],[116.28,40.08],[116.38,40.06],[116.39,39.95],[116.32,39.90],[116.21,39.91],[116.16,39.97]]},
  {name:"朝阳区", center:[116.48, 39.95], poly:[[116.38,40.06],[116.48,40.07],[116.56,40.00],[116.62,39.93],[116.58,39.85],[116.45,39.84],[116.43,39.95],[116.39,39.95]]},
  {name:"石景山区", center:[116.19, 39.91], poly:[[116.12,39.88],[116.16,39.97],[116.24,39.94],[116.25,39.88],[116.16,39.87]]},
  {name:"西城区", center:[116.36, 39.91], poly:[[116.32,39.95],[116.39,39.95],[116.39,39.87],[116.32,39.87]]},
  {name:"东城区", center:[116.42, 39.91], poly:[[116.39,39.95],[116.44,39.95],[116.44,39.86],[116.39,39.87]]},
  {name:"丰台区", center:[116.29, 39.84], poly:[[116.12,39.88],[116.25,39.88],[116.32,39.87],[116.45,39.84],[116.43,39.79],[116.24,39.78],[116.10,39.81]]},
  {name:"通州区", center:[116.72, 39.83], poly:[[116.56,40.00],[116.82,39.98],[116.92,39.80],[116.82,39.63],[116.58,39.68],[116.58,39.85],[116.62,39.93]]},
  {name:"房山区", center:[115.92, 39.72], poly:[[115.48,39.82],[115.86,39.86],[116.10,39.81],[116.24,39.78],[116.18,39.58],[115.72,39.54],[115.46,39.68]]},
  {name:"大兴区", center:[116.36, 39.66], poly:[[116.24,39.78],[116.43,39.79],[116.58,39.68],[116.56,39.48],[116.24,39.47],[116.18,39.58]]},
  {name:"经开区", center:[116.51, 39.79], poly:[[116.44,39.83],[116.58,39.83],[116.58,39.73],[116.44,39.73]]}
];

// Real Beijing industrial park & innovation landmark coordinates (WGS-84 approx)
const BJ_PARK_COORDS = [
  [/软件园|上地/, [116.296, 40.048], "中关村软件园/上地"],
  [/永丰|西北旺|环保|静芯|集成电路设计园|温泉/, [116.246, 40.072], "中关村永丰/环保园"],
  [/东升|西三旗|金隅|建材城/, [116.348, 40.045], "中关村东升/西三旗"],
  [/清华|五道口|王庄/, [116.332, 39.994], "清华科技园/五道口"],
  [/学院路|北航|学清路|花园北路/, [116.352, 39.985], "学院路科创带"],
  [/知春路|北四环|银谷|中科院|科学城|核心区|海淀大街/, [116.318, 39.979], "中关村核心区/知春路"],
  [/北理工|魏公村|紫竹院|首体南路/, [116.316, 39.954], "中关村南大街科创区"],
  [/望京|北辰|朝阳园北区/, [116.474, 40.002], "望京科技园"],
  [/酒仙桥|电子城/, [116.494, 39.974], "酒仙桥电子城"],
  [/CBD/, [116.462, 39.912], "朝阳CBD数智园"],
  [/自动驾驶|信创园|科谷|IC园|亦庄|经济技术开发区/, [116.512, 39.792], "北京经开区(亦庄)"],
  [/生命科学园/, [116.292, 40.104], "中关村生命科学园"],
  [/未来科学城/, [116.424, 40.122], "昌平未来科学城"],
  [/昌平园/, [116.240, 40.205], "中关村昌平园"],
  [/丽泽/, [116.326, 39.864], "丰台丽泽商务区"],
  [/丰台|汽车博物馆|汉威/, [116.284, 39.826], "中关村丰台科技园"],
  [/京西智谷|石龙|门头沟/, [116.106, 39.922], "门头沟京西智谷"],
  [/虚拟现实|石景山|华录|银行保险/, [116.192, 39.912], "中关村石景山园"],
  [/德胜/, [116.378, 39.954], "西城德胜科技园"],
  [/金融街|泛海/, [116.358, 39.914], "西城金融街"],
  [/雍和|航星/, [116.416, 39.948], "东城雍和航星园"],
  [/天坛|东城/, [116.414, 39.886], "中关村东城园"],
  [/张家湾|通州/, [116.692, 39.878], "中关村通州园"],
  [/生物医药|大兴/, [116.322, 39.698], "大兴生物医药基地"],
  [/高丽营|顺义/, [116.588, 40.168], "顺义智能网联园"]
];

const BJ_LANDMARKS = [
  {name:"中关村科学城", lon:116.310, lat:39.992},
  {name:"中关村软件园", lon:116.295, lat:40.055},
  {name:"望京电子城", lon:116.484, lat:39.995},
  {name:"亦庄经开区", lon:116.514, lat:39.786},
  {name:"京西智谷", lon:116.102, lat:39.925},
  {name:"未来科学城", lon:116.425, lat:40.125},
  {name:"丰台科技园", lon:116.282, lat:39.822},
  {name:"通州副中心", lon:116.695, lat:39.882}
];

function hashCodeStr(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return Math.abs(h);
}

function resolveEnterpriseGeo(ent, idxInCluster = 0) {
  const park = String(ent.industrial_park || "");
  const dist = String(ent.district || "海淀区");
  let baseLon = 116.32, baseLat = 39.96, basis = "行政区中心聚合";
  let matchedPark = false;
  if (park) {
    for (const [re, [lon, lat], label] of BJ_PARK_COORDS) {
      if (re.test(park)) {
        baseLon = lon; baseLat = lat; basis = `园区定位 · ${label}`; matchedPark = true; break;
      }
    }
  }
  if (!matchedPark) {
    const dObj = BJ_GEO_DISTRICTS.find(d => d.name === dist);
    if (dObj) { baseLon = dObj.center[0]; baseLat = dObj.center[1]; basis = `${dist}中心聚合`; }
  }
  // Golden-angle sunflower spiral offset so every enterprise pin is distinctly clickable without overlapping
  const n = idxInCluster;
  const angle = n * 2.39996323 + (hashCodeStr(ent.credit_code || ent.enterprise_name || "") % 100) * 0.01;
  const spread = matchedPark ? 0.0085 : 0.013;
  const rad = n === 0 ? 0 : Math.sqrt(n) * spread;
  const lon = baseLon + Math.cos(angle) * rad * 1.15;
  const lat = baseLat + Math.sin(angle) * rad * 0.85;
  return {lon, lat, basis};
}

// Per-container GIS Map state
const gisMapStates = {};
function getGisState(containerId) {
  if (!gisMapStates[containerId]) {
    gisMapStates[containerId] = {
      view: "core",      // "core" (urban innovation belt) | "full" (all 16 districts)
      zoom: 1.0,
      panX: 0,
      panY: 0,
      source: containerId === "public-gis-studio" ? "public" : "scoped",
      colorBy: "layer",  // "layer" | "tier"
      showArcs: true,
      filterSeg: "",
      filterKw: "",
      selectedCC: null
    };
  }
  return gisMapStates[containerId];
}

function getGisBounds(view) {
  // Core view focuses on the urban AI innovation belt where 95% of enterprises sit
  if (view === "core") return {minLon: 116.02, maxLon: 116.78, minLat: 39.66, maxLat: 40.20};
  return {minLon: 115.40, maxLon: 117.52, minLat: 39.43, maxLat: 41.08};
}

function renderEnterpriseGISStudio(containerId, compact = false) {
  const host = $(containerId);
  if (!host) return;
  const st = getGisState(containerId);
  const rawRows = st.source === "public" ? (DB.publicRows || []) : getScopedMaster();
  const kw = (st.filterKw || "").trim().toLowerCase();

  // Group by anchor key to compute non-overlapping sunflower coordinates
  const clusterIdx = {};
  const mapped = rawRows.map(e => {
    const isPub = st.source === "public";
    const segCode = e.segment_code || "L3-04";
    const segMeta = SEGMENT_KEYWORDS[segCode] || {name: "其他", layer: "行业应用层"};
    const layer = e.chain_layer || segMeta.layer;
    const segName = e.segment_name || segMeta.name;
    const tier = isPub ? (e.qualifications?.[0] || "专精特新中小企业") : (e.highest_tier || "专精特新中小企业");
    const park = e.industrial_park || "";
    const anchorKey = (park || e.district || "海淀区") + "::" + (e.district || "");
    const idx = clusterIdx[anchorKey] || 0;
    clusterIdx[anchorKey] = idx + 1;
    const geo = resolveEnterpriseGeo(e, idx);
    const matchesFilter = (!st.filterSeg || segCode === st.filterSeg) &&
      (!kw || `${e.enterprise_name} ${e.short_name||""} ${e.district} ${park} ${e.product||e.core_product||""} ${segName}`.toLowerCase().includes(kw));
    return {
      cc: e.credit_code,
      name: e.enterprise_name,
      shortName: e.short_name || e.enterprise_name.replace(/^北京|科技|有限公司|股份有限公司|（北京）|\(北京\)/g, "").slice(0, 7) || e.enterprise_name.slice(0, 6),
      district: e.district,
      park,
      layer,
      segCode,
      segName,
      tier,
      product: e.product || e.core_product || "",
      lon: geo.lon,
      lat: geo.lat,
      basis: geo.basis,
      isPub,
      matchesFilter,
      raw: e
    };
  });

  const W = 820, H = compact ? 370 : 500;
  const b = getGisBounds(st.view);
  const spanLon = (b.maxLon - b.minLon) / st.zoom;
  const spanLat = (b.maxLat - b.minLat) / st.zoom;
  const midLon = (b.minLon + b.maxLon) / 2 + st.panX;
  const midLat = (b.minLat + b.maxLat) / 2 + st.panY;
  const x0 = midLon - spanLon / 2, y1 = midLat + spanLat / 2;
  const proj = (lon, lat) => [
    +((lon - x0) / spanLon * W).toFixed(1),
    +((y1 - lat) / spanLat * H).toFixed(1)
  ];

  // District heat counts
  const distCnt = {};
  mapped.filter(m => m.matchesFilter).forEach(m => { distCnt[m.district] = (distCnt[m.district] || 0) + 1; });
  const maxDC = Math.max(1, ...Object.values(distCnt));

  const distPolysSvg = BJ_GEO_DISTRICTS.map(d => {
    const pts = d.poly.map(([lo, la]) => proj(lo, la).join(",")).join(" ");
    const [cx, cy] = proj(d.center[0], d.center[1]);
    const c = distCnt[d.name] || 0;
    const ratio = c / maxDC;
    const fill = !c ? "#F8FAFC" : (ratio >= 0.6 ? "#DBEAFE" : (ratio >= 0.2 ? "#E0F2FE" : "#EFF6FF"));
    return `<g>
      <polygon points="${pts}" fill="${fill}" stroke="#94A3B8" stroke-width="${st.view==='core'?1.4:1.1}" style="cursor:pointer"
        onclick="gisClickDistrict('${containerId}','${d.name}')"/>
      <text x="${cx}" y="${cy}" text-anchor="middle" font-size="${st.view==='core'?12:10}" font-weight="700" fill="#475569" opacity="0.78" style="pointer-events:none">${d.name}${c?`(${c})`:""}</text>
    </g>`;
  }).join("");

  const landmarksSvg = st.view === "core" ? BJ_LANDMARKS.map(lm => {
    const [x, y] = proj(lm.lon, lm.lat);
    if (x < 0 || x > W || y < 0 || y > H) return "";
    return `<g style="pointer-events:none">
      <rect x="${x-32}" y="${y-9}" width="64" height="15" rx="7" fill="rgba(15,41,66,0.08)" stroke="rgba(15,41,66,0.22)" stroke-width="0.7"/>
      <text x="${x}" y="${y+1.5}" text-anchor="middle" font-size="8.5" font-weight="600" fill="#1E3A5F">${lm.name}</text>
    </g>`;
  }).join("") : "";

  // Supply-chain arcs on map
  const posByCC = Object.fromEntries(mapped.map(m => [m.cc, proj(m.lon, m.lat)]));
  let arcsSvg = "";
  if (st.showArcs && !compact) {
    const edges = st.source === "public"
      ? (typeof PUBLIC_PARTNERS !== "undefined" ? PUBLIC_PARTNERS.map(p => ({u: p.left, v: p.right, rel: p.category})) : [])
      : (DB.supplyEdges || []).map(ed => ({u: ed.upstream_credit_code, v: ed.downstream_credit_code, rel: ed.relation_type}));
    edges.forEach(ed => {
      const p1 = posByCC[ed.u], p2 = posByCC[ed.v];
      if (!p1 || !p2) return;
      const isSel = st.selectedCC && (ed.u === st.selectedCC || ed.v === st.selectedCC);
      if (st.selectedCC && !isSel) return;
      const mx = (p1[0] + p2[0]) / 2, my = (p1[1] + p2[1]) / 2 - 22;
      arcsSvg += `<path d="M${p1[0]},${p1[1]} Q${mx},${my} ${p2[0]},${p2[1]}" fill="none" stroke="${isSel ? '#DC2626' : '#2563EB'}" stroke-width="${isSel ? 2.2 : 0.9}" stroke-opacity="${isSel ? 0.88 : 0.24}"/>`;
    });
  }

  // Enterprise Pins!
  const layerColor = {"基础支撑层": "#1D4ED8", "关键技术层": "#059669", "行业应用层": "#D97706"};
  const tierColor = t => t.includes("龙头") || t.includes("冠军") ? "#DC2626" : (t.includes("小巨人") ? "#7C3AED" : "#2563EB");

  const pinsSvg = mapped.map(m => {
    const [x, y] = proj(m.lon, m.lat);
    if (x < -15 || x > W + 15 || y < -15 || y > H + 15) return "";
    const isSel = st.selectedCC === m.cc;
    const isHi = m.tier.includes("龙头") || m.tier.includes("冠军") || m.tier.includes("小巨人");
    const r = isSel ? 9 : (isHi ? (st.view === "core" ? 5.6 : 4.5) : (st.view === "core" ? 4.2 : 3.4));
    const fill = st.colorBy === "tier" ? tierColor(m.tier) : (layerColor[m.layer] || "#2563EB");
    const op = m.matchesFilter ? (isSel ? 1 : 0.9) : 0.14;
    const showLbl = isSel || (st.zoom >= 1.8 && m.matchesFilter && isHi) || (kw && m.matchesFilter && mapped.filter(z=>z.matchesFilter).length <= 25);
    const tip = `<b>${m.name}</b><br>${m.district}${m.park ? " · " + m.park : ""}（${m.basis}）<br>层级环节：${m.layer} · ${m.segName}<br>梯度身份：${m.tier}<br><i>点击查看右侧情报卡与 360° 档案</i>`;
    return `<g style="cursor:pointer" opacity="${op}" onclick="gisSelectEnterprise('${containerId}','${m.cc}')" onmousemove="showTip(event,'${tip.replace(/'/g, "\\'")}')" onmouseout="hideTip()">
      ${isSel ? `<circle cx="${x}" cy="${y}" r="14" fill="none" stroke="#DC2626" stroke-width="2" stroke-dasharray="3 2"/>` : ""}
      <circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="#FFFFFF" stroke-width="${isSel ? 2 : 1.1}"/>
      ${showLbl ? `<text x="${x + r + 3}" y="${y + 3.5}" font-size="10" font-weight="700" fill="#0F172A" stroke="#fff" stroke-width="2.5" paint-order="stroke">${escapeText(m.shortName)}</text>` : ""}
    </g>`;
  }).join("");

  const svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;background:linear-gradient(180deg,#F0F9FF 0%,#F8FAFC 100%);border:1px solid #CBD5E1;border-radius:8px;max-height:${compact?350:500}px">
    ${distPolysSvg}${landmarksSvg}${arcsSvg}${pinsSvg}
  </svg>`;

  if (compact) {
    host.innerHTML = svg;
    return;
  }

  // Selected enterprise detail card
  const selObj = mapped.find(m => m.cc === st.selectedCC) || mapped.find(m => m.matchesFilter) || mapped[0];
  const matchedCnt = mapped.filter(m => m.matchesFilter).length;
  const legendHtml = st.colorBy === "tier"
    ? `<span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#DC2626;margin-right:3px"></i>龙头/单项冠军</span>
       <span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#7C3AED;margin-right:3px"></i>专精特新小巨人</span>
       <span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#2563EB;margin-right:3px"></i>专精特新及成长型</span>`
    : `<span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#1D4ED8;margin-right:3px"></i>基础支撑层</span>
       <span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#059669;margin-right:3px"></i>关键技术层</span>
       <span><i style="display:inline-block;width:9px;height:9px;border-radius:50%;background:#D97706;margin-right:3px"></i>行业应用层</span>`;

  const cardHtml = selObj ? (() => {
    const ups = (DB.supplyEdges || []).filter(ed => ed.downstream_credit_code === selObj.cc);
    const dns = (DB.supplyEdges || []).filter(ed => ed.upstream_credit_code === selObj.cc);
    const pLinks = typeof PUBLIC_PARTNERS !== "undefined" ? PUBLIC_PARTNERS.filter(p => p.left === selObj.cc || p.right === selObj.cc) : [];
    const openFn = selObj.isPub ? `useMode(true);openProfile360('${selObj.cc}')` : `useMode(false);openEnterpriseDrawer('${selObj.cc}')`;
    return `<div style="background:#fff;border:1.5px solid #BFDBFE;border-radius:8px;padding:12px;font-size:12.5px;line-height:1.6">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:6px;margin-bottom:6px">
        <div><b style="font-size:14px;color:#0F2942">📍 ${escapeText(selObj.name)}</b><br><span class="badge b-navy">${escapeText(selObj.tier)}</span> <span class="badge b-blue">${escapeText(selObj.segName)}</span></div>
      </div>
      <div style="background:#F8FAFC;border-radius:6px;padding:7px 9px;margin-bottom:8px;font-size:12px">
        <div><b>行政区：</b>${escapeText(selObj.district)}${selObj.park ? ` ｜ <b>园区：</b>${escapeText(selObj.park)}` : ""}</div>
        <div><b>定位基准：</b>${escapeText(selObj.basis)}（${selObj.lon.toFixed(3)}°E, ${selObj.lat.toFixed(3)}°N）</div>
        <div><b>主导 AI 产品：</b>${escapeText(selObj.product || "见企业档案")}</div>
        <div><b>链上关联：</b>上游 ${ups.length} 家 / 下游 ${dns.length} 家${pLinks.length ? ` ｜ 公开实名合作 ${pLinks.length} 项` : ""}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button class="btn btn-sm btn-primary" onclick="${openFn}">打开 360° 全景画像 →</button>
        ${selObj.isPub ? `<button class="btn btn-sm btn-outline" onclick="exportProfile360Docx('${selObj.cc}')">📄 导出简报(.docx)</button>` : `<button class="btn btn-sm btn-outline" onclick="jumpToGraphEgo('${selObj.cc}')">聚焦上下游网络</button>`}
        <button class="btn btn-sm btn-outline" onclick="openTicketsModal({cc:'${selObj.cc}',name:'${escapeText(selObj.name)}',district:'${escapeText(selObj.district)}'})">📝 发起走访工单</button>
      </div>
    </div>`;
  })() : "";

  const quickListHtml = `<div style="margin-top:8px;background:#fff;border:1px solid #E2E8F0;border-radius:8px;padding:9px 10px">
    <div style="font-weight:700;font-size:12px;color:#0F2942;margin-bottom:5px">🎯 地图命中企业速览（共 ${matchedCnt} 家 · 点击地图定位高亮）</div>
    <div style="max-height:220px;overflow-y:auto;display:flex;flex-direction:column;gap:4px">
      ${mapped.filter(m => m.matchesFilter).slice(0, 40).map(m => `<button class="btn btn-sm btn-outline" style="justify-content:space-between;text-align:left;${st.selectedCC===m.cc?'background:#EFF6FF;border-color:#2563EB;color:#1D4ED8':''}" onclick="gisSelectEnterprise('${containerId}','${m.cc}')">
        <span><b>${escapeText(m.shortName)}</b> <small style="color:#64748b">${escapeText(m.district)}${m.park?'·'+escapeText(m.park.slice(0,7)):''}</small></span>
        <span class="badge b-gray">${escapeText(m.segCode)}</span>
      </button>`).join("") || "<span style='color:#64748b;font-size:12px'>暂无命中企业</span>"}
    </div>
  </div>`;

  host.innerHTML = `<div class="ctrl-bar" style="margin-bottom:8px;padding:7px 10px">
    <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center">
      <button class="btn btn-sm ${st.view==='core'?'btn-primary':'btn-outline'}" onclick="gisSetOpt('${containerId}','view','core')">🔍 核心科创带(看清每家)</button>
      <button class="btn btn-sm ${st.view==='full'?'btn-primary':'btn-outline'}" onclick="gisSetOpt('${containerId}','view','full')">🗺️ 北京全境16区</button>
      <button class="btn btn-sm btn-outline" onclick="gisZoom('${containerId}',1.35)">＋ 放大</button>
      <button class="btn btn-sm btn-outline" onclick="gisZoom('${containerId}',0.74)">－ 缩小</button>
      <button class="btn btn-sm btn-outline" onclick="gisReset('${containerId}')">重置</button>
    </div>
    <select style="font-size:12px;padding:4px 7px" onchange="gisSetOpt('${containerId}','source',this.value)">
      <option value="public" ${st.source==='public'?'selected':''}>点位库：224 家公开核验 AI 企业</option>
      <option value="scoped" ${st.source==='scoped'?'selected':''}>点位库：125 家深度分析(含精准园区)</option>
    </select>
    <select style="font-size:12px;padding:4px 7px" onchange="gisSetOpt('${containerId}','colorBy',this.value)">
      <option value="layer" ${st.colorBy==='layer'?'selected':''}>按产业链三层着色</option>
      <option value="tier" ${st.colorBy==='tier'?'selected':''}>按企业培育梯队着色</option>
    </select>
    <select style="font-size:12px;padding:4px 7px" onchange="gisSetOpt('${containerId}','filterSeg',this.value)">
      <option value="">全部 12 环节</option>
      ${DB.taxonomy.map(t => `<option value="${t.segment_code}" ${st.filterSeg===t.segment_code?'selected':''}>${t.segment_code} ${t.segment_name}</option>`).join("")}
    </select>
    <input type="search" value="${escapeText(st.filterKw)}" placeholder="地图搜企业/园区/区名..." style="width:165px;padding:4px 8px;font-size:12px" oninput="gisSetOpt('${containerId}','filterKw',this.value)">
    <label style="font-size:12px;display:flex;align-items:center;gap:4px;cursor:pointer"><input type="checkbox" ${st.showArcs?'checked':''} onchange="gisSetOpt('${containerId}','showArcs',this.checked)"> 🔗 显示上下游连线</label>
  </div>
  <div style="display:flex;gap:14px;font-size:11.5px;color:#475569;margin-bottom:6px;flex-wrap:wrap;align-items:center">
    <b>图例：</b>${legendHtml}
    <span style="margin-left:auto">当前展示 <b>${matchedCnt}</b> 家企业点位（点击任意圆点定位并高亮其上下游关系）</span>
  </div>
  <div style="display:grid;grid-template-columns:1.55fr 1fr;gap:12px;align-items:start">
    <div>${svg}</div>
    <div>${cardHtml}${quickListHtml}</div>
  </div>`;
}

function gisSetOpt(id, key, val) {
  const st = getGisState(id);
  st[key] = val;
  if (key === "view") { st.zoom = 1.0; st.panX = 0; st.panY = 0; }
  if (key === "source") st.selectedCC = null;
  renderEnterpriseGISStudio(id);
}
function gisZoom(id, factor) {
  const st = getGisState(id);
  st.zoom = Math.max(0.8, Math.min(4.5, +(st.zoom * factor).toFixed(2)));
  renderEnterpriseGISStudio(id);
}
function gisReset(id) {
  const st = getGisState(id);
  st.zoom = 1.0; st.panX = 0; st.panY = 0; st.filterSeg = ""; st.filterKw = ""; st.selectedCC = null;
  renderEnterpriseGISStudio(id);
}
function gisSelectEnterprise(id, cc) {
  const st = getGisState(id);
  st.selectedCC = st.selectedCC === cc ? null : cc;
  renderEnterpriseGISStudio(id);
}
function gisClickDistrict(id, distName) {
  const st = getGisState(id);
  st.filterKw = st.filterKw === distName ? "" : distName;
  renderEnterpriseGISStudio(id);
}

// Upgrade renderBeijingGISMap & buildBeijingMapSVG so Demo tab & Cockpit use the rich enterprise-pin map!
renderBeijingGISMap = function() {
  renderEnterpriseGISStudio("beijing-gis-map", false);
};

// ---------- 2. Truly Usable AI Data QA 3.0 & Custom Report / PPT Engine ----------
const aiSessionState = {
  lastDistrict: "",
  lastSegment: "",
  lastRows: [],
  lastQuery: "",
  history: []
};

function loadLLMConfig() {
  try {
    return JSON.parse(localStorage.getItem(storageKey + "-llm-cfg") || "{}");
  } catch { return {}; }
}
function saveLLMConfig() {
  const cfg = {
    enabled: Boolean($("ai-llm-enable")?.checked),
    baseUrl: ($("ai-llm-url")?.value || "").trim(),
    apiKey: ($("ai-llm-key")?.value || "").trim(),
    model: ($("ai-llm-model")?.value || "").trim() || "deepseek-chat"
  };
  try { localStorage.setItem(storageKey + "-llm-cfg", JSON.stringify(cfg)); } catch {}
  showToast?.(cfg.enabled && cfg.baseUrl ? `✅ 已启用在线大模型增强（${cfg.model}），回答将结合实时库数据生成` : "已切换为本地零幻觉智能分析引擎");
}

function parseAIQueryPlan(qRaw) {
  let q = String(qRaw || "").trim();
  const isFollowUp = /^(其中|里面|这些|再筛|只要|导出|生成报告|帮我写)/.test(q);
  const allDists = ["海淀","朝阳","经开","亦庄","昌平","丰台","石景山","门头沟","西城","东城","顺义","通州","大兴","房山","怀柔","密云","平谷","延庆"];
  let dists = [...new Set(allDists.filter(d => q.includes(d)).map(d => d === "亦庄" ? "经开区" : d + "区"))];
  if (!dists.length && isFollowUp && aiSessionState.lastDistrict) dists = [aiSessionState.lastDistrict];

  let segHit = null;
  for (const t of DB.taxonomy) {
    const shortKeys = [t.segment_name, t.segment_code, ...(SEGMENT_KEYWORDS[t.segment_code]?.kw || []).slice(0, 4)];
    if (shortKeys.some(k => k && k.length >= 2 && q.toLowerCase().includes(k.toLowerCase()))) {
      segHit = t; break;
    }
  }
  if (!segHit && isFollowUp && aiSessionState.lastSegment) {
    segHit = DB.taxonomy.find(t => t.segment_code === aiSessionState.lastSegment) || null;
  }

  const patMatch = q.match(/专利[^\d]{0,4}(\d+)/);
  const rdMatch = q.match(/研发[^\d]{0,4}(\d+)/);
  const minPat = patMatch ? Number(patMatch[1]) : 0;
  const minRd = rdMatch ? Number(rdMatch[1]) : 0;
  const tierReq = q.includes("小巨人") ? "小巨人" : (q.includes("龙头") ? "龙头" : (q.includes("单项冠军") ? "单项冠军" : (q.includes("专精特新") ? "专精特新" : "")));
  return {q, isFollowUp, dists, segHit, minPat, minRd, tierReq};
}

function executeLocalAnalyticalQA(qRaw) {
  const plan = parseAIQueryPlan(qRaw);
  const {q, dists, segHit, minPat, minRd, tierReq} = plan;
  const master = getFullMaster();
  const pub = DB.publicRows || [];

  // A. Disruption Cascade Simulation in QA
  const hitSim = master.find(e => q.includes(e.short_name) || q.includes(e.enterprise_name) || q.includes(e.credit_code));
  if (hitSim && /断供|断链|迁出|影响|冲击|波及/.test(q)) {
    const adj = {};
    master.forEach(e => { adj[e.credit_code] = []; });
    (DB.supplyEdges || []).forEach(ed => { if (adj[ed.upstream_credit_code]) adj[ed.upstream_credit_code].push(ed.downstream_credit_code); });
    const vis = new Set([hitSim.credit_code]), qArr = [hitSim.credit_code], d1 = [], d2 = [];
    const depth = {[hitSim.credit_code]: 0};
    while (qArr.length) {
      const u = qArr.shift();
      for (const v of (adj[u] || [])) {
        if (!vis.has(v)) {
          vis.add(v); depth[v] = depth[u] + 1; qArr.push(v);
          if (depth[v] === 1) d1.push(v); else d2.push(v);
        }
      }
    }
    const byCode = Object.fromEntries(master.map(e => [e.credit_code, e]));
    const totalHit = d1.length + d2.length;
    const summary = `若【${hitSim.short_name}】发生供应受阻或外迁，将直接冲击 1 阶下游 ${d1.length} 家企业、级联波及 2 阶及以上 ${d2.length} 家企业（合计 ${totalHit} 家，占全链 ${(totalHit/master.length*100).toFixed(1)}%）。`;
    const html = `<div><b>⚡ 断链级联实时推演（${escapeText(hitSim.enterprise_name)}）：</b>${escapeText(summary)}</div>
      <div style="margin-top:6px"><b>1阶直接受阻（${d1.length}家）：</b>${d1.map(c=>`<button class="tag-chip" style="cursor:pointer" onclick="useMode(false);openEnterpriseDrawer('${c}')">${escapeText(byCode[c]?.short_name||c)}</button>`).join(" ")||"无"}</div>
      ${d2.length?`<div style="margin-top:4px"><b>2阶+级联波及（${d2.length}家）：</b>${d2.slice(0,12).map(c=>`<button class="tag-chip" style="cursor:pointer" onclick="useMode(false);openEnterpriseDrawer('${c}')">${escapeText(byCode[c]?.short_name||c)}</button>`).join(" ")}</div>`:""}`;
    return {summary, html, rows: [hitSim, ...d1.map(c=>byCode[c]).filter(Boolean)], topic: `${hitSim.short_name}断链风险与供应链韧性专报`};
  }

  // B. Multi-District Comparison Table
  if (dists.length >= 2 && /对比|比较|哪个多|差距|谁高|pk/i.test(q)) {
    const tbl = dists.map(d => {
      const pR = pub.filter(r => r.district === d);
      const mR = master.filter(e => e.district === d);
      const hi = mR.filter(e => HIGH_TIERS.has(e.highest_tier)).length;
      const medP = mR.length ? Math.round(medianArr(mR.map(e => e.invention_patents))) : 0;
      const avgRd = mR.length ? (mR.reduce((s,e)=>s+e.rd_personnel_ratio_pct,0)/mR.length).toFixed(1) : "0.0";
      const topS = Object.entries(pR.reduce((a,r)=>{const n=SEGMENT_KEYWORDS[r.segment_code]?.name||"";a[n]=(a[n]||0)+1;return a;},{})).sort((x,y)=>y[1]-x[1])[0]?.[0] || "-";
      return {d, pub: pR.length, sim: mR.length, hi, medP, avgRd, topS};
    });
    const summary = tbl.map(x => `${x.d}(公开${x.pub}家/高阶${x.hi}家/专利中位数${x.medP}项/优势赛道:${x.topS})`).join(" vs ");
    const html = `<div><b>📊 多区域横向对比分析：</b></div><div class="table-wrap" style="margin-top:6px"><table class="data-tbl">
      <thead><tr><th>行政区</th><th>公开AI企业</th><th>深度样本</th><th>高阶主体</th><th>专利中位数</th><th>平均研发占比</th><th>首位优势赛道</th></tr></thead>
      <tbody>${tbl.map(x=>`<tr><td><b>${x.d}</b></td><td><b>${x.pub}</b></td><td>${x.sim}</td><td>${x.hi}</td><td>${x.medP} 项</td><td>${x.avgRd}%</td><td>${escapeText(x.topS)}</td></tr>`).join("")}</tbody></table></div>`;
    return {summary, html, rows: master.filter(e => dists.includes(e.district)), topic: `${dists.join("与")}人工智能产业对比调研专报`};
  }

  // C. Bottleneck / Weak-link / Policy / Ranking
  if (/缺市级研发|缺研发机构|最接近小巨人|小巨人差距/.test(q)) {
    const cands = master.filter(e => !HIGH_TIERS.has(e.highest_tier) && e.has_municipal_rd_center === "否").sort((a,b) => b.invention_patents - a.invention_patents);
    const summary = `后备成长型中小企业中，尚缺市级以上研发机构的共 ${cands.length} 家，其中专利储备最突出的前 5 家为：${cands.slice(0,5).map(e=>`${e.short_name}(${e.invention_patents}项)`).join("、")}。`;
    const html = `<div><b>🎯 小巨人冲刺短板分析：</b>${escapeText(summary)}</div>
      <div style="margin-top:5px">${cands.slice(0,10).map(e=>`<button class="tag-chip" style="cursor:pointer" onclick="useMode(false);openEnterpriseDrawer('${e.credit_code}')">${escapeText(e.short_name)}（${e.invention_patents}专利 · ${e.district}）</button>`).join(" ")}</div>`;
    return {summary, html, rows: cands, topic: "北京市AI专精特新小巨人培育短板分析报告"};
  }

  if (/薄弱|短板|缺什么|补链/.test(q)) {
    const {rows} = computeWeakLinksMC();
    const top3 = rows.filter(r => r.nm >= 3).slice(0, 3);
    const summary = `最需优先强链补链的前 3 个环节为：` + top3.map((r,i)=>`${i+1}.${r.name}(薄弱分${r.vuln}, 本地配套率${r.lcrPct}%)`).join("；");
    const html = `<div><b>⚠️ 产业链薄弱环节研判：</b>${escapeText(summary)}</div>
      <div class="table-wrap" style="margin-top:6px"><table class="data-tbl"><thead><tr><th>排名</th><th>环节</th><th>薄弱分</th><th>企业数</th><th>本地配套率</th><th>建议动作</th></tr></thead>
      <tbody>${top3.map((r,i)=>`<tr><td>#${i+1}</td><td><b>${escapeText(r.name)}</b></td><td><span class="badge b-red">${r.vuln}</span></td><td>${r.nm}</td><td>${r.lcrPct}%</td><td>${escapeText(r.action)}</td></tr>`).join("")}</tbody></table></div>`;
    return {summary, html, rows: master.filter(e => top3.some(t => t.code === e.segment_code)), topic: "北京市人工智能产业链薄弱环节与补链招商专报"};
  }

  if (/专利前|专利最多|创新尖兵|研发占比最高|关联最多/.test(q)) {
    const byRd = /研发/.test(q), byDeg = /关联/.test(q);
    const deg = {};
    (DB.supplyEdges||[]).forEach(ed => { deg[ed.upstream_credit_code]=(deg[ed.upstream_credit_code]||0)+1; deg[ed.downstream_credit_code]=(deg[ed.downstream_credit_code]||0)+1; });
    const topN = [...master].sort((a,b) => byDeg ? ((deg[b.credit_code]||0)-(deg[a.credit_code]||0)) : (byRd ? (b.rd_personnel_ratio_pct - a.rd_personnel_ratio_pct) : (b.invention_patents - a.invention_patents))).slice(0, 8);
    const title = byDeg ? "产业链上下游关联度 Top 8" : (byRd ? "研发人员占比 Top 8" : "有效发明专利 Top 8");
    const summary = `${title}：` + topN.slice(0,5).map((e,i)=>`#${i+1} ${e.short_name}(${byDeg?(deg[e.credit_code]||0)+'条':(byRd?e.rd_personnel_ratio_pct+'%':e.invention_patents+'项')})`).join("、");
    const html = `<div><b>🏆 ${title}：</b></div><div class="table-wrap" style="margin-top:6px"><table class="data-tbl">
      <thead><tr><th>#</th><th>企业</th><th>区域</th><th>环节</th><th>梯队</th><th>核心数值</th></tr></thead>
      <tbody>${topN.map((e,i)=>`<tr class="clickable-row" onclick="useMode(false);openEnterpriseDrawer('${e.credit_code}')"><td>${i+1}</td><td><b>${escapeText(e.short_name)}</b></td><td>${escapeText(e.district)}</td><td>${escapeText(e.segment_name.slice(0,8))}</td><td>${escapeText(e.highest_tier.replace('企业',''))}</td><td><b>${byDeg?(deg[e.credit_code]||0)+' 条关联':(byRd?e.rd_personnel_ratio_pct+'%':e.invention_patents+' 项')}</b></td></tr>`).join("")}</tbody></table></div>`;
    return {summary, html, rows: topN, topic: `北京市AI重点企业${title}专题分析`};
  }

  if (/政策|补贴|算力券|免申/.test(q)) {
    const pols = typeof loadDynamicPolicies === "function" ? loadDynamicPolicies() : [];
    const cur = pols.find(p => q.includes("算力") ? p.title.includes("算力") : (q.includes("首版") ? p.title.includes("首版") : (q.includes("研发") ? p.title.includes("研发") : true))) || pols[0];
    const hits = cur ? master.filter(e => evalPolicyRule(cur, e)) : [];
    const summary = `匹配政策「${cur?.title}」的企业共 ${hits.length} 家（${cur?.benefit}）。`;
    const html = `<div><b>🎯 政策条款自动匹配：</b>${escapeText(summary)}</div>
      <div style="margin-top:5px">${hits.slice(0,12).map(e=>`<button class="tag-chip" style="cursor:pointer" onclick="useMode(false);openEnterpriseDrawer('${e.credit_code}')">${escapeText(e.short_name)}（${e.district}）</button>`).join(" ")}</div>`;
    return {summary, html, rows: hits, topic: `${cur?.title || "政策"}免申即享匹配评估报告`};
  }

  // D. Specific Enterprise Lookup
  const hitPub = pub.find(r => q.includes(r.enterprise_name) || q.includes(r.credit_code) || (hitSim && r.enterprise_name.includes(hitSim.short_name)));
  if (hitSim || hitPub) {
    const nm = hitPub?.enterprise_name || hitSim?.enterprise_name;
    const ups = hitSim ? (DB.supplyEdges||[]).filter(ed => ed.downstream_credit_code === hitSim.credit_code) : [];
    const dns = hitSim ? (DB.supplyEdges||[]).filter(ed => ed.upstream_credit_code === hitSim.credit_code) : [];
    const summary = `${nm}位于${hitPub?.district||hitSim?.district}，属${hitSim?.segment_name||SEGMENT_KEYWORDS[hitPub.segment_code]?.name}；上游供应${ups.length}家(${ups.map(u=>u.upstream_short_name).join("、")||"无"})，下游配套${dns.length}家(${dns.map(d=>d.downstream_short_name).join("、")||"无"})。`;
    const html = `<div><b>🏢 企业画像速答：</b>${escapeText(summary)}</div>
      <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">
        ${hitPub ? `<button class="btn btn-sm btn-primary" onclick="useMode(true);openProfile360('${hitPub.credit_code}')">打开 360° 画像 →</button><button class="btn btn-sm btn-outline" onclick="exportProfile360Docx('${hitPub.credit_code}')">📄 导出单企 Word 简报</button>` : ""}
        ${hitSim ? `<button class="btn btn-sm btn-outline" onclick="useMode(false);openEnterpriseDrawer('${hitSim.credit_code}')">打开深度分析档案</button>` : ""}
      </div>`;
    return {summary, html, rows: hitSim ? [hitSim] : [], topic: `${nm}深度调研评估报告`};
  }

  // E. Multi-Condition Combined Filter across Public 224 & Deep Analysis 125
  const useSimFilter = minPat > 0 || minRd > 0;
  const srcRows = useSimFilter ? master : pub;
  const kwClean = q.replace(/(海淀区?|朝阳区?|经开区?|亦庄|昌平区?|丰台区?|石景山区?|门头沟区?|西城区?|东城区?|顺义区?|通州区?|大兴区?|企业|有哪些|帮我找|查一下|查询|其中|里面|这些|的|北京|市|小巨人|专精特新|龙头|单项冠军|专利|研发|占比|大于|超过|高于|以上|\d+|%|项)/g, "").trim();
  const filtered = srcRows.filter(r => {
    if (dists.length && !dists.includes(r.district)) return false;
    if (segHit && r.segment_code !== segHit.segment_code) return false;
    if (tierReq) {
      const tStr = useSimFilter ? r.highest_tier : (r.qualifications || []).join(" ");
      if (!tStr.includes(tierReq)) return false;
    }
    if (minPat > 0 && (!r.hasPat || r.invention_patents < minPat)) return false;
    if (minRd > 0 && (!r.hasRD || r.rd_personnel_ratio_pct < minRd)) return false;
    if (kwClean && !segHit && !`${r.enterprise_name} ${r.product||r.core_product||""} ${r.tags||r.custom_tags||""} ${SEGMENT_KEYWORDS[r.segment_code]?.name||""}`.toLowerCase().includes(kwClean.toLowerCase())) return false;
    return true;
  });
  if (dists.length === 1) aiSessionState.lastDistrict = dists[0];
  if (segHit) aiSessionState.lastSegment = segHit.segment_code;
  aiSessionState.lastRows = filtered;

  const condLabel = [dists.join("/"), segHit?.name, tierReq, minPat?`专利≥${minPat}`:"", minRd?`研发≥${minRd}%`:""].filter(Boolean).join(" · ") || q;
  const summary = `按条件【${condLabel}】在${useSimFilter?"深度分析库":"224 家公开核验库"}中共筛选出 ${filtered.length} 家符合企业。`;
  const html = `<div><b>🔍 多维条件检索结果（${escapeText(condLabel)}）：</b>共命中 <b>${filtered.length}</b> 家企业。</div>
    <div style="margin-top:6px;display:flex;flex-wrap:wrap;gap:5px">${filtered.slice(0, 14).map(r => {
      const fn = useSimFilter ? `useMode(false);openEnterpriseDrawer('${r.credit_code}')` : `useMode(true);openProfile360('${r.credit_code}')`;
      return `<button class="tag-chip" style="cursor:pointer" onclick="${fn}">${escapeText(r.short_name || r.enterprise_name)}（${escapeText(r.district)}）</button>`;
    }).join("") || "<span style='color:#64748b'>暂未直接命中，请尝试输入如「海淀区大模型小巨人」或「发明专利超过30项的企业」</span>"}</div>`;
  return {summary, html, rows: filtered, topic: `${condLabel}专题调研报告`};
}

// Override runSmartQA so top bar provides instant analytical answer + 1-click jump to AI Report Studio!
runSmartQA = function(preset) {
  const inp = $("smart-qa-input"), out = $("smart-qa-output");
  if (!inp || !out) return;
  if (typeof preset === "string") inp.value = preset;
  const q = inp.value.trim();
  if (!q) { out.hidden = true; return; }
  aiSessionState.lastQuery = q;
  const res = executeLocalAnalyticalQA(q);
  aiSessionState.history.unshift({q, summary: res.summary, topic: res.topic, ts: new Date().toTimeString().slice(0,5)});
  aiSessionState.history = aiSessionState.history.slice(0, 8);
  out.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap">
    <div style="flex:1;min-width:260px">${res.html}</div>
    <div style="display:flex;gap:5px;flex-shrink:0;flex-wrap:wrap">
      <button class="btn btn-sm btn-accent" onclick="openAIStudio('${escapeText(res.topic)}')">📝 生成专题报告 / PPT大纲</button>
      <button class="btn btn-sm btn-outline" onclick="$('smart-qa-output').hidden=true">收起</button>
    </div>
  </div>`;
  out.hidden = false;
};

// ---------- 3. Custom Executive Report (.docx) & 8-Slide PPT Outline Studio ----------
function openAIStudio(prefillTopic = "") {
  const modal = $("ai-studio-modal"); if (!modal) return;
  if (prefillTopic && $("ai-rpt-topic")) $("ai-rpt-topic").value = prefillTopic;
  else if ($("ai-rpt-topic") && !$("ai-rpt-topic").value) $("ai-rpt-topic").value = "北京市人工智能产业链专题调研与强链补链专报";
  const cfg = loadLLMConfig();
  if ($("ai-llm-enable")) $("ai-llm-enable").checked = Boolean(cfg.enabled);
  if ($("ai-llm-url")) $("ai-llm-url").value = cfg.baseUrl || "";
  if ($("ai-llm-key")) $("ai-llm-key").value = cfg.apiKey || "";
  if ($("ai-llm-model")) $("ai-llm-model").value = cfg.model || "deepseek-chat";
  const dSel = $("ai-rpt-dist"), sSel = $("ai-rpt-seg");
  if (dSel && dSel.options.length <= 1) {
    dSel.innerHTML = `<option value="">全市范围</option>` + [...new Set((DB.publicRows||[]).map(r=>r.district))].map(d=>`<option value="${d}">${d}</option>`).join("");
  }
  if (sSel && sSel.options.length <= 1) {
    sSel.innerHTML = `<option value="">全产业链 12 环节</option>` + DB.taxonomy.map(t=>`<option value="${t.segment_code}">${t.segment_code} ${t.segment_name}</option>`).join("");
  }
  generateCustomReportPreview();
  modal.classList.add("open");
}
function closeAIStudio() { $("ai-studio-modal")?.classList.remove("open"); }

function buildCustomReportData() {
  const topic = ($("ai-rpt-topic")?.value || "北京市人工智能产业链专题调研报告").trim();
  const dist = $("ai-rpt-dist")?.value || "";
  const seg = $("ai-rpt-seg")?.value || "";
  const style = $("ai-rpt-style")?.value || "leader";
  const pubAll = (DB.publicRows || []).filter(r => (!dist || r.district === dist) && (!seg || r.segment_code === seg));
  const simAll = getFullMaster().filter(e => (!dist || e.district === dist) && (!seg || e.segment_code === seg));
  const hiSim = simAll.filter(e => HIGH_TIERS.has(e.highest_tier));
  const medPat = simAll.length ? Math.round(medianArr(simAll.map(e => e.invention_patents))) : 0;
  const avgRd = simAll.length ? (simAll.reduce((s,e)=>s+e.rd_personnel_ratio_pct,0)/simAll.length).toFixed(1) : "0.0";
  const {rows: weakRows} = computeWeakLinksMC();
  const topWeak = weakRows.filter(r => r.nm >= 3).slice(0, 3);
  const topEnts = [...simAll].sort((a,b) => b.invention_patents - a.invention_patents).slice(0, 8);
  const pols = typeof loadDynamicPolicies === "function" ? loadDynamicPolicies() : [];
  const polSummary = pols.slice(0, 4).map(p => `${p.title}：当前范围内可免申即享 ${simAll.filter(e => evalPolicyRule(p, e)).length} 家`);
  const scopeDesc = `${dist || "北京市全域"} ｜ ${seg ? (SEGMENT_KEYWORDS[seg]?.name || seg) : "全产业链 12 核心环节"}`;
  const styleName = style === "leader" ? "领导汇报精炼版" : (style === "invest" ? "精准招商补链版" : "专题深度调研版");

  const blocks = [
    ["一、核心态势与关键指标摘要", [
      `调研范围：${scopeDesc}（报告口径：${styleName}）。`,
      `主体规模：公开核验 AI 企业 ${pubAll.length} 家；深度分析样本 ${simAll.length} 家，其中小巨人/单项冠军/龙头高阶主体 ${hiSim.length} 家（占比 ${simAll.length ? (hiSim.length/simAll.length*100).toFixed(1) : "0.0"}%）。`,
      `创新密度：样本企业有效发明专利中位数 ${medPat} 项，研发人员平均占比 ${avgRd}%。`,
      `空间集聚：主要分布在 ${[...new Set(pubAll.map(r=>r.district))].slice(0,5).join("、") || "全市重点园区"} 等核心科创载体。`
    ]],
    ["二、产业链薄弱环节与补链重点", topWeak.map((r,i) =>
      `${i+1}. ${r.name}（${r.layer}）：综合薄弱风险分 ${r.vuln}（Top-3 稳健率 ${r.top3Prob}%），当前主环节 ${r.nm} 家，本地配套率 ${r.lcrPct}%。建议：${r.action}`
    )],
    ["三、重点标杆与骨干企业清单", topEnts.length
      ? topEnts.map((e,i) => `${i+1}. ${e.enterprise_name}（${e.district} · ${e.highest_tier} · ${e.segment_name}）：发明专利 ${e.invention_patents} 项，研发占比 ${e.rd_personnel_ratio_pct}%，主导产品「${e.core_product}」。`)
      : pubAll.slice(0, 8).map((r,i) => `${i+1}. ${r.enterprise_name}（${r.district} · ${r.qualifications.join("/")}）：主导 AI 产品「${r.product}」。`)],
    ["四、政策匹配（免申即享）与行动建议", [
      ...polSummary,
      style === "invest"
        ? "招商抓手：围绕上述高薄弱环节制定链主靶向招引图谱，对落地国产芯片/具身本体/工业AI龙头配套算力券与首台套示范订单。"
        : "培育抓手：对缺市级研发机构但专利达标的后备企业开通共建通道，并通过「走访与工单」机制实施按季回访闭环。"
    ]]
  ];

  const slides = [
    `Slide 1｜封面：${topic}（${scopeDesc} · ${new Date().toISOString().slice(0,10)}）`,
    `Slide 2｜核心结论一页纸：公开核验 ${pubAll.length} 家、高阶主体 ${hiSim.length} 家、专利中位数 ${medPat} 项、研发占比 ${avgRd}%`,
    `Slide 3｜空间格局与北京 16 区地图：重点集聚区与中关村/亦庄/望京/京西智谷园区分布特征`,
    `Slide 4｜产业链三大层结构：基础支撑层、关键技术层、行业应用层企业厚度与本地配套耦合率`,
    `Slide 5｜薄弱环节诊断：头号短板「${topWeak[0]?.name||"-"}」（薄弱分 ${topWeak[0]?.vuln||"-"}）等 3 大补链优先方向`,
    `Slide 6｜重点企业四张榜单：${topEnts.slice(0,4).map(e=>e.short_name).join("、") || "核心骨干"}等龙头与创新尖兵对标`,
    `Slide 7｜政策免申即享测算：${polSummary[0] || "算力券与小巨人梯队扶持覆盖情况"}`,
    `Slide 8｜下阶段工作清单：精准补链招商名单 + 走访调研工单闭环推进计划`
  ];
  return {topic, scopeDesc, styleName, blocks, slides};
}

let lastCustomReport = null;
async function generateCustomReportPreview(useOnlineLLM = false) {
  const box = $("ai-rpt-preview"); if (!box) return;
  const rpt = buildCustomReportData();
  lastCustomReport = rpt;
  let llmProse = "";
  if (useOnlineLLM) {
    const cfg = loadLLMConfig();
    if (!cfg.baseUrl || !cfg.apiKey) {
      showToast?.("请先展开下方「在线大模型 API 配置」填入 Base URL 与 API Key", true);
    } else {
      box.innerHTML = `<div style="padding:18px;color:#1D4ED8">⏳ 正在基于实时库核验数据调用在线大模型（${escapeText(cfg.model)}）润色执行摘要，请稍候…</div>`;
      try {
        const ctx = rpt.blocks.map(([h, ls]) => h + "\n" + ls.join("\n")).join("\n\n");
        const resp = await fetch(cfg.baseUrl.replace(/\/$/, "") + "/chat/completions", {
          method: "POST",
          headers: {"Content-Type": "application/json", "Authorization": "Bearer " + cfg.apiKey},
          body: JSON.stringify({
            model: cfg.model || "deepseek-chat",
            temperature: 0.2,
            messages: [
              {role: "system", content: "你是北京市产业规划研究院资深产业分析师。必须严格依据用户提供的真实核验数据撰写精炼、专业的领导汇报执行摘要，不得编造任何未给出的数字或企业名称。"},
              {role: "user", content: `请根据以下实时数据库统计结果，为《${rpt.topic}》（${rpt.styleName}）撰写一段 300 字以内的高质量领导执行摘要与三条落地建议：\n\n${ctx}`}
            ]
          })
        });
        const data = await resp.json();
        llmProse = data.choices?.[0]?.message?.content?.trim() || "";
        if (llmProse) {
          rpt.blocks.unshift(["执行摘要（大模型基于实时核验数据生成）", llmProse.split(/\n+/).filter(Boolean)]);
        }
      } catch (err) {
        showToast?.("在线大模型调用失败，已回退本地零幻觉报告引擎：" + err.message, true);
      }
    }
  }
  box.innerHTML = `<div style="background:#fff;border:1px solid #CBD5E1;border-radius:8px;padding:12px 14px;font-size:12.5px;line-height:1.65">
    <div style="font-size:15px;font-weight:800;color:#0F2942;margin-bottom:3px">${escapeText(rpt.topic)}</div>
    <div style="font-size:11.5px;color:#64748B;margin-bottom:10px">${escapeText(rpt.scopeDesc)} ｜ ${escapeText(rpt.styleName)}</div>
    ${rpt.blocks.map(([h, ls]) => `<div style="margin-bottom:9px"><div style="font-weight:700;color:#1E3A8A;margin-bottom:3px">${escapeText(h)}</div><ul style="margin:0 0 0 18px">${ls.map(x=>`<li>${escapeText(x)}</li>`).join("")}</ul></div>`).join("")}
    <details style="margin-top:8px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:6px;padding:8px 10px">
      <summary style="cursor:pointer;font-weight:700;color:#0F2942">📑 查看 8 页领导汇报 PPT 逐页大纲</summary>
      <ol style="margin:6px 0 2px 18px;font-size:12px;color:#334155">${rpt.slides.map(s=>`<li>${escapeText(s)}</li>`).join("")}</ol>
    </details>
  </div>`;
}

function exportCustomReportDocx() {
  const rpt = lastCustomReport || buildCustomReportData();
  if (typeof enterpriseBriefWordFile !== "function") return;
  const blob = enterpriseBriefWordFile(rpt.topic, `${rpt.scopeDesc} ｜ ${rpt.styleName}`, rpt.blocks);
  const safe = rpt.topic.replace(/[\\/:*?"<>|]/g, "_");
  download(blob, `${safe}.docx`);
  showToast?.(`📄 已导出定制 Word 专报：${safe}.docx`);
}

function copyPPTOutline() {
  const rpt = lastCustomReport || buildCustomReportData();
  const txt = `${rpt.topic}\n${"=".repeat(30)}\n` + rpt.slides.join("\n");
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(txt).then(() => showToast?.("📑 已复制 8 页汇报 PPT 大纲到剪贴板")).catch(() => showToast?.("已生成 8 页 PPT 大纲（请在预览区展开查看）"));
  } else {
    showToast?.("已生成 8 页 PPT 大纲（请在预览区展开查看）");
  }
}
