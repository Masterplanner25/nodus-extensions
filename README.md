# nodus-extensions

**Typed, versioned, sandboxed extension loading for Nodus AI systems.**

Provides ABI versioning constants, a hook lifecycle runner, subprocess and OCI
sandbox runners, a disk-discovery extension registry, and a provenance inventory.
No required external dependencies — pure stdlib.

> **Note on naming:** This package (`nodus-extensions`, plural) is distinct from
> [`nodus-extension`](https://github.com/Masterplanner25/nodus-extension) (singular).
> `nodus-extension` is the nodus-lang companion that provides `.nd` script bindings
> (`import "nodus-extension"`). This package is a standalone Tier 4 library for
> building extension-hosting platforms in Python. It does not depend on nodus-lang.

> **Status:** v0.2.0 — published on [PyPI](https://pypi.org/project/nodus-extensions/).

---

## Install

```bash
pip install nodus-extensions
```

---

## What it provides

| Component | Purpose |
|---|---|
| `ExtensionManifest` | Typed extension declaration (name, version, ABI, surfaces, owner, sandbox tier) |
| `ExtensionRegistry` | Disk-discovery registry: `discover()`, `load()`, `get()`, `list_all()`, `unload()` |
| `HookRunner` | Phase hook lifecycle: `register()`, `unregister()`, `run()` |
| `SubprocessSandboxRunner` | Insecure-dev tier: runs Python code or a file as a child process |
| `OciSandboxRunner` | Container-grade tier: runs Python code via `docker run` |
| `make_runner(tier)` | Factory for the appropriate sandbox runner |
| `ExtensionProvenance` / `ProvenanceInventory` / `derive_trust_class` | Source, owner, trust class, load time tracking |

---

## ExtensionManifest

```python
from nodus_extensions import (
    ExtensionManifest, SandboxTier,
    MANIFEST_ABI_V1, SURFACE_AGENT_TOOL, OWNER_EXTERNAL_THIRD_PARTY,
)

manifest = ExtensionManifest(
    name="myapp.greet-extension",
    version="1.0.0",
    abi_version=MANIFEST_ABI_V1,
    description="Greets users",
    surfaces=[SURFACE_AGENT_TOOL],
    owner_class=OWNER_EXTERNAL_THIRD_PARTY,
    sandbox_tier=SandboxTier.INSECURE_DEV,
)
manifest.validate()   # raises ManifestValidationError on an invalid field
```

Fields: `name`, `version`, `abi_version` (required), `surfaces`, `owner_class`,
`sandbox_tier`, `description`, `entry_point`, `extra`. Construction does not
validate; call `validate()` (`ExtensionRegistry.load()` does). It checks that
`name` and `version` are non-empty and that `abi_version`, each surface and
`sandbox_tier` are known values. `ExtensionManifest.from_dict(data)` builds one
from a dict and silently drops keys that are not fields.

`SandboxTier` is a class of string constants: `INSECURE_DEV`
(`"insecure_dev_subprocess"`), `CONTAINER` (`"containerized_oci"`), `STRONG`
(`"strong_sandbox_vm"`).

### ABI version constants

| Constant | Value |
|---|---|
| `MANIFEST_ABI_V1` | `"aindy.extension.manifest/v1"` |
| `NODE_REGISTRATION_ABI_V1ALPHA1` | `"aindy.extension.node-registration/v1alpha1"` |
| `WEBHOOK_REGISTRATION_ABI_V1ALPHA1` | `"aindy.extension.webhook-registration/v1alpha1"` |
| `FLOW_REGISTRATION_ABI_V1ALPHA1` | `"aindy.extension.flow-registration/v1alpha1"` |
| `AGENT_TOOL_REGISTRATION_ABI_V1ALPHA1` | `"aindy.extension.agent-tool-registration/v1alpha1"` |
| `PLANNER_BACKEND_REGISTRATION_ABI_V1ALPHA1` | `"aindy.extension.planner-backend-registration/v1alpha1"` |

`SUPPORTED_ABI_VERSIONS` is the set of these. The surface constants
(`SURFACE_MANIFEST`, `SURFACE_DYNAMIC_NODE`, `SURFACE_WEBHOOK`, `SURFACE_FLOW`,
`SURFACE_AGENT_TOOL`, `SURFACE_PLANNER`, all in `ALL_SURFACES`) are what
`surfaces` may contain.

---

## ExtensionRegistry

```python
from nodus_extensions import ExtensionRegistry

registry = ExtensionRegistry()

# discover() takes one base directory (str or Path) or a list of them, and
# returns validated manifests from their immediate subdirectories. It does not
# register them. Through 0.1.0 only a list worked: a single string was iterated
# character by character and silently found nothing (#5).
manifests = registry.discover(["extensions/"])
for m in manifests:
    registry.load(m, source="extensions/")

registry.load(manifest, source="local")          # load() takes a manifest, not a path

ext = registry.get("myapp.greet-extension")      # ExtensionManifest | None
all_exts = registry.list_all()                   # list[ExtensionManifest]
print(registry.provenance("myapp.greet-extension").trust_class)
print(registry.unload("myapp.greet-extension"))  # True if it was registered
```

Output:

```
untrusted
True
```

In each subdirectory, `discover()` reads the first of `extension.json`,
`manifest.json` or `nodus_extension.json` that exists (not
`nodus-extension.json`), and logs and skips one that fails to parse or validate.

`ExtensionRegistry(hook_runner=None, provenance=None, on_load=None)`: `load()`
validates the manifest, then, if it has an `entry_point` (`"module:function"`,
default function `setup`), imports it and calls `function(hooks)`. Only then
does it register the extension, record its provenance and call `on_load`.
- **No runner given:** the registry makes its own, so the entry point always
  runs. Run its hooks through `registry.hook_runner`.
- **Entry point can't run:** if the module fails to import, lacks the named
  function, or the function raises, `load()` raises `ExtensionLoadError` (the
  cause is `__cause__`). The extension is not registered, and hooks it registered
  before failing are removed. For a failed *reload* of an extension that's
  already loaded, the loaded version stays, hooks included.

Through 0.1.0 these failures were logged or ignored and the extension was
listed as loaded anyway. A registry built without a `hook_runner` imported
entry points but never called them (#6).

`hooks` is an `ExtensionHooks`: a view of the shared runner bound to this
extension.
- **Attribution:** every hook registered through it is recorded under the
  manifest's `name`, whatever `extension_id` the extension passes (it may pass
  none).
- **Unload:** `unload(name)` removes all of the extension's hooks, including any
  registered later through a kept reference to the view.
- **Isolation:** the view's `unregister()` removes only this extension's own
  hooks, so an extension can't remove another's.
- **Pass-through:** `run()`, `hook_count()` and `registered_phases()` go to the
  shared runner.

```python
def setup(hooks):                      # entry_point = "my_ext:setup"
    hooks.register("init", lambda params: "ready")
```

Through 0.1.0, the entry point got the shared runner itself. Hooks registered
under any `extension_id` other than the manifest name kept running after
`unload()`, and an extension could unregister another extension's hooks (#7).

---

## HookRunner

```python
import asyncio
from nodus_extensions import (
    HookRunner,
    PHASE_INIT, PHASE_BEFORE_AGENT_START,
    PHASE_BEFORE_MODEL_RESOLVE, PHASE_AFTER_AGENT_END, PHASE_SHUTDOWN,
)

runner = HookRunner()

def my_init_hook(params: dict) -> None:
    print("Initialising:", params)

runner.register(PHASE_INIT, my_init_hook, extension_id="myapp.greet-extension")
results = asyncio.run(runner.run(PHASE_INIT, {"context": "startup"}))
print(runner.unregister("myapp.greet-extension"))   # hooks removed, all phases
```

Output:

```
Initialising: {'context': 'startup'}
1
```

`register(phase, fn, *, extension_id, priority=0)`. Hooks run in ascending
`priority`, registration order among equals. Sync hooks are called directly;
a coroutine result is awaited. `run()` returns the list of non-`None` results;
for `PHASE_BEFORE_MODEL_RESOLVE` it stops at the first non-`None` result. A hook
that raises is logged and skipped.

---

## Sandbox runners

```python
from nodus_extensions import SubprocessSandboxRunner, OciSandboxRunner, make_runner, SandboxTier

# Subprocess (insecure-dev: same OS user and environment as the host)
runner = SubprocessSandboxRunner(timeout_seconds=10)
code = "import json, sys; data = json.load(sys.stdin); print(json.dumps({'greeting': 'hi ' + data['name']}))"
result = runner.run_code(code, input_data={"name": "Alice"})
print(result.ok, result.returncode, result.output)
# also: result.stdout, result.stderr; runner.run_file(path, input_data=...)

# Factory
runner = make_runner(SandboxTier.INSECURE_DEV)   # SubprocessSandboxRunner
runner = make_runner(SandboxTier.CONTAINER)      # OciSandboxRunner
```

Output:

```
True 0 {'greeting': 'hi Alice'}
```

`input_data` is sent to the child's stdin as JSON; `output` is stdout parsed as
JSON, or the stripped text if it is not JSON.

**Errors are the same for every runner method:**
- **Failure to run** (a missing interpreter, `docker` unavailable, an `OSError`
  starting the process) or a **timeout** raises `SandboxError`, with the original
  as `__cause__`.
- **A process that runs and exits non-zero** is a result (`result.ok` is
  `False`), not an error. That includes `run_file` on a missing script, which
  Python itself reports.

Through 0.1.0 `run_file` let `OSError` escape where `run_code` raised
`SandboxError`, and `OciSandboxRunner` let any `OSError` but
`FileNotFoundError` escape (#8).
`make_runner(SandboxTier.STRONG)` raises `ValueError`.

`OciSandboxRunner(image="python:3.11-slim", timeout_seconds=30)` has `run_code()`
only (no `run_file()`). It runs `docker run --rm -i --cap-drop ALL
--security-opt no-new-privileges --network none <image> python3 -c <code>`, and
raises `SandboxError` if `docker` is not on `PATH`:

```python
runner = OciSandboxRunner(image="python:3.11-slim")
result = runner.run_code(code, input_data={"name": "Alice"})
```

---

## Provenance

```python
from nodus_extensions import ExtensionProvenance, ProvenanceInventory, derive_trust_class

inventory = ProvenanceInventory()
prov = ExtensionProvenance(
    extension_name="myapp.greet-extension",
    source="local",
    owner_class=manifest.owner_class,
    trust_class=derive_trust_class(manifest),   # takes the manifest
)
inventory.record(prov)

all_prov = inventory.list_all()
entry = inventory.get("myapp.greet-extension")
print(entry.trust_class)
```

Output:

```
untrusted
```

`derive_trust_class(manifest)` maps `OWNER_RUNTIME_BUILTIN` to `"trusted"`,
`OWNER_FIRST_PARTY_APP` to `"sandboxed"` and anything else to `"untrusted"`.
`ExtensionRegistry.load()` records provenance this way itself.

---

## Compatibility

Extension authors write against this package in three places. A change that
breaks one breaks every extension built on it, often without an error, because
the registry skips manifests that fail to validate.

- **The manifest file**: `extension.json`, `manifest.json` or
  `nodus_extension.json`, with `ExtensionManifest`'s fields (`name`, `version`,
  `abi_version`, `surfaces`, `owner_class`, `sandbox_tier`, `description`,
  `entry_point`, `extra`).
- **The constants** in a manifest: the `abi_version` strings
  (`SUPPORTED_ABI_VERSIONS`), the surface ids (`ALL_SURFACES`), the owner
  classes, and the `SandboxTier` values.
- **The hook phases** (`ALL_PHASES`), and which of them are first-match and
  which call every hook.

**What counts as breaking:**

| Change | Effect on existing extensions | Kind |
|---|---|---|
| An ABI version, surface id, owner class or `SandboxTier` value removed or renamed | Manifests using it fail validation and are skipped at discovery | Breaking |
| A manifest field removed or renamed, or a new field without a default | Existing manifests fail to load | Breaking |
| A manifest filename dropped from discovery | Extensions using it are no longer found | Breaking |
| A hook phase removed or renamed, or switched between first-match and call-all | Hooks stop running, or run differently | Breaking (behaviour) |
| **A sandbox tier isolates less** (a `docker run` flag dropped, a weaker default) | Not a compatibility question but a security one | Needs a security note |
| A new ABI version, surface, phase, optional field or runner | None | Compatible |

Before 1.0, a compatible change takes a patch release and a breaking change a
minor release (0.x → 0.x+1). A breaking change's CHANGELOG entry opens by saying
what breaks. CI's `container` job checks the container tier's isolation (no
network, no capabilities, no new privileges) against a real Docker on every
change.

This is `nodus-extensions` (plural). Code that imports `nodus_extension`
(singular) is not affected by changes here.

---

## Design

- **No required dependencies.** Pure stdlib (`asyncio`, `threading`,
  `subprocess`, `importlib`, `pathlib`, `json`, `logging`).
- **Thread-safe.** `ExtensionRegistry`, `HookRunner` registration and
  `ProvenanceInventory` use `threading.Lock`.
- **Sandbox tiers are explicit.** `SandboxTier.INSECURE_DEV` (subprocess)
  and `SandboxTier.CONTAINER` (OCI) are named constants, not flags.

---

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -q
```

---

## License

MIT — see [LICENSE](LICENSE).
