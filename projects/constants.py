"""Domain vocabulary and validity ranges for capital projects.

Single source of truth shared by the model, the seeder, and the inspector so the
three never drift apart. Keeping the valid ranges here (rather than inline in the
checks) means an interviewer can see exactly what "clean" means in one place.
"""
from __future__ import annotations

from typing import Final

# --- Categorical vocabularies (value, human-label) -------------------------------
SECTORS: Final = [
    ("oil_gas", "Oil & Gas"),
    ("chemicals", "Chemicals"),
    ("mining", "Mining"),
    ("power", "Power"),
    ("renewables", "Renewables"),
]

# FEL = Front-End Loading, the standard capital-project maturity gating used in
# benchmarking (e.g. IPA). FEL1->FEL3 are pre-sanction definition stages.
PHASES: Final = [
    ("fel1", "FEL1 - Appraise"),
    ("fel2", "FEL2 - Select"),
    ("fel3", "FEL3 - Define"),
    ("execution", "Execution"),
    ("closeout", "Closeout"),
]

REGIONS: Final = [
    ("n_america", "North America"),
    ("s_america", "South America"),
    ("europe", "Europe"),
    ("mea", "Middle East & Africa"),
    ("apac", "Asia-Pacific"),
]

SIZE_BANDS: Final = [
    ("small", "Small (<$50M)"),
    ("medium", "Medium ($50M-$500M)"),
    ("large", "Large ($500M-$2B)"),
    ("mega", "Mega (>$2B)"),
]

# --- Validity ranges (used by inspect_data's range checks) -----------------------
# fel_score is a 0-10 maturity index; anything outside this band is a data error.
FEL_SCORE_MIN: Final = 0.0
FEL_SCORE_MAX: Final = 10.0

# Fields that must never be negative; a negative is an unambiguous data error.
NON_NEGATIVE_FIELDS: Final = [
    "estimated_cost",
    "actual_cost",
    "planned_duration_days",
    "actual_duration_days",
]

# Fields that must be present for a row to be usable downstream. Missing any of
# these is treated as a hard error (drives the FAIL exit code).
REQUIRED_FIELDS: Final = [
    "name",
    "estimated_cost",
    "actual_cost",
    "planned_duration_days",
    "actual_duration_days",
    "fel_score",
]

# Percentile used for the statistical-outlier check on cost. Reported as a
# warning only -- an outlier is suspicious, not necessarily wrong.
OUTLIER_PERCENTILE: Final = 99
