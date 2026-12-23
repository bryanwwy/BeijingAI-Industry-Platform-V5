"""Three cumulative contracts per module, isolated from the working database."""

from pathlib import Path
from io import BytesIO
import os, tempfile, unittest, shutil, json, sqlite3, math, zipfile
from contextlib import closing
from docx import Document
from scripts.build_standalone_html import snapshot, build, strict, ROOT, OUT
from services.db_service import EnterpriseDBServiceV4, checked, parse_rfc4180_csv, BACKUP_DB_PATH
from services.evidence import read_public, annotate
from services.analytics_engine import (
    scope_tables,
    compute_spatial_lq_hhi_v4,
    compute_global_kpis_v4,
    evaluate_policy_pareto_frontier_v4,
    evaluate_weak_links_blas_mc_v4,
    analyze_network_structural_holes_v4,
    HIGH_TIERS,
)
from services.report_exporter import detect_font, generate_diagnosis_report_v4_docx, FONT_PATHS
from services.llm_tagger import tag_enterprise_chain, SEGMENT_KEYWORDS
import pandas as pd
import numpy as np
import networkx as nx

# 1..15. Individual tests can be rerun with AC_CASE.
CASES = [
    (False, None, None),
    (True, None, None),
    (False, "海淀区", None),
    (False, None, "关键技术层"),
    (True, None, "基础支撑层"),
    (False, "朝阳区", None),
    (False, "海淀区", "基础支撑层"),
    (True, "海淀区", "行业应用层"),
    (True, "海淀区", "关键技术层"),
    (False, "经开区", None),
    (False, "东城区", None),
    (False, "西城区", None),
    (False, None, None),
    (True, None, None),
    (False, "海淀区", None),
]
DEMO = parse_rfc4180_csv(next((ROOT / "data").glob("增量*.csv")).read_text(encoding="utf-8-sig"))[0]


class AC(unittest.TestCase):
    def setUp(self):
        self.case = int(os.getenv("AC_CASE", "1"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db.sqlite"
        shutil.copyfile(BACKUP_DB_PATH, self.path)
        self.db = EnterpriseDBServiceV4(self.path, BACKUP_DB_PATH)
        if self.case >= 13:
            self.db.upsert_batch_records(DEMO)
        self.t = self.db.load_all_tables()
        sme, d, l = CASES[self.case - 1]
        self.filters = dict(pure_sme_only=sme, districts=[d] if d else None, layers=[l] if l else None)
        self.x = scope_tables(self.t, **self.filters)
        self.m = self.x["master_view"]
        self.ids = set(self.m.credit_code)
        self.cc = self.m.credit_code.iloc[0]

    def public(self):
        with closing(self.db._connect()) as c:
            return read_public(c)

    def test_01_公开披露(self):
        p = self.public()
        self.assertEqual(len(p), len({checked(r["credit_code"]) for r in p}))
        self.assertGreaterEqual(len(set(q for r in p for q in r["qualifications"])), 4)
        self.assertTrue(
            all(
                r["source"].startswith("https://") and r["period"] and r["segment_code"] in SEGMENT_KEYWORDS
                for r in p
            )
        )
        if self.case >= 2:
            row = p[self.case % len(p)]
            annotate(self.db, row["credit_code"], "复核", "L3-01")
            after = self.public()[self.case % len(p)]
            self.assertEqual(after["tags"], "复核")
            self.assertEqual(after["qualifications"], row["qualifications"])
            self.db.reset_to_baseline()
            self.assertEqual(self.public()[self.case % len(p)]["tags"], "复核")
        if self.case >= 3:
            with self.assertRaises(ValueError):
                annotate(self.db, "bad", "abc", "L1-01")
            self.assertEqual(len(self.db.load_all_tables()["master_view"]), 125)

    def test_02_增量治理(self):
        res = self.db.upsert_batch_records(DEMO)
        self.assertEqual(res["total_enterprises"], 128)
        self.assertEqual(res["inserted"], 3 if self.case <= 12 else 0)
        for _ in range(self.case // 2):
            self.db.upsert_batch_records(DEMO)
        y = self.db.load_all_tables()
        self.assertEqual(len(y["rel_supply_chain"]), 173)
        self.assertEqual(len(y["fact_qualification"]), 351)
        self.assertTrue(y["master_view"].credit_code.is_unique)
        self.assertFalse(y["master_view"].revenue_2025_yi.notna().any())
        if self.case >= 2:
            bad = [dict(DEMO[0], invention_patents=v) for v in ["-1", "nan", "5.2", "inf"]]
            self.assertEqual(self.db.upsert_batch_records(bad)["rejected_count"], 4)
        if self.case >= 3:
            with closing(self.db._connect()) as c:
                self.assertEqual(c.execute("pragma foreign_key_check").fetchall(), [])
                self.assertEqual(c.execute("pragma integrity_check").fetchone()[0], "ok")
                self.assertEqual(c.execute("pragma journal_mode").fetchone()[0], "wal")
        if self.case >= 7:
            from services.analytics_engine import changes

            if self.case <= 12:
                delta = changes(self.t["master_view"], y["master_view"])
                self.assertEqual(delta["信用代码"].nunique(), 4)
                self.assertEqual((delta["变化项"] == "进入样本").sum(), 3)
            csv = "统一社会信用代码,企业法定全称\r\n" + self.cc + ',"甲,乙\n公司"'
            self.assertEqual(parse_rfc4180_csv(csv)[0][0]["enterprise_name"], "甲,乙\n公司")
            self.assertTrue(parse_rfc4180_csv(csv[:-1])[1])

    def test_03_分类标签(self):
        self.assertEqual(self.db.batch_append_custom_tag([self.cc] * 2, "AC"), 1)
        self.assertEqual(self.db.batch_append_custom_tag([self.cc], "AC"), 0)
        r = self.m.iloc[0]
        self.db.update_enterprise_classification_and_metrics(
            self.cc, r.highest_tier, "L2-03", 30 + self.case, 51, "是", "跟踪"
        )
        y = self.db.load_all_tables()
        e = y["master_view"].set_index("credit_code").loc[self.cc]
        self.assertEqual(
            (e.segment_code, e.invention_patents, e.custom_tags), ("L2-03", 30 + self.case, "跟踪")
        )
        self.assertEqual(y["sys_audit_log"].iloc[0].action_type, "PROFILE_EDIT")
        if self.case >= 2:
            with self.assertRaises(ValueError):
                self.db.batch_append_custom_tag([self.cc, "bad"], "撤销")
            self.assertNotIn(
                "撤销",
                self.db.load_all_tables()["master_view"].set_index("credit_code").loc[self.cc].custom_tags,
            )
        if self.case >= 3:
            self.assertTrue(tag_enterprise_chain("", "")["needs_review"])
            self.assertTrue(tag_enterprise_chain("智能芯片、医疗大模型", "")["needs_review"])
            self.db.upsert_batch_records(DEMO)
            q = self.db.load_all_tables()["master_view"].query("llm_confidence < 0.85").iloc[0]
            self.db.confirm_chain_review(q.map_id, "L3-02")
            self.assertEqual(
                self.db.load_all_tables()["master_view"]
                .set_index("credit_code")
                .loc[q.credit_code]
                .segment_code,
                "L3-02",
            )

    def test_04_分布集聚(self):
        k = compute_global_kpis_v4(self.t, **self.filters)
        sp = compute_spatial_lq_hhi_v4(self.x)
        self.assertEqual(k["total_enterprises"], len(self.ids))
        self.assertEqual(k["total_supply_edges"], len(self.x["rel_supply_chain"]))
        self.assertEqual(k["total_qualifications"], len(self.x["fact_qualification"]))
        self.assertEqual(int(sp["count_matrix"].values.sum()), len(self.m))
        self.assertEqual(self.m.highest_tier.value_counts().sum(), len(self.ids))
        if self.case >= 2:
            for r in sp["hhi_table"].itertuples():
                sub = self.m[self.m.segment_code == r.segment_code]
                self.assertAlmostEqual(
                    r.spatial_hhi,
                    sum((n / max(1, len(sub))) ** 2 for n in sub.district.value_counts()),
                    delta=0.00051,
                )
        if self.case >= 3:
            for pole in sp["poles"]:
                n = (self.m.district == pole["district"]).sum()
                m = (self.m.segment_name == pole["segment_name"]).sum()
                self.assertAlmostEqual(pole["lq"], pole["count"] * len(self.ids) / (m * n), delta=0.0051)

    def test_05_薄弱环节(self):
        a, w = evaluate_weak_links_blas_mc_v4(self.t, **self.filters)
        self.assertEqual(a.main_count.sum(), len(self.ids))
        self.assertTrue(a.vulnerability_score.between(0, 100).all())
        self.assertTrue((a.ci90_low <= a.ci90_high).all())
        self.assertAlmostEqual(sum(w.values()), 1, delta=0.003)
        if self.case >= 2:
            b, _ = evaluate_weak_links_blas_mc_v4(self.x)
            pd.testing.assert_frame_equal(a, b)
        if self.case >= 3:
            b, _ = evaluate_weak_links_blas_mc_v4(self.t, districts=["不存在"])
            self.assertTrue(b.empty)
            self.assertTrue((a.loc[a.main_count < 3, "diagnosis_tag"] == "样本不足").all())
        if self.case >= 6:
            b, _ = evaluate_weak_links_blas_mc_v4(
                self.x, custom_weights={"I_innovation": 0.5}, mc_trials=100 * self.case
            )
            self.assertTrue(b.mc_top3_prob_pct.between(0, 100).all())

    def test_06_重点对比(self):
        from services.analytics_engine import radar_scores

        selection = self.m.head(4)
        for _, r in selection.iterrows():
            scores = radar_scores(r)
            self.assertEqual(len(scores), 6)
            self.assertTrue(all(0 <= v <= 100 for v in scores))
            self.assertEqual(
                scores[2],
                min(96, math.floor(22.5 + math.log1p(r.software_copyrights + r.trademarks_count) * 9.5)),
            )
        self.assertLessEqual(len(selection), 4)
        self.assertTrue(set(selection.credit_code) <= self.ids)
        for key in [
            "highest_tier",
            "invention_patents",
            "software_copyrights",
            "rd_personnel_ratio_pct",
            "gov_bid_count",
            "tech_awards_count",
        ]:
            self.assertTrue(selection[key].notna().all())
        if self.case >= 2:
            self.assertTrue(selection.credit_code.is_unique)
            self.assertTrue(selection.rd_personnel_ratio_pct.between(0, 100).all())
        if self.case >= 3:
            master = self.t["master_view"].set_index("credit_code")
            for r in selection.itertuples():
                self.assertEqual(r.invention_patents, master.loc[r.credit_code, "invention_patents"])

    def test_07_政策情景(self):
        p = evaluate_policy_pareto_frontier_v4(self.t, **self.filters, min_patents=self.case + 1)
        q = p["pareto_table"]
        self.assertEqual(len(q), 16)
        self.assertEqual(p["total_candidates"], sum(~self.m.highest_tier.isin(HIGH_TIERS)))
        self.assertTrue(set(p["diagnosis_table"].credit_code) <= self.ids)
        self.assertEqual(p["simulated_seeds"], p["diagnosis_table"].is_sim_seed.sum())
        if self.case >= 2:
            for r in q.itertuples():
                dominates = any(
                    b.lever_count <= r.lever_count
                    and b.qualified_seeds >= r.qualified_seeds
                    and (b.lever_count < r.lever_count or b.qualified_seeds > r.qualified_seeds)
                    for b in q.itertuples()
                )
                self.assertEqual(bool(r.is_pareto_optimal), not dominates)
        if self.case >= 3:
            empty = evaluate_policy_pareto_frontier_v4(self.t, districts=["无"])
            self.assertEqual(empty["simulated_seeds"], 0)
            self.assertEqual(empty["pareto_table"].is_pareto_optimal.sum(), 1)

    def test_08_供应网络(self):
        sources = list(self.m.credit_code.head(2))
        n = analyze_network_structural_holes_v4(self.x, sources, self.cc)
        g = n["graph"]
        if self.case >= 13:
            from services.analytics_engine import reverse_pagerank

            pr = reverse_pagerank(g)
            self.assertAlmostEqual(sum(pr.values()), 1, places=9)
            # Independent dense reference for small test cohorts only.
            mat = nx.to_numpy_array(g.reverse(), nodelist=list(g), weight="weight")
            sums = mat.sum(axis=1)
            mat[sums == 0, :] = 1
            mat = mat / mat.sum(axis=1)[:, None]
            ref = np.full(len(g), 1 / len(g))
            for _ in range(100):
                nxt = 0.85 * ref @ mat + 0.15 / len(g)
                if np.abs(nxt - ref).sum() < len(g) * 1e-6:
                    break
                ref = nxt
            np.testing.assert_allclose(list(pr.values()), nxt, atol=1e-10)
        self.assertEqual(set(g), self.ids)
        self.assertEqual(g.number_of_edges(), len(self.x["rel_supply_chain"]))
        self.assertFalse(n["direct_codes"] & n["cascade_codes"])
        self.assertTrue(n["ego_nodes"] <= self.ids)
        if self.case >= 2:
            hits = set().union(*(nx.descendants(g, s) for s in sources)) - set(sources)
            self.assertEqual(hits, n["direct_codes"] | n["cascade_codes"])
        if self.case >= 3:
            e = self.t["rel_supply_chain"].iloc[self.case]
            pair = (e.upstream_credit_code, e.downstream_credit_code)
            self.assertEqual(self.db.add_supply_chain_edge(*pair, "核对"), e.edge_id)
            with self.assertRaises(ValueError):
                self.db.add_supply_chain_edge(self.cc, self.cc, "坏边")
            self.assertTrue(n["centrality_table"].chokepoint_score.between(0, 100).all())

    def test_09_同步与导出(self):
        d = snapshot(self.path)
        self.assertEqual(len(d["enterprises"]), len(self.t["master_view"]))
        self.assertNotIn("</script>", strict({"x": "</script>"}))
        with self.assertRaises(ValueError):
            strict([math.nan])
        out = build(self.path.with_suffix(".html"), self.path)
        html = out.read_text(encoding="utf8")
        self.assertIn(strict(d), html)
        self.assertNotIn("<script src", html)
        self.assertTrue(any("msyh" in p for p in FONT_PATHS) and any("PingFang" in p for p in FONT_PATHS))
        self.assertIsNone(detect_font([]))
        if self.case >= 10:
            with closing(self.db._connect()) as conn, conn:
                conn.execute("DELETE FROM rel_enterprise_chain WHERE credit_code=?", (self.cc,))
            with self.assertRaises(ValueError):
                build(out, self.path)
            self.assertEqual(out.read_text(encoding="utf8"), html)
        if self.case % 3 == 0:
            data = generate_diagnosis_report_v4_docx(self.x, scope="测试范围")
            doc = Document(BytesIO(data))
            self.assertEqual(len(doc.inline_shapes), 3)
            self.assertIn("测试范围", doc.paragraphs[2].text)
            self.assertIn(f"筛选后 {len(self.ids)} 家", doc.paragraphs[2].text)
            self.assertIsNone(zipfile.ZipFile(BytesIO(data)).testzip())
