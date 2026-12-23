"""Province & municipality-scale inverted retrieval and white-box temporal attention recommender.

Upgrades linear O(N*T) scanning into:
1. `ProvincialCandidateIndex`: province-partitioned BM25-weighted inverted index
   over terms, segments, and districts supporting 50k–500k enterprise retrieval
   in < 10 ms without cross-province starvation, while keeping `verified_public`
   and `pending_lead` pools strictly isolated.
2. `TemporalAttentionScorer`: transparent gated recurrent + attention sequence
   model (forget gate + input gate + scaled dot-product step attention) supporting
   positive (view/star/annotate) AND negative (dismiss) feedback, plus panel
   momentum signals (`delta_patents`, `delta_filings`) and an explicit
   `export_sequence_tensor()` contract for offline PyTorch Attention-LSTM training.
"""
from __future__ import annotations

import heapq
import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from services.research_recommender import DOMAIN_TERMS, extract_terms

ACTION_SIGNAL: Dict[str, float] = {
    "view": 1.0,
    "star": 2.5,
    "annotate": 3.0,
    "dismiss": -2.0,
}


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def fast_extract_terms(row: Dict[str, Any]) -> List[str]:
    """Fast domain term extraction compatible with both public rows and provincial records."""
    if row.get("terms"):
        return list(dict.fromkeys(str(t) for t in row["terms"] if t))
    return extract_terms(row)


class _PoolShard:
    """Inverted posting lists for one (pool, province_partition) shard."""
    __slots__ = ("term_postings", "seg_postings", "dist_postings", "doc_count")

    def __init__(self) -> None:
        self.term_postings: Dict[str, List[str]] = defaultdict(list)
        self.seg_postings: Dict[str, List[str]] = defaultdict(list)
        self.dist_postings: Dict[str, List[str]] = defaultdict(list)
        self.doc_count: int = 0

    def add(self, cc: str, terms: List[str], seg: str, dist: str) -> None:
        self.doc_count += 1
        for t in terms:
            self.term_postings[t].append(cc)
        if seg:
            self.seg_postings[seg].append(cc)
        if dist:
            self.dist_postings[dist].append(cc)

    def remove(self, cc: str, terms: List[str], seg: str, dist: str) -> None:
        self.doc_count = max(0, self.doc_count - 1)
        for t in terms:
            lst = self.term_postings.get(t)
            if lst:
                try:
                    lst.remove(cc)
                except ValueError:
                    pass
        if seg and seg in self.seg_postings:
            try:
                self.seg_postings[seg].remove(cc)
            except ValueError:
                pass
        if dist and dist in self.dist_postings:
            try:
                self.dist_postings[dist].remove(cc)
            except ValueError:
                pass


class ProvincialCandidateIndex:
    """Province-partitioned inverted index with BM25 IDF and strict pool isolation."""

    def __init__(self) -> None:
        self._docs: Dict[str, Dict[str, Any]] = {}
        # shards[pool][province_code or "*"] -> _PoolShard
        self._shards: Dict[str, Dict[str, _PoolShard]] = {
            "verified_public": defaultdict(_PoolShard),
            "pending_lead": defaultdict(_PoolShard),
        }

    def add_records(self, records: Iterable[Dict[str, Any]], pool: str = "verified_public") -> int:
        if pool not in ("verified_public", "pending_lead"):
            raise ValueError(f"非法候选池: {pool}")
        added = 0
        pool_shards = self._shards[pool]
        global_shard = pool_shards["*"]
        for rec in records:
            cc = str(rec["credit_code"]).strip().upper()
            old = self._docs.get(cc)
            if old is not None:
                if pool == "pending_lead" and old["pool"] == "verified_public":
                    # Strict isolation: verified public entities are never duplicated into pending leads
                    continue
                # Deduplicate existing postings before updating
                old_shards = self._shards[old["pool"]]
                old_shards["*"].remove(cc, old["terms"], old["segment_code"], old["district"])
                old_shards[old["province_code"]].remove(cc, old["terms"], old["segment_code"], old["district"])

            terms = fast_extract_terms(rec)
            seg = str(rec.get("segment_code") or "")
            dist = str(rec.get("district") or "")
            prov = str(rec.get("province_code") or cc[2:4])
            doc = {
                "credit_code": cc,
                "enterprise_name": str(rec.get("enterprise_name") or ""),
                "province_code": prov,
                "district": dist,
                "segment_code": seg,
                "product": str(rec.get("product") or ""),
                "terms": terms,
                "term_set": set(terms),
                "pool": pool,
                "delta_patents": int(rec.get("delta_patents") or 0),
                "delta_filings": int(rec.get("delta_filings") or 0),
                "tier_upgrade_flag": bool(rec.get("tier_upgrade_flag")),
            }
            self._docs[cc] = doc
            global_shard.add(cc, terms, seg, dist)
            pool_shards[prov].add(cc, terms, seg, dist)
            added += 1
        return added

    def _idf(self, shard: _PoolShard, term: str) -> float:
        n = max(1, shard.doc_count)
        df = len(shard.term_postings.get(term, ()))
        return math.log(1.0 + (n - df + 0.5) / (df + 0.5))

    def get_doc(self, credit_code: str) -> Optional[Dict[str, Any]]:
        return self._docs.get(str(credit_code or "").strip().upper())

    def retrieve(
        self,
        *,
        pool: str,
        term_weights: Dict[str, float],
        segment_weights: Dict[str, float],
        district_weights: Dict[str, float],
        exclude_codes: Optional[set[str]] = None,
        province_code: Optional[str] = None,
        top_k: int = 10,
        max_posting_scan: int = 2500,
        mmr_lambda: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """Sub-10ms province-partitioned inverted retrieval with lazy reason formatting."""
        shard_key = province_code if province_code else "*"
        shard = self._shards[pool].get(shard_key)
        if not shard or shard.doc_count == 0:
            return []

        excl = exclude_codes or set()
        scores: Dict[str, float] = defaultdict(float)

        # Precompute weighted term contributions (positive & negative)
        top_terms = sorted(term_weights.items(), key=lambda kv: abs(kv[1]), reverse=True)[:10]
        term_contribs: List[Tuple[str, float]] = []
        for term, w in top_terms:
            if abs(w) < 1e-6:
                continue
            posting = shard.term_postings.get(term)
            if not posting:
                continue
            contrib = w * (0.6 + 0.4 * self._idf(shard, term))
            term_contribs.append((term, contrib))
            scan_list = posting if len(posting) <= max_posting_scan else posting[:max_posting_scan]
            for cc in scan_list:
                if cc not in excl:
                    scores[cc] += contrib

        top_segs = sorted(segment_weights.items(), key=lambda kv: abs(kv[1]), reverse=True)[:4]
        seg_contribs: Dict[str, float] = {}
        for seg, w in top_segs:
            if abs(w) < 1e-6:
                continue
            posting = shard.seg_postings.get(seg)
            if not posting:
                continue
            contrib = 0.85 * w
            seg_contribs[seg] = contrib
            scan_list = posting if len(posting) <= max_posting_scan else posting[:max_posting_scan]
            for cc in scan_list:
                if cc not in excl:
                    scores[cc] += contrib

        top_dists = sorted(district_weights.items(), key=lambda kv: abs(kv[1]), reverse=True)[:4]
        dist_contribs: Dict[str, float] = {}
        for dist, w in top_dists:
            if abs(w) < 1e-6:
                continue
            posting = shard.dist_postings.get(dist)
            if not posting:
                continue
            contrib = 0.45 * w
            dist_contribs[dist] = contrib
            scan_list = posting if len(posting) <= max_posting_scan else posting[:max_posting_scan]
            for cc in scan_list:
                if cc not in excl:
                    scores[cc] += contrib

        if not scores:
            return []

        # Fast top-K heap extraction BEFORE formatting human-readable reasons
        docs = self._docs
        scored_iter = []
        for cc, base_sc in scores.items():
            doc = docs[cc]
            mom = 0.0
            dp = doc["delta_patents"]
            df = doc["delta_filings"]
            if dp > 0:
                mom += min(1.2, 0.15 * math.log1p(dp))
            if df > 0:
                mom += min(1.0, 0.4 * df)
            if doc.get("tier_upgrade_flag"):
                mom += 0.8
            tot = base_sc + mom
            if tot > 0.0:
                scored_iter.append((tot, mom, cc))

        pool_k = max(top_k * 4, 24) if mmr_lambda is not None else top_k
        winners = heapq.nlargest(pool_k, scored_iter, key=lambda x: (x[0], x[2]))
        winners.sort(key=lambda x: (-x[0], x[2]))

        if mmr_lambda is not None and len(winners) > top_k:
            lam = max(0.0, min(1.0, float(mmr_lambda)))
            max_rel = max(w[0] for w in winners) or 1.0
            selected: List[Tuple[float, float, str]] = []
            remaining = list(winners)
            while remaining and len(selected) < top_k:
                best_idx = 0
                best_mmr = -1e18
                for idx_c, cand in enumerate(remaining):
                    rel_n = cand[0] / max_rel
                    doc_c = docs[cand[2]]
                    if not selected:
                        sim = 0.0
                    else:
                        sim = max(
                            (0.6 if doc_c["segment_code"] == docs[s[2]]["segment_code"] else 0.0)
                            + (0.4 if doc_c["district"] == docs[s[2]]["district"] else 0.0)
                            for s in selected
                        )
                    mmr_sc = lam * rel_n - (1.0 - lam) * sim
                    if mmr_sc > best_mmr:
                        best_mmr = mmr_sc
                        best_idx = idx_c
                selected.append(remaining.pop(best_idx))
            winners = selected
        else:
            winners = winners[:top_k]

        ranked: List[Dict[str, Any]] = []
        for tot, mom, cc in winners:
            doc = docs[cc]
            rs_pairs: List[Tuple[float, str]] = []
            tset = doc["term_set"]
            for term, contrib in term_contribs:
                if term in tset:
                    rs_pairs.append((abs(contrib), f"{'关键词' if contrib > 0 else '抑制词'}:{term}({contrib:+.2f})"))
            sc_seg = seg_contribs.get(doc["segment_code"])
            if sc_seg is not None:
                rs_pairs.append((abs(sc_seg), f"同环节:{doc['segment_code']}({sc_seg:+.2f})"))
            sc_dist = dist_contribs.get(doc["district"])
            if sc_dist is not None:
                rs_pairs.append((abs(sc_dist), f"同区:{doc['district']}({sc_dist:+.2f})"))
            rs = [r[1] for r in sorted(rs_pairs, key=lambda x: -x[0])[:3]]
            if mom > 0.0:
                rs.append(f"面板成长动量(+{mom:.2f})")
            ranked.append({
                "credit_code": cc,
                "enterprise_name": doc["enterprise_name"],
                "province_code": doc["province_code"],
                "district": doc["district"],
                "segment_code": doc["segment_code"],
                "product": doc["product"],
                "pool": pool,
                "score": round(tot, 3),
                "reasons": rs,
            })
        return ranked


def encode_temporal_attention(
    feedback_events: Sequence[Dict[str, Any]],
    index: ProvincialCandidateIndex,
    boost_terms: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """White-box gated recurrent + scaled attention encoder over chronological researcher events."""
    term_state: Dict[str, float] = defaultdict(float)
    seg_state: Dict[str, float] = defaultdict(float)
    dist_state: Dict[str, float] = defaultdict(float)
    dismissed: set[str] = set()
    seen_codes: set[str] = set()
    step_vectors: List[Dict[str, float]] = []
    step_meta: List[Dict[str, Any]] = []

    n_ev = len(feedback_events)
    for t, ev in enumerate(feedback_events):
        cc = str(ev.get("credit_code") or "").strip().upper()
        action = str(ev.get("action") or "view").strip().lower()
        sig = ACTION_SIGNAL.get(action, 1.0)
        doc = index.get_doc(cc)
        if not doc:
            continue
        seen_codes.add(cc)
        if action == "dismiss":
            dismissed.add(cc)

        gap = max(1, n_ev - t)
        forget_gate = _sigmoid(1.55 - 0.12 * (1.0 / gap))
        novelty = sum(1 for term in doc["terms"] if abs(term_state.get(term, 0.0)) < 0.2) / max(1, len(doc["terms"]))
        input_gate = _sigmoid(0.5 * abs(sig) + 0.6 * novelty)
        signed_gain = math.copysign(input_gate * abs(sig), sig)

        for k in list(term_state.keys()):
            term_state[k] *= forget_gate
        for k in list(seg_state.keys()):
            seg_state[k] *= forget_gate
        for k in list(dist_state.keys()):
            dist_state[k] *= forget_gate

        step_vec: Dict[str, float] = {}
        for term in doc["terms"]:
            term_state[term] += signed_gain
            step_vec[f"term:{term}"] = signed_gain
        if doc["segment_code"]:
            seg_state[doc["segment_code"]] += signed_gain
            step_vec[f"seg:{doc['segment_code']}"] = signed_gain
        if doc["district"]:
            dist_state[doc["district"]] += 0.6 * signed_gain
            step_vec[f"dist:{doc['district']}"] = 0.6 * signed_gain

        step_vectors.append(step_vec)
        step_meta.append({
            "step": t,
            "credit_code": cc,
            "enterprise_name": doc["enterprise_name"],
            "action": action,
            "forget_gate": round(forget_gate, 4),
            "input_gate": round(input_gate, 4),
        })

    for raw_b in boost_terms or ():
        bt = str(raw_b).strip()
        if len(bt) >= 2:
            term_state[bt] += 3.5

    final_vec: Dict[str, float] = {}
    for k, v in term_state.items():
        final_vec[f"term:{k}"] = v
    for k, v in seg_state.items():
        final_vec[f"seg:{k}"] = v
    for k, v in dist_state.items():
        final_vec[f"dist:{k}"] = v

    if step_vectors:
        dim = max(1, len(final_vec))
        raw_logits = [
            sum(val * final_vec.get(k, 0.0) for k, val in sv.items()) / math.sqrt(dim)
            for sv in step_vectors
        ]
        m_logit = max(raw_logits)
        exps = [math.exp(x - m_logit) for x in raw_logits]
        denom = sum(exps) or 1.0
        for meta, e in zip(step_meta, exps):
            meta["attention_weight"] = round(e / denom, 4)

    return {
        "term_weights": {k: round(v, 4) for k, v in term_state.items() if abs(v) >= 0.05},
        "segment_weights": {k: round(v, 4) for k, v in seg_state.items() if abs(v) >= 0.05},
        "district_weights": {k: round(v, 4) for k, v in dist_state.items() if abs(v) >= 0.05},
        "seen_codes": seen_codes,
        "dismissed_codes": dismissed,
        "step_attentions": step_meta,
        "top_terms": sorted(
            [(k, round(v, 3)) for k, v in term_state.items() if v > 0.05],
            key=lambda kv: -kv[1],
        )[:10],
    }


def export_sequence_tensor(
    feedback_events: Sequence[Dict[str, Any]],
    index: ProvincialCandidateIndex,
    vocab_terms: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Export deterministic (seq_len, feature_dim) float32 matrix ready for offline PyTorch Attention-LSTM."""
    terms = list(vocab_terms or DOMAIN_TERMS)
    t_idx = {t: i for i, t in enumerate(terms)}
    feat_dim = 3 + len(terms)
    rows = []
    for ev in feedback_events:
        cc = str(ev.get("credit_code") or "").strip().upper()
        doc = index.get_doc(cc)
        if not doc:
            continue
        vec = np.zeros(feat_dim, dtype=np.float32)
        vec[0] = float(ACTION_SIGNAL.get(str(ev.get("action") or "view").lower(), 1.0))
        vec[1] = float(math.log1p(max(0, doc["delta_patents"])))
        vec[2] = float(max(0, doc["delta_filings"]))
        for term in doc["terms"]:
            if term in t_idx:
                vec[3 + t_idx[term]] = 1.0
        rows.append(vec)
    mat = np.stack(rows, axis=0) if rows else np.zeros((0, feat_dim), dtype=np.float32)
    return {
        "shape": list(mat.shape),
        "feature_names": ["action_signal", "delta_patents_log", "delta_filings"] + terms,
        "tensor": mat,
    }


def cold_start_recommend(
    index: ProvincialCandidateIndex,
    *,
    pool: str = "verified_public",
    province_code: Optional[str] = None,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Zero-click cold-start explorer returning balanced high-momentum firms across segments."""
    shard_key = province_code if province_code else "*"
    shard = index._shards[pool].get(shard_key)
    if not shard or shard.doc_count == 0:
        return []
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for seg, ccs in shard.seg_postings.items():
        for cc in ccs[:200]:
            doc = index._docs[cc]
            buckets[seg].append(doc)
    for seg in buckets:
        buckets[seg].sort(
            key=lambda d: (-int(d.get("tier_upgrade_flag") or 0), -d["delta_patents"], -d["delta_filings"], d["credit_code"])
        )
    seg_keys = sorted(buckets.keys(), key=lambda s: -len(buckets[s]))
    out: List[Dict[str, Any]] = []
    seen: set[str] = set()
    round_idx = 0
    while len(out) < top_k and seg_keys:
        progressed = False
        for seg in seg_keys:
            if round_idx < len(buckets[seg]) and len(out) < top_k:
                doc = buckets[seg][round_idx]
                if doc["credit_code"] not in seen:
                    seen.add(doc["credit_code"])
                    out.append({
                        "credit_code": doc["credit_code"],
                        "enterprise_name": doc["enterprise_name"],
                        "province_code": doc["province_code"],
                        "district": doc["district"],
                        "segment_code": doc["segment_code"],
                        "product": doc["product"],
                        "pool": pool,
                        "score": round(1.0 + 0.1 * doc["delta_patents"], 3),
                        "reasons": [f"冷启动跨环节代表({seg})", f"区域:{doc['district']}"],
                    })
                    progressed = True
        if not progressed:
            break
        round_idx += 1
    return out


def recommend_provincial_dynamic(
    feedback_events: Sequence[Dict[str, Any]],
    index: ProvincialCandidateIndex,
    *,
    boost_terms: Optional[Sequence[str]] = None,
    province_code: Optional[str] = None,
    top_public: int = 8,
    top_pending: int = 6,
    mmr_lambda: Optional[float] = None,
) -> Dict[str, Any]:
    """End-to-end provincial dynamic recommendation with strict pool isolation & step attention."""
    if not feedback_events and not boost_terms:
        return {
            "model_mode": "cold_start_balanced_explorer",
            "event_count": 0,
            "top_terms": [],
            "step_attentions": [],
            "public_recs": cold_start_recommend(index, pool="verified_public", province_code=province_code, top_k=top_public),
            "pending_recs": cold_start_recommend(index, pool="pending_lead", province_code=province_code, top_k=top_pending),
        }
    encoded = encode_temporal_attention(feedback_events, index, boost_terms=boost_terms)
    excl = encoded["seen_codes"] | encoded["dismissed_codes"]
    pub_recs = index.retrieve(
        pool="verified_public",
        term_weights=encoded["term_weights"],
        segment_weights=encoded["segment_weights"],
        district_weights=encoded["district_weights"],
        exclude_codes=excl,
        province_code=province_code,
        top_k=top_public,
        mmr_lambda=mmr_lambda,
    )
    pend_recs = index.retrieve(
        pool="pending_lead",
        term_weights=encoded["term_weights"],
        segment_weights=encoded["segment_weights"],
        district_weights=encoded["district_weights"],
        exclude_codes=excl,
        province_code=province_code,
        top_k=top_pending,
        mmr_lambda=mmr_lambda,
    )
    return {
        "model_mode": "whitebox_gated_temporal_attention_bm25",
        "event_count": len(encoded["step_attentions"]),
        "top_terms": encoded["top_terms"],
        "step_attentions": encoded["step_attentions"],
        "public_recs": pub_recs,
        "pending_recs": pend_recs,
    }


def evaluate_recommender_replay(
    index: ProvincialCandidateIndex,
    sessions: Sequence[Dict[str, Any]],
    *,
    top_k: int = 6,
    mmr_lambda: float = 0.7,
) -> Dict[str, Any]:
    """Quantitative offline replay metrics: NDCG@K, HitRate@K, Intra-List Diversity & Pool Isolation."""
    if not sessions:
        return {"sessions": 0, "hit_rate_at_k": 0.0, "ndcg_at_k": 0.0, "avg_ild": 0.0, "pool_isolation_ok": True}
    pub_codes = {cc for cc, d in index._docs.items() if d["pool"] == "verified_public"}
    hits = 0
    ndcgs: List[float] = []
    ilds: List[float] = []
    pool_ok = True
    for sess in sessions:
        target_segs = set(sess.get("target_segments") or ())
        out = recommend_provincial_dynamic(
            sess.get("history") or [],
            index,
            boost_terms=sess.get("boost_terms"),
            province_code=sess.get("province_code"),
            top_public=top_k,
            top_pending=top_k,
            mmr_lambda=mmr_lambda,
        )
        if any(r["credit_code"] in pub_codes for r in out["pending_recs"]):
            pool_ok = False
        recs = out["public_recs"][:top_k]
        rels = [1.0 if r["segment_code"] in target_segs else 0.0 for r in recs]
        if any(rels):
            hits += 1
        dcg = sum(rel / math.log2(i + 2) for i, rel in enumerate(rels))
        idcg = sum(1.0 / math.log2(i + 2) for i in range(min(len(rels), max(1, int(sum(rels))))))
        ndcgs.append(dcg / idcg if idcg > 0 else 0.0)
        # Intra-List Diversity over (segment_code, district) pairs
        if len(recs) >= 2:
            pairs = 0
            dissim = 0.0
            for i in range(len(recs)):
                for j in range(i + 1, len(recs)):
                    pairs += 1
                    d_seg = 0.6 if recs[i]["segment_code"] != recs[j]["segment_code"] else 0.0
                    d_dist = 0.4 if recs[i]["district"] != recs[j]["district"] else 0.0
                    dissim += d_seg + d_dist
            ilds.append(dissim / max(1, pairs))
        else:
            ilds.append(0.0)
    n_s = len(sessions)
    return {
        "sessions": n_s,
        "hit_rate_at_k": round(hits / float(n_s), 4),
        "ndcg_at_k": round(sum(ndcgs) / float(n_s), 4),
        "avg_ild": round(sum(ilds) / float(n_s), 4),
        "pool_isolation_ok": pool_ok,
    }
