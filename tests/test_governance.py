"""Frozen R1 counterexamples. All destructive operations use a private database."""
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
from time import perf_counter
import unittest

from services.analytics_engine import compute_spatial_lq_hhi_v4 as spatial, scope_tables, TIER_ORDER
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH, parse_rfc4180_csv

ROOT = Path(__file__).resolve().parents[1]
DEMO = parse_rfc4180_csv(next((ROOT/'data').glob('增量*.csv')).read_text(encoding='utf-8-sig'))[0]
A, B, C, D = DEMO


class Governance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name)/'mock.db'
        shutil.copyfile(BACKUP_DB_PATH,p)
        self.db = EnterpriseDBServiceV4(p,BACKUP_DB_PATH)
        self.run_batch = self.db.upsert_batch_records
        self.c = sqlite3.connect(p)
        self.addCleanup(self.c.close)
        self.public = self.sql("SELECT * FROM public_enterprise")

    def tearDown(self):
        self.assertEqual(self.sql("SELECT * FROM public_enterprise"),self.public)
        self.assertEqual(self.sql("PRAGMA foreign_key_check"),[])

    def sql(self,s,*args):
        return self.c.execute(s,args).fetchall()

    def number(self,table):
        return self.sql("SELECT count(*) FROM "+table)[0][0]

    def tags(self,cc):
        return self.sql("SELECT custom_tags FROM dim_enterprise WHERE credit_code=?",cc)[0][0]

    def timed(self,fn,limit):
        start=perf_counter()
        result=fn()
        ms=1000*(perf_counter()-start)
        print(self._testMethodName,round(ms,3),'ms limit',limit)
        self.assertLess(ms,limit)
        return result

    def test_01_feedback(self):
        result=self.timed(lambda:self.run_batch(DEMO),200)
        self.assertEqual((result['inserted'],result['updated'],self.number('dim_enterprise')),(3,1,128))
        self.assertEqual(self.number('rel_supply_chain'),173)
        r=self.run_batch([dict(A,upstream_partner_short_name=A['short_name'],downstream_partner_short_name='不存在的主体')])
        self.assertEqual(self.number('rel_supply_chain'),173)
        self.assertEqual(self.number('dim_enterprise'),128)
        self.assertEqual(r.get('skipped_edges'),2)
        details=self.sql("SELECT change_detail FROM sys_audit_log WHERE action_type='EDGE_SKIPPED' AND target_credit_code=?",A['credit_code'])
        self.assertEqual(len(details),2)
        self.assertNotEqual(details[0][0].split(' ')[0],details[1][0].split(' ')[0])

    def test_02_conflict(self):
        rows=[A,dict(A,credit_code=' '+A['credit_code'].lower()+' ',invention_patents='999'),B,dict(C,invention_patents='3.5')]
        for batch in (rows,rows[::-1]):
            self.db.reset_to_baseline()
            result=self.timed(lambda:self.run_batch(batch),200)
            self.assertEqual(result['rejected_count'],3)
            self.assertEqual(result['inserted'],1)
            self.assertEqual(self.number('dim_enterprise'),126)
            self.assertEqual(self.sql("SELECT credit_code FROM dim_enterprise WHERE credit_code IN (?,?,?)",*[x['credit_code'] for x in [A,B,C]]),[(B['credit_code'],)])

    def test_02_rollback(self):
        before=list(self.c.iterdump())
        self.c.execute("CREATE TRIGGER force_abort BEFORE INSERT ON fact_enterprise_metrics WHEN NEW.credit_code='"+B['credit_code']+"' BEGIN SELECT RAISE(ABORT,'test fault'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError,'test fault'):
            self.run_batch(DEMO)
        self.c.execute("DROP TRIGGER force_abort")
        self.assertEqual(before,list(self.c.iterdump()))

    def test_03_replay(self):
        r=self.run_batch(DEMO)
        m=r['low_confidence_reviews'][0]
        cc=m['credit_code']
        self.db.confirm_chain_review(m['map_id'],'L2-01')
        self.db.batch_append_custom_tag([cc],'访谈实录')
        self.timed(lambda:[self.run_batch(DEMO) for _ in range(5)],500)
        self.assertEqual(self.number('rel_supply_chain'),173)
        self.assertEqual(self.number('fact_qualification'),351)
        self.assertEqual(self.sql("SELECT segment_code,llm_confidence FROM rel_enterprise_chain WHERE credit_code=? AND role_type='主环节'",cc),[('L2-01',.98)])
        tags=self.tags(cc).split(';')
        print('replay tags',tags)
        self.assertIn('访谈实录',tags)
        self.assertEqual(len(tags),len(set(tags)))
        self.db.reset_to_baseline()
        self.assertEqual(self.number('dim_enterprise'),125)

    def test_04_normalization(self):
        ids=[r[0] for r in self.sql("SELECT credit_code FROM dim_enterprise")]
        self.db.update_custom_tags(ids[0],' 甲 ；乙;甲;  ;')
        self.assertEqual(self.tags(ids[0]),'甲;乙')
        append=self.db.batch_append_custom_tag
        self.assertEqual(append(ids,' ;； '),0)
        self.assertEqual(self.timed(lambda:append(ids,'样本A；样本B'),300),125)
        self.assertEqual(append(ids,'样本B;样本A'),0)
        self.assertEqual(set(self.tags(ids[0]).split(';')),{'甲','乙','样本A','样本B'})

    def test_05_names(self):
        self.run_batch([A,dict(B,short_name=A['short_name'])])
        self.assertEqual(len(self.sql("SELECT credit_code FROM dim_enterprise WHERE short_name=?",A['short_name'])),2)
        a,b=A['credit_code'],B['credit_code']
        before=self.tags(b)
        self.timed(lambda:self.db.update_custom_tags(a,'唯一标签'),100)
        self.assertEqual(self.tags(b),before)
        self.assertEqual(self.tags(a),'唯一标签')
        with self.assertRaises(ValueError):
            self.db.batch_append_custom_tag([a,'INVALID'],'应撤销')
        self.assertEqual(self.tags(a),'唯一标签')
        edges=self.number('rel_supply_chain')
        self.run_batch([dict(C,upstream_partner_short_name=A['short_name'],downstream_partner_short_name='')])
        self.assertEqual(self.number('rel_supply_chain'),edges)

    def test_06_history(self):
        cc=D['credit_code']
        self.db.update_custom_tags(cc,'复核前')
        self.timed(lambda:[self.db.batch_append_custom_tag([cc,cc],'已核对') for _ in range(2)],200)
        details=self.sql("SELECT change_detail FROM sys_audit_log WHERE action_type='TAG_UPDATE' AND target_credit_code=? ORDER BY log_id DESC",cc)
        self.assertEqual(len(details),2)
        self.assertIn('复核前',details[0][0])
        self.assertIn(self.tags(cc),details[0][0])
        self.db.update_enterprise_classification_and_metrics(cc,'专精特新中小企业','L2-01',5,50,'否','访谈后')
        for value in ['复核前;已核对','访谈后']:
            self.assertIn(value,self.sql("SELECT change_detail FROM sys_audit_log WHERE action_type='TAG_UPDATE' AND target_credit_code=? ORDER BY log_id DESC",cc)[0][0])

    def test_07_counts(self):
        for n,q in [(125,347),(128,351)]:
            if n==128:self.run_batch(DEMO)
            t=self.db.load_all_tables()
            if n==125:self.assertEqual(len(scope_tables(t,True)['master_view']),104)
            self.assertEqual(int(self.timed(lambda:spatial(t),100)['count_matrix'].values.sum()),n)
            self.assertEqual(len(t['fact_qualification']),q)
            for table,col in [('dim_enterprise','highest_tier'),('fact_qualification','qualification_type')]:
                got=dict(self.sql(f'SELECT {col},count(*) FROM {table} GROUP BY {col}'))
                self.assertEqual(got,t[table][col].value_counts().to_dict())
                self.assertEqual(set(got),set(TIER_ORDER))

    def test_08_small(self):
        t=self.db.load_all_tables()
        s=self.timed(lambda:spatial(t,districts=['东城区']),100)
        self.assertFalse(s['poles'])
        self.assertTrue(spatial(t,districts=['无'])['hhi_table'].empty)
        u=s['hhi_table']
        self.assertEqual(int(u.main_count.sum()),self.sql("SELECT count(*) FROM dim_enterprise WHERE district='东城区'")[0][0])
        self.assertTrue((u.main_count==0).any())
        self.assertTrue((u.spatial_pattern=='不足以比较').all())

    def test_09_ties(self):
        t=self.db.load_all_tables()
        full=self.timed(lambda:spatial(t),100)
        matrix=self.sql("""WITH g AS (SELECT district,segment_code,segment_name,count(*) n
            FROM dim_enterprise JOIN rel_enterprise_chain USING(credit_code) WHERE role_type='主环节'
            GROUP BY district,segment_code)
            SELECT district,segment_code,segment_name,
            1.0*n*sum(n) over()/(sum(n) over(partition by district)*sum(n) over(partition by segment_code)),
            1.0*sum(n*n) over(partition by segment_code)/(sum(n) over(partition by segment_code)*sum(n) over(partition by segment_code)) FROM g""")
        print('SQL non-empty cells',len(matrix))
        for d,k,name,lq,hhi in matrix:
            self.assertAlmostEqual(full['lq_matrix'].loc[d,name],lq,delta=.005001)
            self.assertAlmostEqual(full['hhi_table'].set_index('segment_code').loc[k,'spatial_hhi'],hhi,delta=.000501)
        pair=t['master_view'].head(2).copy()
        for key in ['segment_code','segment_name']:pair[key]=pair.iloc[0][key]
        pair['district']=['海淀区','朝阳区']
        for v in [pair,pair.iloc[::-1]]:
            out=spatial(dict(t,master_view=v))['hhi_table']
            winner=out[out.main_count==2].iloc[0]
            self.assertEqual(winner.leading_share_pct,50)
            self.assertTrue((out[out.main_count==0].leading_district=='-').all())
            self.assertEqual(winner.leading_district,'朝阳区、海淀区')

class SpatialScope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / 'cohort.db'
        shutil.copyfile(BACKUP_DB_PATH, path)
        self.tables = EnterpriseDBServiceV4(path, BACKUP_DB_PATH).load_all_tables()

    def test_scope_taxonomy(self):
        for layer in self.tables['dim_chain_taxonomy'].chain_layer.unique():
            direct = spatial(self.tables, layers=[layer])
            limited = spatial(scope_tables(self.tables, layers=[layer]))
            for key in ('count_matrix', 'lq_matrix', 'hhi_table'):
                self.assertTrue(direct[key].equals(limited[key]), (layer, key))

    def test_zero_and_undefined(self):
        full = spatial(self.tables)
        n = full['count_matrix']
        self.assertGreater((n == 0).sum().sum(), 0)
        self.assertTrue((full['lq_matrix'].values[n.values == 0] == 0).all())
        single = spatial(self.tables, districts=['东城区'])
        empty = single['count_matrix'].sum() == 0
        self.assertEqual(int(empty.sum()), 9)
        self.assertTrue(single['lq_matrix'].loc[:, empty].isna().all().all())
        self.assertTrue(single['lq_matrix'].loc[:, ~empty].eq(1).all().all())
