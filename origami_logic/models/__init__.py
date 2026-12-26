"""The folding models: different ways of computing with folded paper.

To add one, implement `base.FoldingModel` and register it here. Models are imported
only when used, so each one can have its own dependencies."""

from __future__ import annotations

from importlib import import_module

from .base import FoldingModel

# name -> (module, class)
MODELS = {
    "flat": ("flat.model", "FlatModel"),
    "loom": ("loom.model", "LoomModel"),
    "tessellation": ("tessellation.model", "TessellationModel"),
    "ribbon": ("ribbon.model", "RibbonModel"),
    "curtain": ("ribbon.model", "CurtainModel"),
    "mosaic": ("mosaic.model", "MosaicModel"),
    "walled-garden": ("walled_garden.model", "GardenModel"),
    "branch": ("branch.model", "BranchModel"),
    "rigid-pleat": ("pleats.rigid", "RigidPleatModel"),
    "twist": ("pleats.twist", "TwistModel"),
    "blossom": ("blossom.model", "BlossomModel"),
}


def get_model(name: str) -> FoldingModel:
    module, cls = MODELS[name]
    return getattr(import_module(f".{module}", __name__), cls)()

