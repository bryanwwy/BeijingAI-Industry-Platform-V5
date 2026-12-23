"""R1 independent references. No simulation records are inserted into the source."""
import json, math, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from time import perf_counter
import numpy as np
import pandas as pd
from services import analytics_engine as eng
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH
from services.analytics_engine import evaluate_weak_links_blas_mc_v4 as weak, evaluate_policy_pareto_frontier_v4 as policy

ROOT=Path(__file__).resolve().parents[1]
axes="S_scale H_high_tier I_innovation C_capital T_topology".split()
def timed(fn):
    t=perf_counter()
    result=fn()
    return result,1000*(perf_counter()-t)
def radar(r):
    # Independent scalar reference, half-up for nonnegative quantities.
    base={'科技型中小企业':54,'创新型中小企业':62,'专精特新中小企业':75,'专精特新“小巨人”企业':88,'制造业单项冠军企业':94,'产业链龙头企业':96}
    nums=(24+10*math.log(1+r.invention_patents)+1.5*r.standards_count,
          22+9.5*math.log(1+r.software_copyrights+r.trademarks_count),1.12*r.rd_personnel_ratio_pct,
          24+13.5*math.log(1+r.gov_bid_count),35+7*r.tech_awards_count)
    return [base[r.highest_tier]]+[min(int(x+.5),cap) for x,cap in zip(nums,(98,96,98,96,96))]

def counts(rows,p=2,d=30):
    # Independently form the sets of levers required for each candidate.
    needs=[]
    for r in rows.itertuples():
        if r.highest_tier not in ['专精特新中小企业','创新型中小企业']:continue
        n=r.invention_patents
        if not (0<r.founded_year<=2024 and n>=p-1 and r.rd_personnel_ratio_pct>=d):continue
        required=set()
        if n<p:required.add(8)
        if r.founded_year==2024:required.add(4)
        if r.highest_tier=='创新型中小企业':
            if n<35:continue
            required.add(4)
        if r.has_municipal_rd_center!='是':
            if n<25:continue
            required.add(1)
        if not r.standards_count>=1:
            if n<20 or r.rd_personnel_ratio_pct<50:continue
            required.add(2)
        needs.append(required)
    return [sum(s<={k for k in (1,2,4,8) if k&b} for s in needs) for b in range(16)]

class Scenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        path=Path(tmp.name)/'models.db'
        shutil.copyfile(BACKUP_DB_PATH,path)
        cls.db=EnterpriseDBServiceV4(path,BACKUP_DB_PATH)
        cls.t=cls.db.load_all_tables()
        cls.m=cls.t['master_view']
        cls.j=json.loads(subprocess.check_output(['node',str(ROOT/'tests/scenarios.cjs'),str(next((ROOT/'standalone_web').glob('*.html')))]))
        print('DOM',json.dumps(cls.j,ensure_ascii=False))
    def grade(self,n,ms,items,*info):
        bits=''.join('1' if v else '0' for v in items)
        print('R1CHECK',n,bits,round(ms,3),*info)
        self.assertEqual(bits,'11111111')
    def sub(self,m):
        return dict(self.t,master_view=m)
    def test_no_automatic_replacements(self):
        self.assertTrue(self.j['stillBlank'])
        self.assertTrue(self.j['noExtras'])
    def test_csv_keeps_locators(self):
        self.assertTrue(self.j['locators'])
    def test_small(self):
        one=weak(self.sub(self.m.head(1)))[0]
        empty=weak(self.sub(self.m.head(0)))
        three=weak(self.sub(self.m[self.m.segment_code.isin(self.m.segment_code.unique()[:3])]))[0]
        (full,_),ms=timed(lambda:weak(self.t))
        self.grade(1,ms,[len(one)==1 and one.segment_code.iloc[0]==self.m.segment_code.iloc[0],
            one.diagnosis_tag.iloc[0]=='样本不足',empty[0].empty and not empty[1],
            len(three)==3 and three.diagnosis_tag.eq('样本不足').all(),
            full.set_index('segment_code').main_count.to_dict()==self.m.segment_code.value_counts().to_dict(),
            ms<200,len(full)==12,self.j['small']=='样本不足'],len(three),len(full))
    def test_weights(self):
        def rejects(w):
            try: weak(self.t,custom_weights=w,mc_trials=1)
            except ValueError:return True
            return False
        w=dict.fromkeys(axes,0.)
        zero=rejects(w)
        w['S_scale']=1.
        t=self.sub(self.m.drop_duplicates('segment_code').head(4))
        t['rel_enterprise_chain']=t['rel_enterprise_chain'].iloc[:0]
        (a,used),ms=timed(lambda:weak(t,custom_weights=w,mc_trials=100))
        b=weak(dict(t,dim_chain_taxonomy=t['dim_chain_taxonomy'].iloc[::-1]),custom_weights=w,mc_trials=100)[0]
        rank=lambda x:x.set_index('segment_code').vuln_rank.to_dict()
        self.grade(2,ms,[zero,a.vuln_rank.eq(1).all(),all(rejects({axes[0]:v}) for v in (-1,np.nan,np.inf)),
             rejects({'scle':1}),used==w and a.ci90_low.eq(50).all() and a.ci90_high.eq(50).all(),ms<100,
             rank(a)==rank(b),self.j['ties']==[1]*4],rank(a),used)
    def test_mc(self):
        # Feed identical external sequences into the matrix routine and a scalar sorting oracle.
        X=[];W=[]
        sample=eng._draw_weights
        def draw(*args):
            W.extend(sample(*args))
            return np.array(W)
        def percentile(x,p,axis):
            X.append(x.copy())
            return np.quantile(x,p/100,axis=axis)
        with patch.object(eng,'_draw_weights',draw),patch.object(eng.np,'percentile',percentile):
            (a,_),ms=timed(lambda:weak(self.t))
        again=weak(self.t)[0]
        other=weak(self.t,seed=27)[0]
        tax=self.t['dim_chain_taxonomy'].segment_code.tolist()
        rows=a.set_index('segment_code').loc[tax]
        # Recover full precision X independently of returned rounded columns via five one-axis runs.
        projected=[]
        for k in axes:
            with patch.object(eng,'_draw_weights',return_value=np.array([[int(v==k) for v in axes]])),patch.object(eng.np,'percentile',percentile):
                weak(self.t,mc_trials=1)
            projected.append(X[-1][:,0])
        vectors=list(zip(*projected))
        weights=np.array(vectors)
        health=1-weights/100
        p=(health+1e-6)/(health+1e-6).sum(0)
        raw=[max(1e-4,1+sum(v*math.log(v,12) for v in col)) for col in p.T]
        point=[sum(x*y for x,y in zip(v,raw))/sum(raw) for v in vectors]
        def reference():
            trials=[[sum(x*y for x,y in zip(v,w)) for v in vectors] for w in W]
            cuts=[sorted(t)[-3] for t in trials]
            return trials,[sum(x>=c-1e-9 for x,c in zip(col,cuts))/10 for col in zip(*trials)]
        (trials,rates),refms=timed(reference)
        import statistics
        limits=[statistics.quantiles(col,n=20,method='inclusive') for col in zip(*trials)]
        err=lambda x,y:max(abs(i-j) for i,j in zip(x,y))
        errors=[err(point,rows.vulnerability_score),err([r[0] for r in limits],rows.ci90_low),err([r[-1] for r in limits],rows.ci90_high),err(rates,rows.mc_top3_prob_pct)]
        self.grade(3,ms,[errors[0]<=.051,max(errors[1:3])<=.051,errors[3]<=.051,a.equals(again),
           np.allclose(trials,X[0].T,atol=1e-10,rtol=0),ms<200,not other.ci90_low.equals(a.ci90_low),
           len(self.j['weak'])==12 and all(abs(rows.loc[k].vulnerability_score-v)<=.051 and abs(rows.loc[k].mc_top3_prob_pct-r)<=.051 for k,v,r in self.j['weak'])],errors,round(refms,3))
    def test_selection(self):
        m=self.m.copy()
        m.loc[:1,'short_name']='同名'
        a,b=m.credit_code[:2]
        pick=getattr(eng,'comparison_codes',lambda frame,preset,chosen=None:frame.loc[frame.credit_code.isin(chosen),'credit_code'].tolist() if chosen is not None else frame[frame.short_name.isin(preset)].credit_code.tolist()[:4] or frame.credit_code.tolist()[:3])
        selected,ms=timed(lambda:pick(m,[],[b]))
        self.grade(4,ms,[selected==[b],pick(m.iloc[1:],[],[a,b])==[b],not pick(m,['同名']),
             pick(m,[],[a,a])==[a],not pick(m,['无此企业']),ms<100,self.j['names'] and self.j['noGuess'],self.j['dedup']])
    def test_missing(self):
        keys='invention_patents standards_count software_copyrights trademarks_count rd_personnel_ratio_pct gov_bid_count tech_awards_count'.split()
        orig=self.m.iloc[0].to_dict()
        zero={**orig,**dict.fromkeys(keys,0)}
        missing=dict(zero,invention_patents=None)
        extreme={**orig,**dict.fromkeys(keys,10**8)}
        f=getattr(eng,'missing_radar_axes',lambda r:[])
        _,ms=timed(lambda:[eng.radar_scores(r) for r in self.m.to_dict('records')])
        eng.radar_scores(missing)
        self.grade(5,ms,[f(missing)==['专利与标准'],not f(zero),missing['invention_patents'] is None,
          eng.radar_scores(extreme)[1:]==[98,96,98,96,96],eng.radar_scores(zero)[1:]==[24,22,0,24,35],ms<100,self.j['pending'],self.j['zero']])
    def test_six(self):
        scores,ms=timed(lambda:{r['credit_code']:eng.radar_scores(r) for r in self.m.to_dict('records')})
        expected={r.credit_code:radar(r) for r in self.m.itertuples()}
        a=self.m.iloc[0].to_dict()
        b=eng.radar_scores(dict(a,rd_personnel_ratio_pct=0))
        change=[i for i,(x,y) in enumerate(zip(b,scores[a['credit_code']])) if x!=y]
        from streamlit.testing.v1 import AppTest
        with patch('services.db_service.EnterpriseDBServiceV4',return_value=self.db):
            ui=AppTest.from_file(str(ROOT/'app.py'),default_timeout=25).run()
            ui.sidebar.radio[0].set_value('模拟研究').run()
            ui.main.radio[0].set_value('重点对比').run()
            selected=lambda:set(next(d.value for d in ui.dataframe if 'credit_code' in d.value.columns).credit_code)
            first=selected()
            ui.main.radio[1].set_value('基座大模型四独角兽').run()
            second=selected()
            ok=not ui.exception and first.isdisjoint(second) and len(first)==len(second)==4 and first|second<=set(scores)
        self.grade(6,ms,[scores==expected and len(scores)==125,np.isfinite(list(scores.values())).all(),change==[3],eng.radar_scores(a)==scores[a['credit_code']],
            len({s[0] for s in scores.values()})==6,ms<100,len(self.j['radar'])==2 and all(expected[k]==v for k,v in self.j['radar'].items()),ok],len(first),len(second))
    def test_policy(self):
        p,ms=timed(lambda:policy(self.t,pol_unicorn_fasttrack=True))
        d=p['diagnosis_table']
        ids=lambda key:set(d.loc[d[key],'credit_code'])
        base,sim=ids('is_base_seed'),ids('is_sim_seed')
        self.grade(7,ms,[len(base)==p['baseline_seeds'],len(sim)==p['simulated_seeds'],sim-base==ids('newly_unlocked'),
            d.is_sim_seed.eq(d.gap_diagnosis.str.contains('全达标')).all(),
            set(d.credit_code)==set(self.m.loc[self.m.highest_tier.isin(eng.TIER_ORDER[:3]),'credit_code']),ms<100,
            policy(self.t,pol_rd_center=False,pol_std_channel=False)['delta_unlocked']==0,
            self.j.get('off')==0 and self.j.get('on')==8],len(d),len(base),len(sim))
    def test_boundary(self):
        m=self.m.head(5).copy()
        m['highest_tier']='专精特新中小企业'
        m['has_municipal_rd_center']='是'
        m['standards_count']=1
        m['invention_patents']=[None,2,2,2,2]
        m['founded_year']=[2023,2023,None,2023,2023]
        m['rd_personnel_ratio_pct']=[30,None,30,30,29.99]
        empty,ms=timed(lambda:policy(self.sub(m.head(0))))
        def check(row,**args):
            try:return policy(self.sub(m.iloc[[row]]),**args)['diagnosis_table'].iloc[0]
            except (ValueError,TypeError):return None
        a=check(0,min_patents=1,pol_ip_precheck=True)
        b=check(1,min_rd_pct=0)
        c=check(2)
        self.grade(8,ms,[a is not None and not a.is_sim_seed,b is not None and c is not None and not b.is_sim_seed and not c.is_sim_seed,
            check(3).is_sim_seed,not check(4).is_sim_seed,empty['diagnosis_table'].empty and empty['pareto_table'].query('is_pareto_optimal').bits.tolist()==[0],ms<100,
            a is not None and pd.isna(a.invention_patents) and '待核' in a.gap_diagnosis and pd.isna(b.rd_personnel_ratio_pct) and '待核' in b.gap_diagnosis,self.j['unknown']])
    def test_combos(self):
        p,ms=timed(lambda:policy(self.t,pol_unicorn_fasttrack=True))
        q=p['pareto_table'].sort_values('bits')
        c=counts(self.m)
        good=[not any((j.bit_count()<=i.bit_count() and y>=x) and (j.bit_count()<i.bit_count() or y>x) for j,y in enumerate(c)) for i,x in enumerate(c)]
        synergy=[v-c[0]-sum(c[k]-c[0] for k in (1,2,4,8) if i&k) for i,v in enumerate(c)]
        m=self.m.copy()
        m.loc[:3,'invention_patents']=[19,20,24,25]
        m.loc[:3,'highest_tier']='专精特新中小企业'
        m.loc[:3,'rd_personnel_ratio_pct']=50
        m.loc[:3,'has_municipal_rd_center']='否'
        m.loc[:3,'standards_count']=0
        self.grade(9,ms,[q.qualified_seeds.tolist()==c,q.is_pareto_optimal.tolist()==good,q.synergy_extra.tolist()==synergy,
          p.get('selected_synergy')==synergy[7] and policy(self.t).get('selected_synergy')==synergy[3],
          all(policy(self.sub(m),min_patents=k,min_rd_pct=d)['pareto_table'].sort_values('bits').qualified_seeds.tolist()==counts(m,k,d) for k,d in [(2,30),(40,60)]),
          ms<100,self.j['combos']==c,self.j.get('back')==synergy[7] and self.j.get('off')==0],c,synergy)
