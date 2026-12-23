"""Independent R2 checks. Synthetic edge cases only live in memory."""
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH
from services.analytics_engine import (analyze_network_structural_holes_v4 as network,
                                       evaluate_policy_pareto_frontier_v4 as policy)
from test_network_release import SOURCES, LINKS
from test_scenarios import counts


def monotone(seq):
    return all(seq[i] <= seq[j] for i in range(16) for j in range(16) if i | j == j)


class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        f = Path(folder.name) / "scenario.db"
        shutil.copyfile(BACKUP_DB_PATH, f)
        cls.t = EnterpriseDBServiceV4(f, BACKUP_DB_PATH).load_all_tables()
        cls.m = cls.t['master_view']
        cls.edges = cls.t['rel_supply_chain']

    def test_frontier(self):
        for m in (self.m, self.m.query('district=="海淀区"'), self.m.head(0)):
            out = policy(dict(self.t, master_view=m))
            ref = counts(m)
            self.assertTrue(monotone(ref))
            self.assertEqual(out["baseline_seeds"], ref[0])
            self.assertEqual(out["simulated_seeds"], ref[3])
            for r in out['pareto_table'].itertuples():
                i = r.bits
                self.assertEqual(r.qualified_seeds, ref[i])
                gain = sum(ref[j]-ref[0] for j in (1,2,4,8) if i & j)
                self.assertEqual(r.synergy_extra, ref[i]-ref[0]-gain)
                dominated = any(k.bit_count() <= r.lever_count and v >= ref[i]
                                and (k.bit_count() < r.lever_count or v > ref[i])
                                for k,v in enumerate(ref))
                self.assertEqual(r.is_pareto_optimal, not dominated)
        self.assertFalse(monotone([0,1] + [0]*14))

    def test_minimum_superset(self):
        ref = {r.credit_code: counts(self.m.iloc[[i]]) for i,r in enumerate(self.m.itertuples())}
        for i in range(16):
            out = policy(self.t,2,30,*(bool(i&j) for j in (1,2,4,8)))
            self.assertEqual(out['selected_bits'], i)
            for r in out['diagnosis_table'].itertuples():
                eligible = ref[r.credit_code]
                self.assertTrue(monotone(eligible))
                self.assertEqual(r.is_sim_seed, bool(eligible[i]))
                if not any(eligible):
                    self.assertIn(r.minimum_addition, ["待核","现有措施不足"])
                    continue
                # A lever is necessary iff removing it from the full set breaks eligibility.
                need = [c for j,c in enumerate("ABCD") if not i & (1<<j) and not eligible[15-(1<<j)]]
                self.assertEqual(r.minimum_addition, "+".join(need) or "已达标")

    def test_same_name_missing(self):
        m = self.m.head(5).copy().reset_index(drop=True)
        m = m.assign(short_name="同名", highest_tier="专精特新中小企业", founded_year=2020,
                     invention_patents=[30,np.nan,30,30,30], has_municipal_rd_center="否",
                     standards_count=0, rd_personnel_ratio_pct=[60,60,np.nan,10,60])
        out = policy(dict(self.t,master_view=m),2,30,False,False,False,False)
        d = out['diagnosis_table'].set_index('credit_code').loc[m.credit_code]
        self.assertEqual(d.minimum_addition.tolist(),["A+B","待核","待核","现有措施不足","A+B"])
        self.assertEqual(out['pareto_table'].qualified_seeds.max(),2)

    def test_constraint(self):
        ids = self.m.credit_code.tolist()
        a = np.zeros((len(ids),len(ids)))
        for e in self.edges.itertuples():
            a[ids.index(e.upstream_credit_code), ids.index(e.downstream_credit_code)] = e.dependency_weight
        a = a + a.T
        w = a.sum(axis=1)
        p = a / np.where(w, w, 1)[:,None]
        expected = (((p + p @ p)**2)*(a>0)).sum(axis=1)
        got = network(self.t)['centrality_table'].set_index('credit_code').loc[ids].burt_constraint
        np.testing.assert_allclose(got[w>0],expected[w>0],atol=.000051)
        self.assertTrue(got[w==0].isna().all())
        empty = network(dict(self.t,rel_supply_chain=self.edges.head(0)), SOURCES)
        self.assertTrue(empty['centrality_table'].burt_constraint.isna().all())
        self.assertTrue(empty['impact_table'].empty)

    def test_reach(self):
        ids = self.m.credit_code.tolist()
        links = LINKS+[(5,1),(0,3),(5,3)]
        e = self.edges.head(len(links)).copy()
        e.upstream_credit_code = [ids[i] for i,j in links]
        e.downstream_credit_code = [ids[j] for i,j in links]
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        for m,x,sources in [(self.m,self.edges,SOURCES),(self.m.query('district=="海淀区"'),self.edges,SOURCES),
                            (self.m.head(7),e,[ids[5],ids[0],ids[0]])]:
            allowed = set(m.credit_code)
            src = set(sources) & allowed
            rows = [(u,v) for u,v in zip(x.upstream_credit_code,x.downstream_credit_code)
                    if {u,v}<=allowed]
            graph = nx.DiGraph(rows)
            graph.add_nodes_from(allowed)
            db.executescript('DROP TABLE IF EXISTS arc; DROP TABLE IF EXISTS start; CREATE TABLE arc(a,b); CREATE TABLE start(id);')
            db.executemany('INSERT INTO arc VALUES (?,?)',rows)
            db.executemany('INSERT INTO start VALUES (?)',[(k,) for k in src])
            hit = {k for k, in db.execute("""WITH RECURSIVE r(k) AS
                   (SELECT id FROM start UNION SELECT b FROM arc JOIN r ON a=k)
                   SELECT k FROM r EXCEPT SELECT id FROM start""")}
            def run(m,x,s):
                return network(dict(self.t,master_view=m,rel_supply_chain=x),s)
            out = run(m,x,sources)
            table = out['impact_table']
            self.assertEqual(set(table.credit_code),hit)
            self.assertEqual(len(table),len(hit))
            self.assertTrue(table.equals(run(m.iloc[::-1],x.iloc[::-1],sources[::-1])['impact_table']))
            self.assertEqual(out['direct_codes'], {v for u,v in rows if u in src}-src)
            self.assertEqual(out['cascade_codes'], hit-out['direct_codes'])
            for r in table.itertuples():
                paths = [p for s in src if nx.has_path(graph,s,r.credit_code)
                         for p in nx.all_shortest_paths(graph,s,r.credit_code)]
                best = min(paths,key=lambda p:(len(p),p))
                self.assertEqual(r.path_codes.split(" → "),best)
                self.assertEqual(r.steps,len(best)-1)

    def test_tie(self):
        m = self.m.head(6).assign(segment_code="L1-01",invention_patents=5,highest_tier="创新型中小企业")
        source = m.credit_code.iloc[0]
        for rows in [m,m.iloc[::-1]]:
            out = network(dict(self.t,master_view=rows,rel_supply_chain=self.edges.head(0)),[source])
            self.assertEqual(out['backup_recommendations'].credit_code.tolist(),sorted(m.credit_code.iloc[1:])[:3])

