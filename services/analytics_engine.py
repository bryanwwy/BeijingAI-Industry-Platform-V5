"""
产业智库高性能计量与复杂网络引擎 (V4)
"""

from collections import deque
from typing import Dict, List, Any, Optional, Tuple
import numpy as np
import pandas as pd
import networkx as nx

HIGH_TIERS = {"专精特新“小巨人”企业", "制造业单项冠军企业", "产业链龙头企业"}
NON_SME_TIERS = {"制造业单项冠军企业", "产业链龙头企业"}
TIER_ORDER = [
    "科技型中小企业",
    "创新型中小企业",
    "专精特新中小企业",
    "专精特新“小巨人”企业",
    "制造业单项冠军企业",
    "产业链龙头企业",
]


def filter_master_scope(
    tables: Dict[str, pd.DataFrame],
    pure_sme_only: bool = False,
    districts: Optional[List[str]] = None,
    layers: Optional[List[str]] = None,
) -> pd.DataFrame:
    df = tables["master_view"]
    mask = pd.Series(True, index=df.index)
    if pure_sme_only:
        mask &= df["is_sme"] == "是"
    if districts:
        mask &= df["district"].isin(districts)
    if layers:
        mask &= df["chain_layer"].isin(layers)
    return df[mask].reset_index(drop=True)


def scope_tables(tables, pure_sme_only=False, districts=None, layers=None):
    """Single cohort. Edges require both endpoints. Audit history remains global."""
    result = tables.copy()
    master = result["master_view"] = filter_master_scope(tables, pure_sme_only, districts, layers)
    ids = set(master.credit_code)
    for key in ("dim_enterprise", "fact_enterprise_metrics", "fact_qualification", "rel_enterprise_chain"):
        result[key] = tables[key][tables[key].credit_code.isin(ids)]
    edges = tables["rel_supply_chain"]
    result["rel_supply_chain"] = edges[
        edges.upstream_credit_code.isin(ids) & edges.downstream_credit_code.isin(ids)
    ]
    if layers:
        tax = tables["dim_chain_taxonomy"]
        result["dim_chain_taxonomy"] = tax[tax.chain_layer.isin(layers)]
    return result


def compute_global_kpis_v4(
    tables: Dict[str, pd.DataFrame],
    pure_sme_only: bool = False,
    districts: Optional[List[str]] = None,
    layers: Optional[List[str]] = None,
) -> Dict[str, Any]:
    master = filter_master_scope(tables, pure_sme_only=pure_sme_only, districts=districts, layers=layers)
    valid_ccs = set(master["credit_code"])
    df_qual = tables["fact_qualification"]
    df_qual_sub = df_qual[df_qual["credit_code"].isin(valid_ccs)]
    df_sup = tables["rel_supply_chain"]
    df_sup_sub = df_sup[
        df_sup["upstream_credit_code"].isin(valid_ccs) & df_sup["downstream_credit_code"].isin(valid_ccs)
    ]

    n_ent = len(master)
    lg_champ = int(master["highest_tier"].isin({"专精特新“小巨人”企业", "制造业单项冠军企业"}).sum())
    high_cnt = int(master["highest_tier"].isin(HIGH_TIERS).sum())
    pats = master["invention_patents"]

    return {
        "scope_name": "纯优质中小企业口径" if pure_sme_only else "全产业链生态主体口径",
        "total_enterprises": int(n_ent),
        "total_districts": int(master["district"].nunique()),
        "total_qualifications": int(len(df_qual_sub)),
        "little_giant_and_champions": lg_champ,
        "high_tier_total": high_cnt,
        "high_tier_ratio_pct": round(high_cnt / max(n_ent, 1) * 100.0, 1),
        "total_invention_patents": int(pats.sum()),
        "mean_patents": round(float(pats.mean()) if pats.count() else 0.0, 1),
        "median_patents": round(float(pats.median()) if pats.count() else 0.0, 1),
        "total_supply_edges": int(len(df_sup_sub)),
        "avg_rd_ratio_pct": round(
            (
                float(master["rd_personnel_ratio_pct"].mean())
                if master["rd_personnel_ratio_pct"].count()
                else 0.0
            ),
            1,
        ),
        "haidian_ratio_pct": round(float((master["district"] == "海淀区").sum()) / max(n_ent, 1) * 100.0, 1),
    }


def _spatial_band(squares, n):
    # Compare unrounded rational shares, including equality at each cutoff.
    scaled = 100 * squares
    return "高度集中" if scaled >= 52*n*n else "中度集中" if scaled >= 30*n*n else "相对分散"


def _single_removal(column):
    cells = [int(x) for x in column if x]
    n = sum(cells)
    if n < 2 or len(column) < 2:
        return "不足以比较", None, None, "样本不足"
    squares = sum(x*x for x in cells)
    pattern = _spatial_band(squares, n)
    if n == 2:
        return pattern, None, None, "样本不足"
    # Fixed district scope. Removing a member from a cell c subtracts 2c-1.
    low = squares - 2*max(cells) + 1
    high = squares - 2*min(cells) + 1
    stable = _spatial_band(low, n-1) == pattern == _spatial_band(high, n-1)
    return pattern, low/(n-1)**2, high/(n-1)**2, "档位不变" if stable else "可能变档"


def compute_spatial_lq_hhi_v4(
    tables: Dict[str, pd.DataFrame],
    pure_sme_only: bool = False,
    districts: Optional[List[str]] = None,
    layers: Optional[List[str]] = None,
) -> Dict[str, Any]:
    master = filter_master_scope(tables, pure_sme_only=pure_sme_only, districts=districts, layers=layers)
    df_tax = tables["dim_chain_taxonomy"]
    if layers:
        df_tax = df_tax[df_tax.chain_layer.isin(layers)]
    seg_order = list(df_tax["segment_name"])
    dist_order = list(master["district"].value_counts().index)

    # Fixed axes avoid materializing a pivot for each scope change.
    # Match crosstab's exclusion of null or out-of-scope pairs.
    row_idx = {d: i for i, d in enumerate(dist_order)}
    col_idx = {name: j for j, name in enumerate(seg_order)}
    counts = np.zeros((len(dist_order), len(seg_order)), dtype=np.int64)
    for d, name in zip(master["district"], master["segment_name"]):
        if d in row_idx and name in col_idx:
            counts[row_idx[d], col_idx[name]] += 1
    ct = pd.DataFrame(counts, index=pd.Index(dist_order, name="district"),
                      columns=pd.Index(seg_order, name="segment_name"))
    mat = ct.to_numpy(dtype=float)
    total = float(mat.sum())
    if total <= 0:
        return {"count_matrix": ct, "lq_matrix": ct.astype(float), "hhi_table": pd.DataFrame(), "poles": []}

    row_s = mat.sum(axis=1, keepdims=True)
    col_s = mat.sum(axis=0, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        lq_mat = np.where((row_s > 0) & (col_s > 0), (mat / row_s) / (col_s / total), 0.0)
    # No reference share means undefined LQ. Local zero alone is a valid zero.
    lq_mat[:, col_s.ravel() == 0] = np.nan
    lq_df = pd.DataFrame(np.round(lq_mat, 2), index=dist_order, columns=seg_order)

    col_vec = col_s.ravel()
    with np.errstate(divide="ignore", invalid="ignore"):
        shares = np.where(col_vec > 0, mat / col_vec, 0.0)
    hhi_vals = (shares**2).sum(axis=0)

    hhi_rows = []
    for j, (_, seg) in enumerate(df_tax.iterrows()):
        sname = seg["segment_name"]
        hv = float(hhi_vals[j])
        top_idx = int(np.argmax(mat[:, j])) if col_vec[j] > 0 else 0
        top_d = "、".join(sorted(
            dist_order[i] for i in np.flatnonzero(mat[:, j] == mat[top_idx, j])
        )) if col_vec[j] > 0 else "-"
        top_sh = round(float(shares[top_idx, j] * 100.0), 1) if (dist_order and col_vec[j] > 0) else 0.0
        pat_lbl, low, high, influence = _single_removal(counts[:, j])
        hhi_rows.append(
            {
                "segment_code": seg["segment_code"],
                "segment_name": sname,
                "main_count": int(col_vec[j]),
                "spatial_hhi": round(hv, 3),
                "leading_district": top_d,
                "leading_share_pct": top_sh,
                "spatial_pattern": pat_lbl,
                "loo_low": low,
                "loo_high": high,
                "influence": influence,
            }
        )

    poles = []
    rounded = lq_df.to_numpy()
    for i, j in zip(*np.nonzero((mat >= 2) & (lq_mat >= 1.25))):
        poles.append({"district": dist_order[i], "segment_name": seg_order[j],
                      "count": int(mat[i, j]), "lq": float(rounded[i, j])})
    poles.sort(key=lambda x: (x["lq"], x["count"]), reverse=True)
    return {"count_matrix": ct, "lq_matrix": lq_df, "hhi_table": pd.DataFrame(hhi_rows), "poles": poles}


from functools import lru_cache
import math


def _draw_weights(weights, concentration, seed, trials):
    # Cache immutable bytes only. Each caller owns the shape and dtype of its view.
    sample = _sample_bank if trials <= 1000 else _sample_bank.__wrapped__
    data = sample(tuple(weights), concentration, seed, trials)
    return np.frombuffer(data, dtype=np.float64).reshape(trials, len(weights))


@lru_cache(maxsize=24)
def _sample_bank(weights, concentration, seed, trials):
    """Same recurrence and gamma sampler as the self-contained JS build."""

    def uniform():
        nonlocal seed
        seed = (seed * 1664525 + 1013904223) % 4294967296
        return (seed + 0.5) / 4294967296

    def gamma(shape):
        if shape < 1:
            return gamma(shape + 1) * uniform() ** (1 / shape)
        d = shape - 1 / 3
        c = 1 / math.sqrt(9 * d)
        while True:
            x = math.sqrt(-2 * math.log(max(1e-9, uniform()))) * math.cos(2 * math.pi * uniform())
            v = 1 + c * x
            if v <= 0:
                continue
            v = v * v * v
            u = uniform()
            if u < 1 - 0.0331 * x * x * x * x or math.log(u) < 0.5 * x * x + d * (1 - v + math.log(v)):
                return d * v

    out = np.array([[gamma(max(0.4, w * concentration)) if w > 0 else 0.0 for w in weights] for _ in range(trials)])
    return (out / out.sum(axis=1, keepdims=True)).tobytes()


def comparison_labels(names):
    """Keep short labels except when two choices have the same visible identifier."""
    from collections import Counter
    short = {cc: f"{name} · {cc[-4:]}" for cc, name in names.items()}
    counts = Counter(short.values())
    return {cc: label if counts[label] == 1 else f"{names[cc]} · {cc}" for cc, label in short.items()}


def comparison_codes(frame, preset, chosen=None):
    """Use explicit in-scope identities, resolving preset names only when unique."""
    if chosen is not None:
        valid = set(frame.credit_code)
        return [cc for cc in dict.fromkeys(chosen) if cc in valid][:4]
    unique = frame.loc[~frame.short_name.duplicated(keep=False)]
    by_name = dict(zip(unique.short_name, unique.credit_code))
    return list(dict.fromkeys(by_name[n] for n in preset if n in by_name))[:4]


def missing_radar_axes(r):
    fields = {
        "专利与标准": ("invention_patents", "standards_count"),
        "软著与注册商标": ("software_copyrights", "trademarks_count"),
        "研发人才密度": ("rd_personnel_ratio_pct",),
        "政采市场活跃": ("gov_bid_count",),
        "科技奖项背书": ("tech_awards_count",),
    }
    return [axis for axis, keys in fields.items() if any(pd.isna(r[k]) for k in keys)]


def radar_scores(r):
    """Six heuristic axes for sample comparison. Missing observations are scored at the lower bound."""

    def value(k):
        return float(r[k]) if pd.notna(r[k]) else 0.0

    tier = dict(zip(TIER_ORDER, [54, 62, 75, 88, 94, 96]))
    return [tier[r["highest_tier"]]] + [
        min(cap, math.floor(v + 0.5))
        for cap, v in [
            (98, 24 + math.log1p(value("invention_patents")) * 10 + value("standards_count") * 1.5),
            (96, 22 + math.log1p(value("software_copyrights") + value("trademarks_count")) * 9.5),
            (98, value("rd_personnel_ratio_pct") * 1.12),
            (96, 24 + math.log1p(value("gov_bid_count")) * 13.5),
            (96, 35 + value("tech_awards_count") * 7),
        ]
    ]


def evaluate_weak_links_blas_mc_v4(
    tables: Dict[str, pd.DataFrame],
    pure_sme_only: bool = False,
    custom_weights: Optional[Dict[str, float]] = None,
    mc_trials: int = 1000,
    concentration: float = 20.0,
    seed: int = 2026,
    districts=None,
    layers=None,
) -> Tuple[pd.DataFrame, Dict[str, float]]:
    if any(isinstance(x, bool) or not isinstance(x, (int, np.integer)) for x in (mc_trials, seed)):
        raise ValueError("模拟次数和随机种子必须为整数")
    if isinstance(concentration, bool) or not isinstance(concentration, (int, float, np.integer, np.floating)):
        raise ValueError("集中参数必须为正数")
    mc_trials, seed, concentration = int(mc_trials), int(seed), float(concentration)
    if mc_trials < 1 or not np.isfinite(concentration) or concentration <= 0:
        raise ValueError("模拟参数无效")
    master = filter_master_scope(tables, pure_sme_only, districts, layers)
    df_tax = tables["dim_chain_taxonomy"]
    df_map = tables["rel_enterprise_chain"]
    df_sup = tables["rel_supply_chain"]

    valid_ccs = set(master["credit_code"])
    coupled_ccs = set()
    for u, v in zip(df_sup["upstream_credit_code"], df_sup["downstream_credit_code"]):
        if u in valid_ccs and v in valid_ccs:
            coupled_ccs.add(u)
            coupled_ccs.add(v)

    cross_counts = (
        df_map[(df_map["role_type"] != "主环节") & (df_map["credit_code"].isin(valid_ccs))]["segment_code"]
        .value_counts()
        .to_dict()
    )

    # Split once per request. Use the original row order for means and examples.
    groups = master.groupby("segment_code", sort=False).indices
    fields = ["invention_patents", "standards_count", "tech_awards_count",
              "gov_bid_count", "rd_personnel_ratio_pct"]
    values = master[fields].to_numpy(dtype=float, na_value=np.nan).T
    values = np.where(np.isnan(values), 0.0, values)
    high = master["highest_tier"].isin(HIGH_TIERS).to_numpy()
    linked = master["credit_code"].isin(coupled_ccs).to_numpy()
    names = master["short_name"].to_numpy()
    rows = []
    for seg in df_tax.to_dict("records"):
        sc = seg["segment_code"]
        if sc not in groups or (layers and seg["chain_layer"] not in layers):
            continue
        ids = groups[sc]
        nm = len(ids)
        nc = int(cross_counts.get(sc, 0))
        nh = int(high[ids].sum())
        med_p = float(np.median(values[0, ids]))
        mean_p, mean_std, mean_awd, mean_bid, mean_rd = (
            float(column[ids].mean()) for column in values
        )
        hr = nh / nm
        lcr = int(linked[ids].sum()) / nm
        rep = "、".join(names[ids[:4]])

        raw_S = nm + 0.30 * nc
        raw_H = 0.55 * nh + 0.45 * (hr * 6.0)
        raw_I = 0.40 * np.log1p(med_p) + 0.30 * np.log1p(mean_p) + 0.30 * np.log1p(mean_std * 1.5 + mean_awd)
        raw_C = 0.55 * np.log1p(mean_bid) + 0.45 * (mean_rd / 25.0)
        raw_T = lcr

        rows.append(
            {
                "segment_code": sc,
                "chain_layer": seg["chain_layer"],
                "segment_name": seg["segment_name"],
                "main_count": nm,
                "cross_count": nc,
                "high_tier_count": nh,
                "median_patents": round(med_p, 1),
                "avg_patents": round(mean_p, 1),
                "local_coupling_pct": round(lcr * 100.0, 1),
                "rep_enterprises": rep,
                "_S": raw_S,
                "_H": raw_H,
                "_I": raw_I,
                "_C": raw_C,
                "_T": raw_T,
            }
        )

    if not rows:
        return pd.DataFrame(), {}
    df = pd.DataFrame(rows)
    raw_cols = ["_S", "_H", "_I", "_C", "_T"]
    norm_cols = ["S_scale", "H_high_tier", "I_innovation", "C_capital", "T_topology"]
    raw_mat = df[raw_cols].to_numpy(dtype=float)
    mins = raw_mat.min(axis=0, keepdims=True)
    maxs = raw_mat.max(axis=0, keepdims=True)
    spans = np.where((maxs - mins) < 1e-9, 1.0, maxs - mins)
    X = np.where((maxs - mins) < 1e-9, 0.5, (raw_mat - mins) / spans)

    for idx_c, nc_name in enumerate(norm_cols):
        df[nc_name] = np.round(X[:, idx_c], 3)
    df = df.drop(columns=raw_cols)

    P = (X + 1e-6) / (X + 1e-6).sum(axis=0, keepdims=True)
    ent = -(P * np.log(P)).sum(axis=0) / np.log(max(len(X), 2))
    w_obj = np.maximum(1.0 - ent, 1e-4)
    w_obj = w_obj / w_obj.sum()

    if custom_weights is not None:
        if not custom_weights or set(custom_weights).difference(norm_cols):
            raise ValueError("请提供已定义的权重名称")
        if any(not isinstance(v, (float, int, np.number)) or not np.isfinite(v) or v < 0 for v in custom_weights.values()):
            raise ValueError("权重必须非负且有限")
        w_vec = np.array([float(custom_weights.get(c, 0.2)) for c in norm_cols])
        if not w_vec.any():
            raise ValueError("权重不能全部为零")
        w_vec /= w_vec.max()
        w_vec = w_vec / w_vec.sum()
    else:
        w_vec = w_obj

    point_vuln = (1.0 - (X @ w_vec)) * 100.0

    w_samples = _draw_weights(tuple(map(float, w_vec)), concentration, seed, mc_trials)
    mc_vuln = (1.0 - (X @ w_samples.T)) * 100.0

    ci_lo = np.percentile(mc_vuln, 5, axis=1)
    ci_hi = np.percentile(mc_vuln, 95, axis=1)
    kth_thresh = np.partition(mc_vuln, -min(3, len(df)), axis=0)[-min(3, len(df)), :]
    top3_prob = (mc_vuln >= kth_thresh - 1e-9).mean(axis=1) * 100.0

    df["health_score"] = np.round(100.0 - point_vuln, 1)
    df["vulnerability_score"] = np.round(point_vuln, 1)
    df["ci90_low"] = np.round(ci_lo, 1)
    df["ci90_high"] = np.round(ci_hi, 1)
    df["mc_top3_prob_pct"] = np.round(top3_prob, 1)
    df = df.sort_values(["vulnerability_score", "segment_code"], ascending=[False, True]).reset_index(drop=True)
    df["vuln_rank"] = df["vulnerability_score"].rank(method="min", ascending=False).astype(int)

    tags, actions = [], []
    for _, r in df.iterrows():
        if len(df) <= 3 or r["main_count"] < 3:
            tags.append("样本不足")
            actions.append("补采样本后再判断")
        elif r["mc_top3_prob_pct"] >= 65.0:
            tags.append("优先核查(权重稳健Top3)")
            actions.append("补核主环节企业及配套关系，排查样本覆盖偏差")
        elif r["vuln_rank"] <= 4 or r["mc_top3_prob_pct"] >= 25.0:
            tags.append("结构敏感潜在薄弱")
            actions.append("依托算力券/语料券与市级产业基金接力扶持，推动高成长科小与创新型梯队加速跃迁")
        elif r["health_score"] >= 62.0:
            tags.append("样本内相对领先")
            actions.append("发挥链主与单项冠军生态辐射力，牵头组建跨区创新联合体与国家标准研制工作组")
        else:
            tags.append("稳健成长协同环节")
            actions.append("强化首版次/首台(套)政采场景开放，补齐腰部专精特新研发机构与标准短板")
    df["diagnosis_tag"] = tags
    df["policy_suggestion"] = actions

    w_out = {norm_cols[i]: round(float(w_vec[i]), 3) for i in range(5)}
    return df, w_out


def reverse_pagerank(graph, alpha=0.85, tol=1e-6):
    """Weighted random walk over reversed edges. No dense n x n matrix."""
    nodes = list(graph)
    n = len(nodes)
    if not graph.number_of_edges():
        return dict.fromkeys(nodes, 0.0)
    idx = {k: i for i, k in enumerate(nodes)}
    src, dst, weight = zip(*((idx[v], idx[u], a["weight"]) for u, v, a in graph.edges(data=True)))
    src, dst = np.array(src), np.array(dst)
    totals = np.bincount(src, weights=weight, minlength=n)
    prob = np.asarray(weight) / totals[src]
    p = np.full(n, 1 / n)
    sinks = totals == 0
    for _ in range(100):
        q = (
            alpha * np.bincount(dst, weights=prob * p[src], minlength=n)
            + (1 - alpha + alpha * p[sinks].sum()) / n
        )
        if np.abs(q - p).sum() < n * tol:
            return dict(zip(nodes, q.tolist()))
        p = q
    raise ValueError("PageRank 未收敛")


def analyze_network_structural_holes_v4(
    tables: Dict[str, pd.DataFrame],
    disrupted_codes: Optional[List[str]] = None,
    ego_center_code: Optional[str] = None,
) -> Dict[str, Any]:
    master = tables["master_view"]
    df_sup = tables["rel_supply_chain"]

    G = nx.DiGraph()
    UG = nx.Graph()
    adj: Dict[str, List[str]] = {}
    rev_adj: Dict[str, List[str]] = {}
    meta: Dict[str, Dict[str, Any]] = {}

    for d in master.to_dict("records"):
        cc = d["credit_code"]
        meta[cc] = d
        adj[cc], rev_adj[cc] = [], []
        G.add_node(cc, **d)
        UG.add_node(cc)

    for e in df_sup.to_dict("records"):
        u, v = e["upstream_credit_code"], e["downstream_credit_code"]
        value = e["dependency_weight"]
        if pd.isna(value) or not 0 < float(value) <= 1:
            raise ValueError("供应关系依赖权重须在 (0, 1] 内")
        w = float(value)
        if u in meta and v in meta and u != v:
            adj[u].append(v)
            rev_adj[v].append(u)
            G.add_edge(u, v, weight=w, relation_type=e["relation_type"], evidence=e["evidence_source"])
            if UG.has_edge(u, v):
                UG[u][v]["weight"] += w
            else:
                UG.add_edge(u, v, weight=w)

    bc = nx.betweenness_centrality(G, normalized=True)
    pr = reverse_pagerank(G)
    burt_c: Dict[str, Optional[float]] = {}
    for u in UG.nodes():
        nbrs = list(UG.neighbors(u))
        if not nbrs:
            burt_c[u] = None
            continue
        tot_w = sum(UG[u][v]["weight"] for v in nbrs)
        p_u = {v: UG[u][v]["weight"] / tot_w for v in nbrs}
        c_sum = 0.0
        for v in nbrs:
            indirect = 0.0
            for q in nbrs:
                if q != v and UG.has_edge(q, v):
                    q_tot = sum(UG[q][k]["weight"] for k in UG.neighbors(q))
                    indirect += p_u[q] * (UG[q][v]["weight"] / q_tot)
            c_sum += (p_u[v] + indirect) ** 2
        burt_c[u] = round(c_sum, 4)

    max_bc = max(bc.values(), default=1.0) or 1.0
    max_pr = max(pr.values(), default=1.0) or 1.0

    c_rows = []
    for cc, m in meta.items():
        deg = len(adj[cc]) + len(rev_adj[cc])
        bv = burt_c[cc]
        broker = round((1.0 - min(bv, 1.0)) * 100.0, 1) if (bv is not None and deg >= 2) else 0.0
        comp = round(
            (0.45 * (bc[cc] / max_bc) + 0.35 * (pr[cc] / max_pr) + 0.20 * (broker / 100.0)) * 100.0, 1
        )
        role_lbl = (
            "链主龙头企业"
            if m["highest_tier"] in NON_SME_TIERS
            else ("核心配套小巨人" if "小巨人" in m["highest_tier"] else "优质配套中小企业")
        )
        c_rows.append(
            {
                "credit_code": cc,
                "short_name": m["short_name"],
                "district": m["district"],
                "highest_tier": m["highest_tier"],
                "chain_role": role_lbl,
                "segment_code": m["segment_code"],
                "segment_name": m["segment_name"],
                "out_degree": len(adj[cc]),
                "in_degree": len(rev_adj[cc]),
                "betweenness": round(bc[cc], 4),
                "upstream_pagerank": round(pr[cc], 4),
                "burt_constraint": bv,
                "structural_hole_score": broker,
                "chokepoint_score": comp,
            }
        )
    df_cent = (
        pd.DataFrame(c_rows)
        .sort_values(["chokepoint_score", "out_degree"], ascending=False)
        .reset_index(drop=True)
        if c_rows
        else pd.DataFrame(columns=["credit_code", "chokepoint_score"])
    )

    disrupted_set = {c for c in (disrupted_codes or []) if c in adj}
    direct_set, cascade_set = set(), set()
    paths = {cc: [cc] for cc in disrupted_set}
    q = deque(sorted(disrupted_set))
    depth = dict.fromkeys(disrupted_set, 0)
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if v in depth:
                continue
            paths[v] = paths[u] + [v]
            depth[v] = depth[u] + 1
            (direct_set if depth[v] == 1 else cascade_set).add(v)
            q.append(v)
    all_hit = direct_set | cascade_set
    impact = pd.DataFrame(
        [(k, meta[k]["short_name"], depth[k],
          " → ".join(meta[cc]["short_name"] for cc in paths[k]), " → ".join(paths[k]))
         for k in sorted(all_hit, key=lambda k: (depth[k], k))],
        columns=["credit_code", "short_name", "steps", "path_names", "path_codes"],
    )

    ego_set = set()
    if ego_center_code and ego_center_code in adj:
        ego_set.add(ego_center_code)
        for u in rev_adj[ego_center_code]:
            ego_set.add(u)
            ego_set.update(rev_adj[u])
        for v in adj[ego_center_code]:
            ego_set.add(v)
            ego_set.update(adj[v])

    tier_pts = {
        "产业链龙头企业": 34,
        "制造业单项冠军企业": 32,
        "专精特新“小巨人”企业": 30,
        "专精特新中小企业": 22,
        "创新型中小企业": 15,
        "科技型中小企业": 12,
    }
    backups = []
    for sc in sorted({meta[c]["segment_code"] for c in disrupted_set}):
        cands = []
        for cc, m in meta.items():
            if m["segment_code"] == sc and cc not in disrupted_set and cc not in all_hit:
                m_score = min(
                    99.5,
                    round(
                        40.0
                        + tier_pts.get(m["highest_tier"], 10)
                        + min(
                            20.0,
                            np.log1p(float(m["invention_patents"]) if pd.notna(m["invention_patents"]) else 0)
                            * 3.1,
                        )
                        + min(5.5, len(adj[cc]) * 1.1),
                        1,
                    ),
                )
                cands.append(
                    {
                        "target_segment": f"{sc} {m['segment_name']}",
                        "backup_short_name": m["short_name"],
                        "credit_code": cc,
                        "district": m["district"],
                        "highest_tier": m["highest_tier"],
                        "invention_patents": (
                            int(m["invention_patents"]) if pd.notna(m["invention_patents"]) else None
                        ),
                        "match_score": m_score,
                        "core_product": m["core_product"],
                    }
                )
        cands.sort(key=lambda x: (-x["match_score"], x["credit_code"]))
        backups.extend(cands[:3])

    return {
        "graph": G,
        "centrality_table": df_cent,
        "disrupted_codes": disrupted_set,
        "impact_table": impact,
        "direct_codes": direct_set,
        "cascade_codes": cascade_set,
        "disrupted_count": len(disrupted_set),
        "direct_impacted_count": len(direct_set),
        "cascade_impacted_count": len(cascade_set),
        "total_impacted_count": len(all_hit),
        "impacted_ratio_pct": round(len(all_hit) / max(len(meta), 1) * 100.0, 1),
        "ego_nodes": ego_set,
        "backup_recommendations": pd.DataFrame(backups),
    }


def evaluate_policy_pareto_frontier_v4(
    tables: Dict[str, pd.DataFrame],
    min_patents: int = 2,
    min_rd_pct: float = 30.0,
    pol_rd_center: bool = True,
    pol_std_channel: bool = True,
    pol_unicorn_fasttrack: bool = False,
    pol_ip_precheck: bool = False,
    pure_sme_only=False,
    districts=None,
    layers=None,
) -> Dict[str, Any]:
    master = filter_master_scope(tables, pure_sme_only, districts, layers)
    cands = master[~master["highest_tier"].isin(HIGH_TIERS)].copy().reset_index(drop=True)
    n = len(cands)
    # Keep observability separate from the arithmetic placeholder.
    known_pat = cands.invention_patents.notna().to_numpy()
    known_rd = cands.rd_personnel_ratio_pct.notna().to_numpy()
    known_std = cands.standards_count.notna().to_numpy()
    known_center = cands.has_municipal_rd_center.isin(["是", "否"]).to_numpy()
    years = cands["founded_year"].fillna(0).to_numpy(dtype=int)
    ages = np.where(years > 0, 2026 - years, -1)
    pats = cands["invention_patents"].fillna(0).to_numpy(dtype=int)
    stds = cands["standards_count"].fillna(0).to_numpy(dtype=int)
    has_rd = (cands["has_municipal_rd_center"] == "是").to_numpy()
    rd_pct = cands["rd_personnel_ratio_pct"].fillna(0).to_numpy(dtype=float)
    tiers = cands["highest_tier"].to_numpy()
    is_spec = tiers == "专精特新中小企业"
    is_innov = tiers == "创新型中小企业"

    switches = (pol_rd_center, pol_std_channel, pol_unicorn_fasttrack, pol_ip_precheck)
    selected_bits = sum(1 << i for i, enabled in enumerate(switches) if enabled)
    # Rows are portfolios, columns are candidates. Reuse the same decisions for all outputs.
    grid = np.arange(16)[:, None]
    a, b, c, d = ((grid & bit) != 0 for bit in (1, 2, 4, 8))
    masks = (
        known_pat & known_rd & (ages >= 3 - c) & (pats + d >= min_patents)
        & (has_rd | (a & (pats >= 25)))
        & ((stds >= 1) | (b & (pats >= 20) & (rd_pct >= 50.0)))
        & (rd_pct >= min_rd_pct)
        & (is_spec | (c & is_innov & (pats >= 35)))
    )
    base_mask, sim_mask = masks[0], masks[selected_bits]
    base_cnt = int(base_mask.sum())
    sim_cnt = int(sim_mask.sum())

    lever_names = ["A:联合研发中心", "B:团标行标通道", "C:年限与梯度放宽", "D:专利快速预审"]
    combo_rows = []
    single_gains = {}
    for bits in range(16):
        fa, fb, fc, fd = bool(bits & 1), bool(bits & 2), bool(bits & 4), bool(bits & 8)
        k_cnt = int(fa) + int(fb) + int(fc) + int(fd)
        cnt = int(masks[bits].sum())
        gain = cnt - base_cnt
        active_lbls = [lever_names[i] for i, flg in enumerate([fa, fb, fc, fd]) if flg]
        combo_name = "基准无额外政策" if k_cnt == 0 else " + ".join(active_lbls)
        if k_cnt == 1:
            single_gains[bits] = gain
        combo_rows.append(
            {
                "bits": bits,
                "lever_count": k_cnt,
                "portfolio_name": combo_name,
                "qualified_seeds": cnt,
                "net_unlocked": gain,
                "synergy_extra": 0,
            }
        )

    for r in combo_rows:
        b = r["bits"]
        if r["lever_count"] >= 2:
            ind_s = sum(single_gains[1 << i] for i in range(4) if (b & (1 << i)))
            r["synergy_extra"] = r["net_unlocked"] - ind_s

    df_combos = pd.DataFrame(combo_rows)
    df_combos["selected"] = df_combos.bits.eq(selected_bits)
    max_per_k = df_combos.groupby("lever_count")["qualified_seeds"].transform("max")
    prior = df_combos.groupby("lever_count").qualified_seeds.max().cummax().shift(fill_value=-1)
    df_combos["is_pareto_optimal"] = (df_combos.qualified_seeds == max_per_k) & (
        df_combos.qualified_seeds > df_combos.lever_count.map(prior)
    )
    df_combos = df_combos.sort_values(
        ["lever_count", "qualified_seeds"], ascending=[True, False]
    ).reset_index(drop=True)

    # Retain all active levers. Break ties in bit order for parity with the offline page.
    options = sorted((b for b in range(16) if b & selected_bits == selected_bits),
                     key=lambda b: (b.bit_count(), b))
    codes, names, areas, segments = (cands[k].tolist() for k in
                                     ("credit_code", "short_name", "district", "segment_name"))
    diag_rows = []
    for i in range(n):
        gaps = []
        if ages[i] < (2 if pol_unicorn_fasttrack else 3):
            gaps.append("成立年份待核" if ages[i] < 0 else f"成立{ages[i]}年（年限不足）")
        if not known_pat[i]:
            gaps.append("专利待核")
        elif (pats[i] + (1 if pol_ip_precheck else 0)) < min_patents:
            gaps.append(f"专利不足({pats[i]}项)")
        if not (has_rd[i] or (pol_rd_center and pats[i] >= 25)):
            gaps.append("缺市级研发机构" if known_center[i] else "研发机构待核")
        if not ((stds[i] >= 1) or (pol_std_channel and pats[i] >= 20 and rd_pct[i] >= 50.0)):
            gaps.append("未参与国标/行标" if known_std[i] else "标准待核")
        if not known_rd[i]:
            gaps.append("研发占比待核")
        elif rd_pct[i] < min_rd_pct:
            gaps.append(f"研发占比({rd_pct[i]:.1f}%<{min_rd_pct:g}%)")
        if not (is_spec[i] or (pol_unicorn_fasttrack and is_innov[i] and pats[i] >= 35)):
            gaps.append(f"需先升省级专精特新(现{tiers[i][:4]})")

        best = next((b for b in options if masks[b, i]), None)
        if best is None:
            extra = "待核" if any("待核" in g for g in gaps) else "现有措施不足"
        else:
            extra = "+".join(k for j, k in enumerate("ABCD") if (best ^ selected_bits) & (1 << j)) or "已达标"
        met_cnt = 6 - len(gaps)
        r_score = min(100.0, round(met_cnt * 14.5 + min(13.0, np.log1p(pats[i]) * 2.5), 1))
        diag_rows.append(
            {
                "credit_code": codes[i],
                "short_name": names[i],
                "minimum_addition": extra,
                "district": areas[i],
                "highest_tier": tiers[i],
                "segment_name": segments[i],
                "age_years": int(ages[i]) if ages[i] >= 0 else None,
                "invention_patents": int(pats[i]) if known_pat[i] else None,
                "standards_count": int(stds[i]) if known_std[i] else None,
                "has_municipal_rd_center": ("是" if has_rd[i] else "否") if known_center[i] else "待核",
                "rd_personnel_ratio_pct": float(rd_pct[i]) if known_rd[i] else None,
                "readiness_score": r_score,
                "is_base_seed": bool(base_mask[i]),
                "is_sim_seed": bool(sim_mask[i]),
                "newly_unlocked": bool((not base_mask[i]) and sim_mask[i]),
                "gap_diagnosis": "硬门槛全达标（头号冲刺种子）" if not gaps else "；".join(gaps),
            }
        )

    df_diag = (
        pd.DataFrame(diag_rows)
        .sort_values(
            ["is_sim_seed", "newly_unlocked", "readiness_score", "invention_patents"],
            ascending=[False, False, False, False],
        )
        .reset_index(drop=True)
        if diag_rows
        else pd.DataFrame(columns=["credit_code", "minimum_addition", "is_sim_seed", "newly_unlocked"])
    )

    bottlenecks = {
        "缺自建市级以上研发机构": int((known_center & ~has_rd).sum()),
        "非省级专精特新(处于科小/创新型阶段)": int((~is_spec).sum()),
        "尚未参与国家/行业标准制定": int((known_std & (stds < 1)).sum()),
        "成立年限未满3年": int(((ages>=0) & (ages < 3)).sum()),
        f"研发人员占比低于{min_rd_pct:g}%": int((known_rd & (rd_pct < min_rd_pct)).sum()),
        "存在待核要素": int((~known_pat | ~known_rd | ~known_std | ~known_center | (ages < 0)).sum()),
    }

    return {
        "total_candidates": n,
        "baseline_seeds": base_cnt,
        "simulated_seeds": sim_cnt,
        "delta_unlocked": sim_cnt - base_cnt,
        "selected_synergy": combo_rows[selected_bits]["synergy_extra"],
        "selected_bits": selected_bits,
        "max_synergy_bonus": int(df_combos["synergy_extra"].max()),
        "pareto_table": df_combos,
        "diagnosis_table": df_diag,
        "bottleneck_counts": bottlenecks,
    }


def changes(before, after):
    """Align by identity. Equal missing values stay silent, zero is observed."""
    labels = {"short_name":"简称", "highest_tier":"类型", "segment_code":"主环节",
              "invention_patents":"专利", "rd_personnel_ratio_pct":"研发占比",
              "custom_tags":"标签", "district":"区域", "core_product":"主产品",
              "review_status":"复核状态"}
    cols = [k for k in labels if k in before and k in after]
    a,b = (v.set_index("credit_code", verify_integrity=True)[cols] for v in (before,after))
    rows = [(k,"移出样本",a.at[k,"short_name"],"") for k in a.index.difference(b.index)]
    rows += [(k,"进入样本","",b.at[k,"short_name"]) for k in b.index.difference(a.index)]
    common = a.index.intersection(b.index)
    left,right = a.loc[common],b.loc[common]
    equal = left.eq(right).fillna(False) | (left.isna() & right.isna())
    for i,j in zip(*np.where(~equal.to_numpy(dtype=bool))):
        rows.append((common[i],labels[cols[j]],str(left.iat[i,j]),str(right.iat[i,j])))
    return pd.DataFrame(rows,columns=["信用代码","变化项","基准","当前"])
