const $=id=>document.getElementById(id);
const storageKey="bj-v5-"+RAW_DATA.version;
let current="tab-macro",lastPolicy;
function safeField(x){return !/[<>"'&\\\x00-\x08]/.test(x)}
function escapeText(x){return String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function saveState(pub=false){
  try{
    if(pub) localStorage.setItem(storageKey+"-pub",JSON.stringify(DB.publicRows.map(r=>[r.credit_code,r.tags,r.segment_code])));
    else localStorage.setItem(storageKey,JSON.stringify({...DB,publicRows:undefined}));
  }catch{$("store-info").textContent="浏览器限制本地保存。修改仅在本次打开期间有效，请及时导出。"}
}
// The released R5 snapshot contained no default public tags.
const legacyKey="bj-v5-53614a8289459a48";
const legacySegments=Object.freeze({
  "91110000802044347C": "L1-04",
  "91110101306363904L": "L3-04",
  "91110101MA01N4KYXK": "L3-01",
  "91110105567480236M": "L3-04",
  "91110105MA01WTBP6Y": "L2-04",
  "91110105MADA7HPY1Y": "L3-03",
  "91110106MA0069KQ4X": "L2-03",
  "91110108560358422K": "L1-04",
  "911101086615677848": "L3-01",
  "91110108670550116N": "L3-03",
  "91110108742611943A": "L3-03",
  "91110108755280303D": "L2-04",
  "911101087675309042": "L2-03",
  "91110108799022234R": "L1-03",
  "91110108MA01DPC38P": "L1-01",
  "91110108MA0204YE05": "L2-03",
  "91110108MAC685XQ40": "L2-04",
  "91110108MACG2KBH8F": "L2-01",
  "91110108MACMEYTJ8Y": "L2-02",
  "91110108MACRNDC354": "L3-04",
  "91110108MACTH7TU73": "L2-04",
  "91110108MAD5AUM52T": "L2-02",
  "91110108MAD5RTTH5R": "L2-03",
  "91110111MA020Q1B6T": "L2-04",
  "91110400MAD3Q0NU7N": "L2-04",
  "91110400MAD7G99Q9D": "L1-04",
  "91350103MA338C6506": "L1-03"
});
const priorKey="bj-v5-4f9f12909b75fcc6";
const priorSegments=Object.freeze({
  "91110000802044347C": "L1-04",
  "91110101306363904L": "L3-04",
  "911101015751553535": "L3-04",
  "91110101MA01N4KYXK": "L3-01",
  "91110105567480236M": "L3-04",
  "91110105664641441Q": "L1-04",
  "91110105MA00ERDA17": "L1-04",
  "91110105MA01AC5W9T": "L2-04",
  "91110105MA01J52M8T": "L1-04",
  "91110105MA01WTBP6Y": "L2-04",
  "91110105MADA7HPY1Y": "L3-03",
  "91110106MA0069KQ4X": "L2-03",
  "91110106MA01JYGX6F": "L3-01",
  "91110108560358422K": "L1-04",
  "911101085790313156": "L1-04",
  "911101086615677848": "L3-01",
  "91110108670550116N": "L3-03",
  "91110108742611943A": "L3-03",
  "91110108755280303D": "L2-04",
  "911101087675309042": "L2-03",
  "91110108799022234R": "L1-03",
  "91110108MA00AE3415": "L2-03",
  "91110108MA01DPC38P": "L1-01",
  "91110108MA01LTDJXR": "L3-04",
  "91110108MA01N6YX6D": "L2-03",
  "91110108MA0204YE05": "L2-03",
  "91110108MAC685XQ40": "L2-04",
  "91110108MAC77QW59A": "L2-04",
  "91110108MACG2KBH8F": "L2-01",
  "91110108MACMEYTJ8Y": "L2-02",
  "91110108MACRNDC354": "L3-04",
  "91110108MACTH7TU73": "L2-04",
  "91110108MAD5AUM52T": "L2-02",
  "91110108MAD5RTTH5R": "L2-03",
  "91110108MAD8G9X85Q": "L2-02",
  "91110109MAD8713AXG": "L3-01",
  "91110111MA020Q1B6T": "L2-04",
  "91110114MA00CQBY1T": "L2-04",
  "91110114MACB6H0LXE": "L2-03",
  "911103023182622892": "L3-02",
  "91110400MAD3Q0NU7N": "L2-04",
  "91110400MAD7G99Q9D": "L1-04",
  "91350103MA338C6506": "L1-03"
});
function restore(){
  const failures=[];
  try{
    const raw=localStorage.getItem(storageKey);
    if(raw!==null){
      const state=JSON.parse(raw);
      if(!state||state.version!==RAW_DATA.version||!Array.isArray(state.auditLogs)||!validState(state))
        throw Error("模拟库不完整");
      DB={...state,publicRows:DB.publicRows,taxonomy:RAW_DATA.taxonomy};
    }
  }catch{failures.push("模拟库")}
  try{
    const raw=localStorage.getItem(storageKey+"-pub");
    const recent=raw===null&&storageKey!==priorKey?localStorage.getItem(priorKey+"-pub"):null;
    const baseSegments=recent===null?legacySegments:priorSegments;
    const legacy=recent!==null?recent:raw===null&&storageKey!==legacyKey?localStorage.getItem(legacyKey+"-pub"):null;
    const edits=JSON.parse(raw??legacy??"[]");
    const records=new Map(DB.publicRows.map(r=>[r.credit_code,r]));
    const seen=new Set();
    if(!Array.isArray(edits))throw Error("格式错误");
    for(const item of edits){
      if(!Array.isArray(item)||item.length!==3)throw Error("标注列缺失");
      const [cc,tags,seg]=item;
      if(!records.has(cc)||seen.has(cc)||typeof tags!=="string"||typeof seg!=="string"||
         !Object.hasOwn(SEGMENT_KEYWORDS,seg))throw Error("标注异常");
      seen.add(cc);
    }
    if(legacy!==null&&edits.length!==Object.keys(baseSegments).length)throw Error("旧版记录缺失");
    const pending=edits.map(([cc,tags,seg])=>{
      const row=records.get(cc);
      if(legacy===null)return [row,{tags,segment_code:seg}];
      if(!Object.hasOwn(baseSegments,cc))throw Error("未知旧版代码");
      const changes={};
      for(const [field,base,value] of [["tags","",tags],["segment_code",baseSegments[cc],seg]]){
        if(value===base)continue;
        if(row[field]!==base&&row[field]!==value)throw Error("新旧标注冲突");
        changes[field]=value;
      }
      return [row,changes];
    });
    for(const [row,changes] of pending)Object.assign(row,changes);
    if(legacy!==null)$("store-info").textContent="已读取第五轮旧版标注。请核对后保存，旧记录保留。";
  }catch{failures.push("公开标注")}
  if(failures.length)$("store-info").textContent=failures.join("、")+"未恢复，原存储暂未改写。请先备份本地记录再编辑。";
}
function validState(data){
  if(![data.enterprises,data.metrics,data.qualifications,data.supplyEdges,data.chainMappings].every(a=>a.every(r=>Object.values(r).every(safeField))))return false;
  const ids=new Set(data.enterprises.map(e=>e.credit_code));
  const main=data.chainMappings.filter(m=>m.role_type==="主环节");
  const pairs=new Set(data.supplyEdges.map(e=>e.upstream_credit_code+e.downstream_credit_code));
  const cnt=TIER_ORDER.slice(0,5).map(q=>data.qualifications.filter(r=>r.qualification_type===q).length);
  return cnt.every((x,i)=>!i||x<cnt[i-1])&&ids.size===data.enterprises.length&&
    [...ids].every(cc=>verifyGB32100(cc).ok)&&main.length===ids.size&&
    [main,data.metrics].every(a=>a.length===ids.size&&new Set(a.map(e=>e.credit_code)).size===ids.size)&&
    [...data.metrics,...data.chainMappings,...data.qualifications].every(x=>ids.has(x.credit_code))&&
    pairs.size===data.supplyEdges.length&&data.supplyEdges.every(e=>Number.isFinite(e.dependency_weight)&&e.dependency_weight>0&&e.dependency_weight<=1&&ids.has(e.upstream_credit_code)&&ids.has(e.downstream_credit_code)&&e.upstream_credit_code!==e.downstream_credit_code)
}
function useMode(pub){
  $("filings").hidden=true;$("mode-f").classList.remove("active");
  $("roster").hidden=true;$("mode-r").classList.remove("active");
  $("public").hidden=!pub;$("demo").hidden=pub;
  $("mode-p").classList.toggle("active",pub);$("mode-d").classList.toggle("active",!pub);
  if(pub)renderPublic();else refreshAllViews();
}
function areaBasis(r){
  if(r.identity_basis==="定期报告")return "定期报告";
  return String(r.note||"").includes("GB 32100")?"所属区+GB32100双印证":"注册区域直证";
}
function clearPublic(){for(const k of ["kw","d","s","q","origin","basis","kind"])if($("pub-"+k))$("pub-"+k).value="";renderPublic()}
function pubRows(){
  let [kw,d,s,q,origin,basis,kind]=["kw","d","s","q","origin","basis","kind"].map(k=>($("pub-"+k)?.value||"").trim());
  return DB.publicRows.filter(r=>(!origin||r.identity_basis===origin)&&(!basis||areaBasis(r)===basis)&&(!kind||r.proof_kind===kind)&&(!d||r.district===d)&&(!s||r.segment_code===s)&&(!q||r.qualifications.includes(q))&&[r.credit_code,r.enterprise_name,r.product,r.tags].join(" ").toLowerCase().includes(kw.toLowerCase()));
}
function options(arr){
  return arr.map(([v,label])=>`<option value="${escapeText(v)}">${escapeText(label)}</option>`).join("");
}
function savePub(cc){
  if(!requireRole("researcher","保存企业研究标注"))return;
  const r=DB.publicRows.find(x=>x.credit_code===cc);
  if(!r||!verifyGB32100(cc).ok)return;
  r.tags=$("tag-"+cc).value.trim();r.segment_code=$("seg-"+cc).value;
  if(typeof recordFeedback==="function")recordFeedback(cc,"annotate",r.tags);
  saveState(true);renderPublic();
  if(typeof pushSharedAnnotation==="function")pushSharedAnnotation(cc,{tags:r.tags,segment_code:r.segment_code});
  $("pub-total").textContent+="　·　已更新研究标注并同步动态权重";
  if(typeof showToast==="function")showToast(`✅ 已保存「${r.enterprise_name}」的研究环节与标注`);
}
function renderPublic(){
  const rows=pubRows(), qs=rows.flatMap(x=>x.qualifications);
  renderStudy(rows);
  const hits=$("pub-q").value?"匹配所选身份 "+rows.length+" 条　·　":"";
  $("pub-total").textContent=`${rows.length} 家企业　·　${hits}全部关联身份 ${qs.length} 条　·　${new Set(rows.map(r=>r.segment_code)).size} 个主环节`;
  const groups=[["登记区域","d",rows.map(x=>x.district)],["产业环节","s",rows.map(x=>x.segment_code)],["全部关联身份","q",qs]];
  $("pub-bars").innerHTML=groups.map(([title,key,values])=>{
    const counts=[...new Set(values)].map(v=>[v,values.filter(x=>x===v).length]).sort((a,b)=>b[1]-a[1]);
    return `<div><h3>${title}</h3>${counts.map(([v,n])=>`<button class="barlist" aria-pressed="${$("pub-"+key).value===v}" data-choice="${escapeText(v)}" onclick="filterPub('${key}',this.dataset.choice)"><span>${escapeText(SEGMENT_KEYWORDS[v]?.name||v)}</span><span style="width:30%"><i style="width:${n/rows.length*100}%"></i></span><b>${n}</b></button>`).join("")}</div>`;
  }).join("");
  const canEditPub=canRole("researcher");
  const starSet=typeof starredCodes==="function"?starredCodes():new Set();
  $("pub-list").innerHTML=rows.map(r=>{
    const cc=r.credit_code;
    const evt=SOURCE_NOTES[cc];
    const basis=areaBasis(r);
    const six=(typeof PUBLIC_SIXDIM!=="undefined"&&PUBLIC_SIXDIM[cc])||null;
    const isStarred=starSet.has(cc);
    const fmtVal=(v,unit="")=>v==null?"暂未披露":`${v}${unit}`;
    const sixCard=six?`<div style="margin:8px 0;padding:8px 10px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:6px;font-size:12px"><b>六维实证档案 · ${escapeText(six.report_period)}</b>（<a href="${escapeText(six.source_url)}" target="_blank" rel="noopener noreferrer">查看来源 ↗</a>）<br>① 资质认定：${escapeText(six.qual_detail)}<br>② 基础登记：成立 ${escapeText(six.founded_date||"待补充")} · ${escapeText(six.listing_status)}（${escapeText(six.stock_code)}）<br>③ 创新要素：高企 ${escapeText(six.high_tech_status)} · 发明专利 ${escapeText(fmtVal(six.invention_patents," 项"))} · 研发投入 ${escapeText(fmtVal(six.rd_expense_wan," 万元"))} · ${escapeText(six.rd_institution||"暂未披露")}<br>④ 经营成长：年报营收 ${escapeText(fmtVal(six.revenue_yi," 亿元"))} · ${escapeText(six.financing_round||"暂未披露")}<br>⑤ 人才要素：研发人数 ${escapeText(fmtVal(six.rd_headcount," 人"))} · 研发占比 ${escapeText(fmtVal(six.rd_ratio_pct,"%"))} · ${escapeText(six.talent_note||"暂未披露")}<br>⑥ 产业链定位：${escapeText(six.chain_role_note)}<br><small style="color:#64748b">定位依据：${escapeText(six.source_locator)}</small></div>`:"";
    const extraNote=evt ? `<p>补充动态：${escapeText(evt.detail)} <a href="${escapeText(evt.url)}" target="_blank" rel="noopener noreferrer">${escapeText(evt.title)} ↗</a></p>` : "";
    const editControls=canEditPub
      ? `<label>研究环节 <select id="seg-${cc}">${DB.taxonomy.map(t=>`<option value="${t.segment_code}" ${t.segment_code===r.segment_code?"selected":""}>${t.segment_name}</option>`).join("")}</select></label>
         <label>研究标签 <input type="text" id="tag-${cc}" value="${escapeText(r.tags)}"></label>
         <button class="btn btn-primary" onclick="savePub('${cc}')">保存研究标注</button>`
      : `<span style="font-size:12px;color:#64748b">👁️ 当前为只读视图（切换为研究员及以上身份可修订标注）</span>`;
    return `<details class="panel"><summary><b>${escapeText(r.enterprise_name)}</b><span>${escapeText(r.district)}（${escapeText(basis)}）　·　${escapeText(r.product)}</span><span>${r.qualifications.map(q=>`<span class="tag-chip">${q}</span>`).join("")}${six?'<span class="tag-chip" style="background:#dbeafe;color:#1e3a8a">六维实证</span>':""}</span><span>${escapeText(r.proof_kind)} · ${escapeText(r.tags)}　查看详情 ＋</span></summary>
    <p>${cc}　·　${escapeText(r.identity_basis)}　·　${escapeText(basis)}　·　${escapeText(r.period)}　·　${escapeText(r.note)}</p>
    ${sixCard}
    ${extraNote}
    ${r.proof_locator!==r.note?`<p>${escapeText(r.proof_kind)}　·　${escapeText(r.proof_locator)}</p>`:""}
    <p>${[["source","身份依据"],["registration","登记信息"],["extra","补充依据"],["proof_url","AI 关联依据"]]
    .filter(([k])=>k!=="proof_url"||![r.source,r.registration,r.extra].includes(r[k])).map(([k,t])=>r[k]?`<a href="${escapeText(r[k])}" target="_blank" rel="noopener noreferrer">${t} ↗</a>`:"").join("")}</p>
    <div class="ctrl-bar">${editControls}
    <button class="btn btn-outline" onclick="openProfile360('${cc}')">360° 全景画像</button>
    <button class="btn btn-outline${isStarred?" star-active":""}" data-star-cc="${cc}" data-star-mode="list" onclick="starPub('${cc}')">${isStarred?"★ 已关注":"⭐ 关注反馈"}</button></div></details>`;
  }).join("")||"<div class='panel'>没有符合条件的企业，请清空条件。</div>";
}
function filterPub(k,v){const box=$("pub-"+k);box.value=box.value===v?"":v;renderPublic()}
function download(blob,name){
  const a=document.createElement("a"),url=URL.createObjectURL(blob);
  a.href=url;a.download=name;a.hidden=true;
  document.body.appendChild(a);
  try{a.click()}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),3000)}
}
function csvField(v){let s=String(v??"");if(/^\s*[=+\-@]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
function publicCSV(){
  const sixMap=typeof PUBLIC_SIXDIM!=="undefined"?PUBLIC_SIXDIM:{};
  const rows=[["信用代码","企业","区域","研究环节","产品","披露身份","证据时点","标签","身份依据","登记信息","补充依据","定位说明","身份来源","AI 关联依据","关联链接","关联定位","区划口径","上市代码","年报营收(亿)","发明专利","研发投入(万)","研发占比(%)","高企状态"],...pubRows().map(r=>{const sx=sixMap[r.credit_code]||{};return [r.credit_code,r.enterprise_name,r.district,SEGMENT_KEYWORDS[r.segment_code].name,r.product,r.qualifications.join("；"),r.period,r.tags,r.source,r.registration,r.extra,r.note,r.identity_basis,r.proof_kind,r.proof_url,r.proof_locator,areaBasis(r),sx.stock_code??"",sx.revenue_yi??"",sx.invention_patents??"",sx.rd_expense_wan??"",sx.rd_ratio_pct??"",sx.high_tech_status??""]})];
  download(new Blob(["\uFEFF"+rows.map(r=>r.map(csvField).join(",")).join("\r\n")],{type:"text/csv"}),"公开披露样本.csv")
}
function reversePageRank(V,rev,count){
  const n=V.length;
  let p=Object.fromEntries(V.map(k=>[k,count?1/n:0]));
  if(!count)return p;
  const sums=Object.fromEntries(V.map(k=>[k,rev[k].reduce((s,e)=>s+e.dependency_weight,0)]));
  for(let i=0;i<100;i++){
    const mass=V.reduce((s,k)=>s+(sums[k]?0:p[k]),0);
    const q=Object.fromEntries(V.map(k=>[k,(.15+.85*mass)/n]));
    for(const k of V) for(const e of rev[k])q[e.upstream_credit_code]+=.85*p[k]*e.dependency_weight/sums[k];
    const err=V.reduce((s,k)=>s+Math.abs(q[k]-p[k]),0);p=q;
    if(err<n*1e-6)return p;
  }
  throw Error("反向 PageRank 未收敛");
}
function entropyWeights(rows){
  const weights=["S","H","I","C","T"].map(k=>{
    const sum=rows.reduce((s,r)=>s+r[k]+1e-6,0);
    return Math.max(1e-4,1+rows.reduce((s,r)=>{let p=(r[k]+1e-6)/sum;return s+p*Math.log(p)},0)/Math.log(Math.max(2,rows.length)));
  });
  const total=weights.reduce((a,b)=>a+b,0);return weights.map(x=>x/total);
}
function removeCross(cc,seg){DB.chainMappings=DB.chainMappings.filter(m=>!(m.credit_code===cc&&m.segment_code===seg&&m.role_type!=="主环节"))}
function mergeTags(...values){
  return [...new Set(values.flatMap(v=>String(v??"").split(/[;；]/)).map(v=>v.trim()).filter(Boolean))].join(";");
}
function executeBatchUpsert(records){
  const old=DB;DB=structuredClone(old);
  let ins=0,upd=0,low=0,rejected=[],links=[],skipped=[];
  const frequencies=new Map();
  for(const row of records){
    const code=String(row.credit_code??"").trim().toUpperCase();
    frequencies.set(code,1+(frequencies.get(code)||0));
  }
  const duplicates=[];
  for(const raw of records){
    const r=Object.fromEntries(Object.entries(raw).filter(([k,v])=>v!=null&&String(v).trim()!==""));
    const cc=String(r.credit_code||"").trim().toUpperCase();
    if(frequencies.get(cc)>1){duplicates.push(cc);rejected.push(cc);continue}
    const ex=DB.enterprises.find(x=>x.credit_code===cc);
    const m=DB.metrics.find(x=>x.credit_code===cc);
    const name=r.enterprise_name||r.short_name||ex?.enterprise_name;
    const sn=r.short_name||ex?.short_name||name,tier=r.highest_tier||ex?.highest_tier,district=r.district||ex?.district;
    const num=k=>r[k]!=null?Number(r[k]):(m?.[k]??null);
    const ints=["invention_patents","standards_count","software_copyrights","trademarks_count","gov_bid_count","tech_awards_count"];
    const rd=num("rd_personnel_ratio_pct"),date=r.founded_date||ex?.founded_date||"未知";
    if(!verifyGB32100(cc).ok||!name||!district||!/^([一-龥]{2,10}区)$/.test(district)||!["是","否","未知"].includes(r.has_municipal_rd_center||"未知")||!(Number(r.reg_capital_wan||0)>=0&&Number(r.reg_capital_wan||0)<=1e12)||!TIER_ORDER.includes(tier)||!Object.values(r).every(safeField)||
       (ex&&(ex.enterprise_name!==name||ex.short_name!==sn))||!(rd>=0&&rd<=100)||
       (date!=="未知"&&(!/^\d{4}-\d\d-\d\d$/.test(date)||isNaN(Date.parse(date))||new Date(date).toISOString().slice(0,10)!==date))||
       ints.some(k=>num(k)!=null&&(!Number.isInteger(num(k))||num(k)<0||num(k)>1e9))){rejected.push(cc);continue}
    const scope=r.business_scope||ex?.business_scope||"",prod=r.core_product||scope||"待补充",batch=r.qualification_batch||"导入分类";
    const ent={credit_code:cc,enterprise_name:name,short_name:sn,district,highest_tier:tier,is_sme:NON_SME_TIERS.has(tier)?"否":"是",custom_tags:mergeTags(ex?.custom_tags,r.custom_tags),founded_date:date,founded_year:parseInt(date)||0,industrial_park:r.industrial_park||ex?.industrial_park||"未知",capital_stage:r.capital_stage||ex?.capital_stage||"未知",reg_capital_wan:r.reg_capital_wan??ex?.reg_capital_wan??null,stock_code:r.stock_code||ex?.stock_code||"未上市",business_scope:scope,disclosure_level:ex?.disclosure_level??"导入待核"};
    const met={credit_code:cc,short_name:sn,highest_tier:tier,rd_personnel_ratio_pct:rd,has_municipal_rd_center:r.has_municipal_rd_center||m?.has_municipal_rd_center||"未知",...Object.fromEntries(ints.map(k=>[k,num(k)])),revenue_2025_yi:ent.stock_code.includes("未上市")?null:(m?.revenue_2025_yi??null),revenue_band:m?.revenue_band??"未核实",growth_signal:m?.growth_signal??"未知",core_team_tag:r.core_team_tag||m?.core_team_tag||"未知",is_high_tech:r.is_high_tech||m?.is_high_tech||"未知",has_talent_workstation:r.has_talent_workstation||m?.has_talent_workstation||"未知"};
    if((!ex||ex.highest_tier!==tier||r.qualification_batch)&&!DB.qualifications.some(q=>q.credit_code===cc&&q.qualification_type===tier&&q.batch_name===batch))
      DB.qualifications.push({qual_id:"Q"+crypto.randomUUID(),credit_code:cc,short_name:sn,qualification_type:tier,batch_name:batch,valid_from:"待核",status:"模拟"});
    if(ex){
      Object.assign(ex,ent);Object.assign(m,met);upd++;
      if(r.core_product){
        const main=DB.chainMappings.find(x=>x.credit_code===cc&&x.role_type==="主环节");
        const product=String(prod).trim();
        if(!main){DB=old;showToast("缺少主环节，已撤销导入",true);return}
        if(product!==String(main.core_product??"").trim()){
          pushAudit("PRODUCT_CHANGE",cc,"主产品变更："+main.core_product+" → "+product,false);
          Object.assign(main,{core_product:product,llm_confidence:Math.min(Number(main.llm_confidence)||0,.84),
            review_status:"待人工专家复核",evidence_snippet:"主产品变更，暂沿用原环节。新产品："+Array.from(product).slice(0,160).join("")});
          low++;
        }
      }
    }
    else{
      DB.enterprises.push(ent);DB.metrics.push(met);ins++;
      const t=smartTag(prod,scope);if(t.conf<.85)low++;
      for(const code of [t.pCode,t.sCode].filter(Boolean)){
        const z=SEGMENT_KEYWORDS[code];
        DB.chainMappings.push({map_id:"M"+crypto.randomUUID(),credit_code:cc,short_name:sn,segment_code:code,chain_layer:z.layer,segment_name:z.name,role_type:code===t.pCode?"主环节":"协同跨界环节",core_product:prod,benchmark_tag:batch,llm_confidence:t.conf,evidence_snippet:t.ev,review_status:t.st});
      }
    }
    links.push([ent,r]);
  }
  for(const [e,r] of links)for(const side of ["upstream","downstream"]){
    const partner=r[side+"_partner_short_name"];if(!partner)continue;
    const matches=DB.enterprises.filter(x=>x.short_name===partner);
    if(matches.length!==1||matches[0].credit_code===e.credit_code){
      const reason=!matches.length?"伙伴缺失":matches.length>1?"简称歧义":"自环";
      skipped.push([e.credit_code,[reason,side,partner].join(" ")]);
      continue;
    }
    const [a,b]=side==="upstream"?[matches[0],e]:[e,matches[0]];
    const edge=DB.supplyEdges.find(z=>z.upstream_credit_code===a.credit_code&&z.downstream_credit_code===b.credit_code);
    const fields={relation_type:r.relation_note||"模拟关联",dependency_weight:.84,evidence_source:"导入待核"};
    if(edge){
      if(Object.keys(fields).some(k=>fields[k]!==edge[k]))
        skipped.push([e.credit_code,"保留已有关系 "+a.credit_code+" 到 "+b.credit_code+"，导入建议 "+fields.relation_type]);
      continue;
    }
    DB.supplyEdges.push({edge_id:"E"+crypto.randomUUID(),upstream_credit_code:a.credit_code,upstream_short_name:a.short_name,downstream_credit_code:b.credit_code,downstream_short_name:b.short_name,...fields});
  }
  if(!validState(DB)){DB=old;showToast("验证失败，整批已撤销",true);return}
  for(const [cc,detail] of skipped)pushAudit("EDGE_SKIPPED",cc,detail,false);
  let msg=`跳过关系 ${skipped.length} 条，新增 ${ins} 家，更新 ${upd} 家，待复核 ${low} 家，拦截 ${rejected.length} 条。当前共 ${DB.enterprises.length} 家。`;
  if(duplicates.length)msg+=" 批内重复代码已拦截 "+duplicates.length+" 条，请分批导入。";
  pushAudit("BATCH_UPSERT","BATCH",msg);refreshAllViews();showToast(msg,!!(rejected.length||skipped.length));
  return {ins,upd,low,rejected,skippedEdges:skipped.length};
}
function renderActive(){
  if(current==="tab-macro"){renderThreeDistributions();renderSankey();if(typeof renderBeijingGISMap==="function")renderBeijingGISMap();if(typeof renderCrossMatrixExtra==="function")renderCrossMatrixExtra();else renderLQAndHHI();if(typeof renderTimeTrendsAndParks==="function")renderTimeTrendsAndParks()}
  if(current==="tab-pk"){initPKSelectors();renderPKArena();if(typeof renderFourLeaderboards==="function"&&pkSubView==="boards")renderFourLeaderboards()}
  if(current==="tab-weak"){renderWeakLinks();if(typeof renderWeakActionList==="function")renderWeakActionList()}
  if(current==="tab-sandbox"){renderSandbox();if(typeof renderPolicyMatchView==="function"&&sandboxSubView==="match")renderPolicyMatchView()}
  if(current==="tab-graph"){initGraphSelectors();renderSupplyGraph();if(typeof renderChainThreeLayerTree==="function"&&graphSubView==="tree")renderChainThreeLayerTree();if(typeof renderLinkPredictions==="function"&&graphSubView==="pred")renderLinkPredictions()}
  if(current==="tab-dir"){renderDirectory();renderReviewAndAudit()}
}
function refreshAllViews(){
  populateFilters();renderKPIs();renderDelta();renderActive();
}
window.addEventListener("DOMContentLoaded",()=>{
  restore();
  const savedRole=localStorage.getItem(storageKey+"-role");
  const savedUser=localStorage.getItem(storageKey+"-user");
  if(savedRole&&$("collab-role"))$("collab-role").value=savedRole;
  if(savedUser&&$("collab-user"))$("collab-user").value=savedUser;
  $("pub-d").innerHTML=options([["","全部区域"],...[...new Set(DB.publicRows.map(r=>r.district))].map(x=>[x,x])]);
  $("pub-s").innerHTML=options([["","全部环节"],...DB.taxonomy.map(x=>[x.segment_code,x.segment_name])]);
  $("pub-q").innerHTML=options([["","全部身份"],...TIER_ORDER.slice(0,4).map(x=>[x,x])]);
  applyRoleUI(false);
  renderPublic();
});

function renderDelta(){
  const prior=new Map(RAW_DATA.enterprises.map(x=>[x.credit_code,x]));
  const pm=new Map(RAW_DATA.metrics.map(x=>[x.credit_code,x]));
  const pc=new Map(RAW_DATA.chainMappings.filter(x=>x.role_type==="主环节").map(x=>[x.credit_code,x]));
  const now=new Map(getScopedMaster().map(r=>[r.credit_code,r]));
  const within=(r)=>r&&(!pureSmeOnly||r.is_sme==="是")&&(!$("g-dist").value||r.district===$("g-dist").value)&&(!$("g-layer").value||pc.get(r.credit_code).chain_layer===$("g-layer").value);
  let count=0,rows=[];
  for(const id of new Set([...prior.keys(),...now.keys()])){
    const old=prior.get(id),cur=now.get(id);
    const before=within(old);
    if(before)count++;
    if(!before&&!cur)continue;
    let diffs=[];
    if(!cur)diffs.push("移出筛选");
    else if(!before)diffs.push(old?"移入筛选":"新增企业");
    else for(const [k,label,v] of [["district","区域",old.district],["core_product","主产品",pc.get(id).core_product],["review_status","复核状态",pc.get(id).review_status],["highest_tier","类型",old.highest_tier],["segment_code","环节",pc.get(id).segment_code],["invention_patents","专利",pm.get(id).invention_patents],["rd_personnel_ratio_pct","研发占比",pm.get(id).rd_personnel_ratio_pct],["custom_tags","标签",old.custom_tags]]){
      if(cur[k]!==v)diffs.push(label+" "+v+" → "+cur[k]);
    }
    if(diffs.length)rows.push("<tr><td>"+escapeText((cur||old).short_name)+"</td><td>"+id+"</td><td>"+escapeText(diffs.join(" ｜ "))+"</td></tr>");
  }
  $("delta-title").textContent="与初始快照对照　"+count+" → "+now.size+" 家　·　"+rows.length+" 家变动　｜　展开查看名单";
  $("delta").innerHTML=rows.length?'<table class="data-tbl"><thead><tr><th>企业</th><th>代码</th><th>变化</th></tr></thead><tbody>'+rows.join("")+'</tbody></table>':"当前筛选范围的成员、区域、类型、环节、主产品、复核状态、专利、研发占比及标签均无变化。";
}

let directoryPage=0;
const pendingAI="未核 AI 关联";
function hasProfile(status){return status!==pendingAI&&status!=="同码异名待核"}
function areaGroup(x){return x==="经济技术开发区"?"经开区":x.endsWith("区")?x:x+"区"}
const ROSTER_INDUSTRY_RULES=[
  ["生物医药与医疗器械",/(医药|生物|医疗|医学|制药|基因|细胞|诊断|药业|康复|健康科技|器械|口腔|眼科|抗癌|疫苗|医工|生命科学|药研)/],
  ["建筑工程与市政基建",/(建筑|建设|工程|市政|园林|景观|水利|勘察|测绘|岩土|路桥|装饰|幕墙|钢构|规划设计|建筑设计|监理|建材|管网|供热|给排水|消防工程|土木)/],
  ["新能源与节能环保",/(环保|环境|生态|节能|新能源|光伏|风电|储能|氢能|碳|水务|水处理|固废|大气|土壤|热力|电力|能源|电池|锂电|充电桩|燃气|清洁能源)/],
  ["新材料与化工",/(新材料|材料|化工|化学|石化|高分子|纳米|陶瓷|合金|膜材料|涂料|胶粘|树脂|金属|稀土|复合材料|石墨烯|特种纤维)/],
  ["装备制造与仪器仪表",/(装备|机械|仪器|仪表|机电|机床|阀门|泵业|锅炉|电梯|电机|压缩机|传感器|检测设备|测控|精密制造|激光|自动化|工控|数控|制冷|液压|轴承|模具|重工|制造)/],
  ["汽车交通与航空航天",/(汽车|车辆|交通|轨道|铁路|地铁|航空|航天|飞行|无人机|卫星|导航|遥感|船舶|海工|物流|运输|交控|车联网|制动|动力总成)/],
  ["集成电路与电子通信",/(半导体|集成电路|芯片|微电子|光电子|光通信|通信|通讯|射频|天线|微波|雷达|电子|电路|声学|光学|显示|液晶|光纤|传感)/],
  ["文化传媒与设计服务",/(文化|传媒|影视|动漫|游戏|广告|设计|创意|演艺|会展|体育|旅游|文旅|音乐|美术|数字媒体|展览|品牌策划)/],
  ["农业食品与消费品",/(农业|农科|种业|畜牧|食品|饮料|餐饮|茶业|酒业|乳业|粮油|纺织|服装|服饰|鞋业|家居|家具|日化|美妆|化妆品|珠宝|宠物|母婴)/],
  ["金融与专业服务",/(金融|支付|征信|保险|财税|会计|审计|法律|咨询|知识产权|专利代理|人力资源|招投标|认证|检验检测|检测技术)/],
  ["教育科研与出版",/(教育|培训|出版|图书|期刊|研究院|研究所|科学研究院|实验室|高校|学堂|教研)/],
  ["软件与信息技术服务",/(软件|信息技术|信息科技|信息系统|大数据|数据科技|数据服务|云计算|云科技|网络科技|网络技术|网络安全|信息安全|密码|互联网|物联网|区块链|数科|数字科技|数字技术|系统集成|智能科技|智能技术|人工智能|机器人|计算机|网安|智联|智算|信息)/],
  ["通用科技（待核工商行业）",/(科技|技术|实业|股份)/]
];
const ROSTER_IND_STYLE={
  "人工智能（已核入库）":"background:#dbeafe;color:#1e3a8a",
  "生物医药与医疗器械":"background:#ccfbf1;color:#115e59",
  "建筑工程与市政基建":"background:#fef3c7;color:#92400e",
  "新能源与节能环保":"background:#dcfce7;color:#166534",
  "新材料与化工":"background:#fae8ff;color:#86198f",
  "装备制造与仪器仪表":"background:#e0e7ff;color:#3730a3",
  "汽车交通与航空航天":"background:#e0f2fe;color:#075985",
  "集成电路与电子通信":"background:#ede9fe;color:#5b21b6",
  "文化传媒与设计服务":"background:#fce7f3;color:#9d174d",
  "农业食品与消费品":"background:#ecfccb;color:#3f6212",
  "金融与专业服务":"background:#ffedd5;color:#9a3412",
  "教育科研与出版":"background:#f3e8ff;color:#6b21a8",
  "软件与信息技术服务":"background:#e0f2fe;color:#0369a1",
  "通用科技（待核工商行业）":"background:#f1f5f9;color:#475569",
  "其他（待核工商行业）":"background:#f1f5f9;color:#475569",
  "拟纳入 AI 核查":"background:#fef9c3;color:#854d0e"
};
const ROSTER_IND_LIST=[
  "人工智能（已核入库）",
  ...ROSTER_INDUSTRY_RULES.map(x=>x[0]),
  "其他（待核工商行业）",
  "拟纳入 AI 核查"
];
function inferRosterIndustry(name){
  const s=String(name||"");
  for(const [label,re] of ROSTER_INDUSTRY_RULES)if(re.test(s))return label;
  return "其他（待核工商行业）";
}
function loadRosterIndMap(){
  try{return JSON.parse(localStorage.getItem(storageKey+"-ind")||"{}")}catch{return {}}
}
function setRosterInd(cc,val){
  if(!requireRole("researcher","修正名录行业分类"))return;
  const m=loadRosterIndMap();
  if(!val)delete m[cc];else m[cc]=val;
  try{localStorage.setItem(storageKey+"-ind",JSON.stringify(m))}catch{}
  renderRoster(directoryPage);
  if(typeof showToast==="function")showToast(val?`✅ 已将行业归类修正为「${val}」`:"已恢复名称初筛行业");
}
function rosterIndustryOf(name,cc,proof,indMap){
  if(hasProfile(proof))return "人工智能（已核入库）";
  return (indMap&&indMap[cc])||inferRosterIndustry(name);
}
function showRoster(){
  $("filings").hidden=true;$("mode-f").classList.remove("active");
  $("roster").hidden=false;$("public").hidden=$("demo").hidden=true;
  for(const key of ["p","d","r"])$("mode-"+key).classList.toggle("active",key==="r");
  if(!$("directory-sources").innerHTML){
    $("dir-b").innerHTML=options([["","全部批次"],...ROSTER.batches.map((b,i)=>[i+1,b.title+" · "+b.area])]);
    $("directory-sources").innerHTML=ROSTER.batches.map((b,i)=>
      `<a href="${escapeText(b.url)}" target="_blank" rel="noopener noreferrer">${b.title} · ${b.day} · ${b.count} 条 ↗</a>`).join("");
    for(const [name,index,hint] of [["area",4,"全部区域"],["proof",5,"全部档案依据"]]){
      const unique=[...new Set(ROSTER.rows.map(r=>index===4?areaGroup(r[index]):r[index]))].sort((a,b)=>a.localeCompare(b,"zh-CN"));
      $("dir-"+name).innerHTML=options([["",hint],...unique.map(v=>[v,v])]);
    }
    if($("dir-ind")){
      $("dir-ind").innerHTML=options([["","全部具体行业"],...ROSTER_IND_LIST.map(v=>[v,v])]);
    }
  }
  renderRoster(directoryPage);
}
function resetRoster(){
  for(const key of ["kw","b","area","proof","ind"])if($("dir-"+key))$("dir-"+key).value="";
  renderRoster();
}
function directoryMatches(){
  const [kw,b,area,proof,ind]=["kw","b","area","proof","ind"].map(k=>($("dir-"+k)?.value||"").trim());
  const term=kw.toLowerCase();
  const indMap=ind?loadRosterIndMap():null;
  return ROSTER.rows.filter(([batch,,name,cc,d,kind])=>
    (!b||String(batch)===b)&&(!area||area===areaGroup(d))&&(!proof||proof===kind)&&
    (!ind||rosterIndustryOf(name,cc,kind,indMap)===ind)&&
    (!term||(name+" "+cc).toLowerCase().includes(term)));
}
function directoryProfile(cc){
  if(!DB.publicRows.some(r=>r.credit_code===cc))return;
  for(const key of ["d","q","s","kind","origin"])$("pub-"+key).value="";
  $("pub-kw").value=cc;useMode(true);
  const entry=$("pub-list").querySelector?.("details");
  if(entry){entry.open=true;entry.scrollIntoView({block:"center"})}
}
function renderRoster(page=0){
  const rows=directoryMatches(), size=40, pages=Math.ceil(rows.length/size), indMap=loadRosterIndMap();
  directoryPage=Math.max(0,Math.min(page,pages-1));
  const pubMap=new Map(DB.publicRows.map(r=>[r.credit_code,SEGMENT_KEYWORDS[r.segment_code]?.name||"人工智能"]));
  const editedCnt=Object.keys(indMap).length;
  const editNote=editedCnt?`　·　人工修正行业 ${editedCnt} 家`:"";
  $("dir-count").textContent=`匹配 ${new Set(rows.map(r=>r[3])).size.toLocaleString("zh-CN")} 家　·　${rows.length.toLocaleString("zh-CN")} 条认定记录　·　已核 AI 公开档案 ${new Set(rows.filter(r=>hasProfile(r[5])).map(r=>r[3])).size} 家${editNote}`;
  $("dir-page").textContent=pages?`第 ${directoryPage+1} / ${pages} 页`:"没有符合条件的企业";
  $("dir-prev").disabled=directoryPage===0;
  $("dir-next").disabled=directoryPage+1>=pages;
  $("directory-download").disabled=!rows.length;
  $("dir-wrap").scrollTop=0;
  const canEditRoster=canRole("researcher");
  const editOpts=ROSTER_IND_LIST.filter(x=>x!=="人工智能（已核入库）");
  $("dir-rows").innerHTML=rows.slice(directoryPage*size,(directoryPage+1)*size).map(([b,n,name,cc,d,proof])=>{
    let cell="";
    if(hasProfile(proof)){
      const seg=pubMap.get(cc)||"人工智能";
      cell=`<span class="tag-chip" style="${ROSTER_IND_STYLE["人工智能（已核入库）"]}">人工智能 · ${escapeText(seg)}</span> <button class="btn btn-outline" style="padding:2px 7px;font-size:11.5px" onclick="directoryProfile('${cc}')">查看 AI 档案 →</button>`;
    }else{
      const manual=indMap[cc]||"";
      const ind=manual||inferRosterIndustry(name);
      const st=ROSTER_IND_STYLE[ind]||"background:#f1f5f9;color:#475569";
      const tagNote=manual?"已人工修正":"名称初筛";
      const prefix=proof==="同码异名待核"?`<span class="tag-chip" style="background:#fee2e2;color:#991b1b">同码异名待核</span> `:"";
      const sel=canEditRoster?`<select aria-label="修正行业" style="font-size:11px;padding:1px 4px;border:1px solid #cbd5e1;border-radius:4px;color:#475569;margin-left:4px" onchange="setRosterInd('${cc}',this.value)"><option value="">${manual?"恢复名称初筛":"修正行业…"}</option>${editOpts.map(v=>`<option value="${escapeText(v)}"${manual===v?" selected":""}>${escapeText(v)}</option>`).join("")}</select>`:"";
      cell=`${prefix}<span class="tag-chip" style="${st}">${escapeText(ind)}</span> <small style="color:#64748b;font-size:11px">${tagNote}</small>${sel}`;
    }
    return `<tr><td>${ROSTER.batches[b-1].title} / ${n}</td><td>${escapeText(name)}</td><td>${cc}</td><td>${ROSTER.batches[b-1].area}</td><td>${escapeText(d)}</td><td>${cell}</td></tr>`;
  }).join("");
}
function directoryCSV(){
  const rows=directoryMatches(), indMap=loadRosterIndMap();
  if(!rows.length)return;
  const fields=[["批次","序号","企业名称","信用代码","区域口径","公告区域","AI 关联依据","公告","具体行业(名称初筛/非工商登记)"],
     ...rows.map(([b,n,name,cc,d,proof])=>[ROSTER.batches[b-1].title,n,name,cc,ROSTER.batches[b-1].area,d,proof,ROSTER.batches[b-1].url,rosterIndustryOf(name,cc,proof,indMap)])];
  download(new Blob(["\uFEFF"+fields.map(r=>r.map(csvField).join(",")).join("\r\n")],{type:"text/csv"}),"认定名录.csv");
}
const GB4754_JS_MAP={"I65":"软件与信息技术服务","I64":"软件与信息技术服务","C39":"集成电路与电子通信","C40":"装备制造与仪器仪表","C35":"装备制造与仪器仪表","C34":"装备制造与仪器仪表","C36":"汽车交通与航空航天","C37":"汽车交通与航空航天","C27":"生物医药与医疗器械","C26":"新材料与化工","C30":"新材料与化工","E47":"建筑工程与市政基建","E48":"建筑工程与市政基建","E49":"建筑工程与市政基建","D44":"新能源与节能环保","N77":"新能源与节能环保","M73":"教育科研与出版","R87":"文化传媒与设计服务","L72":"金融与专业服务","J66":"金融与专业服务","A01":"农业食品与消费品","C14":"农业食品与消费品"};
function mapGovIndustryRow(row){
  const code=String(row.gb4754_code||row["国标行业代码"]||"").trim().toUpperCase();
  for(const [p,v] of Object.entries(GB4754_JS_MAP))if(code.startsWith(p))return v;
  const lbl=String(row.gb4754_industry||row["工商行业"]||row.industry||"").trim();
  if(lbl)return lbl;
  const sc=String(row.business_scope||row["经营范围"]||"").trim();
  return sc?inferRosterIndustry(sc):"";
}
function applyRosterIndustryCSVText(text){
  const parsed=typeof parseRFC4180CSV==="function"?parseRFC4180CSV(text):{valid:[],rejected:[]};
  const m=loadRosterIndMap();
  let updated=0, skipped=0;
  const lines=text.replace(/^\uFEFF/,"").trim().split(/\r?\n/);
  const rows=parsed.valid.length?parsed.valid:(()=>{
    if(lines.length<2)return [];
    const hdr=lines[0].split(",").map(s=>s.trim().replace(/^"|"$/g,""));
    return lines.slice(1).map(l=>{const cols=l.split(",").map(s=>s.trim().replace(/^"|"$/g,""));return Object.fromEntries(hdr.map((h,i)=>[h,cols[i]||""]))});
  })();
  for(const row of rows){
    const cc=String(row.credit_code||row["统一社会信用代码"]||"").trim().toUpperCase();
    if(!verifyGB32100(cc).ok){skipped++;continue;}
    const ind=mapGovIndustryRow(row);
    if(ind&&ind!=="其他（待核工商行业）"){m[cc]=ind;updated++;}else skipped++;
  }
  try{localStorage.setItem(storageKey+"-ind",JSON.stringify(m));}catch{}
  renderRoster(directoryPage);
  return {updated,skipped};
}
function handleRosterIndustryCSV(ev){
  if(!requireRole("researcher","导入行业补全 CSV"))return;
  const file=ev.target?.files?.[0];if(!file)return;
  const reader=new FileReader();
  reader.onload=()=>{
    const r=applyRosterIndustryCSVText(String(reader.result||""));
    if(typeof showToast==="function")showToast(`✅ 已导入工商/企查行业补全：成功精准归类 ${r.updated} 家，跳过 ${r.skipped} 条`);
    ev.target.value="";
  };
  reader.readAsText(file,"utf-8");
}
function downloadRosterIndTemplate(){
  const sample="credit_code,gb4754_code,gb4754_industry,business_scope\r\n91110108MA01RWUG4Y,I6510,软件与信息技术服务,基础大模型与人工智能软件研发\r\n";
  download(new Blob(["\uFEFF"+sample],{type:"text/csv"}),"市监企查_GB4754行业补全模板.csv");
}

// ==================== Live Crawl, Human Review & Multi-Client Real-Time Sync ====================
const DEFAULT_GH_SYNC_URL="https://bryanwwy.github.io/BeijingAI-Industry-Platform-V5/data/live_sync_feed.json";
const liveSyncState={lastVersion:0,autoTimer:null,sse:null,announcements:[],serverOrigin:""};
function isHttpHost(){return typeof location!=="undefined"&&/^https?:$/.test(location.protocol)}
function isStaticPagesHost(){return isHttpHost()&&/(\.github\.io|raw\.githubusercontent\.com)$/i.test(location.hostname)}
function defaultHostedFeedUrl(){
  if(!isHttpHost())return "";
  if(isStaticPagesHost()){
    try{return new URL("data/live_sync_feed.json",location.href).href}catch{return DEFAULT_GH_SYNC_URL}
  }
  return location.origin+"/api/v1/sync/feed";
}
function detectSyncBase(){
  const inp=$("sync-feed-url")?.value?.trim()||"";
  if(inp.includes("/api/v1/sync/feed"))return inp.replace(/\/api\/v1\/sync\/feed.*$/,"");
  if(isHttpHost()&&!isStaticPagesHost())return location.origin;
  return "";
}
function toggleLiveSyncPanel(force){
  const panel=$("live-sync-panel");if(!panel)return;
  const show=typeof force==="boolean"?force:panel.hidden;
  panel.hidden=!show;
  $("mode-sync")?.classList.toggle("active",show);
  if(show){
    const saved=localStorage.getItem(storageKey+"-sync-url")||"";
    if($("sync-feed-url")&&!$("sync-feed-url").value){
      $("sync-feed-url").value=saved||defaultHostedFeedUrl();
    }
    if(isHttpHost()&&!liveSyncState.lastVersion){
      pullLiveSyncFeed(false);
      if(!isStaticPagesHost())loadRemoteReviewQueue();
    }
  }
}
// ==================== 4-Role Live RBAC Engine & Real-Time Sync ====================
const ROLE_RANK={viewer:1,researcher:2,reviewer:3,admin:4};
const ROLE_META={
  viewer:{label:"领导只读",icon:"👁️",desc:"可浏览全部图表、360° 画像、对比分析、模拟推演及导出 Word/CSV 报告；所有数据编辑、关系维护、复核审批与审计流水已自动隐藏保护。"},
  researcher:{label:"研究员",icon:"🔬",desc:"已开放：企业研究标注、名录行业修正与 CSV 补全、360° 指标编辑、批量打标、上下游关系维护台及数据导入；不可执行专家审批或触发采集。"},
  reviewer:{label:"专家审核员",icon:"✅",desc:"已开放：研究员全部功能 + 跨界企业复核锁定、待审队列通过/驳回审批、以及完整数据变更审计流水查阅。"},
  admin:{label:"系统管理员",icon:"🛡️",desc:"已开放全部权限：含在线数据采集触发、审核发布、系统库重置、高级同步源配置及数据治理审计流水导出。"}
};
function getCurrentRole(){
  const v=$("collab-role")?.value;
  return ROLE_RANK[v]?v:"admin";
}
function canRole(minRole){
  return (ROLE_RANK[getCurrentRole()]||4)>=(ROLE_RANK[minRole]||1);
}
function currentRoleLabel(){
  const r=getCurrentRole(), u=($("collab-user")?.value||"").trim()||"规划所研究员";
  return `${ROLE_META[r].label} · ${u}`;
}
function requireRole(minRole,actionName){
  if(canRole(minRole))return true;
  const need=ROLE_META[minRole]?.label||minRole;
  if(typeof showToast==="function")showToast(`🔒 「${actionName||"该操作"}」需要【${need}】及以上身份，请在右上角切换协作身份`,true);
  return false;
}
function applyRoleUI(notify=false){
  const role=getCurrentRole(), meta=ROLE_META[role];
  const user=($("collab-user")?.value||"").trim()||"规划所研究员";
  try{localStorage.setItem(storageKey+"-role",role);localStorage.setItem(storageKey+"-user",user);}catch{}
  if($("hdr-role-btn"))$("hdr-role-btn").textContent=`${meta.icon} 身份：${meta.label} ▾`;
  if($("role-perm-summary"))$("role-perm-summary").innerHTML=`<b>${meta.icon} 当前生效权限【${meta.label} · ${escapeText(user)}】：</b>${meta.desc}`;
  if(typeof document!=="undefined"&&document.querySelectorAll){
    document.querySelectorAll("[data-role-min]").forEach(el=>{
      const req=el.getAttribute?.("data-role-min");
      const allowed=canRole(req);
      if(el.style)el.style.display=allowed?"":"none";
    });
  }
  const lockMsg=$("sync-role-lock-msg"), adminCtrl=$("sync-admin-controls");
  if(lockMsg&&adminCtrl){
    if(!canRole("reviewer")){
      lockMsg.style.display="block";
      lockMsg.textContent=`🔒 当前身份为【${meta.label}】，在线采集与审核发布功能仅对「专家审核员」及「系统管理员」开放。`;
      adminCtrl.style.display="none";
    }else{
      lockMsg.style.display="none";
      adminCtrl.style.display="block";
    }
  }
  if($("public")&&!$("public").hidden)renderPublic();
  if($("roster")&&!$("roster").hidden)renderRoster(directoryPage);
  if(typeof p360CurrentCode!=="undefined"&&p360CurrentCode&&$("profile-360-panel")&&!$("profile-360-panel").hidden){
    openProfile360(p360CurrentCode,p360ActiveTab);
  }
  if(typeof renderReviewAndAudit==="function")renderReviewAndAudit();
  if($("demo")&&!$("demo").hidden){
    if(typeof renderSupplyGraph==="function"&&current==="tab-graph")renderSupplyGraph();
  }
  if(notify&&typeof showToast==="function"){
    showToast(`${meta.icon} 已切换为【${meta.label}】视图，全站功能按钮与治理权限已实时更新`);
  }
}

function renderSyncAnnouncements(){
  const box=$("sync-ann-box");if(!box)return;
  const list=liveSyncState.announcements;
  if(!list.length){box.innerHTML="";return;}
  box.innerHTML=`<div style="font-weight:700;color:#0f2942;margin-bottom:4px">📢 最新已审核公开动态（${list.length} 条）</div>`
    +list.slice(0,8).map(a=>`<div style="padding:4px 6px;border-bottom:1px solid #e2e8f0"><span class="tag-chip" style="background:#dbeafe;color:#1e3a8a">${escapeText(a.category||"公告")}</span> <b>${escapeText(a.published_date||"")}</b> ${escapeText(a.title||"")} ${a.source_url?`<a href="${escapeText(a.source_url)}" target="_blank" rel="noopener noreferrer">原文 ↗</a>`:""}</div>`).join("");
}
function collabHeaders(){
  const h={
    "Content-Type":"application/json",
    "X-Role":$("collab-role")?.value||"admin",
    "X-User":encodeURIComponent($("collab-user")?.value?.trim()||"规划所研究员")
  };
  if(typeof prodAuth!=="undefined"&&prodAuth.token)h["Authorization"]="Bearer "+prodAuth.token;
  return h;
}
async function pushSharedAnnotation(cc,payload){
  const base=detectSyncBase();
  if(!base||typeof fetch!=="function")return;
  try{
    await fetch(base+"/api/v1/annotations",{method:"POST",headers:collabHeaders(),body:JSON.stringify({credit_code:cc,...payload})});
  }catch{}
}
function applyLiveSyncFeed(feed){
  if(!feed||typeof feed!=="object")return {applied:false,version:liveSyncState.lastVersion};
  const ver=Number(feed.feed_version||0);
  const anns=Array.isArray(feed.approved_announcements)?feed.approved_announcements:[];
  const ents=Array.isArray(feed.approved_enterprises)?feed.approved_enterprises:[];
  liveSyncState.announcements=anns;
  renderSyncAnnouncements();
  if(feed.industry_overrides&&typeof feed.industry_overrides==="object"&&Object.keys(feed.industry_overrides).length){
    const cur=loadRosterIndMap();
    Object.assign(cur,feed.industry_overrides);
    try{localStorage.setItem(storageKey+"-ind",JSON.stringify(cur));}catch{}
  }
  if(feed.shared_annotations&&typeof feed.shared_annotations==="object"){
    let touched=false;
    for(const [cc,ann] of Object.entries(feed.shared_annotations)){
      const r=DB.publicRows.find(x=>x.credit_code===cc);
      if(!r)continue;
      if(typeof ann.tags==="string"&&ann.tags!==r.tags){r.tags=ann.tags;touched=true;}
      if(ann.segment_code&&Object.hasOwn(SEGMENT_KEYWORDS,ann.segment_code)&&ann.segment_code!==r.segment_code){r.segment_code=ann.segment_code;touched=true;}
    }
    if(touched&&!$("public").hidden)renderPublic();
  }
  let upsertRes=null;
  if(ver>liveSyncState.lastVersion&&ents.length){
    upsertRes=executeBatchUpsert(ents);
  }
  const changed=ver>liveSyncState.lastVersion;
  if(changed)liveSyncState.lastVersion=ver;
  const badge=$("sync-badge");
  if(badge){badge.textContent=`🟢 已同步 v${ver}`;badge.style.background="#dcfce7";badge.style.color="#166534";}
  const msg=$("sync-status-msg");
  if(msg){
    msg.textContent=`已同步至版本 v${ver}（更新于 ${feed.updated_at||"刚刚"}）｜ 审核入库企业 ${ents.length} 家 · 审核公告 ${anns.length} 条${upsertRes?` ｜ 本次动态重算：新增 ${upsertRes.ins} / 更新 ${upsertRes.upd}`:""}`;
  }
  return {applied:changed,version:ver,enterprises:ents.length,announcements:anns.length,upsert:upsertRes};
}
async function pullLiveSyncFeed(verbose=false){
  if(typeof fetch!=="function")return;
  const url=($("sync-feed-url")?.value||"").trim()||defaultHostedFeedUrl();
  if(!url){if($("sync-status-msg"))$("sync-status-msg").textContent="当前为离线本地模式，如需在线同步请在高级配置中填入数据同步地址。";return;}
  try{localStorage.setItem(storageKey+"-sync-url",url);}catch{}
  try{
    const resp=await fetch(url+(url.includes("?")?"&":"?")+"_ts="+Date.now(),{cache:"no-store"});
    if(!resp.ok)throw Error("HTTP "+resp.status);
    const feed=await resp.json();
    const res=applyLiveSyncFeed(feed);
    if(verbose&&typeof showToast==="function")showToast(`✅ 已拉取最新公开动态：版本 v${res.version}（企业 ${res.enterprises} / 公告 ${res.announcements}）`);
  }catch(err){
    if($("sync-badge")){$("sync-badge").textContent="连接暂不可用";$("sync-badge").style.background="#fee2e2";$("sync-badge").style.color="#991b1b";}
    if($("sync-status-msg"))$("sync-status-msg").textContent="暂未连接到在线同步源（"+err.message+"），离线浏览与本地分析不受影响。";
  }
}
function toggleAutoSync(){
  const btn=$("sync-auto-btn");
  if(liveSyncState.autoTimer||liveSyncState.sse){
    if(liveSyncState.autoTimer){clearInterval(liveSyncState.autoTimer);liveSyncState.autoTimer=null;}
    if(liveSyncState.sse){liveSyncState.sse.close();liveSyncState.sse=null;}
    if(btn)btn.textContent="开启定时自动刷新";
    return;
  }
  pullLiveSyncFeed(false);
  const base=detectSyncBase();
  if(base&&typeof EventSource==="function"){
    try{
      const es=new EventSource(base+"/api/v1/sync/events");
      es.addEventListener("feed_updated",()=>{pullLiveSyncFeed(true);loadRemoteReviewQueue();});
      es.addEventListener("annotation_updated",()=>{pullLiveSyncFeed(false);});
      es.addEventListener("crawl_done",()=>{loadRemoteReviewQueue();});
      liveSyncState.sse=es;
    }catch{}
  }
  liveSyncState.autoTimer=setInterval(()=>pullLiveSyncFeed(false),15000);
  if(btn)btn.textContent="⏹ 停止自动刷新（运行中）";
}
async function triggerLiveCrawl(){
  if(!requireRole("admin","发起数据采集更新"))return;
  if(typeof fetch!=="function")return;
  const base=detectSyncBase();
  if(!base){
    // Online static GitHub Pages mode: immediately pull live feed & check latest cloud auto-crawl status!
    $("crawl-result-msg").textContent="⏳ 正在拉取最新云端采集结果并检查自动采集任务状态…";
    await pullLiveSyncFeed(false);
    try{
      const ghResp=await fetch("https://api.github.com/repos/bryanwwy/BeijingAI-Industry-Platform-V5/actions/runs?per_page=3",{cache:"no-store"});
      if(ghResp.ok){
        const gh=await ghResp.json();
        const runs=(gh.workflow_runs||[]).slice(0,3);
        const box=$("remote-review-box");
        if(runs.length&&box){
          box.innerHTML=`<div style="font-weight:700;color:#0f2942;margin-bottom:4px">☁️ 云端定时采集任务最近记录</div>`+runs.map(r=>`<div style="padding:5px 7px;border:1px solid #e2e8f0;border-radius:6px;margin-bottom:5px;background:#f8fafc">
            <b>${escapeText(r.name||"自动采集任务")}</b> · <span class="tag-chip" style="background:${r.conclusion==="success"?"#dcfce7":"#fef3c7"};color:${r.conclusion==="success"?"#166534":"#92400e"}">${escapeText(r.conclusion||r.status||"运行中")}</span>
            <span style="color:#64748b;margin-left:6px">${escapeText((r.updated_at||"").replace("T"," ").slice(0,16))}</span>
            ${r.html_url?`<a style="margin-left:6px" href="${escapeText(r.html_url)}" target="_blank" rel="noopener noreferrer">查看详情 ↗</a>`:""}
          </div>`).join("");
        }
        $("crawl-result-msg").textContent="✅ 已同步最新公开动态与云端定时任务状态。如需立即在云端重新抓取外部官网，点击右侧「云端定时采集面板 ↗」一键触发即可。";
        showToast?.("✅ 已刷新最新云端公开动态与定时采集状态");
        return;
      }
    }catch{}
    $("crawl-result-msg").textContent="✅ 已同步最新公开动态。点击右侧「云端定时采集面板 ↗」可在云端一键启动新一轮官网采集。";
    showToast?.("✅ 已同步最新公开动态");
    return;
  }
  $("crawl-result-msg").textContent="⏳ 正在采集最新公开动态，请稍候…";
  try{
    const url=($("crawl-custom-url")?.value||"").trim();
    const category=$("crawl-cat")?.value||"产业链";
    const resp=await fetch(base+"/api/v1/crawl/run",{method:"POST",headers:collabHeaders(),body:JSON.stringify({url:url||null,category})});
    const data=await resp.json();
    if(!resp.ok)throw Error(data.error||("HTTP "+resp.status));
    const run=data.run||{};
    $("crawl-result-msg").textContent=`✅ 采集完成（${run.ran_at||""}）：新增待审线索 ${run.total_added||0} 条。`;
    loadRemoteReviewQueue();
    showToast?.(`✅ 采集完成，新增待审线索 ${run.total_added||0} 条`);
  }catch(err){
    $("crawl-result-msg").textContent="采集请求失败："+err.message;
  }
}
async function loadRemoteReviewQueue(){
  if(typeof fetch!=="function")return;
  const base=detectSyncBase(), box=$("remote-review-box");
  if(!box)return;
  if(!base){
    box.innerHTML=`<div style="color:#475569;padding:6px;background:#f8fafc;border-radius:6px">当前连接在线公开动态源。云端定时采集发现的新线索会自动生成审核清单，点击上方「云端定时采集面板 ↗」即可查看或一键触发新一轮采集。</div>`;
    return;
  }
  try{
    const resp=await fetch(base+"/api/v1/review/queue?status=pending",{cache:"no-store"});
    if(!resp.ok)throw Error("HTTP "+resp.status);
    const data=await resp.json();
    const items=data.items||[];
    if(!items.length){box.innerHTML="<div style='color:#64748b'>当前暂无待审线索，点击上方「立即采集更新」检查最新动态。</div>";return;}
    const canApp=canRole("reviewer");
    box.innerHTML=items.map(it=>`<div style="padding:6px 8px;border:1px solid #e2e8f0;border-radius:6px;margin-bottom:6px;background:#f8fafc">
      <div><span class="tag-chip" style="background:#fef3c7;color:#92400e">${escapeText(it.category||"线索")}</span> <b>${escapeText(it.title||it.enterprise_name||it.item_id)}</b></div>
      <div style="color:#475569;margin:3px 0">智能初判环节：<b>${escapeText(it.ai_segment_name||"")}</b>（匹配度 ${it.ai_confidence??"-"}）${it.needs_manual_warning?` ｜ <b style="color:#dc2626">${escapeText(it.needs_manual_warning)}</b>`:""}</div>
      <div style="display:flex;gap:6px;align-items:center;margin-top:4px">
        ${it.source_url?`<a href="${escapeText(it.source_url)}" target="_blank" rel="noopener noreferrer">来源原文 ↗</a>`:""}
        ${canApp?`<button class="btn btn-sm btn-primary" onclick="submitRemoteReview('${escapeText(it.item_id)}',true)">✅ 审核通过并发布</button>
        <button class="btn btn-sm btn-outline" onclick="submitRemoteReview('${escapeText(it.item_id)}',false)">✕ 驳回</button>`:""}
      </div>
    </div>`).join("");
  }catch(err){
    box.innerHTML=`<div style="color:#64748b">待审队列暂未连接（${escapeText(err.message)}）。</div>`;
  }
}
async function submitRemoteReview(itemId,approve){
  if(!requireRole("reviewer","审批待审线索"))return;
  const base=detectSyncBase();if(!base||typeof fetch!=="function")return;
  try{
    const resp=await fetch(base+(approve?"/api/v1/review/approve":"/api/v1/review/reject"),{
      method:"POST",headers:collabHeaders(),
      body:JSON.stringify({item_id:itemId,reviewer:($("collab-user")?.value?.trim()||"审核员")})
    });
    const data=await resp.json();
    if(!resp.ok)throw Error(data.error||("HTTP "+resp.status));
    $("crawl-result-msg").textContent=approve?`✅ 已审核通过并发布至 v${data.result?.feed_version}，全员页面将自动刷新！`:"已驳回该条线索。";
    loadRemoteReviewQueue();
    if(approve)pullLiveSyncFeed(true);
  }catch(err){
    $("crawl-result-msg").textContent="审核提交失败："+err.message;
  }
}
if(typeof window!=="undefined"&&isHttpHost()){
  window.addEventListener("DOMContentLoaded",()=>{
    if($("sync-feed-url"))$("sync-feed-url").value=defaultHostedFeedUrl();
    pullLiveSyncFeed(false);
    toggleAutoSync();
  });
}
