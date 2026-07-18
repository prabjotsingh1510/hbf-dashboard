# Business Logic Architecture

The KPI engine: the layer that turns cleaned `analytics` facts into the numbers the dashboard and the
weekly report show. This document is the contract every KPI is written against.

**Milestone 6A built the framework only.** There are no KPI formulas yet —
`app/business_logic/calculators/` is deliberately empty. 6B fills it. That order is intentional: every
calculator written afterwards is born with caching, validation, failure isolation, dependency
ordering, and metrics already handled, so none of them re-solve those problems slightly differently.

This is to KPIs what the repository layer is to persistence.

> **A KPI's *description* lives elsewhere.** `app/business_logic/definitions/` holds the canonical
> metadata — display name, format, precision, visibility, ordering, version — and projects the slice
> this engine needs onto `CalculatorMetadata` via `to_calculator_metadata()`. Nothing in this document
> changed to make that work. See [METRIC_DEFINITIONS_ARCHITECTURE.md](METRIC_DEFINITIONS_ARCHITECTURE.md).

---

## 1. Why it looks like this

Three constraints from `ARCHITECTURE.md` drive the whole design:

- **KPIs are computed, never stored** (ADR-004). There is no KPI table, so the engine runs on the read
  path — it must be cheap and it must be reliable.
- **One calculation, two consumers.** The API and the weekly report call *this* layer, in-process.
  Anything a KPI needs must therefore come from its inputs, not from a request or a session.
- **Additive vs ratio** (§5). Additive metrics are summed from the finest grain; ratio metrics are
  derived from summed totals, **never averaged**. This is a lesson already paid for on the Meta
  dashboard, so the architecture makes it explicit rather than hoping reviewers remember.

Everything below follows from those.

## 2. Folder tree

```
app/business_logic/
├── __init__.py          public API
├── context.py           BusinessContext · AnalyticsData   — the only input a calculator sees
├── calculator.py        BaseCalculator · CalculatorMetadata · MetricKind
├── registry.py          CalculatorRegistry — identity + dependency graph
├── engine.py            BusinessLogicEngine — order, execute, cache, isolate, measure
├── results.py           BusinessResult · BusinessResults · ResultStatus
├── metrics.py           EngineMetrics
├── validation.py        reusable require_* / warn_* checks
├── exceptions.py        BusinessLogicError hierarchy (framework-agnostic)
├── shared/              money · dates · percentages · growth · formatting
└── calculators/         revenue · orders · customers · refunds · marketing
                         · profitability · inventory · executive        (empty until 6B)
```

## 3. Architecture

```
        caller (API endpoint / weekly report generator)
                     │  loads analytics facts, builds the context
                     ▼
        ┌────────────────────────────┐
        │      BusinessContext       │  immutable: period · currency · data
        │                            │  · comparison · marketplace · filters · config
        └────────────┬───────────────┘
                     ▼
   ┌──────────────────────────────────────────────────┐
   │            BusinessLogicEngine                    │
   │  1. registry.resolve()  → execution order         │
   │  2. for each KPI, in order:                       │
   │       inject dependency values → validate →       │
   │       calculate → cache result                    │
   │  3. collect metrics                               │
   └────────────┬─────────────────────────┬────────────┘
                │                         │
                ▼                         ▼
     CalculatorRegistry            BusinessResults
     (names → calculators,         (value · status · warnings
      dependency graph)             · errors · timing · provenance)
```

**The boundary:** this layer imports no FastAPI, no SQLAlchemy, no repository. It cannot fetch, and it
cannot be reached over HTTP. That is what lets the same code run in a request, a scheduled report, a
CLI, and a test and produce identical numbers.

## 4. Execution flow

```
engine.run(context, names=["blended_roas"])
   │
   ├─ registry.resolve(["blended_roas"])
   │     └─ walks the graph, pulls in every transitive dependency,
   │        raises on a cycle or an unknown KPI  ── BEFORE anything is computed
   │
   ├─ for each name in order:
   │     ├─ dependencies all usable?  ── no → SKIPPED (not this KPI's fault)
   │     ├─ context.with_dependencies({...})   ── a fresh, frozen context per calculator
   │     ├─ calculator.validate(ctx)  ── raises → FAILED  |  returns strings → warnings
   │     ├─ calculator.calculate(ctx) ── raises → FAILED (engine survives)
   │     └─ cache[name] = BusinessResult(...)
   │
   └─ BusinessResults(results, metrics, execution_order)
```

A broken **graph** raises; a broken **calculator** does not. The distinction is deliberate: a cycle is
a programming error and half-answering would be worse than refusing, whereas one KPI failing at
runtime should never blank the other nineteen on a dashboard.

## 5. Dependency graph

Every calculator declares what it needs. The engine derives the order — **no order is ever
hand-maintained**, so adding a KPI cannot mean forgetting to update a list.

```
net_revenue ── depends on ──▶ gross_revenue
                             refund_amount
                             tax

revenue_growth ── depends on ──▶ net_revenue
                                 previous_net_revenue

blended_roas ── depends on ──▶ clean_revenue        (Shopify only — ADR-001)
                               meta_spend
                               google_spend
```

Resolution is a depth-first topological sort:

- **Dependencies always precede dependents.**
- **A shared dependency appears once**, however many KPIs want it.
- **Cycles name the loop** — `CircularDependencyError.cycle == ["a", "b", "a"]`, not just "a cycle
  exists".
- **A missing dependency names who wanted it** — `"net_revenue depends on 'ghost', which is not
  registered"`.
- **Order is deterministic**, so two runs are comparable and a diff means something.

`registry.dependency_depth()` reports the longest chain. It is a useful smell: a KPI ten levels deep is
hard to reason about and painful to debug when one link fails.

## 6. Calculator lifecycle

```
register (class/factory)  → lazy: nothing is constructed
      ▼
get(name)                 → constructed once, reused for the process
      ▼
dependencies()            → read by the registry to build the graph
      ▼
validate(context)         → raise = refuse · return strings = footnotes
      ▼
calculate(context)        → the value
      ▼
metadata()                → static description, attached to the result
```

Registration is by class or factory, and instantiation is deferred, because a registry is built at
import time — long before any request. Constructing every calculator then would pay for KPIs nobody
asked for and make import order load-bearing.

## 7. Registry

| Responsibility | How |
|---|---|
| Register calculators | `register(cls)` / `register_all([...])`, name from the class attribute |
| Detect duplicate names | Refused at registration — a KPI name is its identity across the API, reports, and every dependency declaration, so a duplicate is a bug, never an override |
| Resolve dependencies | `resolve(names)` → execution order, transitive closure included |
| Detect circular dependencies | At resolve time (a calculator may legitimately be registered before its dependency), reporting the whole cycle |
| Expose all available KPIs | `names`, `describe_all()` — the catalogue an API can serve |
| Lazy initialization | Factories held, instances built on first `get`, cached after |

## 8. Caching strategy

**One cache, one run, and it dies with it.**

- Each KPI is computed **at most once per run**. A value five KPIs depend on is calculated once.
- The cache holds `BusinessResult` objects, so a dependent sees not just the value but whether it is
  usable.
- **It is not shared between runs.** Two runs mean two contexts, and two contexts usually mean two
  periods. Reusing June's revenue for July would be exactly the sort of bug that survives all the way
  into a board deck — so the cache is scoped to a single `run()` and cannot outlive it.
- `cache_hits` counts dependency reads served from it; `cache_misses` counts actual computations.
  `cache_hit_rate` is `None` when the cache was never consulted at all — distinct from `0.0`, which
  means it was consulted and never helped.

If cross-request caching is ever wanted, it belongs *outside* this layer, keyed by the full context —
not bolted onto the engine, where the key would be easy to get wrong.

## 9. Validation strategy

The rule is **refuse rather than guess**. A wrong KPI gets acted on; a missing one gets investigated.

`validate()` runs before `calculate()` and has two outcomes:

| Outcome | Meaning | Result |
|---|---|---|
| raises `ValidationError` | the number cannot be produced honestly | `FAILED`, `calculate()` never runs |
| returns `[str, ...]` | usable, but deserves a footnote | `SUCCESS` + `warnings` |

`validation.py` ships the reusable checks the spec calls for:

- `require_fields` — missing / null fields
- `require_currency` — mixed currencies (a total that is arithmetically valid and financially
  meaningless)
- `require_within_period` — rows loaded for the wrong window, the commonest silent reporting error
- `require_non_negative` — negatives where they are impossible
- `require_no_duplicates` — a duplicated order double-counts revenue
- `warn_if_empty`, `warn_if_partial_period` — footnotes, not refusals

`AnalyticsData.require("orders")` additionally separates **empty** from **unloaded**: reporting ₹0
because nobody loaded the rows is how a dashboard invents a catastrophe.

## 10. Error handling

| Situation | Status | Rationale |
|---|---|---|
| Calculator raises | `FAILED` | Captured; the run continues |
| `validate()` refuses | `FAILED` | Never computed from untrusted data |
| A dependency failed / was skipped | `SKIPPED` | **Not this KPI's fault** — keeping this apart from `FAILED` stops someone debugging AOV when revenue is what broke |
| Cycle / unknown KPI | *raises* | A wiring bug; fail before computing anything |
| `metadata()` raises | ignored | Metadata is documentation, not arithmetic — it must never be why a number is missing |

`BusinessResults.value(name)` returns the default for a failed KPI rather than its half-built value: a
caller reaching for a number must never get one the engine already knows is wrong.

## 11. Metrics

`calculators_total / succeeded / failed / skipped`, `cache_hits`, `cache_misses`, `cache_hit_rate`,
`dependency_depth`, `duration_seconds`, and per-KPI `durations` (plus `slowest`).

**Memory is deliberately not measured.** `tracemalloc` is the only accurate in-process way and it slows
every allocation enough to distort the timings we do collect. Paying that on a live request, forever,
to report a number nobody acts on is a bad trade; profile a suspect KPI directly instead. (The
milestone asked for this "if lightweight" — it isn't.)

## 12. Writing a KPI (the 6B guide)

```python
from decimal import Decimal
from app.business_logic import BaseCalculator, BusinessContext, CalculatorMetadata, MetricKind
from app.business_logic.shared.money import sum_money
from app.business_logic.shared.percentages import safe_ratio
from app.business_logic.validation import require_currency


class GrossRevenue(BaseCalculator[Decimal]):
    name = "gross_revenue"                       # public contract: API, reports, dependencies

    def validate(self, context: BusinessContext) -> list[str]:
        orders = context.data.require("orders")  # empty != unloaded
        require_currency(context, (o.currency for o in orders), name=self.name)
        return []

    def calculate(self, context: BusinessContext) -> Decimal:
        return sum_money(o.gross_revenue for o in context.data.orders)

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(
            kind=MetricKind.ADDITIVE, description="Gross revenue before refunds", unit="INR",
            higher_is_better=True,
        )


class AverageOrderValue(BaseCalculator[Decimal | None]):
    name = "aov"

    def dependencies(self) -> tuple[str, ...]:
        return ("clean_revenue", "clean_orders")     # declared → ordered → readable

    def calculate(self, context: BusinessContext) -> Decimal | None:
        # A ratio from two TOTALS (§5). Never the mean of daily AOVs.
        return safe_ratio(context.dependency("clean_revenue"), context.dependency("clean_orders"))

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=MetricKind.RATIO, description="Clean revenue / clean orders",
                                  unit="INR", higher_is_better=True)
```

Then register it:

```python
registry = CalculatorRegistry()
registry.register_all([GrossRevenue, AverageOrderValue])
results = BusinessLogicEngine(registry).run(context, ["aov"])
results.value("aov")
```

### Rules checklist

- [ ] `name` is stable — renaming one is a breaking change for the API and every dependency.
- [ ] Everything it needs is **declared** in `dependencies()`. Undeclared means unordered, so
      `context.dependency()` refuses rather than returning a silent `None`.
- [ ] It never imports or calls another calculator directly.
- [ ] It never fetches. No session, no repository, no HTTP, no clock — data arrives on the context.
- [ ] Money is `Decimal`; round once at the edge, never between steps.
- [ ] A `RATIO` is built from summed totals via `safe_ratio` — **never** averaged across sub-periods.
- [ ] Undefined is `None`, not `0` — "no orders, so AOV is undefined" ≠ "AOV is ₹0".
- [ ] `validate()` refuses anything that would make the number untrustworthy.
- [ ] `metadata()` declares `kind` honestly — it is what a reviewer checks aggregation against.
- [ ] Revenue comes from Shopify only (ADR-001).

## 13. Known limitations

- **The caller loads the data.** `AnalyticsData` is passed in whole, so a KPI over a very large period
  is bounded by what the caller is willing to hold in memory. Acceptable at Dabble's scale and it keeps
  this layer pure; if it ever bites, the fix is a windowed/aggregate loader on the caller's side, not
  SQL in here.
- **Execution is sequential.** The graph would permit running independent branches concurrently; that
  is deliberately not done while KPIs are cheap and in-process. The topological order already exposes
  the parallelism if it is ever needed.
- **No cross-run cache** — see §8. Intentional.
- **`AnalyticsData` rows are typed `Sequence[Any]`.** Binding them to the ORM classes would drag
  SQLAlchemy into this layer and make 6B's calculators testable only against real models. The cost is
  that a calculator's field access is checked at runtime, not by mypy.
- **Rows must be fully loaded.** A calculator touching a lazy relationship would emit SQL from a layer
  that is supposed to have none — and would fail outright on a detached instance.
- **The calculator packages are empty**, so `describe_all()` currently returns nothing. That is 6A's
  scope, not an oversight.
