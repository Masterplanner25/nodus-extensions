# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [0.2.0] — 2026-12-06

**An entry point's `setup()` receives an `ExtensionHooks`, not the `HookRunner`
itself (#7).** It has the same `register`/`run`/`hook_count`/`registered_phases`,
but it records every hook under the extension's manifest name, and its
`unregister()` removes only that extension's hooks. A `setup()` that checks
`isinstance(hooks, HookRunner)`, or that unregistered other extensions' hooks,
behaves differently. **`load()` now raises `ExtensionLoadError` for an entry point
that can't run (#6)**, where it used to log and list the extension as loaded. Under
the README's Compatibility rules that makes this a minor release.

### Fixed

- **#8: `run_file` raised a raw `OSError` where `run_code` raised `SandboxError`.**
  A caller catching the runners' documented error type missed `run_file`'s failures,
  such as a missing interpreter. `OciSandboxRunner.run_code` had the same gap for
  any `OSError` but `FileNotFoundError` (a `PermissionError` launching `docker`, for
  example). Now:
  - **One helper.** All three methods start their process through one helper,
    `_run_process`, whose single `try/except` turns any failure to run, or a
    timeout, into `SandboxError` with the original as `__cause__`. The contract
    can't drift between them again.
  - **Timeout message.** It now reads "Subprocess timed out after Ns" for every
    method; it used to say "Script" or "Container" for some.
- **#5: `discover("dir")` with a single string silently returned `[]`.** It iterated
  the string's characters as if each were a directory. And since `"."` is one, a
  relative path like `"./ext"` scanned the current directory instead. A `str` or
  `pathlib.Path` is now taken as one directory; a `Path` used to raise `TypeError`.
  Lists (and any iterable) work as before. A path that isn't a directory is logged
  at debug level.
- **#6: `load()` reported an extension as loaded when its entry point never ran.**
  - **No hook runner.** A registry built without one imported the entry point but
    never called it. The registry now makes its own `HookRunner`, exposed as
    `registry.hook_runner`, so the entry point always runs.
  - **Broken entry points.** A missing function was silently skipped, and import
    errors or a raising `setup()` were only logged. Each now raises
    `ExtensionLoadError`.
  - **Order and rollback.** The entry point runs before the extension is
    registered, its provenance recorded or `on_load` called. A failed load leaves no
    trace, and hooks it registered before failing are removed. A failed reload
    keeps the version already loaded.
- **#7: `unload()` left an extension's hooks running.** It removed only hooks
  registered with `extension_id` equal to the manifest name. The entry point got the
  shared runner and could pick any id, so hooks registered under another kept
  running after `unload()` returned `True`.
  - **The fix.** `load()` now hands the entry point an `ExtensionHooks` view that
    fixes `extension_id` to the manifest name, so `unload(name)` removes all of the
    extension's hooks, including ones registered later through a kept reference.
  - **Isolation.** The view's `unregister()` can't remove another extension's
    hooks, as the shared runner's could.
  - **Optional id.** `register()` on the view doesn't need an `extension_id`. On the
    runner it was required, so a `setup()` that omitted it raised `TypeError`, which
    `load()` logged and swallowed.
  - **Logging.** A failing `unregister` during `unload()` is logged, no longer
    silently swallowed.

### Added

- **`ExtensionHooks`**, exported, for annotating an entry point's argument (#7).
- **`ExtensionLoadError`** and **`ExtensionRegistry.hook_runner`**, exported (#6).

- **`py.typed`.** The package already had type hints, but without this marker mypy
  and other type checkers ignored them in an installed copy.
- **PyPI metadata.** Adds classifiers (Python 3.11–3.13, `Framework :: AsyncIO`,
  `Topic :: Security`, `Typing :: Typed`), keywords, and Changelog and Issues links.
  `license` is now the SPDX expression `"MIT"` rather than the deprecated
  `{ text = ... }` table.
- **README: "Compatibility".** Lists what extension authors depend on (the manifest
  file and fields, the ABI, surface, owner and tier constants, the hook phases) and
  which changes break them or weaken a sandbox.
- **The container tier is tested.** CI's `container` job runs `OciSandboxRunner`
  against a real Docker. It checks the stdin/stdout round trip, no outbound network,
  no capabilities, `NoNewPrivs`, and that a failing exit is reported. The test suite
  never started a container.

---

## [0.1.0] — 2026-05-30

Initial release, published to [PyPI](https://pypi.org/project/nodus-extensions/0.1.0/)
(no git tag). This entry was corrected on 2026-12-05 to match the code in the published
wheel, whose modules match `nodus_extensions/` on `main`; the original text described
several signatures the package does not have.

### Added

- **`ExtensionManifest`** — typed extension declaration (dataclass). Fields: `name`,
  `version`, `abi_version`, `surfaces`, `owner_class`, `sandbox_tier`,
  `description`, `entry_point`, `extra`. `validate()` raises
  `ManifestValidationError` on an invalid field; construction does not validate.
  `from_dict()` drops unknown keys.

- **ABI version constants** — `MANIFEST_ABI_V1`, `NODE_REGISTRATION_ABI_V1ALPHA1`,
  `WEBHOOK_REGISTRATION_ABI_V1ALPHA1`, `FLOW_REGISTRATION_ABI_V1ALPHA1`,
  `AGENT_TOOL_REGISTRATION_ABI_V1ALPHA1`, `PLANNER_BACKEND_REGISTRATION_ABI_V1ALPHA1`,
  `SUPPORTED_ABI_VERSIONS`, `ALL_SURFACES`.

- **Surface constants** — `SURFACE_MANIFEST`, `SURFACE_DYNAMIC_NODE`,
  `SURFACE_WEBHOOK`, `SURFACE_FLOW`, `SURFACE_AGENT_TOOL`, `SURFACE_PLANNER`.

- **Owner constants** — `OWNER_RUNTIME_BUILTIN`, `OWNER_FIRST_PARTY_APP`,
  `OWNER_EXTERNAL_THIRD_PARTY`.

- **`SandboxTier`** — string constants `INSECURE_DEV` | `CONTAINER` | `STRONG`, and `ALL`.

- **`ExtensionRegistry`** — disk-discovery registry. `discover(paths)` takes a list
  of directories and returns validated manifests found in their subdirectories
  (`extension.json`, `manifest.json` or `nodus_extension.json`). `load(manifest)`
  registers one and records its provenance, `get(name)`, `list_all()`,
  `unload(name)`, `provenance(name)`. Thread-safe.

- **`HookRunner`** — phase hook lifecycle. `register(phase, fn, *, extension_id,
  priority=0)`, `unregister(extension_id)`, async `run(phase, params)`.
  Phase constants: `PHASE_INIT`, `PHASE_BEFORE_AGENT_START`,
  `PHASE_BEFORE_MODEL_RESOLVE`, `PHASE_AFTER_AGENT_END`, `PHASE_SHUTDOWN`,
  `ALL_PHASES`.

- **`SubprocessSandboxRunner`** — insecure-dev tier. `run_code(code)` and
  `run_file(path)` run Python in a child process, with `input_data` sent as JSON
  on stdin. Returns `SandboxResult`.

- **`OciSandboxRunner`** — container-grade tier. `run_code(code)` via `docker run`.
  Requires Docker.

- **`make_runner(tier)`** — factory returning the appropriate runner for a
  `SandboxTier`.

- **`SandboxResult`** — `stdout`, `stderr`, `returncode`, `output` (parsed),
  `ok` (bool). **`SandboxError`**.

- **`ExtensionProvenance`** — extension_name, source, owner_class, trust_class,
  loaded_at, loaded_by.

- **`ProvenanceInventory`** — thread-safe registry. `record`, `get`,
  `list_all`.

- **`derive_trust_class(manifest)`** — maps the manifest's owner class to a trust
  classification.

- **35 tests** in `tests/test_extensions.py`. Uses `asyncio.run()` (not
  deprecated `get_event_loop().run_until_complete()`).

- **No required dependencies** — pure stdlib.

[0.2.0]: https://github.com/Masterplanner25/nodus-extensions/releases/tag/v0.2.0
[0.1.0]: https://pypi.org/project/nodus-extensions/0.1.0/
