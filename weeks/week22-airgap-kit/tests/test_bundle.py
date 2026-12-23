import hashlib
import json
import os
import subprocess
import sys

import httpx
import pytest

from airgap.bundle import build, tarball, verify
from airgap.fetch import HashMismatch, fetch, mirrored
from airgap.index import build_index, normalize
from airgap.lock import File, NoWheel
from airgap.target import Target
from tests.conftest import PYPI, entry, make_wheel

HERE = Target(sys.version_info[:2], "x86_64", (2, 34))  # this machine, for installing
CP = f"cp{sys.version_info[0]}{sys.version_info[1]}"


def lockfile(tmp_path, root, extra=""):
    alpha = make_wheel(root, "alpha", "1.0", "py3-none-any")
    beta_good = make_wheel(root, "beta", "2.0", f"{CP}-{CP}-manylinux_2_17_x86_64")
    beta_mac = make_wheel(root, "beta", "2.0", f"{CP}-{CP}-macosx_11_0_arm64")
    winonly = make_wheel(root, "winonly", "1.0", "py3-none-any")
    lock = tmp_path / "pylock.toml"
    lock.write_text(f"""lock-version = "1.0"
[[packages]]
name = "alpha"
version = "1.0"
wheels = [{entry(alpha)}]

[[packages]]
name = "beta"
version = "2.0"
wheels = [{entry(beta_mac)}, {entry(beta_good)}]

[[packages]]
name = "winonly"
version = "1.0"
marker = "sys_platform == 'win32'"
wheels = [{entry(winonly)}]

[[packages]]
name = "myapp"
directory = {{ path = "." }}
{extra}""")
    return lock


def fake_build(project, out):  # stands in for `uv build` (no network in tests)
    return make_wheel(out, "myapp", "0.3.0", "py3-none-any", ["alpha", "beta"])


@pytest.fixture
def bundle(tmp_path, server, monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1767225600")
    root, url = server
    lock = lockfile(tmp_path, root)
    out = tmp_path / "bundle"
    manifest = build(lock, HERE, out, mirror=url, builder=fake_build)
    return out, manifest, lock, url


def test_mirror_rewrite():
    assert (
        mirrored(f"{PYPI}/ab/x.whl", "https://art.corp/artifactory/api/pypi/pypi-remote/")
        == "https://art.corp/artifactory/api/pypi/pypi-remote/packages/ab/x.whl"
    )
    assert mirrored("https://example.com/x.whl", "https://art.corp/") == "https://example.com/x.whl"


def test_fetch_refuses_a_different_file(tmp_path, server):
    root, url = server
    wheel = make_wheel(root, "alpha", "1.0", "py3-none-any")
    good = File(
        f"{PYPI}/{wheel.name}", hashlib.sha256(wheel.read_bytes()).hexdigest(), wheel.stat().st_size
    )
    with httpx.Client() as client:
        bad = File(good.url, "f" * 64, good.size)
        with pytest.raises(HashMismatch, match="sha256"):
            fetch(bad, tmp_path / "w", client, mirror=url)
        assert list((tmp_path / "w").iterdir()) == []  # no half file left
        short = File(good.url, good.sha256, good.size + 1)
        with pytest.raises(HashMismatch, match="bytes"):
            fetch(short, tmp_path / "w", client, mirror=url)
        path = fetch(good, tmp_path / "w", client, mirror=url)
        wheel.unlink()  # the server loses it...
        assert fetch(good, tmp_path / "w", client, mirror=url) == path  # ...cached copy used


def test_bundle_contents(bundle):
    out, manifest, _, _ = bundle
    names = [(e["name"], e["source"]) for e in manifest["packages"]]
    assert names == [("alpha", "index"), ("beta", "index"), ("myapp", "local")]
    assert manifest["skipped"] == [{"name": "winonly", "reason": "marker: sys_platform == 'win32'"}]
    assert manifest["created"] == "2026-01-01T00:00:00+00:00"
    beta = next(e for e in manifest["packages"] if e["name"] == "beta")
    assert "manylinux_2_17" in beta["file"]  # not the macOS wheel
    reqs = (out / "requirements.txt").read_text().splitlines()
    assert reqs[0].startswith("alpha==1.0 --hash=sha256:") and len(reqs) == 3
    assert os.access(out / "install.sh", os.X_OK)
    assert verify(out) == []


def test_simple_index(bundle):
    out, *_ = bundle
    top = (out / "simple" / "index.html").read_text()
    assert '<a href="beta/">beta</a>' in top
    page = (out / "simple" / "myapp" / "index.html").read_text()
    assert 'href="../../wheels/myapp-0.3.0-py3-none-any.whl#sha256=' in page
    assert normalize("Zope.Interface__Extras") == "zope-interface-extras"
    assert build_index(out / "wheels", out / "simple")["beta"] == [
        f"beta-2.0-{CP}-{CP}-manylinux_2_17_x86_64.whl"
    ]


def test_verify_catches_tampering(bundle):
    out, *_ = bundle
    wheel = next((out / "wheels").glob("alpha-*.whl"))
    wheel.write_bytes(wheel.read_bytes() + b"x")
    (out / "wheels" / "extra.whl").write_bytes(b"?")
    (out / "requirements.txt").unlink()
    problems = verify(out)
    assert f"changed: wheels/{wheel.name}" in problems
    assert "not in SHA256SUMS: wheels/extra.whl" in problems
    assert "missing: requirements.txt" in problems
    assert f"manifest hash differs for {wheel.name}" in problems


def test_a_package_with_no_wheel_stops_the_build(tmp_path, server):
    root, url = server
    mac = make_wheel(root, "gamma", "3.0", f"{CP}-{CP}-macosx_11_0_arm64")
    lock = lockfile(
        tmp_path,
        root,
        f"""
[[packages]]
name = "gamma"
version = "3.0"
wheels = [{entry(mac)}]
""",
    )
    with pytest.raises(NoWheel, match="gamma 3.0"):
        build(lock, HERE, tmp_path / "b", mirror=url, builder=fake_build)


def test_tarballs_are_reproducible(bundle, tmp_path):
    out, *_ = bundle
    first = tarball(out, tmp_path / "one.tar.gz").read_bytes()
    os.utime(out / "manifest.json", (0, 99999))  # touch a file
    second = tarball(out, tmp_path / "two.tar.gz").read_bytes()
    assert hashlib.sha256(first).digest() == hashlib.sha256(second).digest()


def test_install_with_no_network(bundle, tmp_path):
    out, *_ = bundle
    venv = tmp_path / "venv"
    blackhole = "http://127.0.0.1:9"  # nothing listens here
    env = {
        **os.environ,
        "HTTPS_PROXY": blackhole,
        "HTTP_PROXY": blackhole,
        "https_proxy": blackhole,
        "http_proxy": blackhole,
        "PIP_CONFIG_FILE": os.devnull,
        "PYTHON": sys.executable,
    }
    done = subprocess.run(
        [str(out / "install.sh"), str(venv)], env=env, capture_output=True, text=True, timeout=180
    )
    assert done.returncode == 0, done.stderr[-2000:]
    check = subprocess.run(
        [
            str(venv / "bin" / "python"),
            "-c",
            "import alpha, beta, myapp; print(beta.VERSION, myapp.VERSION)",
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    assert check.stdout.strip() == "2.0 0.3.0"
    listed = json.loads(
        subprocess.run(
            [str(venv / "bin" / "python"), "-m", "pip", "list", "--format", "json"],
            capture_output=True,
            text=True,
            env=env,
        ).stdout
    )
    assert {"alpha", "beta", "myapp"} <= {p["name"] for p in listed}


def test_install_refuses_a_tampered_bundle(bundle, tmp_path):
    out, *_ = bundle
    wheel = next((out / "wheels").glob("beta-*.whl"))
    wheel.write_bytes(wheel.read_bytes() + b"x")
    done = subprocess.run(
        [str(out / "install.sh"), str(tmp_path / "v")],
        env={**os.environ, "PYTHON": sys.executable},
        capture_output=True,
        text=True,
    )
    assert done.returncode != 0 and not (tmp_path / "v").exists()
