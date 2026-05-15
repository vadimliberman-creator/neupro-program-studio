"""Program Cockpit domain model — the cross-discipline NPU R&D program."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, ForeignKey, Boolean, Text,
)
from sqlalchemy.orm import relationship

from database import Base


# ── Lookup table ──────────────────────────────────────────────────────────
class Discipline(Base):
    """An R&D discipline that owns a stream of milestones (RTL, Verification,
    Firmware, Graph Compiler, SDK, Customer Enablement, Model Zoo)."""

    __tablename__ = "disciplines"

    id = Column(Integer, primary_key=True)
    key = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(64), nullable=False)
    color = Column(String(16), nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)

    milestones = relationship("Milestone", back_populates="discipline")
    risks = relationship("Risk", back_populates="discipline")


# ── Schedule ──────────────────────────────────────────────────────────────
class Milestone(Base):
    """A scheduled deliverable owned by exactly one discipline."""

    __tablename__ = "milestones"

    id = Column(Integer, primary_key=True)
    discipline_id = Column(Integer, ForeignKey("disciplines.id"), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, default="not_started")
    # not_started | in_progress | at_risk | done | blocked
    percent_complete = Column(Integer, nullable=False, default=0)
    owner = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)

    discipline = relationship("Discipline", back_populates="milestones")
    outgoing_deps = relationship(
        "Dependency", foreign_keys="Dependency.from_milestone_id",
        back_populates="from_milestone",
    )
    incoming_deps = relationship(
        "Dependency", foreign_keys="Dependency.to_milestone_id",
        back_populates="to_milestone",
    )


class Dependency(Base):
    """Cross-discipline dependency between milestones."""

    __tablename__ = "dependencies"

    id = Column(Integer, primary_key=True)
    from_milestone_id = Column(Integer, ForeignKey("milestones.id"), nullable=False, index=True)
    to_milestone_id = Column(Integer, ForeignKey("milestones.id"), nullable=False, index=True)
    dep_type = Column(String(8), nullable=False, default="FS")     # FS | SS | FF
    lag_days = Column(Integer, nullable=False, default=0)

    from_milestone = relationship("Milestone", foreign_keys=[from_milestone_id],
                                  back_populates="outgoing_deps")
    to_milestone = relationship("Milestone", foreign_keys=[to_milestone_id],
                                back_populates="incoming_deps")


# ── Risk register ─────────────────────────────────────────────────────────
class Risk(Base):
    """A program risk. Sources: manual / auto_from_pipeline (the bridge)."""

    __tablename__ = "risks"

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    discipline_id = Column(Integer, ForeignKey("disciplines.id"), nullable=True, index=True)
    likelihood = Column(Integer, nullable=False, default=3)        # 1..5
    impact = Column(Integer, nullable=False, default=3)            # 1..5
    status = Column(String(20), nullable=False, default="open")    # open | mitigating | closed
    mitigation = Column(Text, nullable=True)
    owner = Column(String(64), nullable=True)
    source = Column(String(24), nullable=False, default="manual")  # manual | auto_from_pipeline
    linked_pipeline_run_id = Column(Integer, ForeignKey("pipeline_runs.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    discipline = relationship("Discipline", back_populates="risks")
    pipeline_run = relationship("PipelineRun", back_populates="risks")

    @property
    def severity(self) -> int:
        return self.likelihood * self.impact


# ── KPIs ──────────────────────────────────────────────────────────────────
class KpiSnapshot(Base):
    """A point-in-time program KPI snapshot — the trend chart data points."""

    __tablename__ = "kpi_snapshots"

    id = Column(Integer, primary_key=True)
    snapshot_date = Column(Date, nullable=False, unique=True)
    schedule_variance_pct = Column(Float, nullable=False, default=0.0)
    milestones_on_track = Column(Integer, nullable=False, default=0)
    milestones_at_risk = Column(Integer, nullable=False, default=0)
    open_risks = Column(Integer, nullable=False, default=0)
    high_severity_risks = Column(Integer, nullable=False, default=0)
    avg_output_fidelity = Column(Float, nullable=True)        # cosine sim from recent runs
    avg_npu_utilization = Column(Float, nullable=True)        # 0..1 from recent runs
    customer_sat_score = Column(Float, nullable=True)         # 0..10
    verification_coverage_pct = Column(Float, nullable=True)  # 0..100


# ── Pipeline runs ────────────────────────────────────────────────────────
class PipelineRun(Base):
    """A persisted Deployment Lab pipeline result, captured at promotion time."""

    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True)
    job_id = Column(String(64), nullable=False, index=True)
    model_id = Column(String(64), nullable=False)
    model_name = Column(String(96), nullable=False)
    npu_profile_id = Column(String(32), nullable=False)
    npu_profile_name = Column(String(96), nullable=False)
    total_latency_us_fp32 = Column(Float, nullable=False)
    total_latency_us_int8 = Column(Float, nullable=False)
    avg_utilization_int8 = Column(Float, nullable=False)
    effective_tops_int8 = Column(Float, nullable=False)
    output_cosine_similarity = Column(Float, nullable=False)
    output_relative_l2_error = Column(Float, nullable=False)
    quant_size_reduction_pct = Column(Float, nullable=False)
    speedup_int8_vs_fp32 = Column(Float, nullable=False)
    promoted = Column(Boolean, nullable=False, default=False)
    promoted_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    risks = relationship("Risk", back_populates="pipeline_run")
