"""In-code Actor-Critic governance with dynamic escalating evaluation standards.

Supports two layers:
1. Baseline binary Critic gate (`evaluate_critic`, `record_round`, `summarize_ledger`).
2. Dynamic-Curriculum Actor-Critic Engine (`evaluate_dynamic_critic`,
   `record_dynamic_round`, `summarize_dynamic_ledger`):
   - Evaluates 6 continuous engineering dimensions (functional depth, provincial SLA,
     correctness/parity, security/governance, resilience/chaos, extensibility).
   - Dynamically escalates the acceptance threshold and functional difficulty
     each time Actor beats the current tier:
       Tier 1 (省级准入基线): gate >= 95.0
       Tier 2 (全省高并发与深度治理): gate >= 97.0
       Tier 3 (百万级混沌容错与演进精通): gate >= 98.5
   - Emits concrete `upgrade_directives` driving real functional upgrades across
     all 5 macro rounds × >= 3 micro rounds until Tier-3 mastery is achieved.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Any, Optional, Sequence


@dataclass
class CriticFinding:
    code: str
    severity: str  # "blocker" | "major" | "minor"
    message: str
    metric: Optional[str] = None


@dataclass
class ActorReport:
    actor_name: str
    summary: str
    readiness_score: float
    satisfied: bool
    strengths: List[str] = field(default_factory=list)
    remaining_risks: List[str] = field(default_factory=list)


@dataclass
class RoundRecord:
    macro_round: int
    feature_id: str
    micro_round: int
    timestamp: str
    actor: Dict[str, Any]
    critic_score: float
    critic_passed: bool
    findings: List[Dict[str, Any]]
    metrics: Dict[str, Any]
    decision: str  # "continue" | "accepted"


@dataclass
class DimensionEval:
    dimension: str
    weight: float
    score: float  # 0..100
    evidence: str
    next_tier_directive: str = ""


DYNAMIC_TIERS: Dict[int, Dict[str, Any]] = {
    1: {"label": "T1·省级生产准入", "gate": 95.0, "sla_factor": 1.00},
    2: {"label": "T2·全省深度治理与高并发", "gate": 97.0, "sla_factor": 0.75},
    3: {"label": "T3·百万级混沌容错与演进精通", "gate": 98.5, "sla_factor": 0.55},
}

SEVERITY_PENALTY = {"blocker": 20.0, "major": 10.0, "minor": 4.0}


def evaluate_critic(
    probes: List[Callable[[], tuple[List[CriticFinding], Dict[str, Any]]]],
    pass_threshold: float = 95.0,
) -> tuple[float, bool, List[CriticFinding], Dict[str, Any]]:
    """Run all adversarial Critic probes and compute deterministic score."""
    all_findings: List[CriticFinding] = []
    merged_metrics: Dict[str, Any] = {}
    for probe in probes:
        findings, metrics = probe()
        all_findings.extend(findings)
        merged_metrics.update(metrics)
    penalty = sum(SEVERITY_PENALTY.get(f.severity, 5.0) for f in all_findings)
    score = round(max(0.0, 100.0 - penalty), 2)
    has_blocker = any(f.severity == "blocker" for f in all_findings)
    passed = (not has_blocker) and len(all_findings) == 0 and score >= pass_threshold
    return score, passed, all_findings, merged_metrics


def record_round(
    ledger_path: Path,
    macro_round: int,
    feature_id: str,
    micro_round: int,
    actor_report: ActorReport,
    critic_score: float,
    critic_passed: bool,
    findings: List[CriticFinding],
    metrics: Dict[str, Any],
    min_rounds: int = 3,
) -> RoundRecord:
    """Persist one Actor-Critic micro-round to JSONL ledger."""
    accepted = bool(
        micro_round >= min_rounds
        and critic_passed
        and actor_report.satisfied
        and actor_report.readiness_score >= 95.0
    )
    rec = RoundRecord(
        macro_round=macro_round,
        feature_id=feature_id,
        micro_round=micro_round,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        actor=asdict(actor_report),
        critic_score=critic_score,
        critic_passed=critic_passed,
        findings=[asdict(f) for f in findings],
        metrics=metrics,
        decision="accepted" if accepted else "continue",
    )
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")
    return rec


def summarize_ledger(ledger_path: Path) -> Dict[str, Any]:
    """Summarize Actor-Critic convergence across all macro/micro rounds."""
    if not ledger_path.exists():
        return {"total_records": 0, "macro_rounds": {}, "all_accepted": False}
    records = [
        json.loads(line)
        for line in ledger_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_feature: Dict[str, List[Dict[str, Any]]] = {}
    for rec in records:
        by_feature.setdefault(rec["feature_id"], []).append(rec)
    summary = {}
    for fid, items in by_feature.items():
        items.sort(key=lambda x: x["micro_round"])
        last = items[-1]
        summary[fid] = {
            "macro_round": last["macro_round"],
            "rounds_completed": len(items),
            "first_score": items[0]["critic_score"],
            "final_score": last["critic_score"],
            "actor_satisfied": last["actor"]["satisfied"],
            "decision": last["decision"],
        }
    macro_set = sorted({r["macro_round"] for r in records})
    all_ok = bool(summary) and all(
        v["rounds_completed"] >= 3 and v["decision"] == "accepted"
        for v in summary.values()
    )
    return {
        "total_records": len(records),
        "macro_rounds_covered": macro_set,
        "features": summary,
        "all_accepted": all_ok,
    }


def evaluate_dynamic_critic(
    tier: int,
    dimensions: Sequence[DimensionEval],
    findings: Sequence[CriticFinding] = (),
) -> Dict[str, Any]:
    """Score against the current dynamic tier and escalate rubric when cleared."""
    if tier not in DYNAMIC_TIERS:
        raise ValueError(f"不支持的动态评估等级: {tier}")
    cfg = DYNAMIC_TIERS[tier]
    total_w = sum(d.weight for d in dimensions) or 1.0
    base_score = sum(max(0.0, min(100.0, d.score)) * d.weight for d in dimensions) / total_w
    penalty = sum(SEVERITY_PENALTY.get(f.severity, 4.0) for f in findings)
    final_score = round(max(0.0, min(100.0, base_score - penalty)), 2)
    has_blocker = any(f.severity == "blocker" for f in findings)
    tier_cleared = (not has_blocker) and len(findings) == 0 and final_score >= cfg["gate"]
    next_tier = min(max(DYNAMIC_TIERS.keys()), tier + 1) if tier_cleared else tier
    directives = [d.next_tier_directive for d in dimensions if d.next_tier_directive]
    return {
        "tier": tier,
        "tier_label": cfg["label"],
        "dynamic_gate": cfg["gate"],
        "sla_factor": cfg["sla_factor"],
        "score": final_score,
        "tier_cleared": tier_cleared,
        "next_tier": next_tier,
        "next_gate": DYNAMIC_TIERS[next_tier]["gate"],
        "dimensions": [asdict(d) for d in dimensions],
        "findings": [asdict(f) for f in findings],
        "upgrade_directives": directives,
    }


def record_dynamic_round(
    ledger_path: Path,
    *,
    macro_round: int,
    feature_id: str,
    micro_round: int,
    actor_report: ActorReport,
    eval_result: Dict[str, Any],
    metrics: Dict[str, Any],
    target_tier: int = 3,
) -> Dict[str, Any]:
    """Persist one dynamic-curriculum Actor-Critic round."""
    accepted = bool(
        eval_result["tier"] >= target_tier
        and eval_result["tier_cleared"]
        and micro_round >= 3
        and actor_report.satisfied
        and eval_result["score"] >= DYNAMIC_TIERS[target_tier]["gate"]
    )
    rec = {
        "macro_round": macro_round,
        "feature_id": feature_id,
        "micro_round": micro_round,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tier": eval_result["tier"],
        "tier_label": eval_result["tier_label"],
        "dynamic_gate": eval_result["dynamic_gate"],
        "critic_score": eval_result["score"],
        "tier_cleared": eval_result["tier_cleared"],
        "next_tier": eval_result["next_tier"],
        "next_gate": eval_result["next_gate"],
        "dimensions": eval_result["dimensions"],
        "findings": eval_result["findings"],
        "upgrade_directives": eval_result["upgrade_directives"],
        "actor": asdict(actor_report),
        "metrics": metrics,
        "decision": "accepted" if accepted else "escalate_next_tier",
    }
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def summarize_dynamic_ledger(ledger_path: Path) -> Dict[str, Any]:
    """Summarize dynamic escalating Actor-Critic trajectories across M1–M5."""
    if not ledger_path.exists():
        return {"total_records": 0, "all_above_95": False, "all_mastered": False, "features": {}}
    records = [
        json.loads(line)
        for line in ledger_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    by_feat: Dict[str, List[Dict[str, Any]]] = {}
    for rec in records:
        by_feat.setdefault(rec["feature_id"], []).append(rec)

    summary = {}
    all_above_95 = bool(records)
    for fid, items in by_feat.items():
        items.sort(key=lambda x: x["micro_round"])
        scores = [x["critic_score"] for x in items]
        gates = [x["dynamic_gate"] for x in items]
        tiers = [x["tier"] for x in items]
        if any(s <= 95.0 for s in scores):
            all_above_95 = False
        monotonic = all(b >= a for a, b in zip(scores, scores[1:]))
        escalating_gates = all(b > a for a, b in zip(gates, gates[1:]))
        summary[fid] = {
            "macro_round": items[-1]["macro_round"],
            "rounds": len(items),
            "tiers": tiers,
            "gates": gates,
            "scores": scores,
            "monotonic_gain": monotonic,
            "dynamic_gate_escalated": escalating_gates,
            "actor_satisfied": items[-1]["actor"]["satisfied"],
            "decision": items[-1]["decision"],
        }

    all_mastered = bool(summary) and all(
        v["rounds"] >= 3
        and v["decision"] == "accepted"
        and v["monotonic_gain"]
        and v["dynamic_gate_escalated"]
        for v in summary.values()
    )
    return {
        "total_records": len(records),
        "all_above_95": all_above_95,
        "all_mastered": all_mastered,
        "min_score_across_all_rounds": min((r["critic_score"] for r in records), default=0.0),
        "max_score_across_all_rounds": max((r["critic_score"] for r in records), default=0.0),
        "features": summary,
    }
