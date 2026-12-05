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
`tests/test_extensions.py`. **There is no CI in this repo**; a local run is the only
check before merge. `ruff check .` is not clean today.

`OciSandboxRunner` shells out to `docker run`; the suite only checks that
`make_runner` returns it and never starts a container, so the container tier is
untested.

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
