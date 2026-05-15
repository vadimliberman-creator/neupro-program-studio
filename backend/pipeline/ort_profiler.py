"""Real CPU latency measurement via ONNX Runtime.

These numbers are genuinely measured — they time actual ORT inference on the CPU.
They are labeled "CPU reference" everywhere they surface: they are NOT the modeled
NPU latency (that comes from ``npu_cost_model.py``). Showing both side by side is
the point — real measurement vs. modeled hardware mapping.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import onnxruntime as ort

logger = logging.getLogger("neupro.ort_profiler")

_SEED = 4242


@dataclass
class LatencyMeasurement:
    label: str            # "FP32" | "INT8"
    mean_ms: float
    median_ms: float
    p90_ms: float
    runs: int

    def to_dict(self) -> dict:
        return asdict(self)


def _input_spec(sess: ort.InferenceSession) -> tuple[str, list[int]]:
    inp = sess.get_inputs()[0]
    shape = [d if isinstance(d, int) and d > 0 else 1 for d in inp.shape]
    return inp.name, shape


def measure_latency(
    onnx_path: str | Path, label: str, runs: int = 30, warmup: int = 5,
) -> LatencyMeasurement:
    """Time `runs` CPU inferences (after `warmup` discarded runs)."""
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    name, shape = _input_spec(sess)
    rng = np.random.default_rng(_SEED)
    x = rng.standard_normal(shape).astype(np.float32)

    for _ in range(warmup):
        sess.run(None, {name: x})

    samples = []
    for _ in range(runs):
        t0 = time.perf_counter()
        sess.run(None, {name: x})
        samples.append((time.perf_counter() - t0) * 1000.0)

    arr = np.array(samples)
    return LatencyMeasurement(
        label=label,
        mean_ms=round(float(arr.mean()), 3),
        median_ms=round(float(np.median(arr)), 3),
        p90_ms=round(float(np.percentile(arr, 90)), 3),
        runs=runs,
    )


def profile_layers(onnx_path: str | Path, top_n: int = 12) -> list[dict]:
    """Use ORT's built-in profiler to get real measured per-node CPU time.

    Returns the `top_n` slowest nodes as {name, op_type, duration_us}.
    Best-effort — returns [] if profiling is unavailable.
    """
    try:
        opts = ort.SessionOptions()
        opts.enable_profiling = True
        sess = ort.InferenceSession(
            str(onnx_path), opts, providers=["CPUExecutionProvider"],
        )
        name, shape = _input_spec(sess)
        rng = np.random.default_rng(_SEED)
        x = rng.standard_normal(shape).astype(np.float32)
        for _ in range(3):
            sess.run(None, {name: x})
        prof_path = sess.end_profiling()

        events = json.loads(Path(prof_path).read_text(encoding="utf-8"))
        Path(prof_path).unlink(missing_ok=True)

        nodes: dict[str, dict] = {}
        for ev in events:
            if ev.get("cat") != "Node":
                continue
            args = ev.get("args", {})
            op_type = args.get("op_name", "")
            nm = ev.get("name", "").replace("_kernel_time", "")
            dur = float(ev.get("dur", 0))  # microseconds
            cur = nodes.setdefault(nm, {"name": nm, "op_type": op_type, "duration_us": 0.0})
            cur["duration_us"] += dur
            if op_type:
                cur["op_type"] = op_type

        ranked = sorted(nodes.values(), key=lambda n: -n["duration_us"])
        for n in ranked:
            n["duration_us"] = round(n["duration_us"], 1)
        return ranked[:top_n]
    except Exception as exc:
        logger.warning("ORT layer profiling unavailable: %s", exc)
        return []
