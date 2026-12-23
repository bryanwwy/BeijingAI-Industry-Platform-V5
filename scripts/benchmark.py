import time, statistics, json, sys, os, glob, tempfile, shutil
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, os.getcwd())
os.environ.pop("ENABLE_REMOTE_TAGGING", None)
from services.db_service import *
from services.analytics_engine import *
from services.report_exporter import *
from streamlit.testing.v1 import AppTest

tmp = tempfile.TemporaryDirectory()
p = tmp.name + "/bench.db"
shutil.copyfile(BACKUP_DB_PATH, p)
db = EnterpriseDBServiceV4(p, BACKUP_DB_PATH)
t = db.load_all_tables()
records = parse_rfc4180_csv(open(glob.glob("data/*.csv")[0]).read())[0]
res = {}


def run(name, f, n=7):
    f()
    a = []
    for i in range(n):
        st = time.perf_counter()
        f()
        a.append(round(1000 * (time.perf_counter() - st), 2))
    res[name] = [statistics.median(a), a]
    print(name, res[name], flush=True)


run("read", db.load_all_tables)
run("spatial", lambda: compute_spatial_lq_hhi_v4(t))
run("weak", lambda: evaluate_weak_links_blas_mc_v4(t))
run("network", lambda: analyze_network_structural_holes_v4(t))
run("policy", lambda: evaluate_policy_pareto_frontier_v4(t))
run("report", lambda: generate_diagnosis_report_v4_docx(t), 3)
run("repeat_batch", lambda: db.upsert_batch_records(records))
print("edges", len(db.load_all_tables()["rel_supply_chain"]))
a = AppTest.from_file("app.py", default_timeout=60)
a.run()
if any("研究数据" == b.label for b in a.sidebar.radio):
    a.sidebar.radio[0].set_value("模拟研究").run()
assert not a.exception and "125" in a.metric[0].value
run("rerun", lambda: a.run(), 5)
if Path("scripts/build_standalone_html.py").exists():
    from scripts.build_standalone_html import build

    run("build", lambda: build(Path(tmp.name) / "test.html"))
    run("weak_hd", lambda: evaluate_weak_links_blas_mc_v4(t, districts=["海淀区"], layers=["基础支撑层"]))
    run(
        "policy_hd",
        lambda: evaluate_policy_pareto_frontier_v4(t, districts=["海淀区"], layers=["基础支撑层"]),
    )
print("error", a.exception)
json.dump(res, open(sys.argv[1] if len(sys.argv) > 1 else "verification/benchmark.json", "w"))
