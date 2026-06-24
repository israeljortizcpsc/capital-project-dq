You are helping me build a small, polished internal tool for my software portfolio. I will be
applying for a Web Applications Developer role at a capital-project benchmarking company, so the
tool should reflect that world. Keep the scope tight — this is a half-day project, not a platform.

GOAL
A standalone Django project exposing two management commands that an internal data team would
actually use:
  1) `seed_projects` — generates N synthetic capital-project records (no real data) with realistic
     fields: name, sector (oil&gas/chemicals/mining/power/renewables), phase, region, size_band,
     estimated_cost, actual_cost, planned_duration_days, actual_duration_days, fel_score (0-10).
     Make a configurable fraction of rows intentionally dirty (missing fields, negatives, outliers).
  2) `inspect_data` — scans the table and prints a clean, readable data-quality report:
     row counts, % missing per field, out-of-range/negative values, statistical outliers
     (e.g. cost > p99), and a final PASS/FAIL summary with an exit code.

STACK & CONSTRAINTS
- Python + Django (SQLite is fine). One app called `projects`. Type hints throughout.
- No web UI needed — this is a CLI/management-command tool on purpose.
- Use only the standard library + Django + (optionally) `rich` for nice table output.

BUILD ORDER (commit after each step with a clear message)
1. Scaffold the Django project + `projects` app + the model + a migration.
2. Implement `seed_projects` with a `--count` and `--dirty-fraction` flag.
3. Implement `inspect_data` with the checks above and a non-zero exit code on FAIL.
4. Write tests (pytest-django) for the dirty-data detection logic.
5. Write a README: what it does, how to run it, sample output, and a short "design decisions"
   section explaining the outlier method and why the exit code matters for CI.

QUALITY BAR
- Initialize git and make small, meaningful commits.
- Every non-obvious decision gets a one-line comment so I can defend it in an interview.
- Pause and ask me before adding anything beyond this scope. Start by proposing the file
  structure and the model fields, then build once I confirm.
