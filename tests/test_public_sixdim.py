"""Tests for verified six-dimension public profiles and area-basis provenance."""
import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from scripts.build_standalone_html import build, snapshot
from services.public_sixdim import AREA_BASES, PATH, area_basis, public_sixdim


class PublicSixDimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads((Path(__file__).resolve().parents[1] / "data/disclosures.json").read_text(encoding="utf8"))

    def test_area_basis_partition(self):
        counts = Counter(area_basis(r) for r in self.rows)
        self.assertEqual(set(counts), set(AREA_BASES))
        self.assertEqual(counts["定期报告"], 9)
        self.assertEqual(counts["注册区域直证"], 168)
        self.assertEqual(counts["所属区+GB32100双印证"], 47)
        self.assertEqual(sum(counts.values()), len(self.rows))

    def test_sixdim_profiles_integrity_and_null_discipline(self):
        profiles = public_sixdim(self.rows)
        self.assertEqual(len(profiles), 16)
        # Unlisted enterprises must keep revenue_yi strictly None
        unlisted = [p for p in profiles.values() if "未上市" in p["stock_code"]]
        self.assertGreaterEqual(len(unlisted), 5)
        for p in unlisted:
            self.assertIsNone(p["revenue_yi"])
        # Listed/NEEQ firms with verified annual reports must carry positive audited revenue
        listed_rev = [p for p in profiles.values() if p["revenue_yi"] is not None]
        self.assertGreaterEqual(len(listed_rev), 7)
        self.assertIn("91110108799022234R", profiles)  # 并行科技
        self.assertEqual(profiles["91110108799022234R"]["revenue_yi"], 11.10)
        self.assertEqual(profiles["911101117975786690"]["rd_ratio_pct"], 66.00)

    def test_reject_unlisted_revenue_and_name_mismatch(self):
        raw = json.loads(PATH.read_text(encoding="utf8"))
        # 1. Attempting to fabricate revenue for an unlisted firm must raise ValueError
        bad_unlisted = [
            dict(x, revenue_yi=1.5) if "未上市" in x["stock_code"] else x
            for x in raw
        ]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.json"
            p.write_text(json.dumps(bad_unlisted, ensure_ascii=False), encoding="utf8")
            with self.assertRaises(ValueError):
                public_sixdim(self.rows, p)
        # 2. Swapping enterprise_name on a credit_code must raise ValueError
        altered = [dict(r, enterprise_name="错配主体") if r["credit_code"] == raw[0]["credit_code"] else r for r in self.rows]
        with self.assertRaises(ValueError):
            public_sixdim(altered)

    def test_html_embeds_sixdim_without_nan(self):
        with tempfile.TemporaryDirectory() as td:
            html_path = build(Path(td) / "out.html")
            text = html_path.read_text(encoding="utf8")
            self.assertIn("const PUBLIC_SIXDIM = ", text)
            self.assertNotIn(":NaN", text)
            self.assertEqual(len(snapshot()["publicRows"]), 224)
