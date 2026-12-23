"""airgap: build a bundle on the connected side, verify and install it on the other.

uv export --format pylock.toml --no-dev > pylock.toml
airgap build pylock.toml --python 3.12 --os rhel9 --out bundle
airgap build pylock.toml --os rhel9 --mirror https://artifactory.corp/artifactory/api/pypi/pypi-remote
airgap verify bundle                 # on the far side, before installing
bundle/install.sh /opt/triage/venv   # no network needed
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from airgap.bundle import BuildFailed, build, tarball, verify
from airgap.lock import NoWheel
from airgap.target import GLIBC, Target


def main() -> None:
    parser = argparse.ArgumentParser(prog="airgap")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="make a bundle from a pylock.toml")
    b.add_argument("lock", type=Path)
    b.add_argument("--python", default="3.12")
    b.add_argument("--arch", default="x86_64", choices=["x86_64", "aarch64"])
    b.add_argument("--os", default="rhel9", choices=sorted(GLIBC))
    b.add_argument("--mirror", help="base URL that replaces https://files.pythonhosted.org/")
    b.add_argument("--out", type=Path, default=Path("bundle"))
    b.add_argument("--tar", action="store_true", help="also write <out>.tar.gz")
    v = sub.add_parser("verify", help="check a bundle folder before installing")
    v.add_argument("bundle", type=Path)
    args = parser.parse_args()

    if args.command == "build":
        major, minor = (int(x) for x in args.python.split("."))
        target = Target((major, minor), args.arch, GLIBC[args.os])
        try:
            manifest = build(args.lock, target, args.out, mirror=args.mirror)
        except (NoWheel, BuildFailed) as exc:
            sys.exit(str(exc))
        print(
            f"{len(manifest['packages'])} wheels, {len(manifest['skipped'])} skipped "
            f"(not needed on {args.os}/{args.arch}) -> {args.out}"
        )
        if args.tar:
            path = tarball(args.out, args.out.with_suffix(".tar.gz"))
            print(f"wrote {path}")
    else:
        problems = verify(args.bundle)
        for problem in problems:
            print(f"  {problem}")
        sys.exit(1 if problems else 0)
