"""Production-grade persistence, PBKDF2 auth, signed session tokens, dynamic policies,
visit/risk tickets, governance dictionaries, and immutable audit trail.

Zero third-party dependencies (Python stdlib sqlite3 + hashlib + hmac + secrets).
Supports SQLite WAL out-of-the-box and mirrors PostgreSQL 16 DDL in scale_storage.py.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROLE_LEVELS = {"viewer": 1, "researcher": 2, "reviewer": 3, "admin": 4}

DEFAULT_POLICIES = [
    {
        "policy_id": "POL_COMPUTE",
        "title": "北京市人工智能算力券专项补贴",
        "dept": "市经信局 / 市科委",
        "benefit": "最高按年度算力采购额 20% 给予补贴",
        "rule_desc": "处于大模型/多模态/具身智能/智算云等核心赛道，且研发人员占比 ≥ 40%",
        "rules": {"segments": ["L1-03", "L2-01", "L2-02", "L2-03", "L2-04"], "min_rd": 40, "min_pat": 0, "tiers": [], "need_no_rd_center": False, "keyword": ""},
        "enabled": True,
    },
    {
        "policy_id": "POL_FIRST_SW",
        "title": "首版次软件与行业大模型示范应用奖励",
        "dept": "市经信局",
        "benefit": "纳入示范目录并优先对接政府采购场景",
        "rule_desc": "位于行业应用或关键技术层，且具备有效发明专利 ≥ 15 项",
        "rules": {"segments": ["L2-01", "L2-02", "L2-03", "L2-04", "L3-01", "L3-02", "L3-03", "L3-04"], "min_rd": 0, "min_pat": 15, "tiers": [], "need_no_rd_center": False, "keyword": ""},
        "enabled": True,
    },
    {
        "policy_id": "POL_LG_AWARD",
        "title": "国家级专精特新“小巨人”高质量奖励",
        "dept": "工信部 / 市经信局",
        "benefit": "重点资金奖补 + 金融授信绿色通道",
        "rule_desc": "已获评国家级专精特新“小巨人”或制造业单项冠军企业",
        "rules": {"segments": [], "min_rd": 0, "min_pat": 0, "tiers": ["专精特新“小巨人”企业", "制造业单项冠军企业"], "need_no_rd_center": False, "keyword": ""},
        "enabled": True,
    },
    {
        "policy_id": "POL_RD_CTR",
        "title": "市级企业技术中心 / 研发机构创建支持",
        "dept": "市科委 / 市经信局",
        "benefit": "研发设备后补助与重点实验室共建优先",
        "rule_desc": "尚未获评市级研发机构，且发明专利 ≥ 20 项、研发占比 ≥ 45%",
        "rules": {"segments": [], "min_rd": 45, "min_pat": 20, "tiers": [], "need_no_rd_center": True, "keyword": ""},
        "enabled": True,
    },
    {
        "policy_id": "POL_STD_GREEN",
        "title": "AI 国家/行业标准制定资助计划",
        "dept": "市市场监管局 / 市经信局",
        "benefit": "牵头/参与标准制定专项资金奖励",
        "rule_desc": "有效发明专利 ≥ 10 项且研发占比 ≥ 35% 的标准核心起草梯队",
        "rules": {"segments": [], "min_rd": 35, "min_pat": 10, "tiers": [], "need_no_rd_center": False, "keyword": ""},
        "enabled": True,
    },
]

DEFAULT_TICKETS = [
    {
        "ticket_id": "TK-2026-001",
        "ticket_type": "重点企业走访",
        "priority": "高",
        "status": "跟进中",
        "credit_code": "91110108MA01KP2T5U",
        "enterprise_name": "北京智谱华章科技有限公司",
        "district": "海淀区",
        "title": "大模型算力券兑现与行业示范场景对接回访",
        "assignee": "大模型研究组·张工",
        "notes": "已完成首轮走访，企业反馈希望加快跨区智算中心高速互联协同。",
        "resolution": "",
    },
    {
        "ticket_id": "TK-2026-002",
        "ticket_type": "补链风险核查",
        "priority": "高",
        "status": "待分派",
        "credit_code": "91110108MA0044ED5J",
        "enterprise_name": "中科寒武纪科技股份有限公司",
        "district": "海淀区",
        "title": "国产训练芯片下游大模型生态适配进度核查",
        "assignee": "算力设施组",
        "notes": "处于产业链高中心性咽喉节点，建议季度跟踪下游 7 家骨干企业适配情况。",
        "resolution": "",
    },
    {
        "ticket_id": "TK-2026-003",
        "ticket_type": "梯队升格辅导",
        "priority": "中",
        "status": "已闭环",
        "credit_code": "91110108MA01RWUG4Y",
        "enterprise_name": "摩尔线程智能科技（北京）有限责任公司",
        "district": "海淀区",
        "title": "专精特新“小巨人”高质量复核及市级研发中心配套服务",
        "assignee": "梯队培育组·李工",
        "notes": "已核对发明专利与研发占比达标情况。",
        "resolution": "已纳入重点培育库并完成政策红利定向推送。",
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_bytes = bytes.fromhex(salt) if salt else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 120_000)
    return f"pbkdf2_sha256${salt_bytes.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, expected_hex = stored.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt_hex)
        return hmac.compare_digest(candidate, stored)
    except Exception:
        return False


def mask_for_role(record: Dict[str, Any], role: str) -> Dict[str, Any]:
    """Server-side field masking before JSON serialization for lower-privilege roles."""
    out = dict(record)
    if ROLE_LEVELS.get(role, 0) < ROLE_LEVELS["researcher"]:
        for k in ("contact_phone", "contact_email", "internal_remark", "private_contact"):
            if k in out and out[k]:
                out[k] = "***（需研究员及以上权限查看）"
    return out


class ProdStore:
    """ACID SQLite WAL backend store for real multi-user commercial deployment."""

    def __init__(self, db_path: Path, secret_key: Optional[str] = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.secret_key = (secret_key or os.environ.get("PROD_AUTH_SECRET") or secrets.token_hex(32)).encode("utf-8")
        self._revoked: set[str] = set()
        self._init_schema()
        self._seed_defaults()

    def _conn(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.db_path), timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def _init_schema(self) -> None:
        with closing(self._conn()) as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS sys_users (
                    username TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    district_scope TEXT DEFAULT '',
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS prod_policies (
                    policy_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    dept TEXT NOT NULL,
                    benefit TEXT NOT NULL,
                    rule_desc TEXT NOT NULL,
                    rules_json TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS prod_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    ticket_type TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    credit_code TEXT DEFAULT '',
                    enterprise_name TEXT NOT NULL,
                    district TEXT DEFAULT '',
                    title TEXT NOT NULL,
                    assignee TEXT DEFAULT '',
                    notes TEXT DEFAULT '',
                    resolution TEXT DEFAULT '',
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS prod_gov_store (
                    store_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS prod_audit_log (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_time TEXT NOT NULL,
                    username TEXT NOT NULL,
                    role TEXT NOT NULL,
                    action_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    client_ip TEXT DEFAULT ''
                );
                """
            )
            con.commit()

    def _seed_defaults(self) -> None:
        default_pw = os.environ.get("PROD_DEFAULT_PASSWORD", "BeijingAI@2026")
        now = utc_now()
        with closing(self._conn()) as con:
            if con.execute("SELECT COUNT(*) FROM sys_users").fetchone()[0] == 0:
                users = [
                    ("admin", "系统管理员", "admin", "", hash_password(default_pw)),
                    ("reviewer", "专家审核员", "reviewer", "", hash_password(default_pw)),
                    ("researcher", "产业研究员", "researcher", "", hash_password(default_pw)),
                    ("leader", "分管领导(只读)", "viewer", "", hash_password(default_pw)),
                ]
                con.executemany(
                    "INSERT INTO sys_users(username, display_name, role, district_scope, password_hash, is_active, created_at) VALUES (?,?,?,?,?,1,?)",
                    [(u, d, r, ds, ph, now) for u, d, r, ds, ph in users],
                )
            if con.execute("SELECT COUNT(*) FROM prod_policies").fetchone()[0] == 0:
                for p in DEFAULT_POLICIES:
                    con.execute(
                        "INSERT INTO prod_policies(policy_id, title, dept, benefit, rule_desc, rules_json, enabled, updated_by, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (p["policy_id"], p["title"], p["dept"], p["benefit"], p["rule_desc"], json.dumps(p["rules"], ensure_ascii=False), 1, "system", now),
                    )
            if con.execute("SELECT COUNT(*) FROM prod_tickets").fetchone()[0] == 0:
                for t in DEFAULT_TICKETS:
                    con.execute(
                        "INSERT INTO prod_tickets(ticket_id, ticket_type, priority, status, credit_code, enterprise_name, district, title, assignee, notes, resolution, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (t["ticket_id"], t["ticket_type"], t["priority"], t["status"], t["credit_code"], t["enterprise_name"], t["district"], t["title"], t["assignee"], t["notes"], t["resolution"], "system", now, now),
                    )
            con.commit()

    # ---- Auth & Signed Tokens ----
    def issue_token(self, user: Dict[str, Any], ttl_seconds: int = 86400) -> str:
        payload = {
            "sub": user["username"],
            "name": user["display_name"],
            "role": user["role"],
            "district_scope": user.get("district_scope", ""),
            "exp": int(time.time()) + ttl_seconds,
            "jti": secrets.token_hex(8),
        }
        raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).decode("ascii")
        sig = hmac.new(self.secret_key, raw.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{raw}.{sig}"

    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        if not token or "." not in token or token in self._revoked:
            return None
        try:
            raw, sig = token.split(".", 1)
            expected = hmac.new(self.secret_key, raw.encode("ascii"), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, expected):
                return None
            payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
            if int(payload.get("exp", 0)) < int(time.time()):
                return None
            return payload
        except Exception:
            return None

    def revoke_token(self, token: str) -> None:
        if token:
            self._revoked.add(token)

    def authenticate(self, username: str, password: str, client_ip: str = "") -> Optional[Tuple[str, Dict[str, Any]]]:
        with closing(self._conn()) as con:
            row = con.execute("SELECT * FROM sys_users WHERE username=? AND is_active=1", (username.strip(),)).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                self.record_audit(username or "anonymous", "guest", "AUTH_FAIL", username or "-", "登录失败：账号或密码错误", client_ip)
                return None
            user = {
                "username": row["username"],
                "display_name": row["display_name"],
                "role": row["role"],
                "district_scope": row["district_scope"] or "",
            }
            token = self.issue_token(user)
            self.record_audit(user["username"], user["role"], "AUTH_LOGIN", user["username"], "账号登录成功", client_ip)
            return token, user

    def create_user(self, username: str, display_name: str, role: str, password: str, district_scope: str, actor: str) -> Dict[str, Any]:
        if role not in ROLE_LEVELS:
            raise ValueError(f"Unsupported role: {role}")
        if len(password) < 6:
            raise ValueError("密码长度不能少于 6 位")
        now = utc_now()
        with closing(self._conn()) as con:
            con.execute(
                "INSERT OR REPLACE INTO sys_users(username, display_name, role, district_scope, password_hash, is_active, created_at) VALUES (?,?,?,?,?,1,?)",
                (username.strip(), display_name.strip() or username.strip(), role, district_scope.strip(), hash_password(password), now),
            )
            con.commit()
        self.record_audit(actor, "admin", "USER_UPSERT", username, f"配置账号 {username}（角色：{role}，辖区：{district_scope or '全市'}）")
        return {"username": username.strip(), "display_name": display_name.strip() or username.strip(), "role": role, "district_scope": district_scope.strip()}

    def list_users(self) -> List[Dict[str, Any]]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT username, display_name, role, district_scope, is_active, created_at FROM sys_users ORDER BY created_at").fetchall()
            return [dict(r) for r in rows]

    # ---- Dynamic Configurable Policies ----
    def list_policies(self) -> List[Dict[str, Any]]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT * FROM prod_policies WHERE enabled=1 ORDER BY updated_at DESC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["rules"] = json.loads(d.pop("rules_json"))
                d["enabled"] = bool(d["enabled"])
                out.append(d)
            return out

    def upsert_policy(self, body: Dict[str, Any], username: str, role: str) -> Dict[str, Any]:
        pid = str(body.get("policy_id") or ("POL_" + secrets.token_hex(4).upper())).strip()
        title = str(body.get("title") or "").strip()
        if not title:
            raise ValueError("政策标题不能为空")
        dept = str(body.get("dept") or "市经信局").strip()
        benefit = str(body.get("benefit") or "专项扶持与示范对接").strip()
        rule_desc = str(body.get("rule_desc") or "按结构化条件自动匹配").strip()
        rules = body.get("rules") if isinstance(body.get("rules"), dict) else {}
        now = utc_now()
        with closing(self._conn()) as con:
            con.execute(
                "INSERT OR REPLACE INTO prod_policies(policy_id, title, dept, benefit, rule_desc, rules_json, enabled, updated_by, updated_at) VALUES (?,?,?,?,?,?,1,?,?)",
                (pid, title, dept, benefit, rule_desc, json.dumps(rules, ensure_ascii=False), username, now),
            )
            con.commit()
        self.record_audit(username, role, "POLICY_UPSERT", pid, f"维护政策条款 [{title}]")
        return {"policy_id": pid, "title": title, "dept": dept, "benefit": benefit, "rule_desc": rule_desc, "rules": rules, "enabled": True, "updated_by": username, "updated_at": now}

    def delete_policy(self, policy_id: str, username: str, role: str) -> bool:
        with closing(self._conn()) as con:
            cur = con.execute("UPDATE prod_policies SET enabled=0, updated_by=?, updated_at=? WHERE policy_id=?", (username, utc_now(), policy_id))
            con.commit()
            if cur.rowcount:
                self.record_audit(username, role, "POLICY_DELETE", policy_id, f"停用政策条款 [{policy_id}]")
                return True
            return False

    # ---- Visit & Risk Follow-up Tickets ----
    def list_tickets(self, role: str) -> List[Dict[str, Any]]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT * FROM prod_tickets ORDER BY updated_at DESC").fetchall()
            return [mask_for_role(dict(r), role) for r in rows]

    def create_ticket(self, body: Dict[str, Any], username: str, role: str) -> Dict[str, Any]:
        tid = str(body.get("ticket_id") or ("TK-" + datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(2).upper()))
        title = str(body.get("title") or "").strip()
        ent = str(body.get("enterprise_name") or "").strip()
        if not title or not ent:
            raise ValueError("工单标题与企业名称不能为空")
        now = utc_now()
        rec = {
            "ticket_id": tid,
            "ticket_type": str(body.get("ticket_type") or "重点企业走访").strip(),
            "priority": str(body.get("priority") or "中").strip(),
            "status": str(body.get("status") or "待分派").strip(),
            "credit_code": str(body.get("credit_code") or "").strip(),
            "enterprise_name": ent,
            "district": str(body.get("district") or "").strip(),
            "title": title,
            "assignee": str(body.get("assignee") or username).strip(),
            "notes": str(body.get("notes") or "").strip(),
            "resolution": str(body.get("resolution") or "").strip(),
            "created_by": username,
            "created_at": now,
            "updated_at": now,
        }
        with closing(self._conn()) as con:
            con.execute(
                "INSERT OR REPLACE INTO prod_tickets(ticket_id, ticket_type, priority, status, credit_code, enterprise_name, district, title, assignee, notes, resolution, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                tuple(rec[k] for k in ("ticket_id", "ticket_type", "priority", "status", "credit_code", "enterprise_name", "district", "title", "assignee", "notes", "resolution", "created_by", "created_at", "updated_at")),
            )
            con.commit()
        self.record_audit(username, role, "TICKET_CREATE", tid, f"创建工单 [{ent}] {title}（{rec['status']}）")
        return rec

    def update_ticket(self, body: Dict[str, Any], username: str, role: str) -> Optional[Dict[str, Any]]:
        tid = str(body.get("ticket_id") or "").strip()
        if not tid:
            return None
        now = utc_now()
        with closing(self._conn()) as con:
            row = con.execute("SELECT * FROM prod_tickets WHERE ticket_id=?", (tid,)).fetchone()
            if not row:
                return None
            cur = dict(row)
            for k in ("status", "assignee", "notes", "resolution", "priority"):
                if k in body and body[k] is not None:
                    cur[k] = str(body[k]).strip()
            cur["updated_at"] = now
            con.execute(
                "UPDATE prod_tickets SET status=?, assignee=?, notes=?, resolution=?, priority=?, updated_at=? WHERE ticket_id=?",
                (cur["status"], cur["assignee"], cur["notes"], cur["resolution"], cur["priority"], now, tid),
            )
            con.commit()
        self.record_audit(username, role, "TICKET_UPDATE", tid, f"更新工单 [{cur['enterprise_name']}] 状态→{cur['status']}")
        return cur

    # ---- Governance Dictionaries Persistence ----
    def get_governance(self) -> Dict[str, Any]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT store_key, payload_json, updated_by, updated_at FROM prod_gov_store").fetchall()
            return {r["store_key"]: json.loads(r["payload_json"]) for r in rows}

    def save_governance(self, store_key: str, payload: Any, username: str, role: str) -> Dict[str, Any]:
        now = utc_now()
        with closing(self._conn()) as con:
            con.execute(
                "INSERT OR REPLACE INTO prod_gov_store(store_key, payload_json, updated_by, updated_at) VALUES (?,?,?,?)",
                (store_key, json.dumps(payload, ensure_ascii=False), username, now),
            )
            con.commit()
        self.record_audit(username, role, "GOV_DICT_SAVE", store_key, f"保存治理字典 [{store_key}]")
        return {"ok": True, "store_key": store_key, "updated_at": now}

    # ---- Immutable Server-Side Audit Trail ----
    def record_audit(self, username: str, role: str, action_type: str, target_id: str, detail: str, client_ip: str = "") -> None:
        with closing(self._conn()) as con:
            con.execute(
                "INSERT INTO prod_audit_log(event_time, username, role, action_type, target_id, detail, client_ip) VALUES (?,?,?,?,?,?,?)",
                (utc_now(), username, role, action_type, target_id, detail, client_ip),
            )
            con.commit()

    def list_audit(self, limit: int = 100) -> List[Dict[str, Any]]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT * FROM prod_audit_log ORDER BY log_id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def health_summary(self) -> Dict[str, Any]:
        with closing(self._conn()) as con:
            return {
                "status": "healthy",
                "timestamp": utc_now(),
                "users": con.execute("SELECT COUNT(*) FROM sys_users WHERE is_active=1").fetchone()[0],
                "policies": con.execute("SELECT COUNT(*) FROM prod_policies WHERE enabled=1").fetchone()[0],
                "tickets": con.execute("SELECT COUNT(*) FROM prod_tickets").fetchone()[0],
                "audit_logs": con.execute("SELECT COUNT(*) FROM prod_audit_log").fetchone()[0],
            }
