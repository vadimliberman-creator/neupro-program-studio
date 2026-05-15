"""Transparent analytical NPU cost model.

This is the *modeled* half of the pipeline. It takes the **real** per-layer
statistics from ``graph_analyzer.py`` and maps them onto a configurable NPU
profile using a documented roofline model. Every formula here is described in
``COST_MODEL.md``. Nothing here is measured silicon data — it is a deliberately
simple analytical model for architectural intuition and relative comparison.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, field


@dataclass(frozen=True)
class NPUProfile:
    """A configurable, illustrative NPU hardware profile.

    All values are engineering estimates, NOT measured silicon data.
    """
    id: str
    name: str
    mac_array: int            # MAC units available per cycle
    clock_mhz: float          # core clock
    sram_kb: float            # on-chip SRAM holding weights + activations
    dram_bw_gbps: float       # off-chip memory bandwidth
    energy_per_mac_pj: float
    energy_per_dram_byte_pj: float
    description: str = ""

    @property
    def sram_bytes(self) -> float:
        return self.sram_kb * 1024.0

    @property
    def clock_hz(self) -> float:
        return self.clock_mhz * 1e6

    @property
    def dram_bytes_per_cycle(self) -> float:
        return (self.dram_bw_gbps * 1e9) / self.clock_hz


# Two illustrative presets spanning the NeuPro family's range. The mac_array /
# dram_bw ratio sets the "machine balance" (MACs per byte) — the arithmetic
# intensity above which a layer becomes compute-bound rather than memory-bound.
NPU_PROFILES: dict[str, NPUProfile] = {
    "nano": NPUProfile(
        id="nano",
        name="NeuPro-Nano-class",
        mac_array=512,
        clock_mhz=400.0,
        sram_kb=512.0,
        dram_bw_gbps=8.0,
        energy_per_mac_pj=0.30,
        energy_per_dram_byte_pj=20.0,
        description="Ultra-low-power edge NPU — small MAC array, tight SRAM, modest DRAM bandwidth.",
    ),
    "m": NPUProfile(
        id="m",
        name="NeuPro-M-class",
        mac_array=8192,
        clock_mhz=1200.0,
        sram_kb=4096.0,
        dram_bw_gbps=51.2,
        energy_per_mac_pj=0.12,
        energy_per_dram_byte_pj=12.0,
        description="High-performance edge NPU — large MAC array, generous SRAM, wide DRAM bus.",
    ),
}

# How well each operator type maps onto a systolic MAC array (0..1).
# Dense convs/GEMMs map well; depthwise convs structurally underutilize the array.
_OP_EFFICIENCY = {
    "Conv": 0.85,
    "Conv_depthwise": 0.35,
    "ConvTranspose": 0.65,
    "Gemm": 0.80,
    "MatMul": 0.80,
}
_DEFAULT_COMPUTE_EFFICIENCY = 0.50


def _is_depthwise(layer: dict) -> bool:
    """Conv is depthwise when groups == input channels (and > 1)."""
    if layer.get("op_type") != "Conv":
        return False
    group = int(layer.get("attributes", {}).get("group", 1) or 1)
    if group <= 1:
        return False
    in_shapes = layer.get("input_shapes") or []
    in_channels = in_shapes[0][1] if in_shapes and len(in_shapes[0]) > 1 else 0
    return group == in_channels


def _efficiency(layer: dict) -> float:
    op = layer.get("op_type", "")
    if _is_depthwise(layer):
        return _OP_EFFICIENCY["Conv_depthwise"]
    return _OP_EFFICIENCY.get(op, _DEFAULT_COMPUTE_EFFICIENCY)


@dataclass
class LayerCost:
    index: int
    name: str
    op_type: str
    is_depthwise: bool
    macs: int
    dram_bytes: int
    compute_cycles: float
    memory_cycles: float
    layer_cycles: float
    bound: str               # "compute" | "memory"
    latency_us: float
    mac_utilization: float   # 0..1
    arithmetic_intensity: float
    energy_pj: float
    efficiency: float


@dataclass
class CostModelResult:
    profile: dict
    total_macs: int
    total_dram_bytes: int
    total_latency_us: float
    total_energy_uj: float
    effective_tops: float
    avg_utilization: float
    compute_bound_layers: int
    memory_bound_layers: int
    layers: list[LayerCost] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


# Fraction of SRAM-resident activations that still cross DRAM (fusion boundaries,
# double-buffering — a good NPU + graph compiler keeps most of it on-chip).
_FUSION_BOUNDARY_FRACTION = 0.15


def cost_layer(layer: dict, profile: NPUProfile) -> LayerCost:
    """Apply the roofline cost model to a single real layer."""
    macs = int(layer.get("macs", 0))
    weight_bytes = int(layer.get("weight_bytes", 0))
    output_bytes = int(layer.get("output_bytes", layer.get("activation_bytes", 0)))
    op_type = layer.get("op_type", "")
    depthwise = _is_depthwise(layer)
    eff = _efficiency(layer)

    # --- compute side ---
    compute_cycles = macs / (profile.mac_array * eff) if macs > 0 else 0.0

    # --- memory side ---
    # Weights are loaded from DRAM each layer — the unavoidable cost. The layer's
    # OUTPUT tensor is the "new" activation data it produces; with a capable NPU
    # + graph compiler, output that fits in SRAM is largely kept on-chip for the
    # next layer (fusion), and only what spills must fully cross DRAM. Smooth
    # model, no "fits or doesn't" cliff — see COST_MODEL.md.
    sram_for_act = max(0.0, profile.sram_bytes - weight_bytes)
    act_spill = max(0.0, output_bytes - sram_for_act)
    act_resident = output_bytes - act_spill
    activation_dram = act_spill + act_resident * _FUSION_BOUNDARY_FRACTION
    dram_bytes = weight_bytes + activation_dram
    memory_cycles = (
        dram_bytes / profile.dram_bytes_per_cycle
        if profile.dram_bytes_per_cycle > 0 else 0.0
    )

    # --- roofline: bound by whichever side is larger ---
    layer_cycles = max(compute_cycles, memory_cycles)
    bound = "compute" if compute_cycles >= memory_cycles else "memory"

    latency_us = layer_cycles / profile.clock_mhz if profile.clock_mhz else 0.0
    mac_utilization = (compute_cycles / layer_cycles) if layer_cycles > 0 else 0.0
    arithmetic_intensity = macs / max(1.0, dram_bytes)
    energy_pj = (
        macs * profile.energy_per_mac_pj
        + dram_bytes * profile.energy_per_dram_byte_pj
    )

    return LayerCost(
        index=int(layer.get("index", 0)),
        name=layer.get("name", ""),
        op_type=op_type,
        is_depthwise=depthwise,
        macs=macs,
        dram_bytes=int(dram_bytes),
        compute_cycles=round(compute_cycles, 2),
        memory_cycles=round(memory_cycles, 2),
        layer_cycles=round(layer_cycles, 2),
        bound=bound,
        latency_us=round(latency_us, 4),
        mac_utilization=round(mac_utilization, 4),
        arithmetic_intensity=round(arithmetic_intensity, 3),
        energy_pj=round(energy_pj, 1),
        efficiency=eff,
    )


def run_cost_model(layers: list[dict], profile: NPUProfile) -> CostModelResult:
    """Cost an entire model (list of real layer dicts) on an NPU profile."""
    costed = [cost_layer(l, profile) for l in layers]

    total_macs = sum(c.macs for c in costed)
    total_dram = sum(c.dram_bytes for c in costed)
    total_latency_us = sum(c.latency_us for c in costed)
    total_energy_pj = sum(c.energy_pj for c in costed)

    # effective TOPS = 2 * MACs (one mul + one add) / time
    effective_tops = 0.0
    if total_latency_us > 0:
        effective_tops = (2.0 * total_macs) / (total_latency_us * 1e-6) / 1e12

    # utilization weighted by where the time is actually spent
    cycle_sum = sum(c.layer_cycles for c in costed)
    avg_util = (
        sum(c.mac_utilization * c.layer_cycles for c in costed) / cycle_sum
        if cycle_sum > 0 else 0.0
    )

    return CostModelResult(
        profile=asdict(profile),
        total_macs=total_macs,
        total_dram_bytes=total_dram,
        total_latency_us=round(total_latency_us, 3),
        total_energy_uj=round(total_energy_pj / 1e6, 4),
        effective_tops=round(effective_tops, 3),
        avg_utilization=round(avg_util, 4),
        compute_bound_layers=sum(1 for c in costed if c.bound == "compute" and c.macs > 0),
        memory_bound_layers=sum(1 for c in costed if c.bound == "memory"),
        layers=costed,
    )
