"""End-to-end Deployment Lab pipeline.

Stages, in order:
  1. load          — resolve the ONNX model
  2. parse graph   — REAL: graph_analyzer
  3. quantize      — REAL: ONNX Runtime INT8 quantization
  4. profile       — REAL: ORT CPU latency + per-node timing
  5. cost model    — MODELED: npu_cost_model for FP32 and INT8

The result bundles the real measurements and the modeled NPU mapping together so
the UI can present them side by side.
"""
from __future__ import annotations

import logging

from pipeline.graph_analyzer import analyze_graph
from pipeline.job_registry import Job
from pipeline.model_loader import MODEL_REGISTRY, get_onnx_path
from pipeline.npu_cost_model import NPU_PROFILES, run_cost_model
from pipeline.ort_profiler import measure_latency, profile_layers
from pipeline.quantizer import quantize_model

logger = logging.getLogger("neupro.pipeline.runner")


def _to_int8_layers(layer_dicts: list[dict]) -> list[dict]:
    """Derive INT8 layer stats from the real FP32 layers.

    The only thing quantization changes for the cost model is byte traffic:
      - weights become 1 byte/param (INT8) instead of 4 (FP32)
      - activations shrink 4x — both offered modes are calibrated static quant,
        so activations are genuinely INT8 between layers
    MAC counts are unchanged — same compute, lower precision. The latency /
    utilization improvement is *derived* from the byte reduction, not awarded.
    """
    out = []
    for ld in layer_dicts:
        d = dict(ld)
        d["weight_bytes"] = int(ld.get("param_count", 0))         # 1 byte per param
        d["activation_bytes"] = int(ld.get("activation_bytes", 0) * 0.25)
        out.append(d)
    return out


def run_full_pipeline(job: Job, model_id: str, npu_profile_id: str) -> None:
    """Execute the full pipeline, updating `job` in place. Runs in a worker thread."""
    try:
        if model_id not in MODEL_REGISTRY:
            job.fail(f"Unknown model '{model_id}'")
            return
        if npu_profile_id not in NPU_PROFILES:
            job.fail(f"Unknown NPU profile '{npu_profile_id}'")
            return
        spec = MODEL_REGISTRY[model_id]
        profile = NPU_PROFILES[npu_profile_id]

        # 1. load -------------------------------------------------------------
        job.set_phase("loading model", 0.08)
        onnx_path = get_onnx_path(model_id)

        # 2. parse graph (REAL) ----------------------------------------------
        job.set_phase("parsing ONNX graph", 0.22)
        analysis = analyze_graph(model_id, spec.name, onnx_path)
        analysis_dict = analysis.to_dict()

        # 3. quantize (REAL) --------------------------------------------------
        job.set_phase("quantizing to INT8", 0.45)
        quant = quantize_model(onnx_path)

        # 4. profile CPU latency (REAL) --------------------------------------
        job.set_phase("measuring CPU reference latency", 0.62)
        lat_fp32 = measure_latency(onnx_path, "FP32")
        lat_int8 = None
        if quant.int8_path and not quant.error:
            try:
                lat_int8 = measure_latency(quant.int8_path, "INT8")
            except Exception as exc:
                logger.warning("INT8 latency measurement failed: %s", exc)

        job.set_phase("profiling per-node execution", 0.74)
        ort_layers = profile_layers(onnx_path)

        # 5. NPU cost model (MODELED) ----------------------------------------
        job.set_phase("running NPU cost model", 0.88)
        fp32_layers = analysis_dict["layers"]
        cost_fp32 = run_cost_model(fp32_layers, profile)
        int8_layers = _to_int8_layers(fp32_layers)
        cost_int8 = run_cost_model(int8_layers, profile)

        result = {
            "model_id": model_id,
            "model_name": spec.name,
            "npu_profile_id": npu_profile_id,
            "analysis": analysis_dict,
            "quantization": quant.to_dict(),
            "latency": {
                "fp32": lat_fp32.to_dict(),
                "int8": lat_int8.to_dict() if lat_int8 else None,
            },
            "ort_layer_profile": ort_layers,
            "cost_fp32": cost_fp32.to_dict(),
            "cost_int8": cost_int8.to_dict(),
        }
        job.finish(result)
        logger.info(
            "pipeline done: %s / %s — modeled FP32 %.1fµs INT8 %.1fµs",
            model_id, npu_profile_id,
            cost_fp32.total_latency_us, cost_int8.total_latency_us,
        )
    except Exception as exc:
        logger.exception("pipeline failed for %s", model_id)
        job.fail(f"Pipeline failed: {exc}")
