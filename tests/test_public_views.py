"""Exercise real Streamlit state and compile the same source for an independent JS implementation."""
import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from streamlit.testing.v1 import AppTest
from services.public_research import public_structure
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH
from scripts.build_standalone_html import build, snapshot


class PublicStudyViews(unittest.TestCase):
    def test_reference_parity(self):
        a=snapshot()["publicRows"]
        with tempfile.TemporaryDirectory() as tmp:
            html=build(Path(tmp)/"offline.html")
            script="""
            const fs=require("fs");
            const src=fs.readFileSync(process.argv[1],"utf8").split("<script>")[1].split("</script>")[0];
            const window={addEventListener(){}};
            new Function("window",src+`
              const a=RAW_DATA.publicRows;
              const subsets=[a,a.filter(x=>x.proof_kind==="产品与服务"),a.filter(x=>x.district==="海淀区"),[],
                  ...Object.keys(SEGMENT_KEYWORDS).sort().map(k=>a.filter(x=>x.segment_code===k))];
              console.log(JSON.stringify(subsets.map(x=>[publicStructure(x),studyPairs(x).length])));
            `)(window);
            """
            got=json.loads(subprocess.check_output(["node","-e",script,str(html)],text=True,timeout=15))
        from services.public_research import partnerships
        groups=[a,[r for r in a if r["proof_kind"]=="产品与服务"],[r for r in a if r["district"]=="海淀区"],[]]
        groups.extend([r for r in a if r["segment_code"]==k] for k in sorted(snapshot()["keywords"]))
        self.assertEqual(len(groups),16)
        self.assertEqual(got,[[public_structure(g),len(partnerships(a,g))] for g in groups])

    def test_edit_profile_within_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"isolated.db"
            shutil.copyfile(BACKUP_DB_PATH,path)
            db=EnterpriseDBServiceV4(path,BACKUP_DB_PATH)
            with patch("services.db_service.EnterpriseDBServiceV4",return_value=db):
                app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=18).run()
                self.assertFalse(app.exception)
                app.main.radio[0].set_value("样本集聚").run()
                self.assertGreater(len(app.dataframe),1)
                app.main.radio[0].set_value("公开合作").run()
                self.assertTrue(any("签署战略合作" in v.value for v in app.markdown))
                code="91110108MACBM7E07B"
                app.text_input[0].set_value(code).run()
                self.assertEqual(len(app.expander),1)
                self.assertTrue(any("未匹配双方" in x.value for x in app.info))
                app.text_input(key=code+"t").set_value("优先复查")
                app.selectbox(key=code+"s").select("L1-04")
                app.button(key=code+"b").click().run()
                self.assertFalse(app.exception)
                app.text_input[0].set_value("优先复查").run()
                self.assertIn("北京百川智能科技有限公司",app.expander[0].label)
                with closing(db._connect()) as c:
                    self.assertEqual(tuple(c.execute("select tags,segment_code from public_enterprise where credit_code=?",(code,)).fetchone()),("优先复查","L1-04"))
                app.sidebar.radio[0].set_value("认定名录").run()
                self.assertFalse(app.exception)
                self.assertEqual(len(app.dataframe[0].value),9915)
                app.text_input[0].set_value("北京微吼时代科技有限公司").run()
                self.assertEqual(len(app.dataframe[0].value),2)
                self.assertEqual(app.dataframe[0].value["信用代码"].nunique(),1)
                app.sidebar.radio[0].set_value("AI 服务索引").run()
                self.assertFalse(app.exception)
                self.assertEqual(len(app.dataframe[0].value),572)
                app.text_input[0].set_value("beijing-keling-202409250032").run()
                self.assertEqual(app.dataframe[0].value["事项"].tolist(),["备案","变更"])
                app.selectbox[0].set_value("变更").run()
                self.assertEqual(len(app.dataframe[0].value),1)
