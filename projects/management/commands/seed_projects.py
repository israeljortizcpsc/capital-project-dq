"""`seed_projects` -- generate synthetic capital-project rows.

A configurable fraction of rows are intentionally "dirty" (missing fields,
negatives, out-of-range scores, cost outliers) so that `inspect_data` has
something to find. All data is synthetic; no real project data is used.
"""
from __future__ import annotations

import random
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from projects import constants
from projects.models import CapitalProject

# Plausible cost (USD) and duration ranges per size band, used to generate
# clean rows that "look" right before dirt is optionally applied.
SIZE_BAND_PROFILE: dict[str, dict[str, tuple[float, float]]] = {
    "small": {"cost": (5e6, 50e6), "days": (180, 540)},
    "medium": {"cost": (50e6, 500e6), "days": (365, 1095)},
    "large": {"cost": (500e6, 2e9), "days": (730, 1825)},
    "mega": {"cost": (2e9, 8e9), "days": (1095, 3650)},
}

# The distinct ways a row can be corrupted; one is chosen at random per dirty row
# so the inspector exercises every category of check.
DIRT_KINDS = [
    "missing_name",
    "missing_cost",
    "negative_cost",
    "negative_duration",
    "fel_out_of_range",
    "cost_outlier",
]


class Command(BaseCommand):
    help = "Generate N synthetic capital-project records, a fraction intentionally dirty."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--count", type=int, default=500, help="Number of rows to create (default 500)."
        )
        parser.add_argument(
            "--dirty-fraction",
            type=float,
            default=0.15,
            help="Fraction of rows (0.0-1.0) to intentionally corrupt (default 0.15).",
        )
        parser.add_argument(
            "--seed", type=int, default=None, help="RNG seed for reproducible datasets."
        )
        parser.add_argument(
            "--fresh",
            action="store_true",
            help="Delete existing rows before seeding.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        count: int = options["count"]
        dirty_fraction: float = options["dirty_fraction"]
        seed: int | None = options["seed"]

        if count < 0:
            self.stderr.write("--count must be >= 0")
            return
        if not 0.0 <= dirty_fraction <= 1.0:
            self.stderr.write("--dirty-fraction must be between 0.0 and 1.0")
            return

        rng = random.Random(seed)

        if options["fresh"]:
            deleted, _ = CapitalProject.objects.all().delete()
            self.stdout.write(f"Deleted {deleted} existing row(s).")

        # Decide up front exactly which row indexes are dirty so the realized
        # dirty count matches --dirty-fraction precisely (not just in expectation).
        n_dirty = round(count * dirty_fraction)
        dirty_indexes = set(rng.sample(range(count), n_dirty)) if count else set()

        rows = [
            self._build_row(rng, dirty=(i in dirty_indexes)) for i in range(count)
        ]
        # bulk_create skips auto_now_add, so created_at is set by the DB default
        # path; fine here since we don't rely on created_at for the checks.
        CapitalProject.objects.bulk_create(rows, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {count} project(s): {n_dirty} dirty, {count - n_dirty} clean."
            )
        )

    def _build_row(self, rng: random.Random, *, dirty: bool) -> CapitalProject:
        """Build one clean row, then corrupt it if `dirty`."""
        size_band = rng.choice([code for code, _ in constants.SIZE_BANDS])
        profile = SIZE_BAND_PROFILE[size_band]

        lo, hi = profile["cost"]
        estimated_cost = Decimal(round(rng.uniform(lo, hi), 2))
        # Actuals drift around the estimate (capital projects routinely overrun).
        actual_cost = (estimated_cost * Decimal(str(round(rng.uniform(0.8, 1.6), 3)))).quantize(
            Decimal("0.01")
        )

        d_lo, d_hi = profile["days"]
        planned_duration_days = int(rng.uniform(d_lo, d_hi))
        actual_duration_days = int(planned_duration_days * rng.uniform(0.85, 1.7))

        row = CapitalProject(
            name=self._make_name(rng),
            sector=rng.choice([code for code, _ in constants.SECTORS]),
            phase=rng.choice([code for code, _ in constants.PHASES]),
            region=rng.choice([code for code, _ in constants.REGIONS]),
            size_band=size_band,
            estimated_cost=estimated_cost,
            actual_cost=actual_cost,
            planned_duration_days=planned_duration_days,
            actual_duration_days=actual_duration_days,
            fel_score=round(rng.uniform(2.0, 9.5), 1),
        )

        if dirty:
            self._corrupt(rng, row)
        return row

    @staticmethod
    def _make_name(rng: random.Random) -> str:
        adjectives = ["North", "Coastal", "Highland", "Delta", "Summit", "Basin", "Horizon"]
        nouns = ["Terminal", "Pipeline", "Expansion", "Facility", "Complex", "Upgrade", "Platform"]
        return f"{rng.choice(adjectives)} {rng.choice(nouns)} {rng.randint(1, 99)}"

    @staticmethod
    def _corrupt(rng: random.Random, row: CapitalProject) -> None:
        """Apply exactly one category of corruption to a row, in place."""
        kind = rng.choice(DIRT_KINDS)
        if kind == "missing_name":
            row.name = None
        elif kind == "missing_cost":
            # Drop one of the two cost fields at random.
            if rng.random() < 0.5:
                row.estimated_cost = None
            else:
                row.actual_cost = None
        elif kind == "negative_cost":
            row.actual_cost = -(row.actual_cost or Decimal("1000000"))
        elif kind == "negative_duration":
            row.actual_duration_days = -abs(row.actual_duration_days or 100)
        elif kind == "fel_out_of_range":
            # Push outside 0-10 in either direction.
            row.fel_score = rng.choice([-2.0, 11.5, 14.0, 99.0])
        elif kind == "cost_outlier":
            # 10-50x a normal actual: trips the p99 statistical-outlier check
            # without being a "hard error" like a negative.
            row.actual_cost = (row.actual_cost or Decimal("1000000")) * Decimal(
                rng.randint(10, 50)
            )
