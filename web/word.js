// Uncompressed ZIP. PNGs are already compressed. No external runtime.
function packageFiles(files){
  const enc=new TextEncoder(),chunks=[],central=[];
  let offset=0;
  function block(n){const bytes=new Uint8Array(n),v=new DataView(bytes.buffer);
    return {bytes,u:(p,x)=>v.setUint16(p,x,true),i:(p,x)=>v.setUint32(p,x,true)}}
  for(const [name,value] of Object.entries(files)){
    const data=typeof value==="string"?enc.encode(value):value,fn=enc.encode(name);
    let crc=-1;
    for(const b of data){crc^=b;for(let j=0;j<8;j++)crc=(crc>>>1)^((crc&1)?0xedb88320:0)}
    const h=block(30);h.i(0,0x04034b50);h.u(4,20);h.u(12,33);h.i(14,~crc);h.i(18,data.length);h.i(22,data.length);h.u(26,fn.length);
    const d=block(46);d.i(0,0x02014b50);d.u(4,20);d.bytes.set(h.bytes.subarray(4),6);d.i(42,offset);
    chunks.push(h.bytes,fn,data);central.push(d.bytes,fn);offset+=30+fn.length+data.length;
  }
  const tail=block(22);tail.i(0,0x06054b50);tail.u(8,central.length/2);tail.u(10,central.length/2);
  tail.i(12,central.reduce((s,v)=>s+v.length,0));tail.i(16,offset);
  return new Blob([...chunks,...central,tail.bytes],{type:"application/vnd.openxmlformats-officedocument.wordprocessingml.document"});
}
async function pngChart(id){
  const svg=$(id).querySelector("svg").cloneNode(true);
  svg.querySelectorAll("*").forEach(n=>{for(const a of [...n.attributes])if(a.name.startsWith("on"))n.removeAttribute(a.name)});
  svg.removeAttribute("style");
  const {width,height}=svg.viewBox.baseVal;
  svg.setAttribute("width",width*2);svg.setAttribute("height",height*2);
  svg.setAttribute("font-family","Microsoft YaHei, PingFang SC, sans-serif");
  const img=new Image(),url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:"image/svg+xml;charset=utf-8"}));
  try{
    img.src=url;await img.decode();
    const c=document.createElement("canvas");c.width=width*2;c.height=height*2;
    const ctx=c.getContext("2d");ctx.fillStyle="#fff";ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(img,0,0);
    const bytes=Uint8Array.from(atob(c.toDataURL("image/png").split(",")[1]),x=>x.charCodeAt(0));
    return {bytes,ratio:height/width};
  }finally{URL.revokeObjectURL(url)}
}
function wordFile(charts,sections){
  const o="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  const rels=items=>`<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${items.map(([type,target],i)=>`<Relationship Id="rId${i+1}" Type="${o}/${type}" Target="${target}"/>`).join("")}</Relationships>`;
  const files={"[Content_Types].xml":'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    "_rels/.rels":rels([["officeDocument","word/document.xml"]]),"word/_rels/document.xml.rels":rels(charts.map((_,i)=>["image","media/chart"+i+".png"]))};
  const para=(t,size)=>`<w:p><w:pPr><w:spacing w:before="100" w:after="100"/></w:pPr><w:r><w:rPr><w:rFonts w:eastAsia="微软雅黑"/><w:color w:val="163954"/><w:sz w:val="${size}"/></w:rPr><w:t>${escapeText(t)}</w:t></w:r></w:p>`;
  let body=para("北京人工智能产业链  /  样本诊断",34)+para(sections[0],20);
  charts.forEach(({bytes,ratio},i)=>{
    files["word/media/chart"+i+".png"]=bytes;
    const size=`cx="5350000" cy="${Math.round(5350000*ratio)}"`;
    if(i===2)body+='<w:p><w:r><w:br w:type="page"/></w:r></w:p>';
    body+=para(sections[i+1][0],26)+para(sections[i+1][1],20)+`<w:p><w:r><w:drawing><wp:inline><wp:extent ${size}/><wp:docPr id="${i+1}" name="Chart ${i+1}"/><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="${i+1}" name="Chart"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rId${i+1}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext ${size}/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>`;
  });
  files["word/document.xml"]=`<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="${o}" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="950" w:bottom="950" w:left="1150" w:right="1150"/></w:sectPr></w:body></w:document>`;
  return packageFiles(files);
}
async function exportDiagnosisWordReport(){
  const m=getScopedMaster();
  if(!m.length)throw Error("暂无可导出的企业");
  renderSankey();renderWeakLinks();renderSandbox();
  const {rows,w}=computeWeakLinksMC(),net=computeNetworkV4();
  const sources=[...activeDisrupted].filter(cc=>net.nodeMap[cc]).sort();
  const edgeScope=$("edge-cat-sel").value||"全部关系";
  const sections=[`模拟数据 · ${pureSmeOnly?"中小企业":"全部主体"} / ${$("g-dist").value||"所有区域"} / ${$("g-layer").value||"所有层级"}。仅作方法演示。`,
    ["一　区域、层级与企业类型",`按代码去重共 ${m.length} 家，覆盖 ${new Set(m.map(e=>e.district)).size} 个区域。`],
    ["二　薄弱环节敏感性",`按规模、梯度、创新、政采研发与耦合的权重依次为 ${w.map(x=>x.toFixed(3)).join(" / ")}。千次权重扰动不代表现实风险概率。优先复核 ${rows.filter(r=>r.nm>=3&&rows.length>3&&r.top3Prob>=65).map(r=>r.name).join("、")||"暂无"}。`],
    ["三　培育情景与网络压力测试",`专利门槛 ${$("sl-sb-pat").value} 项，研发门槛 ${$("sl-sb-rd").value}%，启用 ${["a","b","c","d"].filter(x=>$("chk-pol-"+x).checked).join("、").toUpperCase()||"无"}。候选 ${lastPolicy.candidates} 家，基准 ${lastPolicy.baseCnt} 家，模拟筛出 ${lastPolicy.simCnt} 家。当前组合协同增量 ${lastPolicy.selectedSynergy} 家，按组合净增减去各单项净增之和计算。受阻源代码（范围内）${sources.join("、")||"无"}。网络筛选为${edgeScope}，共 ${net.activeEdges.length} 对。下游可达 ${net.allHit.size} 家，其中直接 ${net.directSet.size} 家、级联 ${net.cascadeSet.size} 家。情景不代表官方认定或实际断供。`]];
  const charts=await Promise.all(["sankey-box","weak-mc-svg","pareto-svg"].map(pngChart));
  download(wordFile(charts,sections),"北京AI产业链_模拟专报.docx");
}
function enterpriseBriefWordFile(title,subtitle,blocks){
  const o="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
  const rels=items=>`<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${items.map(([type,target],i)=>`<Relationship Id="rId${i+1}" Type="${o}/${type}" Target="${target}"/>`).join("")}</Relationships>`;
  const files={
    "[Content_Types].xml":'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
    "_rels/.rels":rels([["officeDocument","word/document.xml"]]),
    "word/_rels/document.xml.rels":rels([])
  };
  const para=(t,size,bold=false,color="1E293B",before=70,after=70)=>`<w:p><w:pPr><w:spacing w:before="${before}" w:after="${after}"/></w:pPr><w:r><w:rPr><w:rFonts w:eastAsia="微软雅黑"/>${bold?"<w:b/>":""}<w:color w:val="${color}"/><w:sz w:val="${size}"/></w:rPr><w:t>${escapeText(t)}</w:t></w:r></w:p>`;
  let body=para(title,32,true,"163954",40,60)+para(subtitle,19,false,"475569",0,120);
  for(const [heading,lines] of blocks){
    body+=para(heading,24,true,"163954",140,60);
    for(const line of lines)body+=para(line,20,false,"1E293B",30,45);
  }
  files["word/document.xml"]=`<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>${body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="950" w:bottom="950" w:left="1150" w:right="1150"/></w:sectPr></w:body></w:document>`;
  return packageFiles(files);
}
