"""Tests for Enterprise 360 profile builder and feedback-driven dynamic recommender."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.build_standalone_html import build, snapshot
from services.filings import filings
from services.public_research import partnerships
from services.public_sixdim import public_sixdim
from services.research_recommender import build_enterprise_360, compute_dynamic_recommendations
from services.roster import PENDING, roster
from services.source_notes import source_notes


class ResearchRecommenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = snapshot()["publicRows"]
        cls.sixdim = public_sixdim(cls.public)
        cls.partners = partnerships(cls.public, cls.public)
        cls.roster_data = roster(cls.public)
        cls.filings_data = filings()
        cls.notes = source_notes(cls.public)

    def test_enterprise_360_profile_completeness(self):
        # 1. Listed 6-dim firm: 并行科技
        p_para = build_enterprise_360(
            "91110108799022234R", self.public, self.sixdim, self.partners,
            self.roster_data, self.filings_data, self.notes,
        )
        self.assertEqual(p_para["area_basis"], "定期报告")
        self.assertIsNotNone(p_para["sixdim"])
        self.assertEqual(p_para["sixdim"]["revenue_yi"], 11.10)
        self.assertGreaterEqual(p_para["peer_context"]["same_segment"], 10)

        # 2. Flagship chip firm with verified partnership + 6-dim: 摩尔线程
        p_mt = build_enterprise_360(
            "91110108MA01RWUG4Y", self.public, self.sixdim, self.partners,
            self.roster_data, self.filings_data, self.notes,
        )
        self.assertEqual(p_mt["area_basis"], "注册区域直证")
        self.assertTrue(any("硅基流动" in x["partner_name"] for x in p_mt["partnerships"]))
        self.assertGreaterEqual(len(p_mt["roster_history"]), 1)

        # 3. Corroborated CAC-filed LLM firm: 面壁智能
        p_mb = build_enterprise_360(
            "91110108MABU8XJRXD", self.public, self.sixdim, self.partners,
            self.roster_data, self.filings_data, self.notes,
        )
        self.assertEqual(p_mb["area_basis"], "所属区+GB32100双印证")
        self.assertGreaterEqual(len(p_mb["filing_events"]), 1)
        self.assertIsNone(p_mb["sixdim"]["revenue_yi"])  # Unlisted strictly None

        # 4. Non-existent code rejected
        with self.assertRaises(KeyError):
            build_enterprise_360(
                "911100006000107204", self.public, self.sixdim, self.partners,
                self.roster_data, self.filings_data, self.notes,
            )

    def test_dynamic_feedback_shifts_weights_and_keeps_pending_isolated(self):
        # Cold start: recommends 6-dim / partner hubs, no pending leads yet
        cold = compute_dynamic_recommendations(
            [], self.public, self.roster_data, self.sixdim, self.partners
        )
        self.assertFalse(cold["has_feedback"])
        self.assertGreater(len(cold["public_recs"]), 0)
        self.assertEqual(cold["pending_recs"], [])

        # Feedback on AI chip firm (摩尔线程): boosts chip/GPU & promotes verified partner 硅基流动
        chip_fb = compute_dynamic_recommendations(
            [{"credit_code": "91110108MA01RWUG4Y", "action": "star", "tags": "国产GPU"}],
            self.public, self.roster_data, self.sixdim, self.partners,
        )
        self.assertTrue(chip_fb["has_feedback"])
        self.assertEqual(chip_fb["feedback_count"], 1)
        kw_keys = [k for k, _ in chip_fb["keyword_weights"]]
        self.assertIn("国产GPU", kw_keys)
        self.assertNotIn("91110108MA01RWUG4Y", [r["credit_code"] for r in chip_fb["public_recs"]])
        self.assertTrue(all(r["reasons"] for r in chip_fb["public_recs"]))
        # Pending leads strictly isolated to PENDING status
        pub_codes = {r["credit_code"] for r in self.public}
        for lead in chip_fb["pending_recs"]:
            self.assertEqual(lead["status"], PENDING)
            self.assertNotIn(lead["credit_code"], pub_codes)

        # Recency decay: adding a strong annotate event on an LLM firm shifts top segment to L2-01
        shifted = compute_dynamic_recommendations(
            [
                {"credit_code": "91110108MA01RWUG4Y", "action": "view"},
                {"credit_code": "91110108MACG2KBH8F", "action": "annotate", "tags": "长上下文"},
            ],
            self.public, self.roster_data, self.sixdim, self.partners,
        )
        self.assertEqual(shifted["segment_weights"][0][0], "L2-01")

    def test_compiled_js_dynamic_recs_parity_and_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            html = build(Path(td) / "out.html")
            js = r"""
            const fs = require('fs');
            const src = fs.readFileSync(process.argv[1], 'utf8').split('<script>')[1].split('</script>')[0];
            const elems = new Map(), store = new Map();
            const el = id => { if (!elems.has(id)) elems.set(id, {style:{}, classList:{add(){},remove(){},toggle(){}}, value:'', textContent:'', innerHTML:''}); return elems.get(id); };
            const window = { addEventListener(){} };
            const document = { getElementById: el, querySelectorAll: () => [] };
            const localStorage = { getItem: k => store.get(k) ?? null, setItem: (k,v) => store.set(k,v), removeItem: k => store.delete(k) };
            new Function('window', 'document', 'localStorage', src + `
              const cold = computeDynamicRecs({events:[], boosts:[]});
              const chip = computeDynamicRecs({events:[{credit_code:'91110108MA01RWUG4Y', action:'star', tags:'国产GPU'}], boosts:[]});
              const pubSet = new Set(DB.publicRows.map(r => r.credit_code));
              const isolated = chip.pending_recs.every(x => !pubSet.has(x.credit_code));
              console.log(JSON.stringify({
                coldHasFb: cold.has_feedback,
                coldPub: cold.public_recs.length,
                chipCount: chip.feedback_count,
                chipTopKw: chip.keyword_weights.map(x => x[0]),
                chipPub: chip.public_recs.length,
                chipPending: chip.pending_recs.length,
                isolated
              }));
            `)(window, document, localStorage);
            """
            out = json.loads(subprocess.check_output(["node", "-e", js, str(html)], text=True, timeout=15))
            self.assertFalse(out["coldHasFb"])
            self.assertGreater(out["coldPub"], 0)
            self.assertEqual(out["chipCount"], 1)
            self.assertIn("国产GPU", out["chipTopKw"])
            self.assertGreater(out["chipPub"], 0)
            self.assertTrue(out["isolated"])
