"""Leave one company out. The reference enumerates rows, never uses production deltas."""
from collections import Counter
from fractions import Fraction
from time import perf_counter
from pathlib import Path
from contextlib import closing
import json, shutil, sqlite3, subprocess, tempfile, unittest
import pandas as pd
from services.analytics_engine import compute_spatial_lq_hhi_v4 as spatial
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH, parse_rfc4180_csv

ROOT = Path(__file__).resolve().parents[1]


def band(x):
    return '高度集中' if x >= Fraction(52,100) else '中度集中' if x >= Fraction(3,10) else '相对分散'


def brute(districts, areas):
    if len(districts)<3 or areas<2:
        return None, None, '样本不足'
    def hhi(xs):
        return sum(Fraction(v,len(xs))**2 for v in Counter(xs).values())
    scores=[hhi(districts[:i]+districts[i+1:]) for i in range(len(districts))]
    return float(min(scores)),float(max(scores)),('可能变档' if any(band(x)!=band(hhi(districts)) for x in scores) else '档位不变')


class Influence(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'copy.db'
        shutil.copyfile(BACKUP_DB_PATH,self.path)
        self.db=EnterpriseDBServiceV4(self.path,BACKUP_DB_PATH)
        self.t=self.db.load_all_tables()

    def timed(self,t):
        times=[]
        for _ in range(30):
            start=perf_counter()
            spatial(t)
            times.append(1000*(perf_counter()-start))
        print('HHI',len(t['master_view']), 'P95 ms',sorted(times)[28],flush=True)
        self.assertLess(sorted(times)[28],100)

    def test_brute(self):
        self.timed(self.t)
        view=self.t['master_view']
        for sme in (False,True):
            v=view[view.is_sme=='是'] if sme else view
            saved=view.copy()
            h=spatial(self.t,sme)['hhi_table']
            self.assertEqual(len(h),12)
            for row in h.itertuples():
                xs=v.loc[v.segment_code==row.segment_code,'district'].tolist()
                lo,hi,label=brute(xs,v.district.nunique())
                self.assertEqual(row.influence,label)
                for actual,ref in [(row.loo_low,lo),(row.loo_high,hi)]:
                    if ref is None:self.assertTrue(pd.isna(actual))
                    else:self.assertAlmostEqual(actual,ref,places=10)
            pd.testing.assert_frame_equal(view,saved)
            print('BRUTE',sme,h.influence.value_counts().to_dict(),flush=True)

    def test_precision(self):
        def case(counts):
            x=self.t['master_view'].iloc[[0]*sum(counts)].copy()
            x['district']=[str(i) for i,n in enumerate(counts) for _ in range(n)]
            return dict(self.t,master_view=x)
        self.timed(case([4990,5,4,1]))
        self.assertTrue(spatial(self.t,districts=['无'])['hhi_table'].empty)
        for ns in [[2,11,11,11],[1,2,3,4],[1,1,17,35],[2,3],[1,1],[5]]:
            v=case(ns)
            row=spatial(v)['hhi_table'].query('main_count>0').iloc[0]
            x=Fraction(sum(n*n for n in ns),sum(ns)**2)
            print('BOUND',ns,float(x),band(round(x,3)),row.spatial_pattern,flush=True)
            if len(ns)>1:self.assertEqual(row.spatial_pattern,band(x))
            self.assertEqual(row.influence,brute(v['master_view'].district.tolist(),len(ns))[2])

    def test_compiled(self):
        js=r"""
        const fs=require('fs');
        const pre=fs.readFileSync('tests/offline.cjs','utf8').split('const test=String.raw')[0];
        process.argv[2]=process.argv[1];
        const test=String.raw`
        init();useMode(false);switchTab("tab-macro");
        const rows=()=>computeSpatialLQHHI().hhiRows;
        const before=rows(), hint=$('hhi-table-box').innerHTML.includes('逐户');
        executeBatchUpsert(RAW_DATA.demoIncremental);
        const after=rows(), times=[];
        for(let i=0;i<30;i++){const t=performance.now();rows();times.push(performance.now()-t)}
        $('g-dist').value='海淀区';refreshAllViews();
        console.log(JSON.stringify([hint,before,after,times.sort((a,b)=>a-b)[28],rows().every(r=>r.influence==='样本不足')]));
        `;
        new Function('require',pre+"\nnew Function('window','document','localStorage','fs','init',source+'\\n'+"+JSON.stringify(test)+")(window,document,localStorage,fs,()=>init())")(require);
        """
        hint,before,after,p95,limited=json.loads(subprocess.check_output(
            ['node','-e',js,str(next((ROOT/'standalone_web').glob('*.html')))],cwd=ROOT))
        print('NODE HHI',hint,len(before),len(after),p95,limited,flush=True)
        self.assertTrue(hint and limited)
        self.assertLess(p95,100)
        for n,rows in [(125,before),(128,after)]:
            if n==128:
                records,errors=parse_rfc4180_csv(next((ROOT/'data').glob('增量*.csv')).read_text(encoding='utf-8-sig'))
                self.assertFalse(errors)
                self.db.upsert_batch_records(records)
            frame=spatial(self.db.load_all_tables())['hhi_table'].set_index('segment_code')
            self.assertEqual({r['code'] for r in rows},set(frame.index))
            with closing(sqlite3.connect(self.path)) as c:
                pairs=c.execute("select segment_code,district from dim_enterprise join rel_enterprise_chain using(credit_code) where role_type='主环节'").fetchall()
            self.assertEqual(len(pairs),n)
            for r in rows:
                v=frame.loc[r['code']]
                xs=[d for k,d in pairs if k==r['code']]
                self.assertEqual(r['cnt'],len(xs))
                lo,hi,label=brute(xs,len(set(d for _,d in pairs)))
                self.assertEqual((r['influence'],v.influence),(label,label))
                self.assertEqual(r['pat'],v.spatial_pattern)
                for key,ref in [('loo_low',lo),('loo_high',hi)]:
                    if ref is None:self.assertIsNone(r[key])
                    else:
                        self.assertAlmostEqual(r[key],ref,places=10)
                        self.assertAlmostEqual(v[key],ref,places=10)

