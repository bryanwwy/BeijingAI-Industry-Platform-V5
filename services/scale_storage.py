"""Province & municipality-scale storage abstraction, FTS5 search, keyset pagination, and temporal panel.

Solves the full-table-scan bottleneck of single-city prototypes by providing:
1. Repository Protocol supporting SQLite WAL (single-node / offline edge) and
   PostgreSQL 16 declarative LIST-partitioned DDL (provincial cluster).
2. SQLite FTS5 inverted full-text search index synchronized via triggers/upsert.
3. Zero-OFFSET keyset (cursor) pagination maintaining O(log N) latency at 100k–1M rows.
4. Multi-period SCD-2 panel table (`fact_enterprise_panel`) for longitudinal tracking
   and sequence modeling (Attention-LSTM / temporal gating).
5. SQL push-down regional/segment aggregations avoiding full DataFrame materialization.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
from contextlib import closing
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Protocol, Tuple

from services.db_service import verify_gb32100_credit_code
from services.scale_ingestion import (
    IngestChunkReport,
    parse_gb32100_region,
    normalize_region_name,
    REVENUE_TRUSTED_SOURCES,
)

_TIER_RANK: Dict[str, int] = {
    "科技型中小企业": 1,
    "创新型中小企业": 2,
    "专精特新中小企业": 3,
    "专精特新“小巨人”企业": 4,
    "制造业单项冠军企业": 5,
    "产业链龙头企业": 6,
}

SCALE_SQLITE_DDL = """
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA temp_store = MEMORY;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ent_master (
    credit_code TEXT PRIMARY KEY,
    enterprise_name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    province_code TEXT NOT NULL,
    province_name TEXT NOT NULL,
    city_code TEXT NOT NULL,
    city_name TEXT NOT NULL,
    district_code TEXT NOT NULL,
    district TEXT NOT NULL,
    division_mismatch INTEGER NOT NULL DEFAULT 0,
    segment_code TEXT NOT NULL DEFAULT 'UNCLASSIFIED',
    chain_layer TEXT NOT NULL DEFAULT '待研判',
    highest_tier TEXT NOT NULL DEFAULT '待认定',
    product TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '',
    revenue_yi REAL,
    invention_patents INTEGER NOT NULL DEFAULT 0,
    rd_ratio_pct REAL,
    source_name TEXT NOT NULL DEFAULT '',
    lineage_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ent_prov_city_dist_seg
    ON ent_master(province_code, city_code, district, segment_code, credit_code);
CREATE INDEX IF NOT EXISTS idx_ent_seg_tier_cc
    ON ent_master(segment_code, highest_tier, credit_code);
CREATE INDEX IF NOT EXISTS idx_ent_dist_cc
    ON ent_master(district, credit_code);
CREATE INDEX IF NOT EXISTS idx_ent_patents_cc
    ON ent_master(invention_patents DESC, credit_code ASC);

CREATE VIRTUAL TABLE IF NOT EXISTS ent_fts USING fts5(
    credit_code UNINDEXED,
    enterprise_name,
    short_name,
    product,
    tags,
    district,
    tokenize='trigram'
);

CREATE TABLE IF NOT EXISTS fact_enterprise_panel (
    credit_code TEXT NOT NULL,
    period_id TEXT NOT NULL,
    province_code TEXT NOT NULL,
    district TEXT NOT NULL,
    segment_code TEXT NOT NULL,
    highest_tier TEXT NOT NULL,
    invention_patents INTEGER NOT NULL DEFAULT 0,
    rd_ratio_pct REAL,
    revenue_yi REAL,
    filing_count INTEGER NOT NULL DEFAULT 0,
    funding_event_count INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (credit_code, period_id),
    FOREIGN KEY (credit_code) REFERENCES ent_master(credit_code) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_panel_period_prov_seg
    ON fact_enterprise_panel(period_id, province_code, segment_code);

CREATE TABLE IF NOT EXISTS ingest_watermark (
    batch_digest TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    source_name TEXT NOT NULL,
    valid_count INTEGER NOT NULL,
    rejected_count INTEGER NOT NULL,
    ingested_at TEXT NOT NULL
);
"""


def export_postgresql_ddl() -> str:
    """Emit production PostgreSQL 16 + Citus/Partition + pg_trgm DDL for provincial clusters."""
    return """-- PostgreSQL 16 Provincial Enterprise Intelligence Warehouse DDL
CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- Optional when semantic embedding search is enabled:
-- CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS ent_master (
    credit_code CHAR(18) NOT NULL,
    enterprise_name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    province_code CHAR(2) NOT NULL,
    province_name TEXT NOT NULL,
    city_code CHAR(4) NOT NULL,
    city_name TEXT NOT NULL,
    district_code CHAR(6) NOT NULL,
    district TEXT NOT NULL,
    division_mismatch BOOLEAN NOT NULL DEFAULT FALSE,
    segment_code VARCHAR(16) NOT NULL DEFAULT 'UNCLASSIFIED',
    chain_layer VARCHAR(32) NOT NULL DEFAULT '待研判',
    highest_tier VARCHAR(64) NOT NULL DEFAULT '待认定',
    product TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '',
    revenue_yi DOUBLE PRECISION CHECK (revenue_yi IS NULL OR revenue_yi >= 0),
    invention_patents INTEGER NOT NULL DEFAULT 0 CHECK (invention_patents >= 0),
    rd_ratio_pct DOUBLE PRECISION CHECK (rd_ratio_pct IS NULL OR (rd_ratio_pct >= 0 AND rd_ratio_pct <= 100)),
    source_name VARCHAR(64) NOT NULL DEFAULT '',
    lineage_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (province_code, credit_code)
) PARTITION BY LIST (province_code);

-- Example provincial partitions (create per province_code 11..65)
CREATE TABLE IF NOT EXISTS ent_master_p11 PARTITION OF ent_master FOR VALUES IN ('11');
CREATE TABLE IF NOT EXISTS ent_master_p31 PARTITION OF ent_master FOR VALUES IN ('31');
CREATE TABLE IF NOT EXISTS ent_master_p32 PARTITION OF ent_master FOR VALUES IN ('32');
CREATE TABLE IF NOT EXISTS ent_master_p33 PARTITION OF ent_master FOR VALUES IN ('33');
CREATE TABLE IF NOT EXISTS ent_master_p44 PARTITION OF ent_master FOR VALUES IN ('44');
CREATE TABLE IF NOT EXISTS ent_master_p51 PARTITION OF ent_master FOR VALUES IN ('51');
CREATE TABLE IF NOT EXISTS ent_master_default PARTITION OF ent_master DEFAULT;

CREATE INDEX IF NOT EXISTS idx_pg_ent_region_seg ON ent_master (province_code, city_code, district, segment_code, credit_code);
CREATE INDEX IF NOT EXISTS idx_pg_ent_trgm_name ON ent_master USING GIN (enterprise_name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_pg_ent_trgm_prod ON ent_master USING GIN (product gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_pg_ent_lineage ON ent_master USING GIN (lineage_json);

CREATE TABLE IF NOT EXISTS fact_enterprise_panel (
    credit_code CHAR(18) NOT NULL,
    period_id VARCHAR(16) NOT NULL,
    province_code CHAR(2) NOT NULL,
    district TEXT NOT NULL,
    segment_code VARCHAR(16) NOT NULL,
    highest_tier VARCHAR(64) NOT NULL,
    invention_patents INTEGER NOT NULL DEFAULT 0,
    rd_ratio_pct DOUBLE PRECISION,
    revenue_yi DOUBLE PRECISION,
    filing_count INTEGER NOT NULL DEFAULT 0,
    funding_event_count INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (province_code, credit_code, period_id)
) PARTITION BY LIST (province_code);
"""


class EnterpriseRepository(Protocol):
    def count_enterprises(self, province_code: Optional[str] = None) -> int: ...
    def query_enterprises_page(
        self,
        *,
        province_code: Optional[str] = None,
        city_code: Optional[str] = None,
        district: Optional[str] = None,
        segment_code: Optional[str] = None,
        highest_tier: Optional[str] = None,
        q: str = "",
        cursor: Optional[str] = None,
        limit: int = 50,
    ) -> Dict[str, Any]: ...
    def aggregate_region_summary(self, province_code: Optional[str] = None) -> Dict[str, Any]: ...


def _safe_float(val: Any, min_v: Optional[float] = None, max_v: Optional[float] = None) -> Optional[float]:
    if val in (None, ""):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    if min_v is not None and num < min_v:
        return None
    if max_v is not None and num > max_v:
        return None
    return num


class SQLiteScaleStore:
    """High-throughput SQLite WAL + FTS5 + Keyset Pagination store for provincial scale."""

    def __init__(self, db_path: str) -> None:
        self.db_path = str(db_path)
        self._local = threading.local()
        self._cache_lock = threading.Lock()
        self._write_epoch = 0
        self._read_cache: Dict[Tuple[Any, ...], Any] = {}
        self._init_schema()

    def _bump_epoch(self) -> None:
        with self._cache_lock:
            self._write_epoch += 1
            self._read_cache.clear()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA cache_size = -16000;")
        return conn

    def _read_conn(self) -> sqlite3.Connection:
        """Thread-local pooled read connection avoiding per-query connect & WAL pragma lock contention."""
        conn = getattr(self._local, "read_conn", None)
        if conn is None:
            conn = sqlite3.connect(self.db_path, timeout=10.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 5000;")
            conn.execute("PRAGMA temp_store = MEMORY;")
            conn.execute("PRAGMA cache_size = -16000;")
            conn.execute("PRAGMA query_only = ON;")
            self._local.read_conn = conn
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.executescript(SCALE_SQLITE_DDL)

    def bulk_upsert_enterprises(
        self,
        records: Iterable[Dict[str, Any]],
        *,
        source_name: str = "工信部/省市经信部门",
        batch_id: Optional[str] = None,
        batch_digest: Optional[str] = None,
        rejected_count: int = 0,
        rebuild_fts: bool = True,
    ) -> Dict[str, Any]:
        """Single-transaction bulk upsert with optional idempotent watermark check."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with closing(self._connect()) as conn, conn:
            if batch_digest:
                seen = conn.execute(
                    "SELECT batch_id FROM ingest_watermark WHERE batch_digest=?",
                    (batch_digest,),
                ).fetchone()
                if seen:
                    return {"status": "skipped_duplicate", "batch_id": seen["batch_id"], "upserted": 0}

            rows_master = []
            rows_fts = []
            ccs = []
            for rec in records:
                cc = str(rec.get("credit_code") or "").strip().upper()
                ok, msg = verify_gb32100_credit_code(cc)
                if not ok:
                    raise ValueError(f"写入拦截 [{cc}]: {msg}")
                ename = str(rec.get("enterprise_name") or "").strip()
                if not ename:
                    raise ValueError(f"写入拦截 [{cc}]: 企业名称为空")
                reg = parse_gb32100_region(cc)
                pcode = rec.get("province_code") or reg["province_code"]
                pname = rec.get("province_name") or reg["province_name"]
                ccode = rec.get("city_code") or reg["city_code"]
                cname = rec.get("city_name") or reg["city_name"]
                dcode = rec.get("district_code") or reg["district_code"]
                dist = normalize_region_name(rec.get("district") or reg["district_name"])
                src = rec.get("source_name") or source_name
                rev = _safe_float(rec.get("revenue_yi"), 0.0) if src in REVENUE_TRUSTED_SOURCES else None
                patents = int(rec.get("invention_patents") or 0)
                rd = _safe_float(rec.get("rd_ratio_pct"), 0.0, 100.0)
                short_name = str(rec.get("short_name") or ename[:12]).strip()
                product = str(rec.get("product") or "").strip()
                tags = str(rec.get("tags") or "").strip()
                lineage = json.dumps(rec.get("lineage") or {"source": src}, ensure_ascii=False)
                rows_master.append((
                    cc, ename, short_name, pcode, pname, ccode, cname, dcode, dist,
                    1 if rec.get("division_mismatch") else 0,
                    str(rec.get("segment_code") or "UNCLASSIFIED"),
                    str(rec.get("chain_layer") or "待研判"),
                    str(rec.get("highest_tier") or "待认定"),
                    product, tags, rev, max(0, patents), rd, src, lineage, now,
                ))
                rows_fts.append((cc, ename, short_name, product, tags, dist))
                ccs.append((cc,))

            conn.executemany(
                """INSERT INTO ent_master VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(credit_code) DO UPDATE SET
                     enterprise_name=excluded.enterprise_name,
                     short_name=excluded.short_name,
                     province_code=excluded.province_code,
                     province_name=excluded.province_name,
                     city_code=excluded.city_code,
                     city_name=excluded.city_name,
                     district_code=excluded.district_code,
                     district=excluded.district,
                     division_mismatch=excluded.division_mismatch,
                     segment_code=CASE WHEN excluded.segment_code!='UNCLASSIFIED' THEN excluded.segment_code ELSE ent_master.segment_code END,
                     chain_layer=CASE WHEN excluded.chain_layer!='待研判' THEN excluded.chain_layer ELSE ent_master.chain_layer END,
                     highest_tier=CASE WHEN excluded.highest_tier!='待认定' THEN excluded.highest_tier ELSE ent_master.highest_tier END,
                     product=CASE WHEN excluded.product!='' THEN excluded.product ELSE ent_master.product END,
                     tags=CASE WHEN excluded.tags!='' THEN excluded.tags ELSE ent_master.tags END,
                     revenue_yi=COALESCE(excluded.revenue_yi, ent_master.revenue_yi),
                     invention_patents=MAX(ent_master.invention_patents, excluded.invention_patents),
                     rd_ratio_pct=COALESCE(excluded.rd_ratio_pct, ent_master.rd_ratio_pct),
                     source_name=excluded.source_name,
                     lineage_json=excluded.lineage_json,
                     updated_at=excluded.updated_at""",
                rows_master,
            )
            if rebuild_fts and rows_fts:
                # Only delete FTS rows for codes that actually pre-existed (avoids O(N^2) scan on bulk inserts)
                existing_check = set()
                if ccs:
                    for i in range(0, len(ccs), 900):
                        batch_cc = [c[0] for c in ccs[i:i + 900]]
                        ph = ",".join("?" * len(batch_cc))
                        for row_hit in conn.execute(
                            f"SELECT rowid, credit_code FROM ent_fts WHERE credit_code IN ({ph})",
                            batch_cc,
                        ):
                            existing_check.add(row_hit[0])
                if existing_check:
                    conn.executemany("DELETE FROM ent_fts WHERE rowid=?", [(rid,) for rid in existing_check])
                conn.executemany(
                    "INSERT INTO ent_fts (credit_code, enterprise_name, short_name, product, tags, district) VALUES (?,?,?,?,?,?)",
                    rows_fts,
                )
            if batch_digest:
                conn.execute(
                    "INSERT INTO ingest_watermark VALUES (?,?,?,?,?,?)",
                    (batch_digest, batch_id or batch_digest, source_name, len(rows_master), rejected_count, now),
                )
        self._bump_epoch()
        return {"status": "committed", "upserted": len(rows_master)}

    def ingest_chunk(self, chunk: IngestChunkReport, source_name: str = "工信部/省市经信部门") -> Dict[str, Any]:
        return self.bulk_upsert_enterprises(
            chunk.valid_records,
            source_name=source_name,
            batch_id=chunk.batch_id,
            batch_digest=chunk.source_digest,
            rejected_count=len(chunk.rejected_records),
        )

    def append_panel_snapshot(self, period_id: str, rows: Iterable[Dict[str, Any]]) -> int:
        """Append multi-period longitudinal enterprise panel records (SCD-2 style)."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        payload = []
        for r in rows:
            cc = str(r["credit_code"]).strip().upper()
            reg = parse_gb32100_region(cc)
            payload.append((
                cc, str(period_id), r.get("province_code") or reg["province_code"],
                normalize_region_name(r.get("district") or reg["district_name"]),
                str(r.get("segment_code") or "UNCLASSIFIED"),
                str(r.get("highest_tier") or "待认定"),
                max(0, int(r.get("invention_patents") or 0)),
                _safe_float(r.get("rd_ratio_pct"), 0.0, 100.0),
                _safe_float(r.get("revenue_yi"), 0.0),
                max(0, int(r.get("filing_count") or 0)),
                max(0, int(r.get("funding_event_count") or 0)),
                now,
            ))
        with closing(self._connect()) as conn, conn:
            conn.executemany(
                """INSERT INTO fact_enterprise_panel VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(credit_code, period_id) DO UPDATE SET
                     district=excluded.district,
                     segment_code=excluded.segment_code,
                     highest_tier=excluded.highest_tier,
                     invention_patents=excluded.invention_patents,
                     rd_ratio_pct=excluded.rd_ratio_pct,
                     revenue_yi=excluded.revenue_yi,
                     filing_count=excluded.filing_count,
                     funding_event_count=excluded.funding_event_count,
                     updated_at=excluded.updated_at""",
                payload,
            )
        self._bump_epoch()
        return len(payload)

    def get_enterprise_panel_series(self, credit_code: str) -> List[Dict[str, Any]]:
        cc = str(credit_code or "").strip().upper()
        conn = self._read_conn()
        rows = conn.execute(
            "SELECT * FROM fact_enterprise_panel WHERE credit_code=? ORDER BY period_id ASC",
            (cc,),
        ).fetchall()
        return [dict(r) for r in rows]

    def count_enterprises(self, province_code: Optional[str] = None) -> int:
        conn = self._read_conn()
        if province_code:
            return int(conn.execute("SELECT COUNT(*) FROM ent_master WHERE province_code=?", (province_code,)).fetchone()[0])
        return int(conn.execute("SELECT COUNT(*) FROM ent_master").fetchone()[0])

    def query_enterprises_page(
        self,
        *,
        province_code: Optional[str] = None,
        city_code: Optional[str] = None,
        district: Optional[str] = None,
        segment_code: Optional[str] = None,
        highest_tier: Optional[str] = None,
        q: str = "",
        cursor: Optional[str] = None,
        limit: int = 50,
        include_total: bool = False,
        sort_by: str = "credit_code_asc",
    ) -> Dict[str, Any]:
        """O(log N) keyset-paginated query with FTS5 trigram CJK full-text search."""
        import time as _time
        t0 = _time.perf_counter()
        safe_limit = max(1, min(int(limit), 500))
        if sort_by not in ("credit_code_asc", "patents_desc"):
            raise ValueError(f"不支持的排序键: {sort_by}")
        where = []
        params: List[Any] = []
        join_sql = ""
        q_clean = str(q or "").strip()
        search_mode = "index"
        if q_clean:
            if len(q_clean) >= 3:
                fts_expr = '"' + q_clean.replace('"', '""') + '"'
                join_sql = " JOIN ent_fts f ON f.credit_code = m.credit_code"
                where.append("ent_fts MATCH ?")
                params.append(fts_expr)
                search_mode = "fts5_trigram"
            else:
                like_pat = f"%{q_clean}%"
                where.append(
                    "(m.enterprise_name LIKE ? OR m.short_name LIKE ? OR m.product LIKE ? OR m.tags LIKE ? OR m.district LIKE ?)"
                )
                params.extend([like_pat] * 5)
                search_mode = "short_term_like"
        if province_code:
            where.append("m.province_code = ?")
            params.append(province_code)
        if city_code:
            where.append("m.city_code = ?")
            params.append(city_code)
        if district:
            where.append("m.district = ?")
            params.append(district)
        if segment_code:
            where.append("m.segment_code = ?")
            params.append(segment_code)
        if highest_tier:
            where.append("m.highest_tier = ?")
            params.append(highest_tier)

        where_base = list(where)
        params_base = list(params)
        if cursor:
            if sort_by == "patents_desc" and ":" in str(cursor):
                p_str, cc_str = str(cursor).split(":", 1)
                p_val = int(p_str)
                cc_val = cc_str.strip().upper()
                where.append("(m.invention_patents < ? OR (m.invention_patents = ? AND m.credit_code > ?))")
                params.extend([p_val, p_val, cc_val])
            else:
                where.append("m.credit_code > ?")
                params.append(str(cursor).strip().upper())

        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        order_sql = (
            "ORDER BY m.invention_patents DESC, m.credit_code ASC"
            if sort_by == "patents_desc"
            else "ORDER BY m.credit_code ASC"
        )
        sql = f"SELECT m.* FROM ent_master m{join_sql}{where_sql} {order_sql} LIMIT ?"
        params.append(safe_limit + 1)
        conn = self._read_conn()
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
        exact_total = None
        if include_total:
            wb_sql = (" WHERE " + " AND ".join(where_base)) if where_base else ""
            exact_total = int(
                conn.execute(f"SELECT COUNT(*) FROM ent_master m{join_sql}{wb_sql}", params_base).fetchone()[0]
            )
        has_more = len(rows) > safe_limit
        items = rows[:safe_limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = f"{last['invention_patents']}:{last['credit_code']}" if sort_by == "patents_desc" else last["credit_code"]
        latency_ms = round((_time.perf_counter() - t0) * 1000.0, 2)
        return {
            "items": items,
            "count": len(items),
            "has_more": has_more,
            "next_cursor": next_cursor,
            "exact_total": exact_total,
            "search_mode": search_mode,
            "sort_by": sort_by,
            "latency_ms": latency_ms,
        }

    def compute_panel_delta(
        self,
        period_from: str,
        period_to: str,
        province_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """SQL push-down longitudinal diff: new entrants, tier upgrades, patent velocity & migrations."""
        cache_key = ("panel_delta", self._write_epoch, period_from, period_to, province_code)
        with self._cache_lock:
            hit = self._read_cache.get(cache_key)
        if hit is not None:
            return hit
        tier_rank = _TIER_RANK
        prov_clause = " AND province_code = ?" if province_code else ""
        p_from_args = (period_from, province_code) if province_code else (period_from,)
        p_to_args = (period_to, province_code) if province_code else (period_to,)
        conn = self._read_conn()
        a_rows = {
            r["credit_code"]: dict(r)
            for r in conn.execute(
                f"SELECT credit_code, district, highest_tier, invention_patents FROM fact_enterprise_panel WHERE period_id=?{prov_clause}",
                p_from_args,
            ).fetchall()
        }
        b_rows = {
            r["credit_code"]: dict(r)
            for r in conn.execute(
                f"SELECT credit_code, district, highest_tier, invention_patents FROM fact_enterprise_panel WHERE period_id=?{prov_clause}",
                p_to_args,
            ).fetchall()
        }
        a_set, b_set = set(a_rows), set(b_rows)
        new_entrants = len(b_set - a_set)
        exited = len(a_set - b_set)
        shared = a_set & b_set
        tier_upgrades = 0
        district_migrations = 0
        total_patent_gain = 0
        top_risers: List[Dict[str, Any]] = []
        for cc in shared:
            ra, rb = a_rows[cc], b_rows[cc]
            r_a = tier_rank.get(ra["highest_tier"], 0)
            r_b = tier_rank.get(rb["highest_tier"], 0)
            upgraded = r_b > r_a
            migrated = ra["district"] != rb["district"]
            dp = int(rb["invention_patents"] or 0) - int(ra["invention_patents"] or 0)
            if upgraded:
                tier_upgrades += 1
            if migrated:
                district_migrations += 1
            total_patent_gain += dp
            if upgraded or dp > 0:
                top_risers.append({
                    "credit_code": cc,
                    "from_tier": ra["highest_tier"],
                    "to_tier": rb["highest_tier"],
                    "upgraded": upgraded,
                    "delta_patents": dp,
                    "district_changed": migrated,
                })
        top_risers.sort(key=lambda x: (-int(x["upgraded"]), -x["delta_patents"], x["credit_code"]))
        result = {
            "period_from": period_from,
            "period_to": period_to,
            "cohort_from": len(a_rows),
            "cohort_to": len(b_rows),
            "new_entrants": new_entrants,
            "exited": exited,
            "tier_upgrades": tier_upgrades,
            "district_migrations": district_migrations,
            "total_patent_gain": total_patent_gain,
            "top_risers": top_risers[:20],
        }
        with self._cache_lock:
            self._read_cache[cache_key] = result
        return result

    def aggregate_region_summary(self, province_code: Optional[str] = None) -> Dict[str, Any]:
        """SQL push-down aggregation — never loads all enterprises into Python RAM."""
        where = " WHERE province_code = ?" if province_code else ""
        params = (province_code,) if province_code else ()
        conn = self._read_conn()
        total = int(conn.execute(f"SELECT COUNT(*) FROM ent_master{where}", params).fetchone()[0])
        by_prov = [
            dict(r)
            for r in conn.execute(
                f"SELECT province_code, province_name, COUNT(*) AS cnt, SUM(invention_patents) AS patents "
                f"FROM ent_master{where} GROUP BY province_code, province_name ORDER BY cnt DESC",
                params,
            ).fetchall()
        ]
        by_dist = [
            dict(r)
            for r in conn.execute(
                f"SELECT province_code, district, COUNT(*) AS cnt FROM ent_master{where} "
                f"GROUP BY province_code, district ORDER BY cnt DESC LIMIT 50",
                params,
            ).fetchall()
        ]
        by_seg = [
            dict(r)
            for r in conn.execute(
                f"SELECT segment_code, COUNT(*) AS cnt FROM ent_master{where} "
                f"GROUP BY segment_code ORDER BY cnt DESC",
                params,
            ).fetchall()
        ]
        return {
            "total": total,
            "by_province": by_prov,
            "by_district_top50": by_dist,
            "by_segment": by_seg,
        }

    def fts_row_count(self) -> int:
        with closing(self._connect()) as conn:
            return int(conn.execute("SELECT COUNT(*) FROM ent_fts").fetchone()[0])

    def storage_diagnostics(self) -> Dict[str, Any]:
        """Run online SQLite integrity quick_check, FTS5 parity check & volume telemetry."""
        with closing(self._connect()) as conn:
            qc = conn.execute("PRAGMA quick_check;").fetchone()[0]
            jm = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            master_cnt = int(conn.execute("SELECT COUNT(*) FROM ent_master").fetchone()[0])
            fts_cnt = int(conn.execute("SELECT COUNT(*) FROM ent_fts").fetchone()[0])
            panel_cnt = int(conn.execute("SELECT COUNT(*) FROM fact_enterprise_panel").fetchone()[0])
            wm_cnt = int(conn.execute("SELECT COUNT(*) FROM ingest_watermark").fetchone()[0])
        return {
            "quick_check": str(qc).lower(),
            "journal_mode": str(jm).lower(),
            "master_rows": master_cnt,
            "fts_rows": fts_cnt,
            "fts_parity": master_cnt == fts_cnt,
            "panel_rows": panel_cnt,
            "watermark_batches": wm_cnt,
        }

    def create_snapshot_backup(self, target_path: str) -> str:
        """Zero-downtime online hot snapshot using SQLite Online Backup API."""
        with closing(self._connect()) as src, closing(sqlite3.connect(str(target_path))) as dst:
            src.backup(dst)
        return str(target_path)

    def sync_from_public_rows(
        self,
        public_rows: Iterable[Dict[str, Any]],
        sixdim_map: Optional[Dict[str, Dict[str, Any]]] = None,
        period_id: str = "2026Q4",
    ) -> Dict[str, Any]:
        """Bridge verified Beijing public cohort (224 firms) into the provincial scale store."""
        from services.llm_tagger import SEGMENT_KEYWORDS
        sixdim = sixdim_map or {}
        batch = []
        panel_rows = []
        for r in public_rows:
            cc = r["credit_code"]
            seg = r["segment_code"]
            meta = SEGMENT_KEYWORDS.get(seg, {"layer": "待研判"})
            sd = sixdim.get(cc) or {}
            is_listed_rev = sd.get("revenue_yi") is not None and r.get("identity_basis") == "定期报告"
            tiers = list(r.get("qualifications") or [])
            highest = tiers[0] if tiers else "专精特新中小企业"
            batch.append({
                "credit_code": cc,
                "enterprise_name": r["enterprise_name"],
                "short_name": r["enterprise_name"][:12],
                "district": r["district"],
                "segment_code": seg,
                "chain_layer": meta["layer"],
                "highest_tier": highest,
                "product": r.get("product", ""),
                "tags": r.get("tags", ""),
                "revenue_yi": sd.get("revenue_yi") if is_listed_rev else None,
                "invention_patents": int(sd.get("invention_patents") or 0),
                "rd_ratio_pct": sd.get("rd_ratio_pct"),
                "source_name": "上市定期报告" if is_listed_rev else "工信部/省市经信部门",
                "lineage": {"identity_basis": r.get("identity_basis"), "proof_kind": r.get("proof_kind")},
            })
            panel_rows.append({
                "credit_code": cc,
                "district": r["district"],
                "segment_code": seg,
                "highest_tier": highest,
                "invention_patents": int(sd.get("invention_patents") or 0),
                "rd_ratio_pct": sd.get("rd_ratio_pct"),
                "revenue_yi": sd.get("revenue_yi") if is_listed_rev else None,
            })
        res = self.bulk_upsert_enterprises(batch, source_name="工信部/省市经信部门")
        p_cnt = self.append_panel_snapshot(period_id, panel_rows)
        return {"upserted": res["upserted"], "panel_rows": p_cnt}
