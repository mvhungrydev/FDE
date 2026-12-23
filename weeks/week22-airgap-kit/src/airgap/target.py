"""The machine you are installing on: Python version, OS, CPU and C library.

You build the bundle on your laptop (macOS or WSL) for a server you cannot reach (RHEL 9
on x86_64, say). pip on your laptop would pick wheels for your laptop. A Target lets you
pick wheels, and evaluate markers, for the other machine instead.
"""

from __future__ import annotations

from dataclasses import dataclass

from packaging.tags import Tag, compatible_tags, cpython_tags

# glibc of common enterprise Linux releases: a manylinux_2_X wheel needs glibc >= 2.X
GLIBC = {
    "rhel8": (2, 28),
    "rhel9": (2, 34),
    "rhel10": (2, 39),
    "ubuntu2204": (2, 35),
    "ubuntu2404": (2, 39),
    "debian12": (2, 36),
    "amazonlinux2023": (2, 34),
}
LEGACY = {(2, 17): "manylinux2014", (2, 12): "manylinux2010", (2, 5): "manylinux1"}


@dataclass(frozen=True)
class Target:
    python: tuple[int, int] = (3, 12)
    arch: str = "x86_64"
    glibc: tuple[int, int] = (2, 34)

    def platforms(self) -> list[str]:
        """Platform tags this machine accepts, most specific (newest glibc) first."""
        # TODO 1: manylinux_2_<minor>_<arch> from this glibc down to 2.5, with the
        raise NotImplementedError("TODO 1")

    def tags(self) -> list[Tag]:
        """Every wheel tag this machine accepts, best first (pip's own order)."""
        platforms = self.platforms()
        return [
            *cpython_tags(self.python, platforms=platforms),
            *compatible_tags(self.python, "cp", platforms=platforms),
        ]

    def environment(self) -> dict[str, str]:
        """Values for evaluating PEP 508 markers, as the target would report them."""
        version = f"{self.python[0]}.{self.python[1]}"
        return {
            "implementation_name": "cpython",
            "implementation_version": f"{version}.0",
            "os_name": "posix",
            "platform_machine": self.arch,
            "platform_python_implementation": "CPython",
            "platform_release": "",
            "platform_system": "Linux",
            "platform_version": "",
            "python_full_version": f"{version}.0",
            "python_version": version,
            "sys_platform": "linux",
        }
