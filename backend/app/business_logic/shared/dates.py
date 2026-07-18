"""Date primitives for the business-logic layer.

:class:`DateRange` is the period every KPI is computed over. It is inclusive at both ends because
that is how the business talks about a period ("1st to 31st" includes the 31st) and how a report
header reads; a half-open range would quietly drop the last day of every month.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from app.business_logic.exceptions import BusinessLogicError


@dataclass(frozen=True, slots=True)
class DateRange:
    """An inclusive ``[start, end]`` period."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.start > self.end:
            raise BusinessLogicError(
                f"DateRange start ({self.start}) is after end ({self.end}).",
                detail={"start": str(self.start), "end": str(self.end)},
            )

    @property
    def days(self) -> int:
        """Number of days covered, inclusive (a single-day range is 1, never 0)."""
        return (self.end - self.start).days + 1

    def contains(self, moment: date) -> bool:
        return self.start <= moment <= self.end

    def iter_days(self) -> Iterator[date]:
        for offset in range(self.days):
            yield self.start + timedelta(days=offset)

    def previous(self) -> DateRange:
        """The immediately preceding period of equal length.

        Used for period-over-period comparison. Equal length matters: comparing a 31-day month with a
        28-day one would attribute a calendar artefact to the business.
        """
        end = self.start - timedelta(days=1)
        return DateRange(start=end - timedelta(days=self.days - 1), end=end)

    def overlaps(self, other: DateRange) -> bool:
        return self.start <= other.end and other.start <= self.end

    def __str__(self) -> str:
        return f"{self.start.isoformat()}..{self.end.isoformat()}"


def last_n_days(n: int, *, today: date) -> DateRange:
    """The ``n``-day window ending on (and including) ``today``.

    ``today`` is required rather than defaulted: a KPI that silently reads the clock is untestable and
    non-reproducible. The caller decides what "now" means.
    """
    if n < 1:
        raise BusinessLogicError(f"last_n_days needs n >= 1, got {n}.")
    return DateRange(start=today - timedelta(days=n - 1), end=today)
