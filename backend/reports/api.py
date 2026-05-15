"""Reports API — generates the executive status PDF."""
from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ai.risk_analyst import analyze_program
from config import settings
from database import get_db
from reports.status_report import build_status_report

logger = logging.getLogger("neupro.reports.api")
router = APIRouter()

# Same opaque-id + TTL pattern as the pipeline job registry — caller never sees a path.
_REPORTS: dict[str, dict] = {}
REPORT_TTL_SECONDS = 60 * 60


def _gc_reports() -> None:
    now = time.time()
    expired = [rid for rid, m in _REPORTS.items() if now - m["created"] > REPORT_TTL_SECONDS]
    for rid in expired:
        meta = _REPORTS.pop(rid, None)
        if meta:
            try:
                Path(meta["path"]).unlink(missing_ok=True)
            except Exception:
                pass


@router.post("/status")
def generate_status_report(
    include_ai: bool = True,
    db: Session = Depends(get_db),
):
    """Generate the executive program status PDF and return a download id.

    If ``include_ai`` and ``ANTHROPIC_API_KEY`` is set, the report includes the
    AI Program Risk Analyst narrative; otherwise the AI section is skipped
    silently.
    """
    _gc_reports()
    rid = uuid.uuid4().hex
    out_path = settings.reports_dir / f"status_{rid}.pdf"

    ai_narrative = None
    if include_ai and settings.has_anthropic_key:
        try:
            ai_narrative = analyze_program(db)
        except Exception as exc:
            logger.warning("AI narrative skipped (%s)", exc)

    try:
        build_status_report(db, out_path, ai_narrative=ai_narrative)
    except Exception as exc:
        logger.exception("status report generation failed")
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {exc}")

    _REPORTS[rid] = {"path": str(out_path), "created": time.time()}
    return {
        "report_id": rid,
        "ai_narrative_included": ai_narrative is not None,
        "download_url": f"/api/reports/download/{rid}",
    }


@router.get("/download/{report_id}")
def download_report(report_id: str):
    """Securely download a generated report by its opaque id."""
    _gc_reports()
    if not report_id.isalnum() or len(report_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid report id.")
    meta = _REPORTS.get(report_id)
    if not meta:
        raise HTTPException(status_code=404, detail="Report not found or expired.")
    real_root = Path(settings.reports_dir).resolve()
    real_path = Path(meta["path"]).resolve()
    if real_root not in real_path.parents and real_root != real_path.parent:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not real_path.is_file():
        raise HTTPException(status_code=404, detail="Report not found.")
    return FileResponse(
        str(real_path),
        media_type="application/pdf",
        filename="NeuPro-X_Program_Status.pdf",
    )
