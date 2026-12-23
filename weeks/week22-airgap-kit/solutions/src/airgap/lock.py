"""Read a PEP 751 lockfile (pylock.toml) and choose a wheel per package for a target.

    uv export --format pylock.toml --no-dev > pylock.toml

pylock.toml is the standard lock format (PEP 751): every package, its exact version,
an environment marker, and every published file with its URL, size and sha256.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from packaging.markers import Marker  # noqa: F401 - used in TODO 2
from packaging.utils import (  # noqa: F401 - the wheel helpers are used in TODO 3
    InvalidWheelFilename,
    canonicalize_name,
    parse_wheel_filename,
)

from airgap.target import Target


@dataclass(frozen=True)
class File:
    url: str
    sha256: str
    size: int | None = None

    @property
    def filename(self) -> str:
        return Path(urlparse(self.url).path).name


@dataclass
class Package:
    name: str
    version: str | None
    marker: str | None = None
    wheels: list[File] = field(default_factory=list)
    sdist: File | None = None
    directory: str | None = None  # a local project (yours): build it into a wheel

    @property
    def key(self) -> str:
        return canonicalize_name(self.name)


class NoWheel(Exception):
    """No published wheel fits the target. You must build one, on a matching machine."""


def _file(raw: dict) -> File:
    return File(raw["url"], raw["hashes"]["sha256"], raw.get("size"))


def load(path: Path) -> list[Package]:
    data = tomllib.loads(path.read_text())
    packages = []
    for raw in data.get("packages", []):
        packages.append(
            Package(
                name=raw["name"],
                version=raw.get("version"),
                marker=raw.get("marker"),
                wheels=[_file(w) for w in raw.get("wheels", [])],
                sdist=_file(raw["sdist"]) if "sdist" in raw else None,
                directory=raw.get("directory", {}).get("path"),
            )
        )
    return packages


def applies(package: Package, target: Target) -> bool:
    """Does the target need this package at all? (A Windows-only package does not.)"""
    if not package.marker:
        return True
    return Marker(package.marker).evaluate(target.environment())


def best_wheel(package: Package, target: Target) -> File:
    """The wheel the target's pip would choose: the one whose best tag ranks highest."""
    rank = {tag: i for i, tag in enumerate(target.tags())}
    best: tuple[int, File] | None = None
    for wheel in package.wheels:
        try:
            _, _, _, tags = parse_wheel_filename(wheel.filename)
        except InvalidWheelFilename:
            continue
        positions = [rank[t] for t in tags if t in rank]
        if positions and (best is None or min(positions) < best[0]):
            best = (min(positions), wheel)
    if best is None:
        have = ", ".join(w.filename for w in package.wheels[:4]) or "none"
        raise NoWheel(
            f"{package.name} {package.version}: no wheel for this target "
            f"(published: {have}{' ...' if len(package.wheels) > 4 else ''})"
        )
    return best[1]
