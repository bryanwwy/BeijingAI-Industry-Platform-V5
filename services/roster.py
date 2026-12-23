"""Immutable qualification index. No AI labels from the company name."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from services.db_service import checked

ROSTER = Path(__file__).resolve().parents[1] / "data/roster.json"
DIGEST = "696b4b14aeddbbe61207b47e73904cc48381928bee58413de7cb577138ce6b16"
PENDING = "未核 AI 关联"

# GB 32100-2015 / GB/T 2260 Beijing registration authority administrative division codes.
GB32100_BEIJING_DISTRICTS = {
    "110101": "东城区",
    "110102": "西城区",
    "110105": "朝阳区",
    "110106": "丰台区",
    "110107": "石景山区",
    "110108": "海淀区",
    "110109": "门头沟区",
    "110111": "房山区",
    "110112": "通州区",
    "110113": "顺义区",
    "110114": "昌平区",
    "110115": "大兴区",
    "110116": "怀柔区",
    "110117": "平谷区",
    "110118": "密云区",
    "110119": "延庆区",
    "110302": "经开区",
    "110400": "经开区",
}


def gb32100_district(code):
    """Map GB 32100-2015 digits 3-8 to a Beijing district group, or None."""
    return GB32100_BEIJING_DISTRICTS.get(checked(code)[2:8])


@lru_cache(maxsize=1)
def _decode(raw):
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("认定名录与已校验附件快照不一致")
    base = json.loads(raw)
    seen = set()
    serials = [0] * len(base['batches'])
    for batch, serial, name, code, area in base["rows"]:
        serials[batch-1] += 1
        if (serials[batch-1] != serial or checked(code) != code or (batch, code) in seen
                or not name.strip() or not area.strip()):
            raise ValueError("序号、代码或区域异常")
        seen.add((batch, code))
    if serials != [2587, 300, 762, 597, 298, 691, 1033, 707, 365, 538, 507, 566, 292, 672]:
        raise ValueError("认定附件缺行")
    return base


def roster(public, path=ROSTER):
    base = _decode(path.read_bytes())
    match = {r["credit_code"]: r for r in public}
    if len(match) != len(public):
        raise ValueError("重复的研究主体")
    rows = []
    linked = set()
    for b, n, name, code, area in base["rows"]:
        item = match.get(code)
        meta = base["batches"][b-1]
        status = PENDING
        if item and item["source"] == meta["url"]:
            grouped = area_group(area)
            if item["enterprise_name"] != name or item["district"] != grouped:
                raise ValueError("认定名录与研究档案不一致")
            if meta["area"] != "注册区域":
                # 仅列“所属区”的批次，必须与 GB 32100 登记区划码一致且在备注中显式披露边界
                if gb32100_district(code) != grouped or "GB 32100" not in (item.get("note") or ""):
                    raise ValueError("仅列所属区的批次缺少区划双印证或边界说明")
            status = item["proof_kind"]
            linked.add(code)
        elif item and item["enterprise_name"] != name:
            status = "同码异名待核"
        elif item:
            status = item["proof_kind"]
        rows.append([b, n, name, code, area, status])
    if {r["credit_code"] for r in public if r["identity_basis"] == "批次认定"} - linked:
        raise ValueError("缺少对应批次的认定依据")
    return dict(rows=rows, batches=[dict(m) for m in base["batches"]],
                repairs=[dict(m) for m in base["repairs"]])


def area_group(area):
    if area == "经济技术开发区":
        return "经开区"
    return area if area.endswith("区") else area + "区"


def has_profile(status):
    return status not in {PENDING, "同码异名待核"}
