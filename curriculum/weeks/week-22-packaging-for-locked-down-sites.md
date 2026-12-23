# Week 22 — Packaging for locked-down sites

**Phase 4 · Week 22 of 30 · about 12 hours**

Phase 4 is about getting your system running where the customer’s rules apply. The first rule at many customers is the one you already live with: the build machine has no outbound internet, and everything comes from an internal mirror or from what you carry in. `pip install` from PyPI is not an option. “It works on my laptop” is not a deployment.

This week you build **airgap-kit**: a small tool that turns a lockfile into a bundle of wheels for a target machine you cannot reach, verifies the bundle on the far side, and installs it with no network at all. Then you use it to install P3 offline. You know the infrastructure side of this from work (Artifactory, internal yum repos); this week is the Python side: wheels, tags, markers, hashes and lockfiles.

**By the end of the week you can:**

- explain why a wheel installs on one machine and not another (Python version, ABI, CPU, glibc)
- choose wheels for a target that is not the machine you build on
- read and use a standard PEP 751 lockfile
- build a bundle with hashes everywhere, check it, and install it with the network cut off
- serve wheels as a PyPI-style index from a folder, a web server or Artifactory
- build a container image from the bundle with no network during the build

**Starter pack:** `week22-airgap-kit.zip` (sent in our chat). The starter shows **10 failed, 6 errors, 2 passed** (the errors are tests whose setup needs your TODOs).

**Two fixes to P3 found this week.** Installing P3 from a wheel exposed two packaging bugs in the Week 21 scaffold I sent: its `pyproject.toml` included the prompts folder twice, so the wheel would not build, and it found its data relative to the source tree. Both are fixed in a corrected `week21-p3-triage.zip`, sent again in our chat: the data location now comes from `TRIAGE_DATA`. Lesson 6 tells the story, because finding exactly these bugs is the point of installing from a wheel.

---

## Lesson 1 — What a wheel promises

A wheel’s filename says where it will work:

```
pydantic_core-2.50.5-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl
             version  python  ABI   platform (two names for the same thing)
```

- **Python tag** (`cp312`, `py3`): which interpreter.
- **ABI tag** (`cp312`, `abi3`, `none`): which compiled interface. `abi3` wheels work on that Python version and every later one.
- **Platform tag** (`manylinux_2_17_x86_64`, `macosx_11_0_arm64`, `win_amd64`, `any`): OS, CPU and, on Linux, the oldest **glibc** the wheel needs.

`manylinux_2_X` means “needs glibc 2.X or newer”. RHEL 8 ships glibc 2.28 and RHEL 9 ships 2.34, so a `manylinux_2_28` wheel installs on both, and a `manylinux_2_34` wheel only on RHEL 9. `musllinux` wheels are for Alpine, never for RHEL. Pure-Python wheels (`py3-none-any`) work everywhere.

The P3 lockfile shows why this matters. pydantic-core 2.50.5 publishes separate wheels for each Python version on macOS Intel, macOS ARM, six Linux CPUs, musl Linux and three Windows variants. Your Mac would pick `macosx_11_0_arm64`. Your server needs `manylinux..._x86_64`. Copy your laptop’s pip cache to the server and it fails at the first package with compiled code.

### Exercise 1.1 — TODO 1

Implement `Target.platforms()`: every `manylinux_2_<minor>_<arch>` tag from the target’s glibc down to 2.5, each legacy alias (`manylinux2014`, `manylinux2010`, `manylinux1`) straight after its twin, and `linux_<arch>` last. `Target.tags()` then uses `packaging.tags` to produce the full ordered list pip would use on that machine.

- Hint

  Newest glibc first is what makes pip prefer a `manylinux_2_28` wheel over a `manylinux_2_17` one on RHEL 9: wheels built against a newer glibc are usually the better build. The aliases come from `LEGACY` in `target.py`.

---

## Lesson 2 — Lockfiles, markers and the PEP 751 format

A lockfile pins every package to one version and records every published file with its URL, size and sha256. **PEP 751** made one standard format for this, `pylock.toml`, and uv writes it:

```
uv export --format pylock.toml --no-dev > pylock.toml
```

I checked P3’s: 41 packages. Each has a `version`, its `wheels` (URL, size, sha256), its `sdist`, and sometimes a `marker`: `pywin32` only on `sys_platform == 'win32'`, one package only on `emscripten`. Your own projects (P3, llmdesk, shipfast-mcp) appear as `directory` entries with no files, because no index has them.

Markers have to be evaluated **for the target**. `packaging.markers.Marker` evaluates them for the machine you are on by default; airgap-kit passes the target’s environment instead (`sys_platform: linux`, `platform_machine: x86_64`, the target’s Python version). A Windows-only package left out on your Windows laptop would wrongly be left out of a Linux bundle, and the reverse.

### Exercise 2.1 — TODO 2 and TODO 3

Implement `applies()` and `best_wheel()`. For `best_wheel`, rank each wheel by the position of its best tag in `target.tags()`; the lowest position wins. When nothing fits, raise `NoWheel` naming what *was* published, because “no wheel for this target” with no detail costs an afternoon.

- Hint

  `packaging.utils.parse_wheel_filename` gives you the set of tags in a filename (a wheel with two platform names has two tags). Build a dictionary from tag to position once, not a list search per wheel.

### Exercise 2.2 — When there is no wheel

Some packages publish only an sdist, or no wheel for your target (an old library, a new Python version, an unusual CPU). Write down your options, in the order you would try them, for a package `foo` with no RHEL 9 wheel. Then build one with `uv build --wheel` inside a container of the target OS and add it to a bundle.

- Solution
  1. A different version of `foo` that has a fitting wheel (often the newest). 2. Build the wheel yourself **on a machine like the target** (same OS family, same or older glibc, same CPU), in a container, and publish it to your internal index (an Artifactory local PyPI repository). 3. Replace `foo`. Never install from an sdist on the air-gapped side: it needs a compiler, build tools and often the network.

---

## Lesson 3 — Hashes everywhere

On a site with no internet, the bundle *is* the supply chain. Every step checks a hash:

1. **Download:** `fetch()` streams each file to `name.part`, hashes it as it arrives, compares size and sha256 with the lock, and only then renames it. A mismatch is refused and nothing is left behind. A wheel whose hash differs from the lock is not “probably fine”. It is a different file.
2. **Bundle:** `SHA256SUMS` lists every file in the bundle; `manifest.json` records every package, version, file, hash and whether it came from an index or was built from your own source.
3. **Install:** `install.sh` checks `SHA256SUMS` first, then runs pip with `--no-index` (no network), `--only-binary=:all:` (no building) and `--require-hashes` against `requirements.txt` (every pin carries its hash). pip refuses any file whose hash is not listed.

`test_install_refuses_a_tampered_bundle` changes one byte of one wheel: the install stops before creating the virtualenv.

### Exercise 3.1 — TODO 4

Implement `fetch()`. Tests: `test_fetch_refuses_a_different_file`, including the case where the cached copy is reused when the server no longer has the file.

### Reproducible bundles

`tarball()` writes files in sorted order with zeroed times and owners, and the manifest’s `created` time comes from `SOURCE_DATE_EPOCH` when it is set (the reproducible-builds convention). Two people building from the same lock get a tarball with the same sha256. That lets a customer’s security team rebuild your bundle themselves and compare, instead of trusting yours. `test_tarballs_are_reproducible` touches a file’s timestamp and checks that the hash does not change.

---

## Lesson 4 — An index without a server

pip and uv can install from anything laid out like PyPI’s “simple” index (PEP 503): a top page linking to one page per project, each linking to its files with a `#sha256=` fragment. `build_index()` writes one next to the wheels, so the bundle works three ways:

- straight from disk: `pip install --index-url file:///opt/bundle/simple ...`
- from any static web server, so one bundle can serve a whole subnet
- imported into your internal index

Project names are normalised the PEP 503 way: lower case, with runs of `-`, `_` and `.` turned into one `-`. So `Zope.Interface__Extras` becomes `zope-interface-extras`, and getting this wrong is a classic “package not found” on an internal mirror.

### With Artifactory

At sites with Artifactory, the usual pattern is a **remote** PyPI repository proxying PyPI, a **local** one for your own wheels (P3, llmdesk, shipfast-mcp, wheels you built yourself), and a **virtual** one combining them that clients use. airgap-kit’s `--mirror` option rewrites `https://files.pythonhosted.org/` in the lock’s URLs to your remote repository, so bundles can be built inside the corporate network. The exact file path differs between setups: open your remote repository’s simple page for one project, copy the start of a file link, and use that as `--mirror`. Your own wheels go into the local repository with the JFrog CLI or `twine upload`. I could not test against an Artifactory here: the mirror rewrite is tested against a local server.

### Exercise 4.1 — TODO 5

Implement `build_index()`, then serve a bundle with `python -m http.server` and install from it with `uv pip install --index-url http://localhost:8000/simple --no-deps ...`.

---

## Lesson 5 — The bundle and its check

### Exercise 5.1 — TODO 6 and TODO 7

Implement `write_metadata()` (manifest, hashed pins, an executable `install.sh`, and `SHA256SUMS` written last, over everything else) and `verify()` (changed, missing and extra files; manifest entries against the wheels). Tests: the rest of `test_bundle.py`, including `test_install_with_no_network`: a real pip install into a fresh virtualenv with every proxy pointed at a port where nothing listens.

- Hint

  `SHA256SUMS` must be last because it lists the other files’ hashes; anything written after it would be “not in SHA256SUMS”. In `verify`, report every problem, not just the first: whoever runs it on the far side may not be able to rebuild and try again quickly.

---

## Lesson 6 — Install P3 with no internet

This is the week’s deliverable, and I ran it end to end with the solution:

1. `uv export --format pylock.toml --no-dev` from P3: 41 locked packages.
2. `airgap build ... --python 3.13 --os rhel9 --tar`: **39 wheels, 2 skipped** (`pywin32`, Windows only; `httpx2-jsfetch`, emscripten only). The three local projects (llmdesk, shipfast-mcp, triage) were built into wheels. The folder was 15 MB, the tarball 14 MB, and it took under 3 seconds.
3. A second bundle with the dev group (45 wheels, with pytest) to run P3’s tests on the target.
4. `install.sh` into a fresh virtualenv with every proxy variable pointed at a dead port, then P3’s tests run from outside the source tree, so they use only the installed packages.

It did not work first time, and the failures are the lesson:

- **The wheel would not build.** Week 21’s `pyproject.toml` listed the prompts folder under hatchling’s `force-include` although hatchling already includes it as part of the package, and the build failed on the duplicate. My first `uv_build` reported only “exit status 2”; it now shows the build’s own error, which named the culprit at once.
- **The code could not find its data.** 20 of 21 tests passed; the golden-set test failed with `No such file or directory: '.../venv/lib/python3.13/data/charges.json'`. P3 located `data/` relative to its own source file, which works in a checkout and breaks once the code lives in `site-packages`. The fix: `TRIAGE_DATA` names the data folder, with the checkout’s `data/` as the default.

After both fixes: **21 of 21 tests passed** on the installed copy, and the offline baseline matched Week 21’s numbers exactly. Neither bug shows up while you run from a checkout with `uv run`, which is why “install it from the wheel, somewhere else, with no network” belongs in CI.

Limits of my check: the target was simulated. My workspace runs Ubuntu with glibc 2.39 and Python 3.13, so I built for RHEL 9 and Python 3.13, and cut the network with dead proxies rather than a firewall. Doing it on a real RHEL 9 box or a UBI 9 container with no network is your exercise.

### Exercise 6.1 — Do it for real

Build P3’s bundle for the Python version of your target (`--python 3.12` for UBI 9’s python-312 image), carry it to a machine or container with no network (`docker run --network none`), install it, and run `triage queue --baseline --limit 5`. Record every problem you hit.

---

## Lesson 7 — Images and charts, no network inside

`deploy/Dockerfile` builds P3’s image from the bundle. Both stages run with `RUN --network=none` (a BuildKit feature): if anything tries to download, the build fails, and that is the test. The first stage unpacks and checks the bundle; the second installs it and copies only the result, so the tarball is not left in a layer. `BASE_IMAGE` must be an image your site already mirrors, with the same Python and glibc as the bundle’s target.

`deploy/chart/` is a minimal Helm chart for your Week 18 HTTP server: a Deployment pulling from a private registry with `imagePullSecrets`, two replicas, the shared state keys from an existing Secret (Week 18’s scaling lesson), health probes on `/healthz`, a non-root, read-only container with all capabilities dropped, and a Service. The platform team creates the pull secret and the state-keys Secret; the chart only refers to them.

I could not build the image or lint the chart here (no Docker daemon, no Helm). Building the image, running `helm lint` and `helm template`, and installing the chart into a local cluster (kind or k3s) with the network cut off is part of the week.

---

## Build — in stages

| Stage | You do | Done when |
| --- | --- | --- |
| 1 | Unzip, `uv sync`, run the tests | 10 failed, 6 errors, 2 passed |
| 2 | TODO 1–3: target, markers, wheel choice | `test_select.py` passes |
| 3 | TODO 4–5: fetch and index | the fetch and index tests pass |
| 4 | TODO 6–7: bundle and verify | all 18 tests pass, including the offline install |
| 5 | Take the corrected Week 21 scaffold (or apply its two fixes to your P3); bundle P3 for your target; install it in a container with `--network none`; run its tests | P3’s tests pass on the installed copy; problems recorded in `docs/week22.md` |
| 6 | Build `deploy/Dockerfile` with BuildKit; run `helm lint` and `helm template` on the chart; install it into kind or k3s from a local registry | screenshots and fixes in `docs/week22.md` |
| 7 | Add a CI job that builds the bundle, installs it with no network and runs the tests | the job is green |
| 8 | Push as `airgap-kit`, tag `v0.1.0` | CI green |

---

## Role-play — the change advisory board

Message me **“Start Week 22 role-play”**. I play Greg Hollis, who chairs the change advisory board at a regional hospital network that wants P3-style triage for its patient-transport desk. Nothing enters their network without the board’s approval. He asks how your software gets in, what exactly is in it, how he knows it has not been changed, and how it is updated and rolled back.

Your goals:

- explain the bundle, its manifest and its hashes in terms a non-developer can act on
- offer what his security team needs to check it themselves (reproducible builds, the lock, an SBOM)
- agree an update process: how often, who approves, how a rollback works
- leave with the board’s list of conditions, written down

---

## Decomposition case — “it worked in staging”

A team delivers a Python service to a customer’s air-gapped plant network. Staging (Ubuntu 24.04, with internet) is green. On the plant’s RHEL 8 servers, the install fails: `pip` tries to reach PyPI for `numpy`, then fails building `cryptography` from source. The team’s install notes say `pip install -r requirements.txt`, and `requirements.txt` has lines like `numpy>=1.26`.

Write a one-page postmortem:

1. List every cause you can find in the description (there are at least four).
2. For each, the change that prevents it, using this week’s tools and vocabulary.
3. What should staging have looked like to catch this before shipping?
4. What goes into the delivery checklist for the next air-gapped customer?

Message me **“Review my Week 22 case”** with your answer.

---

## Writing task — the offline install guide

Write `INSTALL-OFFLINE.md` for P3, for a customer’s Linux administrator who has never used Python packaging tools: what they receive, how to check it, the exact install commands, where the data folder goes and how `TRIAGE_DATA` points at it, how to tell it worked, how to upgrade, and how to roll back to the previous bundle. Test it by following it yourself, word for word, in a clean container.

---

## Done when

- [ ] All 18 tests pass, ruff is clean, CI is green, `v0.1.0` tagged
- [ ] P3 installed and tested in a container with no network, from a bundle you built
- [ ] The image builds with `--network=none`; the chart passes `helm lint` and installs
- [ ] A CI job installs the bundle offline and runs the tests
- [ ] You can explain, without notes, what each part of a wheel filename means and why `manylinux_2_28` matters for RHEL 8
- [ ] Role-play done, case reviewed, offline install guide written and tested

**Next week:** P3 moves into a second AWS account that plays the customer: cross-account roles, VPC endpoints, and Bedrock reached privately.
