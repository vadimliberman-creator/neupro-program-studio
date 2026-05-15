"""Translate a Deployment Lab pipeline result into program-cockpit signals.

This is the **bridge**: when the user promotes a pipeline run, we (a) persist a
``PipelineRun`` row, (b) generate one or more candidate ``Risk`` records using
the rules below, and (c) update a fresh ``KpiSnapshot`` so quality metrics on the
KPI dashboard are driven by real model analysis.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from cockpit.models import Discipline, KpiSnapshot, Milestone, PipelineRun, Risk

# Thresholds (illustrative, tunable) ----------------------------------------
ACCURACY_REL_ERR_BUDGET = 0.20      # relative L2 error above this -> compiler/quality risk
LOW_UTILIZATION_THRESHOLD = 0.20    # avg INT8 util below this -> memory-bound/scheduler risk
SLOW_LATENCY_VS_BUDGET_US = 2000.0  # int8 latency above this on NeuPro-M -> firmware/SDK risk


def _disc_by_key(db: Session, key: str) -> Discipline | None:
    return db.query(Discipline).filter(Discipline.key == key).first()


def auto_risks_from_run(
    db: Session, run: PipelineRun, raw_result: dict[str, Any],
) -> list[Risk]:
    """Generate (and persist) candidate risks derived from a pipeline result.

    Idempotent w.r.t. a single run: existing auto-risks for this run are removed
    first so re-promotion produces a clean set.
    """
    # Clear existing auto-risks for this run (re-promote = clean slate).
    db.query(Risk).filter(
        Risk.linked_pipeline_run_id == run.id,
        Risk.source == "auto_from_pipeline",
    ).delete(synchronize_session=False)

    risks: list[Risk] = []
    cf = raw_result.get("cost_fp32", {})
    ci = raw_result.get("cost_int8", {})
    quant = raw_result.get("quantization", {})

    # --- 1. Output fidelity below budget -> Graph Compiler risk ---
    rel_err = float(quant.get("output_relative_l2_error", 0.0) or 0.0)
    if rel_err > ACCURACY_REL_ERR_BUDGET:
        risks.append(Risk(
            title=f"INT8 output fidelity regression on {run.model_name}",
            description=(
                f"Relative L2 error {rel_err:.3f} exceeds budget "
                f"{ACCURACY_REL_ERR_BUDGET:.2f}. Static-quant calibration may need "
                f"more representative data, or selective layer exclusion."
            ),
            discipline_id=getattr(_disc_by_key(db, "compiler"), "id", None),
            likelihood=4,
            impact=4,
            status="open",
            mitigation=(
                "Investigate calibration set composition; consider per-channel "
                "weight quantization for sensitive layers; profile which layers "
                "contribute most to the error."
            ),
            owner="Graph Compiler lead",
            source="auto_from_pipeline",
            linked_pipeline_run_id=run.id,
        ))

    # --- 2. Low NPU utilization -> Compiler scheduler / Firmware risk ---
    util = float(ci.get("avg_utilization", 0.0) or 0.0)
    mem_bound = int(ci.get("memory_bound_layers", 0) or 0)
    total_layers = mem_bound + int(ci.get("compute_bound_layers", 0) or 0)
    if util < LOW_UTILIZATION_THRESHOLD and total_layers > 0:
        risks.append(Risk(
            title=f"NPU utilization on {run.model_name} below target ({util * 100:.1f}%)",
            description=(
                f"{mem_bound} of {total_layers} compute layers are memory-bound on "
                f"the {run.npu_profile_name} target. Scheduler / fusion may not be "
                f"keeping enough state on-chip."
            ),
            discipline_id=getattr(_disc_by_key(db, "compiler"), "id", None),
            likelihood=4,
            impact=3,
            status="open",
            mitigation=(
                "Explore tile-size / fusion choices for memory-bound layers; check "
                "whether the firmware DMA interleaves weight prefetch with compute."
            ),
            owner="Graph Compiler / Firmware",
            source="auto_from_pipeline",
            linked_pipeline_run_id=run.id,
        ))

    # --- 3. INT8 modeled latency above budget -> Firmware / SDK risk ---
    int8_lat = float(ci.get("total_latency_us", 0.0) or 0.0)
    if int8_lat > SLOW_LATENCY_VS_BUDGET_US:
        risks.append(Risk(
            title=f"{run.model_name} INT8 latency above target ({int8_lat:.0f}µs)",
            description=(
                f"Modeled INT8 latency on {run.npu_profile_name} is {int8_lat:.0f}µs, "
                f"above the {SLOW_LATENCY_VS_BUDGET_US:.0f}µs frame-budget for the lead "
                f"customer use case."
            ),
            discipline_id=getattr(_disc_by_key(db, "firmware"), "id", None),
            likelihood=3,
            impact=4,
            status="open",
            mitigation=(
                "Profile slowest layers in the Layer Profiler; consider a smaller NPU "
                "profile (Nano-class) or escalating to the customer for budget review."
            ),
            owner="Firmware / Customer Engineering",
            source="auto_from_pipeline",
            linked_pipeline_run_id=run.id,
        ))

    for r in risks:
        db.add(r)
    db.flush()
    return risks


def update_kpi_snapshot(db: Session, today: date | None = None) -> KpiSnapshot:
    """Recompute today's KpiSnapshot quality columns from recent promoted runs."""
    today = today or date.today()
    runs = (
        db.query(PipelineRun)
        .filter(PipelineRun.promoted == True)  # noqa: E712
        .order_by(PipelineRun.created_at.desc())
        .limit(5).all()
    )
    avg_fid = (sum(r.output_cosine_similarity for r in runs) / len(runs)) if runs else None
    avg_util = (sum(r.avg_utilization_int8 for r in runs) / len(runs)) if runs else None

    milestones = db.query(Milestone).all()
    open_risks = db.query(Risk).filter(Risk.status != "closed").all()

    existing = (
        db.query(KpiSnapshot).filter(KpiSnapshot.snapshot_date == today).first()
    )
    if existing is None:
        # Brand-new snapshot: carry forward yesterday's non-quality numbers.
        prev = (
            db.query(KpiSnapshot)
            .filter(KpiSnapshot.snapshot_date < today)
            .order_by(KpiSnapshot.snapshot_date.desc()).first()
        )
        snap = KpiSnapshot(
            snapshot_date=today,
            schedule_variance_pct=prev.schedule_variance_pct if prev else 0.0,
            verification_coverage_pct=prev.verification_coverage_pct if prev else None,
            customer_sat_score=prev.customer_sat_score if prev else None,
        )
        db.add(snap)
    else:
        snap = existing  # preserve its existing schedule/coverage/csat

    # Always refresh live counts + quality from the latest data.
    snap.milestones_on_track = sum(1 for m in milestones if m.status == "in_progress")
    snap.milestones_at_risk = sum(1 for m in milestones if m.status == "at_risk")
    snap.open_risks = len(open_risks)
    snap.high_severity_risks = sum(1 for r in open_risks if r.severity >= 12)
    snap.avg_output_fidelity = avg_fid
    snap.avg_npu_utilization = avg_util

    db.flush()
    return snap
