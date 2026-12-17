"""Errors shared by the front end and every folding model."""


class FormulaError(ValueError):
    """The text is not a formula."""


class LayoutError(RuntimeError):
    """No layout was found for this formula."""
