# Week 1: Toolchain and project layout

## This week at a glance

By Sunday you will have built **csvprof**, a packaged command-line tool that reads a messy customer CSV and reports what is wrong with it: row counts, nulls, duplicates and bad dates. It’s the first thing an FDE runs on day one with a customer’s data.

You’ll also set up the toolchain that every later week uses: uv, a src layout, pytest, Ruff, pre-commit and a Git habit worth showing off.

| Block | Hours | What |
| --- | --- | --- |
| Learn | 8 | Setup and Lessons 1–6 |
| Build | 9 | csvprof, Stages 1–7 |
| Customer drill | 3 | One role-play and one decomposition case |
| Write | 2 | A data-quality note to the customer |

**Starter pack:** `week01-csvprof.zip` holds a `starter/` project (code with TODOs, 50 tests, two messy CSV files) and a `solutions/` folder. At the start, 49 of the 50 tests fail; that failing list is your to-do list.

**How each exercise works:** read the TODO in the code, try it, then run its tests. Stuck for more than 15 minutes? Open the hint. Still stuck? Open the solution, read it, close it, and type it out yourself without looking.

## Setup on Mac and Windows with WSL (about 1 hour)

You work on two machines, so set both up the same way. After setup, every command in this curriculum is identical on both, because WSL gives you a real Linux shell.

### Windows: get WSL right first

In PowerShell as administrator:

```powershell
wsl --install -d Ubuntu
```

Then restart, open Ubuntu, and create your Linux user. Two rules that save hours later:

- **Keep code in your Linux home** (`~/code`), never under `/mnt/c/...`. File access across the Windows boundary is many times slower, and tools like pytest and Ruff feel it.
- **Open projects from WSL** with `code .` so VS Code runs its WSL extension and uses the Linux Python, not a Windows one.

### Both machines

```bash
# 1. uv: installs Python, manages environments and dependencies
curl -LsSf https://astral.sh/uv/install.sh | sh
# (Mac alternative: brew install uv)

# 2. Git identity
git config --global user.name "Mike ..."
git config --global user.email "you@example.com"
git config --global init.defaultBranch main

# 3. An SSH key for GitHub (one per machine)
ssh-keygen -t ed25519 -C "mac"   # or -C "wsl"
cat ~/.ssh/id_ed25519.pub        # paste into GitHub > Settings > SSH keys
ssh -T git@github.com            # should greet you by username

# 4. A home for the curriculum
mkdir -p ~/code
```

In VS Code, install the Python, Ruff and (on Windows) WSL extensions.

- [ ] `uv --version` works on both machines
- [ ] `ssh -T git@github.com` greets you on both machines
- [ ] On Windows, `pwd` inside your project shows `/home/...`, not `/mnt/c/...`

## Lesson 1: uv and virtual environments (1 hour)

**The point:** a customer’s engineer should get your exact working setup with one command, and your project must never break their other Python projects.

### Why environments exist

Every Python project needs its own set of packages at specific versions. Install them all into the system Python and two projects that need different versions of the same library will break each other. A **virtual environment** is a private folder (`.venv`) holding one project’s Python and packages.

### What uv does

uv is a single tool that replaces several older ones: pip (installing), venv (environments), pip-tools (locking), pyenv (Python versions) and pipx (installing CLI tools). It’s also very fast, which matters when you rebuild environments dozens of times a week.

| Command | What it does |
| --- | --- |
| `uv init --package NAME` | Creates a new installable project with a src layout |
| `uv add httpx` | Adds a runtime dependency to pyproject.toml, updates uv.lock, installs it |
| `uv add --dev pytest` | Adds a development-only dependency (tests, linters) |
| `uv sync` | Makes `.venv` match uv.lock exactly, creating it if needed |
| `uv run CMD` | Runs a command inside the project’s environment, syncing first |
| `uv lock --upgrade` | Moves dependencies to their newest allowed versions |
| `uv tool install .` | Installs your CLI globally, isolated from everything else |

Two files work together:

- **pyproject.toml** says what you *want*: “typer, version 0.12 or newer”. You edit it, by hand or with `uv add`.
- **uv.lock** records exactly what you *got*: every package, every exact version, and a hash of every file. uv writes it. Commit it so everyone installs the same bits.

You rarely need to activate the environment by hand. `uv run pytest` always uses the right one.

> **FDE angle:** customer sites often block the public package index, just like your work build environment. uv can install from a private index such as Artifactory instead. Phase 4 covers it properly; for now, know that the lockfile is what makes an install repeatable anywhere.

### Exercise 1.1: feel the lockfile

In a scratch folder (not your csvprof repo):

```bash
cd ~/code && uv init --package scratch && cd scratch
uv add httpx
uv run python -c "import httpx; print(httpx.__version__)"
```

Now answer these by looking, not guessing:

1. What line did `uv add` add to pyproject.toml? Is it an exact version?
2. Open uv.lock and search for `httpx`. What does it record that pyproject.toml doesn’t?
3. Delete `.venv` completely, then run `uv run python -c "import httpx"`. What happened, and why did it work?

- Hint

  Compare the version text in each file. In uv.lock, look at the lines under `[[package]]` for httpx, and at what else got pulled in that you never asked for.
- Solution
  1. Something like `"httpx>=0.28.1"`, a minimum version rather than an exact one, so the project stays flexible.
  2. The exact version, the download URL and a sha256 hash of each file, plus every package httpx itself depends on (httpcore, anyio, certifi, idna and others). These are its transitive dependencies.
  3. `uv run` noticed the environment was missing, rebuilt `.venv` from uv.lock, then ran your command. The lockfile, not the folder, is the source of truth, so `.venv` is disposable and never goes into Git.

### Exercise 1.2: runtime versus dev dependencies

Still in scratch, run `uv add --dev pytest`. Where did pytest land in pyproject.toml, compared with httpx? Why would a customer care about the difference?

- Solution

  httpx is under `[project] dependencies`. pytest is under `[dependency-groups] dev`. When someone installs your tool as a package, only `[project]` dependencies come with it. That keeps what you ship small, and your test tools never land on a customer’s production server, which means less for their security team to review.

## Lesson 2: Project layout and pyproject.toml (1.5 hours)

**The point:** a scripting folder becomes a *package* that anyone can install, test and run the same way.

### The src layout

```text
csvprof/
├── pyproject.toml        # what the project is and needs
├── uv.lock               # exactly what got installed (commit it)
├── README.md
├── src/
│   └── csvprof/          # the importable package
│       ├── __init__.py   # marks the folder as a package
│       ├── reader.py
│       ├── profile.py
│       └── cli.py
├── tests/                # outside the package: never shipped
└── data/                 # sample inputs
```

Why put code under `src/` instead of at the top? Because Python can import anything in the folder you run it from. With code at the top level, your tests might pass by importing the loose files, even though the *installed* package is broken (a missing file, a bad config). With `src/`, the only way to import `csvprof` is to install it, so your tests check what a customer actually gets.

### Reading pyproject.toml

```toml
[project]                       # the package's identity
name = "csvprof"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["typer>=0.12"]  # shipped with the package

[project.scripts]               # terminal commands this package creates
csvprof = "csvprof.cli:app"     # command name = "module.path:object"

[build-system]                  # which tool turns src/ into an installable package
requires = ["hatchling"]
build-backend = "hatchling.build"

[dependency-groups]             # never shipped: dev tools only
dev = ["pytest>=8", "ruff>=0.6", "pre-commit>=3"]

[tool.ruff]                     # every tool reads its own [tool.X] table
line-length = 100
```

`uv sync` installs your own project in **editable** mode: the environment points at your `src/` folder, so edits apply immediately without reinstalling. (If you run `uv init --package` yourself, uv may choose its own `uv_build` backend instead of hatchling. Both work.)

### Exercise 2.1: tour the starter

Unzip the starter pack, then:

```bash
cp -r week01-csvprof/starter ~/code/csvprof && cd ~/code/csvprof
uv sync
uv run pytest -q | tail -1
uv run csvprof --help
```

1. How many tests fail, and roughly what are the three test files about?
2. Why does `uv run csvprof --help` fail even though `src/csvprof/cli.py` exists?

- Solution
  1. 49 fail and 1 passes (the `version` command, which is provided). The files cover reading files, profiling columns and the command line, matching the three modules.
  2. No `[project.scripts]` entry exists yet, so installing the package never created a `csvprof` command. You fix this in Stage 1. The code exists, but the package hasn’t told the installer to make a command for it.

### Exercise 2.2: the src trap, explained

In one or two sentences, as if to a customer’s junior engineer: why might tests pass on your laptop but the installed package fail on theirs, if you didn’t use a src layout?

- Solution

  Without src, tests import the loose files sitting next to them rather than the installed package. So a file left out of the package, or a broken packaging setting, is invisible on your laptop and only shows up when someone installs it properly.

## Lesson 3: Ruff and pre-commit (1 hour)

**The point:** style debates and simple bugs get settled by a machine before code reaches a reviewer, yours or the customer’s.

### Ruff: linter and formatter in one

A **linter** reads code without running it and flags likely bugs. A **formatter** rewrites layout (spacing, quotes, line breaks) so every file looks the same. Ruff does both, very fast.

```bash
uv run ruff check .          # report problems
uv run ruff check . --fix    # fix the safe ones automatically
uv run ruff format .         # reformat everything
```

Ruff’s rules are grouped by letter codes. This curriculum uses five groups:

| Code | Catches | Example |
| --- | --- | --- |
| E | Style errors | Lines that are too long |
| F | Real mistakes | Unused imports, undefined names |
| I | Import order | Standard library, third-party and your own imports mixed together |
| UP | Outdated syntax | `List[str]` where `list[str]` works |
| B | Likely bugs | Mutable default arguments, `zip()` without `strict=` |

You’ll see `# noqa: F401` comments in the starter. They tell Ruff “I know this import is unused right now” (you’ll use it when you fill in the TODO). Delete each one once the import is used.

### pre-commit: the gate before every commit

pre-commit runs a list of checks every time you `git commit`. If one fails, or it fixes a file, the commit stops so you can look. The starter’s `.pre-commit-config.yaml` runs Ruff plus a few hygiene checks (trailing spaces, files missing a final newline, broken TOML, accidentally committed large files).

```bash
uv run pre-commit install           # once per clone: wires it into Git
uv run pre-commit run --all-files   # check everything now
```

### Exercise 3.1: let Ruff find the bugs

Save this as `scratch/bad.py` in your scratch project, then predict what Ruff will say before you run `uv run ruff check bad.py --select E,F,I,UP,B`:

```python
from typing import List
import os
import sys


def add_tag(tag, tags=[]):
    tags.append(tag)
    return tags


def first_names(people: List[dict]) -> List[str]:
    return [p["name"] for p in people]


print(add_tag("vip"))
print(add_tag("late"))
```

1. Which finding is a real bug, and what do the two `print` calls output?
2. Which findings can `--fix` handle safely, and which need a human?

- Hint

  Look for B006. Run the file with `uv run python bad.py` and see whether the second call’s output surprises you.
- Solution
  1. **B006, the mutable default argument**, is the real bug. The default list is created once, when the function is defined, and shared by every call. So the output is `['vip']` and then `['vip', 'late']`: the second call sees the first call’s data. In a customer service handling many requests, that leaks one request’s data into the next. Fix it with `tags=None`, then `tags = [] if tags is None else tags` inside the function.
  2. `--fix` safely removes the unused `os` and `sys` imports (F401), sorts the imports (I001), and rewrites `List[...]` as `list[...]` (UP006/UP035). It won’t touch B006 unless you opt in with the --unsafe-fixes flag, because changing a default argument changes behaviour. That needs a human to decide.

## Lesson 4: A Git workflow a customer can follow (1 hour)

**The point:** at a customer, your repository is a running record of what you did and why. Their engineers will read it long after you leave.

### Four habits

1. **main always works.** Never commit straight to it. Every change happens on a short-lived branch.
2. **One branch per piece of work**, named for what it does: `stage-2-encoding`, `fix-bom-header`.
3. **Small commits with messages that say why.** This curriculum uses the Conventional Commits style: a type, a colon, then a summary in the imperative (“add”, not “added”).
4. **Merge through a pull request**, even when working alone. A PR is where a customer’s reviewer will meet your work, so practise writing good ones now.

| Type | Use for | Example |
| --- | --- | --- |
| feat | New behaviour | `feat: detect semicolon-delimited files` |
| fix | A bug fix | `fix: strip BOM from first header` |
| test | Tests only | `test: cover short rows` |
| docs | README and comments | `docs: add handover notes` |
| chore | Tooling, config, dependencies | `chore: add ruff and pre-commit` |
| refactor | Same behaviour, better code | `refactor: split reader into helpers` |

### The loop you’ll run every stage

```bash
git switch -c stage-2-encoding          # new branch from main
# ...edit, run tests...
git add -p                              # review each change as you stage it
git commit -m "feat: detect file encoding with fallbacks"
git push -u origin stage-2-encoding
# open a PR on GitHub, read your own diff, merge it
git switch main && git pull
```

`git add -p` shows each change and asks whether to include it. It’s the cheapest code review there is, and it catches debug prints and stray edits before they’re committed.

### Exercise 4.1: put csvprof on GitHub

1. Create an empty **private** repo named `csvprof` on GitHub (no README; you have one).
2. In `~/code/csvprof`: `git init`, `uv run pre-commit install`, then commit everything as `chore: starter project from week 1 pack`.
3. Add the remote and push `main`.

- Solution

  ```bash
  cd ~/code/csvprof
  git init
  uv run pre-commit install
  git add .
  git commit -m "chore: starter project from week 1 pack"
  git remote add origin git@github.com:mvhungrydev/csvprof.git
  git push -u origin main
  ```

  If pre-commit stops your first commit, look at what it changed (often a missing final newline), then `git add .` and commit again. That’s the gate doing its job.

### Exercise 4.2: write the message

Write a commit message for each change:

1. You made `read_rows` skip lines where every cell is blank.
2. You added three tests for cp1252 files and changed no code.
3. You renamed a variable from `x` to `encoding` across two files.
4. A header with a BOM used to come out as `\ufeffid` and now comes out as `id`.

- Solution
  1. `feat: skip fully blank lines when reading rows`
  2. `test: cover Windows cp1252 exports`
  3. `refactor: rename x to encoding for clarity`
  4. `fix: strip byte-order mark from first header`. It’s a fix, not a feat, because the old behaviour was wrong. A good PR description would add one line on how a customer would have noticed it: lookups on the `id` column silently failed.

## Lesson 5: Command-line tools with Typer (1.5 hours)

**The point:** most FDE tools first live in a customer’s terminal, a cron job or a CI pipeline. A good CLI explains itself, refuses bad input clearly, and tells scripts whether it worked.

### How Typer works

Typer builds the whole interface from your function’s signature: parameter names become arguments and options, type hints decide how text is converted, and the docstring becomes the help text.

```python
from typing import Annotated

import typer

app = typer.Typer(help="A tiny example app.")


@app.command()
def hello(
    name: Annotated[str, typer.Argument(help="Who to greet.")],
    shout: Annotated[bool, typer.Option(help="Use capitals.")] = False,
    times: Annotated[int, typer.Option(min=1, max=5, help="How many times.")] = 1,
) -> None:
    """Greet someone."""
    message = f"Hello, {name}!"
    for _ in range(times):
        typer.echo(message.upper() if shout else message)


@app.command()
def bye(name: str) -> None:
    """Say goodbye."""
    typer.echo(f"Bye, {name}.")


if __name__ == "__main__":
    app()
```

Running it: `python greet.py hello Ana --shout --times 2` prints HELLO, ANA! twice. `--times 9` is rejected before your code runs, because of `max=5`.

| Concept | Rule |
| --- | --- |
| Argument | Positional and required: `hello Ana` |
| Option | Named, has a default: `--times 2` |
| bool option | Becomes a flag pair: `--shout` / `--no-shout` |
| `Annotated[...]` | Keeps the type and the Typer settings together, leaving the default value plain |
| One command only | Typer runs it directly, without the command name. That’s why csvprof also has a `version` command. |

### Exit codes and output streams

Scripts and pipelines don’t read your messages; they read the **exit code**.

- **0** means it worked.
- **1** means it ran, but the answer is “no” or something failed. Use `raise typer.Exit(code=1)`.
- **2** means it was used wrongly: bad arguments, missing file. Typer does this for you.

Send data to **stdout** (`typer.echo(...)`) and messages to **stderr** (`typer.echo(..., err=True)`). Then `csvprof profile x.csv --json > report.json` gives a clean JSON file, and your warnings still show in the terminal.

### Exercise 5.1: build linecount

In your scratch project, write `linecount.py` with two commands:

- `count PATH [--skip-blank]` prints how many lines the file has. With `--skip-blank`, lines with only whitespace don’t count. If the result is zero, print “File has no lines.” to stderr and exit with code 1. A missing file must exit with code 2 without any code of yours checking for it.
- `about` prints one line describing the tool.

Check it with: a normal file, the same file with `--skip-blank`, a file of only blank lines, and a path that doesn’t exist (`echo $?` shows the exit code).

- Hint

  Use `Path` as the argument’s type and let `typer.Argument(exists=True, dir_okay=False)` reject missing files. `path.read_text(encoding="utf-8").splitlines()` gives you lines without their newline characters.
- Solution

  ```python
  from pathlib import Path
  from typing import Annotated
  
  import typer
  
  app = typer.Typer()
  
  
  @app.command()
  def count(
      path: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="Text file.")],
      skip_blank: Annotated[bool, typer.Option(help="Ignore blank lines.")] = False,
  ) -> None:
      """Count the lines in a file."""
      lines = path.read_text(encoding="utf-8").splitlines()
      if skip_blank:
          lines = [line for line in lines if line.strip()]
      if not lines:
          typer.echo("File has no lines.", err=True)
          raise typer.Exit(code=1)
      typer.echo(len(lines))
  
  
  @app.command()
  def about() -> None:
      """Explain what this tool does."""
      typer.echo("linecount: counts lines.")
  
  
  if __name__ == "__main__":
      app()
  ```

  Note that the parameter `skip_blank` becomes the option `--skip-blank`: Typer swaps underscores for dashes.

## Lesson 6: Reading messy CSV files with the standard library (1.5 hours)

**The point:** customer data never arrives clean. Before you build anything on it, you find out exactly how it's broken, and you tell them.

This week uses only Python's built-in `csv` module. pandas and Polars come in Week 8, and they're easier to use well once you know what they're hiding.

### Five ways a CSV lies to you

**1. Encoding.** A file is bytes; text is bytes decoded with an encoding. Get it wrong and `José` becomes `JosÃ©`, or decoding crashes.

| Encoding | Where it comes from | Tell-tale sign |
| --- | --- | --- |
| UTF-8 | Modern systems, APIs | Most files |
| UTF-8 with BOM | Excel "CSV UTF-8" exports | The first header reads `\ufeffid` instead of `id` |
| cp1252 | Older Excel on Windows | Crashes as UTF-8 on accented letters |
| latin-1 | Last resort | Decodes any bytes, but may show the wrong letters |

The `utf-8-sig` codec reads plain UTF-8 and silently drops a BOM, so it's the right first try.

**2. Delimiter.** Comma-separated files aren't always commas. Many European exports use `;` because the comma is their decimal point. `csv.Sniffer` guesses from a sample.

**3. Quoting.** `1002,"Okafor, Chidi",...` holds one name with a comma inside it. `line.split(",")` splits it in two; the `csv` module doesn't. Open files with `newline=""` (or wrap text in `io.StringIO(text, newline="")`) so quoted fields that contain line breaks survive.

**4. Null values.** People write "nothing" as empty, `NA`, `N/A`, `NULL`, `None`, `nan` or `-`. They all mean the same, and none of them is a real value.

**5. Dates.** The same column holds `2025-03-14`, `03/15/2025` and `15-Mar-2025`, plus `TBD` and the impossible `2025-02-30`. Worse: is `03/04/2025` the 4th of March or the 3rd of April? Code can't know. **That's a question for the customer, not a guess for you.**

### Exercise 6.1: inventory before code

Look at both files in `data/` with your eyes and simple tools before writing any code:

```bash
file data/*.csv           # what encoding does the OS think it is?
head -c 3 data/customers_export.csv | xxd   # the first three bytes
cat -vet data/customers_export.csv | head   # shows hidden characters and line endings (works on Mac and Linux)
iconv -f cp1252 -t utf-8 data/eu_orders.csv # read the Windows file correctly
```

Write a list of every data-quality problem you find in each file. Aim for 10 in `customers_export.csv` and 5 in `eu_orders.csv`.

- Hint

  Go column by column, then row by row. Check: headers, encoding, line endings, quoting, blank lines, missing values (and the different ways they're written), formats within one column, impossible values, inconsistent capitals, duplicate IDs, rows with too few columns.
- Solution

  **customers\_export.csv**
  1. UTF-8 with a BOM (`ef bb bf` are the first three bytes)
  2. Windows line endings (`^M$` `at line ends in cat -vet`)
  3. Headers padded with spaces: `" customer_id "`
  4. A quoted comma: `"Okafor, Chidi"`, which is also last-name-first, unlike the others
  5. A blank line in the middle
  6. Four date formats in `signup_date`, plus `TBD`, `n/a`, an empty value, and the impossible `2025-02-30`
  7. Missing email (1003) and an invalid one (`ben.carter@example` has no domain ending)
  8. `Dallas` and `dallas` are written differently but mean the same city
  9. City `NULL` for 1006
  10. `lifetime_value` written as `N/A`, `-` or missing entirely (row 1008 has only 5 columns)
  11. Customer 1009 appears twice, once with padded spaces and an uppercase email
  12. Accented names (Zoë, Lucía Gómez) that break if the encoding is wrong

  **eu\_orders.csv**
  1. cp1252 encoding (José, Françoise and Søren crash a UTF-8 read)
  2. Semicolon delimiter
  3. Decimal commas and dot thousands: `1.250,00` means one thousand two hundred fifty
  4. Mixed date formats plus `soon`
  5. `03/04/2025` in a European file is probably the 3rd of April, but a US-first parser reads it as the 4th of March. This is the most dangerous problem, because nothing errors.
  6. Empty amount and `NA` status

  csvprof will catch roughly half of these automatically. The rest go in your customer note (see Writing task). Knowing what your tool *can't* see is part of the job.

## Build: csvprof in seven stages (9 hours)

Each stage is one branch, one or more commits, and one merged PR. Run only that stage's tests while you work, then the whole suite before you merge.

| Stage | You write | Tests to run | Time |
| --- | --- | --- | --- |
| 1 | Console script in pyproject.toml | `-k console_script` | 20 min |
| 2 | `detect_encoding`, `detect_delimiter` | `tests/test_reader.py -k "encoding or delimiter"` | 1 hr |
| 3 | `read_rows` | `tests/test_reader.py` | 1.5 hr |
| 4 | `is_null`, `parse_date` | `tests/test_profile.py -k "null or parse_date"` | 1 hr |
| 5 | `profile_column`, `profile_rows` | `tests/test_profile.py` | 1.5 hr |
| 6 | The `profile` command | `tests/test_cli.py` | 1.5 hr |
| 7 | Ruff config, README, install, release | Everything, plus Ruff and pre-commit | 2 hr |

Run tests with `uv run pytest` followed by the selector, for example `uv run pytest tests/test_reader.py -k "encoding or delimiter"`.

### Stage 1: make `csvprof` a real command

Branch: `stage-1-packaging`. Follow the TODO in `pyproject.toml`.

After editing, run `uv sync` again: commands are created when the package is installed, so changing `[project.scripts]` needs a reinstall. You’re done when `uv run csvprof --help` works. It lists only `version` for now; `profile` arrives in Stage 6.

- Hint

  The value is `"module.path:object"`. The module is `csvprof.cli` and the object is the Typer app inside it.
- Solution

  ```toml
  [project.scripts]
  csvprof = "csvprof.cli:app"
  ```

### Stage 2: detect encoding and delimiter

Branch: `stage-2-detect`. Fill in `detect_encoding` and `detect_delimiter` in `reader.py`.

- Hint

  For encoding, loop over `("utf-8-sig", "cp1252")` inside a `try`/`except UnicodeDecodeError`, using `continue` on failure and `return` on success. After the loop, return `"latin-1"`. For the delimiter, one `try`/`except csv.Error` around a single Sniffer call is enough. Note that `.sniff(...)` returns a *dialect* object: the character you want is its `.delimiter`.
- Solution

  ```python
  def detect_encoding(raw: bytes) -> str:
      for encoding in ("utf-8-sig", "cp1252"):
          try:
              raw.decode(encoding)
          except UnicodeDecodeError:
              continue
          return encoding
      return "latin-1"
  
  
  def detect_delimiter(sample: str) -> str:
      try:
          return csv.Sniffer().sniff(sample, delimiters=CANDIDATE_DELIMITERS).delimiter
      except csv.Error:
          return ","
  ```

  Why not try latin-1 inside the loop? It never fails, so anything after it would never be tried. Putting it after the loop makes the "last resort" explicit.

### Stage 3: read the rows

Branch: `stage-3-read-rows`. Fill in `read_rows`, following the six steps in its docstring.

- Hint
  - `next(records, [])` takes the first record from the reader, and gives `[]` for an empty file instead of crashing.
  - `any(cell.strip() for cell in record)` is False for a row of blanks.
  - Padding: `values += [""] * (len(headers) - len(values))`. Multiplying a list by zero or a negative number gives an empty list, so long rows are left alone.
  - `dict(zip(headers, values))` pairs them up. Ruff will ask for `strict=True` on zip (rule B905). With strict, the lengths must match, so slice long rows to `values[: len(headers)]` first.
- Solution

  ```python
  def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
      raw = path.read_bytes()
      text = raw.decode(detect_encoding(raw))
      delimiter = detect_delimiter(text[:4096])
      records = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
  
      headers = [header.strip() for header in next(records, [])]
      rows: list[dict[str, str]] = []
      for record in records:
          if not any(cell.strip() for cell in record):
              continue
          values = [cell.strip() for cell in record]
          values += [""] * (len(headers) - len(values))
          rows.append(dict(zip(headers, values[: len(headers)], strict=True)))
      return headers, rows
  ```

  Notice what this quietly does with a row that has *too many* values: it drops the extras. That's a choice you should be able to defend to a customer. Stretch goal 3 below makes it visible instead.

### Stage 4: nulls and dates

Branch: `stage-4-values`. Fill in `is_null` and `parse_date` in `profile.py`.

- Hint

  `is_null` is one line. For `parse_date`, it's the same try-each-option-in-turn pattern as Stage 2, this time catching `ValueError`. `datetime.strptime` returns a datetime; call `.date()` on it.
- Solution

  ```python
  def is_null(value: str) -> bool:
      return value.strip().lower() in NULL_TOKENS
  
  
  def parse_date(value: str) -> date | None:
      text = value.strip()
      for fmt in DATE_FORMATS:
          try:
              return datetime.strptime(text, fmt).date()
          except ValueError:
              continue
      return None
  ```

  `strptime` checks the calendar for you, which is why `2025-02-30` and `02/30/2026` come back as `None`.

### Stage 5: profile the columns

Branch: `stage-5-profile`. Fill in `profile_column` and `profile_rows`. The docstring lists every key the result dict must have.

- Hint

  Work in this order: `present` (the non-null values), then `parsed` (`parse_date` of each present value), then `is_date`, then `bad_dates`. Guard every division: an empty column must not crash. `sum(x is not None for x in parsed)` counts the successes, because True counts as 1. `profile_rows` is one dict with a list comprehension inside.
- Solution

  ```python
  def profile_column(name: str, values: list[str]) -> dict:
      present = [value for value in values if not is_null(value)]
      parsed = [parse_date(value) for value in present]
      date_hits = sum(result is not None for result in parsed)
      is_date = bool(present) and date_hits / len(present) >= DATE_THRESHOLD
      bad_dates = (
          [value for value, result in zip(present, parsed, strict=True) if result is None]
          if is_date
          else []
      )
      total = len(values)
      nulls = total - len(present)
      return {
          "name": name,
          "count": total,
          "nulls": nulls,
          "null_pct": round(100 * nulls / total, 1) if total else 0.0,
          "distinct": len(set(present)),
          "is_date": is_date,
          "bad_dates": bad_dates,
      }
  
  
  def profile_rows(headers: list[str], rows: list[dict[str, str]]) -> dict:
      return {
          "row_count": len(rows),
          "columns": [profile_column(h, [row[h] for row in rows]) for h in headers],
      }
  ```

  `bool(present) and ...` stops before dividing when there are no values. That’s called short-circuiting, and it’s why the all-null test passes.

### Stage 6: the profile command

Branch: `stage-6-cli`. Write the `profile` command where the TODO block sits in `cli.py`. Use Lesson 5’s `linecount` as your model.

- Hint

  The `--json` flag needs an explicit name, because the parameter is called `as_json`: `typer.Option("--json", help=...)`. The body is four steps: read, profile, print (JSON or table), then the strict check. `json.dumps(report, indent=2)` makes readable JSON.
- Solution

  ```python
  @app.command()
  def profile(
      path: Annotated[
          Path,
          typer.Argument(exists=True, dir_okay=False, readable=True, help="CSV file to profile."),
      ],
      as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")] = False,
      strict: Annotated[
          bool, typer.Option(help="Exit with code 1 if any date column has bad values.")
      ] = False,
  ) -> None:
      """Report row count, nulls, distinct values and bad dates for each column."""
      headers, rows = read_rows(path)
      report = profile_rows(headers, rows)
  
      if as_json:
          typer.echo(json.dumps(report, indent=2))
      else:
          typer.echo(render_table(report))
  
      if strict and any(column["bad_dates"] for column in report["columns"]):
          typer.echo("Bad dates found.", err=True)
          raise typer.Exit(code=1)
  ```

Now try it on the real files:

```text
$ uv run csvprof profile data/customers_export.csv
Rows: 11

column                nulls  null %  distinct  notes
customer_id               0     0.0        10
full_name                 0     0.0        10
email                     1     9.1        10
signup_date               2    18.2         8  date, 2 bad
city                      1     9.1         7
lifetime_value            3    27.3         7
```

Read it like a customer would. 11 rows but 10 distinct IDs means a duplicate. The two bad dates are `TBD` and `2025-02-30`. A null rate over 25% on lifetime value is worth asking about.

### Stage 7: polish and release

Branch: `stage-7-release`.

- [ ] Fill in the Ruff TODO in pyproject.toml, delete every leftover `# noqa: F401`, then get `uv run ruff check .` and `uv run ruff format --check .` to pass
- [ ] `uv run pre-commit run --all-files` passes
- [ ] Write the README as a handover: what it does, install, usage with both sample files, exit codes, and **known limits** (what it can’t detect)
- [ ] Install it like a user would: `uv tool install .`, then run `csvprof profile` from another folder
- [ ] Merge, then tag the release: `git tag v0.1.0 && git push --tags`

* Solution: Ruff config

  ```toml
  [tool.ruff]
  line-length = 100
  target-version = "py312"
  
  [tool.ruff.lint]
  select = ["E", "F", "I", "UP", "B"]
  ```

### Stretch goals (optional, for spare hours)

1. `--date-order dmy` to resolve the `03/04/2025` problem when the customer tells you their convention.
2. `--key customer_id` to report duplicate keys and show which rows they’re in.
3. Count rows with too many or too few columns and report them, instead of silently fixing them.
4. Spot numbers written with decimal commas (`1.250,00`) and flag the column.

## Customer drill and writing task (5 hours)

### Role-play: “It’s clean, just load it” (45 minutes)

**Setup:** Dana Reyes is the operations manager at the logistics company whose export you just profiled. She’s busy, a little defensive about her data, and wants the new dashboard live next week. She tells you the file is clean and asks you to “just load it.”

**Your goals in the conversation:**

1. Tell her the file has problems without making her feel blamed.
2. Get decisions on the two questions only she can answer: is `03/04/2025` month-first or day-first in the EU file, and which of the duplicate 1009 rows is correct?
3. Agree on what happens to bad rows: block the load, load and flag, or fix by hand.
4. Commit to a date you can actually hit.

**To start:** message me “Start Week 1 role-play” and I’ll play Dana. Afterwards, ask me for feedback on clarity, empathy and the commitments you made.

### Decomposition case: “The weekly sales report is always wrong” (45 minutes, timed)

A regional grocery chain’s finance director says the weekly sales report “never matches the tills” and asks you to fix it. Set a 45-minute timer and write out:

1. Your clarifying questions (at least five) before any solution
2. Stakeholders, and what “right” means to each of them
3. The data sources likely involved, and where numbers could diverge between them
4. Sub-problems, ordered by how cheaply each one can be confirmed or ruled out
5. The thinnest first step that would prove where the mismatch comes from

Then message me “Review my Week 1 case” with your notes and I’ll critique them the way an interviewer would.

### Writing: a data-quality note to Dana (2 hours)

Write a note of no more than 300 words, as an email to Dana after the role-play. Use this shape:

- **Subject line** stating the outcome: e.g. “Customer export: ready to load after 3 decisions”
- **First sentence: the verdict**, before any detail
- **What we found**, with numbers from csvprof (11 rows, 1 duplicate ID, 2 bad dates, ...)
- **What only you can decide**, as numbered questions, each with your recommendation
- **What happens next**, with dates
- **Known limits:** what the check didn’t cover (email validity, the decimal commas)

You’ve done it well if Dana could reply “1 yes, 2 the second row, 3 flag them” without needing to open the CSV. Send it to me for a review if you’d like.

## Done when

- [ ] uv, Git and an SSH key working on both your Mac and WSL
- [ ] Exercises 1.1 to 6.1 attempted, each before opening its solution
- [ ] All 50 tests pass: `uv run pytest`
- [ ] Ruff and pre-commit pass with no `# noqa` left in the code
- [ ] Seven merged PRs on GitHub, one per stage, with Conventional Commit messages
- [ ] `csvprof` installed with `uv tool install .` and run from outside the repo
- [ ] README written as a handover, including known limits
- [ ] `v0.1.0` tagged and pushed
- [ ] Role-play and decomposition case done, with feedback noted
- [ ] Data-quality note to Dana written

**Next week:** Week 2 turns csvprof’s dictionaries into proper classes, dataclasses and Pydantic models, so bad data gets rejected with a clear error the moment it arrives.
