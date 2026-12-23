"""
高性能 SQLite WAL 关系型数据治理层 (V4)
支持：
1. GB 32100-2015 MOD-31 18位统一社会信用代码加权校验位硬门禁；
2. 企业多维度分类与标签在线管理（培育类型修改、产业链环节调整、自定义标签单户/批量增删、核心指标动态修订）；
3. 上下游供应关系边在线新增与级联校验；
4. RFC-4180 标准 CSV 解析与单事务批量 Upsert；
5. sys_audit_log 全生命周期数据变更审计追踪。
"""

import os
import io
import csv
from collections import Counter
import re
import math
from uuid import uuid4
from contextlib import closing, contextmanager
from services.analytics_engine import TIER_ORDER
import sqlite3
from datetime import datetime
from typing import Dict, List, Any, Tuple, Optional
import pandas as pd

from services.llm_tagger import tag_enterprise_chain, SEGMENT_KEYWORDS

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "data", "caict_beijing_ai_v4.db")
BACKUP_DB_PATH = os.path.join(BASE_DIR, "data", "caict_beijing_ai_v4_backup.db")

GB32100_CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
GB32100_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
GB32100_REGEX = re.compile(r"^[0-9A-HJ-NPQRTUWXY]{2}[0-9]{6}[0-9A-HJ-NPQRTUWXY]{10}$")


def verify_gb32100_credit_code(code: str) -> Tuple[bool, str]:
    c = str(code or "").strip().upper()
    if len(c) != 18:
        return False, f"长度非法({len(c)}位，要求18位)"
    if not GB32100_REGEX.match(c):
        return False, "包含GB 32100禁用字符(I/O/Z/S/V)或行政区划码段非数字"
    weighted_sum = sum(GB32100_CHARSET.index(c[i]) * GB32100_WEIGHTS[i] for i in range(17))
    expected_check = GB32100_CHARSET[(31 - (weighted_sum % 31)) % 31]
    if c[17] != expected_check:
        return False, f"MOD-31校验位不匹配(第18位应为'{expected_check}'，实际为'{c[17]}')"
    return True, "GB32100-MOD31核验通过"


def parse_rfc4180_csv(csv_text: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    clean = str(csv_text or "").lstrip("\ufeff").strip()
    if not clean:
        return [], ["CSV内容为空"]
    reader = csv.DictReader(io.StringIO(clean, newline=""), strict=True)
    valid_records, errors = [], []
    try:
        rows = list(reader)
    except csv.Error as exc:
        return [], [f"CSV格式错误，第{reader.line_num}行 {exc}"]
    if not rows or len(set(reader.fieldnames)) != len(reader.fieldnames):
        return [], ["无数据或表头重复"]
    for line_idx, row in enumerate(rows, start=2):
        if None in row or None in row.values():
            errors.append(f"第{line_idx}行列数异常")
            continue
        cc = str(row.get("credit_code") or row.get("统一社会信用代码") or "").strip().upper()
        ok, msg = verify_gb32100_credit_code(cc)
        if not ok:
            errors.append(f"第{line_idx}行[{cc or '空代码'}]拦截：{msg}")
            continue
        ename = str(
            row.get("enterprise_name") or row.get("企业法定全称") or row.get("short_name") or ""
        ).strip()
        if not ename:
            errors.append(f"第{line_idx}行[{cc}]拦截：缺少企业名称")
            continue
        row["credit_code"] = cc
        row["enterprise_name"] = ename
        valid_records.append(row)
    return valid_records, errors


def merge_tags(*values):
    """Union in stable order. A replay must not erase a researcher's annotations."""
    parts = (part.strip() for value in values for part in str(value or "").replace("；", ";").split(";"))
    return ";".join(dict.fromkeys(part for part in parts if part))


def checked(cc):
    cc = str(cc or "").strip().upper()
    ok, msg = verify_gb32100_credit_code(cc)
    if not ok:
        raise ValueError(msg)
    return cc


def validate_metrics(tier, patents, rd, center):
    if tier not in TIER_ORDER or center not in ("是", "否", "未知"):
        raise ValueError("培育类型或研发中心取值非法")
    if (patents is not None and (not float(patents).is_integer() or not 0 <= float(patents) <= 1e9)
            or rd is not None and not 0 <= float(rd) <= 100):
        raise ValueError("专利须为非负整数，研发占比须在 0 至 100 之间")


EDGE_SQL = """INSERT INTO rel_supply_chain VALUES (?,?,?,?,?,?,?,?)
 ON CONFLICT(upstream_credit_code,downstream_credit_code) DO UPDATE SET
 relation_type=excluded.relation_type,dependency_weight=excluded.dependency_weight,
 evidence_source=excluded.evidence_source,upstream_short_name=excluded.upstream_short_name,
 downstream_short_name=excluded.downstream_short_name"""


class EnterpriseDBServiceV4:
    def __init__(self, db_path: str = DEFAULT_DB_PATH, backup_path: str = BACKUP_DB_PATH):
        self.db_path = db_path
        self.backup_path = backup_path

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA temp_store = MEMORY;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def _write(self):
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            counts = dict(
                conn.execute(
                    "SELECT qualification_type,count(*) FROM fact_qualification GROUP BY qualification_type"
                )
            )
            series = [counts.get(t, 0) for t in TIER_ORDER[:5]]
            if any(a <= b for a, b in zip(series, series[1:])):
                raise ValueError("演示库资质梯度冲突，整批已撤销。请使用独立披露样本。")

    def log_audit(
        self,
        conn: sqlite3.Connection,
        action_type: str,
        detail: str,
        target_cc: str = "",
        role: str = "规划所研究员",
    ) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO sys_audit_log (event_time, action_type, target_credit_code, operator_role, change_detail) VALUES (?,?,?,?,?)",
            (ts, action_type, target_cc, role, detail),
        )

    def load_all_tables(self) -> Dict[str, pd.DataFrame]:
        conn = self._connect()
        conn.execute("BEGIN")
        tables = {
            "dim_enterprise": pd.read_sql_query("SELECT * FROM dim_enterprise", conn),
            "fact_qualification": pd.read_sql_query("SELECT * FROM fact_qualification", conn),
            "dim_chain_taxonomy": pd.read_sql_query(
                "SELECT * FROM dim_chain_taxonomy ORDER BY segment_code", conn
            ),
            "rel_enterprise_chain": pd.read_sql_query("SELECT * FROM rel_enterprise_chain", conn),
            "fact_enterprise_metrics": pd.read_sql_query("SELECT * FROM fact_enterprise_metrics", conn),
            "rel_supply_chain": pd.read_sql_query("SELECT * FROM rel_supply_chain", conn),
            "sys_audit_log": pd.read_sql_query("SELECT * FROM sys_audit_log ORDER BY log_id DESC", conn),
        }
        conn.close()

        df_ent = tables["dim_enterprise"]
        df_met = tables["fact_enterprise_metrics"].drop(
            columns=["short_name", "highest_tier", "capital_stage", "disclosure_level"], errors="ignore"
        )
        df_main = tables["rel_enterprise_chain"][tables["rel_enterprise_chain"]["role_type"] == "主环节"][
            [
                "map_id",
                "credit_code",
                "segment_code",
                "chain_layer",
                "segment_name",
                "core_product",
                "benchmark_tag",
                "llm_confidence",
                "evidence_snippet",
                "review_status",
            ]
        ]
        # Align one-to-one rows to the registration order. Fail on duplicate keys.
        pieces = [df_ent]
        for frame in (df_main, df_met):
            indexed = frame.set_index("credit_code", verify_integrity=True)
            pieces.append(indexed.reindex(df_ent["credit_code"]).reset_index(drop=True))
        tables["master_view"] = pd.concat(pieces, axis=1)
        return tables

    def update_custom_tags(self, credit_code: str, custom_tags: str) -> None:
        credit_code = checked(credit_code)
        with self._write() as conn:
            old_row = conn.execute(
                "SELECT short_name, custom_tags FROM dim_enterprise WHERE credit_code=?", (credit_code,)
            ).fetchone()
            if not old_row:
                raise KeyError(f"未找到信用代码: {credit_code}")
            conn.execute(
                "UPDATE dim_enterprise SET custom_tags=? WHERE credit_code=?",
                (merge_tags(custom_tags), credit_code),
            )
            self.log_audit(
                conn,
                "TAG_UPDATE",
                f"更新[{old_row[0]}]业务标签: '{old_row[1]}' -> '{merge_tags(custom_tags)}'",
                credit_code,
            )

    def batch_append_custom_tag(self, credit_codes: List[str], new_tag: str) -> int:
        tag_clean = merge_tags(new_tag)
        if not tag_clean or not credit_codes:
            return 0
        cnt = 0
        with self._write() as conn:
            for cc in map(checked, credit_codes):
                row = conn.execute(
                    "SELECT custom_tags FROM dim_enterprise WHERE credit_code=?", (cc,)
                ).fetchone()
                if row:
                    tags = merge_tags(row[0], tag_clean)
                    if tags != (row[0] or ""):
                        conn.execute(
                            "UPDATE dim_enterprise SET custom_tags=? WHERE credit_code=?",
                            (tags, cc),
                        )
                        self.log_audit(conn, "TAG_UPDATE", f"批量标签 [{row[0] or ''}] → [{tags}]", cc)
                        cnt += 1
            if cnt > 0:
                self.log_audit(
                    conn, "BATCH_TAG", f"批量为 {cnt} 家筛选企业追加研究标签 [{tag_clean}]", "BATCH_ENTITIES"
                )

        return cnt

    def update_enterprise_classification_and_metrics(
        self,
        credit_code: str,
        new_tier: str,
        new_segment_code: str,
        new_patents: Optional[int],
        new_rd_pct: Optional[float],
        new_has_rd_center: str,
        new_custom_tags: str,
        *, expected: Optional[pd.Series] = None,
    ) -> None:
        """在线修改企业多维分类（培育梯度、所属产业链环节）、自定义标签与关键画像指标，触发全站动态重算"""
        credit_code = checked(credit_code)
        if new_segment_code not in SEGMENT_KEYWORDS:
            raise ValueError(f"非法环节编码: {new_segment_code}")
        validate_metrics(new_tier, new_patents, new_rd_pct, new_has_rd_center)
        seg_meta = SEGMENT_KEYWORDS[new_segment_code]
        is_sme = "否" if new_tier in ("产业链龙头企业", "制造业单项冠军企业") else "是"

        with self._write() as conn:
            if expected is not None:
                # Compare editable fields under the same write lock as the update.
                current = conn.execute(
                    """SELECT e.credit_code,e.highest_tier,r.segment_code,m.invention_patents,
                              m.rd_personnel_ratio_pct,m.has_municipal_rd_center,e.custom_tags,
                              r.review_status,r.llm_confidence,r.core_product
                       FROM dim_enterprise e JOIN fact_enterprise_metrics m USING(credit_code)
                       JOIN rel_enterprise_chain r USING(credit_code)
                       WHERE e.credit_code=? AND r.role_type='主环节'""", (credit_code,)
                )
                original = tuple(None if pd.isna(expected[key]) else expected[key]
                                 for key, *_ in current.description)
                if current.fetchone() != original:
                    raise ValueError("画像已被其他操作修改，请刷新后核对再保存。")
            row = conn.execute(
                "SELECT short_name, highest_tier, custom_tags FROM dim_enterprise WHERE credit_code=?", (credit_code,)
            ).fetchone()
            if not row:
                raise KeyError(f"未找到企业: {credit_code}")
            sname, old_tier = row[0], row[1]
            new_custom_tags = merge_tags(new_custom_tags)
            if new_custom_tags != (row[2] or ""):
                self.log_audit(conn, "TAG_UPDATE", f"画像标签 [{row[2] or ''}] → [{new_custom_tags}]", credit_code)
            conn.execute(
                "UPDATE dim_enterprise SET highest_tier=?, is_sme=?, custom_tags=? WHERE credit_code=?",
                (new_tier, is_sme, new_custom_tags, credit_code),
            )
            conn.execute(
                """
                UPDATE fact_enterprise_metrics
                SET highest_tier=?, invention_patents=?, rd_personnel_ratio_pct=?, has_municipal_rd_center=?
                WHERE credit_code=?
                """,
                (new_tier, None if new_patents is None else int(new_patents),
                 None if new_rd_pct is None else float(new_rd_pct), new_has_rd_center, credit_code),
            )
            conn.execute(
                """
                UPDATE rel_enterprise_chain
                SET llm_confidence=0.98, segment_code=?, chain_layer=?, segment_name=?, review_status='研究员在线修订锁定'
                WHERE credit_code=? AND role_type='主环节' AND segment_code<>?
                """,
                (new_segment_code, seg_meta["layer"], seg_meta["name"], credit_code, new_segment_code),
            )
            conn.execute(
                "DELETE FROM rel_enterprise_chain WHERE credit_code=? AND role_type!='主环节' AND segment_code=?",
                (credit_code, new_segment_code),
            )
            if new_tier != old_tier:
                qlvl = "国家级" if ("小巨人" in new_tier or "冠军" in new_tier) else "省级(市级)"
                conn.execute(
                    "INSERT INTO fact_qualification VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        "Q" + uuid4().hex,
                        credit_code,
                        sname,
                        new_tier,
                        qlvl,
                        "分类修订",
                        None,
                        None,
                        "模拟",
                        "研究工作台",
                    ),
                )
            self.log_audit(
                conn,
                "PROFILE_EDIT",
                f"在线修订[{sname}]多维属性: 梯度[{old_tier}->{new_tier}], 环节[{new_segment_code}], 专利[{new_patents}], 研发占比[{new_rd_pct}%]",
                credit_code,
            )

    def add_supply_chain_edge(
        self,
        upstream_cc: str,
        downstream_cc: str,
        relation_type: str,
        weight: float = 0.85,
        evidence: str = "规划所研究员调研补充",
    ) -> str:
        upstream_cc, downstream_cc = checked(upstream_cc), checked(downstream_cc)
        if not relation_type.strip() or not 0 < float(weight) <= 1:
            raise ValueError("请填写关系，权重须大于零且不超过 1")
        if upstream_cc == downstream_cc:
            raise ValueError("上下游不能为同一家企业")
        with self._write() as conn:
            u_row = conn.execute(
                "SELECT short_name FROM dim_enterprise WHERE credit_code=?", (upstream_cc,)
            ).fetchone()
            d_row = conn.execute(
                "SELECT short_name FROM dim_enterprise WHERE credit_code=?", (downstream_cc,)
            ).fetchone()
            if not u_row or not d_row:
                raise KeyError("上游或下游企业信用代码不存在")
            conn.execute(
                EDGE_SQL,
                (
                    "E" + uuid4().hex,
                    upstream_cc,
                    u_row[0],
                    downstream_cc,
                    d_row[0],
                    relation_type.strip(),
                    float(weight),
                    evidence.strip(),
                ),
            )
            edge_id = conn.execute(
                "SELECT edge_id FROM rel_supply_chain WHERE upstream_credit_code=? AND downstream_credit_code=?",
                (upstream_cc, downstream_cc),
            ).fetchone()[0]
            self.log_audit(
                conn,
                "EDGE_UPSERT",
                f"新增/更新上下游关联: [{u_row[0]}] -> [{d_row[0]}] ({relation_type})",
                upstream_cc,
            )

        return edge_id

    def confirm_chain_review(self, map_id: str, target_segment_code: str) -> None:
        if target_segment_code not in SEGMENT_KEYWORDS:
            raise ValueError(f"非法产业链环节编码: {target_segment_code}")
        meta = SEGMENT_KEYWORDS[target_segment_code]
        with self._write() as conn:
            row = conn.execute(
                "SELECT credit_code, short_name, segment_code FROM rel_enterprise_chain WHERE map_id=?",
                (map_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"未找到映射记录: {map_id}")
            checked(row[0])
            conn.execute(
                "DELETE FROM rel_enterprise_chain WHERE credit_code=? AND role_type!='主环节' AND segment_code=? AND map_id!=?",
                (row[0], target_segment_code, map_id),
            )
            conn.execute(
                """
                UPDATE rel_enterprise_chain
                SET segment_code=?, chain_layer=?, segment_name=?, llm_confidence=0.98, review_status='研究员已人工复核锁定'
                WHERE map_id=?
                """,
                (target_segment_code, meta["layer"], meta["name"], map_id),
            )
            self.log_audit(
                conn,
                "HUMAN_REVIEW",
                f"人工专家复核[{row[1]}]产业链归属: {row[2]} -> {target_segment_code} ({meta['name']})",
                row[0],
            )

    def upsert_batch_records(
        self, records: List[Dict[str, Any]], review_threshold: float = 0.85
    ) -> Dict[str, Any]:
        inserted, updated, rejected = 0, 0, []
        review_queue = []

        with self._write() as conn:
            cur = conn.cursor()
            conn.row_factory = sqlite3.Row
            names = {}
            for r in conn.execute("SELECT short_name,credit_code FROM dim_enterprise"):
                names.setdefault(r[0], set()).add(r[1])
            statements = {}
            for table in ("dim_enterprise", "fact_enterprise_metrics"):
                cols = [c[1] for c in conn.execute(f"PRAGMA table_info({table})")]
                update = ",".join(f"{col}=excluded.{col}" for col in cols[1:])
                statements[table] = (
                    f"INSERT INTO {table} VALUES ({','.join('?' for _ in cols)}) ON CONFLICT(credit_code) DO UPDATE SET {update}"
                )
            links = []
            frequencies = Counter(str(r.get('credit_code') or '').strip().upper() for r in records)
            for raw in records:
                rec = {k: str(v).strip() for k, v in raw.items() if v is not None and str(v).strip()}
                cc = rec.get("credit_code", "").upper()
                try:
                    checked(cc)
                    if frequencies[cc] > 1:
                        raise ValueError("批内信用代码重复，请核对后分批导入")
                    old = dict(
                        conn.execute("SELECT * FROM dim_enterprise WHERE credit_code=?", (cc,)).fetchone()
                        or {}
                    )
                    met = dict(
                        conn.execute(
                            "SELECT * FROM fact_enterprise_metrics WHERE credit_code=?", (cc,)
                        ).fetchone()
                        or {}
                    )
                    x = {**met, **old, **rec}
                    name = x.get("enterprise_name") or x.get("short_name")
                    if not name or old and name != old["enterprise_name"]:
                        raise ValueError("企业名称为空或同码异名，需核实")
                    sn = x.get("short_name", name)
                    if old and sn != old["short_name"]:
                        raise ValueError("同码不同简称，需核实")
                    tier, district = x.get("highest_tier"), x.get("district")
                    if not district or not re.fullmatch(r"[一-龥]{2,10}区", district):
                        raise ValueError("请填写区域全称")
                    date = x.get("founded_date", "未知")
                    year = datetime.strptime(date, "%Y-%m-%d").year if date != "未知" else 0
                    center = x.get("has_municipal_rd_center", "未知")

                    def num(key, integer=False):
                        v = x.get(key)
                        if v is None:
                            return None
                        v = float(v)
                        if not math.isfinite(v) or not 0 <= v <= 1e12 or integer and not v.is_integer():
                            raise ValueError(key + " 数值无效")
                        return int(v) if integer else v

                    pat, rd = num("invention_patents", True), num("rd_personnel_ratio_pct")
                    validate_metrics(tier, pat, rd, center)
                    cap = x.get("capital_stage", "未知")
                    stock = x.get("stock_code", "未上市")
                    scope = x.get("business_scope", "")
                    prod = rec.get("core_product") or scope or "待补充"
                    disc = "模拟数据，未逐项核实"
                    ent = (
                        cc,
                        name,
                        sn,
                        district,
                        x.get("industrial_park", "未知"),
                        date,
                        year,
                        num("reg_capital_wan"),
                        tier,
                        "否" if tier in TIER_ORDER[-2:] else "是",
                        cap,
                        stock,
                        merge_tags(old.get("custom_tags"), rec.get("custom_tags")),
                        scope,
                        old.get("disclosure_level", disc),
                    )
                    metrics = (
                        cc,
                        sn,
                        tier,
                        x.get("is_high_tech", "未知"),
                        pat,
                        num("software_copyrights", True),
                        num("trademarks_count", True),
                        num("standards_count", True),
                        num("tech_awards_count", True),
                        center,
                        cap,
                        met.get("revenue_2025_yi") if "未上市" not in stock else None,
                        met.get("revenue_band", "未核实"),
                        met.get("growth_signal", "未知"),
                        num("gov_bid_count", True),
                        rd,
                        x.get("has_talent_workstation", "未知"),
                        x.get("core_team_tag", "未知"),
                        met.get("disclosure_level", disc),
                    )
                except (ValueError, TypeError, OverflowError) as ex:
                    rejected.append(f"{cc} {ex}")
                    continue
                for table, vals in (("dim_enterprise", ent), ("fact_enterprise_metrics", metrics)):
                    conn.execute(statements[table], vals)
                names.setdefault(sn, set()).add(cc)
                batch = rec.get("qualification_batch", "导入分类")
                if not old or old["highest_tier"] != tier or "qualification_batch" in rec:
                    conn.execute(
                        """INSERT INTO fact_qualification SELECT ?,?,?,?,?,?,?,?,?,?
                       WHERE NOT EXISTS(SELECT 1 FROM fact_qualification WHERE credit_code=? AND qualification_type=? AND batch_name=?)""",
                        (
                            "Q" + uuid4().hex,
                            cc,
                            sn,
                            tier,
                            "待核实",
                            batch,
                            None,
                            None,
                            "模拟",
                            "导入",
                            cc,
                            tier,
                            batch,
                        ),
                    )
                if not old:
                    inserted += 1
                    tag = tag_enterprise_chain(prod, scope, review_threshold)
                    for role, key in (("主环节", "primary"), ("协同跨界环节", "secondary")):
                        code = tag[key + "_code"]
                        if not code:
                            continue
                        mid = "M" + uuid4().hex
                        conn.execute(
                            "INSERT INTO rel_enterprise_chain VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (
                                mid,
                                cc,
                                sn,
                                code,
                                tag[key + "_layer"],
                                tag[key + "_name"],
                                role,
                                prod,
                                batch,
                                tag["confidence"],
                                tag["evidence_snippet"],
                                tag["review_status"],
                            ),
                        )
                        if tag["needs_review"] and key == "primary":
                            review_queue.append(
                                dict(
                                    map_id=mid,
                                    credit_code=cc,
                                    short_name=sn,
                                    confidence=tag["confidence"],
                                    suggested_segment=code,
                                )
                            )
                else:
                    updated += 1
                    if rec.get("core_product"):
                        primary = conn.execute(
                            "SELECT map_id,segment_code,core_product,llm_confidence FROM rel_enterprise_chain "
                            "WHERE credit_code=? AND role_type='主环节'", (cc,)
                        ).fetchone()
                        if not primary:
                            raise ValueError("缺少主环节，已撤销导入")
                        if prod != (primary["core_product"] or "").strip():
                            # Changed evidence invalidates the old lock. Keep the segment until review.
                            score = min(float(primary["llm_confidence"] or 0), 0.84)
                            reason = f"主产品变更，暂沿用原环节。新产品：{prod[:160]}"
                            conn.execute(
                                "UPDATE rel_enterprise_chain SET core_product=?, llm_confidence=?, "
                                "review_status='待人工专家复核', evidence_snippet=? WHERE map_id=?",
                                (prod, score, reason, primary["map_id"]),
                            )
                            review_queue.append(dict(map_id=primary["map_id"], credit_code=cc,
                                                     short_name=sn, confidence=score,
                                                     suggested_segment=primary["segment_code"]))
                            self.log_audit(conn, "PRODUCT_CHANGE",
                                           f"主产品变更：{primary['core_product']} → {prod}", cc)
                links.append((cc, sn, rec))
            skipped_edges = 0
            for cc, sn, rec in links:
                for side in ("upstream", "downstream"):
                    partner = rec.get(side + "_partner_short_name")
                    if not partner:
                        continue
                    ids = names.get(partner, set())
                    if len(ids) != 1 or cc in ids:
                        skipped_edges += 1
                        reason = "伙伴缺失" if not ids else ("简称歧义" if len(ids) > 1 else "自环")
                        self.log_audit(conn, "EDGE_SKIPPED", f"{reason} {side} {partner}", cc)
                        continue
                    pair = [(cc, sn), (checked(next(iter(ids))), partner)]
                    if side == "upstream":
                        pair.reverse()
                    # Under the existing batch transaction, imports only add missing pairs.
                    # Only the deliberate edge editor may revise evidence or dependency.
                    endpoints = (pair[0][0], pair[1][0])
                    existing = conn.execute(
                        "SELECT relation_type,dependency_weight,evidence_source FROM rel_supply_chain "
                        "WHERE upstream_credit_code=? AND downstream_credit_code=?", endpoints
                    ).fetchone()
                    relation = rec.get("relation_note") or "模拟关联"
                    if existing:
                        if tuple(existing) != (relation, 0.84, "导入待核"):
                            skipped_edges += 1
                            self.log_audit(conn, "EDGE_SKIPPED",
                                           f"保留已有关系 {endpoints[0]} 到 {endpoints[1]}，导入建议 {relation}", cc)
                        continue
                    conn.execute(
                        EDGE_SQL,
                        (
                            "E" + uuid4().hex,
                            *pair[0],
                            *pair[1],
                            relation,
                            0.84,
                            "导入待核",
                        ),
                    )
            self.log_audit(
                conn,
                "BATCH_UPSERT",
                f"新增{inserted} 更新{updated} 拦截{len(rejected)} 跳过关系{skipped_edges} 待复核{len(review_queue)}",
                "BATCH_TX",
            )
            total_now = cur.execute("SELECT COUNT(*) FROM dim_enterprise").fetchone()[0]

        return {
            "inserted": inserted,
            "updated": updated,
            "rejected_count": len(rejected),
            "skipped_edges": skipped_edges,
            "rejected_reasons": rejected,
            "total_enterprises": total_now,
            "low_confidence_reviews": review_queue,
        }

    def reset_to_baseline(self) -> None:
        if not os.path.isfile(self.backup_path):
            raise FileNotFoundError(self.backup_path)
        with closing(sqlite3.connect(self.backup_path)) as source, closing(self._connect()) as dest:
            for (cc,) in source.execute("SELECT credit_code FROM dim_enterprise"):
                checked(cc)
            dest.execute("ATTACH DATABASE ? AS original", (str(self.backup_path),))
            with dest:
                dest.execute("BEGIN IMMEDIATE")
                tables = (
                    "dim_enterprise",
                    "fact_enterprise_metrics",
                    "fact_qualification",
                    "rel_enterprise_chain",
                    "rel_supply_chain",
                )
                for name in reversed(tables):
                    dest.execute(f"DELETE FROM main.{name}")
                for name in tables:
                    dest.execute(f"INSERT INTO main.{name} SELECT * FROM original.{name}")
                self.log_audit(dest, "RESET", "模拟库还原，保留公开标注与审计历史")
