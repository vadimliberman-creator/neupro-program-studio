"""Deployment Lab pipeline API.

  GET  /models              — the mini Model Zoo
  GET  /npu-profiles        — illustrative NPU hardware presets
  POST /analyze             — synchronous real graph analysis (quick, no quant)
  POST /run                 — full pipeline as a background job
  GET  /status/{job_id}     — poll a background job
"""
import asyncio
import logging
from dataclasses import asdict

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from pipeline.graph_analyzer import analyze_graph
from pipeline.job_registry import pipeline_jobs
from pipeline.model_loader import MODEL_REGISTRY, get_onnx_path, list_models
from pipeline.npu_cost_model import NPU_PROFILES
from pipeline.runner import run_full_pipeline

logger = logging.getLogger("neupro.pipeline.api")
router = APIRouter()


class AnalyzeRequest(BaseModel):
    model_id: str


class RunRequest(BaseModel):
    model_id: str
    npu_profile_id: str = "m"            # "nano" | "m"


@router.get("/models")
def get_models():
    """The mini Model Zoo — every model and whether its ONNX file is bundled."""
    return {"models": list_models()}


@router.get("/npu-profiles")
def get_npu_profiles():
    """Illustrative NPU hardware presets used by the (modeled) cost model."""
    return {"profiles": [asdict(p) for p in NPU_PROFILES.values()]}


@router.post("/analyze")
def analyze(req: AnalyzeRequest):
    """Synchronous real ONNX graph analysis — op types, shapes, MAC/FLOP counts,
    parameter counts, byte traffic, and the dependency DAG. No quantization."""
    if req.model_id not in MODEL_REGISTRY:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown model '{req.model_id}'. Known: {sorted(MODEL_REGISTRY)}",
        )
    spec = MODEL_REGISTRY[req.model_id]
    try:
        onnx_path = get_onnx_path(req.model_id)
        analysis = analyze_graph(req.model_id, spec.name, onnx_path)
    except Exception as exc:
        logger.exception("graph analysis failed for %s", req.model_id)
        raise HTTPException(status_code=500, detail=f"Graph analysis failed: {exc}")
    return analysis.to_dict()


@router.post("/run")
async def run_pipeline(req: RunRequest):
    """Kick off the full pipeline (graph analysis -> quantization -> profiling ->
    NPU cost model) as a background job. Returns a job id to poll."""
    if req.model_id not in MODEL_REGISTRY:
        raise HTTPException(status_code=404, detail=f"Unknown model '{req.model_id}'")
    if req.npu_profile_id not in NPU_PROFILES:
        raise HTTPException(
            status_code=400,
            detail=f"npu_profile_id must be one of {sorted(NPU_PROFILES)}",
        )

    job = pipeline_jobs.create(
        kind="pipeline",
        meta={"model_id": req.model_id, "npu_profile_id": req.npu_profile_id},
    )
    # Run the CPU-bound pipeline in a worker thread; don't block the event loop.
    asyncio.create_task(
        asyncio.to_thread(
            run_full_pipeline, job, req.model_id, req.npu_profile_id,
        )
    )
    return {"job_id": job.job_id, "status": job.status}


@router.get("/status/{job_id}")
def job_status(job_id: str):
    """Poll a background pipeline job."""
    job = pipeline_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found or expired.")
    return job.to_dict()
