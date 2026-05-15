"""Idempotent startup loader for the seeded NPU program."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from config import settings
from cockpit.models import (
    Discipline, Milestone, Dependency, Risk, KpiSnapshot,
)
from database import SessionLocal

logger = logging.getLogger("neupro.seed")

PROGRAM_NAME_KEY = "program_name"  # stashed on first KpiSnapshot.row notes if needed


def _seed_path() -> Path:
    return settings.seed_dir / "program_seed.json"


def seed_if_empty() -> None:
    """If the disciplines table is empty, load the seeded NPU program."""
    db: Session = SessionLocal()
    try:
        if db.query(Discipline).count() > 0:
            return
        path = _seed_path()
        if not path.is_file():
            logger.warning("seed file not found at %s", path)
            return

        data = json.loads(path.read_text(encoding="utf-8"))

        # Disciplines
        disc_by_key: dict[str, Discipline] = {}
        for d in data["disciplines"]:
            obj = Discipline(
                key=d["key"], name=d["name"], color=d["color"],
                sort_order=d["sort_order"],
            )
            db.add(obj)
            disc_by_key[d["key"]] = obj
        db.flush()

        # Milestones (collect by tag for dependency wiring)
        ms_by_tag: dict[str, Milestone] = {}
        for m in data["milestones"]:
            obj = Milestone(
                discipline_id=disc_by_key[m["discipline"]].id,
                name=m["name"],
                start_date=date.fromisoformat(m["start"]),
                end_date=date.fromisoformat(m["end"]),
                status=m["status"],
                percent_complete=m["percent_complete"],
                owner=m.get("owner"),
                notes=m.get("notes"),
            )
            db.add(obj)
            ms_by_tag[m["tag"]] = obj
        db.flush()

        # Dependencies
        for d in data.get("dependencies", []):
            f = ms_by_tag.get(d["from"])
            t = ms_by_tag.get(d["to"])
            if not (f and t):
                logger.warning("dep references unknown tag(s): %s -> %s", d["from"], d["to"])
                continue
            db.add(Dependency(
                from_milestone_id=f.id, to_milestone_id=t.id,
                dep_type=d.get("type", "FS"), lag_days=d.get("lag", 0),
            ))

        # Risks
        for r in data.get("risks", []):
            disc = disc_by_key.get(r["discipline"]) if r.get("discipline") else None
            db.add(Risk(
                title=r["title"],
                description=r.get("description"),
                discipline_id=disc.id if disc else None,
                likelihood=r["likelihood"],
                impact=r["impact"],
                status=r.get("status", "open"),
                mitigation=r.get("mitigation"),
                owner=r.get("owner"),
                source="manual",
            ))

        # KPI snapshots
        for k in data.get("kpi_snapshots", []):
            db.add(KpiSnapshot(
                snapshot_date=date.fromisoformat(k["snapshot_date"]),
                schedule_variance_pct=k.get("schedule_variance_pct", 0.0),
                milestones_on_track=k.get("milestones_on_track", 0),
                milestones_at_risk=k.get("milestones_at_risk", 0),
                open_risks=k.get("open_risks", 0),
                high_severity_risks=k.get("high_severity_risks", 0),
                avg_output_fidelity=k.get("avg_output_fidelity"),
                avg_npu_utilization=k.get("avg_npu_utilization"),
                customer_sat_score=k.get("customer_sat_score"),
                verification_coverage_pct=k.get("verification_coverage_pct"),
            ))

        db.commit()
        logger.info(
            "seeded %d disciplines, %d milestones, %d dependencies, %d risks, %d KPI snapshots",
            len(data["disciplines"]), len(data["milestones"]),
            len(data.get("dependencies", [])), len(data.get("risks", [])),
            len(data.get("kpi_snapshots", [])),
        )
    except Exception:
        logger.exception("seeding failed")
        db.rollback()
    finally:
        db.close()


def get_program_meta() -> dict:
    """Return the program-level metadata from the seed file."""
    path = _seed_path()
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        prog = data.get("program", {})
        return {
            "name": prog.get("name", "NPU Program"),
            "target_date": date.fromisoformat(prog["target_date"]) if prog.get("target_date") else date.today(),
        }
    return {"name": "NPU Program", "target_date": date.today()}
