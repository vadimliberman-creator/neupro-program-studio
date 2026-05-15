"""AI analyst endpoints."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ai.deployment_advisor import advise_on_run
from ai.risk_analyst import analyze_program
from config import settings
from database import get_db
from pipeline.job_registry import pipeline_jobs

logger = logging.getLogger("neupro.ai.api")
router = APIRouter()


@router.get("/status")
def ai_status():
    """Whether the Claude analysts are configured and reachable."""
    return {"configured": settings.has_anthropic_key, "model": settings.claude_model}


@router.post("/risk-analyst")
def risk_analyst(db: Session = Depends(get_db)):
    """Run the AI Program Risk Analyst over the live cockpit state."""
    try:
        markdown = analyze_program(db)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"markdown": markdown}


@router.post("/deployment-advisor/{job_id}")
def deployment_advisor(job_id: str):
    """Run the Model Deployment Advisor against a finished pipeline job."""
    job = pipeline_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or expired.")
    if job.status != "done" or not job.result:
        raise HTTPException(status_code=400, detail=f"Job not finished (status: {job.status})")
    try:
        markdown = advise_on_run(job.result)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"markdown": markdown}
