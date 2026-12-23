"""Only temporary copies of the demonstration database are modified."""
import json, shutil, sqlite3, subprocess, tempfile, unittest
from collections import Counter
from pathlib import Path
from time import perf_counter
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH

ROOT = Path(__file__).resolve().parents[1]
PRODUCT = "工业机器人精密装配新产品"


class ProductChange(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name)/"temp.db"
        shutil.copyfile(BACKUP_DB_PATH, path)
        self.db = EnterpriseDBServiceV4(path, BACKUP_DB_PATH)
        self.c = sqlite3.connect(path)
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        self.cc = self.c.execute("""SELECT credit_code FROM rel_enterprise_chain
            GROUP BY credit_code HAVING count(*)>1 ORDER BY credit_code LIMIT 1""").fetchone()[0]
        self.primary = self.main()
        self.other = self.cross()
        self.target = next(r[0] for r in self.c.execute("select segment_code from dim_chain_taxonomy order by 1")
                           if r[0] not in [self.primary['segment_code']]+[x['segment_code'] for x in self.other])

    def main(self):
        return dict(self.c.execute("SELECT * FROM rel_enterprise_chain WHERE credit_code=? AND role_type='主环节'",(self.cc,)).fetchone())

    def cross(self):
        return [dict(x) for x in self.c.execute("SELECT * FROM rel_enterprise_chain WHERE credit_code=? AND role_type!='主环节' ORDER BY map_id",(self.cc,))]

    def send(self, value=PRODUCT):
        start = perf_counter()
        out = self.db.upsert_batch_records([dict(credit_code=self.cc,core_product=value)])
        self.assertEqual(out['updated'], 1)
        return len(out['low_confidence_reviews']), (perf_counter()-start)*1000

    def test_drift(self):
        self.db.confirm_chain_review(self.primary['map_id'],self.primary['segment_code'])
        low, ms = self.send()
        m = self.main()
        audit = self.c.execute("select count(*) from sys_audit_log where action_type='PRODUCT_CHANGE' and target_credit_code=?",(self.cc,)).fetchone()[0]
        checks = [m['segment_code']==self.primary['segment_code'] and m['core_product']==PRODUCT,
                  low==1 and m['llm_confidence']<.85, PRODUCT in m['evidence_snippet'],
                  self.cross()==self.other, ms<200, audit==1]
        print('DRIFT', checks, low,m['llm_confidence'],ms,flush=True)
        self.assertTrue(all(checks))

    def test_replay(self):
        def counts():
            return Counter(r[0] for r in self.c.execute("select segment_code from rel_enterprise_chain where role_type='主环节'"))
        expected = counts()
        self.c.execute("UPDATE rel_enterprise_chain SET llm_confidence=.61 WHERE map_id=?",(self.primary['map_id'],))
        self.c.commit()
        self.send()
        self.assertEqual(self.main()['llm_confidence'],.61)
        self.assertEqual(counts(),expected)
        self.db.confirm_chain_review(self.primary['map_id'],self.target)
        locked = self.main()
        expected[self.primary['segment_code']]-=1
        expected[self.target]+=1
        times = []
        for value in [PRODUCT," "+PRODUCT+" ", "  "]*10:
            n,ms = self.send(value)
            times.append(ms)
            self.assertEqual(n,0)
            self.assertEqual(self.main(),locked)
        print('REPLAY p95 ms',sorted(times)[28], 'counts',sum(counts().values()),flush=True)
        self.assertLess(sorted(times)[28],100)
        self.assertEqual(counts(),expected)
        self.assertEqual(locked['llm_confidence'],.98)
        self.assertEqual(self.c.execute("select count(*) from sys_audit_log where action_type='PRODUCT_CHANGE'").fetchone()[0],1)

    def test_evidence_delta(self):
        from services.analytics_engine import changes
        old=self.db.load_all_tables()['master_view']
        self.send()
        current=self.db.load_all_tables()['master_view']
        diff=changes(old,current)
        self.assertEqual(set(diff['信用代码']),{self.cc})
        self.assertIn('主产品',diff['变化项'].values)
        self.assertIn('复核状态',diff['变化项'].values)
        self.assertTrue(changes(current,current.copy()).empty)

    def test_offline(self):
        self.send()
        m = self.main()
        self.db.confirm_chain_review(m['map_id'],self.target)
        self.send()
        js = r"""
        const fs=require('fs');
        const pre=fs.readFileSync('tests/offline.cjs','utf8').split('const test=String.raw')[0];
        process.argv[2]=process.argv[1];
        const test=String.raw`
        init();useMode(false);
        const [cc,product,target]=JSON.parse(fs.readFileSync(0,'utf8'));
        const main=()=>DB.chainMappings.find(x=>x.credit_code===cc&&x.role_type==='主环节');
        const secondary=()=>JSON.stringify(DB.chainMappings.filter(x=>x.credit_code===cc&&x.role_type!=='主环节'));
        const cross=secondary(), send=p=>executeBatchUpsert([{credit_code:cc,core_product:p}]);
        const start=performance.now(), low=send(product).low, ms=performance.now()-start;
        const first=structuredClone(main());
        if(!$('delta').innerHTML.includes(product)||!$('delta').innerHTML.includes("复核状态"))
          throw Error("产品变化未进入名单");
        $('rv-'+first.map_id).value=target;confirmReview(first.map_id);
        const again=send(' '+product+' ').low;
        DB=structuredClone(RAW_DATA);restore();
        const final=structuredClone(main()), preserved=cross===secondary();
        main().llm_confidence=.61;send(product+'二代');
        console.log(JSON.stringify([low,first.llm_confidence,first.segment_code,first.core_product,first.evidence_snippet,
          preserved,again,final.segment_code,final.llm_confidence,final.core_product,main().llm_confidence,ms]));
        `;
        new Function('require',pre+"\nnew Function('window','document','localStorage','fs','init',source+'\\n'+"+JSON.stringify(test)+")(window,document,localStorage,fs,()=>init())")(require);
        """
        out=json.loads(subprocess.check_output(["node","-e",js,str(next((ROOT/"standalone_web").glob("*.html")))],
                       input=json.dumps([self.cc,PRODUCT,self.target]).encode(),cwd=ROOT))
        print("OFFLINE",out,flush=True)
        self.assertEqual(out[:-1],[1,m['llm_confidence'],m['segment_code'],PRODUCT,m['evidence_snippet'],
                         True,0,self.main()['segment_code'],.98,PRODUCT,.61])
        self.assertLess(out[-1],200)

