"""``MetricDefinition`` — what a KPI *is*, stated once, for everyone.

A definition holds no data, reads no context, and computes nothing. It is a constant: `net_revenue`
is "gross revenue minus completed refunds", displayed as currency to two decimals, where up is good —
and that stays true for every store, every period, and every reader.

**Why this is not just ``CalculatorMetadata``.** 6A's
:class:`~app.business_logic.calculator.CalculatorMetadata` answers the engine's question: how may this
number be aggregated, and which way is up. That is the minimum a *calculation* needs. A dashboard
needs more and different: a label a human reads, a render format, a decimal precision, an ordering,
whether to show it at all. Putting those on the calculator would mean a front-end change waits on a
business-logic release, and would give the engine opinions about pixels. So the two coexist: the
definition is the canonical description, and :meth:`MetricDefinition.to_calculator_metadata` projects
the slice the engine actually needs. One source, two audiences, no drift.

**Why definitions are separate from calculators at all.** A KPI has two independent lifecycles. Its
*meaning* changes when the business changes its mind — and that is a versioned, reviewable event with
consequences for every report already sent. Its *implementation* changes when the data model changes,
which nobody outside engineering should notice. Fusing them makes the first look like the second.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from app.business_logic.calculator import CalculatorMetadata, MetricKind
from app.business_logic.definitions.enums import (
    MetricCategory,
    MetricFormat,
    MetricUnit,
    TrendDirection,
    Visibility,
)
from app.business_logic.definitions.exceptions import InvalidDefinitionError

#: Internal names are lowercase snake_case: they are dict keys, JSON fields, and URL fragments.
_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

#: Beyond this, a "precision" is noise pretending to be rigour.
_MAX_PRECISION = 6


@dataclass(frozen=True, slots=True)
class MetricDefinition:
    """The canonical description of one KPI.

    Frozen and hashable: definitions are module-level constants, shared freely, and must be identical
    everywhere they are read.
    """

    # ---------------------------------------------------------------- identity
    #: Stable internal key. Matches the calculator's ``name``, and is what dependencies, API
    #: payloads, and saved dashboard layouts all refer to. Renaming one is a breaking change.
    name: str
    #: What a human reads. Free to change without breaking anything — that is the whole point of
    #: keeping it separate from :attr:`name`.
    display_name: str
    #: One or two sentences of business meaning. Not the formula; the *intent*.
    description: str
    category: MetricCategory

    # ---------------------------------------------------------------- semantics
    #: How this metric may legitimately be aggregated (``ARCHITECTURE.md §5``). Shared with the
    #: engine via :meth:`to_calculator_metadata`.
    kind: MetricKind
    unit: MetricUnit

    # ---------------------------------------------------------------- presentation
    format: MetricFormat
    #: Decimal places when rendering. Presentation only — money is computed at full ``Decimal``
    #: precision and rounded here, at the edge, never during arithmetic.
    precision: int = 2
    trend_direction: TrendDirection = TrendDirection.NEUTRAL
    visibility: Visibility = Visibility.PUBLIC
    #: Rank within the category. Sparse by convention (10, 20, 30) so a metric can be inserted
    #: later without renumbering its neighbours.
    display_order: int = 0

    # ---------------------------------------------------------------- graph & governance
    #: Names of the KPIs this one is derived from. Must match the calculator's ``dependencies()``.
    #: The catalogue checks these resolve; **ordering remains the frozen registry's job** — this
    #: layer describes the graph, it does not execute it.
    dependencies: tuple[str, ...] = ()
    #: Bumped when the *meaning* changes — a rule tightened, a filter added. Not for typo fixes in
    #: the display name. A report that says "revenue: 12,50,000" is only comparable to another if
    #: both were produced under the same definition version, so this is what makes that checkable.
    version: int = 1
    #: Caveats, agreed conventions, known gaps. The place for "excludes cancelled orders" and for
    #: "finance counts this differently; see the note in DECISIONS".
    business_notes: str = ""
    #: Free-form labels for filtering and grouping ("executive", "north_star", "finance").
    tags: tuple[str, ...] = ()
    #: Anything a consumer needs that this schema does not model yet.
    extra: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Reject a self-contradicting definition at import time.

        Also seals ``extra``: ``frozen=True`` stops the field being reassigned but would happily let
        a caller mutate the dict inside it, and these are module-level constants shared by every
        reader. A proxy makes the immutability real rather than advisory.
        """
        object.__setattr__(self, "extra", MappingProxyType(dict(self.extra)))

        if not _NAME_PATTERN.match(self.name):
            raise InvalidDefinitionError(
                f"Metric name {self.name!r} must be lowercase snake_case starting with a letter: "
                f"it is used as a dict key, a JSON field, and a dependency reference."
            )
        if not self.display_name.strip():
            raise InvalidDefinitionError(f"Metric {self.name!r} needs a non-empty display_name.")
        if not self.description.strip():
            raise InvalidDefinitionError(
                f"Metric {self.name!r} needs a description: a definition nobody can read is not a "
                f"definition."
            )
        if not 0 <= self.precision <= _MAX_PRECISION:
            raise InvalidDefinitionError(
                f"Metric {self.name!r} has precision {self.precision}; expected 0..{_MAX_PRECISION}."
            )
        if self.version < 1:
            raise InvalidDefinitionError(f"Metric {self.name!r} has version {self.version}; must be >= 1.")
        if self.format not in self.unit.allowed_formats:
            allowed = ", ".join(sorted(f.value for f in self.unit.allowed_formats))
            raise InvalidDefinitionError(
                f"Metric {self.name!r} is a {self.unit.value} but formats as {self.format.value}; "
                f"allowed: {allowed}."
            )
        if self.name in self.dependencies:
            raise InvalidDefinitionError(f"Metric {self.name!r} declares itself as a dependency.")
        if len(set(self.dependencies)) != len(self.dependencies):
            raise InvalidDefinitionError(f"Metric {self.name!r} declares a dependency twice.")

    # ---------------------------------------------------------------- projections
    def to_calculator_metadata(self) -> CalculatorMetadata:
        """Project the slice the engine needs onto 6A's frozen :class:`CalculatorMetadata`.

        This is the whole integration. A calculator returns ``DEFINITION.to_calculator_metadata()``
        from its ``metadata()``, so the two can never disagree — there is no second place to edit.
        The engine stays untouched and none the wiser.
        """
        return CalculatorMetadata(
            kind=self.kind,
            description=self.description,
            unit=self.unit.value,
            higher_is_better=_HIGHER_IS_BETTER[self.trend_direction],
            extra={"definition": self.name, "definition_version": self.version},
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialise for a front-end, a report template, or a catalogue endpoint.

        Everything a renderer needs to draw the KPI without knowing it exists: label, format,
        precision, grouping, ordering, and which way is up. Deliberately JSON-native — no enums, no
        Decimals — so it can cross an API boundary unchanged.
        """
        return {
            "name": self.name,
            "display_name": self.display_name,
            "description": self.description,
            "category": self.category.value,
            "kind": self.kind.value,
            "unit": self.unit.value,
            "format": self.format.value,
            "precision": self.precision,
            "trend_direction": self.trend_direction.value,
            "visibility": self.visibility.value,
            "display_order": self.display_order,
            "dependencies": list(self.dependencies),
            "version": self.version,
            "business_notes": self.business_notes,
            "tags": list(self.tags),
            **dict(self.extra),
        }

    def is_derived(self) -> bool:
        """Whether this KPI is computed from other KPIs rather than straight from the facts."""
        return bool(self.dependencies)

    def __repr__(self) -> str:
        return f"<MetricDefinition {self.name!r} v{self.version} ({self.category.value})>"


_HIGHER_IS_BETTER: dict[TrendDirection, bool | None] = {
    TrendDirection.UP_IS_GOOD: True,
    TrendDirection.DOWN_IS_GOOD: False,
    TrendDirection.NEUTRAL: None,
}


def unknown_dependencies(
    definitions: Sequence[MetricDefinition],
) -> dict[str, tuple[str, ...]]:
    """Return, per metric, the dependencies that no definition in ``definitions`` provides.

    Metadata hygiene, not execution planning: it catches a typo in a dependency name at import or
    test time instead of at run time. It deliberately does **not** sort, order, or detect cycles —
    that is :class:`~app.business_logic.registry.CalculatorRegistry`'s job and is frozen.
    """
    known = {definition.name for definition in definitions}
    dangling: dict[str, tuple[str, ...]] = {}
    for definition in definitions:
        missing = tuple(dep for dep in definition.dependencies if dep not in known)
        if missing:
            dangling[definition.name] = missing
    return dangling
