"""AI Program Risk Analyst.

Reads the live Cockpit state (program summary, milestones, risks, KPI snapshots,
and the most-recent promoted pipeline runs) and asks Claude to produce a
markdown program risk assessment a TPM can put in front of an exec.

Reuses the orchestrator pattern from the reference project's
``hardware_orchestrator.py`` — single Claude call here, but the structured prompt
treats it as a multi-perspective analyst (schedule + technical quality + customer).
"""
from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from ai.claude_client import call_claude
from cockpit.models import KpiSnapshot, Milestone, PipelineRun, Risk
from seed_loader import get_program_meta

logger = logging.getLogger("neupro.ai.risk_analyst")

_SYSTEM = (
    "You are a senior R&D Technical Project Manager for an edge-AI NPU IP "
    "program (NPU + graph compiler + SDK + customer enablement). You analyze "
    "the program's schedule, risk register, and live quality KPIs (driven by "
    "real model-deployment runs) and produce concise, actionable risk "
    "assessments for the executive team. Wear three hats explicitly: "
    "(1) Schedule Analyst, (2) Technical Quality Analyst, (3) Customer Risk "
    "Analyst. Conclude with a synthesized prioritized action list. "
    "Use professional Markdown with clear sections."
)


def _build_context(db: Session) -> str:
    """Serialize the program state into a Claude-readable summary."""
    meta = get_program_meta()
    milestones = db.query(Milestone).order_by(Milestone.start_date).all()
    risks = db.query(Risk).filter(Risk.status != "closed").order_by(
        (Risk.likelihood * Risk.impact).desc()
    ).all()
    latest_kpi = db.query(KpiSnapshot).order_by(KpiSnapshot.snapshot_date.desc()).first()
    runs = (
        db.query(PipelineRun).filter(PipelineRun.promoted == True)  # noqa: E712
        .order_by(PipelineRun.created_at.desc()).limit(5).all()
    )

    ms_summary = {
        "total": len(milestones),
        "done": sum(1 for m in milestones if m.status == "done"),
        "in_progress": sum(1 for m in milestones if m.status == "in_progress"),
        "at_risk": sum(1 for m in milestones if m.status == "at_risk"),
        "blocked": sum(1 for m in milestones if m.status == "blocked"),
        "not_started": sum(1 for m in milestones if m.status == "not_started"),
    }
    active_or_risky = [
        {
            "discipline": m.discipline.key if m.discipline else None,
            "name": m.name,
            "status": m.status,
            "percent": m.percent_complete,
            "owner": m.owner,
            "end": m.end_date.isoformat(),
            "notes": m.notes,
        }
        for m in milestones
        if m.status in ("in_progress", "at_risk", "blocked")
    ]
    risks_payload = [
        {
            "title": r.title,
            "discipline": r.discipline.key if r.discipline else None,
            "likelihood": r.likelihood, "impact": r.impact, "severity": r.severity,
            "status": r.status, "source": r.source,
            "mitigation": r.mitigation,
        }
        for r in risks[:15]
    ]
    kpi_payload = (
        {
            "date": latest_kpi.snapshot_date.isoformat(),
            "schedule_variance_pct": latest_kpi.schedule_variance_pct,
            "open_risks": latest_kpi.open_risks,
            "high_severity_risks": latest_kpi.high_severity_risks,
            "verification_coverage_pct": latest_kpi.verification_coverage_pct,
            "customer_sat_score": latest_kpi.customer_sat_score,
            "avg_output_fidelity": latest_kpi.avg_output_fidelity,
            "avg_npu_utilization": latest_kpi.avg_npu_utilization,
        }
        if latest_kpi else None
    )
    runs_payload = [
        {
            "model": r.model_name, "npu": r.npu_profile_name,
            "speedup": round(r.speedup_int8_vs_fp32, 2),
            "util_int8": round(r.avg_utilization_int8, 3),
            "fidelity": round(r.output_cosine_similarity, 3),
            "rel_err": round(r.output_relative_l2_error, 3),
        }
        for r in runs
    ]

    return json.dumps({
        "program": {"name": meta["name"], "target_date": meta["target_date"].isoformat()},
        "milestones_summary": ms_summary,
        "active_or_risky_milestones": active_or_risky,
        "open_risks": risks_payload,
        "latest_kpi": kpi_payload,
        "recent_promoted_runs": runs_payload,
    }, indent=2)


def analyze_program(db: Session) -> str:
    """Run the AI Program Risk Analyst over the live cockpit state."""
    ctx = _build_context(db)
    user_text = (
        "Produce a markdown program risk assessment for the executive team. "
        "Use these sections, in order:\n"
        "## Headline\n"
        "## Schedule Risks\n"
        "## Technical Quality Risks\n"
        "## Customer / Delivery Risks\n"
        "## Top Cross-Discipline Conflicts\n"
        "## Prioritized Action List (next 2 weeks)\n\n"
        "Cite specific milestones, risks, and pipeline-run numbers from the "
        "data below. Be direct and specific — name owners and dates where "
        "relevant. Keep the headline to 2 sentences max.\n\n"
        f"```json\n{ctx}\n```"
    )
    return call_claude(_SYSTEM, user_text, max_tokens=2000, temperature=0.25)
