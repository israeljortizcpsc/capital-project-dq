"""`inspect_data` -- scan the table and print a data-quality report.

Thin CLI wrapper over `projects.checks`: it pulls rows out of the DB, hands them
to the pure check functions, renders the result with `rich`, and exits non-zero
on FAIL so the command can gate a CI pipeline.
"""
from __future__ import annotations

import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from projects import checks, constants
from projects.models import CapitalProject

try:
    from rich.console import Console
    from rich.table import Table

    _RICH = True
except ImportError:  # rich is optional; fall back to plain text if absent.
    _RICH = False


class Command(BaseCommand):
    help = "Scan CapitalProject rows and print a data-quality report (non-zero exit on FAIL)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--no-exit-code",
            action="store_true",
            help="Always exit 0, even on FAIL (useful for local exploration).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        # .values() returns plain dicts -> keeps the checks module DB-agnostic.
        rows = list(CapitalProject.objects.values())
        report = checks.build_report(rows)

        if _RICH:
            self._render_rich(report)
        else:
            self._render_plain(report)

        # SystemExit is how a management command signals a shell exit code; CI
        # treats any non-zero as a failed step, which is the whole point.
        if not report.passed and not options["no_exit_code"]:
            raise SystemExit(1)

    # --- rich rendering ----------------------------------------------------------

    def _render_rich(self, report: checks.DataQualityReport) -> None:
        console = Console()
        console.print()
        console.rule("[bold]Capital Project Data-Quality Report[/bold]")
        console.print(f"Total rows scanned: [bold]{report.total_rows}[/bold]\n")

        if report.total_rows == 0:
            console.print("[yellow]No rows found. Run seed_projects first.[/yellow]")

        # Missing / out-of-range (hard errors).
        errs = Table(title="Hard errors (drive PASS/FAIL)", show_lines=False)
        errs.add_column("Check")
        errs.add_column("Field")
        errs.add_column("Count", justify="right")
        errs.add_column("% of rows", justify="right")
        for field_name, count in report.missing.items():
            errs.add_row("missing", field_name, str(count), self._pct(count, report.total_rows))
        for field_name, count in report.negatives.items():
            errs.add_row("negative", field_name, str(count), self._pct(count, report.total_rows))
        errs.add_row(
            "out-of-range",
            "fel_score (0-10)",
            str(report.fel_out_of_range),
            self._pct(report.fel_out_of_range, report.total_rows),
        )
        console.print(errs)

        # Outliers (warnings only).
        outl = Table(title="Statistical outliers (warnings only)")
        outl.add_column("Field")
        outl.add_column(f"> p{constants.OUTLIER_PERCENTILE} threshold", justify="right")
        outl.add_column("Count", justify="right")
        for o in report.outliers:
            threshold = f"{o.threshold:,.2f}" if o.threshold is not None else "n/a"
            outl.add_row(o.field, threshold, str(o.count))
        console.print(outl)

        self._render_summary_rich(console, report)

    def _render_summary_rich(self, console: "Console", report: checks.DataQualityReport) -> None:
        status = "PASS" if report.passed else "FAIL"
        color = "green" if report.passed else "red"
        console.print()
        console.print(
            f"[bold {color}]{status}[/bold {color}] -- "
            f"{report.hard_error_count} hard error(s), {report.warning_count} warning(s)."
        )

    # --- plain-text fallback -----------------------------------------------------

    def _render_plain(self, report: checks.DataQualityReport) -> None:
        out = self.stdout.write
        out("\n=== Capital Project Data-Quality Report ===")
        out(f"Total rows scanned: {report.total_rows}\n")
        out("Hard errors (drive PASS/FAIL):")
        for field_name, count in report.missing.items():
            out(f"  missing      {field_name:<22} {count:>6}  {self._pct(count, report.total_rows)}")
        for field_name, count in report.negatives.items():
            out(f"  negative     {field_name:<22} {count:>6}  {self._pct(count, report.total_rows)}")
        out(f"  out-of-range fel_score (0-10)        {report.fel_out_of_range:>6}  "
            f"{self._pct(report.fel_out_of_range, report.total_rows)}")
        out("\nStatistical outliers (warnings only):")
        for o in report.outliers:
            threshold = f"{o.threshold:,.2f}" if o.threshold is not None else "n/a"
            out(f"  {o.field:<22} > p{constants.OUTLIER_PERCENTILE} {threshold:>18}  count={o.count}")
        status = "PASS" if report.passed else "FAIL"
        out(f"\n{status} -- {report.hard_error_count} hard error(s), {report.warning_count} warning(s).")

    @staticmethod
    def _pct(count: int, total: int) -> str:
        return f"{(100.0 * count / total):.1f}%" if total else "0.0%"
