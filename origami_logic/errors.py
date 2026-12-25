"""Errors shared by the front end and every folding model: their messages are for the user."""


class FormulaError(ValueError):
    """The text is not a formula."""


class SettingError(ValueError):
    """The model has no such setting, or not with this value."""


class LayoutError(RuntimeError):
    """No layout was found for this formula."""


class ConstantFormula(ValueError):
    """The formula's value is fixed, and the model has nothing to fold for it."""

    def __init__(self, value):
        super().__init__(f"the formula is always {int(value)}: nothing to fold")
        self.value = int(value)


EXPECTED = (FormulaError, SettingError, LayoutError, ConstantFormula)
