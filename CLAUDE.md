# nodus-extensions — Claude instructions

## What this is, and where it sits

A Tier 4 **extension-loading library** for Python hosts: `ExtensionManifest` with
ABI-version and surface constants, a disk-discovery `ExtensionRegistry`, a phase-hook
`HookRunner` (async), `SubprocessSandboxRunner` / `OciSandboxRunner` behind
`make_runner(tier)`, and a `ProvenanceInventory`. Stdlib only, no runtime
dependencies. Published to **PyPI** as `nodus-extensions`, module
`nodus_extensions`, flat layout, setuptools.

How it relates to Nodus (the language lives at `C:\dev\Coding Language`, repo
`Masterplanner25/Nodus`):

- It does **not** depend on `nodus-lang` and has no `.nd` bindings, so it is **not a
  registered dependent**: nodus-lang's Gate 10a does not run this suite. The one
  declared consumer found locally is Infinity Claw (`C:\dev\claw`), whose
  `pyproject.toml` requires `nodus-extensions>=0.1.0` though its code does not import
  it.
- **It is not `nodus-extension` (singular)**, `C:\dev\nodus-extension`: that is the
  nodus-lang plugin framework with `attach_to_runtime()` and the `ext_*` bindings, and
  it is the one nodus-sdk and the language guides mean. Both packages export a class
  named `ExtensionRegistry`, so that name does not tell them apart. See the language
  repo's `docs/ecosystem/README.md`, "Naming note". Check which one you are in before
  acting on an issue or a doc.

## Running and testing

```powershell
cd C:\dev\nodus-extensions
"C:/dev/Coding Language/.venv/Scripts/python.exe" -m pytest -q
& "C:/dev/Coding Language/.venv/Scripts/python.exe" -m ruff check .
```

The language repo's `.venv` has this package installed editable and has
`pytest-asyncio` (the config sets `asyncio_mode = "auto"`). All tests are in
`tests/test_extensions.py`. `ruff check .` is not clean today.

`OciSandboxRunner` shells out to `docker run`. The pytest suite only checks that
`make_runner` returns it and never starts a container. CI's `container` job covers
that (below).

**CI** (`.github/workflows/ci.yml`, since 2026-12-06) has two jobs:
- **`test`**, the required status check on `main` (branches up to date, applied to
  admins). It runs pytest on Python 3.11, 3.12 and 3.13, the versions the classifiers
  list; a new classifier needs a matching version in the job. It builds the wheel and
  sdist and runs `twine check`. From `/tmp`, it installs the wheel and checks that it
  ships `py.typed` and `LICENSE` and runs code in the subprocess tier. If the job is
  renamed, the protection rule has to change with it.
- **`container`**, not required, since it pulls `python:3.11-slim` from Docker Hub.
  It runs `.github/container_check.py`: real containers through `OciSandboxRunner`,
  checking the stdin/stdout round trip, no outbound network, `CapEff`/`CapPrm` 0,
  `NoNewPrivs` 1, and a non-zero exit reported as a failure. To run it locally,
  Docker must be running (on this machine the Docker Desktop engine is often not
  running).

No dependents job: claw declares this package but doesn't import it.

## Rules

- **Run an async hook from sync test code with `asyncio.run()`**, not
  `asyncio.get_event_loop().run_until_complete()`, which fails on Python 3.11+ when
  no loop is set (recorded in the language repo's `CLAUDE.md`).
- **Keep the package stdlib-only**; that is its stated contract (README,
  `CONTRIBUTING.md`).

## Version: one place

`pyproject.toml` (`version =`). There is no `__version__` and no test pins the
version. `README.md` and `llms.txt` state it in prose.

## Release

Published on PyPI: 0.1.0 (no tag, no GitHub release; its CHANGELOG link points at
PyPI) and 0.2.0 (2026-12-06, tag `v0.2.0` with a GitHub release). 0.2.0 was a minor:
`setup()` receives `ExtensionHooks` (#7), and `load()` can raise `ExtensionLoadError`
(#6).

1. `CHANGELOG.md` `[Unreleased]` → `[X.Y.Z] — date`; bump `pyproject.toml`.
2. Run the suite. PR to `main` and merge it.
3. From a clean tree, clear `dist/` (it holds the 0.1.0 build), then
   `python -m build` → `python -m twine check dist/*`.
4. `python -m twine upload dist/nodus_extensions-X.Y.Z*` (account-scoped token in
   `~/.pypirc`). **Never write a token into any file in any repo.**
5. Tag `vX.Y.Z` and create the GitHub release **only after** the upload succeeds.
6. `pip install nodus-extensions==X.Y.Z` in a fresh venv to confirm. PyPI's JSON API
   and simple index lag for minutes after an upload; that is not a failed upload.

## Repo mechanics

- **Default branch is `main`**; it requires a PR. Branch, PR, the user merges. Local
  `docs/add-llms-txt` is a merged leftover.
- Commit with the `Co-Authored-By: Claude <model you are running> <noreply@anthropic.com>`
  trailer.
- A commit or PR body with `fix`/`close`/`resolve` before `#N` closes issue N on merge,
  even after "not". Only use them for issues the change resolves.
- `CHANGELOG.md` entries go in `[Unreleased]` in the same PR as the change.
- `Session Handoff Summary.md` at the root is gitignored: local notes on where work
  stopped, never committed.
