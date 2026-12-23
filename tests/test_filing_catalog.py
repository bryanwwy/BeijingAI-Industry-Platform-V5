import tempfile,unittest
from pathlib import Path
from services.filings import PATH,filings,matched,select
from services.roster import roster


class FilingCatalog(unittest.TestCase):
    def test_series(self):
        data=filings()
        self.assertEqual(len(select(data)),572)
        self.assertEqual(len({e[5] for e in select(data)}),430)
        both=select(data,text="beijing-keling-202409250032")
        self.assertEqual([r[3] for r in both],["备案","变更"])
        self.assertEqual(len(select(data,"变更","2026","可灵")),1)
        self.assertFalse(select(data,text="CarrotAI"))
        self.assertTrue(select(data,text="wps ai"))
        self.assertTrue(select(data,text="中国科学院自动化研究所"))
        self.assertFalse(select(data,text="<script>"))

    def test_mutation_and_wrong_firm(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)/"changed"
            dest.write_bytes(PATH.read_bytes().replace(b"KeLing",b"KeLinG"))
            with self.assertRaises(ValueError):filings(dest)
        directory=roster([])
        events=filings()
        linked=matched(directory,events)
        self.assertEqual(len({r['credit_code'] for r in linked}),12)
        self.assertEqual(sum('应用登记' in r['product'] for r in linked),3)
        for field in [0,2,4,5]:
            altered=filings()
            row=next(r for r in altered["events"] if r[4]=="小冰大模型")
            row[field]="错挂"
            with self.assertRaises(ValueError):matched(directory,altered)
        events["events"].append(next(r for r in events["events"] if r[4]=="小冰大模型"))
        with self.assertRaises(ValueError):matched(directory,events)

    def test_every_published_match_is_immutable(self):
        from scripts.build_standalone_html import snapshot
        from services.filings import matched_corroborated
        db=snapshot()["publicRows"]
        indexed={r["credit_code"]:r for r in db}
        for row in matched(roster(db),filings()):
            with self.subTest(name=row["enterprise_name"]):
                stored=indexed[row["credit_code"]]
                for key,val in row.items():
                    if key not in ("segment_code","tags"):
                        self.assertEqual(stored[key],val)
        corr=matched_corroborated(roster(db),filings())
        self.assertEqual(len({r["credit_code"] for r in corr}),39)
        for row in corr:
            with self.subTest(name=row["enterprise_name"]):
                stored=indexed[row["credit_code"]]
                for key,val in row.items():
                    if key not in ("segment_code","tags"):
                        self.assertEqual(stored[key],val)
        # Tampering with a corroborated event must be rejected
        altered=filings()
        target=next(r for r in altered["events"] if r[4]=="面壁露卡 LUCA")
        target[5]="错挂企业"
        with self.assertRaises(ValueError):
            matched_corroborated(roster([]),altered)
