"""The folding models: different ways of computing with folded paper.

To add one, implement `base.FoldingModel` and register it here. Models are imported
only when used, so each one can have its own dependencies."""

from __future__ import annotations

from importlib import import_module

from .base import Capabilities, ConstantFormula, FoldingModel, Reading, Setting

# name -> (module, class)
MODELS = {
    "flat": ("flat", "FlatModel"),
    "rigid-pleat": ("rigid_pleat", "RigidPleatModel"),
    "twist": ("twist", "TwistModel"),
    "blossom": ("blossom", "BlossomModel"),
    "loom": ("loom", "LoomModel"),
    "ribbon": ("tanzaku", "RibbonModel"),
    "curtain": ("tanzaku", "CurtainModel"),
    "walled-garden": ("garden", "GardenModel"),
    "branch": ("branch", "BranchModel"),
    "mosaic": ("mosaic", "MosaicModel"),
}


def get_model(name: str) -> FoldingModel:
    module, cls = MODELS[name]
    return getattr(import_module(f".{module}", __name__), cls)()


__all__ = ["MODELS", "get_model", "Capabilities", "ConstantFormula", "FoldingModel", "Reading",
           "Setting"]
