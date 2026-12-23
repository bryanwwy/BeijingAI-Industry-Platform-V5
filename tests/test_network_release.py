"""Independent R1 checks on private copies of the simulation database."""
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from time import perf_counter
import numpy as np

from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH, parse_rfc4180_csv
from services.analytics_engine import analyze_network_structural_holes_v4 as analyze
from scripts.build_standalone_html import build,TABLES

ROOT=Path(__file__).resolve().parents[1]
DEMO=parse_rfc4180_csv(next((ROOT/'data').glob('增量*.csv')).read_text(encoding='utf-8-sig'))[0]
SOURCES=['91110108MA0044ED5J','91110108799022234R']
LINKS=[(0,1),(1,2),(2,0),(2,3),(3,4),(5,2)]
def reached(m,ids,src):
    hit=np.isin(ids,src)
    while True:
        expanded=hit | (hit@m)
        if np.array_equal(expanded,hit):return set(np.asarray(ids)[hit])-set(src)
        hit=expanded

class Release(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.path=self.root/'test.db'
        shutil.copyfile(BACKUP_DB_PATH,self.path)
        self.db=EnterpriseDBServiceV4(self.path,BACKUP_DB_PATH)
        self.c=sqlite3.connect(self.path)
        self.addCleanup(self.c.close)
        self.t=self.db.load_all_tables()
        self.ids=self.t['master_view'].credit_code.tolist()
    def record(self,n,items,start,*detail):
        ms=1000*(perf_counter()-start)
        items.insert(5,ms<[500,100,300,500,500][n-1])
        bits=''.join('1' if x else '0' for x in items)
        print('PROBE',n,bits,round(ms,3),*detail)
        self.assertEqual(bits,'1'*len(items))
    def test_precedence(self):
        self.db.upsert_batch_records(DEMO)
        a,b=self.c.execute("SELECT upstream_credit_code, downstream_credit_code FROM rel_supply_chain WHERE evidence_source='导入待核' ORDER BY rowid LIMIT 1").fetchone()
        eid=self.db.add_supply_chain_edge(a,b,'访谈修订',.73,'访谈记录甲')
        self.db.add_supply_chain_edge(b,a,'反向试验',.37,'反向记录')
        start=perf_counter()
        for i in range(5):out=self.db.upsert_batch_records(DEMO)
        sql="SELECT edge_id,relation_type,dependency_weight,evidence_source FROM rel_supply_chain WHERE upstream_credit_code=? AND downstream_credit_code=?"
        rows=self.c.execute(sql,(a,b)).fetchall()
        count=self.c.execute("SELECT count(*) FROM sys_audit_log WHERE action_type='EDGE_SKIPPED' AND change_detail LIKE '%保留已有%'").fetchone()[0]
        self.record(1,[rows[0][:2]==(eid,'访谈修订'),len(rows)==1,self.c.execute(sql,(b,a)).fetchone()[1]=='反向试验',
            rows[0][2:]==(.73,'访谈记录甲'),count>=5 and out['skipped_edges']>=1],start,rows,count)
    def tiny(self):
        edges=self.t['rel_supply_chain'].head(len(LINKS)).copy()
        edges.upstream_credit_code=[self.ids[i] for i,j in LINKS]
        edges.downstream_credit_code=[self.ids[j] for i,j in LINKS]
        m=self.t['master_view'].head(7).copy()
        m['segment_code']=m.segment_code.iloc[0]
        return dict(self.t,master_view=m,rel_supply_chain=edges)
    def test_cycle(self):
        t=self.tiny()
        a,b,c,d,e,f,g=self.ids[:7]
        start=perf_counter()
        out=analyze(t,[a,f,a],a)
        solo=analyze(t,[a])
        alt=set(out['backup_recommendations'].credit_code)
        self.record(2,[out['direct_codes']=={b,c},out['cascade_codes']=={d,e},out['disrupted_codes']=={a,f} and out['total_impacted_count']==4,
        not analyze(t,[g])['total_impacted_count'],solo['cascade_codes']=={c,d,e} and solo['direct_codes']=={b},alt=={g}],start,len(alt))
    def test_oracle(self):
        ids=self.ids
        n=len(ids)
        A=np.zeros((n,n))
        for r in self.t['rel_supply_chain'].itertuples():
            A[ids.index(r.upstream_credit_code),ids.index(r.downstream_credit_code)]=r.dependency_weight
        def solve(a):
            B=a.T.astype(float)
            B[B.sum(axis=1)==0]=1
            B/=B.sum(axis=1,keepdims=True)
            return np.linalg.solve(np.eye(n)-.85*B.T,np.full(n,.15/n))
        expected=solve(A)
        unweighted=solve(A>0)
        edges=self.t['rel_supply_chain']
        rev=analyze(dict(self.t,rel_supply_chain=edges.iloc[::-1]),SOURCES)
        # All directed shortest paths in a seven-node fixture via simple path enumeration.
        share=np.zeros(7)
        for s in range(7):
            todo=[[s]]
            shortest={}
            while todo:
                route=todo.pop()
                v=route[-1]
                if v!=s:shortest.setdefault(v,[]).append(route)
                todo.extend(route+[w] for u,w in LINKS if u==v and w not in route)
            for group in shortest.values():
                best=[v for v in group if len(v)==min(map(len,group))]
                for v in best:share[v[1:-1]]+=1/len(best)
        bc=analyze(self.tiny())['centrality_table'].set_index('credit_code').loc[ids[:7],'betweenness']
        empty=analyze(dict(self.t,rel_supply_chain=edges.head(0)),SOURCES)
        start=perf_counter()
        out=analyze(self.t,SOURCES)
        def values(o):return o['centrality_table'].set_index('credit_code').loc[ids]
        x=values(out).upstream_pagerank.to_numpy()
        err=max(abs(x-expected))
        self.record(3,[err<.0001,reached(A>0,ids,SOURCES)==out['direct_codes']|out['cascade_codes'],
          max(abs(bc-share/30))<.000051,values(rev).equals(values(out)),max(abs(x-unweighted))>err,empty['total_impacted_count']==0],start,err,max(abs(x-unweighted)),out['total_impacted_count'])
    def test_compile(self):
        out=self.root/'out.html'
        tmp=out.with_suffix('.tmp')
        tmp.write_bytes(b'private note')
        start=perf_counter()
        data=build(out,self.path).read_bytes()
        raw=json.JSONDecoder().raw_decode(data.decode().split('const RAW_DATA = ',1)[1])[0]
        self.c.row_factory=sqlite3.Row
        expected={k:list(map(dict,self.c.execute('SELECT * FROM '+v+(' ORDER BY log_id DESC' if k=='auditLogs' else ' ORDER BY rowid')))) for k,v in TABLES.items()}
        nulls=sum(r['revenue_2025_yi'] is None for r in raw['metrics'])
        pub={x[0] for x in self.c.execute('SELECT credit_code FROM public_enterprise')}
        self.record(4,[all(raw[k]==v for k,v in expected.items()),len(raw['enterprises'])==125,nulls>0 and 'NaN' not in json.dumps(raw['metrics']),
          pub=={r['credit_code'] for r in raw['publicRows']},[len(raw[k]) for k in TABLES]==[len(v) for v in expected.values()],
          tmp.exists() and tmp.read_bytes()==b'private note',data==build(out,self.path).read_bytes()],start,nulls,len(pub))
    def test_reject_bad(self):
        out=self.root/'safe.html'
        orig=build(out,self.path).read_bytes()
        start=perf_counter()
        rejected=[];intact=[]
        changes=[('UPDATE rel_supply_chain SET dependency_weight=? WHERE rowid=1',(x,)) for x in [0,-1,1.01,None]]
        changes+=[('UPDATE rel_supply_chain SET downstream_credit_code=upstream_credit_code WHERE rowid=1',()),
                  ("UPDATE public_enterprise SET product='错配' WHERE rowid=1",())]
        for i,(sql,params) in enumerate(changes):
            bad=self.root/f'{i}.db'
            with closing(sqlite3.connect(bad)) as c:
                self.c.backup(c)
                c.execute(sql,params)
                assert c.total_changes==1
                c.commit()
            candidate=out.with_name(f'prior{i}.html')
            candidate.write_bytes(orig)
            try:build(candidate,bad)
            except ValueError:rejected.append(True)
            else:rejected.append(False)
            intact.append(candidate.read_bytes()==orig)
        self.record(5,[all(rejected[:4]),all(intact),rejected[4],rejected[5],orig==build(out,self.path).read_bytes()],start,rejected)
