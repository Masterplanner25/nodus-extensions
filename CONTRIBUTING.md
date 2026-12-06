# Contributing to nodus-extensions

## Note on naming

This is `nodus-extensions` (plural) — not `nodus-extension` (singular).
See the README for the distinction.

## Setup

```bash
git clone https://github.com/Masterplanner25/nodus-extensions.git
cd nodus-extensions
pip install -e ".[dev]"
```

## Running tests

```bash
pytest tests/ -q
```

Tests use `asyncio.run()` — do not use `asyncio.get_event_loop().run_until_complete()`
(deprecated in Python 3.10+, raises in strict mode on 3.12+).

The container tier needs Docker and isn't covered by `pytest`. To run CI's check
locally, with Docker running:

```bash
docker pull python:3.11-slim
python .github/container_check.py
```

## Code style

- Python 3.11+
- No required external dependencies (stdlib only)
- `asyncio.run()` for sync test wrappers around async hooks
- `SandboxTier` is a class of named string constants — use them, not literal strings

## Changing the manifest, phases or sandboxes

Extension authors depend on the manifest format, the ABI and surface constants,
and the hook phases. Read [Compatibility](README.md#compatibility) in the README
first. A change that makes a sandbox tier isolate less (a `docker run` flag
dropped, a weaker default) is a security change: say so in the PR and the
CHANGELOG.

## Submitting changes

`main` is protected. Every change goes through a pull request, including the
maintainer's.

1. Fork the repo, or create a branch from `main`.
2. Add tests for any new behaviour.
3. Add an entry under `## [Unreleased]` in `CHANGELOG.md`, in the same PR.
4. Open a pull request saying what changes and why.
5. CI (`.github/workflows/ci.yml`) runs two jobs:
   - **`test`**:
     - pytest on Python 3.11, 3.12 and 3.13;
     - builds the wheel and sdist and checks them with `twine check`;
     - installs the wheel in a clean venv and runs code in the subprocess tier.
   - **`container`**: real containers through `OciSandboxRunner`, checking the
     round trip and the isolation (`.github/container_check.py`).

   The PR can merge only when `test` passes and the branch is up to date with
   `main`. Use "Update branch" on the PR if it falls behind. `container` isn't
   required, since it pulls an image from Docker Hub, but a failure there means
   the container tier doesn't do what the docs say.
