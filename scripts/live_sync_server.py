"""Fork-and-run Live Crawling + Multi-User RBAC Human Review + Real-Time Sync Server.

Usage:
    python scripts/live_sync_server.py --host 0.0.0.0 --port 8765
    python scripts/live_sync_server.py --port 8765 --interval 3600   # auto-crawl every hour

4-Level Role-Based Access Control (RBAC):
- `viewer`     (领导只读)   : view platform, sync feed, read shared annotations (no writes)
- `researcher` (研究员)     : view + save shared annotations & industry overrides (SSE live broadcast)
- `reviewer`   (专家审核员) : researcher + approve/reject pending crawled items -> publish to all clients
- `admin`      (系统管理员) : full access (trigger live crawl, Gov CSV import, approve/reject, audit log)
"""

from __future__ import annotations

import argparse
import json
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.data_connectors import GovExchangeCSVConnector
from services.live_collector import (
    DEFAULT_FEED_PATH,
    DEFAULT_QUEUE_PATH,
    DEFAULT_STATE_PATH,
    LiveSyncRepository,
    _atomic_write_json,
    _read_json,
    utc_now_iso,
)

HTML_PATH = ROOT / "standalone_web" / "北京AI企业画像_V5.html"
DEFAULT_COLLAB_PATH = ROOT / "data" / "shared_annotations.json"

ROLE_LEVEL = {"viewer": 1, "researcher": 2, "reviewer": 3, "admin": 4}
ROLE_LABEL = {
    "viewer": "领导只读",
    "researcher": "研究员",
    "reviewer": "专家审核员",
    "admin": "系统管理员",
}


class SSEBroker:
    """In-memory pub/sub broker for instant Server-Sent Events sync push."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[str]] = set()

    def subscribe(self) -> queue.Queue[str]:
        q: queue.Queue[str] = queue.Queue(maxsize=32)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q: queue.Queue[str]) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def broadcast(self, event_name: str, payload: dict[str, Any]) -> int:
        msg = f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        sent = 0
        with self._lock:
            dead: list[queue.Queue[str]] = []
            for q in self._subscribers:
                try:
                    q.put_nowait(msg)
                    sent += 1
                except queue.Full:
                    dead.append(q)
            for q in dead:
                self._subscribers.discard(q)
        return sent


class LiveSyncApp:
    """Transport-agnostic multi-user RBAC request router for live crawling, review, and sync."""

    def __init__(
        self,
        repo: LiveSyncRepository,
        broker: SSEBroker,
        *,
        html_path: Path = HTML_PATH,
        collab_path: Path | None = None,
        fetcher: Any = None,
    ) -> None:
        self.repo = repo
        self.broker = broker
        self.html_path = html_path
        self.collab_path = collab_path or (repo.feed_path.parent / "shared_annotations.json")
        self.fetcher = fetcher
        self._collab_lock = threading.RLock()
        self._csv_connector = GovExchangeCSVConnector()
        if not self.collab_path.exists():
            _atomic_write_json(
                self.collab_path,
                {"version": 1, "updated_at": utc_now_iso(), "annotations": {}, "industry_overrides": {}, "audit": []},
            )

    def _get_collab(self) -> dict[str, Any]:
        with self._collab_lock:
            return _read_json(
                self.collab_path,
                {"version": 1, "updated_at": utc_now_iso(), "annotations": {}, "industry_overrides": {}, "audit": []},
            )

    def _check_role(self, role: str, min_role: str) -> tuple[bool, str]:
        r = (role or "admin").strip().lower()
        if r not in ROLE_LEVEL:
            return False, f"非法角色: {role}"
        if ROLE_LEVEL[r] < ROLE_LEVEL[min_role]:
            return False, f"权限不足：当前角色【{ROLE_LABEL[r]}】无权执行该操作（需要【{ROLE_LABEL[min_role]}】及以上权限）"
        return True, r

    def handle_get(self, raw_path: str, *, role: str = "viewer") -> tuple[int, str, bytes]:
        parsed = urlparse(raw_path)
        path = parsed.path
        if path in ("/", "/index.html"):
            if not self.html_path.exists():
                return self._json(404, {"error": "HTML 未构建，请先运行 python scripts/build_standalone_html.py"})
            return 200, "text/html; charset=utf-8", self.html_path.read_bytes()
        if path == "/api/v1/sync/status":
            st = self.repo.get_status()
            st["collab_version"] = self._get_collab().get("version", 1)
            st["roles"] = ROLE_LABEL
            return self._json(200, st)
        if path == "/api/v1/sync/feed":
            feed = self.repo.get_feed()
            collab = self._get_collab()
            feed["shared_annotations"] = collab.get("annotations", {})
            feed["industry_overrides"] = collab.get("industry_overrides", {})
            return self._json(200, feed)
        if path == "/api/v1/annotations":
            return self._json(200, self._get_collab())
        if path == "/api/v1/review/queue":
            qs = parse_qs(parsed.query)
            status_filter = qs.get("status", [None])[0]
            return self._json(
                200,
                {
                    "items": self.repo.get_queue(status=status_filter),
                    "status": self.repo.get_status(),
                },
            )
        return self._json(404, {"error": f"Unknown route: {path}"})

    def handle_post(
        self,
        raw_path: str,
        body: dict[str, Any],
        *,
        role: str = "admin",
        user: str = "研究员",
    ) -> tuple[int, str, bytes]:
        path = urlparse(raw_path).path

        if path == "/api/v1/annotations":
            ok, res_role = self._check_role(role, "researcher")
            if not ok:
                return self._json(403, {"error": res_role})
            cc = str(body.get("credit_code") or "").strip().upper()
            if not cc:
                return self._json(400, {"error": "缺少 credit_code"})
            with self._collab_lock:
                data = self._get_collab()
                data["version"] = int(data.get("version", 1)) + 1
                data["updated_at"] = utc_now_iso()
                if "tags" in body or "segment_code" in body:
                    data.setdefault("annotations", {})[cc] = {
                        "tags": str(body.get("tags") or "").strip(),
                        "segment_code": str(body.get("segment_code") or "").strip(),
                        "updated_by": user,
                        "role": res_role,
                        "updated_at": data["updated_at"],
                    }
                if body.get("industry"):
                    data.setdefault("industry_overrides", {})[cc] = str(body["industry"]).strip()
                data.setdefault("audit", []).insert(
                    0,
                    {"at": data["updated_at"], "user": user, "role": res_role, "credit_code": cc, "action": "ANNOTATE"},
                )
                data["audit"] = data["audit"][:200]
                _atomic_write_json(self.collab_path, data)
            self.broker.broadcast("annotation_updated", {"credit_code": cc, "user": user, "version": data["version"]})
            return self._json(200, {"ok": True, "collab_version": data["version"], "credit_code": cc})

        if path == "/api/v1/connectors/gov-csv":
            ok, res_role = self._check_role(role, "admin")
            if not ok:
                return self._json(403, {"error": res_role})
            csv_text = str(body.get("csv_text") or "")
            if not csv_text.strip():
                return self._json(400, {"error": "缺少 csv_text"})
            out = self._csv_connector.ingest_csv_text(
                csv_text,
                repo=self.repo,
                source_label=str(body.get("source_label") or "政务共享交换CSV导入"),
            )
            if out["industry_updates"]:
                with self._collab_lock:
                    data = self._get_collab()
                    data["version"] = int(data.get("version", 1)) + 1
                    data["updated_at"] = utc_now_iso()
                    data.setdefault("industry_overrides", {}).update(out["industry_updates"])
                    _atomic_write_json(self.collab_path, data)
                self.broker.broadcast("feed_updated", {"source": "gov_csv", "industry_mapped": out["industry_mapped_count"]})
            return self._json(200, out)

        if path == "/api/v1/crawl/run":
            ok, res_role = self._check_role(role, "admin")
            if not ok:
                return self._json(403, {"error": res_role})
            summary = self.repo.crawl_sources(
                custom_url=body.get("url") or None,
                custom_kind=body.get("kind") or "auto",
                custom_category=body.get("category") or "产业链",
                source_ids=body.get("source_ids"),
                timeout=float(body.get("timeout", 12.0)),
                fetcher=self.fetcher,
            )
            self.broker.broadcast("crawl_done", {"total_added": summary["total_added"], "ran_at": summary["ran_at"]})
            return self._json(200, {"run": summary, "status": self.repo.get_status()})

        if path in ("/api/v1/review/approve", "/api/v1/review/reject"):
            ok, res_role = self._check_role(role, "reviewer")
            if not ok:
                return self._json(403, {"error": res_role})
            item_id = str(body.get("item_id") or "").strip()
            if not item_id:
                return self._json(400, {"error": "缺少 item_id"})
            approve = path.endswith("/approve")
            try:
                res = self.repo.review_item(
                    item_id,
                    approve=approve,
                    reviewer=str(body.get("reviewer") or f"{user}({ROLE_LABEL[res_role]})"),
                    note=str(body.get("note") or ""),
                    segment_override=body.get("segment_override"),
                )
            except KeyError as exc:
                return self._json(404, {"error": str(exc)})
            except ValueError as exc:
                return self._json(422, {"error": str(exc)})
            if approve:
                self.broker.broadcast(
                    "feed_updated",
                    {
                        "feed_version": res["feed_version"],
                        "item_id": item_id,
                        "title": res["item"].get("title", ""),
                    },
                )
            return self._json(200, {"result": res, "status": self.repo.get_status()})

        return self._json(404, {"error": f"Unknown route: {path}"})

    @staticmethod
    def _json(status: int, payload: dict[str, Any]) -> tuple[int, str, bytes]:
        raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return status, "application/json; charset=utf-8", raw


def make_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    repo: LiveSyncRepository | None = None,
    html_path: Path = HTML_PATH,
) -> tuple[ThreadingHTTPServer, LiveSyncRepository, SSEBroker]:
    repository = repo or LiveSyncRepository(DEFAULT_QUEUE_PATH, DEFAULT_FEED_PATH, DEFAULT_STATE_PATH)
    broker = SSEBroker()
    app = LiveSyncApp(repository, broker, html_path=html_path)

    class LiveSyncHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            if getattr(self.server, "verbose", False):
                sys.stderr.write(f"[LiveSync] {self.address_string()} - {fmt % args}\n")

        def _cors_headers(self) -> None:
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Reviewer, X-Role, X-User")

        def _write_resp(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self._cors_headers()
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._cors_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            if urlparse(self.path).path == "/api/v1/sync/events":
                self.send_response(200)
                self._cors_headers()
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                sub = broker.subscribe()
                try:
                    init_payload = json.dumps(repository.get_status(), ensure_ascii=False)
                    self.wfile.write(f"event: status\ndata: {init_payload}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    while not getattr(self.server, "stop_sse", False):
                        try:
                            msg = sub.get(timeout=15.0)
                            self.wfile.write(msg.encode("utf-8"))
                            self.wfile.flush()
                        except queue.Empty:
                            self.wfile.write(b": keepalive\n\n")
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    broker.unsubscribe(sub)
                return

            role = self.headers.get("X-Role", "viewer")
            status, ctype, body = app.handle_get(self.path, role=role)
            self._write_resp(status, ctype, body)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            try:
                raw = self.rfile.read(min(length, 2_000_000)) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
            except Exception as exc:
                status, ctype, body = app._json(400, {"error": f"Invalid JSON body: {exc}"})
                self._write_resp(status, ctype, body)
                return
            role = self.headers.get("X-Role") or str(payload.get("role") or "admin")
            user = self.headers.get("X-User") or str(payload.get("user") or "研究员")
            status, ctype, body = app.handle_post(self.path, payload, role=role, user=user)
            self._write_resp(status, ctype, body)

    httpd = ThreadingHTTPServer((host, port), LiveSyncHandler)
    httpd.daemon_threads = True
    httpd.stop_sse = False  # type: ignore[attr-defined]
    httpd.verbose = False  # type: ignore[attr-defined]
    return httpd, repository, broker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="北京 AI 产业链画像平台 · 多人协作 RBAC 与实时同步服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（所内/局域网多端协作请设 0.0.0.0）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    parser.add_argument("--interval", type=int, default=0, help="定时自动采集间隔秒数（0 表示手动触发）")
    args = parser.parse_args(argv)

    httpd, repo, broker = make_server(args.host, args.port)
    httpd.verbose = True  # type: ignore[attr-defined]

    if args.interval > 0:
        def _scheduler() -> None:
            while not getattr(httpd, "stop_sse", False):
                time.sleep(args.interval)
                if getattr(httpd, "stop_sse", False):
                    break
                summary = repo.crawl_sources()
                broker.broadcast("crawl_done", {"total_added": summary["total_added"], "ran_at": summary["ran_at"]})

        t = threading.Thread(target=_scheduler, daemon=True)
        t.start()

    print(f"BeijingAI V5 Multi-User RBAC Live Sync Server on http://{args.host}:{args.port}/", flush=True)
    print(f"Sync Feed JSON: http://{args.host}:{args.port}/api/v1/sync/feed", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.stop_sse = True  # type: ignore[attr-defined]
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
