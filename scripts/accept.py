"""Run one numbered release gate, or all 5 in order. Use disposable database copies."""

import os, sys, time, tempfile, json, shutil, subprocess, unittest, hashlib, statistics, traceback
from pathlib import Path
from contextlib import closing
from datetime import datetime
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
os.chdir(ROOT)
os.environ.pop("ENABLE_REMOTE_TAGGING", None)
from test_acceptance import AC, CASES, DEMO
from scripts.build_standalone_html import build
from services.db_service import EnterpriseDBServiceV4, BACKUP_DB_PATH
from services.analytics_engine import (
    scope_tables,
    compute_spatial_lq_hhi_v4,
    evaluate_policy_pareto_frontier_v4,
    evaluate_weak_links_blas_mc_v4,
    analyze_network_structural_holes_v4,
)
from streamlit.testing.v1 import AppTest
from docx import Document
from statistics import median
from time import perf_counter


def require(ok, msg):
    if not ok:
        raise AssertionError(msg)


def apk_gate(n, folder):
    from services import report_exporter

    p = folder / "ui.db"
    shutil.copyfile(BACKUP_DB_PATH, p)
    db = EnterpriseDBServiceV4(p, BACKUP_DB_PATH)
    with patch("services.db_service.EnterpriseDBServiceV4", return_value=db), patch.object(
        report_exporter,
        "generate_diagnosis_report_v4_docx",
        wraps=report_exporter.generate_diagnosis_report_v4_docx,
    ) as exporter:
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=25).run()
        with closing(db._connect()) as c:
            count = c.execute("SELECT count(*) FROM public_enterprise").fetchone()[0]
        require(not app.exception and count >= 5 and len(app.expander) == count, "披露入口异常")
        app.sidebar.radio[0].set_value("模拟研究").run()
        require(not app.exception and "125" in app.metric[0].value, "基准数量")

        def button(text):
            return next(b for b in app.button if text in b.label)

        if n >= 2:
            button("载入新批次").click().run()
            require("128" in app.metric[0].value, "写入后指标未同步")
        if n >= 3:
            app.sidebar.multiselect[0].set_value(["海淀区"]).run()
            expected = scope_tables(db.load_all_tables(), districts=["海淀区"])
            require(str(len(expected["master_view"])) + " 家" == app.metric[0].value, "海淀样本")
        elapsed = []
        for page in ["分布与集聚", "薄弱环节", "重点对比", "政策模拟", "配套网络", "企业管理"]:
            start = perf_counter()
            app.main.radio[0].set_value(page).run()
            elapsed.append(round((perf_counter() - start) * 1000, 2))
            require(not app.exception, page + str(app.exception))
        require(exporter.call_count == 0, "发生同步导出")
        if n >= 4:
            button("生成当前范围专报").click().run()
            require(exporter.call_count == 1 and len(app.get("download_button")) >= 1, "按需导出")
            app.sidebar.toggle[0].set_value(True).run()
            require(not app.get("download_button"), "旧下载未失效")
        if n >= 5:
            app.main.checkbox[0].set_value(True).run()
            require(not app.exception and any("变动" in x.value for x in app.caption), "快照对照")
            app.sidebar.multiselect[0].set_value([]).run()
            app.sidebar.toggle[0].set_value(False).run()
            app.sidebar.checkbox[0].set_value(True).run()
            button("重置模拟库").click().run()
            require("125 家" == app.metric[0].value, "还原未生效")
        return elapsed


def js_gate(n, folder):
    path = build(folder / "compiled.html", BACKUP_DB_PATH)
    doc = folder / "word.docx"
    run = subprocess.run(
        ["node", "tests/offline.cjs", str(path), str(n), str(doc)],
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=40,
    )
    require(run.returncode == 0, run.stderr[:1000])
    require(len(Document(doc).inline_shapes) == 3, "离线文档关系")
    data = json.loads(run.stdout)
    p = folder / "model.db"
    shutil.copyfile(BACKUP_DB_PATH, p)
    db = EnterpriseDBServiceV4(p, BACKUP_DB_PATH)
    errors = [0, 0, 0, 0]
    for r in data:
        if r["n"] == 128:
            db.upsert_batch_records(DEMO)
        t = scope_tables(
            db.load_all_tables(), r["s"], [r["d"]] if r["d"] else None, [r["l"]] if r["l"] else None
        )
        require(
            len(t["master_view"]) == r["n"] and len(t["rel_supply_chain"]) == r["edges"], "节点或边数差异"
        )
        cent = analyze_network_structural_holes_v4(t)["centrality_table"].set_index("credit_code")
        for cc, pr, score in r["network"]:
            errors[0] = max(errors[0], abs(cent.loc[cc, "upstream_pagerank"] - pr))
            errors[1] = max(errors[1], abs(cent.loc[cc, "chokepoint_score"] - score))
        w, _ = evaluate_weak_links_blas_mc_v4(t)
        require(len(w) == len(r["weak"]), "薄弱环节数量")
        for code, v, prob in r["weak"]:
            item = w.set_index("segment_code").loc[code]
            errors[2] = max(errors[2], abs(item.vulnerability_score - v))
            errors[3] = max(errors[3], abs(item.mc_top3_prob_pct - prob))
        if r["n"]:
            h = compute_spatial_lq_hhi_v4(t)["hhi_table"].set_index("segment_code")
            for code, hhi in r["hhi"]:
                if code in h.index:
                    require(abs(h.loc[code, "spatial_hhi"] - hhi) < 0.0011, "HHI差异")
        combos = evaluate_policy_pareto_frontier_v4(t)["pareto_table"].sort_values("bits")
        require(combos.qualified_seeds.tolist() == r["qualified"], "政策结果差异")
    require(
        all(a <= b for a, b in zip(errors, [0.00011, 0.101, 0.101, 0.11 if n >= 2 else 10])),
        "跨端误差 " + str(errors),
    )
    return dict(cohorts=[r["n"] for r in data], max_abs=list(map(lambda x: round(float(x), 5), errors)))


def run(n):
    h = hashlib.sha256()
    for glob in [
        "app.py",
        "distribution_view.py",
        "services/*.py",
        "web/*",
        "scripts/*.py",
        "tests/*.py",
        "tests/*.cjs",
        "data/*.sql",
    ]:
        for f in sorted(ROOT.glob(glob)):
            h.update(f.read_bytes())
    gate = [81, 84, 87, 90, 93][n - 1]
    result = dict(round=n, gate=gate, source=h.hexdigest(), time=datetime.now().isoformat(), checks=[])
    out = ROOT / "verification"
    out.mkdir(exist_ok=True)
    try:
        for step in range(3):
            case = 3 * (n - 1) + step + 1
            os.environ["AC_CASE"] = str(case)
            for name in unittest.defaultTestLoader.getTestCaseNames(AC):
                check = AC(name)
                t = perf_counter()
                rec = check.run()
                ms = round(1000 * (perf_counter() - t), 3)
                budget = (1800 if "同步" in name else 250) * (1 - 0.035 * (case - 1))
                ok = rec.wasSuccessful()
                score = round(85 + 15 * max(0, 1 - ms / budget), 2) if ok else 0
                result["checks"].append(
                    dict(
                        module=name[8:],
                        case=case,
                        scope=CASES[case - 1],
                        ms=ms,
                        budget=round(budget, 1),
                        score=score,
                    )
                )
                require(
                    ok and score >= gate and ms < budget, str(rec.errors + rec.failures) or f"{name} {ms} ms"
                )
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            result["cross"] = js_gate(n, folder)
            times = result["views_ms"] = apk_gate(n, folder)
        target = [350, 300, 260, 220, 180][n - 1]
        result["flow_budget_ms"] = target
        result["score"] = round(
            0.65 * statistics.mean(x["score"] for x in result["checks"])
            + 0.35 * (85 + 15 * max(0, 1 - median(times) / target)),
            2,
        )
        require(median(times) < target and result["score"] >= gate, "整体时延或得分不达标")
        result["pass"] = True
        print(
            n,
            len(result["checks"]),
            min(x["score"] for x in result["checks"]),
            result["score"],
            result["cross"],
            times,
            flush=True,
        )
    except Exception:
        result.update(error=traceback.format_exc().replace(str(ROOT), "<project>"), score=0)
        raise
    finally:
        stamp = datetime.now().strftime("%H%M%S%f")
        (out / f"AC{n}-{stamp}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
        )


if __name__ == "__main__":
    for n in map(int, sys.argv[1:]) if len(sys.argv) > 1 else range(1, 6):
        run(n)
