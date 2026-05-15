# NPU Cost Model

This document describes the analytical cost model that turns **real** neural-network graph
statistics into **modeled** NPU performance estimates.

> **Why a model?** Ceva's NeuPro SDK and silicon performance numbers are not public. Rather
> than invent fake "measured" results, this project uses a transparent, documented analytical
> model. Every parameter is labeled illustrative. The *inputs* are real (parsed from the ONNX
> graph); the *hardware mapping* is modeled.

## Inputs (real, per layer)

Computed by `backend/pipeline/graph_analyzer.py` from the actual ONNX model:

- `macs` — multiply-accumulate operations for the layer
- `weight_bytes` — size of the layer's weight tensors (1 byte/param after INT8 quantization)
- `output_bytes` — size of the layer's output activation tensor
- `op_type` — ONNX operator type (Conv, Gemm, MatMul, Add, Relu, ...), plus a depthwise flag
  derived from the Conv `group` attribute

## NPU profile (modeled, illustrative)

A configurable hardware profile (`backend/pipeline/npu_cost_model.py`). Two presets:

| Parameter | NeuPro-Nano-class | NeuPro-M-class | Meaning |
|---|---|---|---|
| `mac_array` | 512 | 8192 | MAC units available per cycle |
| `clock_mhz` | 400 | 1200 | Core clock |
| `sram_kb` | 512 | 4096 | On-chip SRAM holding weights + activations |
| `dram_bw_gbps` | 8.0 | 51.2 | Off-chip memory bandwidth |
| `energy_per_mac_pj` | 0.30 | 0.12 | Energy per MAC operation |
| `energy_per_dram_byte_pj` | 20.0 | 12.0 | Energy per off-chip byte moved |

The `mac_array` / `dram_bw` ratio sets the **machine balance** (MACs per byte) — the
arithmetic intensity above which a layer is compute-bound rather than memory-bound.

`mac_utilization_efficiency` is a per-op-type factor (0..1) capturing how well each operator
maps onto the systolic MAC array — dense `Conv`/`Gemm` map well (0.85 / 0.80), depthwise
`Conv` structurally underutilizes the array (0.35), `ConvTranspose` sits between (0.65).

## Per-layer formulas

```
# --- compute side ---
compute_cycles = macs / (mac_array * efficiency[op_type])

# --- memory side ---
# Weights are loaded from DRAM each layer. The output tensor is the "new"
# activation data; output that fits in SRAM is largely kept on-chip for the next
# layer (fusion), and only the spill fully crosses DRAM.
sram_for_act    = max(0, sram_bytes - weight_bytes)
act_spill       = max(0, output_bytes - sram_for_act)
act_resident    = output_bytes - act_spill
activation_dram = act_spill + act_resident * 0.15   # 0.15 = fusion-boundary fraction
dram_bytes      = weight_bytes + activation_dram
memory_cycles   = dram_bytes / (dram_bw_gbps * 1e9 / clock_hz)   # bytes -> cycles

# --- roofline: a layer is bound by whichever side is larger ---
layer_cycles    = max(compute_cycles, memory_cycles)
bound           = "compute" if compute_cycles >= memory_cycles else "memory"

layer_latency_us     = layer_cycles / clock_mhz
mac_utilization      = compute_cycles / layer_cycles      # 1.0 only when fully compute-bound
arithmetic_intensity = macs / max(1, dram_bytes)           # MACs per byte
layer_energy_pj      = macs * energy_per_mac_pj + dram_bytes * energy_per_dram_byte_pj
```

## Aggregate outputs

```
total_latency_us  = sum(layer_latency_us)
total_energy_uj   = sum(layer_energy_pj) / 1e6
effective_tops    = (2 * total_macs) / (total_latency_us * 1e-6) / 1e12
avg_utilization   = sum(mac_utilization * layer_cycles) / sum(layer_cycles)   # time-weighted
```

## How quantization shows up

Quantization is real (ONNX Runtime static INT8, QDQ). Its effect flows through the model
honestly: INT8 weights are ~4x smaller (1 byte/param vs 4), and activations are also INT8, so
`weight_bytes` and `output_bytes` both drop ~4x → `dram_bytes` drops → memory-bound layers get
faster and `avg_utilization` rises. The model does not *award* a quantization speedup — it
*derives* one from the real byte-size reduction. That cause-and-effect is the point.

## Limitations (stated plainly)

- No modeling of layer-to-layer scheduling, tiling strategy, or pipeline overlap — each layer
  is costed independently.
- Fusion is modeled as a single fixed boundary fraction (0.15), not a real fusion pass.
- Efficiency factors are illustrative engineering estimates, not measured silicon data.
- The model is for *relative* comparison and architectural intuition, not absolute prediction.
