"""The folding models: different ways of computing with folded paper.

To add one, implement `base.FoldingModel` and register it here. Models are imported
only when used, so each one can have its own dependencies."""

from __future__ import annotations

from importlib import import_module

from .base import Capabilities, ConstantFormula, FoldingModel, Reading, Setting

# name -> (module, class)
MODELS = {
    "flat": ("flat.model", "FlatModel"),
    "rigid-pleat": ("pleats.rigid", "RigidPleatModel"),
    "twist": ("pleats.twist", "TwistModel"),
    "blossom": ("blossom.model", "BlossomModel"),
    "loom": ("loom.model", "LoomModel"),
    "ribbon": ("ribbon.model", "RibbonModel"),
    "curtain": ("ribbon.model", "CurtainModel"),
    "walled-garden": ("walled_garden.model", "GardenModel"),
    "branch": ("branch.model", "BranchModel"),
    "mosaic": ("mosaic.model", "MosaicModel"),
}


def get_model(name: str) -> FoldingModel:
    module, cls = MODELS[name]
    return getattr(import_module(f".{module}", __name__), cls)()


__all__ = ["MODELS", "get_model", "Capabilities", "ConstantFormula", "FoldingModel", "Reading",
           "Setting"]
