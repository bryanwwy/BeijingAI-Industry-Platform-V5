import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from services.roster import roster, ROSTER, PENDING, has_profile, area_group


class RosterTests(unittest.TestCase):
    def setUp(self):
        self.public = json.loads((ROSTER.parent / "disclosures.json").read_text())

    def test_batches_and_evidence(self):
        result = roster(self.public)
        rows = result["rows"]
        self.assertEqual(len(set(r[3] for r in rows)), 9881)
        self.assertEqual([b["area"] for b in result["batches"][:2]], ["注册区域", "所属区"])
        self.assertEqual(Counter(r[0] for r in rows[:2887]), {1: 2587, 2: 300})
        indexed = {r[3]: r[5] for r in rows if has_profile(r[5]) and r[0] <= 2}
        self.assertEqual(indexed, {r["credit_code"]: r["proof_kind"] for r in self.public
                                    if r["identity_basis"] == "批次认定" and "2026" in r["period"]})
        self.assertTrue(any("智能" in r[2] and r[5] == PENDING for r in rows))
        self.assertEqual(len(roster([])["rows"]), 9915)
        self.assertEqual(len({r[3] for r in rows[:2887]}), 2887)
        self.assertEqual(len({area_group(r[4]) for r in rows}), 17)
        self.assertEqual(len(result["repairs"]), 2)
        self.assertTrue(any(r[5] == "同码异名待核" for r in rows))
        for issue in result["repairs"]:
            r, = [r for r in rows if r[:2] == [issue["batch"], issue["n"]]]
            self.assertEqual(issue["raw"], "'" + r[3])
        self.assertEqual(len({(r[0],r[3]) for r in rows}), 9915)
        self.assertEqual(len({r[3] for r in rows if has_profile(r[5])}),
                         sum(v["identity_basis"] == "批次认定" for v in self.public))

    def test_historical_spelling_and_scope(self):
        base = roster([])
        b,n,name,code,area,_ = next(r for r in base["rows"] if r[:2] == [14,199])
        self.assertEqual(area, "海淀")
        item = dict(enterprise_name=name, credit_code=code, district="海淀区",
                    identity_basis="批次认定", proof_kind="产品与服务",
                    source=base["batches"][b-1]["url"])
        self.assertIn([b,n,name,code,area,"产品与服务"],roster([item])["rows"])
        with self.assertRaises(ValueError):
            roster([dict(item, district="朝阳区")])
        x=next(r for r in base["rows"] if r[0]==2)
        with self.assertRaises(ValueError):
            roster([dict(item, credit_code=x[3],enterprise_name=x[2],district=x[4],
                         source=base["batches"][1]["url"])])

    def test_corrupt_snapshot_and_cross_wiring(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad"
            path.write_bytes(ROSTER.read_bytes().replace("海淀区".encode(), "朝阳区".encode(), 1))
            with self.assertRaises(ValueError):
                roster(self.public, path)
        target = next(r for r in self.public if r["identity_basis"] == "批次认定")
        for field in ["source", "district", "enterprise_name"]:
            with self.assertRaises(ValueError):
                roster([dict(target, **{field: "错误"})])
        with self.assertRaises(ValueError):
            roster([target, target])
        snapshot = roster([])
        snapshot["rows"][0].clear()
        snapshot["batches"][0].clear()
        self.assertEqual(len(roster([])["rows"][0]), 6)
        self.assertEqual(roster([])["batches"][0]["count"], 2587)

    def test_jurisdiction_corroboration_boundaries(self):
        from services.roster import gb32100_district
        base = roster([])
        # Pick a jurisdiction-only row whose GB 32100 code matches its 所属区 (batch 2, row 290)
        ok_row = next(r for r in base["rows"] if r[0] == 2 and gb32100_district(r[3]) == area_group(r[4]))
        bad_row = next(r for r in base["rows"] if r[0] == 2 and gb32100_district(r[3]) != area_group(r[4]))
        url = base["batches"][1]["url"]
        valid_item = dict(
            enterprise_name=ok_row[2], credit_code=ok_row[3], district=area_group(ok_row[4]),
            identity_basis="批次认定", proof_kind="产品与服务", source=url,
            note=f"认定附件序号 {ok_row[1]}，原表列所属区“{ok_row[4]}”，与 GB 32100 登记区划码 {ok_row[3][2:8]} 一致。",
        )
        # Accepted when both GB 32100 matches and note explicitly discloses boundary
        res = roster([valid_item])
        self.assertIn([ok_row[0], ok_row[1], ok_row[2], ok_row[3], ok_row[4], "产品与服务"], res["rows"])
        # Rejected if boundary disclosure is omitted
        with self.assertRaises(ValueError):
            roster([dict(valid_item, note="未说明区划口径")])
        # Rejected if GB 32100 code disagrees with 所属区 even when note mentions GB 32100
        with self.assertRaises(ValueError):
            roster([dict(valid_item, enterprise_name=bad_row[2], credit_code=bad_row[3],
                         district=area_group(bad_row[4]))])
