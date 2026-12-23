"""R2. Business preservation checks, always against private copies."""
from pathlib import Path
from contextlib import closing
import shutil
import tempfile
import unittest
from unittest.mock import patch
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH, parse_rfc4180_csv
from services.analytics_engine import evaluate_policy_pareto_frontier_v4
from scripts.build_standalone_html import build
from services import report_exporter as exp


class Operations(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "demo.db"
        shutil.copyfile(BACKUP_DB_PATH, self.path)
        self.db = EnterpriseDBServiceV4(self.path, BACKUP_DB_PATH)
        self.c = self.db._connect()
        self.addCleanup(self.c.close)
        self.row = self.db.load_all_tables()["master_view"].iloc[0]
        self.cc = self.row.credit_code

    def snap(self):
        return {t: self.c.execute("SELECT * FROM " + t + " ORDER BY rowid").fetchall()
                for (t,) in self.c.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def test_audit_failure_and_retry(self):
        old = self.snap()
        def fail(*args):
            self.assertEqual(old, self.snap())
            raise RuntimeError("injected failure")
        with patch.object(self.db, 'log_audit', side_effect=fail), self.assertRaises(RuntimeError):
            self.db.upsert_batch_records([dict(credit_code=self.cc, invention_patents=23)])
        self.assertEqual(old, self.snap())
        self.assertEqual(1, self.db.upsert_batch_records([dict(credit_code=self.cc, invention_patents=23)])['updated'])

    def test_only_tags(self):
        old = self.snap()
        self.db.upsert_batch_records([dict(credit_code=self.cc, custom_tags="更新")])
        new = self.snap()
        for table in ("dim_enterprise","fact_enterprise_metrics","rel_enterprise_chain"):
            cols = [r[1] for r in self.c.execute("pragma table_info("+table+")")]
            changed = [k for x,y in zip(old[table],new[table],strict=True)
                       for k,u,v in zip(cols,x,y,strict=True) if u!=v]
            self.assertEqual(changed, ["custom_tags"] if table=="dim_enterprise" else [])

    def test_preserve_pending_and_null(self):
        sample = next((Path(__file__).resolve().parents[1]/'data').glob('增量*.csv'))
        row = parse_rfc4180_csv(sample.read_text(encoding='utf-8-sig'))[0][1]
        for key in ['invention_patents','rd_personnel_ratio_pct','has_municipal_rd_center']:
            row.pop(key,None)
        self.db.upsert_batch_records([row])
        cc = row['credit_code']
        def record():
            return self.c.execute("""select invention_patents,rd_personnel_ratio_pct,has_municipal_rd_center,
                review_status,llm_confidence,segment_code from fact_enterprise_metrics join rel_enterprise_chain
                using(credit_code) where credit_code=? and role_type='主环节'""",(cc,)).fetchone()
        orig = record()
        self.assertLess(orig[4],.85)
        for value in (None,0):
            self.db.update_enterprise_classification_and_metrics(cc,row['highest_tier'],orig[-1],value,value,'未知','编辑')
            self.assertEqual(record(),(value,value,*orig[2:]))

    def test_change_collision(self):
        old = self.row
        write = self.db.update_enterprise_classification_and_metrics
        args = (self.cc,old.highest_tier,old.segment_code,12,10,'否','保留')
        self.db.update_custom_tags(self.cc,'外部修改')
        before = self.snap()
        with self.assertRaises(ValueError):
            write(*args,expected=old)
        self.assertEqual(before,self.snap())
        current = self.db.load_all_tables()['master_view'].iloc[0]
        self.db.update_custom_tags(self.db.load_all_tables()['master_view'].iloc[1].credit_code,'无关')
        write(*args,expected=current)
        current = self.db.load_all_tables()['master_view'].iloc[0]
        write(*args[:3],13,*args[4:])
        before = self.snap()
        with self.assertRaises(ValueError):
            write(*args,expected=current)
        self.assertEqual(before,self.snap())

    def test_finance(self):
        out = self.path.with_suffix('.html')
        original = build(out,self.path).read_bytes()
        with self.c:
            self.c.execute("""UPDATE fact_enterprise_metrics SET revenue_2025_yi=1 WHERE credit_code IN
                (SELECT credit_code FROM dim_enterprise WHERE stock_code='未上市' LIMIT 1)""")
        with self.assertRaisesRegex(ValueError,'营收'):
            build(out,self.path)
        self.assertEqual(original,out.read_bytes())

    def test_figure_clearance(self):
        data = evaluate_policy_pareto_frontier_v4(self.db.load_all_tables())['pareto_table']
        close = exp.plt.close
        counts = []
        def check(fig):
            if hasattr(fig,'axes'):
                try:
                    fig.canvas.draw()
                    ax = fig.axes[0]
                    box = ax.get_window_extent()
                    for annotation in ax.texts:
                        bbox = annotation.get_window_extent()
                        self.assertFalse(bbox.overlaps(ax.title.get_window_extent()))
                        self.assertTrue(box.contains(bbox.x0,bbox.y0) and box.contains(bbox.x1,bbox.y1))
                    counts.append(len(ax.texts))
                finally:
                    close(fig)
            else:
                close(fig)
        with patch.object(exp.plt,'close',check):
            exp._render_fig3_pareto(data)
        self.assertGreater(counts[0],0)

    def test_report_time_zone(self):
        from datetime import datetime, timezone
        from docx import Document
        from io import BytesIO
        class FixedClock(datetime):
            @classmethod
            def now(cls, tz=None):
                t = cls(2026,12,21,16,5,tzinfo=timezone.utc)
                return t.astimezone(tz) if tz else t.replace(tzinfo=None)
        with patch.object(exp, "datetime", FixedClock):
            raw=exp.generate_diagnosis_report_v4_docx(self.db.load_all_tables())
        self.assertIn("北京时间 2026-12-22 00:05", "\n".join(p.text for p in Document(BytesIO(raw)).paragraphs))
