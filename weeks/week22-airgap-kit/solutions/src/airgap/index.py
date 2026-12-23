"""A PEP 503 "simple" index from a folder of wheels.

pip and uv can install from any folder laid out like PyPI's simple index, served by any
static web server (nginx, `python -m http.server`, an S3 bucket, an Artifactory generic
repo) or even straight from disk with a file:// URL:

    pip install --index-url file:///opt/bundle/simple ...
"""

from __future__ import annotations

import html  # noqa: F401 - used in TODO 5
import re
from pathlib import Path

from packaging.utils import parse_wheel_filename  # noqa: F401 - used in TODO 5

from airgap.fetch import sha256_of  # noqa: F401 - used in TODO 5


def normalize(name: str) -> str:
    """PEP 503: lowercase, runs of -, _ and . become a single -."""
    return re.sub(r"[-_.]+", "-", name).lower()


def build_index(wheels: Path, out: Path) -> dict[str, list[str]]:
    """Write out/index.html and out/<project>/index.html. Links point at the wheels with a
    #sha256= fragment, so the installer checks every download. Returns project -> files."""
    projects: dict[str, list[Path]] = {}
    for wheel in sorted(wheels.glob("*.whl")):
        name, *_ = parse_wheel_filename(wheel.name)
        projects.setdefault(normalize(str(name)), []).append(wheel)
    out.mkdir(parents=True, exist_ok=True)
    top = ["<!DOCTYPE html>", "<html><body>"]
    for project, files in sorted(projects.items()):
        top.append(f'<a href="{project}/">{project}</a><br/>')
        page = ["<!DOCTYPE html>", f"<html><body><h1>{project}</h1>"]
        for wheel in files:
            href = f"../../{_relative(out, wheels)}/{wheel.name}"  # page is out/<project>/
            page.append(
                f'<a href="{html.escape(href)}#sha256={sha256_of(wheel)}">'
                f"{html.escape(wheel.name)}</a><br/>"
            )
        page.append("</body></html>")
        (out / project).mkdir(exist_ok=True)
        (out / project / "index.html").write_text("\n".join(page) + "\n")
    top.append("</body></html>")
    (out / "index.html").write_text("\n".join(top) + "\n")
    return {p: [w.name for w in files] for p, files in projects.items()}


def _relative(index: Path, wheels: Path) -> str:
    """The wheels folder as seen from the index's parent folder (they are siblings)."""
    return wheels.resolve().relative_to(index.resolve().parent).as_posix()
