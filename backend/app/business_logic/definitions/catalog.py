"""``MetricCatalog`` — the lookup for every metric definition.

What it is for: answering "what KPIs exist, and how should they be shown?" without importing a
calculator, opening a session, or computing anything. A catalogue endpoint, a report template, and a
front-end that renders KPIs it has never heard of all read this and nothing else.

**What it deliberately is not.** It is not the
:class:`~app.business_logic.registry.CalculatorRegistry`, and it must never grow into it. The
registry owns what *runs* — instantiation, dependency ordering, cycle detection — and it is frozen.
This holds what things *mean*. The two are keyed by the same name and are otherwise independent: you
can describe a KPI that has no calculator yet (that is exactly how a definition-first workflow
starts), and the engine will never consult this to decide anything.

The one place they touch is :meth:`MetricDefinition.to_calculator_metadata`, which a calculator calls
itself. Nothing here reaches into the engine.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from app.business_logic.definitions.definition import MetricDefinition, unknown_dependencies
from app.business_logic.definitions.enums import MetricCategory, Visibility
from app.business_logic.definitions.exceptions import (
    DuplicateDefinitionError,
    UnknownDefinitionError,
)


class MetricCatalog:
    """An ordered, name-keyed collection of :class:`MetricDefinition`.

    Instantiable rather than a module-level singleton: tests build their own, and a future
    marketplace-specific catalogue is a constructor call instead of a fork.
    """

    def __init__(self, definitions: Iterable[MetricDefinition] = ()) -> None:
        self._definitions: dict[str, MetricDefinition] = {}
        for definition in definitions:
            self.register(definition)

    # ------------------------------------------------------------------ writes
    def register(self, definition: MetricDefinition) -> MetricDefinition:
        """Add a definition. Rejects a repeated name rather than shadowing one."""
        existing = self._definitions.get(definition.name)
        if existing is not None:
            raise DuplicateDefinitionError(
                f"Metric {definition.name!r} is already defined "
                f"(v{existing.version}, {existing.category.value}). One name, one meaning."
            )
        self._definitions[definition.name] = definition
        return definition

    def register_all(self, definitions: Iterable[MetricDefinition]) -> None:
        for definition in definitions:
            self.register(definition)

    # ------------------------------------------------------------------ reads
    def get(self, name: str) -> MetricDefinition:
        """Return the definition, or raise with the near-misses spelled out."""
        try:
            return self._definitions[name]
        except KeyError:
            known = ", ".join(sorted(self._definitions)) or "(catalogue is empty)"
            raise UnknownDefinitionError(f"No metric named {name!r}. Known: {known}") from None

    def has(self, name: str) -> bool:
        return name in self._definitions

    def names(self) -> tuple[str, ...]:
        return tuple(definition.name for definition in self.all())

    def all(self) -> tuple[MetricDefinition, ...]:
        """Every definition in render order: by category, then display_order, then name.

        Sorting here means a dashboard does not have to, and every consumer shows the same order.
        """
        return tuple(
            sorted(
                self._definitions.values(),
                key=lambda d: (d.category.value, d.display_order, d.name),
            )
        )

    def by_category(self, category: MetricCategory) -> tuple[MetricDefinition, ...]:
        return tuple(d for d in self.all() if d.category == category)

    def visible(
        self, visibility: Visibility = Visibility.PUBLIC
    ) -> tuple[MetricDefinition, ...]:
        """Definitions a given surface should render. Defaults to what an executive sees."""
        return tuple(d for d in self.all() if d.visibility is visibility)

    def grouped(self) -> dict[str, tuple[MetricDefinition, ...]]:
        """Definitions bucketed by category value — the shape a dashboard's sections want."""
        groups: dict[str, list[MetricDefinition]] = {}
        for definition in self.all():
            groups.setdefault(definition.category.value, []).append(definition)
        return {category: tuple(items) for category, items in groups.items()}

    def to_dict_list(self) -> list[dict[str, object]]:
        """The whole catalogue as JSON-native dicts — a metadata endpoint's entire body."""
        return [definition.to_dict() for definition in self.all()]

    # ------------------------------------------------------------------ hygiene
    def unknown_dependencies(self) -> dict[str, tuple[str, ...]]:
        """Dependencies referring to metrics this catalogue does not define.

        A typo check, run in tests. Not cycle detection and not ordering — the frozen registry owns
        both, and duplicating them here would create a second answer to the same question.
        """
        return unknown_dependencies(self.all())

    # ------------------------------------------------------------------ dunder
    def __len__(self) -> int:
        return len(self._definitions)

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and name in self._definitions

    def __iter__(self) -> Iterator[MetricDefinition]:
        return iter(self.all())

    def __repr__(self) -> str:
        return f"<MetricCatalog {len(self._definitions)} definition(s)>"


#: The project catalogue. Populated in 6B, where each KPI's definition is authored beside the
#: calculator that implements it — see the module docstring in ``definitions/__init__.py``.
CATALOG = MetricCatalog()
