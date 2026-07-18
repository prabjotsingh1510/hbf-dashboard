"""The KPI registry — what exists, and in what order it can run.

The registry owns identity and the dependency graph. It knows nothing about calculating: it maps
names to calculators, and answers "given these KPIs, what order makes them computable?".

**Registration is by class, instantiation is lazy.** A registry is typically built at import time,
long before any request; constructing every calculator then would pay for KPIs nobody asked for and
make import order load-bearing. Instances are created on first use and reused after — see
:meth:`get`.

**Cycles are detected at resolve time, not registration.** A calculator may legitimately be
registered before the thing it depends on, so the graph is only complete once the caller asks for an
order. Resolution then reports the *whole cycle*, not just that one exists.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Any

from app.business_logic.calculator import BaseCalculator
from app.business_logic.exceptions import (
    CircularDependencyError,
    DuplicateCalculatorError,
    UnknownCalculatorError,
)

#: Anything that produces a calculator: the class itself, or a factory for one.
CalculatorFactory = Callable[[], BaseCalculator[Any]]


class CalculatorRegistry:
    """Registers calculators and resolves their execution order."""

    def __init__(self) -> None:
        self._factories: dict[str, CalculatorFactory] = {}
        self._instances: dict[str, BaseCalculator[Any]] = {}

    # ------------------------------------------------------------------ registration
    def register(self, factory: CalculatorFactory, *, name: str | None = None) -> str:
        """Register a calculator class (or factory) and return its name.

        The name comes from the class attribute; ``name`` overrides it only for a factory that cannot
        expose one. Registering the same name twice is refused: a KPI name is its identity across the
        API, the reports, and every dependency declaration, so a duplicate is a bug, not an override.
        """
        resolved = name or getattr(factory, "name", None)
        if not resolved or not isinstance(resolved, str):
            raise DuplicateCalculatorError(
                f"Cannot determine a KPI name for {factory!r}; set a 'name' attribute or pass name=."
            )
        if resolved in self._factories:
            existing = self._factories[resolved]
            raise DuplicateCalculatorError(
                f"KPI {resolved!r} is already registered by {existing!r}; names must be unique.",
                detail={"name": resolved},
            )
        self._factories[resolved] = factory
        return resolved

    def register_all(self, factories: Iterable[CalculatorFactory]) -> list[str]:
        return [self.register(factory) for factory in factories]

    def unregister(self, name: str) -> None:
        self._factories.pop(name, None)
        self._instances.pop(name, None)

    # ------------------------------------------------------------------ access
    def __contains__(self, name: str) -> bool:
        return name in self._factories

    def __len__(self) -> int:
        return len(self._factories)

    @property
    def names(self) -> list[str]:
        """Every registered KPI name, sorted — the catalogue an API can expose."""
        return sorted(self._factories)

    def get(self, name: str) -> BaseCalculator[Any]:
        """The calculator for ``name``, constructed on first use and cached after."""
        if name not in self._factories:
            raise UnknownCalculatorError(
                f"No KPI named {name!r} is registered. Available: {', '.join(self.names) or 'none'}.",
                detail={"requested": name, "available": self.names},
            )
        instance = self._instances.get(name)
        if instance is None:
            instance = self._factories[name]()
            self._instances[name] = instance
        return instance

    def describe_all(self) -> list[dict[str, Any]]:
        """Catalogue of every KPI: identity, dependencies, metadata. Instantiates each one."""
        return [self.get(name).describe() for name in self.names]

    # ------------------------------------------------------------------ graph
    def dependencies_of(self, name: str) -> Sequence[str]:
        return self.get(name).dependencies()

    def resolve(self, names: Iterable[str] | None = None) -> list[str]:
        """Execution order for ``names`` and everything they transitively depend on.

        Depth-first topological sort. Dependencies always precede dependents; a cycle raises
        :class:`CircularDependencyError` naming the loop, and an undeclared dependency raises
        :class:`UnknownCalculatorError` naming who wanted it.

        The order is deterministic — dependencies are visited as declared, and roots in the order
        requested — so a run is reproducible and a diff of two runs is meaningful.
        """
        requested = list(names) if names is not None else self.names
        for name in requested:
            if name not in self._factories:
                raise UnknownCalculatorError(
                    f"No KPI named {name!r} is registered. Available: "
                    f"{', '.join(self.names) or 'none'}.",
                    detail={"requested": name, "available": self.names},
                )

        order: list[str] = []
        finished: set[str] = set()
        # Names on the current DFS path. Membership here means we have looped back on ourselves.
        in_progress: list[str] = []

        def visit(name: str, requested_by: str | None) -> None:
            if name in finished:
                return
            if name in in_progress:
                cycle = in_progress[in_progress.index(name) :] + [name]
                raise CircularDependencyError(cycle)
            if name not in self._factories:
                raise UnknownCalculatorError(
                    f"KPI {requested_by!r} depends on {name!r}, which is not registered.",
                    detail={"missing": name, "required_by": requested_by},
                )

            in_progress.append(name)
            for dependency in self.get(name).dependencies():
                visit(dependency, name)
            in_progress.pop()

            finished.add(name)
            order.append(name)

        for name in requested:
            visit(name, None)
        return order

    def dependency_depth(self, names: Iterable[str] | None = None) -> int:
        """Longest dependency chain — how deep the graph goes.

        A useful smell: a KPI ten levels deep is hard to reason about and slow to debug when one link
        fails.
        """
        depths: dict[str, int] = {}

        def depth_of(name: str) -> int:
            cached = depths.get(name)
            if cached is not None:
                return cached
            dependencies = self.get(name).dependencies()
            value = 1 + max((depth_of(d) for d in dependencies), default=0)
            depths[name] = value
            return value

        # resolve() first: it validates the graph, so this cannot recurse forever on a cycle.
        resolved = self.resolve(names)
        return max((depth_of(name) for name in resolved), default=0)
