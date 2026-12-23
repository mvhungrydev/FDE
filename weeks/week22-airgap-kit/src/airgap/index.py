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
    # TODO 5: group wheels by normalised project; write both levels of HTML
    raise NotImplementedError("TODO 5")


def _relative(index: Path, wheels: Path) -> str:
    """The wheels folder as seen from the index's parent folder (they are siblings)."""
    return wheels.resolve().relative_to(index.resolve().parent).as_posix()
