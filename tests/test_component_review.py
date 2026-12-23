import json, shutil, sqlite3, subprocess, tempfile, unittest
from pathlib import Path
from time import perf_counter
from contextlib import closing
from services.llm_tagger import tag_enterprise_chain as tag
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH, parse_rfc4180_csv

ROOT=Path(__file__).resolve().parents[1]
CASES=[("井下巡检机器人配备多传感器",""),("机器人用激光雷达",""),
       ("温度传感器","机器人集成"),("服务机器人","")]

class ReviewGuard(unittest.TestCase):
    def test_component_scope(self):
        for i,pair in enumerate(CASES):
            with self.subTest(pair=pair):
                r=tag(*pair)
                self.assertEqual(r["primary_code"],"L1-02" if i<3 else "L2-04")
                self.assertEqual(r["needs_review"],i<2)
                if i<2:self.assertIn("整机",r["evidence_snippet"])

    def test_node_parity(self):
        cases=CASES+[(r["product"],"") for r in json.loads((ROOT/"data/disclosures.json").read_text())]
        js=r"""const fs=require('fs');
        const pre=fs.readFileSync('tests/offline.cjs','utf8').split('const test=String.raw')[0];
        const test="const cases=JSON.parse(fs.readFileSync(0,'utf8')); console.log(JSON.stringify(cases.map(([p,s])=>smartTag(p,s))))";
        process.argv[2]=process.argv[1];
        new Function('require',pre+"\nnew Function('window','document','localStorage','fs',source+'\\n'+"+JSON.stringify(test)+")(window,document,localStorage,fs)")(require);"""
        result=json.loads(subprocess.check_output(["node","-e",js,str(next((ROOT/"standalone_web").glob("*.html")))],
                                                  input=json.dumps(cases).encode(),cwd=ROOT))
        for pair,x in zip(cases,result,strict=True):
            a=tag(*pair)
            self.assertEqual((x["pCode"],x["conf"]<.85,"整机" in x["ev"]),
                             (a["primary_code"],a["needs_review"],"整机" in a["evidence_snippet"]),pair)

    def test_review_lifecycle(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"example.db"
            shutil.copyfile(BACKUP_DB_PATH,path)
            db=EnterpriseDBServiceV4(path,BACKUP_DB_PATH)
            items,_=parse_rfc4180_csv(next((ROOT/"data").glob("增量*.csv")).read_text(encoding="utf-8-sig"))
            with closing(sqlite3.connect(path)) as c:
                rec=next(x.copy() for x in items if not c.execute("select 1 from dim_enterprise where credit_code=?",(x["credit_code"],)).fetchone())
                rec.update(core_product=CASES[0][0],business_scope="技术研发")
                public=lambda:[c.execute("select * from "+t+" order by rowid").fetchall() for t in ("public_enterprise","public_qualification")]
                before=public()
                def write():
                    start=perf_counter()
                    r=db.upsert_batch_records([rec])
                    ms=(perf_counter()-start)*1000
                    print("GUARD",ms,r["inserted"],r["updated"])
                    self.assertLess(ms,200)
                    return r["inserted"]
                def read():
                    rows=c.execute("select map_id,segment_code,llm_confidence,review_status from rel_enterprise_chain where credit_code=? and role_type='主环节'",(rec["credit_code"],)).fetchall()
                    self.assertEqual(len(rows),1)
                    return rows[0]
                self.assertEqual(write(),1)
                original=read()
                self.assertLess(original[2],.85)
                self.assertIn("待人工",original[3])
                self.assertEqual(write(),0)
                self.assertEqual(original,read())
                db.confirm_chain_review(original[0],"L2-04")
                self.assertEqual(write(),0)
                self.assertEqual(read()[1:],("L2-04",.98,"研究员已人工复核锁定"))
                self.assertEqual(public(),before)

