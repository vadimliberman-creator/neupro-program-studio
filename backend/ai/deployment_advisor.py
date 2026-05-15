"""AI Model Deployment Advisor.

Given a real Deployment Lab pipeline result (graph stats + quantization +
modeled NPU cost), Claude reasons over the actual numbers and returns concrete
deployment guidance — bottleneck layers and why, quantization choices, fusion /
tiling suggestions, and customer-facing messaging.
"""
from __future__ import annotations

import json
import logging

from ai.claude_client import call_claude

logger = logging.getLogger("neupro.ai.deployment_advisor")

_SYSTEM = (
    "You are an edge-AI NPU deployment engineer for the NeuPro IP family. "
    "You analyze real model-deployment pipeline results (real ONNX graph stats, "
    "real INT8 quantization metrics, modeled NPU cost) and produce concrete "
    "engineering guidance. Be specific: name layers, name op types, give "
    "numerical reasoning. Use professional Markdown."
)


def _summarize_layers(layers: list[dict], top_n: int = 6) -> list[dict]:
    """Pick the layers most worth talking about: slowest + most memory-bound."""
    by_lat = sorted(layers, key=lambda l: -l.get("latency_us", 0.0))
    return [
        {
            "name": l.get("name"), "op": l.get("op_type"),
            "depthwise": l.get("is_depthwise"),
            "macs": l.get("macs"),
            "latency_us": l.get("latency_us"),
            "bound": l.get("bound"),
            "util": l.get("mac_utilization"),
            "intensity": l.get("arithmetic_intensity"),
        }
        for l in by_lat[:top_n]
    ]


def advise_on_run(result: dict) -> str:
    """Run the deployment advisor on a Deployment Lab pipeline result."""
    ci = result.get("cost_int8", {})
    cf = result.get("cost_fp32", {})
    quant = result.get("quantization", {})
    analysis = result.get("analysis", {})

    summary = {
        "model": result.get("model_name"),
        "npu_profile": (ci.get("profile") or {}).get("name"),
        "graph": {
            "layer_count": analysis.get("layer_count"),
            "total_macs": analysis.get("total_macs"),
            "params": analysis.get("total_params"),
            "op_histogram": analysis.get("op_histogram"),
        },
        "quantization": {
            "size_reduction_pct": quant.get("size_reduction_pct"),
            "output_cosine_similarity": quant.get("output_cosine_similarity"),
            "output_relative_l2_error": quant.get("output_relative_l2_error"),
            "quantized_op_count": quant.get("quantized_op_count"),
        },
        "cost_fp32": {
            "latency_us": cf.get("total_latency_us"),
            "avg_utilization": cf.get("avg_utilization"),
            "compute_bound_layers": cf.get("compute_bound_layers"),
            "memory_bound_layers": cf.get("memory_bound_layers"),
        },
        "cost_int8": {
            "latency_us": ci.get("total_latency_us"),
            "avg_utilization": ci.get("avg_utilization"),
            "effective_tops": ci.get("effective_tops"),
            "energy_uj": ci.get("total_energy_uj"),
            "compute_bound_layers": ci.get("compute_bound_layers"),
            "memory_bound_layers": ci.get("memory_bound_layers"),
        },
        "speedup_int8_vs_fp32": (
            cf.get("total_latency_us", 0) / ci["total_latency_us"]
            if ci.get("total_latency_us") else None
        ),
        "slowest_int8_layers": _summarize_layers(ci.get("layers", [])),
    }

    user_text = (
        "Given this real pipeline result, produce deployment guidance for the "
        "model owner. Use these sections, in order:\n"
        "## Headline\n"
        "## Bottleneck Analysis\n"
        "## Quantization Verdict\n"
        "## Recommended Compiler / Scheduler Actions\n"
        "## What to Tell the Customer\n\n"
        "Cite specific layer names and numbers from the data. Keep recommendations "
        "concrete and actionable.\n\n"
        f"```json\n{json.dumps(summary, indent=2)}\n```"
    )
    return call_claude(_SYSTEM, user_text, max_tokens=1800, temperature=0.2)
