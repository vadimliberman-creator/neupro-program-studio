"""Pydantic response models for the Program Cockpit API."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class DisciplineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    key: str
    name: str
    color: str
    sort_order: int


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    discipline_id: int
    discipline_key: str = ""
    discipline_color: str = ""
    name: str
    start_date: date
    end_date: date
    status: str
    percent_complete: int
    owner: Optional[str] = None
    notes: Optional[str] = None


class DependencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    from_milestone_id: int
    to_milestone_id: int
    dep_type: str
    lag_days: int


class RiskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    description: Optional[str] = None
    discipline_id: Optional[int] = None
    discipline_key: Optional[str] = None
    likelihood: int
    impact: int
    severity: int
    status: str
    mitigation: Optional[str] = None
    owner: Optional[str] = None
    source: str
    linked_pipeline_run_id: Optional[int] = None
    created_at: datetime


class KpiSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    snapshot_date: date
    schedule_variance_pct: float
    milestones_on_track: int
    milestones_at_risk: int
    open_risks: int
    high_severity_risks: int
    avg_output_fidelity: Optional[float] = None
    avg_npu_utilization: Optional[float] = None
    customer_sat_score: Optional[float] = None
    verification_coverage_pct: Optional[float] = None


class PipelineRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    job_id: str
    model_id: str
    model_name: str
    npu_profile_id: str
    npu_profile_name: str
    total_latency_us_fp32: float
    total_latency_us_int8: float
    avg_utilization_int8: float
    effective_tops_int8: float
    output_cosine_similarity: float
    output_relative_l2_error: float
    quant_size_reduction_pct: float
    speedup_int8_vs_fp32: float
    promoted: bool
    promoted_at: Optional[datetime] = None
    created_at: datetime


class ProgramSummary(BaseModel):
    """The /program endpoint's headline KPIs — derived live from the database."""
    program_name: str
    target_date: date
    milestone_count: int
    on_track: int
    at_risk: int
    blocked: int
    done: int
    open_risks: int
    high_severity_risks: int
    latest_kpi: Optional[KpiSnapshotOut] = None
