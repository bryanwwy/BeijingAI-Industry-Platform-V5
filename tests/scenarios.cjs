// Reuse only the offline DOM fixture. Capture the precise scores driving the SVG.
const pre=require("node:fs").readFileSync(__dirname+"/offline.cjs","utf8").split("const test=String.raw")[0];
const probe=String.raw`
init();useMode(false);
const result={};
const orig=structuredClone(DB);
const full=getFullMaster();
result.weak=computeWeakLinksMC().rows.map(x=>[x.code,x.vuln,x.top3Prob]);
const a=full[0].credit_code,b=full[1].credit_code;
const setSeats=(...args)=>{[1,2,3,4].forEach(i=>$("pk-s"+i).value=args[i-1]||"");renderPKArena()};
const table=()=>$("pk-table-box").innerHTML;
setSeats(a,b);
result.radar={...capture};
DB.enterprises[1].short_name=DB.enterprises[0].short_name;
DB.metrics.find(m=>m.credit_code===a).invention_patents=null;
DB.metrics.find(m=>m.credit_code===b).invention_patents=0;
setSeats(a,b,b);
result.names=table().includes(a)&&table().includes(b);
result.dedup=table().split(b).length===2;
const row=table().split("有效发明专利")[1].split("</tr>")[0];
result.pending=row.includes("待核");result.zero=result.pending&&row.includes(">0</td>");
setPKPreset([DB.enterprises[0].short_name]);
result.noGuess=!table().includes(a)&&!table().includes(b);
switchTab("tab-macro");switchTab("tab-pk");
result.stillBlank=table()==="";
setSeats(a,b);switchTab("tab-macro");switchTab("tab-pk");
result.noExtras=table().includes(a)&&table().includes(b)&&!table().includes(full[2].credit_code);
let csvBlob;
download=blob=>{csvBlob=blob};
clearPublic();publicCSV();
csvBlob.text().then(s=>{
  result.locators=RAW_DATA.publicRows.every(r=>s.includes(r.credit_code)&&s.includes(r.source)&&(!r.extra||s.includes(r.extra))&&(!r.note||s.includes(r.note.replaceAll('"','""'))));
  console.log(JSON.stringify(result))
});
DB=structuredClone(orig);
function policy(bits){
 "abcd".split("").forEach((v,i)=>$("chk-pol-"+v).checked=!!(bits&(1<<i)));
 renderSandbox();
 return lastPolicy.selectedSynergy;
}
result.on=policy(7);result.off=policy(0);result.back=policy(7);
result.combos=lastPolicy.combos.map(x=>x.cnt);
const ca=DB.enterprises.find(e=>!HIGH_TIERS.has(e.highest_tier));
DB.metrics.find(m=>m.credit_code===ca.credit_code).invention_patents=null;
policy(7);
result.unknown=$("sandbox-table-box").innerHTML.includes("专利待核");
DB=structuredClone(orig);
DB.enterprises=DB.enterprises.slice(0,1);
result.small=computeWeakLinksMC().rows[0].tag;
DB=structuredClone(orig);
DB.enterprises=DB.enterprises.slice(0,4);
DB.supplyEdges=[];DB.chainMappings=[];DB.metrics=[];
DB.enterprises.forEach((e,i)=>{
 e.highest_tier=full[0].highest_tier;
 DB.chainMappings.push({...DB.taxonomy[i],role_type:"主环节",credit_code:e.credit_code});
 DB.metrics.push({...orig.metrics[0],credit_code:e.credit_code});
});
result.ties=computeWeakLinksMC().rows.map(r=>r.rank);
`;
new Function("require","process","probe",pre+String.raw`
const instrument=source.replace('const col = colors[idx % colors.length];','capture[e.credit_code]=scores;const col = colors[idx % colors.length];');
new Function("window","document","localStorage","init","capture",instrument+"\n"+probe)(window,document,localStorage,()=>init(),{});
`)(require,process,probe);
