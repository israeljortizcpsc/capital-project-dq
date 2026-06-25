# capital-project-dq

A small, focused **data-quality CLI** for capital-project benchmarking data, built
with Django. It ships two management commands that an internal data team would
actually run:

- **`seed_projects`** — generate synthetic capital-project records (no real data),
  with a configurable fraction intentionally corrupted.
- **`inspect_data`** — scan the table and print a readable data-quality report,
  exiting non-zero on failure so it can gate a CI pipeline.

There is no web UI by design — this is a back-office data tool, so it lives where
that work happens: the command line.

## What it checks

`inspect_data` runs four families of check over the `CapitalProject` table:

| Category | Examples | Effect |
|---|---|---|
| **Missing** required fields | null `name`, dropped `estimated_cost` | hard error → FAIL |
| **Negative** values | negative cost or duration | hard error → FAIL |
| **Out-of-range** | `fel_score` outside 0–10 | hard error → FAIL |
| **Statistical outliers** | `actual_cost` above the 99th percentile | warning only |

A run **FAILs** (exit code 1) if there is any hard error. Statistical outliers are
reported but never fail the run — see [Design decisions](#design-decisions).

## The data model

`CapitalProject` mirrors fields you'd benchmark in the capital-projects world
(oil & gas, chemicals, mining, power, renewables):

`name`, `sector`, `phase` (FEL1–FEL3 / execution / closeout), `region`,
`size_band`, `estimated_cost`, `actual_cost`, `planned_duration_days`,
`actual_duration_days`, `fel_score` (0–10 Front-End Loading maturity index).

Numeric and name fields are nullable so the schema tolerates the same dirtiness
real ingested data carries.

## Quick start

```bash
# 1. Environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Create the SQLite schema
python manage.py migrate

# 3. Seed data (15% intentionally dirty, reproducible with --seed)
python manage.py seed_projects --count 500 --dirty-fraction 0.15 --seed 7 --fresh

# 4. Inspect — exits 1 because the seeded data contains errors
python manage.py inspect_data
echo "exit code: $?"
```

### Command reference

`seed_projects`
| Flag | Default | Meaning |
|---|---|---|
| `--count N` | 500 | number of rows to create |
| `--dirty-fraction F` | 0.15 | fraction (0.0–1.0) intentionally corrupted |
| `--seed N` | none | RNG seed for a reproducible dataset |
| `--fresh` | off | delete existing rows before seeding |

`inspect_data`
| Flag | Default | Meaning |
|---|---|---|
| `--no-exit-code` | off | always exit 0, even on FAIL (local exploration) |

## Sample output

```
───────────────────── Capital Project Data-Quality Report ──────────────────────
Total rows scanned: 500

               Hard errors (drive PASS/FAIL)
┏━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━┳━━━━━━━━━━━┓
┃ Check        ┃ Field                 ┃ Count ┃ % of rows ┃
┡━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━╇━━━━━━━━━━━┩
│ missing      │ name                  │    16 │      3.2% │
│ missing      │ estimated_cost        │     5 │      1.0% │
│ missing      │ actual_cost           │     4 │      0.8% │
│ negative     │ actual_cost           │    14 │      2.8% │
│ negative     │ actual_duration_days  │    14 │      2.8% │
│ out-of-range │ fel_score (0-10)      │    13 │      2.6% │
└──────────────┴───────────────────────┴───────┴───────────┘
     Statistical outliers (warnings only)
┏━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━┳━━━━━━━┓
┃ Field          ┃   > p99 threshold ┃ Count ┃
┡━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━╇━━━━━━━┩
│ estimated_cost │  7,589,964,867.38 │     5 │
│ actual_cost    │ 11,855,223,268.99 │     5 │
└────────────────┴───────────────────┴───────┘

FAIL -- 66 hard error(s), 10 warning(s).
```

(`rich` renders the tables; if `rich` isn't installed the command prints an
equivalent plain-text report.)

## Tests

```bash
pytest -q
```

The suite (`projects/tests/test_checks.py`) exercises the detection logic
directly against plain dicts — no database required — covering percentile
interpolation, the missing/negative/range checks, outlier handling, and the
PASS/FAIL policy.

## Design decisions

- **Detection logic is separated from the command.** All checks live in
  `projects/checks.py` as pure functions over plain dicts; `inspect_data` is a
  thin wrapper that pulls rows via `QuerySet.values()` and renders the result.
  This keeps the interesting logic unit-testable without spinning up the command
  or a database, and makes it reusable (e.g. from a future API or scheduled job).

- **Outlier method: 99th percentile, reported as a warning.** Cost data is
  heavily right-skewed (a mega-project legitimately costs 1000× a small one), so
  a mean/standard-deviation rule would flag many valid large projects. A simple
  percentile is robust to skew and trivial to explain. The threshold is computed
  with linear interpolation (numpy's default method) but implemented by hand to
  avoid a numpy dependency for a handful of rows. Crucially, an outlier is
  *suspicious, not provably wrong* — so it warns rather than fails. Negatives and
  missing values are excluded from the distribution so a few bad rows can't drag
  the threshold around (they're caught by their own checks instead).

- **Why the exit code matters.** `inspect_data` raises `SystemExit(1)` when there
  are hard errors. That single non-zero exit is what lets the command act as a
  **CI gate**: drop it into a pipeline step after a data load and the build fails
  loudly the moment bad data appears, instead of letting it flow silently
  downstream into benchmarks. `--no-exit-code` exists for local exploration where
  you want the report without failing your shell.

- **Single source of truth for vocab and ranges.** Sectors, phases, regions, size
  bands, and the validity ranges all live in `projects/constants.py`, shared by
  the model, the seeder, and the inspector, so the three can't drift apart.

- **`DecimalField` for money.** Costs use `DecimalField`, not float, to avoid
  binary-float rounding; `fel_score` stays a float since it's an index, not money.
```
