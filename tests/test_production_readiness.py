"""Production-readiness tests: strict PBKDF2/Bearer auth, dynamic policy engine,
visit/risk ticket workflow, server-side masking, and immutable audit trail.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.live_sync_server import LiveSyncApp, SSEBroker
from services.live_collector import LiveSyncRepository
from services.prod_store import ProdStore, mask_for_role


class ProductionReadinessTest(unittest.TestCase):
    def _make_strict_app(self, td: str) -> LiveSyncApp:
        p = Path(td)
        repo = LiveSyncRepository(p / "q.json", p / "f.json", p / "s.json")
        return LiveSyncApp(
            repo,
            SSEBroker(),
            prod_db_path=p / "prod.db",
            strict_auth=True,
        )

    def test_01_strict_auth_login_rbac_and_logout_revocation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = self._make_strict_app(td)

            # Unauthenticated write & audit must be rejected with 401 in strict production mode
            c_noauth, _, _ = app.handle_post("/api/v1/policies", {"title": "非法写入"})
            self.assertEqual(c_noauth, 401)
            c_aud_noauth, _, _ = app.handle_get("/api/v1/audit")
            self.assertEqual(c_aud_noauth, 401)

            # Wrong password fails with 401 and records AUTH_FAIL audit
            c_bad, _, _ = app.handle_post("/api/v1/auth/login", {"username": "admin", "password": "wrong"})
            self.assertEqual(c_bad, 401)

            # Leader (viewer) login succeeds, gets Bearer token, cannot write policies or view audit
            c_l, _, b_l = app.handle_post("/api/v1/auth/login", {"username": "leader", "password": "BeijingAI@2026"})
            self.assertEqual(c_l, 200)
            leader_tok = json.loads(b_l)["token"]
            c_l_write, _, _ = app.handle_post("/api/v1/policies", {"title": "领导不可写"}, token=leader_tok)
            self.assertEqual(c_l_write, 403)
            c_l_aud, _, _ = app.handle_get("/api/v1/audit", token=leader_tok)
            self.assertEqual(c_l_aud, 403)

            # Researcher can create policies & tickets, cannot create users
            c_r, _, b_r = app.handle_post("/api/v1/auth/login", {"username": "researcher", "password": "BeijingAI@2026"})
            self.assertEqual(c_r, 200)
            res_tok = json.loads(b_r)["token"]
            c_r_pol, _, b_pol = app.handle_post(
                "/api/v1/policies",
                {"title": "2026具身智能专项补贴", "dept": "市经信局", "benefit": "最高500万", "rules": {"min_pat": 10}},
                token=res_tok,
            )
            self.assertEqual(c_r_pol, 200)
            self.assertEqual(json.loads(b_pol)["policy"]["title"], "2026具身智能专项补贴")
            c_r_user, _, _ = app.handle_post(
                "/api/v1/auth/users",
                {"username": "newu", "role": "viewer", "password": "Password123"},
                token=res_tok,
            )
            self.assertEqual(c_r_user, 403)

            # Admin can provision user, inspect immutable audit log, and revoke token on logout
            c_a, _, b_a = app.handle_post("/api/v1/auth/login", {"username": "admin", "password": "BeijingAI@2026"})
            self.assertEqual(c_a, 200)
            admin_tok = json.loads(b_a)["token"]
            c_u, _, _ = app.handle_post(
                "/api/v1/auth/users",
                {"username": "haidian_ops", "display_name": "海淀区专员", "role": "researcher", "district_scope": "海淀区", "password": "Haidian@2026"},
                token=admin_tok,
            )
            self.assertEqual(c_u, 200)
            c_aud, _, b_aud = app.handle_get("/api/v1/audit", token=admin_tok)
            self.assertEqual(c_aud, 200)
            actions = {x["action_type"] for x in json.loads(b_aud)["logs"]}
            self.assertTrue({"AUTH_FAIL", "AUTH_LOGIN", "POLICY_UPSERT", "USER_UPSERT"}.issubset(actions))

            # Logout revokes token immediately
            c_out, _, _ = app.handle_post("/api/v1/auth/logout", {}, token=admin_tok)
            self.assertEqual(c_out, 200)
            c_after, _, _ = app.handle_get("/api/v1/auth/me", token=admin_tok)
            self.assertEqual(c_after, 401)

    def test_02_tickets_workflow_and_field_masking(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = self._make_strict_app(td)
            _, _, b_r = app.handle_post("/api/v1/auth/login", {"username": "researcher", "password": "BeijingAI@2026"})
            tok = json.loads(b_r)["token"]

            c_new, _, b_new = app.handle_post(
                "/api/v1/tickets",
                {"enterprise_name": "北京智谱华章科技有限公司", "district": "海淀区", "title": "算力券回访", "priority": "高"},
                token=tok,
            )
            self.assertEqual(c_new, 200)
            tid = json.loads(b_new)["ticket"]["ticket_id"]

            c_upd, _, b_upd = app.handle_post(
                "/api/v1/tickets/update",
                {"ticket_id": tid, "status": "已闭环", "resolution": "已完成政策兑现"},
                token=tok,
            )
            self.assertEqual(c_upd, 200)
            self.assertEqual(json.loads(b_upd)["ticket"]["status"], "已闭环")

            # Verify server-side masking hides sensitive contact fields from viewer
            masked = mask_for_role({"enterprise_name": "测试", "contact_phone": "13800138000"}, "viewer")
            self.assertNotIn("13800138000", masked["contact_phone"])
            unmasked = mask_for_role({"enterprise_name": "测试", "contact_phone": "13800138000"}, "researcher")
            self.assertEqual(unmasked["contact_phone"], "13800138000")

            # Verify health endpoint returns real counts
            c_h, _, b_h = app.handle_get("/api/v1/health")
            self.assertEqual(c_h, 200)
            h = json.loads(b_h)
            self.assertEqual(h["status"], "healthy")
            self.assertGreaterEqual(h["policies"], 5)
            self.assertGreaterEqual(h["tickets"], 4)


if __name__ == "__main__":
    unittest.main()
