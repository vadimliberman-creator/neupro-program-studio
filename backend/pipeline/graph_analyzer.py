"""Real ONNX graph analysis.

Everything in this module is computed directly from the actual ONNX model — op
types, tensor shapes, MAC/FLOP counts, parameter counts, byte traffic. Nothing
here is modeled or estimated. The modeled NPU mapping lives in ``npu_cost_model.py``.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path

import onnx
from onnx import TensorProto, shape_inference

logger = logging.getLogger("neupro.graph_analyzer")

# Bytes per element for the ONNX dtypes we care about.
_DTYPE_BYTES = {
    TensorProto.FLOAT: 4,
    TensorProto.FLOAT16: 2,
    TensorProto.BFLOAT16: 2,
    TensorProto.DOUBLE: 8,
    TensorProto.INT64: 8,
    TensorProto.INT32: 4,
    TensorProto.INT8: 1,
    TensorProto.UINT8: 1,
    TensorProto.BOOL: 1,
}

# Op types that perform real arithmetic vs. pure data movement.
_COMPUTE_OPS = {"Conv", "ConvTranspose", "Gemm", "MatMul"}


@dataclass
class LayerStat:
    index: int
    name: str
    op_type: str
    input_shapes: list[list[int]] = field(default_factory=list)
    output_shape: list[int] = field(default_factory=list)
    macs: int = 0
    flops: int = 0
    param_count: int = 0
    weight_bytes: int = 0
    activation_bytes: int = 0          # input + output activation tensor bytes
    output_bytes: int = 0             # output tensor bytes only (DRAM "new" traffic)
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    attributes: dict = field(default_factory=dict)


@dataclass
class GraphAnalysis:
    model_id: str
    model_name: str
    opset: int
    layer_count: int
    total_macs: int
    total_flops: int
    total_params: int
    total_weight_bytes: int
    total_activation_bytes: int
    op_histogram: dict[str, int]
    layers: list[LayerStat]
    edges: list[tuple[int, int]]      # (producer_layer_index, consumer_layer_index)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["edges"] = [list(e) for e in self.edges]
        return d


def _elem_bytes(dtype: int) -> int:
    return _DTYPE_BYTES.get(dtype, 4)


def _shape_of(value_info) -> list[int]:
    """Extract a concrete int shape from an ONNX ValueInfoProto. Unknown dims -> 0."""
    dims = []
    for d in value_info.type.tensor_type.shape.dim:
        dims.append(d.dim_value if d.dim_value > 0 else 0)
    return dims


def _attrs_to_dict(node) -> dict:
    """Flatten a node's attributes into a plain dict (ints / lists / strings)."""
    out = {}
    for a in node.attribute:
        if a.type == onnx.AttributeProto.INT:
            out[a.name] = a.i
        elif a.type == onnx.AttributeProto.INTS:
            out[a.name] = list(a.ints)
        elif a.type == onnx.AttributeProto.FLOAT:
            out[a.name] = a.f
        elif a.type == onnx.AttributeProto.STRING:
            out[a.name] = a.s.decode("utf-8", errors="ignore")
    return out


def _prod(xs) -> int:
    p = 1
    for x in xs:
        p *= max(1, x)
    return p


def _conv_macs(out_shape: list[int], weight_shape: list[int]) -> int:
    """Conv MACs = (output spatial size) x (weight element count).

    weight_shape is [out_C, in_C/groups, *kernel]; output is [N, out_C, *spatial].
    Multiplying output spatial size by the full weight count correctly accounts
    for grouped / depthwise convolutions (groups is already baked into in_C/groups).
    """
    if len(out_shape) < 3 or not weight_shape:
        return 0
    out_spatial = _prod(out_shape[2:])     # H x W (x D)
    weight_elems = _prod(weight_shape)
    return int(out_spatial * weight_elems)


def _gemm_macs(a_shape: list[int], b_shape: list[int]) -> int:
    """Gemm / MatMul MACs = M x N x K."""
    if len(a_shape) < 2 or len(b_shape) < 2:
        return 0
    m, k = a_shape[-2], a_shape[-1]
    n = b_shape[-1]
    return int(max(1, m) * max(1, k) * max(1, n))


def analyze_graph(model_id: str, model_name: str, onnx_path: str | Path) -> GraphAnalysis:
    """Parse an ONNX model and return per-layer + aggregate real statistics."""
    model = onnx.load(str(onnx_path))
    try:
        model = shape_inference.infer_shapes(model)
    except Exception as exc:
        logger.warning("shape inference failed for %s (%s) — shapes may be partial",
                       model_id, exc)
    graph = model.graph
    opset = model.opset_import[0].version if model.opset_import else 0

    # tensor name -> (shape, dtype)
    tensor_info: dict[str, tuple[list[int], int]] = {}
    for vi in list(graph.input) + list(graph.output) + list(graph.value_info):
        tensor_info[vi.name] = (_shape_of(vi), vi.type.tensor_type.elem_type)

    # tensor name -> initializer (weights / constants)
    initializers: dict[str, onnx.TensorProto] = {init.name: init for init in graph.initializer}
    for name, init in initializers.items():
        tensor_info.setdefault(name, (list(init.dims), init.data_type))

    def tensor_bytes(name: str) -> int:
        shape, dtype = tensor_info.get(name, ([], TensorProto.FLOAT))
        return _prod(shape) * _elem_bytes(dtype) if shape else 0

    layers: list[LayerStat] = []
    # tensor name -> index of the layer that produces it (for edge building)
    producer: dict[str, int] = {}

    for idx, node in enumerate(graph.node):
        attrs = _attrs_to_dict(node)
        in_shapes = [tensor_info.get(i, ([], 0))[0] for i in node.input]
        out_shape = tensor_info.get(node.output[0], ([], 0))[0] if node.output else []

        # --- real MAC / FLOP counts ---
        macs = 0
        if node.op_type in ("Conv", "ConvTranspose"):
            w_shape = []
            if len(node.input) > 1 and node.input[1] in initializers:
                w_shape = list(initializers[node.input[1]].dims)
            macs = _conv_macs(out_shape, w_shape)
        elif node.op_type == "Gemm":
            a_shape = in_shapes[0] if in_shapes else []
            b_shape = []
            if len(node.input) > 1 and node.input[1] in initializers:
                b_shape = list(initializers[node.input[1]].dims)
                # Gemm weight is [N, K] when transB=1 (the torchvision default)
                if attrs.get("transB", 0):
                    b_shape = b_shape[::-1]
            macs = _gemm_macs(a_shape, b_shape)
        elif node.op_type == "MatMul":
            a_shape = in_shapes[0] if in_shapes else []
            b_shape = in_shapes[1] if len(in_shapes) > 1 else []
            macs = _gemm_macs(a_shape, b_shape)

        # --- real parameter / byte accounting ---
        param_count = 0
        weight_bytes = 0
        for inp in node.input:
            if inp in initializers:
                init = initializers[inp]
                n = _prod(list(init.dims))
                param_count += n
                weight_bytes += n * _elem_bytes(init.data_type)

        activation_bytes = 0
        for inp in node.input:
            if inp not in initializers:
                activation_bytes += tensor_bytes(inp)
        output_bytes = 0
        for out in node.output:
            output_bytes += tensor_bytes(out)
        activation_bytes += output_bytes

        layer = LayerStat(
            index=idx,
            name=node.name or f"{node.op_type}_{idx}",
            op_type=node.op_type,
            input_shapes=[s for s in in_shapes if s],
            output_shape=out_shape,
            macs=int(macs),
            flops=int(macs * 2),
            param_count=int(param_count),
            weight_bytes=int(weight_bytes),
            activation_bytes=int(activation_bytes),
            output_bytes=int(output_bytes),
            inputs=list(node.input),
            outputs=list(node.output),
            attributes=attrs,
        )
        layers.append(layer)
        for out in node.output:
            producer[out] = idx

    # --- dependency edges (the real DAG) ---
    edges: list[tuple[int, int]] = []
    for layer in layers:
        for inp in layer.inputs:
            if inp in producer and producer[inp] != layer.index:
                edges.append((producer[inp], layer.index))

    op_histogram: dict[str, int] = {}
    for layer in layers:
        op_histogram[layer.op_type] = op_histogram.get(layer.op_type, 0) + 1

    return GraphAnalysis(
        model_id=model_id,
        model_name=model_name,
        opset=opset,
        layer_count=len(layers),
        total_macs=sum(l.macs for l in layers),
        total_flops=sum(l.flops for l in layers),
        total_params=sum(l.param_count for l in layers),
        total_weight_bytes=sum(l.weight_bytes for l in layers),
        total_activation_bytes=sum(l.activation_bytes for l in layers),
        op_histogram=dict(sorted(op_histogram.items(), key=lambda kv: -kv[1])),
        layers=layers,
        edges=edges,
    )
