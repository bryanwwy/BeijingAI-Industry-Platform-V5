"""Public provenance is attached to a credit code, never inferred from editable fields."""
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from scripts.build_standalone_html import build, snapshot
from services.evidence import PROOF_FIELDS, annotate, read_public, validated, verify_public
from services.db_service import BACKUP_DB_PATH, EnterpriseDBServiceV4


class Proof(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "proof.db"
        shutil.copyfile(BACKUP_DB_PATH, self.db)

    def test_unusable(self):
        item = snapshot(self.db)["publicRows"][0]
        for field, value in (("identity_basis","拟入库"),("proof_kind","已授权"),
                             ("proof_url", "https://"),("proof_url",""),
                             ("proof_locator", "  "),("proof_url","file:///test")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validated(dict(item, **{field:value}))

    def test_mismatched_proof_preserves_artifact(self):
        html = self.db.with_suffix(".html")
        before = build(html, self.db).read_bytes()
        for field in PROOF_FIELDS:
            with self.subTest(field=field):
                with closing(sqlite3.connect(self.db)) as c, c:
                    old = c.execute(f"SELECT {field} FROM public_enterprise WHERE credit_code=?",
                                    ("91110108742611943A",)).fetchone()[0]
                    c.execute(f"UPDATE public_enterprise SET {field}=(SELECT {field} FROM public_enterprise WHERE credit_code=?) WHERE credit_code=?",
                              ("91110400MAD7G99Q9D" if field=="proof_kind" else "91110108MACG2KBH8F","91110108742611943A"))
                with self.assertRaisesRegex(ValueError, field):
                    build(html, self.db)
                self.assertEqual(html.read_bytes(), before)
                with closing(sqlite3.connect(self.db)) as c, c:
                    c.execute(f"UPDATE public_enterprise SET {field}=? WHERE credit_code=?",
                              (old,"91110108742611943A"))

    def test_keywords_are_not_evidence(self):
        db = EnterpriseDBServiceV4(self.db, BACKUP_DB_PATH)
        hints = {"91110108742611943A":"产品与服务 批次认定",
                 "91110108755280303D":"专利申请 批次认定",
                 "91110400MAD7G99Q9D":"业务关联 定期报告",
                 "91110108MACG2KBH8F":"专利申请 定期报告"}
        def evidence():
            with closing(db._connect()) as conn:
                return {r["credit_code"]:(r["proof_kind"],r["identity_basis"],r["tags"])
                        for r in verify_public(read_public(conn)) if r["credit_code"] in hints}
        before=evidence()
        self.assertEqual(len(before),4)
        for cc, text in hints.items():
            annotate(db,cc,text,"L3-04")
        db.reset_to_baseline()
        actual=evidence()
        for cc,text in hints.items():
            self.assertEqual(actual[cc], (*before[cc][:2],text))
            self.assertNotEqual(tuple(text.split()), actual[cc][:2])

    def test_split_and_reload(self):
        manifest=json.loads((Path(BACKUP_DB_PATH).parent/"disclosures.json").read_text())
        with closing(sqlite3.connect(self.db)) as conn:
            rows=verify_public(read_public(conn))
            self.assertEqual(len(rows),len(manifest))
            for r in rows:
                if r["identity_basis"]=="定期报告":
                    self.assertIn("报",r["period"])
                if r["proof_kind"]=="专利申请":
                    self.assertRegex(r["proof_locator"],r"CN[0-9]+A")
                    self.assertIn("申请",r["proof_locator"])
        self.assertEqual(snapshot(self.db)["publicRows"],rows)

