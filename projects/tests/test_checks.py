"""Tests for the dirty-data detection logic in projects.checks.

These run against plain dicts (no DB needed), mirroring how inspect_data feeds
QuerySet.values() into the same functions. The point is to pin down exactly what
counts as dirty and what drives PASS/FAIL.
"""
from __future__ import annotations

from decimal import Decimal

from projects import checks


def _clean_row(**overrides: object) -> dict[str, object]:
    """A fully valid row; tests override single fields to introduce one defect."""
    row: dict[str, object] = {
        "name": "North Terminal 12",
        "sector": "oil_gas",
        "phase": "execution",
        "region": "europe",
        "size_band": "large",
        "estimated_cost": Decimal("1000000.00"),
        "actual_cost": Decimal("1100000.00"),
        "planned_duration_days": 800,
        "actual_duration_days": 900,
        "fel_score": 7.5,
    }
    row.update(overrides)
    return row


# --- percentile --------------------------------------------------------------

def test_percentile_endpoints_and_midpoint() -> None:
    values = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert checks.percentile(values, 0) == 10.0
    assert checks.percentile(values, 100) == 50.0
    assert checks.percentile(values, 50) == 30.0  # interpolated median


def test_percentile_empty_is_none() -> None:
    assert checks.percentile([], 99) is None


# --- missing -----------------------------------------------------------------

def test_missing_detects_none_and_blank_name() -> None:
    rows = [_clean_row(name=None), _clean_row(name="   "), _clean_row()]
    counts = checks.missing_counts(rows, ["name", "actual_cost"])
    assert counts["name"] == 2  # None and whitespace-only both count as missing
    assert counts["actual_cost"] == 0


def test_missing_counts_dropped_cost() -> None:
    rows = [_clean_row(estimated_cost=None), _clean_row()]
    counts = checks.missing_counts(rows, ["estimated_cost"])
    assert counts["estimated_cost"] == 1


# --- negatives ---------------------------------------------------------------

def test_negative_costs_and_durations_flagged() -> None:
    rows = [
        _clean_row(actual_cost=Decimal("-500.00")),
        _clean_row(actual_duration_days=-10),
        _clean_row(),  # clean, must not be flagged
    ]
    counts = checks.negative_counts(
        rows, ["actual_cost", "actual_duration_days"]
    )
    assert counts["actual_cost"] == 1
    assert counts["actual_duration_days"] == 1


def test_zero_is_not_negative() -> None:
    rows = [_clean_row(actual_cost=Decimal("0.00"))]
    assert checks.negative_counts(rows, ["actual_cost"])["actual_cost"] == 0


# --- fel_score range ---------------------------------------------------------

def test_fel_out_of_range_both_directions() -> None:
    rows = [
        _clean_row(fel_score=-2.0),   # below 0
        _clean_row(fel_score=14.0),   # above 10
        _clean_row(fel_score=0.0),    # boundary, valid
        _clean_row(fel_score=10.0),   # boundary, valid
        _clean_row(),                 # valid
    ]
    assert checks.fel_out_of_range_count(rows) == 2


def test_fel_missing_is_not_out_of_range() -> None:
    # Missing is a separate check; a None fel_score must not be double-counted here.
    assert checks.fel_out_of_range_count([_clean_row(fel_score=None)]) == 0


# --- outliers ----------------------------------------------------------------

def test_cost_outlier_flags_extreme_value() -> None:
    # 99 normal rows plus one 100x spike; the spike sits above p99.
    rows = [_clean_row(actual_cost=Decimal("1000000.00")) for _ in range(99)]
    rows.append(_clean_row(actual_cost=Decimal("100000000.00")))
    result = checks.cost_outliers(rows, "actual_cost", p=99)
    assert result.count >= 1
    assert result.threshold is not None


def test_negatives_excluded_from_outlier_distribution() -> None:
    # A negative must not pollute the percentile; it's caught by the negative check.
    rows = [_clean_row(actual_cost=Decimal("-9999999.00"))] + [
        _clean_row(actual_cost=Decimal("1000000.00")) for _ in range(10)
    ]
    result = checks.cost_outliers(rows, "actual_cost", p=99)
    # Threshold reflects only the non-negative values (~1,000,000).
    assert result.threshold is not None and result.threshold > 0


# --- aggregate report / PASS-FAIL --------------------------------------------

def test_clean_dataset_passes() -> None:
    report = checks.build_report([_clean_row() for _ in range(20)])
    assert report.hard_error_count == 0
    assert report.passed is True


def test_hard_error_fails_but_outlier_alone_does_not() -> None:
    # One negative cost => hard error => FAIL.
    bad = checks.build_report([_clean_row(actual_cost=Decimal("-1.00"))])
    assert bad.passed is False
    assert bad.hard_error_count == 1


def test_outliers_are_warnings_not_failures() -> None:
    # A spike produces a warning but the dataset still PASSes (no hard errors).
    rows = [_clean_row(actual_cost=Decimal("1000000.00")) for _ in range(99)]
    rows.append(_clean_row(actual_cost=Decimal("500000000.00")))
    report = checks.build_report(rows)
    assert report.warning_count >= 1
    assert report.passed is True


def test_report_totals_match_input() -> None:
    report = checks.build_report([_clean_row() for _ in range(7)])
    assert report.total_rows == 7
