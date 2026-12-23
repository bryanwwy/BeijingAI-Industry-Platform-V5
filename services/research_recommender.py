"""Enterprise 360-degree profile builder and researcher-feedback dynamic recommender.

Implements a transparent, white-box online feedback loop inspired by interactive
paper recommendation:
- Researcher clicks (view), stars (star), and tag/segment edits (annotate) update
  recency-decayed keyword, chain-segment, and district weights in real time.
- Recommends unseen high-relevance firms from the verified 224 public cohort AND
  strictly separated pending leads from the 9,881 cross-industry roster.
- Preserves a chronological feedback event stream ready for future multi-period
  sequence modeling (e.g., Attention-LSTM) once multi-quarter panel snapshots accumulate.
"""
import re
from collections import Counter, defaultdict

from services.db_service import checked
from services.llm_tagger import SEGMENT_KEYWORDS
from services.public_sixdim import area_basis
from services.roster import PENDING, area_group

ACTION_WEIGHTS = {"view": 1.0, "star": 2.5, "annotate": 3.0}
RECENCY_DECAY = 0.85

# Curated domain vocabulary aligned with Beijing AI taxonomy (shared with offline JS)
DOMAIN_TERMS = sorted(
    {
        kw
        for meta in SEGMENT_KEYWORDS.values()
        for kw in meta["keywords"]
        if len(kw) >= 2
    }
    | {
        "大模型", "多模态", "智能体", "Agent", "算力", "智算", "芯片", "GPU",
        "推理", "训练", "数据集", "语料", "人形机器人", "具身智能", "自动驾驶",
        "智能座舱", "数字孪生", "工业", "医疗", "教育", "金融", "安全", "视觉",
        "语音", "推荐", "脑机", "量子", "可重构", "端侧", "视频", "代码", "搜索",
    }
)


def extract_terms(row):
    """Extract interpretable domain keywords & researcher tags from a public enterprise."""
    seg_name = SEGMENT_KEYWORDS.get(row.get("segment_code", ""), {}).get("name", "")
    text = f"{row.get('product', '')} {row.get('enterprise_name', '')} {row.get('tags', '')} {seg_name}"
    lower = text.lower()
    hits = [term for term in DOMAIN_TERMS if term.lower() in lower]
    # Also include explicit researcher custom tags (split by ; / ； / space)
    for raw_tag in re.split(r"[;；,\s]+", str(row.get("tags") or "")):
        tag = raw_tag.strip()
        if len(tag) >= 2 and tag not in hits:
            hits.append(tag)
    return hits


def build_enterprise_360(
    credit_code,
    public_rows,
    sixdim_map,
    partners,
    roster_data,
    filings_data,
    source_notes_map=None,
):
    """Build a strictly sourced 360-degree profile for any verified public enterprise."""
    cc = checked(credit_code)
    by_code = {r["credit_code"]: r for r in public_rows}
    if cc not in by_code:
        raise KeyError(f"公开库中不存在信用代码 {cc}")
    row = by_code[cc]

    # 1. All official SRDI roster batch appearances for this credit_code
    roster_history = []
    batches = roster_data.get("batches", [])
    for b, n, name, code, dist, status in roster_data.get("rows", []):
        if code == cc:
            meta = batches[b - 1]
            roster_history.append(
                dict(
                    batch=b,
                    title=meta["title"],
                    day=meta["day"],
                    serial=n,
                    area_type=meta["area"],
                    area=dist,
                    name=name,
                    status=status,
                    url=meta["url"],
                )
            )

    # 2. All Beijing CAC generative AI filing events matching exact legal name
    filing_events = []
    annex = filings_data.get("annex", [])
    for doc_i, page, serial, kind, prod, org, no, date in filings_data.get("events", []):
        if org == row["enterprise_name"]:
            filing_events.append(
                dict(
                    annex=doc_i,
                    page=page,
                    serial=serial,
                    kind=kind,
                    product=prod,
                    service_no=no,
                    date=date,
                    url=annex[doc_i - 1]["url"] + "#page=" + str(page),
                )
            )

    # 3. Verified public partnerships touching this enterprise
    related_partners = [
        dict(
            partner_code=p["right"] if p["left"] == cc else p["left"],
            partner_name=p["right_name"] if p["left"] == cc else p["left_name"],
            date=p["date"],
            category=p["category"],
            detail=p["detail"],
            source=p["source"],
        )
        for p in partners
        if p["left"] == cc or p["right"] == cc
    ]

    # 4. Sample-internal peer context (explicitly NOT city-wide market share)
    same_segment = sum(1 for r in public_rows if r["segment_code"] == row["segment_code"])
    same_district = sum(1 for r in public_rows if r["district"] == row["district"])
    same_cell = sum(
        1
        for r in public_rows
        if r["segment_code"] == row["segment_code"] and r["district"] == row["district"]
    )

    seg_meta = SEGMENT_KEYWORDS[row["segment_code"]]
    return dict(
        credit_code=cc,
        enterprise_name=row["enterprise_name"],
        district=row["district"],
        area_basis=area_basis(row),
        segment_code=row["segment_code"],
        segment_name=seg_meta["name"],
        chain_layer=seg_meta["layer"],
        product=row["product"],
        qualifications=list(row["qualifications"]),
        identity_basis=row["identity_basis"],
        proof_kind=row["proof_kind"],
        period=row["period"],
        note=row["note"],
        source=row["source"],
        registration=row.get("registration"),
        extra=row.get("extra"),
        proof_url=row["proof_url"],
        proof_locator=row["proof_locator"],
        tags=row.get("tags", ""),
        terms=extract_terms(row),
        sixdim=sixdim_map.get(cc),
        source_note=(source_notes_map or {}).get(cc),
        roster_history=roster_history,
        filing_events=filing_events,
        partnerships=related_partners,
        peer_context=dict(
            sample_total=len(public_rows),
            same_segment=same_segment,
            same_district=same_district,
            same_cell=same_cell,
        ),
    )


def compute_dynamic_recommendations(
    events,
    public_rows,
    roster_data,
    sixdim_map,
    partners,
    boost_terms=None,
    top_k=6,
    pending_k=5,
):
    """Compute white-box dynamic keyword weights & recommendations from researcher feedback.

    events: chronological list of dicts {credit_code, action ('view'|'star'|'annotate'), tags (optional)}.
    boost_terms: optional explicit researcher keywords to prioritize.
    """
    by_code = {r["credit_code"]: r for r in public_rows}
    kw_scores = defaultdict(float)
    seg_scores = defaultdict(float)
    dist_scores = defaultdict(float)
    seen_codes = set()
    partner_neighbors = defaultdict(set)
    for p in partners:
        partner_neighbors[p["left"]].add(p["right"])
        partner_neighbors[p["right"]].add(p["left"])

    valid_events = []
    for ev in events or []:
        cc = str(ev.get("credit_code") or "").strip().upper()
        action = ev.get("action", "view")
        if cc in by_code and action in ACTION_WEIGHTS:
            valid_events.append((cc, action, str(ev.get("tags") or "")))

    n_ev = len(valid_events)
    for idx, (cc, action, ev_tags) in enumerate(valid_events):
        decay = RECENCY_DECAY ** (n_ev - 1 - idx)
        w = ACTION_WEIGHTS[action] * decay
        row = by_code[cc]
        seen_codes.add(cc)
        seg_scores[row["segment_code"]] += w
        dist_scores[row["district"]] += w
        terms = extract_terms(row)
        for t in re.split(r"[;；,\s]+", ev_tags):
            t = t.strip()
            if len(t) >= 2 and t not in terms:
                terms.append(t)
        for term in terms:
            kw_scores[term] += w

    for raw in boost_terms or []:
        term = str(raw).strip()
        if len(term) >= 2:
            kw_scores[term] += 3.5

    def normalize(d):
        total = sum(d.values())
        if total <= 0:
            return {}
        return {k: round(v / total, 4) for k, v in sorted(d.items(), key=lambda x: (-x[1], x[0]))}

    kw_norm = normalize(kw_scores)
    seg_norm = normalize(seg_scores)
    dist_norm = normalize(dist_scores)
    top_keywords = list(kw_norm.items())[:12]

    # If no feedback yet, provide an interpretable cold-start ranking (six-dim & partner hubs)
    has_feedback = bool(kw_norm or seg_norm or dist_norm)
    public_recs = []
    for row in public_rows:
        cc = row["credit_code"]
        if cc in seen_codes:
            continue
        reasons = []
        if not has_feedback:
            score = 0.0
            if cc in sixdim_map:
                score += 0.50
                reasons.append("含六维实证档案")
            if partner_neighbors.get(cc):
                score += 0.30
                reasons.append(f"关联 {len(partner_neighbors[cc])} 项公开合作")
            if "专精特新“小巨人”企业" in row["qualifications"]:
                score += 0.20
                reasons.append("专精特新“小巨人”")
            if score <= 0:
                continue
        else:
            terms = extract_terms(row)
            matched_kw = [t for t in terms if t in kw_norm]
            # Also substring-match boosted/high-weight keywords directly against product & name
            haystack = f"{row['product']} {row['enterprise_name']} {row.get('tags','')}".lower()
            for k in kw_norm:
                if k not in matched_kw and k.lower() in haystack:
                    matched_kw.append(k)
            matched_kw.sort(key=lambda k: (-kw_norm[k], k))
            kw_sim = min(1.0, sum(kw_norm[k] for k in matched_kw) * 2.5)
            seg_sim = seg_norm.get(row["segment_code"], 0.0)
            dist_sim = dist_norm.get(row["district"], 0.0)
            eco_bonus = 0.0
            linked_seen = partner_neighbors.get(cc, set()) & seen_codes
            if linked_seen:
                eco_bonus += 0.8
                reasons.append("与你关注企业存在实名公开合作")
            if cc in sixdim_map:
                eco_bonus = min(1.0, eco_bonus + 0.3)
                reasons.append("含六维实证档案")
            score = 0.45 * kw_sim + 0.30 * seg_sim + 0.15 * dist_sim + 0.10 * eco_bonus
            if matched_kw:
                reasons.insert(0, "命中动态词：" + "、".join(matched_kw[:3]))
            if seg_sim > 0:
                reasons.append("同关注环节：" + SEGMENT_KEYWORDS[row["segment_code"]]["name"])
            if dist_sim > 0:
                reasons.append("同关注区域：" + row["district"])
            if score <= 0.01:
                continue

        public_recs.append(
            dict(
                credit_code=cc,
                enterprise_name=row["enterprise_name"],
                district=row["district"],
                segment_code=row["segment_code"],
                segment_name=SEGMENT_KEYWORDS[row["segment_code"]]["name"],
                product=row["product"],
                proof_kind=row["proof_kind"],
                has_sixdim=cc in sixdim_map,
                score=round(score, 3),
                reasons=reasons,
            )
        )

    public_recs.sort(key=lambda x: (-x["score"], x["credit_code"]))

    # Strictly isolated pending leads from the 9,881 cross-industry roster
    pending_recs = []
    if has_feedback and kw_norm:
        seen_pending = set()
        batches = roster_data.get("batches", [])
        top_kw_list = [k for k, _ in top_keywords[:8]]
        for b, n, name, code, area, status in roster_data.get("rows", []):
            if status != PENDING or code in seen_pending:
                continue
            name_low = name.lower()
            hits = [k for k in top_kw_list if k.lower() in name_low]
            if not hits:
                continue
            seen_pending.add(code)
            grouped = area_group(area)
            d_sim = dist_norm.get(grouped, 0.0)
            k_sim = min(1.0, sum(kw_norm[k] for k in hits) * 2.5)
            sc = round(0.75 * k_sim + 0.25 * d_sim, 3)
            meta = batches[b - 1]
            reasons = ["企业名命中关注词：" + "、".join(hits[:3])]
            if d_sim > 0:
                reasons.append("同关注区域：" + grouped)
            reasons.append("待核线索：未验证 AI 产品原文，严禁自动入库")
            pending_recs.append(
                dict(
                    credit_code=code,
                    enterprise_name=name,
                    district=grouped,
                    batch_title=meta["title"],
                    serial=n,
                    area_type=meta["area"],
                    status=PENDING,
                    score=sc,
                    reasons=reasons,
                )
            )
        pending_recs.sort(key=lambda x: (-x["score"], x["credit_code"]))

    return dict(
        feedback_count=n_ev,
        has_feedback=has_feedback,
        keyword_weights=top_keywords,
        segment_weights=list(seg_norm.items())[:6],
        district_weights=list(dist_norm.items())[:6],
        public_recs=public_recs[:top_k],
        pending_recs=pending_recs[:pending_k],
    )
