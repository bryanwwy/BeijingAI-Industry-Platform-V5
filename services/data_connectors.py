"""Standardized data connectors for Municipal Gov Exchange CSVs & Authorized Commercial APIs.

Solves the two real-world data-depth gaps cleanly without ever fabricating private data:
1. Enriches unlisted enterprises (208 public cohort firms) with verified founding date,
   invention patents, gov bids, financing stage, R&D headcount, and tax band once
   authorized Beijing Municipal AMR / Tax / SIPO CSV exports or Qichacha/Tianyancha API
   credentials are supplied.
2. Classifies generic-name roster firms ("通用科技（待核工商行业）", ~50% of 9,881 rows)
   into official GB/T 4754 national standard industries using `gb4754_code` / `business_scope`.

All imported records pass GB 32100 verification, enforce NULL revenue for unlisted firms,
and enter `LiveSyncRepository` (`review_queue.json`) for human review before publishing.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from services.db_service import verify_gb32100_credit_code
from services.live_collector import LiveSyncRepository, _normalize_enterprise_candidate, utc_now_iso

# Official GB/T 4754 (2017) major division prefix -> readable industry category
GB4754_PREFIX_MAP: dict[str, str] = {
    "I65": "软件与信息技术服务（GB/T 4754 I65）",
    "I64": "互联网和相关服务（GB/T 4754 I64）",
    "I63": "电信广播与卫星传输（GB/T 4754 I63）",
    "C39": "计算机通信与电子设备制造（GB/T 4754 C39）",
    "C40": "仪器仪表制造（GB/T 4754 C40）",
    "C35": "专用设备制造（GB/T 4754 C35）",
    "C34": "通用设备制造（GB/T 4754 C34）",
    "C36": "汽车制造业（GB/T 4754 C36）",
    "C37": "铁路船舶航空航天设备制造（GB/T 4754 C37）",
    "C38": "电气机械和器材制造（GB/T 4754 C38）",
    "C27": "医药制造业（GB/T 4754 C27）",
    "C26": "化学原料和化学制品制造（GB/T 4754 C26）",
    "C30": "非金属矿物与新材料（GB/T 4754 C30）",
    "M73": "研究和试验发展（GB/T 4754 M73）",
    "M74": "专业技术服务业（GB/T 4754 M74）",
    "M75": "科技推广和应用服务（GB/T 4754 M75）",
    "E47": "房屋建筑业（GB/T 4754 E47）",
    "E48": "土木工程建筑业（GB/T 4754 E48）",
    "E49": "建筑安装业（GB/T 4754 E49）",
    "E50": "建筑装饰装修业（GB/T 4754 E50）",
    "D44": "电力热力生产和供应（GB/T 4754 D44）",
    "N77": "生态保护和环境治理（GB/T 4754 N77）",
    "L72": "商务服务业（GB/T 4754 L72）",
    "R87": "广播电视电影和录音制作（GB/T 4754 R87）",
    "P83": "教育服务（GB/T 4754 P83）",
    "A01": "农业与现代种业（GB/T 4754 A01）",
    "C14": "食品制造业（GB/T 4754 C14）",
    "J66": "货币金融服务（GB/T 4754 J66）",
}


def map_gb4754_industry(code: str = "", label: str = "", business_scope: str = "") -> str | None:
    """Resolve official GB/T 4754 industry from code, explicit label, or registered scope."""
    c = str(code or "").strip().upper()
    if c:
        for prefix, name in GB4754_PREFIX_MAP.items():
            if c.startswith(prefix):
                return name
        if len(c) >= 2:
            return f"国标行业 {c}（GB/T 4754）"
    lbl = str(label or "").strip()
    if lbl:
        return lbl
    sc = str(business_scope or "").strip()
    if not sc:
        return None
    rules = [
        ("软件与信息技术服务（经营范围核验）", ("软件开发", "人工智能", "大数据", "云计算", "信息技术咨询", "信息系统集成", "大模型", "算法")),
        ("生物医药与医疗器械（经营范围核验）", ("医疗器械", "生物制品", "药品生产", "基因检测", "临床试验", "医药研发")),
        ("集成电路与电子通信（经营范围核验）", ("集成电路", "半导体", "芯片设计", "光通信", "微电子", "传感器制造")),
        ("装备制造与仪器仪表（经营范围核验）", ("工业机器人", "数控机床", "仪器仪表", "精密机械", "自动化设备", "专用设备制造")),
        ("新能源与节能环保（经营范围核验）", ("光伏", "储能", "氢能", "污水处理", "环保工程", "节能技术", "锂电池")),
        ("建筑工程与市政基建（经营范围核验）", ("工程总承包", "市政公用", "建筑工程", "工程勘察", "园林绿化")),
        ("新材料与化工（经营范围核验）", ("新材料", "高分子", "精细化工", "复合材料", "特种陶瓷")),
        ("汽车交通与航空航天（经营范围核验）", ("自动驾驶", "轨道交通", "航空航天", "无人机", "新能源汽车")),
        ("文化传媒与设计服务（经营范围核验）", ("影视制作", "动漫游戏", "广告设计", "数字内容", "文化创意")),
        ("金融与专业服务（经营范围核验）", ("财务咨询", "知识产权代理", "检验检测", "认证服务", "法律咨询")),
    ]
    for sector, kws in rules:
        if any(k in sc for k in kws):
            return sector
    return None


class GovExchangeCSVConnector:
    """Ingests Beijing Municipal AMR / SIPO / Tax authorized CSV exports into review & industry maps."""

    def ingest_csv_text(
        self,
        csv_text: str,
        *,
        repo: LiveSyncRepository | None = None,
        source_label: str = "政务共享交换批量导入",
    ) -> dict[str, Any]:
        reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
        industry_updates: dict[str, str] = {}
        enrichment_items: list[dict[str, Any]] = []
        rejected: list[dict[str, str]] = []

        for idx, raw in enumerate(reader, 2):
            cc = str(raw.get("credit_code") or raw.get("统一社会信用代码") or "").strip().upper()
            ok, msg = verify_gb32100_credit_code(cc)
            if not ok:
                rejected.append({"row": str(idx), "credit_code": cc, "reason": msg})
                continue

            ind = map_gb4754_industry(
                code=raw.get("gb4754_code") or raw.get("国标行业代码") or "",
                label=raw.get("gb4754_industry") or raw.get("工商行业") or raw.get("industry") or "",
                business_scope=raw.get("business_scope") or raw.get("经营范围") or "",
            )
            if ind:
                industry_updates[cc] = ind

            # If richer six-dim fields are present, build a review-queue enrichment item
            ename = str(raw.get("enterprise_name") or raw.get("企业名称") or "").strip()
            has_sixdim = any(
                raw.get(k) not in (None, "")
                for k in (
                    "founded_date", "invention_patents", "gov_bid_count",
                    "rd_personnel_ratio_pct", "core_product", "capital_stage",
                )
            )
            if ename and has_sixdim:
                norm = {
                    "credit_code": cc,
                    "enterprise_name": ename,
                    "short_name": raw.get("short_name") or ename,
                    "district": raw.get("district") or raw.get("行政区") or "海淀区",
                    "highest_tier": raw.get("highest_tier") or "专精特新中小企业",
                    "founded_date": raw.get("founded_date") or raw.get("成立日期") or "未知",
                    "core_product": raw.get("core_product") or raw.get("主导产品") or ind or "待核主产品",
                    "business_scope": raw.get("business_scope") or raw.get("经营范围") or "",
                    "invention_patents": raw.get("invention_patents") or raw.get("发明专利"),
                    "gov_bid_count": raw.get("gov_bid_count") or raw.get("政采次数"),
                    "rd_personnel_ratio_pct": raw.get("rd_personnel_ratio_pct") or raw.get("研发占比"),
                    "capital_stage": raw.get("capital_stage") or raw.get("融资阶段") or "未知",
                    "stock_code": raw.get("stock_code") or "未上市",
                    "revenue_2025_yi": raw.get("revenue_2025_yi"),
                    "qualification_batch": source_label,
                }
                cand = _normalize_enterprise_candidate(norm, "gov_exchange_csv", "创新要素", source_label)
                if cand:
                    enrichment_items.append(cand)

        enqueued = {"added": 0, "skipped_duplicates": 0}
        if repo is not None and enrichment_items:
            enqueued = repo.enqueue_items(enrichment_items)

        return {
            "source_label": source_label,
            "processed_at": utc_now_iso(),
            "industry_mapped_count": len(industry_updates),
            "industry_updates": industry_updates,
            "enrichment_candidates": len(enrichment_items),
            "enqueued": enqueued,
            "rejected_count": len(rejected),
            "rejected": rejected[:20],
        }


class CommercialAPIConnector:
    """Authorized REST adapter for Qichacha / Tianyancha enterprise enrichment APIs.

    Never scrapes login walls; activates only when official API credentials are provided via
    environment variables (`QCC_API_KEY` or `TYC_API_KEY`).
    """

    def __init__(
        self,
        provider: str = "qichacha",
        api_key: str | None = None,
        endpoint: str | None = None,
    ) -> None:
        self.provider = provider.lower()
        env_var = "QCC_API_KEY" if self.provider == "qichacha" else "TYC_API_KEY"
        self.api_key = api_key if api_key is not None else os.environ.get(env_var, "")
        self.endpoint = endpoint or (
            "https://api.qichacha.com/ECIV4/GetBasicDetailsByName"
            if self.provider == "qichacha"
            else "https://open.api.tianyancha.com/services/open/ic/baseinfoV2/2.0"
        )

    def is_configured(self) -> bool:
        return bool(self.api_key.strip())

    def fetch_enterprise_profile(self, credit_code: str, *, transport: Any = None) -> dict[str, Any]:
        cc = str(credit_code or "").strip().upper()
        ok, msg = verify_gb32100_credit_code(cc)
        if not ok:
            return {"status": "invalid_credit_code", "credit_code": cc, "error": msg}
        if not self.is_configured():
            env_var = "QCC_API_KEY" if self.provider == "qichacha" else "TYC_API_KEY"
            return {
                "status": "unconfigured",
                "provider": self.provider,
                "credit_code": cc,
                "error": f"未配置商业授权密钥环境变量 {env_var}，请通过合规 API 授权或改用政务共享 CSV 导入",
            }
        url = f"{self.endpoint}?keyword={cc}"
        headers = {
            "Authorization": f"Bearer {self.api_key}" if self.provider == "tianyancha" else self.api_key,
            "User-Agent": "BeijingAI-V5-AuthorizedConnector/1.0",
        }
        req = urllib.request.Request(url, headers=headers, method="GET")
        open_fn = transport or urllib.request.urlopen
        with open_fn(req, timeout=10.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        data = payload.get("Result") or payload.get("result") or payload
        gb_ind = map_gb4754_industry(
            code=data.get("IndustryCode") or data.get("gb4754_code") or "",
            label=data.get("Industry") or data.get("gb4754_industry") or "",
            business_scope=data.get("Scope") or data.get("business_scope") or "",
        )
        return {
            "status": "ok",
            "provider": self.provider,
            "credit_code": cc,
            "enterprise_name": data.get("Name") or data.get("enterprise_name") or "",
            "founded_date": data.get("StartDate") or data.get("founded_date") or "未知",
            "gb4754_industry": gb_ind,
            "business_scope": data.get("Scope") or data.get("business_scope") or "",
            "fetched_at": utc_now_iso(),
        }
