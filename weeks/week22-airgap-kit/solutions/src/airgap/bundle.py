"""Build a bundle you can carry across an air gap, and check it on the other side.

bundle/
  wheels/            every wheel the target needs, your own projects included
  simple/            a PEP 503 index over wheels/ (for pip, uv or an Artifactory import)
  requirements.txt   exact pins with --hash lines: pip refuses anything else
  manifest.json      what is inside, for whom, built from which lock
  install.sh         creates a virtualenv and installs with no network at all
  SHA256SUMS         every file's hash, checked before installing
"""

from __future__ import annotations

import gzip
import io
import json  # noqa: F401 - used in TODO 6 and 7
import os
import subprocess
import tarfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx

from airgap.fetch import fetch, sha256_of
from airgap.index import build_index, normalize  # noqa: F401 - normalize in TODO 6
from airgap.lock import NoWheel, Package, applies, best_wheel, load
from airgap.target import Target

Builder = Callable[[Path, Path], Path]  # (project folder, out folder) -> built wheel

INSTALL_SH = """#!/bin/sh
# Install with no network: only the wheels in this bundle, only with matching hashes.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
VENV=${1:?usage: install.sh /path/to/new/venv}
PYTHON=${PYTHON:-python3}
(cd "$HERE" && sha256sum --check --quiet SHA256SUMS)
"$PYTHON" -m venv "$VENV"
"$VENV/bin/python" -m pip install --no-index --find-links "$HERE/wheels" \\
    --require-hashes --only-binary=:all: -r "$HERE/requirements.txt"
echo "installed into $VENV"
"""


class BuildFailed(Exception):
    pass


def uv_build(project: Path, out: Path) -> Path:
    """Build your own project into a wheel (needs its build backend, so run it where the
    build backend can be installed: your laptop or CI, not the air-gapped side)."""
    before = set(out.glob("*.whl"))
    done = subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(out), str(project)],
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:  # show the build's own error, not just "exit status 2"
        raise BuildFailed(f"building {project.name} failed:\n{done.stderr[-1500:]}")
    (wheel,) = set(out.glob("*.whl")) - before
    return wheel


def build(
    lock_path: Path,
    target: Target,
    out: Path,
    *,
    mirror: str | None = None,
    client: httpx.Client | None = None,
    builder: Builder = uv_build,
) -> dict:
    """Fill `out` with a bundle for `target`. Returns the manifest."""
    packages = load(lock_path)
    wheels = out / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    client = client or httpx.Client(timeout=60, follow_redirects=True)
    entries, skipped, missing = [], [], []
    for package in sorted(packages, key=lambda p: p.key):
        if not applies(package, target):
            skipped.append({"name": package.key, "reason": f"marker: {package.marker}"})
            continue
        if package.directory is not None:
            wheel = builder((lock_path.parent / package.directory).resolve(), wheels)
            version = wheel.name.split("-")[1]
            source = "local"
        else:
            try:
                wheel = fetch(best_wheel(package, target), wheels, client, mirror)
            except NoWheel as exc:
                missing.append(str(exc))
                continue
            version, source = package.version, "index"
        entries.append(
            {
                "name": package.key,
                "version": version,
                "file": wheel.name,
                "sha256": sha256_of(wheel),
                "size": wheel.stat().st_size,
                "source": source,
            }
        )
    if missing:
        raise NoWheel("cannot bundle for this target:\n  " + "\n  ".join(missing))
    build_index(wheels, out / "simple")
    manifest = write_metadata(out, entries, skipped, target, sha256_of(lock_path))
    return manifest


def build_time() -> str:
    """SOURCE_DATE_EPOCH (the reproducible-builds convention) if set, else now. A clock
    time in the manifest would make every rebuild a different tarball."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    moment = datetime.fromtimestamp(int(epoch), UTC) if epoch else datetime.now(UTC)
    return moment.isoformat(timespec="seconds")


def write_metadata(
    out: Path, entries: list[dict], skipped: list[dict], target: Target, lock_sha256: str
) -> dict:
    """manifest.json, requirements.txt, install.sh and, last, SHA256SUMS over everything."""
    manifest = {
        "format": 1,
        "created": build_time(),
        "target": {
            "python": ".".join(map(str, target.python)),
            "arch": target.arch,
            "glibc": ".".join(map(str, target.glibc)),
        },
        "lock_sha256": lock_sha256,
        "packages": entries,
        "skipped": skipped,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    lines = [f"{normalize(e['name'])}=={e['version']} --hash=sha256:{e['sha256']}" for e in entries]
    (out / "requirements.txt").write_text("\n".join(lines) + "\n")
    script = out / "install.sh"
    script.write_text(INSTALL_SH)
    script.chmod(0o755)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    sums = [f"{sha256_of(p)}  {p.relative_to(out).as_posix()}" for p in files]
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    return manifest


def verify(out: Path) -> list[str]:
    """Everything wrong with a bundle, before anyone installs from it. Empty = good."""
    problems: list[str] = []
    sums_file = out / "SHA256SUMS"
    if not sums_file.exists():
        return ["SHA256SUMS is missing"]
    listed = {}
    for line in sums_file.read_text().splitlines():
        digest, name = line.split("  ", 1)
        listed[name] = digest
    present = {
        p.relative_to(out).as_posix()
        for p in out.rglob("*")
        if p.is_file() and p.name != "SHA256SUMS"
    }
    for name in sorted(listed.keys() - present):
        problems.append(f"missing: {name}")
    for name in sorted(present - listed.keys()):
        problems.append(f"not in SHA256SUMS: {name}")
    for name in sorted(listed.keys() & present):
        if sha256_of(out / name) != listed[name]:
            problems.append(f"changed: {name}")
    if (out / "manifest.json").exists():
        manifest = json.loads((out / "manifest.json").read_text())
        for entry in manifest["packages"]:
            wheel = out / "wheels" / entry["file"]
            if not wheel.exists():
                problems.append(f"manifest lists {entry['file']}, which is not in wheels/")
            elif sha256_of(wheel) != entry["sha256"]:
                problems.append(f"manifest hash differs for {entry['file']}")
    else:
        problems.append("manifest.json is missing")
    return problems


def tarball(out: Path, dest: Path) -> Path:
    """A reproducible .tar.gz: same files in, same bytes out (sorted, no timestamps, no
    owners), so two people building from the same lock get the same sha256."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(out.rglob("*")):
            if not path.is_file():
                continue
            info = tarfile.TarInfo(f"{out.name}/{path.relative_to(out).as_posix()}")
            info.size, info.mtime, info.uid, info.gid = path.stat().st_size, 0, 0, 0
            info.uname = info.gname = ""
            info.mode = 0o755 if path.name.endswith(".sh") else 0o644
            with path.open("rb") as stream:
                tar.addfile(info, stream)
    with dest.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz:
        gz.write(buffer.getvalue())
    return dest


__all__ = ["Package", "build", "tarball", "verify", "write_metadata"]
