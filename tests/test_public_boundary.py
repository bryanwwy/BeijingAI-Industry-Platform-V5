from unittest import TestCase
from unittest.mock import Mock
from services.evidence import annotate

class PublicBoundary(TestCase):
    def test_invalid_segment_before_write(self):
        for value in ("L9-99", "", None, ["L2-01"]):
            with self.subTest(value=value):
                db = Mock()
                with self.assertRaisesRegex(ValueError, "环节"):
                    annotate(db, "91110108MA00CXTFXM", "研究", value)
                db._write.assert_not_called()
                db.log_audit.assert_not_called()
