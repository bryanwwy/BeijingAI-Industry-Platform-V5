"""End-to-end 100,000-enterprise provincial/municipal scale benchmark (M1–M5).

Runs completely in an isolated temporary directory without modifying any
production SQLite database. Measures real wall-clock SLAs across all 5 links:
- M1: Nationwide GB/T 2260 + GB 32100 streaming CSV ingestion (100,000 rows)
- M2: SQLite WAL + FTS5 trigram bulk load, keyset pagination, CJK search, SQL push-down agg
- M3: Aho-Corasick tagging (100k), vectorized LQ/HHI (100k), sparse 15k-node graph, 16-policy Beam-Pareto
- M4: Province-partitioned inverted index (100k) + white-box temporal attention recommendation
- M5: REST/WSGI Service Gateway RBAC + P95 latency over 100k stored enterprises
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.db_service import GB32100_CHARSET, GB32100_WEIGHTS
from services.platform_api import ProvincialServiceGateway
from services.scale_analytics import (
    AhoCorasickChainTagger,
    compute_adaptive_supply_centrality,
    compute_vectorized_lq_hhi,
    solve_adaptive_policy_pareto,
)
from services.scale_ingestion import stream_ingest_csv
from services.scale_storage import SQLiteScaleStore
from services.temporal_attention import ProvincialCandidateIndex


def _make_cc(div6: str, seq: int) -> str:
    body = f"91{div6}ME{seq:07d}"
    s = sum(GB32100_CHARSET.index(body[i]) * GB32100_WEIGHTS[i] for i in range(17))
    return body + GB32100_CHARSET[(31 - (s % 31)) % 31]


def run_benchmark(n_enterprises: int = 100000) -> dict:
    divs = [
        ("110108", "海淀区"), ("110400", "经开区"), ("310115", "浦东新区"),
        ("440305", "南山区"), ("320571", "苏州工业园区"), ("330106", "西湖区"),
        ("510109", "成都高新区"), ("420185", "武汉东湖高新区"),
    ]
    products = [
        ("L1-01", "全功能GPU与异构推理加速卡", ["GPU", "加速卡", "芯片", "算力"]),
        ("L1-03", "公共智算中心与算力调度云", ["智算云", "算力调度", "算力"]),
        ("L2-01", "千亿参数基础大模型与多模态推理", ["基础大模型", "大模型", "多模态", "推理"]),
        ("L2-04", "具身智能与双足人形机器人", ["具身智能", "人形机器人"]),
        ("L3-01", "自动驾驶Robotaxi与车路云协同", ["自动驾驶", "车路云"]),
        ("L3-02", "医学影像与医疗大模型诊疗", ["医学影像", "医疗大模型", "医疗"]),
    ]

    # Build 100,000-row nationwide CSV stream
    lines = ["credit_code,enterprise_name,district,segment_code,product,invention_patents\n"]
    tag_inputs = []
    reg_list = []
    seg_list = []
    idx_records = []
    for i in range(n_enterprises):
        div6, dname = divs[i % len(divs)]
        seg, prod, terms = products[(i // len(divs)) % len(products)]
        cc = _make_cc(div6, 1000000 + i)
        ename = f"省市人工智能企业{i}科技有限公司" if i % 50 != 0 else f"国家级大模型算力芯片标杆{i}有限公司"
        lines.append(f"{cc},{ename},{dname},{seg},{prod},{i % 80}\n")
        tag_inputs.append((ename, prod))
        reg_list.append(dname)
        seg_list.append(seg)
        idx_records.append({
            "credit_code": cc,
            "enterprise_name": ename,
            "province_code": div6[:2],
            "district": dname,
            "segment_code": seg,
            "product": prod,
            "terms": terms,
            "delta_patents": (i % 12) if i % 10 == 0 else 0,
        })
    csv_text = "".join(lines)

    # M1: Streaming CSV ingestion (chunks of 10,000)
    t_m1 = time.perf_counter()
    chunks = list(stream_ingest_csv(io.StringIO(csv_text), source_name="工信部/省市经信部门", chunk_size=10000))
    m1_sec = time.perf_counter() - t_m1
    m1_valid = sum(len(c.valid_records) for c in chunks)

    # M2: SQLite WAL + FTS5 trigram bulk load + keyset pagination + CJK FTS5 search + SQL agg
    with tempfile.TemporaryDirectory() as td:
        store = SQLiteScaleStore(Path(td) / "prov100k.db")
        t_m2 = time.perf_counter()
        for ch in chunks:
            store.ingest_chunk(ch, source_name="工信部/省市经信部门")
        m2_load_sec = time.perf_counter() - t_m2

        t_ks = time.perf_counter()
        p1 = store.query_enterprises_page(province_code="44", limit=50)
        p2 = store.query_enterprises_page(province_code="44", cursor=p1["next_cursor"], limit=50)
        m2_keyset_ms = (time.perf_counter() - t_ks) * 1000.0 / 2.0

        t_fts = time.perf_counter()
        fts_res = store.query_enterprises_page(q="大模型算力芯片", limit=20)
        m2_fts_ms = (time.perf_counter() - t_fts) * 1000.0

        t_agg = time.perf_counter()
        agg = store.aggregate_region_summary()
        m2_agg_ms = (time.perf_counter() - t_agg) * 1000.0

        # M3: 100k Aho-Corasick tagging + 100k vectorized LQ/HHI + 15k sparse graph + 16-policy Pareto
        tagger = AhoCorasickChainTagger()
        t_tag = time.perf_counter()
        _ = tagger.tag_batch(tag_inputs)
        m3_tag_sec = time.perf_counter() - t_tag

        t_lq = time.perf_counter()
        lq_res = compute_vectorized_lq_hhi(reg_list, seg_list)
        m3_lq_ms = (time.perf_counter() - t_lq) * 1000.0

        rng = np.random.default_rng(2026)
        n_g = 15000
        g_nodes = [f"N{i}" for i in range(n_g)]
        g_edges = [(g_nodes[int(u)], g_nodes[int(v)], 1.0) for u, v in zip(rng.integers(0, n_g, 45000), rng.integers(0, n_g, 45000)) if u != v]
        t_g = time.perf_counter()
        g_res = compute_adaptive_supply_centrality(g_nodes, g_edges, exact_threshold=1500, pivot_k=64)
        m3_graph_ms = (time.perf_counter() - t_g) * 1000.0

        t_par = time.perf_counter()
        par_res = solve_adaptive_policy_pareto(
            [f"P{i}" for i in range(16)],
            lambda bits: (sum((i % 5 + 6) for i, b in enumerate(bits) if b), sum((i % 7 + 12) for i, b in enumerate(bits) if b) + (60 if bits[0] and bits[2] else 0)),
            beam_width=32,
            max_budget=60.0,
        )
        m3_pareto_ms = (time.perf_counter() - t_par) * 1000.0

        # M4: 100k province-partitioned inverted index + 30x hot temporal attention rec
        idx = ProvincialCandidateIndex()
        t_idx = time.perf_counter()
        idx.add_records(idx_records[:500], pool="verified_public")
        idx.add_records(idx_records[500:], pool="pending_lead")
        m4_index_sec = time.perf_counter() - t_idx

        # M5: Gateway over 100k stored enterprises & 100k recommendation index
        gw = ProvincialServiceGateway(store, idx, rate_limit_per_min=5000)
        seed_cc = idx_records[0]["credit_code"]
        rec_lats = []
        search_lats = []
        for _ in range(30):
            ts0 = time.perf_counter()
            st_s, _ = gw.handle_request("GET", "/v1/enterprises", role="researcher", caller_id="bench", params={"province_code": "44", "q": "大模型算力芯片", "limit": 20})
            assert st_s == 200
            search_lats.append((time.perf_counter() - ts0) * 1000.0)

            tr0 = time.perf_counter()
            st_r, r_body = gw.handle_request(
                "POST", "/v1/recommendations/dynamic", role="researcher", caller_id="bench",
                body={"events": [{"credit_code": seed_cc, "action": "star"}], "province_code": "44"},
            )
            assert st_r == 200 and len(r_body["pending_recs"]) > 0
            rec_lats.append((time.perf_counter() - tr0) * 1000.0)

        search_lats.sort()
        rec_lats.sort()
        return {
            "n_enterprises": n_enterprises,
            "m1_ingest_rows_per_sec": round(m1_valid / max(m1_sec, 1e-6), 1),
            "m1_ingest_sec": round(m1_sec, 3),
            "m2_sqlite_fts5_load_sec": round(m2_load_sec, 3),
            "m2_keyset_page_ms": round(m2_keyset_ms, 2),
            "m2_fts5_cjk_search_ms": round(m2_fts_ms, 2),
            "m2_fts5_cjk_hits": fts_res["count"],
            "m2_sql_pushdown_agg_ms": round(m2_agg_ms, 2),
            "m2_provinces_covered": len(agg["by_province"]),
            "m3_aho_corasick_rows_per_sec": round(n_enterprises / max(m3_tag_sec, 1e-6), 1),
            "m3_lq_hhi_100k_ms": round(m3_lq_ms, 2),
            "m3_graph_15k_nodes_ms": round(m3_graph_ms, 2),
            "m3_graph_mode": g_res["algorithm_mode"],
            "m3_pareto_16_policies_ms": round(m3_pareto_ms, 2),
            "m4_index_100k_sec": round(m4_index_sec, 3),
            "m4_m5_rec_100k_p95_ms": round(rec_lats[int(0.95 * len(rec_lats)) - 1], 2),
            "m5_gateway_fts_100k_p95_ms": round(search_lats[int(0.95 * len(search_lats)) - 1], 2),
        }


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    print(json.dumps(run_benchmark(n), ensure_ascii=False, indent=2))
