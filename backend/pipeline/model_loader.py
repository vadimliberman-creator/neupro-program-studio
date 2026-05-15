"""Model Zoo loader.

The demo ships ONNX models bundled in ``models_zoo/`` so it runs fully offline.
If a bundled ``.onnx`` file is missing, it is generated from torchvision on demand
(this is the only place ``torch`` is needed — see requirements.txt).
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, asdict
from pathlib import Path

from config import settings

logger = logging.getLogger("neupro.model_loader")


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    family: str          # "CNN", "Transformer", ...
    task: str
    input_shape: tuple[int, ...]
    description: str
    torchvision_ctor: str  # name of the torchvision.models constructor

    @property
    def onnx_filename(self) -> str:
        return f"{self.id}.onnx"


MODEL_REGISTRY: dict[str, ModelSpec] = {
    "mobilenetv2": ModelSpec(
        id="mobilenetv2",
        name="MobileNetV2",
        family="CNN",
        task="ImageNet classification",
        input_shape=(1, 3, 224, 224),
        description=(
            "Canonical mobile/edge CNN. Heavy use of depthwise-separable "
            "convolutions — a good stress test for an NPU's MAC-array efficiency."
        ),
        torchvision_ctor="mobilenet_v2",
    ),
    "resnet18": ModelSpec(
        id="resnet18",
        name="ResNet-18",
        family="CNN",
        task="ImageNet classification",
        input_shape=(1, 3, 224, 224),
        description=(
            "Residual CNN with dense 3x3 convolutions. Maps well onto a systolic "
            "MAC array — contrasts nicely with MobileNetV2's depthwise layers."
        ),
        torchvision_ctor="resnet18",
    ),
}


def list_models() -> list[dict]:
    """Metadata for every model, plus whether its ONNX file is present."""
    out = []
    for spec in MODEL_REGISTRY.values():
        d = asdict(spec)
        d["input_shape"] = list(spec.input_shape)
        d["onnx_available"] = (settings.models_zoo_dir / spec.onnx_filename).is_file()
        out.append(d)
    return out


def _export_from_torchvision(spec: ModelSpec, dest: Path) -> None:
    """Export a torchvision model to ONNX. Tries pretrained weights, falls back
    to random init (graph topology — what we analyze — is identical either way)."""
    import torch
    import torchvision.models as tvm

    ctor = getattr(tvm, spec.torchvision_ctor)
    try:
        model = ctor(weights="DEFAULT")
        logger.info("loaded pretrained weights for %s", spec.id)
    except Exception as exc:  # offline / no cached weights
        logger.warning("pretrained weights unavailable for %s (%s) — using random init",
                       spec.id, exc)
        model = ctor(weights=None)

    model.eval()
    dummy = torch.randn(*spec.input_shape)
    dest.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model,
        dummy,
        str(dest),
        opset_version=13,
        input_names=["input"],
        output_names=["output"],
        do_constant_folding=True,
    )
    logger.info("exported %s -> %s", spec.id, dest)


def get_onnx_path(model_id: str) -> Path:
    """Return the path to the model's ONNX file, generating it if absent."""
    if model_id not in MODEL_REGISTRY:
        raise KeyError(f"Unknown model '{model_id}'. Known: {sorted(MODEL_REGISTRY)}")
    spec = MODEL_REGISTRY[model_id]
    path = settings.models_zoo_dir / spec.onnx_filename
    if not path.is_file():
        logger.info("ONNX for %s not bundled — generating from torchvision", model_id)
        _export_from_torchvision(spec, path)
    return path


def write_manifest() -> Path:
    """(Re)write models_zoo/manifest.json — the mini 'Model Zoo' index."""
    manifest = {"models": list_models()}
    path = settings.models_zoo_dir / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    # One-time bundling: generate every model's ONNX file + the manifest.
    logging.basicConfig(level=logging.INFO)
    for mid in MODEL_REGISTRY:
        p = get_onnx_path(mid)
        print(f"  {mid:14s} -> {p}  ({p.stat().st_size / 1024:.0f} KB)")
    print(f"  manifest      -> {write_manifest()}")
