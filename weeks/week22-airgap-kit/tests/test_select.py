from pathlib import Path

import pytest

from airgap.lock import File, NoWheel, Package, applies, best_wheel, load
from airgap.target import GLIBC, Target

PY = "https://files.pythonhosted.org/packages/xx/"


def pkg(*filenames, marker=None):
    return Package("beta", "2.0", marker, [File(PY + f, "0" * 64) for f in filenames])


def test_platforms_newest_glibc_first():
    platforms = Target((3, 12), "x86_64", GLIBC["rhel8"]).platforms()
    assert platforms[0] == "manylinux_2_28_x86_64"
    i = platforms.index("manylinux_2_17_x86_64")
    assert platforms[i + 1] == "manylinux2014_x86_64"  # legacy alias right after
    assert "manylinux_2_29_x86_64" not in platforms  # needs a newer glibc
    assert platforms[-1] == "linux_x86_64"
    assert "manylinux1_x86_64" in platforms


BETA = [
    "beta-2.0-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    "beta-2.0-cp312-cp312-manylinux_2_28_x86_64.whl",
    "beta-2.0-cp312-cp312-musllinux_1_2_x86_64.whl",
    "beta-2.0-cp312-cp312-macosx_11_0_arm64.whl",
    "beta-2.0-cp312-cp312-manylinux_2_28_aarch64.whl",
    "beta-2.0-cp313-cp313-manylinux_2_28_x86_64.whl",
]


@pytest.mark.parametrize(
    "target, expected",
    [
        (Target((3, 12), "x86_64", (2, 34)), "beta-2.0-cp312-cp312-manylinux_2_28_x86_64.whl"),
        (Target((3, 12), "x86_64", (2, 17)), BETA[0]),
        (Target((3, 12), "aarch64", (2, 34)), "beta-2.0-cp312-cp312-manylinux_2_28_aarch64.whl"),
        (Target((3, 13), "x86_64", (2, 34)), "beta-2.0-cp313-cp313-manylinux_2_28_x86_64.whl"),
    ],
)
def test_best_wheel_for_the_target_not_for_this_laptop(target, expected):
    assert best_wheel(pkg(*BETA), target).filename == expected


def test_abi3_and_pure_wheels_are_fallbacks():
    target = Target((3, 13), "x86_64", (2, 34))
    abi3 = pkg("beta-2.0-cp39-abi3-manylinux_2_17_x86_64.whl", "beta-2.0-py3-none-any.whl")
    assert best_wheel(abi3, target).filename.startswith("beta-2.0-cp39-abi3")
    assert best_wheel(pkg("beta-2.0-py3-none-any.whl"), target).filename.endswith("any.whl")


def test_no_fitting_wheel_says_what_exists():
    only_mac = pkg("beta-2.0-cp312-cp312-macosx_11_0_arm64.whl")
    with pytest.raises(NoWheel, match="macosx_11_0_arm64"):
        best_wheel(only_mac, Target())
    with pytest.raises(NoWheel):
        best_wheel(pkg(*BETA[:1]), Target((3, 12), "x86_64", (2, 12)))  # glibc too old


def test_markers_are_evaluated_for_the_target():
    target = Target((3, 12))
    assert applies(pkg(), target)
    assert not applies(pkg(marker="sys_platform == 'win32'"), target)
    assert applies(pkg(marker="sys_platform != 'emscripten'"), target)
    assert applies(pkg(marker="python_version < '3.13'"), target)
    assert not applies(pkg(marker="python_version < '3.13'"), Target((3, 13)))
    assert not applies(pkg(marker="platform_machine == 'aarch64'"), target)


def test_load_reads_pylock(tmp_path: Path):
    lock = tmp_path / "pylock.toml"
    lock.write_text("""lock-version = "1.0"
[[packages]]
name = "Alpha_Lib"
version = "1.0"
marker = "sys_platform == 'win32'"
sdist = { url = "https://files.pythonhosted.org/packages/a/alpha_lib-1.0.tar.gz", size = 10, \
hashes = { sha256 = "aa" } }
wheels = [{ url = "https://files.pythonhosted.org/packages/a/alpha_lib-1.0-py3-none-any.whl", \
size = 5, hashes = { sha256 = "bb" } }]

[[packages]]
name = "myapp"
directory = { path = ".", editable = true }
""")
    alpha, mine = load(lock)
    assert alpha.key == "alpha-lib" and alpha.wheels[0].filename == "alpha_lib-1.0-py3-none-any.whl"
    assert alpha.sdist.sha256 == "aa" and alpha.marker == "sys_platform == 'win32'"
    assert mine.directory == "." and mine.version is None and mine.wheels == []
