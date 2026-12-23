// Execute the actual compiled application with a small DOM test double. No browser required.
const fs=require("fs"),assert=require("node:assert/strict");
const html=fs.readFileSync(process.argv[2],"utf8");
const source=html.split("<script>")[1].split("</script>")[0];
const elems=new Map(),storage=new Map();
const localStorage={getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)};
let init;
const window={addEventListener:(name,f)=>init=f};
function el(id){
  if(!elems.has(id))elems.set(id,{style:{},classList:{add(){},remove(){},toggle(){}},value:"",textContent:"",innerHTML:""});
  return elems.get(id);
}
const document={getElementById:el,querySelectorAll:()=>[]};
for(const [tag,id] of html.matchAll(/<[^>]+?\bid="([^"]+)"[^>]*>/g)){
  el(id).value=tag.match(/\bvalue="([^"]*)"/)?.[1]||"";
  el(id).checked=tag.includes("checked");
}
const test=String.raw`
init();
if(storageKey!==priorKey){
  const seed=Object.entries(priorSegments).map(([cc,seg])=>[cc,"",seg]);
  assert.equal(seed.length,43);
  const item=seed.find(x=>!(x[0] in legacySegments));
  item[1]="上版标签";
  storage.set(legacyKey+"-pub","not valid");storage.set(priorKey+"-pub",JSON.stringify(seed));
  restore();assert.equal(DB.publicRows.find(r=>r.credit_code===item[0]).tags,item[1]);
  DB=structuredClone(RAW_DATA);storage.set(priorKey+"-pub",JSON.stringify(seed.slice(1)));
  restore();assert.deepEqual(DB,RAW_DATA);storage.clear();restore();
}
showFilings();
assert.equal(filterFilings().length,572);
assert($("filing-total").textContent.includes("571 个服务编号"));
$("filing-kind").value="变更";renderFilings();
assert.equal(filterFilings().length,1);
assert($("filing-rows").innerHTML.includes("可灵"));
resetFilings(filterFilings()[0][6]);assert.equal(filterFilings().length,2);
assert($("filing-total").textContent.includes("1 个服务编号"));
resetFilings("CarrotAI");assert($("filing-save").disabled);
resetFilings();renderFilings(99);
assert.equal($("filing-rows").innerHTML.split("<tr>").length-1,12);
showRoster();assert($("filings").hidden);
assert.equal(directoryMatches().filter(r=>r[0]<=2).length,2887);
assert.equal(directoryMatches().length,9915);
assert.equal(new Set(directoryMatches().map(r=>r[3])).size,9881);
$("dir-kw").value="北京微吼时代科技有限公司";renderRoster();
assert.equal(directoryMatches().length,2);
assert($("dir-count").textContent.includes("匹配 1 家"));
$("dir-area").value="朝阳区";renderRoster();assert.equal(directoryMatches().length,2);
resetRoster();
assert.equal($("dir-rows").innerHTML.split("<tr>").length-1,40);
$("dir-b").value="2";renderRoster(100);
assert.equal(directoryMatches().length,300);assert.equal(directoryPage,7);
assert.equal($("dir-rows").innerHTML.split("<tr>").length-1,20);
assert($("dir-rows").innerHTML.includes("所属区")&&!$("dir-rows").innerHTML.includes("注册区域"));
$("dir-kw").value="<script>";renderRoster();assert($("directory-download").disabled);
resetRoster();
const matchDir=directoryMatches().find(r=>hasProfile(r[5]));
$("dir-kw").value=matchDir[3].toLowerCase();renderRoster();
assert.deepEqual(directoryMatches(),[matchDir]);
directoryProfile(matchDir[3]);assert.equal(pubRows().length,1);
assert.equal(pubRows()[0].enterprise_name,matchDir[2]);assert($("roster").hidden);
clearPublic();
if(storageKey!==legacyKey){
  const previous=Object.entries(legacySegments).map(([cc,seg])=>[cc,"",seg]);
  const [first,second,last]=previous;
  const find=entry=>DB.publicRows.find(r=>r.credit_code===entry[0]);
  first[1]="旧版研究标签";
  second[2]=second[2]==="L3-02"?"L1-03":"L3-02";
  const seed=JSON.stringify(previous);
  storage.set(legacyKey+"-pub",seed);
  storage.set(legacyKey,"bad demo");
  DB=structuredClone(RAW_DATA);
  find(second).tags="新库标签";
  find(first).segment_code="L2-04";
  const expected=structuredClone(DB.publicRows);
  expected.find(r=>r.credit_code===first[0]).tags=first[1];
  expected.find(r=>r.credit_code===second[0]).segment_code=second[2];
  restore();
  assert.deepEqual(DB.publicRows,expected);
  assert.equal(storage.get(legacyKey+"-pub"),seed);
  assert(!storage.has(storageKey+"-pub"));
  saveState(true);
  DB=structuredClone(RAW_DATA);restore();
  assert.deepEqual(DB.publicRows,expected);
  storage.set(storageKey+"-pub","{");
  DB=structuredClone(RAW_DATA);restore();assert.deepEqual(DB,RAW_DATA);
  storage.delete(storageKey+"-pub");
  for(const bad of [previous.slice(1),previous.concat([first]),previous.map(x=>x===last?first:x),
    previous.map(x=>x===last?[x[0],"","L9-99"]:x),previous.map(x=>x===last?[...x,"bad"]:x),previous]){
    DB=structuredClone(RAW_DATA);
    if(bad===previous)find(second).segment_code="L1-02"===legacySegments[second[0]]?"L2-04":"L1-02";
    const before=structuredClone(DB);
    storage.set(legacyKey+"-pub",JSON.stringify(bad));restore();
    assert.deepEqual(DB,before);assert.equal(storage.get(legacyKey+"-pub"),JSON.stringify(bad));
  }
  storage.clear();DB=structuredClone(RAW_DATA);restore();
}
assert(RAW_DATA.publicRows.length >= 5);assert.equal(pubRows().length,RAW_DATA.publicRows.length);
filterPub("q","专精特新中小企业");const expected=RAW_DATA.publicRows.filter(r=>r.qualifications.includes("专精特新中小企业")).map(r=>r.credit_code);
assert(expected.length>=3);assert.deepEqual(pubRows().map(r=>r.credit_code),expected);clearPublic();
for(const q of new Set(RAW_DATA.publicRows.flatMap(r=>r.qualifications))){
  filterPub("q",q);
  const picked=RAW_DATA.publicRows.filter(r=>r.qualifications.includes(q));
  const label=$("pub-total").textContent;
  assert(label.includes("匹配所选身份 "+picked.length+" 条"));
  assert(label.includes("全部关联身份 "+picked.flatMap(r=>r.qualifications).length+" 条"));
  $("pub-kw").value="__no_record__";renderPublic();
  assert($("pub-total").textContent.includes("匹配所选身份 0 条"));
  assert($("pub-total").textContent.includes("全部关联身份 0 条"));
  clearPublic();assert.equal(pubRows().length,RAW_DATA.publicRows.length);
}
let cc=DB.publicRows[0].credit_code;
$("tag-"+cc).value="核对";$("seg-"+cc).value="L1-04";savePub(cc);
DB.publicRows=structuredClone(RAW_DATA.publicRows);restore();assert.equal(DB.publicRows[0].tags,"核对");
{
  const snapshot=localStorage.getItem(storageKey+"-pub");
  localStorage.setItem(storageKey,"{");
  DB=structuredClone(RAW_DATA);restore();
  assert.equal(DB.publicRows[0].tags,"核对");
  assert($("store-info").textContent.includes("模拟"));
  assert.equal(localStorage.getItem(storageKey),"{");
  localStorage.removeItem(storageKey);
  localStorage.setItem(storageKey+"-pub",JSON.stringify([[cc,"错标","L2-01"],[cc,"重复","L1-01"]]));
  DB=structuredClone(RAW_DATA);restore();
  assert.deepEqual(DB.publicRows,RAW_DATA.publicRows);
  localStorage.setItem(storageKey+"-pub",snapshot);
  restore();assert.equal(DB.publicRows[0].tags,"核对");
}
useMode(false);
const nodes=["tab-macro","tab-weak","tab-pk","tab-sandbox","tab-graph","tab-dir"];
const results=[];
function getData(d="",l="",s=false){
  $("g-dist").value=d;$("g-layer").value=l;pureSmeOnly=s;
  refreshAllViews();
  for(const page of nodes)switchTab(page);
  if(getScopedMaster().length){
    // Verify each preset independently before exercising an explicit manual selection.
    const scoped=getScopedMaster();
    const original=[1,2,3,4].map(i=>$("pk-s"+i).value);
    const expected=["寒武纪","摩尔线程","昆仑芯","清微智能"].map(name=>{
      const matches=scoped.filter(e=>e.short_name===name);
      return matches.length===1?matches[0].credit_code:"";
    });
    assert.deepEqual(original,expected);
    for(const code of expected.filter(Boolean))assert($("pk-table-box").innerHTML.includes(code));
    if(!expected.some(Boolean))assert.equal($("pk-table-box").innerHTML,"");
    if(!original[0]){
      $("pk-s1").value=scoped[0].credit_code;
      $("pk-s1").onchange();
    }
    const pick=$("pk-s1").value;
    assert(getScopedMaster().some(e=>e.credit_code===pick));
    assert($("pk-table-box").innerHTML.includes(pick));
    if(!original[0]){
      $("pk-s1").value="";
      $("pk-s1").onchange();
      assert.equal($("pk-s1").value,"");
      manualPK=false;
      initPKSelectors();
      renderPKArena();
      assert.deepEqual([1,2,3,4].map(i=>$("pk-s"+i).value),expected);
    }
  }
  const net=computeNetworkV4(),weak=computeWeakLinksMC();
  results.push({d,l,s,n:getScopedMaster().length,edges:net.activeEdges.length,
    network:net.centList.map(x=>[x.credit_code,x.pr,x.choke]),weak:weak.rows.map(r=>[r.code,r.vuln,r.top3Prob]),
    qualified:lastPolicy.combos.map(c=>c.cnt),hhi:computeSpatialLQHHI().hhiRows.map(x=>[x.code,x.hhi])});
}
getData();
if(round>=2)getData("","",true);
if(round>=3){getData("海淀区","基础支撑层");getData("海淀区","行业应用层",true)}
if(round>=4){
  getData("不存在");getData("朝阳区");
  assert.equal(csvField("=1+2"),'"'+String.fromCharCode(39)+'=1+2"');
  assert(!safeField("<img>"));
  const old=localStorage.setItem;localStorage.setItem=()=>{throw Error("quota")};
  saveState();assert($("store-info").textContent.includes("保存"));localStorage.setItem=old;
}
resetGlobalScopeFilters();
// R1 · independent assertions on the compiled script, DOM double only.
{
 const [a,b,c,d]=RAW_DATA.demoIncremental;
 switchTab("tab-macro");
 assert($("identity-totals").textContent.includes("当前 125 家 · 历史 347 家次"));
 $("g-dist").value="东城区";refreshAllViews();
 assert($("lq-poles-box").innerHTML.includes("不足两个区域"));
 assert($("hhi-table-box").innerHTML.includes("<b>—</b>"));
 resetGlobalScopeFilters();
 assert.equal(getScopedMaster().length,125);
 const saved=DB;
 DB=structuredClone(saved);
 const testPair=DB.enterprises.slice(0,2);
 DB.enterprises=testPair;
 const first=DB.taxonomy[0].segment_code;
 testPair.forEach((e,i)=>{
    e.district=["海淀区","朝阳区"][i];
    DB.chainMappings.find(m=>m.credit_code===e.credit_code&&m.role_type==="主环节").segment_code=first;
 });
 const tied=computeSpatialLQHHI().hhiRows.find(h=>h.code===first);
 assert.deepEqual([tied.topD,tied.topSh],["朝阳区、海淀区",50]);
 DB=saved;
 const conflict=executeBatchUpsert([a,{...a,credit_code:" "+a.credit_code.toLowerCase(),invention_patents:999},b,{...c,invention_patents:3.5}]);
 assert.deepEqual([conflict.ins,conflict.rejected.length],[1,3]);
 resetBaselineData();
 const skipped=executeBatchUpsert([{...a,upstream_partner_short_name:a.short_name,downstream_partner_short_name:"不存在的主体"}]);
 assert.equal(skipped.skippedEdges,2);
 assert($("toast-msg").textContent.includes("跳过关系 2 条"));
 assert.equal(DB.auditLogs.filter(l=>l.action_type==="EDGE_SKIPPED"&&l.target_credit_code===a.credit_code).length,2);
 resetBaselineData();
 executeBatchUpsert([a,{...b,short_name:a.short_name}]);
 $("f-kw").value=a.credit_code;
 $("batch-tag-input").value="复核一；复核二;复核一";applyBatchTag();
 const before=DB.auditLogs.length;
 $("batch-tag-input").value="复核二";applyBatchTag();
 assert.equal(DB.auditLogs.length,before);
 assert(DB.auditLogs.some(l=>l.action_type==="TAG_UPDATE"&&l.target_credit_code===a.credit_code&&l.change_detail.includes("复核一;复核二")));
 resetDirFilters();$("f-tag").value="复核一";
 assert.deepEqual(getFilteredDirectoryList().map(e=>e.credit_code),[a.credit_code]);
 resetDirFilters();
 assert.equal(getFilteredDirectoryList().length,127);
 executeBatchUpsert([a]);
 assert(DB.enterprises.find(e=>e.credit_code===a.credit_code).custom_tags.includes("复核一"));
 resetBaselineData();
 assert($("identity-totals").textContent.includes("当前 125 家 · 历史 347 家次"));
}
const r=executeBatchUpsert(RAW_DATA.demoIncremental);
assert($("delta-title").textContent.includes("4 家变动"));assert.equal(r.ins,3);assert.equal(r.upd,1);assert.ok(r.low);
for(let i=0;i<round;i++)executeBatchUpsert(RAW_DATA.demoIncremental);
assert.equal(DB.supplyEdges.length,173);assert.equal(DB.enterprises.length,128);
assert.equal(DB.qualifications.length,351);assert(validState(DB));
DB=structuredClone(RAW_DATA);restore();assert.equal(DB.enterprises.length,128);
if(round>=5)getData();
const m=DB.chainMappings.find(m=>m.llm_confidence<.85&&m.role_type==="主环节");
$("rv-"+m.map_id).value="L3-02";confirmReview(m.map_id);assert.equal(m.segment_code,"L3-02");
$("f-kw").value=m.credit_code;$("batch-tag-input").value="测试";applyBatchTag();
assert.equal(getFilteredDirectoryList().length,1);
assert(getFilteredDirectoryList()[0].custom_tags.includes("测试"));
resetBaselineData();assert($("delta-title").textContent.includes("0 家变动"));assert.equal(DB.enterprises.length,125);assert(!localStorage.getItem(storageKey));
assert.equal(DB.publicRows[0].tags,"核对");
assert.equal(parseRFC4180CSV('credit_code,enterprise_name\n'+cc+',"a,b"').valid.length,1);
assert.equal(parseRFC4180CSV('credit_code,enterprise_name\nBAD,Test').valid.length,0);
assert.equal(executeBatchUpsert([{credit_code:"BAD"}]).rejected.length,1);
renderSankey();renderWeakLinks();renderSandbox();
const charts=["sankey-box","weak-mc-svg","pareto-svg"].map(id=>{
  const svg=$(id).innerHTML.trim();
  assert(svg.startsWith("<svg"));assert(!/NaN|Infinity/.test(svg));
  const [,w,h]=svg.match(/viewBox="0 0 (\d+) (\d+)"/);
  return {ratio:h/w,bytes:Buffer.from(png,"base64")};
});
const file=wordFile(charts,["模拟数据",["区域","测试"],["薄弱","测试"],["政策","测试"]]);
return file.arrayBuffer().then(b=>{fs.writeFileSync(dest,Buffer.from(b));console.log(JSON.stringify(results))});
`;
const png="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=";
new Function("window","document","localStorage","init","assert","round","fs","dest","png","storage",source+"\n"+test)(window,document,localStorage,()=>init(),assert,+process.argv[3],fs,process.argv[4],png,storage);
