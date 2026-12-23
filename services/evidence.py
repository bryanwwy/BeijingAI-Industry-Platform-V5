"""独立的披露样本，标签不改写来源。"""

import json
from pathlib import Path
from urllib.parse import urlsplit

from services.analytics_engine import TIER_ORDER
from services.db_service import checked
from services.llm_tagger import SEGMENT_KEYWORDS


IDENTITY_BASES = ("定期报告", "批次认定")
PROOF_KINDS = ("产品与服务", "专利申请", "业务关联", "待核")
PROOF_FIELDS = ("identity_basis", "proof_kind", "proof_url", "proof_locator")


def validated(row):
    """Validate provenance structure. Source claims still require human review."""
    r = dict(registration=None, extra=None, note="")
    r.update(row)
    r["credit_code"] = checked(r.get("credit_code"))
    for field in ("enterprise_name", "district", "product", "source", "period"):
        if not isinstance(r.get(field), str) or not r[field].strip():
            raise ValueError(f"{r['credit_code']} 缺少 {field}")
        r[field] = r[field].strip()
    if r.get("segment_code") not in SEGMENT_KEYWORDS:
        raise ValueError("产业环节不在字典内")
    qs = r.get("qualifications")
    if (not isinstance(qs, list) or not qs or any(q not in TIER_ORDER for q in qs)
            or len(set(qs)) != len(qs)):
        raise ValueError("缺少有效身份或存在重复身份")
    if r.get("identity_basis") not in IDENTITY_BASES:
        raise ValueError("缺少或不支持的身份来源 identity_basis")
    if r.get("proof_kind") not in PROOF_KINDS:
        raise ValueError("缺少或不支持的关联依据 proof_kind")
    for field in ("proof_url", "proof_locator"):
        if not isinstance(r.get(field), str) or not r[field].strip():
            raise ValueError(f"缺少关联证据 {field}")
    for field in ("source", "registration", "extra", "proof_url"):
        url = r[field]
        if url in (None, ""):
            continue
        if not isinstance(url, str) or any(c.isspace() for c in url):
            raise ValueError(f"资料链接格式错误 {field}")
        parsed = urlsplit(url)
        if not url.startswith("https://") or not parsed.hostname or parsed.username is not None:
            raise ValueError(f"资料链接格式错误 {field}")
    return r


def install(c, rows):
    """A batch is atomic even if the caller catches the exception inside its transaction."""
    records = [validated(row) for row in rows]
    c.execute("SAVEPOINT disclosure_batch")
    try:
        c.executemany(
            """INSERT INTO public_enterprise
            (credit_code,enterprise_name,district,segment_code,product,period,source,registration,extra,note,
             identity_basis,proof_kind,proof_url,proof_locator)
            VALUES (:credit_code,:enterprise_name,:district,:segment_code,:product,:period,:source,:registration,:extra,:note,
                    :identity_basis,:proof_kind,:proof_url,:proof_locator)""",
            records,
        )
        c.executemany(
            "INSERT INTO public_qualification VALUES (?,?)",
            ((r["credit_code"], q) for r in records for q in r["qualifications"]),
        )
    except Exception:
        c.execute("ROLLBACK TO disclosure_batch")
        raise
    finally:
        c.execute("RELEASE disclosure_batch")


def read_public(c):
    rows = c.execute("SELECT * FROM public_enterprise ORDER BY credit_code")
    fields = [r[0] for r in rows.description]
    data = {row[0]: dict(zip(fields, row), qualifications=[]) for row in rows}
    for cc, q in c.execute("SELECT * FROM public_qualification ORDER BY credit_code,qualification_type"):
        data[checked(cc)]["qualifications"].append(q)
    return [validated(r) for r in data.values()]


def annotate(db, cc, tags, segment):
    if not isinstance(segment, str) or segment not in SEGMENT_KEYWORDS:
        raise ValueError("请选择标准产业链环节")
    with db._write() as c:
        if not c.execute(
            "UPDATE public_enterprise SET tags=?,segment_code=? WHERE credit_code=?",
            (tags, segment, checked(cc)),
        ).rowcount:
            raise KeyError(cc)
        db.log_audit(c, "PUBLIC_ANNOTATION", f"{segment} · {tags}", cc)



def verify_public(rows, manifest=None):
    """Match a publication to the reviewed source ledger. Annotations remain editable."""
    if manifest is None:
        manifest = Path(__file__).resolve().parents[1] / "data" / "disclosures.json"
    reference = [validated(r) for r in json.loads(Path(manifest).read_text(encoding="utf8"))]
    expected = {r["credit_code"]: r for r in reference}
    found = {r["credit_code"]: r for r in rows}
    if len(expected) != len(reference) or len(found) != len(rows):
        raise ValueError("披露清单包含重复主体")
    if not expected or expected.keys() != found.keys():
        raise ValueError("披露主体与来源清单不符，请逐户核实")
    for cc, source in expected.items():
        record = found[cc]
        for key in ("source", "product", "period", "enterprise_name", "district",
                    "registration", "extra", "note", "qualifications", *PROOF_FIELDS):
            left, right = record[key], source[key]
            if key == "qualifications":
                left, right = sorted(left), sorted(right)
            if left != right:
                raise ValueError(f"披露资料与清单不符 {cc} · {key}")
    return rows


def match_registration(record, header, entry):
    """Require a same-entity link to the original four-column registration row.

    The source must be checked separately. A district of administration alone
    does not establish the registration district.
    """
    if tuple(header) != ("序号", "企业名称", "统一社会信用代码", "注册区域"):
        raise ValueError("附件没有明确的注册区域")
    serial, name, code, district = entry
    if not str(serial).isdigit() or int(serial) < 1:
        raise ValueError("无效的公告序号")
    if (name, checked(code), district) != (
        record["enterprise_name"], checked(record["credit_code"]), record["district"]
    ):
        raise ValueError("企业全称、代码或注册区与公告不符")
    return int(serial)
