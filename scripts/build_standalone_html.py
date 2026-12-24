"""Compile a validated, strictly local snapshot. No browser data is read or uploaded."""

import json, hashlib, sqlite3, sys
from tempfile import NamedTemporaryFile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.db_service import checked, parse_rfc4180_csv, DEFAULT_DB_PATH, SEGMENT_KEYWORDS
from services.evidence import read_public, verify_public

TABLES = dict(
    enterprises="dim_enterprise",
    metrics="fact_enterprise_metrics",
    qualifications="fact_qualification",
    chainMappings="rel_enterprise_chain",
    taxonomy="dim_chain_taxonomy",
    supplyEdges="rel_supply_chain",
    auditLogs="sys_audit_log",
)
OUT = ROOT / "standalone_web" / "北京AI企业画像_V5.html"


def strict(data):
    return (
        json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        .replace("<", r"\u003c")
        .replace(">", r"\u003e")
        .replace("&", r"\u0026")
    )


def snapshot(db=DEFAULT_DB_PATH):
    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as c:
        c.row_factory = sqlite3.Row
        c.execute("BEGIN")
        if c.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("外键不一致")
        data = {
            k: [
                dict(r)
                for r in c.execute(
                    "SELECT * FROM "
                    + t
                    + (" ORDER BY log_id DESC" if k == "auditLogs" else " ORDER BY rowid")
                )
            ]
            for k, t in TABLES.items()
        }
        data["publicRows"] = verify_public(read_public(c))
    for row in data["publicRows"]:
        checked(row["credit_code"])
        if any(
            row.get(key) and not row[key].startswith("https://")
            for key in ("source", "registration", "extra")
        ):
            raise ValueError("不支持的资料链接")
    for key in TABLES:
        if key == "auditLogs":
            continue
        for r in data[key]:
            if any(set(str(value)) & set("<>\"'&\\") for value in r.values()):
                raise ValueError("离线快照字段含不支持的标记字符，请先复核 " + key)
    codes = {checked(r["credit_code"]) for r in data["enterprises"]}
    main = [r["credit_code"] for r in data["chainMappings"] if r["role_type"] == "主环节"]
    if len(main) != len(codes) or set(main) != codes or {m["credit_code"] for m in data["metrics"]} != codes:
        raise ValueError("主环节或要素记录缺失或重复")
    if any(not isinstance(e["dependency_weight"], (float, int))
           or not 0 < e["dependency_weight"] <= 1 for e in data["supplyEdges"]):
        raise ValueError("依赖权重缺失或超出 (0, 1]，请核对后再编译")
    pairs = {(r["upstream_credit_code"], r["downstream_credit_code"]) for r in data["supplyEdges"]}
    if len(pairs) != len(data["supplyEdges"]) or any(u == v for u, v in pairs):
        raise ValueError("边重复或自环")
    # A financing round alone cannot establish public disclosure.
    stock = {e["credit_code"]: (e["stock_code"] or "").strip() for e in data["enterprises"]}
    for r in data["metrics"]:
        if r["revenue_2025_yi"] is None:
            continue
        code = stock[r["credit_code"]]
        if code in ("", "未知", "待核", "-") or "未上市" in code or "未上市" in (r["capital_stage"] or ""):
            raise ValueError("请核查营收来源及上市状态")
    data["demoIncremental"], errors = parse_rfc4180_csv(
        next((ROOT / "data").glob("增量*.csv")).read_text(encoding="utf-8-sig")
    )
    if errors:
        raise ValueError(errors)
    data["keywords"] = {
        k: dict(name=v["name"], layer=v["layer"], kw=v["keywords"]) for k, v in SEGMENT_KEYWORDS.items()
    }
    data["version"] = hashlib.sha256(strict(data).encode()).hexdigest()[:16]
    return data


def build(out=OUT, db=DEFAULT_DB_PATH):
    template = (ROOT / "web/template.html").read_text(encoding="utf8")
    js = "\n".join(
        (ROOT / "web" / name).read_text(encoding="utf8") for name in ("platform.js", "research.js", "public_study.js", "word.js", "governance_plus.js", "production_core.js", "map_and_ai.js")
    )
    from services.source_notes import source_notes
    data = snapshot(db)
    # Leave the database storage key unchanged for read-only source annotations.
    js = "const SOURCE_NOTES = " + strict(source_notes(data["publicRows"])) + ";\n" + js
    from services.public_research import partnerships
    events = partnerships(data["publicRows"], data["publicRows"])
    js = "const PUBLIC_PARTNERS = " + strict(events) + ";\n" + js
    from services.public_sixdim import public_sixdim
    js = "const PUBLIC_SIXDIM = " + strict(public_sixdim(data["publicRows"])) + ";\n" + js
    from services.filings import filings
    js = "const FILINGS = " + strict(filings()) + ";\n" + js
    from services.roster import roster
    js = "const ROSTER = " + strict(roster(data["publicRows"])) + ";\n" + js
    html = template.replace("/*SCRIPT*/", js).replace("/*JSON*/", strict(data))
    out.parent.mkdir(exist_ok=True, parents=True)
    # Unique file, same filesystem. Do not truncate an unrelated .tmp or expose partial output.
    with NamedTemporaryFile(dir=out.parent, prefix=".html-", suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        f.write(html.encode("utf8"))
    tmp.replace(out)
    return out


if __name__ == "__main__":
    print(build())
