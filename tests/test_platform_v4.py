"""
北京市AI产业链企业画像研究平台 V4 — 原版11项自动化回归测试套件
"""
import os
import shutil
import tempfile
import unittest
from services.db_service import EnterpriseDBServiceV4, verify_gb32100_credit_code, parse_rfc4180_csv
from services.llm_tagger import tag_enterprise_chain
from services.analytics_engine import (
    compute_global_kpis_v4,
    compute_spatial_lq_hhi_v4,
    evaluate_weak_links_blas_mc_v4,
    analyze_network_structural_holes_v4,
    evaluate_policy_pareto_frontier_v4,
)


class TestCAICTPlatformV4Complete(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_dir = tempfile.mkdtemp()
        src_db = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "caict_beijing_ai_v4_backup.db")
        cls.test_db = os.path.join(cls.tmp_dir, "test_v4.db")
        cls.bak_db = os.path.join(cls.tmp_dir, "test_v4_bak.db")
        shutil.copy2(src_db, cls.test_db)
        shutil.copy2(src_db, cls.bak_db)
        cls.db = EnterpriseDBServiceV4(db_path=cls.test_db, backup_path=cls.bak_db)
        cls.tables = cls.db.load_all_tables()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp_dir, ignore_errors=True)

    def test_01_125_enterprises_and_12_districts(self):
        self.assertEqual(len(self.tables["dim_enterprise"]), 125)
        self.assertEqual(self.tables["dim_enterprise"]["district"].nunique(), 12)

    def test_02_all_125_pass_gb32100_mod31(self):
        for cc in self.tables["dim_enterprise"]["credit_code"]:
            ok, msg = verify_gb32100_credit_code(cc)
            self.assertTrue(ok, msg)

    def test_03_gb32100_rejects_invalid_checksum(self):
        ok, _ = verify_gb32100_credit_code("91110108MA0044ED5K")
        self.assertFalse(ok)

    def test_04_monotonic_positive_pyramid_funnel(self):
        vc = self.tables["fact_qualification"]["qualification_type"].value_counts()
        self.assertTrue(vc["科技型中小企业"] > vc["创新型中小企业"] > vc["专精特新中小企业"] > vc["专精特新“小巨人”企业"] > vc["制造业单项冠军企业"])

    def test_05_dual_scope_isolation(self):
        k_all = compute_global_kpis_v4(self.tables, pure_sme_only=False)
        k_sme = compute_global_kpis_v4(self.tables, pure_sme_only=True)
        self.assertEqual(k_all["total_enterprises"], 125)
        self.assertEqual(k_sme["total_enterprises"], 104)

    def test_06_spatial_lq_and_hhi(self):
        sp = compute_spatial_lq_hhi_v4(self.tables)
        self.assertEqual(len(sp["hhi_table"]), 12)
        self.assertGreaterEqual(len(sp["poles"]), 5)

    def test_07_blas_monte_carlo_weak_links(self):
        wdf, w = evaluate_weak_links_blas_mc_v4(self.tables, mc_trials=1000)
        self.assertEqual(len(wdf), 12)
        self.assertTrue((wdf["ci90_low"] <= wdf["ci90_high"]).all())

    def test_08_network_ego_structural_holes_and_stress_test(self):
        net = analyze_network_structural_holes_v4(
            self.tables, disrupted_codes=["91110108MA0044ED5J", "91110108799022234R"], ego_center_code="91110108MA01KP2T5U"
        )
        self.assertGreater(net["total_impacted_count"], 5)
        self.assertGreater(len(net["ego_nodes"]), 5)
        self.assertFalse(net["backup_recommendations"].empty)

    def test_09_policy_16_combinations_pareto_synergy(self):
        pol = evaluate_policy_pareto_frontier_v4(self.tables, pol_rd_center=True, pol_std_channel=True, pol_unicorn_fasttrack=True, pol_ip_precheck=True)
        self.assertEqual(len(pol["pareto_table"]), 16)
        self.assertGreater(pol["delta_unlocked"], 0)

    def test_10_online_classification_tag_metric_dynamic_recalc(self):
        # Test modifying enterprise tier, segment, patents & tags and verifying live recalculation
        cc = "91110108MACUTWH50K"  # 硅基流动
        self.db.update_enterprise_classification_and_metrics(cc, "专精特新中小企业", "L2-02", 45, 86.0, "是", "推理加速;在线修订测试")
        cnt_batch = self.db.batch_append_custom_tag([cc], "批量标签验证")
        self.assertEqual(cnt_batch, 1)
        eid = self.db.add_supply_chain_edge("91110108MA0044ED5J", cc, "国产芯片推理引擎适配")
        self.assertTrue(eid.startswith("E"))
        t_new = self.db.load_all_tables()
        row = t_new["master_view"][t_new["master_view"]["credit_code"] == cc].iloc[0]
        self.assertEqual(row["highest_tier"], "专精特新中小企业")
        self.assertIn("批量标签验证", row["custom_tags"])
        self.db.reset_to_baseline()

    def test_11_rfc4180_and_batch_upsert_with_hitl_review(self):
        demo_csv = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "增量导入演示样例_2026新批次公示企业.csv")
        with open(demo_csv, "r", encoding="utf-8-sig") as f:
            recs, errs = parse_rfc4180_csv(f.read())
        self.assertEqual(len(errs), 0)
        res = self.db.upsert_batch_records(recs)
        self.assertEqual(res["inserted"], 3)
        self.assertEqual(res["updated"], 1)
        self.assertGreaterEqual(len(res["low_confidence_reviews"]), 1)
        rev_item = res["low_confidence_reviews"][0]
        self.db.confirm_chain_review(rev_item["map_id"], "L3-02")
        self.db.reset_to_baseline()


if __name__ == "__main__":
    unittest.main()
