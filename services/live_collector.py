"""Live public-source collector, human-review queue, and versioned sync feed publisher.

Design principles (aligned with CAICT Planning Institute data governance):
1. Compliance-first polite crawling: uses official public endpoints/feeds only,
   supports ETag/If-Modified-Since and SHA-256 content-hash deduplication, and
   NEVER bypasses CAPTCHAs, anti-bot challenges, or login walls (blocks cleanly
   with status="blocked_needs_manual").
2. Human-in-the-Loop (HITL) safety gate: newly crawled announcements or
   enterprise updates ALWAYS land in `review_queue.json` as `pending` first;
   only human-approved records are published into `live_sync_feed.json` (which
   all connected clients/viewers automatically sync in real time).
3. Data authenticity red lines: validates GB 32100 credit codes, never invents
   revenue for unlisted firms (`revenue_2025_yi` strictly `None`/`null`), and
   never auto-promotes unverified roster rows into the public verified cohort.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.db_service import verify_gb32100_credit_code
from services.llm_tagger import SEGMENT_KEYWORDS, tag_enterprise_chain

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QUEUE_PATH = ROOT / "data" / "review_queue.json"
DEFAULT_FEED_PATH = ROOT / "data" / "live_sync_feed.json"
DEFAULT_STATE_PATH = ROOT / "data" / "collector_state.json"

USER_AGENT = "BeijingAI-ResearchPlatform-V5-Collector/1.0 (+public-policy-research)"

ANTI_BOT_MARKERS = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "turnstile",
    "verify you are human",
    "人机验证",
    "安全验证",
    "滑块验证",
    "访问频率过高",
)

RELEVANT_KEYWORDS = (
    "人工智能",
    "大模型",
    "专精特新",
    "小巨人",
    "生成式",
    "备案",
    "算力",
    "具身智能",
    "机器人",
    "芯片",
    "专利",
    "中标",
    "研发中心",
    "高新技术企业",
    "上市",
    "融资",
)


@dataclass(frozen=True)
class PublicSource:
    source_id: str
    name: str
    category: str  # 资质公告 / 创新要素 / 经营成长 / 人才要素 / 产业链
    url: str
    kind: str = "html"  # html | json | csv
    schedule_hint: str = "每周一次"
    notes: str = ""


PUBLIC_SOURCES: tuple[PublicSource, ...] = (
    PublicSource(
        source_id="bj_jxj_zjtx",
        name="北京市经信局 · 专精特新及中小企业公示公告",
        category="资质公告",
        url="https://jxj.beijing.gov.cn/jxdt/tzgg/",
        kind="html",
        schedule_hint="每周一 02:00",
        notes="官方公开通知公告列表，抽取专精特新/小巨人/AI 相关新批次链接",
    ),
    PublicSource(
        source_id="cac_genai_beijing",
        name="国家网信办 · 生成式人工智能服务已备案信息公告",
        category="产业链",
        url="https://www.cac.gov.cn/gzzt/ztzl/zt/rgzn/A09200101index_1.htm",
        kind="html",
        schedule_hint="每周一 02:00",
        notes="官方生成式 AI 服务备案/登记动态",
    ),
    PublicSource(
        source_id="beijing_ai_policy",
        name="北京市科委/中关村管委会 · 人工智能创新与研发机构公告",
        category="创新要素",
        url="https://kw.beijing.gov.cn/col/col736/index.html",
        kind="html",
        schedule_hint="每周一 02:00",
        notes="公开高企、科技奖项、研发中心与人工智能专项公告",
    ),
    PublicSource(
        source_id="ccgp_beijing_ai",
        name="中国政府采购网 · 北京人工智能政采中标公告（公开检索源）",
        category="经营成长",
        url="https://www.ccgp-beijing.gov.cn/xxgg/sjzfcggg/",
        kind="html",
        schedule_hint="每3天一次",
        notes="仅采集公开政采公告；纳税与非上市营收严禁爬虫，须走政务授权接口或企业申报",
    ),
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def _read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return json.loads(json.dumps(default))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return json.loads(json.dumps(default))


def _contains_antibot(text: str) -> bool:
    low = text.lower()
    return any(marker in low for marker in ANTI_BOT_MARKERS)


def fetch_source_url(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout: float = 12.0,
    max_bytes: int = 2_000_000,
) -> dict[str, Any]:
    """Politely fetch a public HTTP/HTTPS URL with strict anti-bot respect."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return {
            "status": "invalid_url",
            "url": url,
            "error": "仅支持 http:// 或 https:// 公开地址",
        }
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/json,text/csv;q=0.9,*/*;q=0.8",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes)
            ctype = resp.headers.get("Content-Type", "")
            charset = "utf-8"
            m = re.search(r"charset=([\w\-]+)", ctype, re.I)
            if m:
                charset = m.group(1)
            try:
                text = raw.decode(charset, errors="replace")
            except LookupError:
                text = raw.decode("utf-8", errors="replace")
            if _contains_antibot(text[:20000]):
                return {
                    "status": "blocked_needs_manual",
                    "url": url,
                    "http_status": resp.status,
                    "error": "目标页面触发人机验证/反爬限制，已按合规原则停止抓取，请改用官方附件下载或授权 API",
                }
            return {
                "status": "ok",
                "url": url,
                "http_status": resp.status,
                "content_type": ctype,
                "etag": resp.headers.get("ETag"),
                "last_modified": resp.headers.get("Last-Modified"),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "text": text,
            }
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return {"status": "not_modified", "url": url, "http_status": 304}
        if exc.code in (401, 403, 429):
            return {
                "status": "blocked_needs_manual",
                "url": url,
                "http_status": exc.code,
                "error": f"HTTP {exc.code} 访问受限，已停止抓取并记录人工核查提示",
            }
        return {
            "status": "error",
            "url": url,
            "http_status": exc.code,
            "error": f"HTTP {exc.code}: {exc.reason}",
        }
    except Exception as exc:
        return {"status": "error", "url": url, "error": str(exc)}


def parse_html_announcements(
    body: str,
    base_url: str,
    category: str,
    source_id: str,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Extract relevant public policy/enterprise announcement links from HTML."""
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    link_re = re.compile(
        r"<a\b[^>]*href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>",
        re.IGNORECASE | re.DOTALL,
    )
    date_re = re.compile(r"(20\d{2}[-/.年]\d{1,2}(?:[-/.月]\d{1,2})?)")

    for match in link_re.finditer(body):
        href = html.unescape(match.group(1)).strip()
        raw_title = re.sub(r"<[^>]+>", "", match.group(2))
        title = re.sub(r"\s+", " ", html.unescape(raw_title)).strip()
        if len(title) < 6 or not any(kw in title for kw in RELEVANT_KEYWORDS):
            continue
        full_url = urllib.parse.urljoin(base_url, href)
        if full_url in seen:
            continue
        seen.add(full_url)

        # Look around the match for a nearby publication date
        window = body[max(0, match.start() - 120) : min(len(body), match.end() + 160)]
        dm = date_re.search(window)
        pub_date = dm.group(1).replace("年", "-").replace("月", "-").rstrip("-") if dm else utc_now_iso()[:10]
        tag = tag_enterprise_chain(title, title)
        fingerprint = hashlib.sha256(f"{source_id}|{full_url}|{title}".encode("utf-8")).hexdigest()[:16]
        items.append(
            {
                "item_id": f"ANN-{fingerprint}",
                "record_type": "announcement",
                "source_id": source_id,
                "category": category,
                "title": title,
                "published_date": pub_date,
                "source_url": full_url,
                "ai_segment_guess": tag["primary_code"],
                "ai_segment_name": SEGMENT_KEYWORDS[tag["primary_code"]]["name"],
                "ai_confidence": round(float(tag["confidence"]), 3),
                "evidence_snippet": tag["evidence_snippet"],
                "crawled_at": utc_now_iso(),
            }
        )
        if len(items) >= limit:
            break
    return items


def _normalize_enterprise_candidate(
    raw: dict[str, Any],
    source_id: str,
    category: str,
    default_url: str,
) -> dict[str, Any] | None:
    cc = str(raw.get("credit_code") or "").strip().upper()
    name = str(raw.get("enterprise_name") or raw.get("short_name") or "").strip()
    if not cc or not name:
        return None
    valid_cc, _ = verify_gb32100_credit_code(cc)
    prod = str(raw.get("core_product") or raw.get("product") or "").strip()
    scope = str(raw.get("business_scope") or "").strip()
    tag = tag_enterprise_chain(prod or name, scope or prod)

    # Enforce strict NULL red line for unlisted firm revenue
    stock_code = str(raw.get("stock_code") or "未上市").strip()
    rev = raw.get("revenue_2025_yi")
    if "未上市" in stock_code or rev in ("", None):
        rev = None
    else:
        try:
            rev = float(rev)
        except (TypeError, ValueError):
            rev = None

    def _opt_int(k: str) -> int | None:
        v = raw.get(k)
        if v in ("", None):
            return None
        try:
            iv = int(float(v))
            return iv if iv >= 0 else None
        except (TypeError, ValueError):
            return None

    def _opt_float(k: str) -> float | None:
        v = raw.get(k)
        if v in ("", None):
            return None
        try:
            fv = float(v)
            return fv if 0.0 <= fv <= 100.0 else None
        except (TypeError, ValueError):
            return None

    extracted = {
        "credit_code": cc,
        "enterprise_name": name,
        "short_name": str(raw.get("short_name") or name).strip(),
        "district": str(raw.get("district") or "海淀区").strip(),
        "highest_tier": str(raw.get("highest_tier") or "专精特新中小企业").strip(),
        "founded_date": str(raw.get("founded_date") or "未知").strip(),
        "industrial_park": str(raw.get("industrial_park") or "未知").strip(),
        "capital_stage": str(raw.get("capital_stage") or "未知").strip(),
        "stock_code": stock_code,
        "core_product": prod or "待核主产品",
        "business_scope": scope,
        "custom_tags": str(raw.get("custom_tags") or "").strip(),
        "invention_patents": _opt_int("invention_patents"),
        "standards_count": _opt_int("standards_count"),
        "software_copyrights": _opt_int("software_copyrights"),
        "trademarks_count": _opt_int("trademarks_count"),
        "gov_bid_count": _opt_int("gov_bid_count"),
        "tech_awards_count": _opt_int("tech_awards_count"),
        "rd_personnel_ratio_pct": _opt_float("rd_personnel_ratio_pct"),
        "has_municipal_rd_center": str(raw.get("has_municipal_rd_center") or "未知").strip(),
        "has_talent_workstation": str(raw.get("has_talent_workstation") or "未知").strip(),
        "is_high_tech": str(raw.get("is_high_tech") or "未知").strip(),
        "core_team_tag": str(raw.get("core_team_tag") or "未知").strip(),
        "revenue_2025_yi": rev,
        "upstream_partner_short_name": str(raw.get("upstream_partner_short_name") or "").strip(),
        "downstream_partner_short_name": str(raw.get("downstream_partner_short_name") or "").strip(),
        "relation_note": str(raw.get("relation_note") or "").strip(),
        "qualification_batch": str(raw.get("qualification_batch") or f"实时采集({utc_now_iso()[:10]})").strip(),
    }
    fp = hashlib.sha256(
        json.dumps([source_id, cc, extracted["core_product"], extracted["invention_patents"]], ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    return {
        "item_id": f"ENT-{fp}",
        "record_type": "enterprise_update",
        "source_id": source_id,
        "category": category,
        "credit_code": cc,
        "credit_code_valid": valid_cc,
        "enterprise_name": name,
        "title": f"{name}（{extracted['district']} · {extracted['highest_tier']}）",
        "source_url": str(raw.get("source_url") or default_url),
        "extracted_fields": extracted,
        "ai_segment_guess": tag["primary_code"],
        "ai_segment_name": SEGMENT_KEYWORDS[tag["primary_code"]]["name"],
        "ai_confidence": round(float(tag["confidence"]), 3),
        "evidence_snippet": tag["evidence_snippet"],
        "needs_manual_warning": None if valid_cc else "统一社会信用代码未通过 GB 32100-MOD31 校验，禁止审核入库",
        "crawled_at": utc_now_iso(),
    }


def parse_structured_feed(
    body: str,
    kind: str,
    source_id: str,
    category: str,
    source_url: str,
) -> list[dict[str, Any]]:
    """Parse JSON or CSV public enterprise/indicator feed into review items."""
    rows: list[dict[str, Any]] = []
    if kind == "json":
        payload = json.loads(body)
        if isinstance(payload, dict):
            candidates = payload.get("items") or payload.get("enterprises") or payload.get("records") or []
        elif isinstance(payload, list):
            candidates = payload
        else:
            candidates = []
        for raw in candidates:
            if not isinstance(raw, dict):
                continue
            item = _normalize_enterprise_candidate(raw, source_id, category, source_url)
            if item:
                rows.append(item)
    elif kind == "csv":
        reader = csv.DictReader(io.StringIO(body.lstrip("\ufeff")))
        for raw in reader:
            item = _normalize_enterprise_candidate(raw, source_id, category, source_url)
            if item:
                rows.append(item)
    return rows


class LiveSyncRepository:
    """Thread-safe persistence for review queue, collector state, and live sync feed."""

    def __init__(
        self,
        queue_path: Path = DEFAULT_QUEUE_PATH,
        feed_path: Path = DEFAULT_FEED_PATH,
        state_path: Path = DEFAULT_STATE_PATH,
    ) -> None:
        self.queue_path = Path(queue_path)
        self.feed_path = Path(feed_path)
        self.state_path = Path(state_path)
        self._lock = threading.RLock()
        self._ensure_initialized()

    def _ensure_initialized(self) -> None:
        with self._lock:
            if not self.queue_path.exists():
                _atomic_write_json(
                    self.queue_path,
                    {"schema_version": "1.0", "updated_at": utc_now_iso(), "items": []},
                )
            if not self.feed_path.exists():
                _atomic_write_json(
                    self.feed_path,
                    {
                        "schema_version": "1.0",
                        "feed_version": 1,
                        "updated_at": utc_now_iso(),
                        "publisher": "BeijingAI-V5-LiveSync",
                        "approved_enterprises": [],
                        "approved_announcements": [],
                        "audit_trail": [],
                    },
                )
            if not self.state_path.exists():
                _atomic_write_json(
                    self.state_path,
                    {"sources": {}, "last_run_at": None, "runs": []},
                )

    def get_queue(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            data = _read_json(self.queue_path, {"items": []})
            items = data.get("items", [])
            if status:
                return [x for x in items if x.get("status") == status]
            return list(items)

    def get_feed(self) -> dict[str, Any]:
        with self._lock:
            return _read_json(
                self.feed_path,
                {
                    "schema_version": "1.0",
                    "feed_version": 1,
                    "updated_at": utc_now_iso(),
                    "publisher": "BeijingAI-V5-LiveSync",
                    "approved_enterprises": [],
                    "approved_announcements": [],
                    "audit_trail": [],
                },
            )

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            feed = self.get_feed()
            items = self.get_queue()
            state = _read_json(self.state_path, {"last_run_at": None, "runs": []})
            return {
                "feed_version": feed.get("feed_version", 1),
                "updated_at": feed.get("updated_at"),
                "approved_enterprises_count": len(feed.get("approved_enterprises", [])),
                "approved_announcements_count": len(feed.get("approved_announcements", [])),
                "pending_review_count": sum(1 for x in items if x.get("status") == "pending"),
                "approved_review_count": sum(1 for x in items if x.get("status") == "approved"),
                "rejected_review_count": sum(1 for x in items if x.get("status") == "rejected"),
                "last_crawl_at": state.get("last_run_at"),
                "recent_runs": state.get("runs", [])[-5:],
                "sources": [
                    {
                        "source_id": s.source_id,
                        "name": s.name,
                        "category": s.category,
                        "url": s.url,
                        "kind": s.kind,
                        "schedule_hint": s.schedule_hint,
                    }
                    for s in PUBLIC_SOURCES
                ],
            }

    def enqueue_items(self, candidates: list[dict[str, Any]]) -> dict[str, int]:
        with self._lock:
            data = _read_json(self.queue_path, {"schema_version": "1.0", "items": []})
            items = data.get("items", [])
            existing_ids = {x["item_id"] for x in items}
            added = 0
            skipped = 0
            for cand in candidates:
                if cand["item_id"] in existing_ids:
                    skipped += 1
                    continue
                entry = dict(cand)
                entry.setdefault("status", "pending")
                entry.setdefault("reviewer", None)
                entry.setdefault("reviewed_at", None)
                entry.setdefault("review_note", "")
                items.insert(0, entry)
                existing_ids.add(cand["item_id"])
                added += 1
            data["items"] = items[:500]
            data["updated_at"] = utc_now_iso()
            _atomic_write_json(self.queue_path, data)
            return {"added": added, "skipped_duplicates": skipped}

    def crawl_sources(
        self,
        *,
        custom_url: str | None = None,
        custom_kind: str = "auto",
        custom_category: str = "产业链",
        source_ids: list[str] | None = None,
        timeout: float = 12.0,
        fetcher: Any = None,
    ) -> dict[str, Any]:
        """Run a real live HTTP crawl on selected public sources or a custom URL."""
        fetch_fn = fetcher or fetch_source_url
        targets: list[PublicSource] = []
        if custom_url:
            kind = custom_kind
            if kind == "auto":
                low = custom_url.lower()
                if low.endswith(".json") or "format=json" in low:
                    kind = "json"
                elif low.endswith(".csv") or "format=csv" in low:
                    kind = "csv"
                else:
                    kind = "html"
            targets.append(
                PublicSource(
                    source_id="custom_" + hashlib.sha256(custom_url.encode("utf-8")).hexdigest()[:8],
                    name=f"自定义公开采集源 ({custom_category})",
                    category=custom_category,
                    url=custom_url,
                    kind=kind,
                )
            )
        else:
            wanted = set(source_ids) if source_ids else None
            targets = [s for s in PUBLIC_SOURCES if wanted is None or s.source_id in wanted]

        with self._lock:
            state = _read_json(self.state_path, {"sources": {}, "last_run_at": None, "runs": []})

        results: list[dict[str, Any]] = []
        total_added = 0
        for src in targets:
            prev = state.get("sources", {}).get(src.source_id, {})
            resp = fetch_fn(
                src.url,
                etag=prev.get("etag"),
                last_modified=prev.get("last_modified"),
                timeout=timeout,
            )
            entry_res: dict[str, Any] = {
                "source_id": src.source_id,
                "name": src.name,
                "category": src.category,
                "url": src.url,
                "status": resp["status"],
                "added": 0,
                "error": resp.get("error"),
            }
            if resp["status"] == "ok":
                sha = resp["sha256"]
                ctype = (resp.get("content_type") or "").lower()
                kind = src.kind
                if custom_url and custom_kind == "auto":
                    if "json" in ctype or resp["text"].lstrip().startswith(("{", "[")):
                        kind = "json"
                    elif "csv" in ctype:
                        kind = "csv"
                if prev.get("sha256") == sha:
                    entry_res["status"] = "unchanged_hash"
                else:
                    if kind in ("json", "csv"):
                        extracted = parse_structured_feed(resp["text"], kind, src.source_id, src.category, src.url)
                    else:
                        extracted = parse_html_announcements(resp["text"], src.url, src.category, src.source_id)
                    enq = self.enqueue_items(extracted)
                    entry_res["extracted"] = len(extracted)
                    entry_res["added"] = enq["added"]
                    entry_res["skipped_duplicates"] = enq["skipped_duplicates"]
                    total_added += enq["added"]
                with self._lock:
                    state.setdefault("sources", {})[src.source_id] = {
                        "etag": resp.get("etag"),
                        "last_modified": resp.get("last_modified"),
                        "sha256": sha,
                        "checked_at": utc_now_iso(),
                    }
            results.append(entry_res)

        run_summary = {
            "run_id": "RUN-" + uuid.uuid4().hex[:8],
            "ran_at": utc_now_iso(),
            "total_added": total_added,
            "sources": results,
        }
        with self._lock:
            state["last_run_at"] = run_summary["ran_at"]
            state.setdefault("runs", []).append(run_summary)
            state["runs"] = state["runs"][-30:]
            _atomic_write_json(self.state_path, state)
        return run_summary

    def review_item(
        self,
        item_id: str,
        *,
        approve: bool,
        reviewer: str = "研究员人工复核",
        note: str = "",
        segment_override: str | None = None,
    ) -> dict[str, Any]:
        """Approve or reject a pending crawled item; approval publishes to live_sync_feed.json."""
        with self._lock:
            qdata = _read_json(self.queue_path, {"schema_version": "1.0", "items": []})
            items = qdata.get("items", [])
            target = next((x for x in items if x["item_id"] == item_id), None)
            if not target:
                raise KeyError(f"未找到待审核记录: {item_id}")

            if approve:
                if target.get("record_type") == "enterprise_update" and not target.get("credit_code_valid"):
                    raise ValueError("统一社会信用代码未通过 GB 32100 校验，禁止审核入库")
                target["status"] = "approved"
            else:
                target["status"] = "rejected"

            target["reviewer"] = reviewer
            target["reviewed_at"] = utc_now_iso()
            target["review_note"] = note
            if segment_override and segment_override in SEGMENT_KEYWORDS:
                target["ai_segment_guess"] = segment_override
                target["ai_segment_name"] = SEGMENT_KEYWORDS[segment_override]["name"]

            qdata["updated_at"] = utc_now_iso()
            _atomic_write_json(self.queue_path, qdata)

            feed = self.get_feed()
            if approve:
                feed["feed_version"] = int(feed.get("feed_version", 1)) + 1
                feed["updated_at"] = utc_now_iso()
                if target.get("record_type") == "enterprise_update":
                    rec = dict(target["extracted_fields"])
                    rec["approved_segment_code"] = target.get("ai_segment_guess")
                    rec["approved_by"] = reviewer
                    rec["approved_at"] = target["reviewed_at"]
                    rec["source_url"] = target.get("source_url", "")
                    existing = [
                        x for x in feed.get("approved_enterprises", [])
                        if x.get("credit_code") != rec["credit_code"]
                    ]
                    existing.append(rec)
                    feed["approved_enterprises"] = existing
                else:
                    ann = {
                        "item_id": target["item_id"],
                        "category": target.get("category", "资质公告"),
                        "title": target.get("title", ""),
                        "published_date": target.get("published_date", ""),
                        "source_url": target.get("source_url", ""),
                        "segment_code": target.get("ai_segment_guess", ""),
                        "segment_name": target.get("ai_segment_name", ""),
                        "approved_by": reviewer,
                        "approved_at": target["reviewed_at"],
                    }
                    existing_ann = [
                        x for x in feed.get("approved_announcements", [])
                        if x.get("item_id") != ann["item_id"]
                    ]
                    existing_ann.insert(0, ann)
                    feed["approved_announcements"] = existing_ann[:200]

                feed.setdefault("audit_trail", []).insert(
                    0,
                    {
                        "feed_version": feed["feed_version"],
                        "action": "APPROVE_PUBLISH",
                        "item_id": item_id,
                        "title": target.get("title", ""),
                        "reviewer": reviewer,
                        "at": target["reviewed_at"],
                    },
                )
                feed["audit_trail"] = feed["audit_trail"][:100]
                _atomic_write_json(self.feed_path, feed)

            return {"item": target, "feed_version": feed.get("feed_version", 1)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="北京 AI 产业链平台 · 实时公开源采集与人工复核发布 CLI")
    parser.add_argument("--crawl", action="store_true", help="立即执行公开官方源增量采集")
    parser.add_argument("--url", type=str, default=None, help="采集指定公开 URL (HTML/JSON/CSV)")
    parser.add_argument("--kind", type=str, default="auto", choices=["auto", "html", "json", "csv"])
    parser.add_argument("--category", type=str, default="产业链")
    parser.add_argument("--list-pending", action="store_true", help="查看待人工审核队列")
    parser.add_argument("--approve", type=str, default=None, help="审核通过指定 item_id 并发布到 live_sync_feed.json")
    parser.add_argument("--reject", type=str, default=None, help="驳回指定 item_id")
    parser.add_argument("--reviewer", type=str, default="研究员人工复核")
    parser.add_argument("--status", action="store_true", help="打印当前采集与同步状态")
    args = parser.parse_args(argv)

    repo = LiveSyncRepository()
    if args.crawl or args.url:
        out = repo.crawl_sources(custom_url=args.url, custom_kind=args.kind, custom_category=args.category)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if args.approve:
        out = repo.review_item(args.approve, approve=True, reviewer=args.reviewer)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if args.reject:
        out = repo.review_item(args.reject, approve=False, reviewer=args.reviewer)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if args.list_pending:
        print(json.dumps(repo.get_queue(status="pending"), ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(repo.get_status(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
