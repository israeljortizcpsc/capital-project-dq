"""Data model for a single synthetic capital-project record."""
from __future__ import annotations

from django.db import models

from . import constants


class CapitalProject(models.Model):
    """One capital project as it would appear in an internal benchmarking dataset.

    Numeric and name fields are nullable on purpose: the seeder injects missing
    values to exercise the data-quality checks, so the schema has to tolerate the
    same dirtiness real ingested data would.
    """

    name = models.CharField(max_length=200, null=True, blank=True)
    sector = models.CharField(max_length=20, choices=constants.SECTORS)
    phase = models.CharField(max_length=20, choices=constants.PHASES)
    region = models.CharField(max_length=20, choices=constants.REGIONS)
    size_band = models.CharField(max_length=20, choices=constants.SIZE_BANDS)

    # DecimalField (not Float) for money: avoids binary-float rounding on costs.
    estimated_cost = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    actual_cost = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )

    planned_duration_days = models.IntegerField(null=True, blank=True)
    actual_duration_days = models.IntegerField(null=True, blank=True)

    # 0-10 Front-End Loading maturity score; FloatField since it's an index, not money.
    fel_score = models.FloatField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.name or '<unnamed>'} ({self.get_sector_display()})"
