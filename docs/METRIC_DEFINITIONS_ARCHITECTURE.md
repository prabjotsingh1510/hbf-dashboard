# Metric Definitions Architecture

The canonical description of every KPI, separated from the code that computes it.

`app/business_logic/definitions/` answers *what a KPI means*. `app/business_logic/calculators/`
answers *what it currently equals*. This document explains why those are two questions, and how the
answer to the first reaches a dashboard without the second being involved.

> **Status.** Milestone 6A built the KPI framework (registry, engine, context, results — frozen).
> This layer is additive and changed none of it. The catalogue is intentionally **empty**: 6B authors
> each definition beside the calculator that implements it. See `BUSINESS_LOGIC_ARCHITECTURE.md`.

---

## 1. Why metadata is separated from calculation

A KPI has two lifecycles that move at completely different speeds.

Its **meaning** changes when the business changes its mind — "net revenue now excludes shipping", "a
returning customer means two *completed* orders, not two orders". That is a reviewable event with
consequences for every report already sent, and the people who care about it mostly don't read Python.

Its **implementation** changes when the data model changes — a column moves, a join gets faster.
Nobody outside engineering should notice, and no report becomes incomparable because of it.

Fuse them and the first looks like the second: a change to what "net revenue" *means* arrives as a
diff in a calculator, indistinguishable from a refactor, reviewed by whoever happens to be on rota.
Separating them makes the meaningful change land in a place whose entire purpose is to hold meaning —
where it is a versioned edit to a constant, not a line inside a loop.

There is a narrower, more immediate reason too. 6A's `CalculatorMetadata` already describes a KPI —
but only as far as the *engine* needs: how may this be aggregated (`MetricKind`), and which way is up.
That is the right minimum for a calculation. It is nowhere near enough for a renderer, which needs a
human label, a format, a precision, an ordering, and permission to show the thing at all. Putting
those on the calculator would give the engine opinions about pixels, and would make a front-end copy
change wait on a business-logic release.

So the two coexist, and exactly one of them is canonical:

```
MetricDefinition  ──to_calculator_metadata()──▶  CalculatorMetadata  ──▶  engine
      │                                          (6A, frozen — unchanged)
      └──to_dict()──▶  dashboard · report · catalogue endpoint
```

One source of truth, two audiences, no drift — because the calculator does not *restate* its
metadata, it *projects* the definition:

```python
class NetRevenueCalculator(BaseCalculator[Decimal]):
    name = NET_REVENUE.name                       # the key, from one place
    def dependencies(self):  return NET_REVENUE.dependencies
    def metadata(self):      return NET_REVENUE.to_calculator_metadata()
    def calculate(self, context): ...             # the only thing a calculator adds
```

## 2. What a definition holds

| Field | Purpose |
|---|---|
| `name` | Stable internal key. The dependency reference, the JSON field, the saved dashboard layout. **Renaming is a breaking change.** |
| `display_name` | What a human reads. Changes freely — that is the point of it being separate from `name`. |
| `description` | Business meaning. The intent, not the formula. |
| `category` | `MetricCategory` — mirrors the `calculators/` packages, so a definition and its calculator are findable from each other. |
| `kind` | `MetricKind` (6A) — how it may be aggregated. Shared with the engine. |
| `unit` | What the number *is*: currency, percent, count, ratio, days. |
| `format` | How to render it: full currency, compact currency, percentage, integer, decimal, multiplier. |
| `precision` | Decimal places **for display only**. |
| `trend_direction` | Whether up is good. Not inferable — revenue up is good, refund rate up is not. |
| `dependencies` | The KPIs it derives from. Must match the calculator's. |
| `version` | Bumped when the **meaning** changes. |
| `business_notes` | Caveats, conventions, known gaps. |
| `visibility` | `PUBLIC` / `INTERNAL` / `HIDDEN`. |
| `display_order` | Rank within the category. Sparse (10, 20, 30) so insertion doesn't renumber. |
| `tags` | Free-form labels for filtering. |

Three of these carry decisions worth spelling out.

**`unit` never names a currency.** `MetricUnit.CURRENCY` means "this is money" — *which* money comes
from `BusinessContext.currency` at calculation time. A definition describes the KPI for every store
and every period; baking `INR` into it makes the catalogue wrong the day a second marketplace is
onboarded.

**`unit` and `format` are not redundant.** The unit is semantic, the format is presentational, and one
unit has several honest presentations: an executive tile wants `₹12.5L`, a finance export wants
`₹12,50,000.00`. Same unit, same value, different audience. They are constrained rather than free —
`MetricUnit.allowed_formats` rejects a count rendered with a currency symbol at construction.

**`visibility` exists because some KPIs are only inputs.** `gross_revenue` is a real number that a CEO
summary does not want next to net revenue. Marking that on the definition keeps the decision in one
place instead of scattering `if name not in (...)` across the dashboard and every report template.

## 3. What this layer deliberately is not

It is **not** the registry, and must never grow into one.

| | `MetricCatalog` (this layer) | `CalculatorRegistry` (6A, frozen) |
|---|---|---|
| Answers | What exists, and how is it shown? | What runs, and in what order? |
| Holds | Definitions (constants) | Calculators (code) |
| Knows about dependencies | That they're declared; that they resolve | How to order them; how to detect cycles |
| Used by | Dashboards, reports, docs, the catalogue endpoint | The engine, at run time |

The catalogue's `unknown_dependencies()` is a **typo check**, not planning: it reports names nothing
defines. It does not sort, order, or detect cycles — the registry owns that, and a second answer to
the same question is how two systems start disagreeing about what runs. A test asserts the catalogue
has no `resolve`/`order`/`execution_order` methods, so this boundary fails loudly if someone drifts
across it.

The layers touch at exactly one point: `to_calculator_metadata()`, which a calculator calls on itself.
Nothing in `definitions/` reaches into the engine, and the engine never consults the catalogue.

You can also describe a KPI that has no calculator yet. That is not a gap — it is how a
definition-first workflow starts: agree the meaning, then implement it.

## 4. How dashboards consume metadata

The goal is a front-end that renders a KPI it has never heard of.

```
GET /api/v1/metrics            ──▶  CATALOG.to_dict_list()      # what exists, how to draw it
GET /api/v1/dashboard/summary  ──▶  BusinessResults             # what the numbers are
```

Two calls, joined on `name`. The metadata response is JSON-native by construction — no enums, no
`Decimal`, no tuples — so it crosses the boundary unchanged:

```json
{
  "name": "net_revenue",
  "display_name": "Net Revenue",
  "category": "revenue",
  "unit": "currency",
  "format": "currency",
  "precision": 2,
  "trend_direction": "up_is_good",
  "visibility": "public",
  "display_order": 20,
  "dependencies": ["gross_revenue", "refund_amount"],
  "version": 2
}
```

The renderer needs no `switch (name)`. It groups by `category`, orders by `display_order`, filters by
`visibility`, formats by `format` + `precision` + the period's currency, and colours the delta arrow
from `trend_direction`. Adding a KPI becomes a backend-only change: the dashboard grows a tile without
a front-end release, because there was never a hardcoded list of tiles to edit.

`CATALOG.grouped()` returns the shape a sectioned dashboard wants directly; `all()` is pre-sorted, so
every consumer shows the same order without each re-deriving it.

## 5. Versioning

`version` tracks the **meaning**, not the code.

Bump it when the business rule changes — a filter added, a status excluded, a denominator swapped. Do
not bump it for a typo in `display_name`, a new tag, or a faster implementation.

It matters because a number is only comparable to another number computed under the same definition. A
report saying *"net revenue: ₹12,50,000"* is not comparable to last quarter's if the meaning moved in
between — and today the only way to notice is folk memory. The version makes it checkable:
`to_calculator_metadata()` stamps `definition_version` into the metadata that rides along on every
`BusinessResult`, so a stored report can be traced back to the rules that produced it, and a
regenerated one can be flagged when they differ.

The intended progression: definitions live in code and are versioned by review; when a rule must
change without a deploy, the definition moves to a reference table (the pattern `order_status_rules`
already reserves in `ARCHITECTURE.md §9.1`) and `version` becomes a row, not a constant. This layer's
shape does not change when that happens — the catalogue is already an object, not a module import, so
it can be built from rows instead.

## 6. Future localization

Nothing here is localized yet, and the structure is what makes that cheap later.

`display_name`, `description`, and `business_notes` are the only human-language fields, and `name` is
deliberately not one of them. So a translation file keys off the stable internal name:

```
metrics.net_revenue.display_name  = "Net Revenue"   / "शुद्ध राजस्व"
metrics.net_revenue.description   = "Revenue from…" / "…"
```

Nothing else needs touching: `category`, `unit`, `format`, and `trend_direction` are closed enums, so
a locale bundle translates *those* once, not once per KPI. Number formatting is already separated from
the number — `format` + `precision` + the context's currency — so `₹12,50,000.00` and `$1,250,000.00`
are the same definition rendered under two locales, not two definitions.

This is why the vocabulary in `enums.py` is closed rather than free-form strings. Free text in `unit`
means the far side eventually writes `if unit == "INR" ... elif unit == "Rs"`, and that is not
translatable, it is a bug with a language flag.

## 7. Dynamic rendering

Because a definition fully describes presentation, a surface can be built from data:

- **Tiles** — `catalog.visible()` for the executive set, ordered, formatted, arrows coloured.
- **Sections** — `catalog.grouped()`, one panel per category.
- **Drill-down** — `dependencies` is a graph the UI can walk: *net revenue is gross revenue minus
  refunds* is renderable as a breakdown without the UI knowing what any of those mean.
- **Tooltips** — `description` and `business_notes` are already the copy. "What counts as revenue?"
  stops being a Slack question.
- **Admin** — `visibility` and `tags` drive which KPIs a given surface offers.

`is_derived()` distinguishes a KPI computed from the facts from one computed from other KPIs, which
is the difference between a leaf and a node when drawing that graph.

## 8. Executive report generation

The weekly report and the dashboard call the same business-logic layer (ADR-004) — that is what stops
their numbers diverging. The definitions extend that guarantee from the *numbers* to the *words*.

A report template needs a label, a format, a precision, an order, and a sentence explaining what the
metric is. Without this layer, every one of those is duplicated in the Jinja template and drifts:
the dashboard says "Net Revenue", the report says "Net Sales", and they are the same number. With it,
the template reads the definition — one label, one format, one description, both surfaces.

It also gives a generated report something to say about itself. `definition_version` on each result
means a report can state the rules it was produced under, and two reports can be compared with
confidence rather than hope.

## 9. Adding a metric (6B onward)

1. **Write the definition** in `definitions/<domain>.py`, next to its siblings. Decide the meaning
   first — that is a business conversation, not a coding one.
2. **Register it** on `CATALOG`.
3. **Write the calculator** in `calculators/<domain>/`, binding to the definition:
   `name = X.name`, `dependencies()` and `metadata()` from `X`.
4. **Test the formula**, not the metadata — the definition's own invariants are already tested here.
5. **Check the graph**: `CATALOG.unknown_dependencies()` must stay empty.

Author the definition and the calculator in the same change. A definition written ahead of its
formula is a guess wearing an authoritative label — which is precisely what this layer exists to
prevent. That is why `CATALOG` ships empty rather than pre-populated with declarations nobody has
implemented yet.

---

**See also:** `BUSINESS_LOGIC_ARCHITECTURE.md` (the engine, registry, and context this plugs into) ·
`ARCHITECTURE.md §5` (the additive-vs-ratio rule `MetricKind` encodes) · `DECISIONS.md` ADR-004 (KPIs
are computed, never stored).
