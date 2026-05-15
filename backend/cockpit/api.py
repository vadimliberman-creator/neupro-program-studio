"""Program Cockpit API — read endpoints + the bridge promote endpoint."""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from cockpit.models import (
    Discipline, Milestone, Dependency, Risk, KpiSnapshot, PipelineRun,
)
from cockpit.risk_rules import auto_risks_from_run, update_kpi_snapshot
from cockpit.schemas import (
    DisciplineOut, MilestoneOut, DependencyOut, RiskOut, KpiSnapshotOut,
    PipelineRunOut, ProgramSummary,
)
from database import get_db
from pipeline.job_registry import pipeline_jobs
from pipeline.npu_cost_model import NPU_PROFILES
from seed_loader import get_program_meta

router = APIRouter()


def _milestone_to_out(m: Milestone) -> MilestoneOut:
    return MilestoneOut(
        id=m.id,
        discipline_id=m.discipline_id,
        discipline_key=m.discipline.key if m.discipline else "",
        discipline_color=m.discipline.color if m.discipline else "",
        name=m.name,
        start_date=m.start_date,
        end_date=m.end_date,
        status=m.status,
        percent_complete=m.percent_complete,
        owner=m.owner,
        notes=m.notes,
    )


def _risk_to_out(r: Risk) -> RiskOut:
    return RiskOut(
        id=r.id,
        title=r.title,
        description=r.description,
        discipline_id=r.discipline_id,
        discipline_key=r.discipline.key if r.discipline else None,
        likelihood=r.likelihood,
        impact=r.impact,
        severity=r.severity,
        status=r.status,
        mitigation=r.mitigation,
        owner=r.owner,
        source=r.source,
        linked_pipeline_run_id=r.linked_pipeline_run_id,
        created_at=r.created_at,
    )


@router.get("/disciplines", response_model=list[DisciplineOut])
def list_disciplines(db: Session = Depends(get_db)):
    return db.query(Discipline).order_by(Discipline.sort_order).all()


@router.get("/milestones", response_model=list[MilestoneOut])
def list_milestones(db: Session = Depends(get_db)):
    rows = (
        db.query(Milestone)
        .join(Discipline)
        .order_by(Discipline.sort_order, Milestone.start_date)
        .all()
    )
    return [_milestone_to_out(m) for m in rows]


@router.get("/dependencies", response_model=list[DependencyOut])
def list_dependencies(db: Session = Depends(get_db)):
    return db.query(Dependency).all()


@router.get("/risks", response_model=list[RiskOut])
def list_risks(db: Session = Depends(get_db)):
    rows = db.query(Risk).order_by(Risk.created_at.desc()).all()
    return [_risk_to_out(r) for r in rows]


@router.get("/kpis", response_model=list[KpiSnapshotOut])
def list_kpis(db: Session = Depends(get_db)):
    return (
        db.query(KpiSnapshot)
        .order_by(KpiSnapshot.snapshot_date.asc())
        .all()
    )


@router.get("/pipeline-runs", response_model=list[PipelineRunOut])
def list_pipeline_runs(db: Session = Depends(get_db)):
    return (
        db.query(PipelineRun)
        .order_by(PipelineRun.created_at.desc())
        .limit(50).all()
    )


@router.post("/promote/{job_id}")
def promote_pipeline_run(job_id: str, db: Session = Depends(get_db)):
    """**The bridge.** Persist a finished Deployment Lab pipeline run as a
    ``PipelineRun`` row, generate candidate auto-risks from its result, and
    refresh today's KPI snapshot."""
    job = pipeline_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or expired.")
    if job.status != "done" or not job.result:
        raise HTTPException(status_code=400, detail=f"Job not finished (status: {job.status})")

    r = job.result
    cf = r.get("cost_fp32", {})
    ci = r.get("cost_int8", {})
    quant = r.get("quantization", {})
    profile = NPU_PROFILES.get(r.get("npu_profile_id", ""))
    profile_name = profile.name if profile else r.get("npu_profile_id", "")

    fp32_lat = float(cf.get("total_latency_us", 0.0) or 0.0)
    int8_lat = float(ci.get("total_latency_us", 0.0) or 0.0)
    speedup = (fp32_lat / int8_lat) if int8_lat > 0 else 0.0

    run = PipelineRun(
        job_id=job_id,
        model_id=r.get("model_id", ""),
        model_name=r.get("model_name", ""),
        npu_profile_id=r.get("npu_profile_id", ""),
        npu_profile_name=profile_name,
        total_latency_us_fp32=fp32_lat,
        total_latency_us_int8=int8_lat,
        avg_utilization_int8=float(ci.get("avg_utilization", 0.0) or 0.0),
        effective_tops_int8=float(ci.get("effective_tops", 0.0) or 0.0),
        output_cosine_similarity=float(quant.get("output_cosine_similarity", 0.0) or 0.0),
        output_relative_l2_error=float(quant.get("output_relative_l2_error", 0.0) or 0.0),
        quant_size_reduction_pct=float(quant.get("size_reduction_pct", 0.0) or 0.0),
        speedup_int8_vs_fp32=speedup,
        promoted=True,
        promoted_at=datetime.utcnow(),
    )
    db.add(run)
    db.flush()

    risks = auto_risks_from_run(db, run, r)
    snap = update_kpi_snapshot(db)
    db.commit()

    db.refresh(run)
    for risk in risks:
        db.refresh(risk)

    return {
        "pipeline_run": PipelineRunOut.model_validate(run),
        "auto_risks": [_risk_to_out(r) for r in risks],
        "kpi_snapshot": KpiSnapshotOut.model_validate(snap),
    }


@router.get("/program", response_model=ProgramSummary)
def program_summary(db: Session = Depends(get_db)):
    meta = get_program_meta()
    milestones = db.query(Milestone).all()
    risks = db.query(Risk).filter(Risk.status != "closed").all()
    latest_kpi = (
        db.query(KpiSnapshot).order_by(KpiSnapshot.snapshot_date.desc()).first()
    )
    return ProgramSummary(
        program_name=meta["name"],
        target_date=meta["target_date"],
        milestone_count=len(milestones),
        on_track=sum(1 for m in milestones if m.status == "in_progress"),
        at_risk=sum(1 for m in milestones if m.status == "at_risk"),
        blocked=sum(1 for m in milestones if m.status == "blocked"),
        done=sum(1 for m in milestones if m.status == "done"),
        open_risks=len(risks),
        high_severity_risks=sum(1 for r in risks if r.severity >= 12),
        latest_kpi=KpiSnapshotOut.model_validate(latest_kpi) if latest_kpi else None,
    )
