"""Errors raised by the metric-definition layer.

Rooted at :class:`~app.business_logic.exceptions.BusinessLogicError` so a caller can still catch the
whole business-logic layer with one except clause, and so these stay framework-agnostic like the rest
of it (ADR-009).

Kept in this package rather than added to the frozen ``business_logic/exceptions.py``: the definition
layer is an addition, and its failures are about *describing* a KPI, not about calculating one.
"""

from __future__ import annotations

from app.business_logic.exceptions import BusinessLogicError


class DefinitionError(BusinessLogicError):
    """A metric definition is malformed, or the catalogue was misused."""


class InvalidDefinitionError(DefinitionError):
    """A definition contradicts itself.

    Raised at construction, not at render time. A definition is a constant: if it is wrong, it is
    wrong the moment the module imports, and that is the cheapest possible place to find out.
    """


class DuplicateDefinitionError(DefinitionError):
    """Two definitions claim the same internal name.

    The name is the key a calculator, an API response, and a stored dashboard preference all share,
    so two of them is never a merge — it is one silently shadowing the other.
    """


class UnknownDefinitionError(DefinitionError):
    """A definition was requested by a name the catalogue does not hold."""
