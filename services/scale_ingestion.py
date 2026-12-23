"""Province & municipality-scale ingestion, GB/T 2260 division parsing, and entity resolution.

Designed to scale the Beijing AI V5 platform to any Chinese province or
municipality (100,000–1,000,000+ enterprises) while strictly preserving
GB 32100-2015 MOD-31 primary-key integrity, field-level lineage priority,
and null-revenue authenticity rules.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import unicodedata
from collections import defaultdict, OrderedDict
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple, Any, Iterable

from services.db_service import verify_gb32100_credit_code, merge_tags
from services.roster import GB32100_BEIJING_DISTRICTS

# GB/T 2260 Provincial administrative division codes (all 31 mainland + HK/MO/TW)
GB2260_PROVINCES: Dict[str, str] = {
    "11": "北京市", "12": "天津市", "13": "河北省", "14": "山西省", "15": "内蒙古自治区",
    "21": "辽宁省", "22": "吉林省", "23": "黑龙江省",
    "31": "上海市", "32": "江苏省", "33": "浙江省", "34": "安徽省", "35": "福建省",
    "36": "江西省", "37": "山东省",
    "41": "河南省", "42": "湖北省", "43": "湖南省", "44": "广东省", "45": "广西壮族自治区",
    "46": "海南省",
    "50": "重庆市", "51": "四川省", "52": "贵州省", "53": "云南省", "54": "西藏自治区",
    "61": "陕西省", "62": "甘肃省", "63": "青海省", "64": "宁夏回族自治区", "65": "新疆维吾尔自治区",
    "71": "台湾省", "81": "香港特别行政区", "82": "澳门特别行政区",
}

MUNICIPALITIES = {"11", "12", "31", "50"}

# Key prefecture-level cities & national AI hub districts (extensible via external JSON/DB)
GB2260_CITIES: Dict[str, str] = {
    "1101": "北京市", "1103": "北京经开区", "1104": "北京经开区",
    "1201": "天津市", "3101": "上海市", "5001": "重庆市",
    "3201": "南京市", "3202": "无锡市", "3205": "苏州市", "3204": "常州市",
    "3301": "杭州市", "3302": "宁波市", "3303": "温州市",
    "3401": "合肥市", "3501": "福州市", "3502": "厦门市",
    "3701": "济南市", "3702": "青岛市",
    "4101": "郑州市", "4201": "武汉市", "4301": "长沙市",
    "4401": "广州市", "4403": "深圳市", "4404": "珠海市", "4406": "佛山市", "4419": "东莞市",
    "5101": "成都市", "5201": "贵阳市", "6101": "西安市",
    "2101": "沈阳市", "2102": "大连市",
}

GB2260_DISTRICTS: Dict[str, str] = {
    **GB32100_BEIJING_DISTRICTS,
    # Shanghai core AI districts
    "310101": "黄浦区", "310104": "徐汇区", "310105": "长宁区", "310106": "静安区",
    "310110": "杨浦区", "310112": "闵行区", "310115": "浦东新区",
    # Shenzhen & Guangzhou core AI districts
    "440303": "罗湖区", "440304": "福田区", "440305": "南山区", "440306": "宝安区",
    "440307": "龙岗区", "440309": "龙华区", "440311": "光明区",
    "440106": "天河区", "440112": "黄埔区", "440105": "海珠区", "440115": "南沙区",
    # Hangzhou / Suzhou / Nanjing / Chengdu / Wuhan / Hefei / Xi'an
    "330106": "西湖区", "330108": "滨江区", "330110": "余杭区",
    "320505": "虎丘区", "320506": "吴中区", "320507": "相城区", "320508": "姑苏区", "320571": "苏州工业园区",
    "320102": "玄武区", "320114": "雨花台区", "320115": "江宁区",
    "510107": "武侯区", "510109": "成都高新区", "510116": "双流区",
    "420111": "洪山区", "420115": "江夏区", "420185": "武汉东湖高新区",
    "340104": "蜀山区", "340171": "合肥高新区",
    "610113": "雁塔区", "610171": "西安高新区",
}

# Authoritative source trust ranking for multi-source provincial data fusion
SOURCE_PRIORITY: Dict[str, int] = {
    "市场监管/工商登记": 100,
    "上市定期报告": 95,
    "工信部/省市经信部门": 90,
    "国家网信办备案": 85,
    "知识产权局/专利": 80,
    "政府采购/招投标": 75,
    "企业官网/公开年报": 60,
    "研究员人工标注": 50,
    "外部抓取/未核": 30,
}

# Protected numeric fields that MUST NEVER be fabricated from lower-trust sources
REVENUE_TRUSTED_SOURCES = {"上市定期报告", "市场监管/工商登记"}

_REGION_SUFFIXES = (
    "特别行政区", "自治区", "自治州", "自治县", "经济技术开发区", "高新技术产业开发区",
    "高新区", "经开区", "示范区", "工业园区", "新区", "园区", "市", "区", "县", "旗", "盟",
)


def normalize_region_name(raw: str) -> str:
    """Normalize any Chinese city/district/zone name without corrupting non-district names."""
    text = str(raw or "").strip()
    if not text:
        return ""
    if text in ("经济技术开发区", "北京经济技术开发区", "亦庄开发区"):
        return "经开区"
    for suffix in _REGION_SUFFIXES:
        if text.endswith(suffix):
            return text
    return text + "区"


def parse_gb32100_region(credit_code: str) -> Dict[str, Any]:
    """Parse province/city/district partition keys directly from GB 32100 digits 3–8."""
    cc = str(credit_code or "").strip().upper()
    ok, msg = verify_gb32100_credit_code(cc)
    if not ok:
        raise ValueError(f"信用代码非法: {msg}")
    div6 = cc[2:8]
    prov_code = div6[:2]
    city_code = div6[:4]
    prov_name = GB2260_PROVINCES.get(prov_code, f"未知省码({prov_code})")
    is_municipality = prov_code in MUNICIPALITIES
    city_name = prov_name if is_municipality else GB2260_CITIES.get(city_code, f"{prov_name}-{city_code}")
    dist_name = GB2260_DISTRICTS.get(div6, f"区划码{div6}")
    return {
        "credit_code": cc,
        "division_code": div6,
        "province_code": prov_code,
        "province_name": prov_name,
        "city_code": city_code,
        "city_name": city_name,
        "district_code": div6,
        "district_name": dist_name,
        "is_municipality": is_municipality,
        "known_province": prov_code in GB2260_PROVINCES,
        "known_district": div6 in GB2260_DISTRICTS,
    }


def normalize_enterprise_name(name: str) -> str:
    """Canonical legal-name normalization for cross-source matching."""
    text = unicodedata.normalize("NFKC", str(name or "")).strip()
    text = re.sub(r"\s+", "", text)
    text = text.replace("（", "(").replace("）", ")")
    # Normalize common corporate suffix aliases without dropping core identity
    text = re.sub(r"有限责任公司$", "有限公司", text)
    return text


def _name_bigrams(norm_name: str) -> set[str]:
    clean = re.sub(r"\([^)]{1,8}\)", "", norm_name)
    clean = re.sub(
        r"(有限公司|股份有限公司|集团|科技|技术|信息|北京|上海|深圳|广州|广东|浙江|江苏|四川|杭州|苏州|南京|成都|武汉|西安|合肥|天津|重庆)",
        "",
        clean,
    )
    if len(clean) < 2:
        clean = norm_name
    return {clean[i:i + 2] for i in range(max(1, len(clean) - 1))}


_BRANCH_RE = re.compile(r"(分公司|分支机构|营业部|办事处|分厂|分院)$")


def detect_branch_entity(enterprise_name: str) -> Dict[str, Any]:
    """Identify branch/subsidiary suffix to prevent false-merging branches into headquarters."""
    norm = normalize_enterprise_name(enterprise_name)
    m = _BRANCH_RE.search(norm)
    return {
        "enterprise_name": enterprise_name,
        "is_branch": bool(m),
        "branch_marker": m.group(1) if m else None,
    }


class EntityResolver:
    """O(1)-blocked enterprise entity resolver scaling to 100k–1M+ provincial records.

    Resolves external disclosures (filings, patents, tenders) that may lack an
    18-digit credit_code back to canonical GB 32100 entities without O(N^2) scans.
    """

    def __init__(self) -> None:
        self._by_code: Dict[str, Dict[str, Any]] = {}
        self._by_norm_name: Dict[str, List[str]] = defaultdict(list)
        self._by_alias: Dict[str, List[str]] = defaultdict(list)
        self._bigram_index: Dict[str, set[str]] = defaultdict(set)

    def register_alias(self, credit_code: str, alias: str) -> None:
        """Bind a verified short name or historical legal name to an existing entity."""
        cc = str(credit_code or "").strip().upper()
        if cc not in self._by_code:
            raise KeyError(f"未注册信用代码: {cc}")
        norm_a = normalize_enterprise_name(alias)
        if not norm_a:
            return
        if cc not in self._by_alias[norm_a]:
            self._by_alias[norm_a].append(cc)

    def add(self, credit_code: str, enterprise_name: str, extra: Optional[Dict[str, Any]] = None) -> None:
        ok, msg = verify_gb32100_credit_code(credit_code)
        if not ok:
            raise ValueError(msg)
        cc = credit_code.strip().upper()
        norm = normalize_enterprise_name(enterprise_name)
        if cc in self._by_code:
            old_entry = self._by_code[cc]
            old_norm = old_entry["norm_name"]
            if old_norm != norm and cc in self._by_norm_name.get(old_norm, []):
                self._by_norm_name[old_norm].remove(cc)
            for old_bg in old_entry.get("bigrams", ()):
                self._bigram_index[old_bg].discard(cc)
                if not self._bigram_index[old_bg]:
                    del self._bigram_index[old_bg]
        self._by_code[cc] = {
            "credit_code": cc,
            "enterprise_name": enterprise_name.strip(),
            "norm_name": norm,
            "bigrams": _name_bigrams(norm),
            **(extra or {}),
        }
        if cc not in self._by_norm_name[norm]:
            self._by_norm_name[norm].append(cc)
        for bg in self._by_code[cc]["bigrams"]:
            self._bigram_index[bg].add(cc)

    def bulk_load(self, records: Iterable[Dict[str, Any]]) -> int:
        count = 0
        for rec in records:
            self.add(rec["credit_code"], rec["enterprise_name"], rec)
            count += 1
        return count

    def resolve(
        self,
        enterprise_name: str = "",
        credit_code: Optional[str] = None,
        min_jaccard: float = 0.72,
    ) -> Dict[str, Any]:
        """Resolve an incoming mention into a deterministic match status."""
        if credit_code:
            cc = str(credit_code).strip().upper()
            ok, msg = verify_gb32100_credit_code(cc)
            if not ok:
                return {"status": "INVALID_CODE", "reason": msg, "credit_code": None}
            if cc in self._by_code:
                stored = self._by_code[cc]
                if enterprise_name and normalize_enterprise_name(enterprise_name) != stored["norm_name"]:
                    return {
                        "status": "CODE_NAME_MISMATCH",
                        "credit_code": cc,
                        "stored_name": stored["enterprise_name"],
                        "incoming_name": enterprise_name,
                    }
                return {"status": "EXACT_CODE", "credit_code": cc, "confidence": 1.0}
            return {"status": "NEW_VALID_CODE", "credit_code": cc, "confidence": 1.0}

        norm = normalize_enterprise_name(enterprise_name)
        if not norm:
            return {"status": "UNMATCHED", "credit_code": None, "confidence": 0.0}
        exact_codes = self._by_norm_name.get(norm, [])
        if len(exact_codes) == 1:
            return {"status": "EXACT_NORM_NAME", "credit_code": exact_codes[0], "confidence": 0.98}
        if len(exact_codes) > 1:
            return {"status": "AMBIGUOUS_CONFLICT", "candidates": list(exact_codes), "confidence": 0.5}

        alias_codes = self._by_alias.get(norm, [])
        if len(alias_codes) == 1:
            return {"status": "EXACT_ALIAS", "credit_code": alias_codes[0], "confidence": 0.95}
        if len(alias_codes) > 1:
            return {"status": "AMBIGUOUS_CONFLICT", "candidates": list(alias_codes), "confidence": 0.5}

        if detect_branch_entity(enterprise_name)["is_branch"]:
            return {"status": "BRANCH_REVIEW_REQUIRED", "credit_code": None, "confidence": 0.0}

        # Blocking lookup via character bigrams (bounded candidate cap to prevent high-freq explosion)
        q_bg = _name_bigrams(norm)
        cand_hits: Dict[str, int] = defaultdict(int)
        for bg in q_bg:
            posting = self._bigram_index.get(bg)
            if not posting or len(posting) > 2500:
                continue
            for cc in posting:
                cand_hits[cc] += 1
        scored = []
        for cc, inter in cand_hits.items():
            c_bg = self._by_code[cc]["bigrams"]
            union = len(q_bg | c_bg)
            jacc = inter / union if union else 0.0
            if jacc >= min_jaccard:
                scored.append((jacc, cc))
        scored.sort(reverse=True)
        if not scored:
            return {"status": "UNMATCHED", "credit_code": None, "confidence": 0.0}
        if len(scored) > 1 and (scored[0][0] - scored[1][0]) < 0.08:
            return {
                "status": "AMBIGUOUS_CONFLICT",
                "candidates": [cc for _, cc in scored[:5]],
                "confidence": round(scored[0][0], 3),
            }
        return {
            "status": "FUZZY_REVIEW_REQUIRED",
            "credit_code": scored[0][1],
            "matched_name": self._by_code[scored[0][1]]["enterprise_name"],
            "confidence": round(scored[0][0], 3),
        }


def resolve_entity_merge(
    existing: Optional[Dict[str, Any]],
    incoming: Dict[str, Any],
    incoming_source: str,
    existing_lineage: Optional[Dict[str, str]] = None,
) -> Tuple[Dict[str, Any], Dict[str, str], List[str]]:
    """Field-level lineage merge preventing low-trust overwrite or revenue fabrication."""
    merged = dict(existing or {})
    lineage = dict(existing_lineage or {})
    conflicts: List[str] = []
    in_prio = SOURCE_PRIORITY.get(incoming_source, 30)

    for key, val in incoming.items():
        if val is None or val == "":
            continue
        if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
            conflicts.append(f"{key}:拒绝NaN/Inf")
            continue
        if key in ("revenue_yi", "revenue_2025_yi") and incoming_source not in REVENUE_TRUSTED_SOURCES:
            conflicts.append(f"{key}:来源[{incoming_source}]无权写入营收，已置空保护")
            continue
        if key == "custom_tags":
            merged[key] = merge_tags(merged.get(key, ""), val)
            lineage[key] = incoming_source
            continue
        old_val = merged.get(key)
        old_src = lineage.get(key, "外部抓取/未核")
        old_prio = SOURCE_PRIORITY.get(old_src, 30)
        if old_val in (None, "") or in_prio >= old_prio:
            merged[key] = val
            lineage[key] = incoming_source
        elif old_val != val:
            conflicts.append(f"{key}:保留高可信来源[{old_src}]，忽略[{incoming_source}]覆盖")
    return merged, lineage, conflicts


@dataclass
class IngestChunkReport:
    batch_id: str
    chunk_index: int
    valid_records: List[Dict[str, Any]]
    rejected_records: List[Dict[str, Any]]
    source_digest: str
    stats: Dict[str, int] = field(default_factory=dict)


# Heterogeneous provincial/municipal CSV header drift mapping
SCHEMA_ALIAS_MAP: Dict[str, Tuple[str, ...]] = {
    "credit_code": ("credit_code", "统一社会信用代码", "统一信用码", "信用代码", "纳税人识别号", "uscc"),
    "enterprise_name": ("enterprise_name", "企业法定全称", "企业名称", "公司全称", "公司名称", "单位名称", "主体名称"),
    "short_name": ("short_name", "企业简称", "简称"),
    "district": ("district", "注册区域", "注册区", "所属区", "所属区县", "注册地", "所在区县", "行政区"),
    "product": ("product", "核心产品", "主营产品", "代表产品", "业务描述", "经营范围"),
    "segment_code": ("segment_code", "环节代码", "产业链环节"),
    "revenue_yi": ("revenue_yi", "revenue_2025_yi", "营业收入亿元", "营收亿元"),
    "invention_patents": ("invention_patents", "发明专利数", "有效发明专利"),
}


def detect_schema_drift(headers: Iterable[str]) -> Dict[str, Any]:
    """Detect provincial column-name drift and map heterogeneous headers to canonical fields."""
    raw_list = [str(h or "").lstrip("\ufeff").strip() for h in headers]
    mapped: Dict[str, str] = {}
    drifted: Dict[str, str] = {}
    reverse_lookup = {
        alias.lower(): canon
        for canon, aliases in SCHEMA_ALIAS_MAP.items()
        for alias in aliases
    }
    unmapped: List[str] = []
    for h in raw_list:
        canon = reverse_lookup.get(h.lower())
        if canon and canon not in mapped:
            mapped[canon] = h
            if h != canon:
                drifted[canon] = h
        else:
            unmapped.append(h)
    missing_required = [req for req in ("credit_code", "enterprise_name") if req not in mapped]
    return {
        "mapped": mapped,
        "drifted": drifted,
        "unmapped": unmapped,
        "missing_required": missing_required,
        "compatible": len(missing_required) == 0,
    }


@dataclass
class IngestPipelineManifest:
    """Cross-chunk reconciliation manifest with dead-letter CSV export."""
    source_name: str
    chunks_count: int = 0
    valid_total: int = 0
    rejected_total: int = 0
    relocated_total: int = 0
    batch_digests: List[str] = field(default_factory=list)
    dead_letters: List[Dict[str, Any]] = field(default_factory=list)

    def record_chunk(self, chunk: "IngestChunkReport") -> None:
        self.chunks_count += 1
        self.valid_total += len(chunk.valid_records)
        self.rejected_total += len(chunk.rejected_records)
        self.relocated_total += sum(1 for r in chunk.valid_records if r.get("division_mismatch"))
        self.batch_digests.append(chunk.source_digest)
        self.dead_letters.extend(chunk.rejected_records)

    def export_dead_letter_csv(self) -> str:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["line", "credit_code", "reason"])
        writer.writeheader()
        for item in self.dead_letters:
            writer.writerow({
                "line": item.get("line", ""),
                "credit_code": item.get("credit_code", ""),
                "reason": item.get("reason", ""),
            })
        return buf.getvalue()

    def summary(self) -> Dict[str, Any]:
        return {
            "source_name": self.source_name,
            "chunks_count": self.chunks_count,
            "valid_total": self.valid_total,
            "rejected_total": self.rejected_total,
            "relocated_total": self.relocated_total,
            "pass_rate_pct": round(100.0 * self.valid_total / max(1, self.valid_total + self.rejected_total), 2),
        }


def stream_ingest_csv(
    text_stream: io.TextIOBase,
    source_name: str = "工信部/省市经信部门",
    chunk_size: int = 5000,
    seen_batch_digests: Optional[set[str]] = None,
    max_seen_window: Optional[int] = None,
) -> Iterator[IngestChunkReport]:
    """Constant-memory chunked RFC-4180 CSV ingestion with GB 32100 hard gate."""
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须为正整数")
    reader = csv.DictReader(text_stream, strict=True)
    if not reader.fieldnames:
        raise ValueError("CSV 表头缺失")
    cleaned_headers = [fn.lstrip("\ufeff").strip() for fn in reader.fieldnames]
    if any(not h for h in cleaned_headers) or len(set(cleaned_headers)) != len(cleaned_headers):
        raise ValueError("CSV 表头存在空列名或重复列名")
    reader.fieldnames = cleaned_headers
    drift_info = detect_schema_drift(cleaned_headers)
    col_cc = drift_info["mapped"].get("credit_code")
    col_name = drift_info["mapped"].get("enterprise_name")
    col_short = drift_info["mapped"].get("short_name")
    col_dist = drift_info["mapped"].get("district")
    col_prod = drift_info["mapped"].get("product")
    col_rev = drift_info["mapped"].get("revenue_yi")

    chunk_hasher = hashlib.sha256()
    valid: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    chunk_idx = 0
    seen_in_stream: OrderedDict[str, None] = OrderedDict()

    line_no = 1
    while True:
        try:
            row = next(reader)
            line_no += 1
        except StopIteration:
            break
        except csv.Error as exc:
            line_no += 1
            rejected.append({"line": line_no, "reason": f"CSV语法错误:{exc}"})
            continue

        raw_sig = json.dumps(row, ensure_ascii=False, sort_keys=True)
        chunk_hasher.update(raw_sig.encode("utf-8"))
        if None in row or None in row.values():
            rejected.append({"line": line_no, "reason": "列数异常", "raw": row})
        else:
            cc = str((row.get(col_cc) if col_cc else None) or row.get("credit_code") or row.get("统一社会信用代码") or "").strip().upper()
            ok, msg = verify_gb32100_credit_code(cc)
            ename = str(
                (row.get(col_name) if col_name else None)
                or row.get("enterprise_name")
                or row.get("企业法定全称")
                or (row.get(col_short) if col_short else None)
                or row.get("short_name")
                or ""
            ).strip()
            if not ok:
                rejected.append({"line": line_no, "credit_code": cc, "reason": msg})
            elif not ename:
                rejected.append({"line": line_no, "credit_code": cc, "reason": "缺少企业名称"})
            elif cc in seen_in_stream:
                rejected.append({"line": line_no, "credit_code": cc, "reason": "批次内重复信用代码"})
            else:
                seen_in_stream[cc] = None
                if max_seen_window and len(seen_in_stream) > max_seen_window:
                    seen_in_stream.popitem(last=False)
                region = parse_gb32100_region(cc)
                raw_dist = (row.get(col_dist) if col_dist else None) or row.get("district") or row.get("注册区") or row.get("所属区") or region["district_name"]
                norm_dist = normalize_region_name(raw_dist)
                div_mismatch = bool(
                    region["known_district"]
                    and raw_dist
                    and norm_dist != region["district_name"]
                )
                # Guard revenue authenticity on ingestion
                rev_raw = (row.get(col_rev) if col_rev else None) or row.get("revenue_yi") or row.get("revenue_2025_yi")
                rev_val = None
                if rev_raw not in (None, "") and source_name in REVENUE_TRUSTED_SOURCES:
                    try:
                        parsed_rev = float(rev_raw)
                        if not (math.isnan(parsed_rev) or math.isinf(parsed_rev)) and parsed_rev >= 0:
                            rev_val = parsed_rev
                    except ValueError:
                        pass
                rec = {
                    **row,
                    "credit_code": cc,
                    "enterprise_name": ename,
                    "short_name": str((row.get(col_short) if col_short else None) or row.get("short_name") or ename[:12]).strip(),
                    "product": str((row.get(col_prod) if col_prod else None) or row.get("product") or "").strip(),
                    "province_code": region["province_code"],
                    "province_name": region["province_name"],
                    "city_code": region["city_code"],
                    "city_name": region["city_name"],
                    "district_code": region["district_code"],
                    "district": norm_dist,
                    "division_mismatch": div_mismatch,
                    "revenue_yi": rev_val,
                    "source_name": source_name,
                }
                valid.append(rec)

        if len(valid) + len(rejected) >= chunk_size:
            chunk_idx += 1
            digest = chunk_hasher.hexdigest()[:16]
            chunk_hasher = hashlib.sha256()
            if seen_batch_digests is not None and digest in seen_batch_digests:
                valid, rejected = [], []
                continue
            yield IngestChunkReport(
                batch_id=f"chunk-{chunk_idx}-{digest}",
                chunk_index=chunk_idx,
                valid_records=valid,
                rejected_records=rejected,
                source_digest=digest,
                stats={"valid": len(valid), "rejected": len(rejected)},
            )
            valid, rejected = [], []

    if valid or rejected:
        chunk_idx += 1
        digest = chunk_hasher.hexdigest()[:16]
        if seen_batch_digests is None or digest not in seen_batch_digests:
            yield IngestChunkReport(
                batch_id=f"chunk-{chunk_idx}-{digest}",
                chunk_index=chunk_idx,
                valid_records=valid,
                rejected_records=rejected,
                source_digest=digest,
                stats={"valid": len(valid), "rejected": len(rejected)},
            )


def stream_ingest_jsonl(
    text_stream: io.TextIOBase,
    source_name: str = "市场监管/工商登记",
    chunk_size: int = 5000,
    seen_batch_digests: Optional[set[str]] = None,
    max_seen_window: Optional[int] = None,
) -> Iterator[IngestChunkReport]:
    """Streaming JSONL ingestion for provincial event buses (Kafka/MQ exports)."""
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须为正整数")
    chunk_hasher = hashlib.sha256()
    valid: List[Dict[str, Any]] = []
    rejected: List[Dict[str, Any]] = []
    chunk_idx = 0
    seen_in_stream: OrderedDict[str, None] = OrderedDict()
    for line_no, raw_line in enumerate(text_stream, start=1):
        line = raw_line.strip()
        if not line:
            continue
        chunk_hasher.update(line.encode("utf-8"))
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("JSONL行必须是对象")
        except Exception as exc:
            rejected.append({"line": line_no, "reason": f"JSON解析失败:{exc}"})
            continue
        cc = str(row.get("credit_code") or "").strip().upper()
        ok, msg = verify_gb32100_credit_code(cc)
        ename = str(row.get("enterprise_name") or "").strip()
        if not ok:
            rejected.append({"line": line_no, "credit_code": cc, "reason": msg})
        elif not ename:
            rejected.append({"line": line_no, "credit_code": cc, "reason": "缺少企业名称"})
        elif cc in seen_in_stream:
            rejected.append({"line": line_no, "credit_code": cc, "reason": "批次内重复信用代码"})
        else:
            seen_in_stream[cc] = None
            if max_seen_window and len(seen_in_stream) > max_seen_window:
                seen_in_stream.popitem(last=False)
            region = parse_gb32100_region(cc)
            raw_dist = row.get("district") or region["district_name"]
            norm_dist = normalize_region_name(raw_dist)
            rev_raw = row.get("revenue_yi")
            rev_val = None
            if rev_raw not in (None, "") and source_name in REVENUE_TRUSTED_SOURCES:
                try:
                    v = float(rev_raw)
                    if not (math.isnan(v) or math.isinf(v)) and v >= 0:
                        rev_val = v
                except (TypeError, ValueError):
                    pass
            valid.append({
                **row,
                "credit_code": cc,
                "enterprise_name": ename,
                "short_name": str(row.get("short_name") or ename[:12]).strip(),
                "province_code": region["province_code"],
                "province_name": region["province_name"],
                "city_code": region["city_code"],
                "city_name": region["city_name"],
                "district_code": region["district_code"],
                "district": norm_dist,
                "division_mismatch": bool(region["known_district"] and raw_dist and norm_dist != region["district_name"]),
                "revenue_yi": rev_val,
                "source_name": source_name,
            })
        if len(valid) + len(rejected) >= chunk_size:
            chunk_idx += 1
            digest = chunk_hasher.hexdigest()[:16]
            chunk_hasher = hashlib.sha256()
            if seen_batch_digests is not None and digest in seen_batch_digests:
                valid, rejected = [], []
                continue
            yield IngestChunkReport(
                batch_id=f"jsonl-{chunk_idx}-{digest}",
                chunk_index=chunk_idx,
                valid_records=valid,
                rejected_records=rejected,
                source_digest=digest,
                stats={"valid": len(valid), "rejected": len(rejected)},
            )
            valid, rejected = [], []
    if valid or rejected:
        chunk_idx += 1
        digest = chunk_hasher.hexdigest()[:16]
        if seen_batch_digests is None or digest not in seen_batch_digests:
            yield IngestChunkReport(
                batch_id=f"jsonl-{chunk_idx}-{digest}",
                chunk_index=chunk_idx,
                valid_records=valid,
                rejected_records=rejected,
                source_digest=digest,
                stats={"valid": len(valid), "rejected": len(rejected)},
            )
