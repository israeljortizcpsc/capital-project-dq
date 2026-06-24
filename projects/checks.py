"""Pure data-quality logic, kept free of Django/DB so it is unit-testable.

`inspect_data` fetches rows as plain dicts and passes them here; tests call these
functions directly with hand-built rows. The split is deliberate: the detection
logic is the interesting part to test, and it shouldn't need a database to run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Iterable, Mapping, Optional, Sequence

from . import constants

# A row is just a field->value mapping (e.g. from QuerySet.values()).
Row = Mapping[str, object]
Number = float


def _to_float(value: object) -> Optional[float]:
    """Coerce a stored value to float, or None if absent/uncoercible.

    Decimals (cost fields) and ints (durations) both flow through here so the
    statistical checks can treat every numeric field uniformly.
    """
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        return float(value)
    return None


def percentile(values: Sequence[float], p: float) -> Optional[float]:
    """Linear-interpolated percentile (same method as numpy's default).

    Implemented by hand to avoid a numpy dependency for a handful of rows.
    Returns None for an empty input.
    """
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    # Rank position on a 0..n-1 index; interpolate between the bracketing samples.
    rank = (p / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] + (ordered[high] - ordered[low]) * frac


# --- Individual checks -----------------------------------------------------------

def missing_counts(rows: Iterable[Row], fields: Sequence[str]) -> dict[str, int]:
    """Count rows where each required field is missing (None or blank string)."""
    counts = {f: 0 for f in fields}
    for row in rows:
        for f in fields:
            value = row.get(f)
            if value is None or (isinstance(value, str) and value.strip() == ""):
                counts[f] += 1
    return counts


def negative_counts(rows: Iterable[Row], fields: Sequence[str]) -> dict[str, int]:
    """Count rows where each non-negative field holds a negative value."""
    counts = {f: 0 for f in fields}
    for row in rows:
        for f in fields:
            num = _to_float(row.get(f))
            if num is not None and num < 0:
                counts[f] += 1
    return counts


def fel_out_of_range_count(rows: Iterable[Row]) -> int:
    """Count rows whose fel_score falls outside the valid 0-10 band."""
    count = 0
    for row in rows:
        num = _to_float(row.get("fel_score"))
        if num is not None and not (constants.FEL_SCORE_MIN <= num <= constants.FEL_SCORE_MAX):
            count += 1
    return count


@dataclass
class OutlierResult:
    field: str
    threshold: Optional[float]
    count: int


def cost_outliers(
    rows: Iterable[Row], field_name: str, p: float = constants.OUTLIER_PERCENTILE
) -> OutlierResult:
    """Flag values strictly above the p-th percentile of the field.

    Negatives and missing values are excluded from the distribution so a few bad
    rows can't drag the threshold around. Outliers are a warning, not a failure.
    """
    values = [
        num
        for row in rows
        if (num := _to_float(row.get(field_name))) is not None and num >= 0
    ]
    threshold = percentile(values, p)
    if threshold is None:
        return OutlierResult(field=field_name, threshold=None, count=0)
    count = sum(1 for v in values if v > threshold)
    return OutlierResult(field=field_name, threshold=threshold, count=count)


# --- Aggregate report ------------------------------------------------------------

@dataclass
class DataQualityReport:
    total_rows: int
    missing: dict[str, int] = field(default_factory=dict)
    negatives: dict[str, int] = field(default_factory=dict)
    fel_out_of_range: int = 0
    outliers: list[OutlierResult] = field(default_factory=list)

    @property
    def hard_error_count(self) -> int:
        """Errors that should FAIL the run: missing required, negatives, bad FEL.

        Statistical outliers are intentionally excluded -- an outlier is
        suspicious, not provably wrong, so it warns rather than fails.
        """
        return (
            sum(self.missing.values())
            + sum(self.negatives.values())
            + self.fel_out_of_range
        )

    @property
    def warning_count(self) -> int:
        return sum(o.count for o in self.outliers)

    @property
    def passed(self) -> bool:
        return self.hard_error_count == 0


def build_report(rows: Sequence[Row]) -> DataQualityReport:
    """Run every check over `rows` and assemble a single report object."""
    return DataQualityReport(
        total_rows=len(rows),
        missing=missing_counts(rows, constants.REQUIRED_FIELDS),
        negatives=negative_counts(rows, constants.NON_NEGATIVE_FIELDS),
        fel_out_of_range=fel_out_of_range_count(rows),
        outliers=[
            cost_outliers(rows, "estimated_cost"),
            cost_outliers(rows, "actual_cost"),
        ],
    )
