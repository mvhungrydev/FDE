"""Command-line entry point for csvprof."""

import json
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Annotated

import typer

from csvprof.profile import profile_rows
from csvprof.reader import read_rows

app = typer.Typer(help="Profile messy CSV files before you trust them.", no_args_is_help=True)


@app.command()
def profile(
    path: Annotated[
        Path,
        typer.Argument(exists=True, dir_okay=False, readable=True, help="CSV file to profile."),
    ],
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
    strict: Annotated[
        bool, typer.Option(help="Exit with code 1 if any date column has bad values.")
    ] = False,
) -> None:
    """Report row count, nulls, distinct values and bad dates for each column."""
    headers, rows = read_rows(path)
    report = profile_rows(headers, rows)

    if as_json:
        typer.echo(json.dumps(report, indent=2))
    else:
        typer.echo(render_table(report))

    if strict and any(column["bad_dates"] for column in report["columns"]):
        typer.echo("Bad dates found.", err=True)
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the installed csvprof version."""
    typer.echo(package_version("csvprof"))


def render_table(report: dict) -> str:
    """Format a report as a plain-text table for humans."""
    lines = [f"Rows: {report['row_count']}", ""]
    lines.append(f"{'column':<20} {'nulls':>6} {'null %':>7} {'distinct':>9}  notes")
    for column in report["columns"]:
        notes = ""
        if column["is_date"]:
            bad = len(column["bad_dates"])
            notes = f"date, {bad} bad" if bad else "date"
        lines.append(
            f"{column['name']:<20} {column['nulls']:>6} {column['null_pct']:>7} "
            f"{column['distinct']:>9}  {notes}"
        )
    return "\n".join(lines)
