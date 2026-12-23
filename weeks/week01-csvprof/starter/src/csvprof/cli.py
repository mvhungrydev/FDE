"""Command-line entry point for csvprof."""

import json  # noqa: F401  (you will need this)
from importlib.metadata import version as package_version
from pathlib import Path  # noqa: F401  (you will need this)
from typing import Annotated  # noqa: F401  (you will need this)

import typer

from csvprof.profile import profile_rows  # noqa: F401  (you will need this)
from csvprof.reader import read_rows  # noqa: F401  (you will need this)

app = typer.Typer(help="Profile messy CSV files before you trust them.", no_args_is_help=True)


# TODO (Stage 6): write the `profile` command.
#
# Usage it must support:
#   csvprof profile PATH            prints render_table(report)
#   csvprof profile PATH --json     prints the report as indented JSON
#   csvprof profile PATH --strict   exits with code 1 if any column has bad dates
#
# Requirements:
#   - PATH is a typer.Argument that must exist and must not be a directory
#     (let Typer reject it: a missing file should exit with code 2)
#   - the --json option is stored in a parameter called as_json
#   - when --strict fails, print "Bad dates found." to stderr
#     (typer.echo(..., err=True)) and raise typer.Exit(code=1)
#   - give the command a one-line docstring: Typer shows it in --help


@app.command()
def version() -> None:
    """Print the installed csvprof version."""
    typer.echo(package_version("csvprof"))


def render_table(report: dict) -> str:
    """Format a report as a plain-text table for humans. (Provided: no TODO.)"""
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
