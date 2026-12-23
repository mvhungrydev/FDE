"""Download files and prove they are the files the lock promised.

A wheel whose hash differs from the lock is not "probably fine": it is a different file.
Refuse it. And never leave half a file behind under the real name: download to .part,
check, then rename.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from airgap.lock import File

PYPI_FILES = "https://files.pythonhosted.org/"


class HashMismatch(Exception):
    pass


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mirrored(url: str, mirror: str | None) -> str:
    """Point PyPI file URLs at a mirror, e.g. an Artifactory remote repository:
    https://files.pythonhosted.org/packages/a1/... ->
    https://artifactory.example.com/artifactory/api/pypi/pypi-remote/packages/a1/..."""
    if mirror and url.startswith(PYPI_FILES):
        return mirror.rstrip("/") + "/" + url[len(PYPI_FILES) :]
    return url


def fetch(file: File, folder: Path, client: httpx.Client, mirror: str | None = None) -> Path:
    """Download into folder (or keep a matching copy already there). Returns the path."""
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / file.filename
    if final.exists() and sha256_of(final) == file.sha256:
        return final
    part = final.with_name(final.name + ".part")
    digest, size = hashlib.sha256(), 0
    try:
        with client.stream("GET", mirrored(file.url, mirror)) as response:
            response.raise_for_status()
            with part.open("wb") as out:
                for chunk in response.iter_bytes():
                    digest.update(chunk)
                    size += len(chunk)
                    out.write(chunk)
        if file.size is not None and size != file.size:
            raise HashMismatch(f"{file.filename}: {size} bytes, the lock says {file.size}")
        if digest.hexdigest() != file.sha256:
            raise HashMismatch(
                f"{file.filename}: sha256 {digest.hexdigest()[:16]}..., the "
                f"lock says {file.sha256[:16]}..."
            )
        part.replace(final)
        return final
    finally:
        part.unlink(missing_ok=True)
