"""Regression checks on the actual services and Streamlit session, using a disposable DB."""
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from streamlit.testing.v1 import AppTest
from services import analytics_engine as eng
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH, verify_gb32100_credit_code

ROOT = Path(__file__).resolve().parents[1]


class ResearchViews(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = EnterpriseDBServiceV4(shutil.copyfile(BACKUP_DB_PATH, Path(tmp.name)/'t.db'), BACKUP_DB_PATH)
        self.tables = self.db.load_all_tables()

    def test_sample_bank_isolation(self):
        args = ((.2,)*5, 20., 2026, 1000)
        a = eng._draw_weights(*args)
        self.assertFalse(a.flags.writeable)
        with self.assertRaises(ValueError):
            a.setflags(write=True)
        with self.assertRaises(ValueError):
            a.shape = (7,7)
        a.shape = (5000,)
        b = eng._draw_weights(*args)
        self.assertEqual(b.shape, (1000,5))
        for key in [(args[0],10,2026,1000), (args[0],20,2027,1000), ((.4,.3,.1,.1,.1),20,2026,1000)]:
            self.assertFalse(np.array_equal(b,eng._draw_weights(*key)))
        np.testing.assert_allclose(b.sum(axis=1),1)
        self.assertEqual(eng._draw_weights(args[0],20,2026,50).shape,(50,5))
        before=eng._sample_bank.cache_info()
        self.assertEqual(before.maxsize,24)
        eng._draw_weights(args[0],20,2026,1001)
        self.assertEqual(before,eng._sample_bank.cache_info())

    def test_bad_parameters(self):
        for key,values in [('seed',[None,False,1.5]), ('mc_trials',[0,-1,False,True,2.5]),
                           ('concentration',[False,True,0,'20',math.inf,math.nan])]:
            for value in values:
                with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                    eng.evaluate_weak_links_blas_mc_v4(self.tables,**{key:value})

    def test_labels(self):
        a,b='91110108MA0044ED5J','91110108MA01RWUG4Y'
        b=next(b[:8]+str(i).zfill(6)+a[-4:] for i in range(200) if verify_gb32100_credit_code(b[:8]+str(i).zfill(6)+a[-4:])[0])
        self.assertTrue(all(verify_gb32100_credit_code(s)[0] for s in [a,b]))
        labels=eng.comparison_labels({a:'同名',b:'同名'})
        self.assertIn(a,labels[a])
        self.assertIn(b,labels[b])

    def test_navigation(self):
        with patch('services.db_service.EnterpriseDBServiceV4',return_value=self.db):
            ui=AppTest.from_file(str(ROOT/'app.py'),default_timeout=25).run()
            ui.sidebar.radio[0].set_value('模拟研究').run()
            def go(name):
                ui.main.radio[0].set_value(name).run()
                self.assertFalse(ui.exception)
            go('重点对比')
            original = ui.dataframe[0].value.credit_code.tolist()
            choices = ui.main.radio[1].options
            for target in [1, 0, 1, 0]:
                ui.main.radio[1].set_value(choices[target]).run()
                self.assertEqual(ui.main.radio[1].value, choices[target])
                current = ui.dataframe[0].value.credit_code.tolist()
                self.assertEqual(len(current),4)
                if target:
                    self.assertTrue(set(original).isdisjoint(current))
                else:
                    self.assertEqual(current,original)
            two=original[1:3]
            ui.main.multiselect[0].set_value(two).run()
            go('薄弱环节')
            next(x for x in ui.checkbox if '熵权' in x.label).uncheck().run()
            ui.slider[0].set_value(.41).run()
            go('重点对比')
            self.assertEqual(ui.dataframe[0].value.credit_code.tolist(),two)
            ui.main.multiselect[0].set_value([]).run()
            go('薄弱环节')
            self.assertEqual(ui.slider[0].value,.41)
            self.assertEqual(ui.session_state.weights['S_scale'],.41)
            go('重点对比')
            self.assertFalse(ui.dataframe)
