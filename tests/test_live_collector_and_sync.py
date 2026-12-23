"""End-to-end tests for live public-source crawling, human review, and multi-client real-time sync.

Runs completely socket-free so it passes reliably in offline / sandboxed CI environments while
exercising `fetch_source_url`, `LiveSyncRepository`, `LiveSyncApp`, `SSEBroker`, and the compiled
HTML `applyLiveSyncFeed()` JS runtime.
"""

from __future__ import annotations

import io
import json
import subprocess
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from scripts.build_standalone_html import OUT as HTML_OUT, build as build_html
from scripts.live_sync_server import LiveSyncApp, SSEBroker
from services.db_service import GB32100_CHARSET, GB32100_WEIGHTS
from services.live_collector import LiveSyncRepository, fetch_source_url


def _valid_cc(prefix17: str) -> str:
    total = sum(GB32100_CHARSET.index(ch) * w for ch, w in zip(prefix17, GB32100_WEIGHTS))
    rem = (31 - (total % 31)) % 31
    return prefix17 + GB32100_CHARSET[rem]


class _FakeHTTPResp:
    def __init__(self, body: bytes, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self._buf = io.BytesIO(body)
        self.status = status
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestLiveCollectorAndSync(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.good_cc = _valid_cc("91110108MA9L1WE01")
        cls.ann_html = """
        <html><body>
          <ul>
            <li><span>2026-12-20</span> <a href="/notice/2026-ai-1.html">北京市经信局关于2026年人工智能专精特新小巨人企业公示公告</a></li>
            <li><span>2026-12-18</span> <a href="/notice/2026-irrelevant.html">办公大楼冬季供暖通知</a></li>
            <li><span>2026-12-21</span> <a href="/notice/2026-ai-2.html">国家网信办北京属地生成式人工智能大模型备案新批次名单</a></li>
          </ul>
        </body></html>
        """.encode("utf-8")
        cls.ent_json = json.dumps(
            {
                "items": [
                    {
                        "credit_code": cls.good_cc,
                        "enterprise_name": "北京智链实时测试科技有限公司",
                        "short_name": "智链测试",
                        "district": "海淀区",
                        "highest_tier": "专精特新中小企业",
                        "founded_date": "2021-05-18",
                        "core_product": "具身智能机器人视觉导航与大模型推理引擎",
                        "invention_patents": 18,
                        "rd_personnel_ratio_pct": 62.5,
                        "stock_code": "未上市",
                        "revenue_2025_yi": 9.99,  # MUST be stripped to None for unlisted firm
                    },
                    {
                        "credit_code": "INVALID_CODE_12345",
                        "enterprise_name": "非法代码拦截测试公司",
                        "district": "朝阳区",
                        "core_product": "AI 芯片",
                    },
                ]
            },
            ensure_ascii=False,
        ).encode("utf-8")

    def _mock_urlopen(self, req, timeout=12.0):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if url.endswith("/announcements.html"):
            return _FakeHTTPResp(self.ann_html, 200, {"Content-Type": "text/html; charset=utf-8", "ETag": '"v1"'})
        if url.endswith("/enterprises.json"):
            return _FakeHTTPResp(self.ent_json, 200, {"Content-Type": "application/json; charset=utf-8"})
        if url.endswith("/captcha.html"):
            return _FakeHTTPResp("<html><body>Please complete reCAPTCHA / 安全验证</body></html>".encode("utf-8"))
        if url.endswith("/forbidden"):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    def test_01_antibot_and_403_respect(self) -> None:
        with mock.patch("urllib.request.urlopen", side_effect=self._mock_urlopen):
            r1 = fetch_source_url("https://example.gov.cn/captcha.html")
            self.assertEqual(r1["status"], "blocked_needs_manual")

            r2 = fetch_source_url("https://example.gov.cn/forbidden")
            self.assertEqual(r2["status"], "blocked_needs_manual")

            r3 = fetch_source_url("ftp://example.gov.cn/bad")
            self.assertEqual(r3["status"], "invalid_url")

    def test_02_live_crawl_human_review_and_two_side_sync(self) -> None:
        build_html()
        with tempfile.TemporaryDirectory() as td, mock.patch("urllib.request.urlopen", side_effect=self._mock_urlopen):
            repo = LiveSyncRepository(Path(td) / "q.json", Path(td) / "f.json", Path(td) / "s.json")
            broker = SSEBroker()
            app = LiveSyncApp(repo, broker, html_path=HTML_OUT)
            sub = broker.subscribe()
            try:
                # 1. Admin crawls HTML announcements page
                code, _, raw = app.handle_post(
                    "/api/v1/crawl/run",
                    {"url": "https://jxj.beijing.gov.cn/announcements.html", "category": "资质公告"},
                )
                self.assertEqual(code, 200)
                res_html = json.loads(raw.decode("utf-8"))
                self.assertEqual(res_html["run"]["total_added"], 2)

                # Re-crawling same unchanged URL should skip via SHA-256 hash
                code, _, raw = app.handle_post(
                    "/api/v1/crawl/run",
                    {"url": "https://jxj.beijing.gov.cn/announcements.html", "category": "资质公告"},
                )
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(raw.decode("utf-8"))["run"]["sources"][0]["status"], "unchanged_hash")

                # 2. Admin crawls structured JSON enterprise feed
                code, _, raw = app.handle_post(
                    "/api/v1/crawl/run",
                    {"url": "https://data.beijing.gov.cn/enterprises.json", "category": "产业链"},
                )
                self.assertEqual(code, 200)
                self.assertEqual(json.loads(raw.decode("utf-8"))["run"]["total_added"], 2)

                # 3. Inspect pending review queue
                code, _, raw = app.handle_get("/api/v1/review/queue?status=pending")
                self.assertEqual(code, 200)
                items = json.loads(raw.decode("utf-8"))["items"]
                self.assertEqual(len(items), 4)

                good_item = next(x for x in items if x.get("credit_code") == self.good_cc)
                bad_item = next(x for x in items if x.get("credit_code") == "INVALID_CODE_12345")
                ann_item = next(x for x in items if x.get("record_type") == "announcement")

                # Unlisted firm revenue MUST be None
                self.assertIsNone(good_item["extracted_fields"]["revenue_2025_yi"])

                # Approving invalid credit code MUST fail with 422
                c_bad, _, _ = app.handle_post("/api/v1/review/approve", {"item_id": bad_item["item_id"]})
                self.assertEqual(c_bad, 422)

                # Reject invalid item
                c_rej, _, _ = app.handle_post("/api/v1/review/reject", {"item_id": bad_item["item_id"], "note": "代码无效"})
                self.assertEqual(c_rej, 200)

                # Approve valid enterprise + 1 announcement -> triggers feed_version bump & SSE broadcast
                c_ok1, _, r1 = app.handle_post("/api/v1/review/approve", {"item_id": good_item["item_id"]})
                self.assertEqual(c_ok1, 200)
                self.assertEqual(json.loads(r1.decode("utf-8"))["result"]["feed_version"], 2)

                c_ok2, _, r2 = app.handle_post("/api/v1/review/approve", {"item_id": ann_item["item_id"]})
                self.assertEqual(c_ok2, 200)
                self.assertEqual(json.loads(r2.decode("utf-8"))["result"]["feed_version"], 3)

                # Verify SSE broker received live push events for connected clients
                events = []
                while not sub.empty():
                    events.append(sub.get_nowait())
                self.assertTrue(any("event: feed_updated" in e and '"feed_version": 3' in e for e in events))

                # 4. Second side (client) pulls /api/v1/sync/feed and applies inside compiled HTML JS runtime
                code, _, raw_feed = app.handle_get("/api/v1/sync/feed")
                self.assertEqual(code, 200)
                feed = json.loads(raw_feed.decode("utf-8"))
                self.assertEqual(feed["feed_version"], 3)
                self.assertEqual(len(feed["approved_enterprises"]), 1)
                self.assertEqual(len(feed["approved_announcements"]), 1)

                node_verify = r"""
const fs = require("fs"), assert = require("node:assert/strict");
const html = fs.readFileSync(process.argv[1], "utf8");
const feed = JSON.parse(process.argv[2]);
const src = html.split("<script>")[1].split("</script>")[0];
const elems = new Map(), store = new Map();
const localStorage = {getItem:k=>store.get(k)??null, setItem:(k,v)=>store.set(k,v), removeItem:k=>store.delete(k)};
let init; const window = {addEventListener:(n,f)=>init=f};
const el = id => { if (!elems.has(id)) elems.set(id, {style:{}, classList:{add(){},remove(){},toggle(){}}, setAttribute(){}, value:"", textContent:"", innerHTML:""}); return elems.get(id); };
const document = {getElementById: el, querySelectorAll: ()=>[]};
for (const [tag, id] of html.matchAll(/<[^>]+?\bid="([^"]+)"[^>]*>/g)) { el(id).value = tag.match(/\bvalue="([^"]*)"/)?.[1] || ""; el(id).checked = tag.includes("checked"); }
new Function("window","document","localStorage","assert","feed", src + `
  init();
  assert.equal(DB.enterprises.length, 125);
  const res = applyLiveSyncFeed(feed);
  assert.equal(res.applied, true);
  assert.equal(res.version, 3);
  assert.equal(DB.enterprises.length, 126);
  assert($("sync-ann-box").innerHTML.includes("人工智能"));
  // Repeating same version is idempotent
  const res2 = applyLiveSyncFeed(feed);
  assert.equal(res2.applied, false);
  assert.equal(DB.enterprises.length, 126);
  console.log("CLIENT_SIDE_SYNC_VERIFIED", res.version, DB.enterprises.length);
`)(window, document, localStorage, assert, feed);
"""
                r = subprocess.run(
                    ["node", "-e", node_verify, str(HTML_OUT), json.dumps(feed, ensure_ascii=False)],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertIn("CLIENT_SIDE_SYNC_VERIFIED 3 126", r.stdout)
            finally:
                broker.unsubscribe(sub)

    def test_03_multiuser_rbac_and_shared_annotations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = LiveSyncRepository(Path(td) / "q.json", Path(td) / "f.json", Path(td) / "s.json")
            broker = SSEBroker()
            app = LiveSyncApp(repo, broker, html_path=HTML_OUT)
            sub = broker.subscribe()
            try:
                # Viewer cannot annotate, approve, or crawl
                c1, _, _ = app.handle_post("/api/v1/annotations", {"credit_code": self.good_cc, "tags": "测试"}, role="viewer")
                self.assertEqual(c1, 403)
                c2, _, _ = app.handle_post("/api/v1/crawl/run", {}, role="viewer")
                self.assertEqual(c2, 403)

                # Researcher can save shared annotations (SSE broadcast) but cannot approve or crawl
                c3, _, r3 = app.handle_post(
                    "/api/v1/annotations",
                    {"credit_code": self.good_cc, "tags": "重点跟踪;大模型", "industry": "软件与信息技术服务"},
                    role="researcher",
                    user="张研究员",
                )
                self.assertEqual(c3, 200)
                self.assertEqual(json.loads(r3.decode("utf-8"))["collab_version"], 2)
                c4, _, _ = app.handle_post("/api/v1/review/approve", {"item_id": "X"}, role="researcher")
                self.assertEqual(c4, 403)

                # Feed includes shared annotations & industry overrides for other connected colleagues
                _, _, raw_feed = app.handle_get("/api/v1/sync/feed", role="viewer")
                feed = json.loads(raw_feed.decode("utf-8"))
                self.assertEqual(feed["shared_annotations"][self.good_cc]["tags"], "重点跟踪;大模型")
                self.assertEqual(feed["industry_overrides"][self.good_cc], "软件与信息技术服务")
                self.assertTrue("event: annotation_updated" in sub.get_nowait())
            finally:
                broker.unsubscribe(sub)

    def test_04_gov_csv_and_commercial_connectors(self) -> None:
        from services.data_connectors import CommercialAPIConnector, GovExchangeCSVConnector, map_gb4754_industry

        self.assertIn("软件与信息技术服务", map_gb4754_industry(code="I6510"))
        self.assertIn("生物医药", map_gb4754_industry(business_scope="从事体外诊断医疗器械研发生产"))

        # Commercial connector refuses cleanly when API key is absent (no fake data)
        comm = CommercialAPIConnector(provider="qichacha", api_key="")
        r_unconf = comm.fetch_enterprise_profile(self.good_cc)
        self.assertEqual(r_unconf["status"], "unconfigured")

        # Commercial connector maps response when authorized API key + transport supplied
        comm_ok = CommercialAPIConnector(provider="qichacha", api_key="TEST_KEY")
        fake_api = lambda req, timeout=10.0: _FakeHTTPResp(
            json.dumps({"Result": {"Name": "授权测试企业", "StartDate": "2019-04-01", "IndustryCode": "C3973", "Scope": "人工智能芯片设计"}}).encode("utf-8")
        )
        r_ok = comm_ok.fetch_enterprise_profile(self.good_cc, transport=fake_api)
        self.assertEqual(r_ok["status"], "ok")
        self.assertEqual(r_ok["founded_date"], "2019-04-01")
        self.assertIn("C39", r_ok["gb4754_industry"])

        # Gov Exchange CSV connector maps GB/T 4754 industry & enqueues enrichment candidates
        csv_text = (
            "credit_code,enterprise_name,gb4754_code,founded_date,invention_patents,stock_code,revenue_2025_yi\n"
            f"{self.good_cc},北京智链实时测试科技有限公司,I6510,2020-01-10,25,未上市,1.2\n"
            "BADCODE,坏代码企业,I6510,2020-01-10,1,未上市,\n"
        )
        with tempfile.TemporaryDirectory() as td:
            repo = LiveSyncRepository(Path(td) / "q.json", Path(td) / "f.json", Path(td) / "s.json")
            out = GovExchangeCSVConnector().ingest_csv_text(csv_text, repo=repo)
            self.assertEqual(out["industry_mapped_count"], 1)
            self.assertEqual(out["rejected_count"], 1)
            self.assertEqual(out["enqueued"]["added"], 1)
            q = repo.get_queue(status="pending")
            self.assertIsNone(q[0]["extracted_fields"]["revenue_2025_yi"])

    def test_05_single_enterprise_360_docx_and_roster_csv_import(self) -> None:
        import zipfile
        build_html()
        with tempfile.TemporaryDirectory() as td:
            docx_out = Path(td) / "brief360.docx"
            node_script = r"""
const fs = require("fs"), assert = require("node:assert/strict");
const html = fs.readFileSync(process.argv[1], "utf8");
const dest = process.argv[2];
const src = html.split("<script>")[1].split("</script>")[0];
const elems = new Map(), store = new Map();
const localStorage = {getItem:k=>store.get(k)??null, setItem:(k,v)=>store.set(k,v), removeItem:k=>store.delete(k)};
let init; const window = {addEventListener:(n,f)=>init=f};
const el = id => { if (!elems.has(id)) elems.set(id, {style:{}, classList:{add(){},remove(){},toggle(){}}, setAttribute(){}, value:"", textContent:"", innerHTML:""}); return elems.get(id); };
const document = {getElementById: el, querySelectorAll: ()=>[], createElement: ()=>({style:{}, click(){}, remove(){}}), body: {appendChild(){}}};
const URL = {createObjectURL: ()=>"blob:mock", revokeObjectURL(){}};
new Function("window","document","localStorage","URL","assert","fs","dest", src + `
  init();
  const targetCC = Object.keys(PUBLIC_SIXDIM)[0];
  openProfile360(targetCC);
  assert($("profile-360-panel").innerHTML.includes("导出 360° 简报(.docx)"));
  const blob = exportProfile360Docx(targetCC);
  // Test roster GB/T 4754 CSV bulk import eliminating generic tech label
  showRoster();
  const sampleRow = ROSTER.rows.find(r => r[5] === "未核 AI 关联");
  const csv = "credit_code,gb4754_code\\n" + sampleRow[3] + ",C2710\\n";
  const imp = applyRosterIndustryCSVText(csv);
  assert.equal(imp.updated, 1);
  assert.equal(loadRosterIndMap()[sampleRow[3]], "生物医药与医疗器械");
  return blob.arrayBuffer().then(b => fs.writeFileSync(dest, Buffer.from(b)));
`)(window, document, localStorage, URL, assert, fs, dest);
"""
            subprocess.run(["node", "-e", node_script, str(HTML_OUT), str(docx_out)], check=True)
            self.assertTrue(docx_out.exists() and docx_out.stat().st_size > 1500)
            with zipfile.ZipFile(docx_out) as zf:
                xml = zf.read("word/document.xml").decode("utf-8")
                self.assertIn("一企一档 360° 全景调研简报", xml)
                self.assertIn("一、企业全生命周期成长时间轴", xml)
                self.assertIn("二、六维全景档案摘要", xml)


if __name__ == "__main__":
    unittest.main()
