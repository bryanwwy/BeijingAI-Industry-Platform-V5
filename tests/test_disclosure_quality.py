"""Public data growth must preserve the reference cohort and reject incomplete evidence."""
import json
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from services.evidence import install, read_public
from scripts.build_standalone_html import snapshot
from services.db_service import DEFAULT_DB_PATH, BACKUP_DB_PATH

ROOT = Path(__file__).resolve().parents[1]
SEEDS = json.loads((ROOT / "data/disclosures.json").read_text(encoding="utf8"))
ORIGINAL = {
    "911101086615677848", "91350103MA338C6506", "91110108560358422K",
    "911101087675309042", "91110108799022234R",
}


def database():
    c = sqlite3.connect(":memory:")
    with closing(sqlite3.connect(Path(BACKUP_DB_PATH).resolve().as_uri() + "?mode=ro", uri=True)) as ref:
        ref.backup(c)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("DELETE FROM public_qualification")
    c.execute("DELETE FROM public_enterprise")
    c.commit()
    return c


class DisclosureQuality(unittest.TestCase):
    def setUp(self):
        self.c = database()
        self.addCleanup(self.c.close)

    def test_growth_keeps_original_identities(self):
        install(self.c, SEEDS[:2])
        install(self.c, SEEDS[2:])
        rows = read_public(self.c)
        self.assertEqual(len(rows), len(SEEDS))
        for sample in [rows, snapshot(DEFAULT_DB_PATH)["publicRows"], snapshot(BACKUP_DB_PATH)["publicRows"]]:
            mapping = {r["credit_code"]: sorted(r["qualifications"]) for r in sample}
            self.assertTrue(ORIGINAL <= mapping.keys())
            self.assertEqual(sum(len(mapping[cc]) for cc in ORIGINAL), 8)
            self.assertEqual(sum("专精特新中小企业" in mapping[cc] for cc in ORIGINAL), 3)
            for r in SEEDS:
                self.assertEqual(mapping[r["credit_code"]], sorted(r["qualifications"]))

    def test_reject_incomplete_evidence(self):
        for change in [
            dict(source=""), dict(period="  "), dict(qualifications=[]),
            dict(qualifications=["未确认"]), dict(enterprise_name=""),
            dict(product=""), dict(district=""), dict(source="https://"),
        ]:
            with self.subTest(change=change), closing(database()) as c:
                with self.assertRaises(ValueError):
                    install(c, [SEEDS[0], dict(SEEDS[1], **change)])
                self.assertEqual(read_public(c), [])

    def test_normalize_code_and_rollback_only_this_batch(self):
        row = SEEDS[1]
        install(self.c, [dict(row, credit_code=" " + row["credit_code"].lower() + " ")])
        self.assertEqual(read_public(self.c)[0]["credit_code"], row["credit_code"])
        with self.assertRaises((ValueError, sqlite3.IntegrityError)):
            install(self.c, [SEEDS[0], row])
        self.assertEqual(len(read_public(self.c)), 1)

    def test_broken_record_cannot_reach_browser(self):
        install(self.c, SEEDS[:1])
        self.c.execute("DELETE FROM public_qualification")
        with self.assertRaises(ValueError):
            read_public(self.c)
