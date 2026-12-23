// Use only the current, deduplicated public selection.
function publicStructure(rows){
  const n=rows.length, districts=new Map(), segments=new Map(), cells=new Map();
  const count=(map,k)=>map.set(k,(map.get(k)||0)+1);
  for(const {district:d,segment_code:s} of rows){
    count(districts,d);count(segments,s);
    if(!cells.has(s))cells.set(s,new Map());
    count(cells.get(s),d);
  }
  const poles=[], concentration=[];
  if(districts.size>1){
    for(const [segment,b] of [...segments].sort()){
      const col=cells.get(segment);
      let sum=0;
      for(const [district,x] of col){
        sum+=x*x;
        const a=districts.get(district);
        if(segments.size<2||x<3||a<5||b<5||4*x*n<5*a*b)continue;
        const scores=[];
        if(x)scores.push((x-1)*(n-1)/((a-1)*(b-1)));
        if(a>x)scores.push(x*(n-1)/((a-1)*b));
        if(b>x)scores.push(x*(n-1)/(a*(b-1)));
        if(n>a+b-x)scores.push(x*(n-1)/(a*b));
        poles.push({district,segment,joint:x,district_n:a,segment_n:b,lq:x*n/(a*b),floor:Math.min(...scores)});
      }
      concentration.push({segment,count:b,hhi:sum/(b*b)});
    }
  }
  poles.sort((a,b)=>b.lq-a.lq||(a.district<b.district?-1:a.district>b.district?1:a.segment.localeCompare(b.segment)));
  return {n,districts:districts.size,segments:segments.size,
          direct:rows.filter(r=>r.proof_kind==="产品与服务").length,poles,concentration};
}
function studyPairs(rows){
  const ids=new Set(rows.map(r=>r.credit_code));
  return PUBLIC_PARTNERS.filter(v=>ids.has(v.left)&&ids.has(v.right));
}
function studyFields(poles,n){
  return [["区域","环节","区内占比","样本占比","LQ","移除单户最低 LQ"],...poles.map(p=>[
    p.district,SEGMENT_KEYWORDS[p.segment].name,p.joint+"/"+p.district_n,p.segment_n+"/"+n,
    p.lq.toFixed(3),p.floor.toFixed(3)])];
}
function studyCSV(){
  const {n,poles}=publicStructure(pubRows());
  if(!poles.length)return;
  const content=studyFields(poles,n).map(r=>r.map(csvField).join(",")).join("\r\n");
  download(new Blob(["\uFEFF"+content],{type:"text/csv"}),"样本集聚.csv");
}
function studyPick(d,s){
  $("pub-d").value=d;$("pub-s").value=s;
  renderPublic();$("pub-list").scrollIntoView?.({block:"start"});
}
function showStudy(view){
  for(const name of ["overview","spatial","pairs","sixdim","recs"]){
    if($("study-"+name))$("study-"+name).setAttribute?.("aria-pressed",String(view===name));
    if($("view-"+name))$("view-"+name).hidden=view!==name;
  }
  if(view==="recs")renderRecs();
}
function studyTable([head,...rows],actions=[]){
  return '<div class="table-wrap"><table class="data-tbl"><thead><tr>'+head.map(v=>"<th>"+escapeText(v)+"</th>").join("")+
     (actions.length?"<th>逐户核查</th>":"")+"</tr></thead><tbody>"+rows.map((r,i)=>"<tr>"+r.map(v=>"<td>"+escapeText(v)+"</td>").join("")+
     (actions.length?"<td>"+actions[i]+"</td>":"")+"</tr>").join("")+"</tbody></table></div>";
}
function renderStudy(rows){
  const result=publicStructure(rows), {poles,concentration,n}=result, pairs=studyPairs(rows);
  const sixMap=typeof PUBLIC_SIXDIM!=="undefined"?PUBLIC_SIXDIM:{};
  const sixList=rows.map(r=>sixMap[r.credit_code]).filter(Boolean);
  const indicators=[["所选企业",n],["产品与服务依据",result.direct],["登记区域",result.districts],["产业环节",result.segments],["已核合作事项",pairs.length],["六维实证档案",sixList.length]];
  $("study-kpi").innerHTML=indicators.map(([t,v])=>`<div><span>${t}</span><strong>${v}</strong></div>`).join("");
  $("study-export").disabled=!poles.length;
  $("study-poles").innerHTML=poles.length?studyTable(studyFields(poles,n),
    poles.map(p=>`<button class="btn btn-outline" onclick="studyPick('${p.district}','${p.segment}')">看 ${p.joint} 家</button>`)):
    "<p>当前范围无法形成有效比较，或没有满足门槛的组合。</p>";
  $("study-hhi").innerHTML=concentration.length?studyTable([["产业环节","样本数","区域 HHI","提示"],
    ...concentration.map(v=>[SEGMENT_KEYWORDS[v.segment].name,v.count,v.hhi.toFixed(4),v.count<5?"不足 5 家":""]) ]):
    "<p>至少选择两个区域，才能比较企业在不同区域的分布。</p>";
  $("study-links").innerHTML=pairs.map(p=>`<article>
    <small>${p.date} · ${p.category}</small>
    <div class="partners"><button onclick="directoryProfile('${p.left}')">${escapeText(p.left_name)}</button>
    <span aria-hidden="true">＋</span><button onclick="directoryProfile('${p.right}')">${escapeText(p.right_name)}</button></div>
    <p>${escapeText(p.detail)} <a href="${escapeText(p.source)}" rel="noopener noreferrer" target="_blank">核对原文 ↗</a></p></article>`).join("")||
    "<p>所选样本中未找到双方均在范围内的公开合作事项。请尝试清空筛选。</p>";
  if($("study-sixdim-box")){
    $("study-sixdim-box").innerHTML=sixList.length?studyTable(
      [["企业名称","证券代码","报告期","年报营收(亿)","研发投入(万)","研发占比","发明专利","资质与人才要点"],
       ...sixList.map(x=>[x.enterprise_name,x.stock_code,x.report_period,
         x.revenue_yi==null?"未披露 (NULL)":x.revenue_yi.toFixed(2),
         x.rd_expense_wan==null?"未披露":x.rd_expense_wan.toFixed(2),
         x.rd_ratio_pct==null?"未披露":x.rd_ratio_pct.toFixed(2)+"%",
         x.invention_patents==null?"未披露":String(x.invention_patents),
         x.qual_detail+" ｜ "+x.talent_note])],
      sixList.map(x=>`<button class="btn btn-outline" onclick="openProfile360('${x.credit_code}')">360° 画像</button>`)
    ):"<p>当前筛选范围内无已归集的六维实证档案，请放宽条件查看全部 16 家标杆与上市/挂牌样本。</p>";
  }
  renderRecs();
}

let filingPage=0;
function showFilings(){
  for(const name of ["public","demo","roster"])$(name).hidden=true;
  for(const mode of ["p","d","r","f"])$("mode-"+mode).classList.toggle("active",mode==="f");
  $("filings").hidden=false;
  $("filing-source").href=FILINGS.source;
  renderFilings(filingPage);
}
function resetFilings(term=""){
  $("filing-year").value=$("filing-kind").value="";
  $("filing-query").value=term;renderFilings();
}
function filterFilings(){
  const [kind,year,kw]=["kind","year","query"].map(k=>$("filing-"+k).value.trim());
  return FILINGS.events.filter(e=>(!kind||kind===e[3])&&(!year||e[7].startsWith(year))&&
    (!kw||e.slice(4,7).join(" ").toLowerCase().includes(kw.toLowerCase())));
}
function filingFields([d,p,s,k,name,org,no,date]){
  return [k,name,org,no,date,`附件 ${d} 第 ${p} 页 序号 ${s}`,FILINGS.annex[d-1].url+"#page="+p];
}
function renderFilings(page=0){
  const rows=filterFilings(),pages=Math.ceil(rows.length/40);
  filingPage=Math.max(0,Math.min(page,pages-1));
  $("filing-total").textContent=`${new Set(rows.map(r=>r[6])).size} 个服务编号　·　${rows.length} 条记录　·　${new Set(rows.map(r=>r[5])).size} 种单位署名`;
  $("filing-wrapper").scrollTop=0;
  $("filing-save").disabled=!rows.length;
  $("filing-prev").disabled=!filingPage;
  $("filing-next").disabled=filingPage+1>=pages;
  $("filing-page").textContent=pages?`第 ${filingPage+1} / ${pages} 页`:"未匹配记录";
  $("filing-rows").innerHTML=rows.slice(filingPage*40,filingPage*40+40).map(e=>{
    const [k,name,org,no,date,where,url]=filingFields(e).map(escapeText);
    return `<tr><td>${k}</td><td>${name}</td><td>${org}</td>
      <td><button class="ref" onclick="resetFilings(this.textContent)">${no}</button></td>
      <td>${date}</td><td><a href="${url}" target="_blank" rel="noopener noreferrer">${where} ↗</a></td></tr>`;
  }).join("");
}
function saveFilings(){
  const data=filterFilings();
  if(!data.length)return;
  const rows=[["事项","服务或应用","原表单位","编号","日期","定位","附件原文"],...data.map(filingFields)];
  download(new Blob(["\uFEFF"+rows.map(r=>r.map(csvField).join(",")).join("\r\n")],{type:"text/csv"}),"北京AI服务索引.csv");
}


// ==================== 一企一档 360° 全景画像 & 研究员反馈动态推送 ====================
const REC_ACTION_WEIGHTS={view:1.0,star:2.5,annotate:3.0};
const REC_DECAY=0.85;
function domainTerms(){
  const s=new Set(["大模型","多模态","智能体","Agent","算力","智算","芯片","GPU","推理","训练","数据集","语料","人形机器人","具身智能","自动驾驶","智能座舱","数字孪生","工业","医疗","教育","金融","安全","视觉","语音","推荐","脑机","量子","可重构","端侧","视频","代码","搜索"]);
  for(const meta of Object.values(SEGMENT_KEYWORDS))for(const kw of (meta.kw||[]))if(kw.length>=2)s.add(kw);
  return [...s].sort();
}
function extractTerms(row){
  const segName=SEGMENT_KEYWORDS[row.segment_code]?.name||"";
  const text=`${row.product||""} ${row.enterprise_name||""} ${row.tags||""} ${segName}`.toLowerCase();
  const hits=domainTerms().filter(t=>text.includes(t.toLowerCase()));
  for(const raw of String(row.tags||"").split(/[;；,\s]+/)){
    const t=raw.trim();if(t.length>=2&&!hits.includes(t))hits.push(t);
  }
  return hits;
}
function loadFeedbackState(){
  try{
    const raw=localStorage.getItem(storageKey+"-fb");
    const obj=raw?JSON.parse(raw):null;
    if(obj&&Array.isArray(obj.events)&&Array.isArray(obj.boosts))return obj;
  }catch{}
  return {events:[],boosts:[]};
}
function saveFeedbackState(st){
  try{localStorage.setItem(storageKey+"-fb",JSON.stringify(st))}catch{}
}
function recordFeedback(cc,action,tags=""){
  const st=loadFeedbackState();
  st.events.push({credit_code:cc,action,tags:String(tags||""),ts:Date.now()});
  if(st.events.length>80)st.events=st.events.slice(-80);
  saveFeedbackState(st);
  renderRecs();
}
function starPub(cc){
  const r=DB.publicRows.find(x=>x.credit_code===cc);
  if(!r)return;
  recordFeedback(cc,"star",r.tags||"");
  showToast?.("已记录对 "+r.enterprise_name+" 的关注反馈，动态权重与推送已刷新");
}
function addBoostTerm(){
  const el=$("rec-boost-kw");if(!el)return;
  const t=el.value.trim();if(t.length<2)return;
  const st=loadFeedbackState();
  if(!st.boosts.includes(t))st.boosts.push(t);
  saveFeedbackState(st);el.value="";renderRecs();
}
function clearFeedback(){
  saveFeedbackState({events:[],boosts:[]});
  renderRecs();
  showToast?.("已清空研究员反馈并重置动态权重");
}
function computeDynamicRecs(state=loadFeedbackState(),topK=6,pendingK=5){
  const byCode=new Map(DB.publicRows.map(r=>[r.credit_code,r]));
  const sixMap=typeof PUBLIC_SIXDIM!=="undefined"?PUBLIC_SIXDIM:{};
  const kw={},seg={},dist={},seen=new Set(),neighbors=new Map();
  for(const p of PUBLIC_PARTNERS){
    if(!neighbors.has(p.left))neighbors.set(p.left,new Set());
    if(!neighbors.has(p.right))neighbors.set(p.right,new Set());
    neighbors.get(p.left).add(p.right);neighbors.get(p.right).add(p.left);
  }
  const valid=(state.events||[]).filter(e=>byCode.has(e.credit_code)&&REC_ACTION_WEIGHTS[e.action]);
  const n=valid.length;
  valid.forEach((ev,idx)=>{
    const w=REC_ACTION_WEIGHTS[ev.action]*Math.pow(REC_DECAY,n-1-idx);
    const row=byCode.get(ev.credit_code);seen.add(ev.credit_code);
    seg[row.segment_code]=(seg[row.segment_code]||0)+w;
    dist[row.district]=(dist[row.district]||0)+w;
    const terms=extractTerms(row);
    for(const raw of String(ev.tags||"").split(/[;；,\s]+/)){
      const t=raw.trim();if(t.length>=2&&!terms.includes(t))terms.push(t);
    }
    for(const term of terms)kw[term]=(kw[term]||0)+w;
  });
  for(const raw of (state.boosts||[])){const t=String(raw).trim();if(t.length>=2)kw[t]=(kw[t]||0)+3.5;}
  const norm=obj=>{
    const total=Object.values(obj).reduce((a,b)=>a+b,0);
    if(total<=0)return {};
    return Object.fromEntries(Object.entries(obj).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([k,v])=>[k,+(v/total).toFixed(4)]));
  };
  const kwN=norm(kw),segN=norm(seg),distN=norm(dist);
  const topKw=Object.entries(kwN).slice(0,12);
  const hasFb=Boolean(topKw.length||Object.keys(segN).length||Object.keys(distN).length);
  const pubRecs=[];
  for(const row of DB.publicRows){
    const cc=row.credit_code;if(seen.has(cc))continue;
    let score=0,reasons=[];
    if(!hasFb){
      if(sixMap[cc]){score+=0.5;reasons.push("含六维实证档案");}
      if(neighbors.get(cc)?.size){score+=0.3;reasons.push(`关联 ${neighbors.get(cc).size} 项公开合作`);}
      if(row.qualifications.includes("专精特新“小巨人”企业")){score+=0.2;reasons.push("专精特新“小巨人”");}
      if(score<=0)continue;
    }else{
      const terms=extractTerms(row);
      const hay=`${row.product} ${row.enterprise_name} ${row.tags||""}`.toLowerCase();
      const matched=[...new Set([...terms.filter(t=>kwN[t]),...Object.keys(kwN).filter(k=>hay.includes(k.toLowerCase()))])]
        .sort((a,b)=>kwN[b]-kwN[a]||a.localeCompare(b));
      const kwSim=Math.min(1,matched.reduce((s,k)=>s+kwN[k],0)*2.5);
      const segSim=segN[row.segment_code]||0, distSim=distN[row.district]||0;
      let eco=0;
      if([...(neighbors.get(cc)||[])].some(x=>seen.has(x))){eco+=0.8;reasons.push("与你关注企业存在实名公开合作");}
      if(sixMap[cc]){eco=Math.min(1,eco+0.3);reasons.push("含六维实证档案");}
      score=0.45*kwSim+0.30*segSim+0.15*distSim+0.10*eco;
      if(matched.length)reasons.unshift("命中动态词："+matched.slice(0,3).join("、"));
      if(segSim>0)reasons.push("同关注环节："+SEGMENT_KEYWORDS[row.segment_code].name);
      if(distSim>0)reasons.push("同关注区域："+row.district);
      if(score<=0.01)continue;
    }
    pubRecs.push({credit_code:cc,enterprise_name:row.enterprise_name,district:row.district,segment_code:row.segment_code,
      segment_name:SEGMENT_KEYWORDS[row.segment_code].name,product:row.product,score:+score.toFixed(3),reasons});
  }
  pubRecs.sort((a,b)=>b.score-a.score||a.credit_code.localeCompare(b.credit_code));
  const pendingRecs=[];
  if(hasFb&&topKw.length&&typeof ROSTER!=="undefined"){
    const seenP=new Set(), top8=topKw.slice(0,8).map(([k])=>k);
    for(const [b,nSerial,name,code,area,status] of ROSTER.rows){
      if(status!=="未核 AI 关联"||seenP.has(code))continue;
      const low=name.toLowerCase(), hits=top8.filter(k=>low.includes(k.toLowerCase()));
      if(!hits.length)continue;
      seenP.add(code);
      const grouped=area==="经济技术开发区"?"经开区":(area.endsWith("区")?area:area+"区");
      const dSim=distN[grouped]||0, kSim=Math.min(1,hits.reduce((s,k)=>s+kwN[k],0)*2.5);
      const sc=+(0.75*kSim+0.25*dSim).toFixed(3);
      const meta=ROSTER.batches[b-1];
      const reasons=["企业名命中关注词："+hits.slice(0,3).join("、")];
      if(dSim>0)reasons.push("同关注区域："+grouped);
      reasons.push("待核线索：未验证 AI 产品原文，严禁自动入库");
      pendingRecs.push({credit_code:code,enterprise_name:name,district:grouped,batch_title:meta.title,serial:nSerial,score:sc,reasons});
    }
    pendingRecs.sort((a,b)=>b.score-a.score||a.credit_code.localeCompare(b.credit_code));
  }
  return {feedback_count:n,has_feedback:hasFb,keyword_weights:topKw,segment_weights:Object.entries(segN).slice(0,6),
    district_weights:Object.entries(distN).slice(0,6),public_recs:pubRecs.slice(0,topK),pending_recs:pendingRecs.slice(0,pendingK)};
}
function renderRecs(){
  if(!$("rec-weights"))return;
  const rec=computeDynamicRecs();
  const chips=rec.keyword_weights.length
    ?`<b>当前动态关键词权重（反馈 ${rec.feedback_count} 次）：</b>`+rec.keyword_weights.slice(0,10).map(([k,w])=>`<span class="tag-chip" style="background:#e0f2fe;color:#0369a1">${escapeText(k)} ${(w*100).toFixed(1)}%</span>`).join(" ")
    :"<span style='color:#64748b'>冷启动模式：尚未采集研究员点击/关注反馈，当前优先推送六维实证与公开合作枢纽企业；点击任意企业「360° 全景画像」或「⭐ 关注反馈」后将实时动态调权。</span>";
  $("rec-weights").innerHTML=chips;
  $("rec-public-box").innerHTML=rec.public_recs.length?studyTable(
    [["推荐分","企业名称","区域","产业链环节","主导产品","白盒推荐理由"],
     ...rec.public_recs.map(x=>[x.score.toFixed(3),x.enterprise_name,x.district,x.segment_name,x.product,x.reasons.join(" ｜ ")])],
    rec.public_recs.map(x=>`<button class="btn btn-outline" onclick="openProfile360('${x.credit_code}')">360° 画像</button>`)
  ):"<p>暂无未查看推荐项，可点击「清空反馈重置权重」。</p>";
  $("rec-pending-box").innerHTML=rec.pending_recs.length?studyTable(
    [["线索分","企业名称","区域","认定批次","白盒线索说明（严格隔离）"],
     ...rec.pending_recs.map(x=>[x.score.toFixed(3),x.enterprise_name,x.district,`${x.batch_title} #${x.serial}`,x.reasons.join(" ｜ ")])],
    rec.pending_recs.map(x=>`<button class="btn btn-outline" onclick="showRoster();$('dir-kw').value='${x.credit_code}';renderRoster()">去名录核查</button>`)
  ):"<p>点击企业「360° 全景画像」「⭐ 关注」或输入关注词后，系统将从 9,881 家跨行业名录中动态筛选高相关待核线索。</p>";
}
let p360CurrentCode=null, p360ActiveTab="six";
function closeProfile360(){if($("profile-360-panel"))$("profile-360-panel").hidden=true;p360CurrentCode=null;}
function switchP360Tab(tab){
  p360ActiveTab=tab;
  for(const k of ["six","timeline","records","peers","sources"]){
    const sec=$("p360-tab-"+k), btn=$("p360-btn-"+k);
    if(sec)sec.hidden=(k!==tab);
    if(btn)btn.setAttribute("aria-pressed",k===tab?"true":"false");
  }
}
function stepProfile360(delta){
  if(!p360CurrentCode||!DB.publicRows.length)return;
  const idx=DB.publicRows.findIndex(x=>x.credit_code===p360CurrentCode);
  if(idx<0)return;
  const nxt=(idx+delta+DB.publicRows.length)%DB.publicRows.length;
  openProfile360(DB.publicRows[nxt].credit_code,p360ActiveTab);
}
function sortDateKey(s){
  const m=String(s||"").match(/(\d{4})[年\-\/.]?(\d{1,2})?[月\-\/.]?(\d{1,2})?/);
  if(!m)return "9999-99-99";
  return `${m[1]}-${String(m[2]||"01").padStart(2,"0")}-${String(m[3]||"01").padStart(2,"0")}`;
}
function buildPublicLifecycle(r,six,rHist,fEvs,pLinks,segName){
  const evs=[];
  const cc=r.credit_code;
  if(six&&six.founded_date){
    evs.push({date:six.founded_date,sortKey:sortDateKey(six.founded_date),stage:"创立登记",color:"#0f2942",
      title:"企业创立与工商登记",detail:`注册成立（${six.listing_status||"登记存续"}${six.stock_code&&six.stock_code!=="未上市"?" · "+six.stock_code:""}），统一社会信用代码 ${cc}。`,url:six.source_url});
  }else{
    evs.push({date:"创立起始",sortKey:"0000-00-00",stage:"创立登记",color:"#64748b",
      title:"工商创立登记（待对接市监局注册库）",detail:`当前公开公告未单列成立日期，已核验统一社会信用代码 ${cc}（登记机关区划码 ${cc.slice(2,8)}，归属 ${r.district}）。`,url:r.registration||r.source});
  }
  for(const h of rHist){
    evs.push({date:h.day,sortKey:sortDateKey(h.day),stage:"资质申报认定",color:"#1d4ed8",
      title:`入选 ${h.title}（原表第 ${h.serial} 号）`,detail:`北京市经信局正式公告认定，口径：${h.areaType} · ${h.area}。`,url:h.url});
  }
  if(!rHist.length||(r.identity_basis==="定期报告")){
    evs.push({date:r.period,sortKey:sortDateKey(r.period),stage:"定期报告披露",color:"#1d4ed8",
      title:`${r.identity_basis}披露梯度身份：${r.qualifications.join(" / ")}`,detail:r.note,url:r.source});
  }
  for(const f of fEvs){
    evs.push({date:f.date,sortKey:sortDateKey(f.date),stage:"AI 产品备案",color:"#0f766e",
      title:`国家网信办生成式 AI ${f.kind}：${f.product}`,detail:`服务编号 ${f.no}（附件第 ${f.page} 页）。`,url:f.url});
  }
  for(const p of pLinks){
    const other=p.left===cc?p.right_name:p.left_name;
    evs.push({date:p.date,sortKey:sortDateKey(p.date),stage:"产业链合作",color:"#b45309",
      title:`公开实名合作 · ${other}（${p.category}）`,detail:p.detail,url:p.source||""});
  }
  const extra=typeof SOURCE_NOTES!=="undefined"?SOURCE_NOTES[cc]:null;
  if(extra){
    evs.push({date:r.period,sortKey:sortDateKey(r.period)+"z",stage:"公开里程碑",color:"#7c3aed",
      title:extra.title,detail:extra.detail,url:extra.url});
  }
  evs.sort((a,b)=>a.sortKey.localeCompare(b.sortKey));
  evs.push({date:"2026 至今",sortKey:"9999-99-99",stage:"当前综合画像",color:"#15803d",
    title:`现行定位：${segName} ｜ 最高身份：${r.qualifications.join("、")}`,
    detail:`主导 AI 产品：${r.product}（证据类型：${r.proof_kind}）${six&&six.revenue_yi!=null?` ｜ 最近年报营收 ${six.revenue_yi} 亿元`:""}${six&&six.invention_patents!=null?` ｜ 发明专利 ${six.invention_patents} 项`:""}${r.tags?` ｜ 研究标注：${r.tags}`:""}`,
    url:r.proof_url});
  return evs;
}
const GB2260_BJ={"110000":"北京市市级登记","110101":"北京市东城区","110102":"北京市西城区","110105":"北京市朝阳区","110106":"北京市丰台区","110107":"北京市石景山区","110108":"北京市海淀区","110109":"北京市门头沟区","110111":"北京市房山区","110112":"北京市通州区","110113":"北京市顺义区","110114":"北京市昌平区","110115":"北京市大兴区","110116":"北京市怀柔区","110117":"北京市平谷区","110118":"北京市密云区","110119":"北京市延庆区","110302":"北京经开区(原码)","110400":"北京经济技术开发区"};
function decodeRegArea(cc){const c=String(cc||"").slice(2,8);return GB2260_BJ[c]?`${c}（${GB2260_BJ[c]}）`:c}
function exportProfile360Docx(cc){
  const r=DB.publicRows.find(x=>x.credit_code===cc);
  if(!r||typeof enterpriseBriefWordFile!=="function")return;
  const six=(typeof PUBLIC_SIXDIM!=="undefined"&&PUBLIC_SIXDIM[cc])||null;
  const basis=areaBasis(r), segName=SEGMENT_KEYWORDS[r.segment_code].name, layer=SEGMENT_KEYWORDS[r.segment_code].layer;
  const rHist=(typeof ROSTER!=="undefined"?ROSTER.rows.filter(x=>x[3]===cc).map(([b,n,,,area])=>{const m=ROSTER.batches[b-1];return {title:m.title,day:m.day,serial:n,areaType:m.area,area,url:m.url}}).sort((a,b)=>sortDateKey(a.day).localeCompare(sortDateKey(b.day))):[]);
  const fEvs=(typeof FILINGS!=="undefined"?FILINGS.events.filter(e=>e[5]===r.enterprise_name).map(e=>({kind:e[3],product:e[4],no:e[6],date:e[7],page:e[1],url:(FILINGS.annex[e[0]-1]?.url||"")+"#page="+e[1]})).sort((a,b)=>sortDateKey(a.date).localeCompare(sortDateKey(b.date))):[]);
  const pLinks=PUBLIC_PARTNERS.filter(p=>p.left===cc||p.right===cc);
  const lifecycle=buildPublicLifecycle(r,six,rHist,fEvs,pLinks,segName);
  const fmt=(v,u="")=>v==null?"未公开披露 (NULL)":`${v}${u}`;
  const blocks=[
    ["一、企业全生命周期成长时间轴（从创立申报至今）",lifecycle.map((ev,i)=>`${i+1}. [${ev.stage}] ${ev.date} · ${ev.title} — ${ev.detail}`)],
    ["二、六维全景档案摘要",[
      `① 资质认定：${r.qualifications.join("、")}（来源：${r.identity_basis} / ${r.period}；经信局 14 批次命中 ${rHist.length} 条）${six?"；明细："+six.qual_detail:""}`,
      `② 基础登记：统一社会信用代码 ${cc}；归属区域 ${r.district}（${basis}）；登记机关区划码 ${decodeRegArea(cc)}${six?`；成立日期 ${six.founded_date||"待核"}；上市状态 ${six.listing_status}（${six.stock_code}）`:""}`,
      `③ 创新要素与备案：主导 AI 产品「${r.product}」（证据：${r.proof_kind}）；国家网信办同全称备案 ${fEvs.length} 条${six?`；高企 ${six.high_tech_status}；发明专利 ${fmt(six.invention_patents," 项")}；研发投入 ${fmt(six.rd_expense_wan," 万元")}`:"；公开专利/研发投入未披露 (NULL)"}`,
      `④ 经营成长与边界：${six?`披露周期 ${six.report_period}；公开营收 ${fmt(six.revenue_yi," 亿元")}；资本进展 ${six.financing_round||"未公开披露"}`:"非上市/未公开财报主体，公开营收严格留空 (NULL)，严禁推造"}`,
      `⑤ 人才要素：${six?`研发人数 ${fmt(six.rd_headcount," 人")}；研发占比 ${fmt(six.rd_ratio_pct,"%")}；团队特征 ${six.talent_note||"未披露"}`:"研发人数与占比未公开披露 (NULL)"}`,
      `⑥ 产业链定位与合作：${layer} · ${segName}（${r.segment_code}）；已核实名上下游合作 ${pLinks.length} 项${six?"；定位备注："+six.chain_role_note:""}`
    ]],
    ["三、历次经信局认定与网信办备案明细",[
      ...(rHist.length?rHist.map(x=>`[经信局认定] ${x.day} · ${x.title} #${x.serial}（${x.areaType}：${x.area}）`):["[经信局认定] 经定期报告入库，未列于 14 份专精特新附件中"]),
      ...(fEvs.length?fEvs.map(x=>`[网信办${x.kind}] ${x.date} · ${x.product}（编号 ${x.no}，P.${x.page}）`):["[网信办备案] 暂无同全称公开生成式 AI 备案/登记记录"]),
      ...(pLinks.length?pLinks.map(p=>`[实名合作] ${p.date} · ${p.left===cc?p.right_name:p.left_name}（${p.category}）：${p.detail}`):[])
    ]],
    ["四、权威公开溯源链接与研究标注",[
      `身份依据原文：${r.source}`,
      `AI 关联依据原文：${r.proof_url}`,
      `原文页码/定位：${r.proof_locator}`,
      `核验口径备注：${r.note}`,
      `当前研究员自定义标签：${r.tags||"（未添加）"}`
    ]]
  ];
  const blob=enterpriseBriefWordFile(
    `一企一档 360° 全景调研简报 · ${r.enterprise_name}`,
    `统一社会信用代码：${cc} ｜ 区域：${r.district}（${basis}） ｜ 环节：${layer}·${segName} ｜ 数据红线：未公开字段严禁估算`,
    blocks
  );
  const safeName=r.enterprise_name.replace(/[\\/:*?"<>|]/g,"_");
  download(blob,`${safeName}_360全景调研简报.docx`);
  return blob;
}
function openProfile360(cc,keepTab){
  const r=DB.publicRows.find(x=>x.credit_code===cc);
  if(!r||!$("profile-360-panel"))return;
  p360CurrentCode=cc;
  if(keepTab)p360ActiveTab=keepTab;
  recordFeedback(cc,"view",r.tags||"");
  const six=(typeof PUBLIC_SIXDIM!=="undefined"&&PUBLIC_SIXDIM[cc])||null;
  const basis=areaBasis(r);
  const segName=SEGMENT_KEYWORDS[r.segment_code].name, layer=SEGMENT_KEYWORDS[r.segment_code].layer;
  const sameSegRows=DB.publicRows.filter(x=>x.segment_code===r.segment_code&&x.credit_code!==cc);
  const sameDistRows=DB.publicRows.filter(x=>x.district===r.district&&x.credit_code!==cc);
  const rHist=(typeof ROSTER!=="undefined"?ROSTER.rows.filter(x=>x[3]===cc).map(([b,n,name,code,area,st])=>{
    const m=ROSTER.batches[b-1];return {title:m.title,day:m.day,serial:n,areaType:m.area,area,url:m.url};
  }).sort((a,b)=>sortDateKey(a.day).localeCompare(sortDateKey(b.day))):[]);
  const fEvs=(typeof FILINGS!=="undefined"?FILINGS.events.filter(e=>e[5]===r.enterprise_name).map(e=>({
    kind:e[3],product:e[4],no:e[6],date:e[7],page:e[1],url:(FILINGS.annex[e[0]-1]?.url||"")+"#page="+e[1]
  })).sort((a,b)=>sortDateKey(a.date).localeCompare(sortDateKey(b.date))):[]);
  const pLinks=PUBLIC_PARTNERS.filter(p=>p.left===cc||p.right===cc);
  const lifecycle=buildPublicLifecycle(r,six,rHist,fEvs,pLinks,segName);
  const firstDecl=rHist.length?`${rHist[0].day}（${rHist[0].title}）`:`${r.period}（${r.identity_basis}）`;
  const fmt=(v,u="")=>v==null?"未公开披露 (NULL)":`${v}${u}`;
  const card=(title,body)=>`<div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:10px 12px;font-size:12.5px;line-height:1.55"><div style="font-weight:700;color:#0f2942;margin-bottom:4px">${title}</div><div>${body}</div></div>`;
  const lifeStrip=`<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px;margin:8px 0 10px;padding:9px 11px;background:#f0f9ff;border:1px solid #bae6fd;border-radius:8px;font-size:12px">
    <div><span style="color:#0369a1;font-weight:700">① 企业创立</span><br>${six&&six.founded_date?`<b>${escapeText(six.founded_date)}</b> 成立`:"待接入市监局成立日期"}</div>
    <div><span style="color:#1d4ed8;font-weight:700">② 首次申报/认定</span><br><b>${escapeText(firstDecl)}</b></div>
    <div><span style="color:#0f766e;font-weight:700">③ 历年演进足迹</span><br>认定 <b>${rHist.length}</b> 次 · 网信备案 <b>${fEvs.length}</b> 次 · 合作 <b>${pLinks.length}</b> 项</div>
    <div><span style="color:#15803d;font-weight:700">④ 至今综合状态</span><br><b>${escapeText(r.qualifications[0]||"已核主体")}</b> · ${escapeText(segName)}</div>
  </div>`;
  const renderTimeline=items=>`<div style="border-left:3px solid #cbd5e1;margin:8px 0 6px 10px;padding-left:14px">${items.map(ev=>`
    <div style="position:relative;margin-bottom:10px;padding:8px 10px;background:#fff;border:1px solid #e2e8f0;border-radius:6px;font-size:12.5px">
      <span style="display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:700;color:#fff;background:${ev.color};margin-right:6px">${escapeText(ev.stage)}</span>
      <b style="color:#0f2942">${escapeText(ev.date)}</b>　<b>${escapeText(ev.title)}</b>
      <div style="color:#475569;margin-top:3px">${escapeText(ev.detail)}${ev.url?` <a href="${escapeText(ev.url)}" target="_blank" rel="noopener noreferrer">核验原文 ↗</a>`:""}</div>
    </div>`).join("")}</div>`;
  const timelineHtml=`<h4>企业全生命周期成长档案（从创立申报至今 · 共 ${lifecycle.length} 个核验节点）</h4>
    <p style="font-size:12px;color:#64748b;margin:2px 0 6px">按时间顺序自动归集该企业从成立登记、历次市经信局专精特新申报认定、国家网信办生成式 AI 备案变更、公开上下游合作到 2026 现行状态的全部可核验足迹（未公开字段严禁编造）。</p>
    ${renderTimeline(lifecycle)}`;
  const sixGrid=`${lifeStrip}<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px;margin:10px 0">
    ${card("① 资质认定",`披露身份：${r.qualifications.map(q=>`<span class="tag-chip">${q}</span>`).join("")}<br>身份来源：${escapeText(r.identity_basis)}（${escapeText(r.period)}）<br>经信局 14 批次命中：<b>${rHist.length}</b> 条${six?"<br>资质明细："+escapeText(six.qual_detail):""}`)}
    ${card("② 基础登记与区划口径",`统一社会信用代码：<code>${cc}</code><br>归属区域：<b>${escapeText(r.district)}</b>（${escapeText(basis)}）<br>登记机关行政区（第3–8位）：<code>${escapeText(decodeRegArea(cc))}</code>${six?`<br>成立日期：${escapeText(six.founded_date||"待核")} ｜ 上市状态：${escapeText(six.listing_status)}（${escapeText(six.stock_code)}）`:"<br>成立/股本：可点击「原始溯源」核查工商或公告原文"}`)}
    ${card("③ 创新要素与 AI 备案",`主导 AI 产品：<b>${escapeText(r.product)}</b><br>AI 证据强度：${escapeText(r.proof_kind)} ｜ 国家网信办同全称备案：<b>${fEvs.length}</b> 条${six?`<br>高企资格：${escapeText(six.high_tech_status)} ｜ 发明专利：${escapeText(fmt(six.invention_patents," 项"))}<br>研发投入：${escapeText(fmt(six.rd_expense_wan," 万元"))}`:"<br>专利/研发投入：暂无公开年报归集（未公开披露 NULL）"}`)}
    ${card("④ 经营成长与披露边界",six?`披露周期：${escapeText(six.report_period)}<br>公开营收：<b>${escapeText(fmt(six.revenue_yi," 亿元"))}</b><br>资本/融资进展：${escapeText(six.financing_round||"未公开披露")}<br><a href="${escapeText(six.source_url)}" target="_blank" rel="noopener noreferrer">核验财报/公告原文 ↗</a>`:"该企业为非上市或未公开财报主体。<br><b>公开营收：未公开披露 (NULL)</b>（严禁估算或填 0）。<br>可在「模拟研究」区查看同行业方法演示。")}
    ${card("⑤ 人才要素",six?`研发人员数：${escapeText(fmt(six.rd_headcount," 人"))}<br>研发人员占比：${escapeText(fmt(six.rd_ratio_pct,"%"))}<br>核心团队特征：${escapeText(six.talent_note||"未公开披露")}`:"研发人数 / 占比：未公开披露 (NULL)。<br>暂仅对年报/招股书明确披露的 16 家主体归集人才量化数据。")}
    ${card("⑥ 产业链定位与实名合作",`所属层级：${escapeText(layer)}<br>细分环节：<b>${escapeText(segName)}</b>（${r.segment_code}）<br>样本内同环节 ${sameSegRows.length+1} 家 ｜ 同区域 ${sameDistRows.length+1} 家<br>已核实名合作：<b>${pLinks.length}</b> 项${six?"<br>定位备注："+escapeText(six.chain_role_note):""}`)}
  </div>
  <details open style="margin-top:8px;padding:8px 10px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px"><summary style="cursor:pointer;font-weight:700;color:#0f2942">📅 企业全生命周期成长轨迹（创立申报 → 至今，共 ${lifecycle.length} 个节点）</summary>${renderTimeline(lifecycle)}</details>`;
  const recHtml=`<h4>一、北京市经信局 14 批次认定名录记录（共 ${rHist.length} 条）</h4>`
    +(rHist.length?studyTable([["批次标题","发布日期","原表序号","区域口径","公告区域","原文"],...rHist.map(x=>[x.title,x.day,String(x.serial),x.areaType,x.area,"查看"])],
      rHist.map(x=>`<a href="${escapeText(x.url)}" target="_blank" rel="noopener noreferrer">原件 ↗</a>`))
      :`<p style="color:#64748b">该企业通过上市公司/挂牌定期报告入库，未列于 14 份专精特新认定批次附件中。</p>`)
    +`<h4 style="margin-top:10px">二、国家网信办北京属地生成式 AI 服务记录（共 ${fEvs.length} 条）</h4>`
    +(fEvs.length?studyTable([["事项","服务或应用名称","服务编号","日期","页码"],...fEvs.map(x=>[x.kind,x.product,x.no,x.date,`P.${x.page}`])],
      fEvs.map(x=>`<a href="${escapeText(x.url)}" target="_blank" rel="noopener noreferrer">定位 ↗</a>`))
      :`<p style="color:#64748b">暂无国家网信办同全称公开备案/登记记录。</p>`);
  const peerHtml=`<h4>一、已核产业链实名上下游合作（共 ${pLinks.length} 项）</h4>`
    +(pLinks.length?studyTable([["合作企业（点击切换画像）","合作日期","类型","公开合作摘要"],...pLinks.map(p=>{const oname=p.left===cc?p.right_name:p.left_name;return [oname,p.date,p.category,p.detail];})],
      pLinks.map(p=>{const other=p.left===cc?p.right:p.left;return `<button class="btn btn-outline" onclick="openProfile360('${other}')">查看对方 360°</button>`;}))
      :`<p style="color:#64748b">当前暂无纳入实证库的公开上下游合作记录。</p>`)
    +`<h4 style="margin-top:10px">二、同细分环节企业（${escapeText(segName)}，另 ${sameSegRows.length} 家 · 点击任意切换）</h4>`
    +`<div style="display:flex;flex-wrap:wrap;gap:6px;margin:6px 0">${sameSegRows.slice(0,24).map(x=>`<button class="btn btn-outline" style="padding:3px 8px;font-size:12px" onclick="openProfile360('${x.credit_code}')">${escapeText(x.enterprise_name)}（${escapeText(x.district)}）</button>`).join("")||"<span style='color:#64748b'>暂无其他同环节样本</span>"}</div>`
    +`<h4 style="margin-top:10px">三、同行政区企业（${escapeText(r.district)}，另 ${sameDistRows.length} 家 · 点击任意切换）</h4>`
    +`<div style="display:flex;flex-wrap:wrap;gap:6px;margin:6px 0">${sameDistRows.slice(0,24).map(x=>`<button class="btn btn-outline" style="padding:3px 8px;font-size:12px" onclick="openProfile360('${x.credit_code}')">${escapeText(x.enterprise_name)}（${escapeText(SEGMENT_KEYWORDS[x.segment_code].name)}）</button>`).join("")||"<span style='color:#64748b'>暂无其他同区样本</span>"}</div>`;
  const srcHtml=`<div style="font-size:13px;line-height:1.7">
    <p><b>身份依据原文：</b><a href="${escapeText(r.source)}" target="_blank" rel="noopener noreferrer">${escapeText(r.source)} ↗</a></p>
    <p><b>AI 产品/关联依据原文：</b><a href="${escapeText(r.proof_url)}" target="_blank" rel="noopener noreferrer">${escapeText(r.proof_url)} ↗</a></p>
    <p><b>原文页码/定位：</b>${escapeText(r.proof_locator)}</p>
    <p><b>核验说明与口径备注：</b>${escapeText(r.note)}</p>
    <p><b>当前研究员自定义标签：</b>${r.tags?escapeText(r.tags):"（尚未添加，可在下方企业列表中点击编辑并保存）"}</p>
    <p><b>动态推荐提取技术词：</b>${extractTerms(r).map(t=>`<span class="tag-chip">${escapeText(t)}</span>`).join(" ")||"暂无"}</p>
  </div>`;
  const selectorOpts=DB.publicRows.map(x=>`<option value="${x.credit_code}"${x.credit_code===cc?" selected":""}>${escapeText(x.enterprise_name)}（${escapeText(x.district)}）</option>`).join("");
  $("profile-360-panel").innerHTML=`<div class="panel-hdr" style="flex-wrap:wrap;gap:8px">
    <div><h3>一企一档 360° 全景画像（创立申报至今） · ${escapeText(r.enterprise_name)}</h3>
      <p><code>${cc}</code> ｜ ${escapeText(r.district)}（${escapeText(basis)}） ｜ ${escapeText(layer)} · ${escapeText(segName)}</p></div>
    <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
      <select aria-label="切换企业360画像" style="max-width:220px" onchange="openProfile360(this.value,p360ActiveTab)">${selectorOpts}</select>
      <button class="btn btn-outline" onclick="stepProfile360(-1)">← 上一家</button>
      <button class="btn btn-outline" onclick="stepProfile360(1)">下一家 →</button>
      <button class="btn btn-primary" onclick="exportProfile360Docx('${cc}')">📄 导出 360° 简报(.docx)</button>
      <button class="btn btn-primary" onclick="starPub('${cc}')">⭐ 关注并调权</button>
      <button class="btn btn-outline" onclick="closeProfile360()">关闭画像</button>
    </div></div>
    <div class="study-switch" style="margin:8px 0">
      <button id="p360-btn-six" aria-pressed="true" onclick="switchP360Tab('six')">全周期概览与六维卡片</button>
      <button id="p360-btn-timeline" aria-pressed="false" onclick="switchP360Tab('timeline')">创立至今时间轴（${lifecycle.length}）</button>
      <button id="p360-btn-records" aria-pressed="false" onclick="switchP360Tab('records')">认定与备案明细（${rHist.length+fEvs.length}）</button>
      <button id="p360-btn-peers" aria-pressed="false" onclick="switchP360Tab('peers')">上下游合作与同区对标</button>
      <button id="p360-btn-sources" aria-pressed="false" onclick="switchP360Tab('sources')">原始溯源与研究标注</button>
    </div>
    <div id="p360-tab-six">${sixGrid}</div>
    <div id="p360-tab-timeline" hidden>${timelineHtml}</div>
    <div id="p360-tab-records" hidden>${recHtml}</div>
    <div id="p360-tab-peers" hidden>${peerHtml}</div>
    <div id="p360-tab-sources" hidden>${srcHtml}</div>`;
  switchP360Tab(p360ActiveTab);
  $("profile-360-panel").hidden=false;
  $("profile-360-panel").scrollIntoView?.({block:"start"});
}
