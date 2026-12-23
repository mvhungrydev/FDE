"""Command-line entry point for csvprof."""

import json
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError

from csvprof.checks import run_checks
from csvprof.config import build_checks, load_config
from csvprof.models import FileProfile, Finding
from csvprof.profile import profile_rows
from csvprof.reader import read_rows
from csvprof.records import Customer, validate_rows

app = typer.Typer(help="Profile messy CSV files before you trust them.", no_args_is_help=True)

CsvPath = Annotated[
    Path, typer.Argument(exists=True, dir_okay=False, readable=True, help="CSV file to read.")
]


@app.command()
def profile(
    path: CsvPath,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
    strict: Annotated[
        bool, typer.Option(help="Exit with code 1 if any date column has bad values.")
    ] = False,
) -> None:
    """Report row count, nulls, distinct values and bad dates for each column."""
    headers, rows = read_rows(path)
    report = profile_rows(headers, rows)

    if as_json:
        typer.echo(json.dumps(report.to_dict(), indent=2))
    else:
        typer.echo(render_table(report))

    if strict and any(column.bad_dates for column in report.columns):
        typer.echo("Bad dates found.", err=True)
        raise typer.Exit(code=1)


@app.command()
def check(
    path: CsvPath,
    config_path: Annotated[
        Path | None,
        typer.Option("--config", exists=True, dir_okay=False, help="TOML settings file."),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
) -> None:
    """Run data-quality checks and exit with code 1 if any reach the fail_on level."""
    try:
        config = load_config(config_path)
    except ValidationError as exc:
        typer.echo(f"Invalid config file {config_path}:\n{exc}", err=True)
        raise typer.Exit(code=2) from exc

    headers, rows = read_rows(path)
    findings = run_checks(build_checks(config), headers, rows, profile_rows(headers, rows))

    if as_json:
        typer.echo(json.dumps([finding.to_dict() for finding in findings], indent=2))
    elif findings:
        typer.echo("\n".join(render_finding(finding) for finding in findings))
    else:
        typer.echo("No issues found.")

    if any(finding.severity.rank >= config.fail_on.rank for finding in findings):
        raise typer.Exit(code=1)


@app.command()
def validate(
    path: CsvPath,
    out: Annotated[
        Path | None, typer.Option(help="Write valid rows to this file as JSON lines.")
    ] = None,
) -> None:
    """Validate every row as a Customer record and report the rows that fail."""
    _, rows = read_rows(path)
    valid, errors = validate_rows(rows, Customer)

    for error in errors:
        typer.echo(f"row {error.row:<4} {error.field:<15} {error.message}  (got {error.value!r})")
    rejected = len({error.row for error in errors})
    typer.echo(f"{len(valid)} valid, {rejected} rejected")

    if out is not None:
        out.write_text("".join(record.model_dump_json() + "\n" for record in valid))

    if errors:
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the installed csvprof version."""
    typer.echo(package_version("csvprof"))


def render_table(report: FileProfile) -> str:
    """Format a report as a plain-text table for humans."""
    lines = [f"Rows: {report.row_count}", ""]
    lines.append(f"{'column':<20} {'nulls':>6} {'null %':>7} {'distinct':>9}  notes")
    for column in report.columns:
        notes = ""
        if column.is_date:
            bad = len(column.bad_dates)
            notes = f"date, {bad} bad" if bad else "date"
        lines.append(
            f"{column.name:<20} {column.nulls:>6} {column.null_pct:>7} "
            f"{column.distinct:>9}  {notes}"
        )
    return "\n".join(lines)


def render_finding(finding: Finding) -> str:
    """Format one finding as a single line."""
    rows = f" (rows {', '.join(map(str, finding.rows))})" if finding.rows else ""
    column = finding.column or "-"
    return f"{finding.severity.upper():<8} {finding.check:<14} {column:<16} {finding.message}{rows}"
