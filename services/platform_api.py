"""Province & municipality-scale enterprise information service gateway (REST + RBAC + Audit).

Provides a zero-dependency HTTP/WSGI-compatible service layer unifying M1–M4:
- Role-Based Access Control (RBAC): public_viewer < researcher < reviewer < admin
- Field-level governance & masking for non-privileged roles
- Per-role sliding-window rate limiting
- Structured latency telemetry & gateway access audit trail
- Strict `allow_nan=False` JSON serialization across all endpoints
"""
from __future__ import annotations

import io
import json
import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs

from services.db_service import verify_gb32100_credit_code
from services.scale_analytics import simulate_provincial_shock_cascade
from services.scale_ingestion import stream_ingest_csv
from services.scale_storage import SQLiteScaleStore
from services.temporal_attention import ProvincialCandidateIndex, recommend_provincial_dynamic

ROLE_LEVEL: Dict[str, int] = {
    "public_viewer": 1,
    "researcher": 2,
    "reviewer": 3,
    "admin": 4,
}

# Endpoint minimum required role
ROUTE_POLICY: Dict[Tuple[str, str], str] = {
    ("GET", "/v1/health"): "public_viewer",
    ("GET", "/v1/openapi.json"): "public_viewer",
    ("GET", "/v1/enterprises"): "public_viewer",
    ("GET", "/v1/enterprises/{credit_code}/profile360"): "public_viewer",
    ("GET", "/v1/analytics/region-summary"): "public_viewer",
    ("GET", "/v1/panel/delta"): "researcher",
    ("POST", "/v1/analytics/shock"): "researcher",
    ("POST", "/v1/recommendations/dynamic"): "researcher",
    ("POST", "/v1/ingest/csv"): "admin",
    ("GET", "/v1/audit/gateway"): "reviewer",
    ("GET", "/v1/metrics"): "reviewer",
}

_PROFILE_RE = re.compile(r"^/v1/enterprises/([^/]+)/profile360$")


def mask_credit_code(cc: str) -> str:
    s = str(cc or "").strip()
    if len(s) != 18:
        return "******"
    return s[:8] + "******" + s[-4:]


def _mask_record_for_role(rec: Dict[str, Any], role: str) -> Dict[str, Any]:
    out = dict(rec)
    if ROLE_LEVEL.get(role, 0) < ROLE_LEVEL["researcher"]:
        out["credit_code"] = mask_credit_code(out.get("credit_code", ""))
        out.pop("lineage_json", None)
        out.pop("source_name", None)
    return out


class ProvincialServiceGateway:
    """In-process and WSGI-mountable enterprise service gateway."""

    def __init__(
        self,
        store: SQLiteScaleStore,
        index: Optional[ProvincialCandidateIndex] = None,
        *,
        rate_limit_per_min: int = 600,
    ) -> None:
        self.store = store
        self.index = index or ProvincialCandidateIndex()
        self.rate_limit_per_min = max(1, int(rate_limit_per_min))
        self._lock = threading.Lock()
        self._rate_windows: Dict[str, deque[float]] = defaultdict(deque)
        self._latencies_ms: deque[float] = deque(maxlen=2000)
        self._audit_log: deque[Dict[str, Any]] = deque(maxlen=5000)
        self._stats: Dict[str, int] = defaultdict(int)
        self._route_counts: Dict[str, int] = defaultdict(int)

    def _check_rate_limit(self, caller_id: str) -> bool:
        now = time.monotonic()
        with self._lock:
            win = self._rate_windows[caller_id]
            while win and (now - win[0]) > 60.0:
                win.popleft()
            if len(win) >= self.rate_limit_per_min:
                return False
            win.append(now)
            return True

    def _record_audit(self, method: str, path: str, role: str, caller_id: str, status: int, ms: float) -> None:
        with self._lock:
            self._stats["requests_total"] += 1
            self._route_counts[f"{method} {path}"] += 1
            if status == 403:
                self._stats["rbac_denied_total"] += 1
            elif status == 429:
                self._stats["rate_limited_total"] += 1
            elif status >= 500:
                self._stats["errors_total"] += 1
            self._latencies_ms.append(ms)
            self._audit_log.append({
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "method": method,
                "path": path,
                "role": role,
                "caller_id": caller_id,
                "status": status,
                "latency_ms": round(ms, 2),
            })

    def _match_route(self, method: str, path: str) -> Tuple[Optional[str], Optional[str]]:
        if (method, path) in ROUTE_POLICY:
            return path, None
        if method == "GET":
            m = _PROFILE_RE.match(path)
            if m:
                return "/v1/enterprises/{credit_code}/profile360", m.group(1)
        return None, None

    def handle_request(
        self,
        method: str,
        path: str,
        *,
        role: str = "public_viewer",
        caller_id: str = "anonymous",
        tenant_province: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Dict[str, Any]] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        """Dispatch a single API call with RBAC, rate limiting, validation, and audit."""
        t0 = time.perf_counter()
        m_up = str(method or "GET").upper()
        p_clean = str(path or "/").split("?", 1)[0]
        params = params or {}
        body = body or {}

        def _finish(code: int, payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
            ms = (time.perf_counter() - t0) * 1000.0
            self._record_audit(m_up, p_clean, role, caller_id, code, ms)
            # Enforce allow_nan=False serialization contract on every response
            json.dumps(payload, allow_nan=False)
            return code, payload

        if role not in ROLE_LEVEL:
            return _finish(403, {"error": "unknown_role", "message": f"未授权角色: {role}"})

        if not self._check_rate_limit(caller_id):
            return _finish(429, {"error": "rate_limit_exceeded", "limit_per_min": self.rate_limit_per_min})

        route_key, path_arg = self._match_route(m_up, p_clean)
        if not route_key:
            return _finish(404, {"error": "not_found", "path": p_clean})

        req_role = ROUTE_POLICY[(m_up, route_key)]
        if ROLE_LEVEL[role] < ROLE_LEVEL[req_role]:
            return _finish(403, {"error": "forbidden", "required_role": req_role, "current_role": role})

        try:
            if route_key == "/v1/health":
                lats = sorted(self._latencies_ms)
                p95 = round(lats[int(0.95 * len(lats)) - 1], 2) if lats else 0.0
                return _finish(200, {
                    "status": "ok",
                    "enterprise_count": self.store.count_enterprises(),
                    "requests_total": self._stats["requests_total"],
                    "rbac_denied_total": self._stats["rbac_denied_total"],
                    "rate_limited_total": self._stats["rate_limited_total"],
                    "p95_latency_ms": p95,
                })

            if route_key == "/v1/openapi.json":
                paths = {}
                for (m_k, p_k), min_r in sorted(ROUTE_POLICY.items()):
                    paths.setdefault(p_k, {})[m_k.lower()] = {
                        "summary": f"{m_k} {p_k}",
                        "x-required-role": min_r,
                        "responses": {"200": {"description": "OK"}, "403": {"description": "Forbidden"}},
                    }
                return _finish(200, {
                    "openapi": "3.0.3",
                    "info": {"title": "CAICT Provincial AI Enterprise Intelligence Gateway", "version": "5.2.0"},
                    "paths": paths,
                })

            if route_key == "/v1/enterprises":
                req_prov = params.get("province_code") or None
                if tenant_province and role != "admin":
                    if req_prov and req_prov != tenant_province:
                        return _finish(403, {"error": "tenant_scope_violation", "tenant_province": tenant_province})
                    req_prov = tenant_province
                res = self.store.query_enterprises_page(
                    province_code=req_prov,
                    city_code=params.get("city_code") or None,
                    district=params.get("district") or None,
                    segment_code=params.get("segment_code") or None,
                    highest_tier=params.get("highest_tier") or None,
                    q=str(params.get("q") or ""),
                    cursor=params.get("cursor") or None,
                    limit=int(params.get("limit") or 20),
                    include_total=bool(params.get("include_total")),
                    sort_by=str(params.get("sort_by") or "credit_code_asc"),
                )
                res["items"] = [_mask_record_for_role(it, role) for it in res["items"]]
                return _finish(200, res)

            if route_key == "/v1/enterprises/{credit_code}/profile360":
                cc = str(path_arg or "").strip().upper()
                ok, msg = verify_gb32100_credit_code(cc)
                if not ok:
                    return _finish(400, {"error": "invalid_credit_code", "message": msg})
                if tenant_province and role != "admin" and cc[2:4] != tenant_province:
                    return _finish(403, {"error": "tenant_scope_violation", "tenant_province": tenant_province})
                row = self.store._read_conn().execute("SELECT * FROM ent_master WHERE credit_code=?", (cc,)).fetchone()
                if not row:
                    return _finish(404, {"error": "enterprise_not_found", "credit_code": cc})
                profile = _mask_record_for_role(dict(row), role)
                panel = self.store.get_enterprise_panel_series(cc)
                return _finish(200, {"profile": profile, "panel_series": panel})

            if route_key == "/v1/analytics/region-summary":
                prov = params.get("province_code") or None
                if tenant_province and role != "admin":
                    if prov and prov != tenant_province:
                        return _finish(403, {"error": "tenant_scope_violation", "tenant_province": tenant_province})
                    prov = tenant_province
                return _finish(200, self.store.aggregate_region_summary(province_code=prov))

            if route_key == "/v1/panel/delta":
                p_from = str(params.get("period_from") or "").strip()
                p_to = str(params.get("period_to") or "").strip()
                if not p_from or not p_to:
                    return _finish(400, {"error": "missing_period_params"})
                prov = params.get("province_code") or (tenant_province if (tenant_province and role != "admin") else None)
                return _finish(200, self.store.compute_panel_delta(p_from, p_to, province_code=prov))

            if route_key == "/v1/analytics/shock":
                nodes = body.get("nodes") or []
                raw_edges = body.get("edges") or []
                edges = [(str(e[0]), str(e[1]), float(e[2]) if len(e) > 2 else 1.0) for e in raw_edges if len(e) >= 2]
                shocked = body.get("shocked_nodes") or []
                return _finish(200, simulate_provincial_shock_cascade(
                    nodes, edges, shocked, max_hops=int(body.get("max_hops") or 3)
                ))

            if route_key == "/v1/recommendations/dynamic":
                events = body.get("events") or []
                boost = body.get("boost_terms") or []
                prov = body.get("province_code") or None
                rec = recommend_provincial_dynamic(
                    events,
                    self.index,
                    boost_terms=boost,
                    province_code=prov,
                    top_public=int(body.get("top_public") or 8),
                    top_pending=int(body.get("top_pending") or 6),
                )
                return _finish(200, rec)

            if route_key == "/v1/ingest/csv":
                csv_text = str(body.get("csv_text") or "")
                source_name = str(body.get("source_name") or "工信部/省市经信部门")
                if not csv_text.strip():
                    return _finish(400, {"error": "empty_csv"})
                total_upserted = 0
                total_rejected = 0
                chunks_processed = 0
                for chunk in stream_ingest_csv(io.StringIO(csv_text), source_name=source_name, chunk_size=2000):
                    r_ing = self.store.ingest_chunk(chunk, source_name=source_name)
                    if r_ing["upserted"] > 0:
                        self.index.add_records(chunk.valid_records, pool="pending_lead")
                    total_upserted += r_ing["upserted"]
                    total_rejected += len(chunk.rejected_records)
                    chunks_processed += 1
                return _finish(200, {
                    "status": "ok",
                    "chunks": chunks_processed,
                    "upserted": total_upserted,
                    "rejected": total_rejected,
                })

            if route_key == "/v1/audit/gateway":
                limit = max(1, min(int(params.get("limit") or 50), 500))
                with self._lock:
                    entries = list(self._audit_log)[-limit:]
                return _finish(200, {"entries": entries})

            if route_key == "/v1/metrics":
                with self._lock:
                    lats = sorted(self._latencies_ms)
                    stats_snap = dict(self._stats)
                    routes_snap = dict(self._route_counts)
                n_l = len(lats)
                return _finish(200, {
                    "requests_total": stats_snap.get("requests_total", 0),
                    "rbac_denied_total": stats_snap.get("rbac_denied_total", 0),
                    "rate_limited_total": stats_snap.get("rate_limited_total", 0),
                    "errors_total": stats_snap.get("errors_total", 0),
                    "p50_latency_ms": round(lats[int(0.50 * n_l)], 2) if n_l else 0.0,
                    "p95_latency_ms": round(lats[max(0, int(0.95 * n_l) - 1)], 2) if n_l else 0.0,
                    "p99_latency_ms": round(lats[max(0, int(0.99 * n_l) - 1)], 2) if n_l else 0.0,
                    "by_route": routes_snap,
                })

            return _finish(404, {"error": "not_found"})
        except ValueError as exc:
            return _finish(400, {"error": "bad_request", "message": str(exc)})
        except Exception as exc:
            return _finish(500, {"error": "internal_error", "message": str(exc)})

    def make_wsgi_app(self) -> Callable:
        """Return a PEP-3333 WSGI callable for standard Gunicorn/uWSGI/wsgiref deployment."""
        def app(environ, start_response):
            method = environ.get("REQUEST_METHOD", "GET")
            path = environ.get("PATH_INFO", "/")
            qs = parse_qs(environ.get("QUERY_STRING", ""))
            params = {k: v[0] for k, v in qs.items() if v}
            role = environ.get("HTTP_X_ROLE", "public_viewer")
            caller = environ.get("HTTP_X_CALLER_ID", environ.get("REMOTE_ADDR", "wsgi"))
            tenant_prov = environ.get("HTTP_X_TENANT_PROVINCE") or None
            body = {}
            if method in ("POST", "PUT", "PATCH"):
                try:
                    length = int(environ.get("CONTENT_LENGTH") or 0)
                    raw = environ["wsgi.input"].read(length).decode("utf-8") if length > 0 else "{}"
                    parsed = json.loads(raw) if raw.strip() else {}
                    if not isinstance(parsed, dict):
                        raise ValueError("JSON体必须为对象")
                    body = parsed
                except Exception as exc:
                    data = json.dumps({"error": "invalid_json", "message": str(exc)}, ensure_ascii=False).encode("utf-8")
                    start_response("400 Bad Request", [("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(data)))])
                    return [data]
            status_code, payload = self.handle_request(
                method, path, role=role, caller_id=caller, tenant_province=tenant_prov, params=params, body=body
            )
            reason = {200: "OK", 400: "Bad Request", 403: "Forbidden", 404: "Not Found", 429: "Too Many Requests", 500: "Internal Server Error"}.get(status_code, "OK")
            data = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            start_response(f"{status_code} {reason}", [("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(data)))])
            return [data]
        return app
