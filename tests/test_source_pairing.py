"""Mutation tests using isolated SQLite copies, not live records."""
import json
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from services.db_service import BACKUP_DB_PATH
from scripts.build_standalone_html import build, snapshot

ROOT = Path(__file__).resolve().parents[1]
SEEDS = json.loads((ROOT / "data/disclosures.json").read_text(encoding="utf8"))


def exchange(c, field):
    a,b = SEEDS[0], SEEDS[1]
    if field == "qualifications":
        for item, rival in ((a,b),(b,a)):
            old = next(iter(set(item[field])-set(rival[field])))
            new = next(iter(set(rival[field])-set(item[field])))
            c.execute("UPDATE public_qualification SET qualification_type=? WHERE credit_code=? AND qualification_type=?",
                      (new,item["credit_code"],old))
    else:
        assert field in {"source","product","period","enterprise_name","district"}
        for item, rival in ((a,b),(b,a)):
            c.execute(f"UPDATE public_enterprise SET {field}=? WHERE credit_code=?",
                      (rival[field], item["credit_code"]))


class Pairing(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Path(tmp.name)/"work.db"
        self.output=self.db.with_suffix(".html")
        self.original=build(self.output, BACKUP_DB_PATH).read_bytes()

    def test_no_mismatch_may_overwrite_good_html(self):
        for field in ("qualifications","source","product","period","enterprise_name","district"):
            with self.subTest(field=field):
                shutil.copyfile(BACKUP_DB_PATH,self.db)
                with closing(sqlite3.connect(self.db)) as c, c:
                    exchange(c,field)
                with self.assertRaisesRegex(ValueError,field):
                    build(self.output,self.db)
                self.assertEqual(self.original,self.output.read_bytes())

    def test_editable_research_fields(self):
        shutil.copyfile(BACKUP_DB_PATH,self.db)
        with closing(sqlite3.connect(self.db)) as c, c:
            c.execute("UPDATE public_enterprise SET tags='待访谈',segment_code='L1-01'")
        self.assertTrue(all(x["tags"]=="待访谈" and x["segment_code"]=="L1-01" for x in snapshot(self.db)["publicRows"]))
