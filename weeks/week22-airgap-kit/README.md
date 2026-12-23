# Week 22: airgap-kit — Python for machines with no internet

Build a bundle of wheels on the connected side, carry it across, verify it, and install
it with no network: for a target you choose (Python version, CPU, glibc), not for the
laptop you build on. You use it this week to install P3 offline.

## Setup

```bash
uv sync
uv run pytest -q          # starter: 10 failed, 6 errors, 2 passed
```

The tests make real wheels, serve them from a pretend PyPI on localhost, and install a
bundle into a fresh virtualenv with every proxy pointed at a dead port.

## Your TODOs

| TODO | File | What |
|---|---|---|
| 1 | `target.py` `platforms` | the platform tags a RHEL 8/9 box accepts, best first |
| 2 | `lock.py` `applies` | evaluate a package's marker for the target, not this laptop |
| 3 | `lock.py` `best_wheel` | the wheel the target's pip would choose |
| 4 | `fetch.py` `fetch` | stream, hash, check, rename; never keep a wrong or half file |
| 5 | `index.py` `build_index` | a PEP 503 simple index over the wheels |
| 6 | `bundle.py` `write_metadata` | manifest, hashed pins, install.sh, SHA256SUMS |
| 7 | `bundle.py` `verify` | find every changed, missing or extra file |

`solutions/` mirrors `src/`.

## Use it on P3

```bash
cd ~/src/triage
uv export --format pylock.toml --no-dev > pylock.toml
airgap build pylock.toml --python 3.12 --os rhel9 --out bundle --tar
# ... carry bundle.tar.gz across ...
tar xzf bundle.tar.gz && airgap verify bundle      # or just: bundle/install.sh checks too
bundle/install.sh /opt/triage/venv
TRIAGE_DATA=/opt/triage/data /opt/triage/venv/bin/triage queue --baseline --limit 5
```

With an Artifactory remote PyPI repository in front of PyPI:
`airgap build ... --mirror https://artifactory.corp/artifactory/api/pypi/pypi-remote`.

## deploy/

- `deploy/Dockerfile`: an image built from the bundle with `RUN --network=none`.
- `deploy/chart/`: a minimal Helm chart for the Week 18 HTTP server from a private
  registry.

Neither was built or linted in the author's environment (no Docker daemon, no Helm):
building the image and running `helm lint` / `helm template` is part of this week.
