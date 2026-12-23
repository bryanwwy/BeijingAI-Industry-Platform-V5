"""Unit & integration tests for M1–M5 province/municipality-scale technical chain."""
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.actor_critic_gate import (
    ActorReport,
    CriticFinding,
    DimensionEval,
    evaluate_critic,
    evaluate_dynamic_critic,
    record_dynamic_round,
    record_round,
    summarize_dynamic_ledger,
    summarize_ledger,
)
from services.db_service import DEFAULT_DB_PATH, GB32100_CHARSET, GB32100_WEIGHTS
from services.evidence import read_public
from services.platform_api import ProvincialServiceGateway, mask_credit_code
from services.public_sixdim import public_sixdim
from services.scale_analytics import (
    AhoCorasickChainTagger,
    compute_adaptive_supply_centrality,
    compute_policy_shapley,
    compute_vectorized_lq_hhi,
    simulate_provincial_shock_cascade,
    solve_adaptive_policy_pareto,
)
from services.scale_ingestion import (
    EntityResolver,
    IngestPipelineManifest,
    detect_branch_entity,
    detect_schema_drift,
    normalize_region_name,
    parse_gb32100_region,
    resolve_entity_merge,
    stream_ingest_csv,
    stream_ingest_jsonl,
)
from services.scale_storage import SQLiteScaleStore, export_postgresql_ddl
from services.temporal_attention import (
    ProvincialCandidateIndex,
    cold_start_recommend,
    evaluate_recommender_replay,
    export_sequence_tensor,
    recommend_provincial_dynamic,
)


def _cc(div6: str, seq: int) -> str:
    body = f"91{div6}MF{seq:07d}"
    s = sum(GB32100_CHARSET.index(body[i]) * GB32100_WEIGHTS[i] for i in range(17))
    return body + GB32100_CHARSET[(31 - (s % 31)) % 31]


class TestProvincialScalePipeline(unittest.TestCase):
    def test_m1_nationwide_division_and_normalization(self):
        bj = parse_gb32100_region(_cc("110400", 1))
        sz = parse_gb32100_region(_cc("440305", 2))
        su = parse_gb32100_region(_cc("320571", 3))
        bad = parse_gb32100_region(_cc("990101", 4))
        self.assertEqual((bj["province_name"], bj["district_name"]), ("北京市", "经开区"))
        self.assertEqual((sz["province_name"], sz["district_name"]), ("广东省", "南山区"))
        self.assertEqual((su["province_name"], su["district_name"]), ("江苏省", "苏州工业园区"))
        self.assertFalse(bad["known_province"])
        self.assertEqual(normalize_region_name("苏州市"), "苏州市")
        self.assertEqual(normalize_region_name("东莞市"), "东莞市")
        self.assertEqual(normalize_region_name("经济技术开发区"), "经开区")
        self.assertEqual(normalize_region_name("海淀"), "海淀区")

    def test_m1_streaming_csv_jsonl_lineage_and_resolver(self):
        c1, c2 = _cc("440305", 11), _cc("310115", 12)
        # BOM + duplicate header must raise ValueError
        with self.assertRaises(ValueError):
            list(stream_ingest_csv(io.StringIO(f"\ufeffcredit_code, credit_code \n{c1},{c1}\n")))

        csv_txt = (
            "credit_code,enterprise_name,district,revenue_yi\n"
            f"{c1},深圳跨区测试有限公司,海淀区,99.0\n"
            f"INVALID_CODE,非法代码公司,南山区,1.0\n"
            f"{c2},上海浦东算力有限公司,浦东新区,12.0\n"
        )
        chunks = list(stream_ingest_csv(io.StringIO(csv_txt), source_name="企业官网/公开年报", chunk_size=2))
        valids = [r for ch in chunks for r in ch.valid_records]
        rejs = [r for ch in chunks for r in ch.rejected_records]
        self.assertEqual(len(valids), 2)
        self.assertEqual(len(rejs), 1)
        self.assertTrue(valids[0]["division_mismatch"])
        self.assertTrue(all(r["revenue_yi"] is None for r in valids))

        # JSONL dead-letter + idempotency
        jl = json.dumps({"credit_code": c1, "enterprise_name": "深圳智算有限公司", "revenue_yi": 5.5}, ensure_ascii=False) + "\n{bad\n"
        j1 = list(stream_ingest_jsonl(io.StringIO(jl), source_name="上市定期报告"))
        self.assertEqual(len(j1[0].valid_records), 1)
        self.assertEqual(j1[0].valid_records[0]["revenue_yi"], 5.5)
        self.assertEqual(len(j1[0].rejected_records), 1)
        j2 = list(stream_ingest_jsonl(io.StringIO(jl), source_name="上市定期报告", seen_batch_digests={j1[0].source_digest}))
        self.assertEqual(j2, [])

        # EntityResolver stale bigram cleanup & city-prefix alias
        res = EntityResolver()
        res.add(c1, "面壁智能科技（北京）有限责任公司")
        m = res.resolve("北京面壁智能科技有限公司")
        self.assertIn(m["status"], ("EXACT_NORM_NAME", "FUZZY_REVIEW_REQUIRED"))
        res.add(c1, "完全无关的新名字云计算有限公司")
        self.assertEqual(res.resolve("面壁智能科技（北京）有限责任公司")["status"], "UNMATCHED")

        # Field lineage merge protects higher-trust fields and blocks revenue fabrication
        merged, _, conflicts = resolve_entity_merge(
            {"enterprise_name": "权威全称", "revenue_yi": 10.0},
            {"enterprise_name": "低信全称", "revenue_yi": 999.0},
            incoming_source="外部抓取/未核",
            existing_lineage={"enterprise_name": "市场监管/工商登记", "revenue_yi": "上市定期报告"},
        )
        self.assertEqual(merged["enterprise_name"], "权威全称")
        self.assertEqual(merged["revenue_yi"], 10.0)
        self.assertGreaterEqual(len(conflicts), 2)

    def test_m2_scale_storage_fts5_keyset_panel_and_bridge(self):
        with tempfile.TemporaryDirectory() as td:
            store = SQLiteScaleStore(Path(td) / "scale.db")
            with sqlite3.connect(DEFAULT_DB_PATH) as conn:
                pub_rows = read_public(conn)
            sixdim = public_sixdim(pub_rows)
            br = store.sync_from_public_rows(pub_rows, sixdim, period_id="2026Q4")
            self.assertEqual(br["upserted"], len(pub_rows))
            self.assertEqual(store.fts_row_count(), len(pub_rows))

            # CJK trigram FTS5 search (>=3 chars) and short 2-char search
            r_long = store.query_enterprises_page(q="摩尔线程", include_total=True)
            self.assertEqual(r_long["search_mode"], "fts5_trigram")
            self.assertEqual(r_long["exact_total"], 1)
            r_short = store.query_enterprises_page(q="芯片", limit=10)
            self.assertEqual(r_short["search_mode"], "short_term_like")
            self.assertGreaterEqual(r_short["count"], 1)

            # Keyset pagination ordering
            p1 = store.query_enterprises_page(province_code="11", limit=10)
            p2 = store.query_enterprises_page(province_code="11", cursor=p1["next_cursor"], limit=10)
            self.assertEqual(p1["count"], 10)
            self.assertLess(p1["items"][-1]["credit_code"], p2["items"][0]["credit_code"])

            # Longitudinal panel series
            series = store.get_enterprise_panel_series(pub_rows[0]["credit_code"])
            self.assertEqual(len(series), 1)
            self.assertEqual(series[0]["period_id"], "2026Q4")

            # PostgreSQL 16 provincial partition DDL
            pg_ddl = export_postgresql_ddl()
            self.assertIn("PARTITION BY LIST (province_code)", pg_ddl)
            self.assertIn("gin_trgm_ops", pg_ddl)

    def test_m3_aho_corasick_vectorized_lq_adaptive_graph_and_pareto(self):
        tagger = AhoCorasickChainTagger()
        t_gpu = tagger.tag_one("摩尔线程", "全功能GPU与夸娥智算集群")
        t_none = tagger.tag_one("普通商贸", "百货批发")
        self.assertEqual(t_gpu["segment_code"], "L1-01")
        self.assertTrue(t_none["needs_human_review"])

        lq = compute_vectorized_lq_hhi(
            ["海淀区", "海淀区", "南山区", "浦东新区", "西湖区"],
            ["L1-01", "L1-01", "L1-01", "L2-01", "L2-01"],
        )
        self.assertEqual(lq["total"], 5)
        self.assertIn("leave_one_out", lq["hhi"][0])

        nodes = [f"N{i}" for i in range(12)]
        edges = [(f"N{i}", f"N{(i + 1) % 12}", 1.0) for i in range(12)]
        g_ex = compute_adaptive_supply_centrality(nodes, edges, exact_threshold=50)
        g_sp = compute_adaptive_supply_centrality(nodes, edges, exact_threshold=5, pivot_k=6)
        self.assertEqual(g_ex["algorithm_mode"], "exact_full_graph")
        self.assertEqual(g_sp["algorithm_mode"], "adaptive_sparse_brandes_k")

        p4 = solve_adaptive_policy_pareto(["A", "B", "C", "D"], lambda b: (sum(b) * 10, sum(b) * 15 + (40 if b[0] and b[2] else 0)))
        self.assertEqual(p4["solver_mode"], "exact_pareto_enumeration")
        self.assertEqual(p4["evaluated"], 16)
        p15 = solve_adaptive_policy_pareto([f"P{i}" for i in range(15)], lambda b: (sum(b) * 5, sum(b) * 12), max_budget=30)
        self.assertEqual(p15["solver_mode"], "adaptive_beam_pareto_local_search")
        json.dumps(p15, allow_nan=False)

    def test_m4_temporal_attention_province_partition_and_pool_isolation(self):
        c_bj = _cc("110108", 301)
        c_sc = _cc("510109", 302)
        c_gd = _cc("440305", 303)
        idx = ProvincialCandidateIndex()
        idx.add_records([{"credit_code": c_bj, "enterprise_name": "北京GPU龙头", "district": "海淀区", "segment_code": "L1-01", "terms": ["GPU", "芯片"]}], pool="verified_public")
        # Attempting to add verified public code into pending_lead MUST be blocked
        idx.add_records([{"credit_code": c_bj, "enterprise_name": "重复注入", "district": "海淀区", "segment_code": "L1-01", "terms": ["GPU"]}], pool="pending_lead")
        idx.add_records([
            {"credit_code": c_sc, "enterprise_name": "成都GPU待核", "district": "成都高新区", "segment_code": "L1-01", "terms": ["GPU", "芯片"], "delta_patents": 8},
            {"credit_code": c_gd, "enterprise_name": "深圳医疗待核", "district": "南山区", "segment_code": "L3-02", "terms": ["医学影像", "医疗"]},
        ], pool="pending_lead")
        res = recommend_provincial_dynamic(
            [{"credit_code": c_bj, "action": "star"}, {"credit_code": c_gd, "action": "dismiss"}],
            idx,
            province_code="51",
        )
        self.assertEqual(len(res["pending_recs"]), 1)
        self.assertEqual(res["pending_recs"][0]["credit_code"], c_sc)
        self.assertTrue(all(r["credit_code"] != c_bj for r in res["pending_recs"]))
        tensor = export_sequence_tensor([{"credit_code": c_bj, "action": "star"}], idx)
        self.assertEqual(tensor["shape"][0], 1)

    def test_m5_gateway_rbac_masking_rate_limit_and_ac_gate(self):
        with tempfile.TemporaryDirectory() as td:
            store = SQLiteScaleStore(Path(td) / "api.db")
            c1 = _cc("440305", 401)
            store.bulk_upsert_enterprises([{"credit_code": c1, "enterprise_name": "深圳智算网关测试有限公司", "product": "AI推理芯片"}])
            gw = ProvincialServiceGateway(store, rate_limit_per_min=20)
            self.assertEqual(gw.handle_request("POST", "/v1/ingest/csv", role="public_viewer")[0], 403)
            st, body = gw.handle_request("GET", f"/v1/enterprises/{c1}/profile360", role="public_viewer")
            self.assertEqual(st, 200)
            self.assertEqual(body["profile"]["credit_code"], mask_credit_code(c1))
            self.assertNotIn("lineage_json", body["profile"])

            # Actor-Critic gate ledger test
            ledger = Path(td) / "ac.jsonl"
            for r in (1, 2, 3):
                score, passed, findings, metrics = evaluate_critic([lambda: ([], {"ok": 1})])
                act = ActorReport("A", "ok", score, r >= 3)
                record_round(ledger, 1, "F1", r, act, score, passed, findings, metrics)
            s = summarize_ledger(ledger)
            self.assertTrue(s["all_accepted"])

    def test_dynamic_tier2_tier3_upgrades_across_m1_to_m5(self):
        # M1 Tier 2/3: schema drift, dead-letter manifest, alias, branch isolation, bounded dedup
        drift = detect_schema_drift(["统一信用码", "公司全称", "所属区县"])
        self.assertTrue(drift["compatible"])
        c1, c2 = _cc("440305", 901), _cc("110108", 902)
        man = IngestPipelineManifest("广东省工信厅")
        for ch in stream_ingest_csv(
            io.StringIO(f"统一信用码,公司全称,所属区县\n{c1},深圳测试有限公司,南山区\nBAD,坏行,南山区\n"),
            max_seen_window=100,
        ):
            man.record_chunk(ch)
        self.assertEqual((man.valid_total, man.rejected_total), (1, 1))
        self.assertIn("BAD", man.export_dead_letter_csv())
        er = EntityResolver()
        er.add(c2, "北京智谱华章科技有限公司")
        er.register_alias(c2, "智谱AI")
        self.assertEqual(er.resolve("智谱AI")["status"], "EXACT_ALIAS")
        self.assertTrue(detect_branch_entity("北京智谱华章科技有限公司上海分公司")["is_branch"])
        self.assertEqual(er.resolve("北京智谱华章科技有限公司上海分公司")["status"], "BRANCH_REVIEW_REQUIRED")

        # M2 Tier 2/3: panel delta, sortable keyset pagination, diagnostics, hot backup
        with tempfile.TemporaryDirectory() as td:
            st = SQLiteScaleStore(Path(td) / "t23.db")
            st.bulk_upsert_enterprises([
                {"credit_code": c1, "enterprise_name": "深圳GPU", "district": "南山区", "segment_code": "L1-01", "invention_patents": 30},
                {"credit_code": c2, "enterprise_name": "北京大模型", "district": "海淀区", "segment_code": "L2-01", "invention_patents": 10},
            ])
            st.append_panel_snapshot("2026Q1", [{"credit_code": c2, "district": "海淀区", "segment_code": "L2-01", "highest_tier": "专精特新中小企业", "invention_patents": 10}])
            st.append_panel_snapshot("2026Q2", [
                {"credit_code": c2, "district": "海淀区", "segment_code": "L2-01", "highest_tier": "专精特新“小巨人”企业", "invention_patents": 22},
                {"credit_code": c1, "district": "南山区", "segment_code": "L1-01", "highest_tier": "专精特新中小企业", "invention_patents": 30},
            ])
            delta = st.compute_panel_delta("2026Q1", "2026Q2")
            self.assertEqual((delta["new_entrants"], delta["tier_upgrades"], delta["total_patent_gain"]), (1, 1, 12))
            p_desc = st.query_enterprises_page(sort_by="patents_desc", limit=1)
            self.assertEqual(p_desc["items"][0]["credit_code"], c1)
            p_desc2 = st.query_enterprises_page(sort_by="patents_desc", cursor=p_desc["next_cursor"], limit=1)
            self.assertEqual(p_desc2["items"][0]["credit_code"], c2)
            diag = st.storage_diagnostics()
            self.assertEqual(diag["quick_check"], "ok")
            self.assertTrue(diag["fts_parity"])
            bak = Path(td) / "hotbak.db"
            st.create_snapshot_backup(str(bak))
            self.assertTrue(bak.exists())

            # M3 Tier 2/3: multi-label tagging, Shapley policy attribution, shock cascade
            tagger = AhoCorasickChainTagger()
            ml = tagger.tag_one("综合AI", "全功能GPU芯片与千亿参数基础大模型及自动驾驶", top_k_segments=3)
            self.assertGreaterEqual(len(ml["secondary_segments"]), 2)
            shap = compute_policy_shapley(["A", "B", "C"], lambda b: 10 * sum(b) + (20 if b[0] and b[2] else 0))
            self.assertAlmostEqual(sum(shap["shares_pct"].values()), 100.0, places=1)
            sh = simulate_provincial_shock_cascade(["N1", "N2", "N3"], [("N1", "N2", 1.0), ("N2", "N3", 0.8)], ["N1"])
            self.assertEqual(sh["affected_count"], 2)

            # M4 Tier 2/3: cold-start, MMR, offline replay NDCG/ILD
            idx = ProvincialCandidateIndex()
            idx.add_records([
                {"credit_code": c1, "enterprise_name": "深圳GPU", "district": "南山区", "segment_code": "L1-01", "terms": ["GPU", "芯片"], "tier_upgrade_flag": True},
                {"credit_code": c2, "enterprise_name": "北京大模型", "district": "海淀区", "segment_code": "L2-01", "terms": ["大模型", "芯片"]},
            ], pool="verified_public")
            cs = cold_start_recommend(idx, pool="verified_public", top_k=2)
            self.assertEqual(len(cs), 2)
            rep = evaluate_recommender_replay(idx, [{"history": [{"credit_code": c1, "action": "star"}], "target_segments": ["L2-01"]}], top_k=2)
            self.assertTrue(rep["pool_isolation_ok"])
            self.assertEqual(rep["hit_rate_at_k"], 1.0)

            # M5 Tier 2/3: OpenAPI, tenant_province scoping, /v1/panel/delta, /v1/analytics/shock, /v1/metrics
            gw = ProvincialServiceGateway(st, idx, rate_limit_per_min=500)
            self.assertEqual(gw.handle_request("GET", "/v1/openapi.json")[0], 200)
            self.assertEqual(gw.handle_request("GET", f"/v1/enterprises/{c2}/profile360", role="researcher", tenant_province="44")[0], 403)
            self.assertEqual(gw.handle_request("GET", f"/v1/enterprises/{c1}/profile360", role="researcher", tenant_province="44")[0], 200)
            self.assertEqual(gw.handle_request("GET", "/v1/panel/delta", role="researcher", params={"period_from": "2026Q1", "period_to": "2026Q2"})[0], 200)
            self.assertEqual(gw.handle_request("POST", "/v1/analytics/shock", role="researcher", body={"nodes": ["A", "B"], "edges": [["A", "B", 1.0]], "shocked_nodes": ["A"]})[0], 200)
            st_m, met = gw.handle_request("GET", "/v1/metrics", role="reviewer")
            self.assertEqual(st_m, 200)
            self.assertIn("p95_latency_ms", met)

            # Dynamic Actor-Critic engine test (escalating Tier 1->2->3 all > 95)
            dled = Path(td) / "dyn.jsonl"
            for t_i, sc_i in [(1, 96.5), (2, 98.0), (3, 99.5)]:
                ev = evaluate_dynamic_critic(t_i, [DimensionEval("functional_depth", 1.0, sc_i, "ok")])
                record_dynamic_round(dled, macro_round=1, feature_id="F1", micro_round=t_i,
                                     actor_report=ActorReport("A", "ok", ev["score"], t_i >= 3), eval_result=ev, metrics={})
            ds = summarize_dynamic_ledger(dled)
            self.assertTrue(ds["all_above_95"])
            self.assertTrue(ds["all_mastered"])


if __name__ == "__main__":
    unittest.main()
