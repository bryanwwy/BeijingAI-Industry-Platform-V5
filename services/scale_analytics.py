"""Province & municipality-scale high-performance analytics engine.

Scales tagging, spatial agglomeration (LQ/HHI), supply-chain centrality,
and multi-policy Pareto optimization from hundreds to 100,000+ enterprises
while remaining 100% deterministic, white-box, and exact on small/medium cohorts.
"""
from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from services.llm_tagger import SEGMENT_KEYWORDS


class AhoCorasickChainTagger:
    """O(|text| + |matches|) deterministic multi-pattern automaton for chain tagging."""

    def __init__(self, taxonomy: Optional[Dict[str, Dict[str, Any]]] = None) -> None:
        self.taxonomy = taxonomy or SEGMENT_KEYWORDS
        self._goto: List[Dict[str, int]] = [{}]
        self._fail: List[int] = [0]
        self._out: List[List[Tuple[str, str]]] = [[]]
        self._build()

    def _build(self) -> None:
        for seg_code, meta in self.taxonomy.items():
            for kw in meta.get("keywords", ()):
                pat = str(kw).strip().lower()
                if not pat:
                    continue
                state = 0
                for ch in pat:
                    nxt = self._goto[state].get(ch)
                    if nxt is None:
                        nxt = len(self._goto)
                        self._goto[state][ch] = nxt
                        self._goto.append({})
                        self._fail.append(0)
                        self._out.append([])
                    state = nxt
                self._out[state].append((seg_code, str(kw)))

        q: deque[int] = deque()
        for ch, nxt in self._goto[0].items():
            self._fail[nxt] = 0
            q.append(nxt)
        while q:
            r = q.popleft()
            for ch, u in self._goto[r].items():
                q.append(u)
                v = self._fail[r]
                while v and ch not in self._goto[v]:
                    v = self._fail[v]
                self._fail[u] = self._goto[v].get(ch, 0)
                if self._out[self._fail[u]]:
                    self._out[u].extend(self._out[self._fail[u]])

    def tag_one(
        self,
        enterprise_name: str,
        product_or_scope: str,
        *,
        top_k_segments: int = 1,
    ) -> Dict[str, Any]:
        text = f"{enterprise_name or ''} {product_or_scope or ''}".lower()
        state = 0
        hits_by_seg: Dict[str, List[str]] = defaultdict(list)
        seen_pair: set[Tuple[str, str]] = set()
        for ch in text:
            while state and ch not in self._goto[state]:
                state = self._fail[state]
            state = self._goto[state].get(ch, 0)
            if self._out[state]:
                for seg_code, kw in self._out[state]:
                    if (seg_code, kw) not in seen_pair:
                        seen_pair.add((seg_code, kw))
                        hits_by_seg[seg_code].append(kw)

        if not hits_by_seg:
            return {
                "segment_code": "L3-04",
                "chain_layer": self.taxonomy["L3-04"]["layer"],
                "segment_name": self.taxonomy["L3-04"]["name"],
                "confidence": 0.45,
                "matched_keywords": [],
                "secondary_segments": [],
                "needs_human_review": True,
                "engine": "aho_corasick_v1",
            }
        ranked = sorted(
            hits_by_seg.items(),
            key=lambda kv: (len(kv[1]), sum(len(k) for k in kv[1]), kv[0]),
            reverse=True,
        )
        best_seg, best_kws = ranked[0]
        second_cnt = len(ranked[1][1]) if len(ranked) > 1 else 0
        margin = len(best_kws) - second_cnt
        conf = min(0.98, round(0.68 + 0.10 * len(best_kws) + 0.04 * max(0, margin), 2))
        meta = self.taxonomy[best_seg]
        top_slice = ranked[:max(1, int(top_k_segments))]
        weight_sum = sum(len(kws) for _, kws in top_slice) or 1
        secondary = [
            {
                "segment_code": sc,
                "segment_name": self.taxonomy[sc]["name"],
                "chain_layer": self.taxonomy[sc]["layer"],
                "share": round(len(kws) / weight_sum, 4),
                "matched_keywords": kws,
            }
            for sc, kws in top_slice[1:]
        ]
        return {
            "segment_code": best_seg,
            "chain_layer": meta["layer"],
            "segment_name": meta["name"],
            "confidence": conf,
            "matched_keywords": best_kws,
            "secondary_segments": secondary,
            "needs_human_review": conf < 0.85,
            "engine": "aho_corasick_v1",
        }

    def tag_batch(self, items: Iterable[Tuple[str, str]]) -> List[Dict[str, Any]]:
        return [self.tag_one(name, desc) for name, desc in items]


def compute_vectorized_lq_hhi(
    regions: Sequence[str],
    segments: Sequence[str],
    segment_order: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """O(N) vectorized LQ, HHI, and leave-one-out band stability for 100k+ enterprises."""
    n = len(regions)
    if n == 0 or len(segments) != n:
        return {"total": 0, "regions": [], "segments": [], "counts": [], "lq": [], "hhi": []}

    reg_arr = np.asarray(regions, dtype=object)
    seg_arr = np.asarray(segments, dtype=object)
    uniq_reg, reg_inv = np.unique(reg_arr, return_inverse=True)
    if segment_order:
        seg_map = {s: idx for idx, s in enumerate(segment_order)}
        seg_names = list(segment_order)
        seg_inv = np.array([seg_map.get(s, -1) for s in seg_arr], dtype=np.int64)
        valid_mask = seg_inv >= 0
        reg_inv = reg_inv[valid_mask]
        seg_inv = seg_inv[valid_mask]
    else:
        uniq_seg, seg_inv = np.unique(seg_arr, return_inverse=True)
        seg_names = list(uniq_seg)

    n_r, n_s = len(uniq_reg), len(seg_names)
    counts = np.zeros((n_r, n_s), dtype=np.int64)
    np.add.at(counts, (reg_inv, seg_inv), 1)
    # Sort regions descending by total enterprises
    reg_totals = counts.sum(axis=1)
    order = np.argsort(-reg_totals, kind="stable")
    counts = counts[order]
    reg_names = [str(uniq_reg[i]) for i in order]

    total = float(counts.sum())
    if total <= 0:
        return {"total": 0, "regions": reg_names, "segments": seg_names, "counts": counts.tolist(), "lq": [], "hhi": []}

    row_s = counts.sum(axis=1, keepdims=True).astype(np.float64)
    col_s = counts.sum(axis=0, keepdims=True).astype(np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        lq = np.where((row_s > 0) & (col_s > 0), (counts / row_s) / (col_s / total), 0.0)
        lq[:, col_s.ravel() == 0] = np.nan

    hhi_rows = []
    for j, sname in enumerate(seg_names):
        col = counts[:, j]
        col_n = int(col.sum())
        if col_n == 0:
            hhi_rows.append({"segment": sname, "count": 0, "hhi": None, "band": "暂无样本", "leave_one_out": "样本不足"})
            continue
        nz = col[col > 0]
        squares = int(np.sum(nz * nz))
        hhi_val = squares / float(col_n * col_n)
        band = "高度集中" if 100 * squares >= 52 * col_n * col_n else ("中度集中" if 100 * squares >= 30 * col_n * col_n else "相对分散")
        if col_n <= 2 or len(reg_names) < 2:
            loo = "样本不足"
        else:
            low_sq = squares - 2 * int(nz.max()) + 1
            high_sq = squares - 2 * int(nz.min()) + 1
            denom = (col_n - 1) * (col_n - 1)
            b_low = "高度集中" if 100 * low_sq >= 52 * denom else ("中度集中" if 100 * low_sq >= 30 * denom else "相对分散")
            b_high = "高度集中" if 100 * high_sq >= 52 * denom else ("中度集中" if 100 * high_sq >= 30 * denom else "相对分散")
            loo = "档位不变" if (b_low == band == b_high) else "可能变档"
        hhi_rows.append({"segment": sname, "count": col_n, "hhi": round(hhi_val, 4), "band": band, "leave_one_out": loo})

    return {
        "total": int(total),
        "regions": reg_names,
        "segments": seg_names,
        "counts": counts,
        "lq": np.round(lq, 2),
        "hhi": hhi_rows,
    }


def _sparse_reverse_pagerank(
    nodes: List[str],
    edges: Sequence[Tuple[str, str, float]],
    damping: float = 0.85,
    max_iter: int = 60,
    tol: float = 1e-6,
) -> Dict[str, float]:
    """Vectorized CSR/NumPy Reverse PageRank (upstream receives downstream importance)."""
    n = len(nodes)
    if n == 0:
        return {}
    idx = {u: i for i, u in enumerate(nodes)}
    src_list: List[int] = []
    dst_list: List[int] = []
    w_list: List[float] = []
    for u, v, w in edges:
        ui = idx.get(u)
        vi = idx.get(v)
        if ui is not None and vi is not None:
            # Reversed edge: downstream vi -> upstream ui
            src_list.append(vi)
            dst_list.append(ui)
            w_list.append(max(float(w), 1e-6))

    pr = np.full(n, 1.0 / n, dtype=np.float64)
    if not src_list:
        return {nodes[i]: round(float(pr[i]), 6) for i in range(n)}

    src = np.asarray(src_list, dtype=np.int32)
    dst = np.asarray(dst_list, dtype=np.int32)
    wt = np.asarray(w_list, dtype=np.float64)
    out_w = np.bincount(src, weights=wt, minlength=n)
    dangling_mask = out_w == 0.0
    norm_w = wt / out_w[src]

    try:
        from scipy import sparse as _sp
        mat = _sp.csr_matrix((norm_w, (dst, src)), shape=(n, n))
        for _ in range(max_iter):
            base = (1.0 - damping) / n + damping * float(pr[dangling_mask].sum()) / n
            nxt = damping * mat.dot(pr) + base
            if float(np.abs(nxt - pr).sum()) < tol:
                pr = nxt
                break
            pr = nxt
    except Exception:
        for _ in range(max_iter):
            base = (1.0 - damping) / n + damping * float(pr[dangling_mask].sum()) / n
            nxt = np.full(n, base, dtype=np.float64)
            np.add.at(nxt, dst, damping * pr[src] * norm_w)
            if float(np.abs(nxt - pr).sum()) < tol:
                pr = nxt
                break
            pr = nxt
    return {nodes[i]: round(float(pr[i]), 6) for i in range(n)}


def _brandes_betweenness(
    nodes: List[str],
    edges: Sequence[Tuple[str, str, float]],
    pivot_k: Optional[int] = None,
    seed: int = 2026,
) -> Dict[str, float]:
    """Exact or deterministic seeded k-pivot Brandes directed betweenness centrality."""
    n = len(nodes)
    if n <= 2:
        return {u: 0.0 for u in nodes}
    idx = {u: i for i, u in enumerate(nodes)}
    adj: List[List[int]] = [[] for _ in range(n)]
    for u, v, _ in edges:
        ui = idx.get(u)
        vi = idx.get(v)
        if ui is not None and vi is not None and ui != vi:
            adj[ui].append(vi)

    if pivot_k is None or pivot_k >= n:
        sources = list(range(n))
        scale = 1.0 / ((n - 1) * (n - 2))
    else:
        rng = np.random.default_rng(seed)
        sources = rng.choice(n, size=int(pivot_k), replace=False).tolist()
        scale = (n / float(len(sources))) / ((n - 1) * (n - 2))

    # Reusable pure-Python arrays reset in O(|visited|) per pivot (10x faster than NumPy scalar loops)
    cb = [0.0] * n
    dist = [-1] * n
    sigma = [0.0] * n
    delta = [0.0] * n
    pred: List[List[int]] = [[] for _ in range(n)]

    for s in sources:
        stack: List[int] = []
        sigma[s] = 1.0
        dist[s] = 0
        q: deque[int] = deque([s])
        while q:
            v = q.popleft()
            stack.append(v)
            dv1 = dist[v] + 1
            sv = sigma[v]
            for w in adj[v]:
                dw = dist[w]
                if dw < 0:
                    dist[w] = dv1
                    q.append(w)
                    sigma[w] = sv
                    pred[w].append(v)
                elif dw == dv1:
                    sigma[w] += sv
                    pred[w].append(v)
        for w in reversed(stack):
            sw = sigma[w]
            if sw > 0.0:
                coeff = (1.0 + delta[w]) / sw
                for v in pred[w]:
                    delta[v] += sigma[v] * coeff
            if w != s:
                cb[w] += delta[w]
        # O(|visited|) cleanup
        for v in stack:
            dist[v] = -1
            sigma[v] = 0.0
            delta[v] = 0.0
            pred[v].clear()

    return {nodes[i]: round(cb[i] * scale, 6) for i in range(n)}


def compute_adaptive_supply_centrality(
    nodes: Sequence[str],
    edges: Sequence[Tuple[str, str, float]],
    exact_threshold: int = 1500,
    pivot_k: int = 128,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Adaptive graph router: exact on small/medium graphs, sparse k-pivot on provincial graphs."""
    node_list = list(dict.fromkeys(nodes))
    n = len(node_list)
    use_exact = n <= exact_threshold
    pr = _sparse_reverse_pagerank(node_list, edges)
    btw = _brandes_betweenness(node_list, edges, pivot_k=None if use_exact else min(pivot_k, n), seed=seed)
    top_nodes = sorted(
        (
            {
                "node": u,
                "reverse_pagerank": pr.get(u, 0.0),
                "betweenness": btw.get(u, 0.0),
                "composite": round(0.6 * pr.get(u, 0.0) + 0.4 * btw.get(u, 0.0), 6),
            }
            for u in node_list
        ),
        key=lambda x: (-x["composite"], x["node"]),
    )
    return {
        "node_count": n,
        "edge_count": len(edges),
        "algorithm_mode": "exact_full_graph" if use_exact else "adaptive_sparse_brandes_k",
        "pivot_k": n if use_exact else min(pivot_k, n),
        "seed": seed,
        "top_hubs": top_nodes[:50],
        "scores": {x["node"]: x for x in top_nodes},
    }


def _pareto_filter(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Extract exact non-dominated frontier (minimize cost, maximize benefit)."""
    ordered = sorted(candidates, key=lambda c: (c["cost"], -c["benefit"], c["mask"]))
    frontier: List[Dict[str, Any]] = []
    best_b = -math.inf
    for item in ordered:
        if item["benefit"] > best_b + 1e-12:
            frontier.append(item)
            best_b = item["benefit"]
    return frontier


def solve_adaptive_policy_pareto(
    policy_names: Sequence[str],
    eval_fn: Callable[[Tuple[int, ...]], Tuple[float, float]],
    *,
    exact_max_policies: int = 12,
    beam_width: int = 48,
    max_budget: Optional[float] = None,
) -> Dict[str, Any]:
    """White-box adaptive policy optimizer: exact enumeration for m<=12, Beam-Pareto + 1-flip for m>12.

    `eval_fn(bits)` returns `(cost, benefit)` where lower cost and higher benefit dominate.
    """
    m = len(policy_names)
    if m == 0:
        return {"solver_mode": "empty", "evaluated": 0, "pareto_frontier": []}

    cache: Dict[Tuple[int, ...], Tuple[float, float]] = {}

    def _eval(bits: Tuple[int, ...]) -> Dict[str, Any]:
        if bits not in cache:
            cost, ben = eval_fn(bits)
            cache[bits] = (float(cost), float(ben))
        cost, ben = cache[bits]
        mask = "".join(str(b) for b in bits)
        return {
            "bits": bits,
            "mask": mask,
            "active_policies": [policy_names[i] for i, b in enumerate(bits) if b],
            "cost": round(cost, 4),
            "benefit": round(ben, 4),
            "efficiency": round(ben / cost, 4) if cost > 0 else (0.0 if ben <= 0 else None),
        }

    if m <= exact_max_policies:
        all_items = []
        for mask_int in range(1 << m):
            bits = tuple((mask_int >> i) & 1 for i in range(m))
            item = _eval(bits)
            if max_budget is None or item["cost"] <= max_budget + 1e-9:
                all_items.append(item)
        frontier = _pareto_filter(all_items)
        return {
            "solver_mode": "exact_pareto_enumeration",
            "policy_count": m,
            "evaluated": len(cache),
            "pareto_frontier": frontier,
        }

    # For provincial bureaus with m > 12 policies (2^m > 4096):
    # Deterministic Beam-Pareto construction + 1-flip local refinement (bounded & white-box)
    beam: List[Tuple[int, ...]] = [tuple(0 for _ in range(m))]
    visited: set[Tuple[int, ...]] = {beam[0]}
    pool: List[Dict[str, Any]] = [_eval(beam[0])]

    for _depth in range(m):
        next_candidates: List[Dict[str, Any]] = []
        for bits in beam:
            for i in range(m):
                if bits[i] == 0:
                    nb = bits[:i] + (1,) + bits[i + 1:]
                    if nb not in visited:
                        visited.add(nb)
                        it = _eval(nb)
                        if max_budget is None or it["cost"] <= max_budget + 1e-9:
                            next_candidates.append(it)
                            pool.append(it)
        if not next_candidates:
            break
        # Keep Pareto elite + top benefit + top efficiency diversity within beam_width
        pf = _pareto_filter(next_candidates)
        by_ben = sorted(next_candidates, key=lambda x: (-x["benefit"], x["cost"]))
        by_eff = sorted(next_candidates, key=lambda x: (-(x["efficiency"] if x["efficiency"] is not None else 1e18), x["cost"]))
        chosen_masks: set[str] = set()
        next_beam: List[Tuple[int, ...]] = []
        for group in (pf, by_ben, by_eff):
            for it in group:
                if it["mask"] not in chosen_masks and len(next_beam) < beam_width:
                    chosen_masks.add(it["mask"])
                    next_beam.append(it["bits"])
        beam = next_beam

    # 1-flip local refinement around current Pareto frontier
    for it in list(_pareto_filter(pool)):
        bits = it["bits"]
        for i in range(m):
            nb = bits[:i] + (1 - bits[i],) + bits[i + 1:]
            if nb not in visited:
                visited.add(nb)
                cand = _eval(nb)
                if max_budget is None or cand["cost"] <= max_budget + 1e-9:
                    pool.append(cand)

    frontier = _pareto_filter(pool)
    return {
        "solver_mode": "adaptive_beam_pareto_local_search",
        "policy_count": m,
        "beam_width": beam_width,
        "evaluated": len(cache),
        "pareto_frontier": frontier,
    }


def compute_policy_shapley(
    policy_names: Sequence[str],
    value_fn: Callable[[Tuple[int, ...]], float],
    *,
    max_exact: int = 10,
    permutations: int = 256,
    seed: int = 2026,
) -> Dict[str, Any]:
    """Exact (m<=10) or seeded Monte-Carlo permutation Shapley attribution across policies."""
    m = len(policy_names)
    if m == 0:
        return {"mode": "empty", "shapley_values": {}, "shares_pct": {}}
    cache: Dict[Tuple[int, ...], float] = {}

    def _val(bits: Tuple[int, ...]) -> float:
        if bits not in cache:
            cache[bits] = float(value_fn(bits))
        return cache[bits]

    phi = [0.0] * m
    if m <= max_exact:
        mode = "exact_shapley"
        fact = [math.factorial(k) for k in range(m + 1)]
        denom = float(fact[m])
        for mask in range(1 << m):
            s_size = mask.bit_count()
            bits_s = tuple((mask >> j) & 1 for j in range(m))
            v_s = _val(bits_s)
            for i in range(m):
                if not ((mask >> i) & 1):
                    bits_si = bits_s[:i] + (1,) + bits_s[i + 1:]
                    w = (fact[s_size] * fact[m - s_size - 1]) / denom
                    phi[i] += w * (_val(bits_si) - v_s)
    else:
        mode = "seeded_permutation_shapley"
        rng = np.random.default_rng(seed)
        base_bits = [0] * m
        for _ in range(permutations):
            perm = rng.permutation(m)
            cur = list(base_bits)
            prev_v = _val(tuple(cur))
            for i in perm:
                cur[int(i)] = 1
                nxt_v = _val(tuple(cur))
                phi[int(i)] += (nxt_v - prev_v)
                prev_v = nxt_v
        phi = [x / float(permutations) for x in phi]

    pos_sum = sum(max(0.0, x) for x in phi) or 1.0
    return {
        "mode": mode,
        "shapley_values": {policy_names[i]: round(phi[i], 4) for i in range(m)},
        "shares_pct": {policy_names[i]: round(100.0 * max(0.0, phi[i]) / pos_sum, 2) for i in range(m)},
    }


def simulate_provincial_shock_cascade(
    nodes: Sequence[str],
    edges: Sequence[Tuple[str, str, float]],
    shocked_nodes: Sequence[str],
    *,
    max_hops: int = 3,
    decay: float = 0.65,
) -> Dict[str, Any]:
    """Fast O(|V|+|E|) multi-hop supply-chain disruption cascade for 15k+ node provincial networks."""
    node_set = set(nodes)
    adj: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
    for u, v, w in edges:
        if u in node_set and v in node_set and u != v:
            adj[u].append((v, max(0.05, min(1.0, float(w)))))

    seeds = [s for s in dict.fromkeys(shocked_nodes) if s in node_set]
    depth_map: Dict[str, int] = {s: 0 for s in seeds}
    severity: Dict[str, float] = {s: 1.0 for s in seeds}
    q: deque[str] = deque(seeds)
    while q:
        u = q.popleft()
        du = depth_map[u]
        if du >= max_hops:
            continue
        su = severity[u]
        for v, wt in adj.get(u, ()):
            prop = su * decay * wt
            if v not in depth_map:
                depth_map[v] = du + 1
                severity[v] = prop
                q.append(v)
            elif prop > severity[v]:
                severity[v] = prop

    affected = {n: s for n, s in severity.items() if depth_map[n] > 0}
    depth_dist: Dict[str, int] = defaultdict(int)
    for n in affected:
        depth_dist[f"hop_{depth_map[n]}"] += 1
    n_tot = max(1, len(node_set))
    impact_ratio = len(affected) / float(n_tot)
    avg_sev = (sum(affected.values()) / len(affected)) if affected else 0.0
    resilience = max(0.0, min(100.0, round(100.0 * (1.0 - 0.7 * impact_ratio - 0.3 * impact_ratio * avg_sev), 2)))
    top_exposed = sorted(
        [{"node": n, "hop": depth_map[n], "severity": round(s, 4)} for n, s in affected.items()],
        key=lambda x: (-x["severity"], x["hop"], x["node"]),
    )[:20]
    return {
        "shocked_seeds": seeds,
        "total_nodes": len(node_set),
        "affected_count": len(affected),
        "impact_ratio_pct": round(100.0 * impact_ratio, 3),
        "resilience_score": resilience,
        "depth_distribution": dict(depth_dist),
        "top_exposed_nodes": top_exposed,
    }
