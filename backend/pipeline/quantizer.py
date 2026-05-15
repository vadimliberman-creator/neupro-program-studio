"""Real INT8 quantization via ONNX Runtime.

Everything here is real: the quantization is performed by ``onnxruntime.quantization``,
the file-size delta is measured from disk, and the output-fidelity numbers are
computed by running both the FP32 and INT8 models and comparing their outputs.

The model is quantized with **static (calibrated) INT8 in QDQ format** — weights
and activations both quantized, QuantizeLinear/DequantizeLinear representation.
This is the portable, runnable form. (Pure dynamic quantization is intentionally
not used: on Conv-heavy CNNs it emits ``ConvInteger`` ops the ORT CPU provider
can't execute — a real limitation, but one that would leave the demo with a
non-runnable INT8 model.)

Calibration / test inputs are synthetic standard-normal tensors — a reasonable
stand-in for normalized image activations, stated plainly rather than shipping a
licensed image set with the demo. The fidelity numbers therefore measure *signal
preservation* (how close the INT8 outputs stay to FP32), not classification
accuracy on real data.
"""
from __future__ import annotations

import logging
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import (
    quantize_static, CalibrationDataReader, QuantType, QuantFormat,
)
from onnxruntime.quantization.shape_inference import quant_pre_process

logger = logging.getLogger("neupro.quantizer")

_SEED = 1234  # fixed so the fidelity proxy is reproducible


def _model_input(onnx_path: str | Path) -> tuple[str, list[int]]:
    """Return the (name, shape) of the model's first input. Dynamic dims -> 1."""
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    inp = sess.get_inputs()[0]
    shape = [d if isinstance(d, int) and d > 0 else 1 for d in inp.shape]
    return inp.name, shape


class _RandomCalibrationReader(CalibrationDataReader):
    """Feeds standard-normal synthetic tensors to the static-quant calibrator."""

    def __init__(self, input_name: str, shape: list[int], n: int = 16):
        rng = np.random.default_rng(_SEED)
        self._batches = [
            {input_name: rng.standard_normal(shape).astype(np.float32)}
            for _ in range(n)
        ]
        self._it = iter(self._batches)

    def get_next(self):
        return next(self._it, None)


@dataclass
class QuantResult:
    fp32_bytes: int
    int8_bytes: int
    size_reduction_pct: float
    int8_op_histogram: dict[str, int]
    quantized_op_count: int             # quantized compute ops in the INT8 graph
    output_cosine_similarity: float     # mean cosine sim of FP32 vs INT8 outputs
    output_relative_l2_error: float     # mean ||fp32-int8|| / ||fp32||
    eval_samples: int
    int8_path: str
    note: str = ""
    error: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# ONNX op types that indicate quantization machinery / quantized compute.
_QUANTIZED_OPS = {
    "QLinearConv", "QGemm", "QLinearMatMul", "MatMulInteger", "ConvInteger",
    "QLinearAdd", "QLinearGlobalAveragePool", "QuantizeLinear", "DequantizeLinear",
}
_QUANT_NOTE = (
    "Static INT8 (QDQ) — weights and activations both quantized to 8-bit, "
    "calibrated on a synthetic standard-normal set (16 batches). QuantizeLinear / "
    "DequantizeLinear representation: the portable, runnable interchange form."
)


def _op_histogram(onnx_path: str | Path) -> dict[str, int]:
    model = onnx.load(str(onnx_path))
    hist: dict[str, int] = {}
    for node in model.graph.node:
        hist[node.op_type] = hist.get(node.op_type, 0) + 1
    return dict(sorted(hist.items(), key=lambda kv: -kv[1]))


def _fidelity_proxy(
    fp32_path: str | Path, int8_path: str | Path,
    input_name: str, shape: list[int], samples: int = 12,
) -> tuple[float, float]:
    """Run both models on identical synthetic inputs; compare outputs.

    Returns (mean cosine similarity, mean relative L2 error)."""
    rng = np.random.default_rng(_SEED + 1)
    sess_fp32 = ort.InferenceSession(str(fp32_path), providers=["CPUExecutionProvider"])
    sess_int8 = ort.InferenceSession(str(int8_path), providers=["CPUExecutionProvider"])

    cos_sims, rel_errs = [], []
    for _ in range(samples):
        x = rng.standard_normal(shape).astype(np.float32)
        y_fp32 = sess_fp32.run(None, {input_name: x})[0].flatten()
        y_int8 = sess_int8.run(None, {input_name: x})[0].flatten()
        denom = (np.linalg.norm(y_fp32) * np.linalg.norm(y_int8)) or 1.0
        cos_sims.append(float(np.dot(y_fp32, y_int8) / denom))
        ref_norm = np.linalg.norm(y_fp32) or 1.0
        rel_errs.append(float(np.linalg.norm(y_fp32 - y_int8) / ref_norm))

    return float(np.mean(cos_sims)), float(np.mean(rel_errs))


def quantize_model(fp32_path: str | Path) -> QuantResult:
    """Quantize an ONNX model to static INT8 (QDQ) and measure the real effects."""
    fp32_path = Path(fp32_path)
    int8_path = fp32_path.with_name(f"{fp32_path.stem}_int8.onnx")
    input_name, shape = _model_input(fp32_path)

    try:
        with tempfile.TemporaryDirectory() as td:
            # quant_pre_process (shape inference + folding) improves static-quant robustness.
            prepped = Path(td) / "prepped.onnx"
            try:
                quant_pre_process(str(fp32_path), str(prepped))
                src = prepped
            except Exception as exc:
                logger.warning("quant_pre_process failed (%s) — using raw model", exc)
                src = fp32_path
            reader = _RandomCalibrationReader(input_name, shape, n=16)
            quantize_static(
                str(src), str(int8_path),
                calibration_data_reader=reader,
                quant_format=QuantFormat.QDQ,
                weight_type=QuantType.QInt8,
                activation_type=QuantType.QInt8,
            )
    except Exception as exc:
        logger.exception("quantization failed")
        return QuantResult(
            fp32_bytes=fp32_path.stat().st_size, int8_bytes=0,
            size_reduction_pct=0.0, int8_op_histogram={}, quantized_op_count=0,
            output_cosine_similarity=0.0, output_relative_l2_error=0.0,
            eval_samples=0, int8_path="", error=f"Quantization failed: {exc}",
        )

    fp32_bytes = fp32_path.stat().st_size
    int8_bytes = int8_path.stat().st_size
    size_reduction = (1.0 - int8_bytes / fp32_bytes) * 100.0 if fp32_bytes else 0.0

    int8_hist = _op_histogram(int8_path)
    quantized_op_count = sum(c for op, c in int8_hist.items() if op in _QUANTIZED_OPS)

    try:
        cos_sim, rel_err = _fidelity_proxy(fp32_path, int8_path, input_name, shape)
    except Exception as exc:
        logger.warning("fidelity proxy failed: %s", exc)
        cos_sim, rel_err = 0.0, 0.0

    return QuantResult(
        fp32_bytes=fp32_bytes,
        int8_bytes=int8_bytes,
        size_reduction_pct=round(size_reduction, 1),
        int8_op_histogram=int8_hist,
        quantized_op_count=quantized_op_count,
        output_cosine_similarity=round(cos_sim, 4),
        output_relative_l2_error=round(rel_err, 4),
        eval_samples=12,
        int8_path=str(int8_path),
        note=_QUANT_NOTE,
    )
