import unittest,json
from dataclasses import replace
from pathlib import Path
from itertools import product
from services.public_research import VERIFIED,partnerships,public_structure,min_lq


class RealSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=json.loads((Path(__file__).resolve().parents[1]/"data/disclosures.json").read_text())

    def test_cooperation_not_implicit(self):
        events=partnerships(self.rows,self.rows)
        self.assertEqual([e["category"] for e in events],["联合方案","框架协议","联合发布","模型上架","生态入驻","芯片适配"])
        e=VERIFIED[0]
        selected=[r for r in self.rows if r['credit_code'] in (e.left,e.right)]
        self.assertEqual(partnerships(self.rows,selected),events[:1])
        self.assertEqual(partnerships(self.rows,selected[:1]),[])
        for candidate in [replace(e,left=e.right), replace(e,source=VERIFIED[1].source),
                          replace(e,left=e.right,right=e.left),replace(e,category='采购')]:
            with self.assertRaises(ValueError):
                partnerships(self.rows,self.rows,[candidate])
        with self.assertRaises(ValueError):
            partnerships([dict(r,enterprise_name="近似公司") if r["credit_code"]==e.left else r
                          for r in self.rows], self.rows)

    def test_independent_full_removal(self):
        for rows in [self.rows,[r for r in self.rows if r['proof_kind']=='产品与服务'],
                     self.rows[::2],self.rows[10:80]]:
            result=public_structure(rows)
            def tally(group,d,s):
                x=sum(r['district']==d and r['segment_code']==s for r in group)
                a=sum(r['district']==d for r in group)
                b=sum(r['segment_code']==s for r in group)
                return x,a,b,(x/a)/(b/len(group))
            keys={(v['district'],v['segment']) for v in result['poles']}
            districts={r['district'] for r in rows}
            segs={r['segment_code'] for r in rows}
            for d,s in product(districts,segs):
                x,a,b,lq=tally(rows,d,s)
                self.assertEqual((d,s) in keys, x>=3 and min(a,b)>=5 and lq>=1.25)
                if (d,s) in keys:
                    v=next(p for p in result['poles'] if (p['district'],p['segment'])==(d,s))
                    self.assertAlmostEqual(v['lq'],lq)
                    self.assertAlmostEqual(v['floor'],min(tally(rows[:i]+rows[i+1:],d,s)[3] for i in range(len(rows))))
            for v in result['concentration']:
                ds=[r['district'] for r in rows if r['segment_code']==v['segment']]
                self.assertAlmostEqual(v['hhi'],sum(a==b for a,b in product(ds,repeat=2))/len(ds)**2)

    def test_stability_and_small_scopes(self):
        self.assertFalse(public_structure([])['poles'])
        for key in ('segment_code','district'):
            one=[r for r in self.rows if r[key]==self.rows[0][key]]
            self.assertFalse(public_structure(one)['poles'])
            if key=='district':self.assertFalse(public_structure(one)['concentration'])
        self.assertEqual(public_structure(self.rows),public_structure(self.rows[::-1]))
        with self.assertRaises(ValueError):
            public_structure(self.rows+self.rows[:1])
        self.assertAlmostEqual(min_lq(10,5,5,5),9/5)
