"""Local QA only. Requires playwright and a separate headless Chromium binary."""
from contextlib import closing
from pathlib import Path
from io import BytesIO
from time import perf_counter
from unittest.mock import patch
import os,sys,json,shutil,tempfile,subprocess,zipfile,sqlite3,statistics
from PIL import Image,ImageStat
from docx import Document
from playwright.sync_api import sync_playwright
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_network_release import SOURCES,LINKS
from services.analytics_engine import analyze_network_structural_holes_v4 as analyze
from services.db_service import BACKUP_DB_PATH,EnterpriseDBServiceV4
from services.report_exporter import generate_diagnosis_report_v4_docx as report
from scripts.build_standalone_html import OUT

def unpack(tmp):
    # Simulate a transfer, retaining only runtime inputs. No generated HTML or installed packages.
    archive=tmp/'source.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED) as z:
        for sub in ('services','data','web','scripts','tests'):
            for f in (ROOT/sub).rglob('*'):
                if f.is_file() and '__pycache__' not in f.parts and not f.name.endswith(('-shm','-wal')):
                    z.write(f,f.relative_to(ROOT))
        z.write(ROOT/'app.py','app.py')
        z.write(ROOT/'distribution_view.py','distribution_view.py')
        z.write(ROOT/'requirements.txt','requirements.txt')
    work=tmp/'clean'
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        z.extractall(work)
    env=dict(os.environ)
    env['PYTHONPATH']=os.pathsep.join([str(work)]+[v for v in env.get('PYTHONPATH','').split(os.pathsep) if v and Path(v).resolve()!=ROOT])
    subprocess.run([sys.executable,'scripts/build_standalone_html.py'],cwd=work,env=env,check=True)
    html=work/'standalone_web'/OUT.name
    assert html.read_bytes()==OUT.read_bytes()
    return html

def inspect_doc(data):
    doc=Document(BytesIO(data))
    with zipfile.ZipFile(BytesIO(data)) as z:
        assert z.testzip() is None
        images=[Image.open(BytesIO(z.read(f))).convert('RGB') for f in z.namelist() if f.startswith('word/media/') and f.endswith('.png')]
    print('RELEASE images',[(im.size,round(ImageStat.Stat(im).stddev[0],2)) for im in images])
    ok=len(doc.inline_shapes)==len(images)==3 and all(im.width>500 and im.height>140 and ImageStat.Stat(im).stddev[0]>5 for im in images)
    return '\n'.join(x.text for x in doc.paragraphs),ok

def open_browser(pw,html):
    binary=os.environ.get('CHROMIUM_BIN',str(ROOT.parents[1]/'browser_r1/chromium'))
    b=pw.chromium.launch(executable_path=binary,args=['--disable-gpu','--disable-dev-shm-usage','--disable-background-networking'])
    page=b.new_page(offline=True,accept_downloads=True,viewport={'width':1440,'height':960})
    page.set_default_timeout(6500)
    issues=[]
    page.on('pageerror',lambda e:issues.append(str(e)))
    page.on('request',lambda r:issues.append(r.url) if r.url.startswith(('http:','https:')) else None)
    page.on('dialog',lambda dialog:dialog.accept())
    page.goto(html.resolve().as_uri())
    print('RELEASE browser',b.version,page.locator('#pub-total').inner_text())
    return b,page,issues

def download(page,selector):
    with page.expect_download(timeout=12000) as info:page.locator(selector).click()
    return info.value.path().read_bytes()

def stale(db):
    from services import report_exporter
    with patch('services.db_service.EnterpriseDBServiceV4',return_value=db),patch.object(report_exporter,'generate_diagnosis_report_v4_docx',return_value=b'stale-probe') as gen:
        ui=AppTest.from_file(str(ROOT/'app.py'),default_timeout=25).run()
        ui.sidebar.radio[0].set_value('模拟研究').run()
        def click(t):
            next(b for b in ui.button if t in b.label).click().run()
            assert not ui.exception
        assert gen.call_count==0
        click('生成当前范围专报')
        assert ui.get('download_button')
        ui.sidebar.multiselect[0].set_value(['海淀区']).run()
        changed=not ui.get('download_button') and not ui.exception
        click('生成当前范围专报')
        assert ui.get('download_button')
        click('载入新批次')
        return changed,not ui.get('download_button') and gen.call_count==2

def run(tmp):
    html=unpack(tmp)
    db=EnterpriseDBServiceV4(shutil.copyfile(BACKUP_DB_PATH,tmp/'qa.db'),BACKUP_DB_PATH)
    t=db.load_all_tables()
    with closing(db._connect()) as c:
        reached=c.execute("""WITH RECURSIVE down(cc) AS (
        VALUES (?),(?) UNION SELECT e.downstream_credit_code FROM rel_supply_chain e JOIN down d ON e.upstream_credit_code=d.cc)
        SELECT count(*)-2 FROM down""",SOURCES).fetchone()[0]
    pr=analyze(t)['centrality_table'].set_index('credit_code').upstream_pagerank.to_dict()
    begin=perf_counter()
    py,ok1=inspect_doc(report(t,policy={'pol_unicorn_fasttrack':True},disruptions=SOURCES))
    sec=perf_counter()-begin
    print('RELEASE python',py[-235:].replace('\n',' '),sec)
    with sync_playwright() as pw:
        b,p,issues=open_browser(pw,html)
        p.locator('#mode-d').click()
        js,ok2=inspect_doc(download(p,'button[onclick*="exportDiagnosisWordReport"]'))
        print('RELEASE js',js[-235:].replace('\n',' '))
        p.locator('.tab-btn').nth(4).click()
        exact=p.evaluate('()=>computeNetworkV4().centList.map(x=>[x.credit_code,x.pr])')
        err=max(abs(pr[k]-v) for k,v in exact)
        p.locator('button[onclick*="loadDemoIncrementalBatch"]').click()
        pair=p.evaluate("""()=>{const e=DB.supplyEdges.find(x=>x.evidence_source==='导入待核');return [e.upstream_credit_code,e.downstream_credit_code]}""")
        for i,side in enumerate(('up','dn')):p.select_option('#add-edge-'+side,pair[i])
        p.fill('#add-edge-rel','人工锁定')
        p.locator('button[onclick="addSupplyEdgeOnline()"]').click()
        p.locator('button[onclick*="loadDemoIncrementalBatch"]').click()
        edge=p.evaluate('([u,v])=>DB.supplyEdges.find(x=>x.upstream_credit_code===u && x.downstream_credit_code===v)',pair)
        toast=p.inner_text('#toast-msg')
        small=p.evaluate("""links=>{
           DB.enterprises=DB.enterprises.slice(0,7);
           const ids=DB.enterprises.map(e=>e.credit_code);
           DB.supplyEdges=links.map(([i,j])=>({upstream_credit_code:ids[i],downstream_credit_code:ids[j],dependency_weight:.8}));
           activeDisrupted=new Set([ids[0],ids[5]]);
           const net=computeNetworkV4();
           return [net.directSet,net.cascadeSet].map(s=>[...s].map(k=>ids.indexOf(k)).sort());
        }""",LINKS)
        print('RELEASE directed',edge['relation_type'],toast,small,err,issues)
        b.close()
    old=stale(db)
    checks={1:[edge['relation_type']=='人工锁定' and edge['dependency_weight']==.85,'跳过关系 1 条' in toast],
            2:[small==[[1,2],[3,4]]],3:[len(exact)==len(pr)==125 and err<.00011],4:[len(exact)==125],5:list(old),
            6:[True,all(cc in py and cc in js for cc in SOURCES),'125 家' in py and '125 家' in js,
               all('协同增量 8 家' in s for s in [py,js]),all(f'{reached} 家' in s and '下游可达' in s for s in [py,js]),
               sec<8,ok1 and ok2,not issues]}
    print('RELEASE checks',json.dumps(checks))
    return checks

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        checks=run(Path(tmp))
        if not all(all(x) for x in checks.values()):sys.exit(1)
