"""Fork-and-run Live Crawling + Human Review + Real-Time Multi-Client Sync Server.

Usage:
    python scripts/live_sync_server.py --host 0.0.0.0 --port 8765
    python scripts/live_sync_server.py --port 8765 --interval 3600   # auto-crawl every hour

How "我这边更新，他那边同步" works:
- Open http://<your-host>:8765/ on both your machine and any reviewer's/leader's browser
  (or keep the standalone HTML offline file and paste http://<your-host>:8765/api/v1/sync/feed
  or your GitHub Raw/Pages `data/live_sync_feed.json` URL into 「实时采集与同步」).
- When you run a crawl and click「审核通过并全端同步发布」, the server increments `feed_version`,
  persists `data/live_sync_feed.json`, and broadcasts a real-time SSE event to every connected
  browser so their charts, LQ/HHI, weakness rankings, and 360° profiles refresh automatically.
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

from services.live_collector import DEFAULT_FEED_PATH, DEFAULT_QUEUE_PATH, DEFAULT_STATE_PATH, LiveSyncRepository

HTML_PATH = ROOT / "standalone_web" / "北京AI企业画像_V5.html"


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
    """Transport-agnostic request router for live crawling, human review, and sync."""

    def __init__(
        self,
        repo: LiveSyncRepository,
        broker: SSEBroker,
        *,
        html_path: Path = HTML_PATH,
        fetcher: Any = None,
    ) -> None:
        self.repo = repo
        self.broker = broker
        self.html_path = html_path
        self.fetcher = fetcher

    def handle_get(self, raw_path: str) -> tuple[int, str, bytes]:
        parsed = urlparse(raw_path)
        path = parsed.path
        if path in ("/", "/index.html"):
            if not self.html_path.exists():
                return self._json(404, {"error": "HTML 未构建，请先运行 python scripts/build_standalone_html.py"})
            return 200, "text/html; charset=utf-8", self.html_path.read_bytes()
        if path == "/api/v1/sync/status":
            return self._json(200, self.repo.get_status())
        if path == "/api/v1/sync/feed":
            return self._json(200, self.repo.get_feed())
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

    def handle_post(self, raw_path: str, body: dict[str, Any]) -> tuple[int, str, bytes]:
        path = urlparse(raw_path).path
        if path == "/api/v1/crawl/run":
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
            item_id = str(body.get("item_id") or "").strip()
            if not item_id:
                return self._json(400, {"error": "缺少 item_id"})
            approve = path.endswith("/approve")
            try:
                res = self.repo.review_item(
                    item_id,
                    approve=approve,
                    reviewer=str(body.get("reviewer") or "研究员人工复核"),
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
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Reviewer")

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

            status, ctype, body = app.handle_get(self.path)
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
            status, ctype, body = app.handle_post(self.path, payload)
            self._write_resp(status, ctype, body)

    httpd = ThreadingHTTPServer((host, port), LiveSyncHandler)
    httpd.daemon_threads = True
    httpd.stop_sse = False  # type: ignore[attr-defined]
    httpd.verbose = False  # type: ignore[attr-defined]
    return httpd, repository, broker


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="北京 AI 产业链画像平台 · 实时采集与多端同步服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（局域网/云端多端同步请设 0.0.0.0）")
    parser.add_argument("--port", type=int, default=8765, help="监听端口")
    parser.add_argument("--interval", type=int, default=0, help="定时自动采集间隔秒数（0 表示仅手动/外部触发）")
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

    print(f"BeijingAI V5 Live Sync Server listening on http://{args.host}:{args.port}/", flush=True)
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
