"""Verified six-dimension public evidence profiles and deterministic area-basis taxonomy.

Strict authenticity rules:
- Every record must bind to an existing credit_code + exact enterprise_name in public_enterprise.
- Unlisted enterprises must NEVER carry a non-null audited revenue figure (revenue_yi must be None).
- Every record requires an https:// source_url, report_period, and source_locator.
"""
import json
from pathlib import Path
from urllib.parse import urlsplit

from services.db_service import checked

PATH = Path(__file__).resolve().parents[1] / "data/public_sixdim.json"
AREA_BASES = ("注册区域直证", "所属区+GB32100双印证", "定期报告")


def area_basis(row):
    """Classify the statutory district provenance of a public disclosure record."""
    if row.get("identity_basis") == "定期报告":
        return "定期报告"
    if "GB 32100" in (row.get("note") or ""):
        return "所属区+GB32100双印证"
    return "注册区域直证"


def validate_sixdim_record(item, names):
    cc = checked(item.get("credit_code"))
    if cc not in names or names[cc] != item.get("enterprise_name"):
        raise ValueError(f"六维档案主体与公开库不符 {cc}")
    for field in ("report_period", "listing_status", "stock_code", "qual_detail",
                  "high_tech_status", "chain_role_note", "source_url", "source_locator"):
        val = item.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"六维档案缺少必填字段 {cc} · {field}")
    url = item["source_url"]
    parsed = urlsplit(url)
    if not url.startswith("https://") or not parsed.hostname or any(c.isspace() for c in url):
        raise ValueError(f"六维档案链接格式错误 {cc}")
    if item["high_tech_status"] not in ("是", "否", "未知"):
        raise ValueError(f"高企状态值非法 {cc}")
    # Strict authenticity rule: unlisted companies cannot carry audited revenue_yi
    if item.get("revenue_yi") is not None:
        if "未上市" in item["stock_code"] or "未上市" in item["listing_status"]:
            raise ValueError(f"未上市企业禁止填写年报营收 {cc}")
        if not isinstance(item["revenue_yi"], (int, float)) or item["revenue_yi"] < 0:
            raise ValueError(f"营收数值异常 {cc}")
    for num_field in ("invention_patents", "rd_headcount"):
        v = item.get(num_field)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0):
            raise ValueError(f"整型指标异常 {cc} · {num_field}")
    for flt_field in ("rd_expense_wan", "rd_ratio_pct"):
        v = item.get(flt_field)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0):
            raise ValueError(f"浮点指标异常 {cc} · {flt_field}")
    if item.get("rd_ratio_pct") is not None and item["rd_ratio_pct"] > 100:
        raise ValueError(f"研发人员占比超界 {cc}")
    return dict(item, credit_code=cc)


def public_sixdim(public_rows, path=PATH):
    """Return validated credit_code -> 6-dimension profile mapping bound to public_rows."""
    names = {checked(r["credit_code"]): r["enterprise_name"] for r in public_rows}
    if len(names) != len(public_rows):
        raise ValueError("公开样本含重复信用代码")
    raw = json.loads(Path(path).read_text(encoding="utf8"))
    out = {}
    for entry in raw:
        rec = validate_sixdim_record(entry, names)
        if rec["credit_code"] in out:
            raise ValueError(f"六维档案重复代码 {rec['credit_code']}")
        out[rec["credit_code"]] = rec
    return out
