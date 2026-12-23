import unittest
from scripts.build_standalone_html import snapshot
from services.db_service import BACKUP_DB_PATH
from services.source_notes import source_notes, NOTES


class Supplement(unittest.TestCase):
    def setUp(self):
        self.rows = snapshot(BACKUP_DB_PATH)["publicRows"]

    def test_event_boundaries(self):
        notes = source_notes(self.rows[::-1])
        self.assertEqual(len(notes), 3)
        for cc, token in (("911101086615677848", "参会"), ("91110108742611943A", "CCTC10243574/02"),
                          ("91110400MAD7G99Q9D", "已停运")):
            self.assertIn(token, notes[cc]["detail"])
        # Keep the original 43-subject boundary and verify every additional exception individually.
        prior = set("""91110000802044347C 91110101306363904L 911101015751553535 91110101MA01N4KYXK 91110105567480236M 91110105664641441Q 91110105MA00ERDA17 91110105MA01AC5W9T 91110105MA01J52M8T 91110105MA01WTBP6Y 91110105MADA7HPY1Y 91110106MA0069KQ4X 91110106MA01JYGX6F 91110108560358422K 911101085790313156 911101086615677848 91110108670550116N 91110108742611943A 91110108755280303D 911101087675309042 91110108799022234R 91110108MA00AE3415 91110108MA01DPC38P 91110108MA01LTDJXR 91110108MA01N6YX6D 91110108MA0204YE05 91110108MAC685XQ40 91110108MAC77QW59A 91110108MACG2KBH8F 91110108MACMEYTJ8Y 91110108MACRNDC354 91110108MACTH7TU73 91110108MAD5AUM52T 91110108MAD5RTTH5R 91110108MAD8G9X85Q 91110109MAD8713AXG 91110111MA020Q1B6T 91110114MA00CQBY1T 91110114MACB6H0LXE 911103023182622892 91110400MAD3Q0NU7N 91110400MAD7G99Q9D 91350103MA338C6506""".split())
        evidence = {r["credit_code"]:r for r in self.rows}
        self.assertEqual(len(prior),43)
        self.assertEqual({cc for cc in prior if evidence[cc]["proof_kind"]!="产品与服务"}, {"91110400MAD7G99Q9D"})
        indirect = {"91110114MA04DW324Q": "研发应用", "91110400MACN2U6A2E": "模型伙伴",
                    "91110108306717573P": "共建", "91110108MADDMP6D54": "研发项目",
                    "91110106693258265A": "合作研发", "91110105MABNQ5388U": "中标服务",
                    "91110105MA00CDGT75": "供应商", "91110108MACTD92T0K": "仅记录研发",
                    "91110108MACNNLR12D": "研发方向"}
        self.assertEqual({cc for cc,r in evidence.items() if r["proof_kind"]!="产品与服务"},
                         set(indirect) | {"91110400MAD7G99Q9D"})
        for cc,reason in indirect.items():
            self.assertEqual(evidence[cc]["proof_kind"],"业务关联")
            self.assertIn(reason,evidence[cc]["proof_locator"])
        power = next(r for r in self.rows if r["credit_code"] == "91110108742611943A")
        self.assertEqual(power["proof_kind"], "产品与服务")
        self.assertTrue(power["proof_url"].endswith("1223399860.PDF#page=6"))
        self.assertIn("CN116681356A", power["extra"])
        self.assertNotEqual(power["proof_url"], notes[power["credit_code"]]["url"])

    def test_swaps(self):
        for i, (cc, url, title, detail) in enumerate(NOTES):
            other, wrong = NOTES[i-1][:2]
            renamed = [dict(r, enterprise_name="错配") if r["credit_code"] == cc else r for r in self.rows]
            for rows, events in [(renamed, NOTES), (self.rows, [(other,url,title,detail)]),
                                 (self.rows, [(cc,wrong,title,detail)]), (self.rows, NOTES + (NOTES[i],))]:
                with self.assertRaises(ValueError):
                    source_notes(rows, events)

    def test_product_and_patent_are_separate(self):
        by_id = {x["credit_code"]: x for x in self.rows}
        graph = by_id["911101086615677848"]
        self.assertEqual(graph["proof_kind"], "产品与服务")
        self.assertEqual(graph["proof_url"], "https://www.cieme.net/product/info/1755")
        self.assertIn("graphsafe.com", graph["proof_locator"])
        self.assertIn("拟入库", graph["note"])
        self.assertNotEqual(graph["proof_url"], source_notes(self.rows)[graph["credit_code"]]["url"])
        self.assertEqual(by_id["91110400MAD7G99Q9D"]["proof_kind"], "专利申请")

    def test_every_public_source_bound_to_its_code(self):
        from services.evidence import verify_public
        for i, row in enumerate(self.rows):
            other = next(x for x in self.rows if x["proof_url"] != row["proof_url"])
            for field in ("enterprise_name", "proof_url", "proof_locator"):
                with self.subTest(code=row["credit_code"], field=field), self.assertRaises(ValueError):
                    verify_public(self.rows[:i]+[dict(row, **{field:other[field]})]+self.rows[i+1:])
