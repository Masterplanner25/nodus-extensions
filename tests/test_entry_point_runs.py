"""#6: a manifest's entry point always runs, and if it can't, load() fails and
registers nothing."""
import importlib
import itertools
import sys

import pytest

from nodus_extensions import (
    ExtensionLoadError, ExtensionManifest, HookRunner, MANIFEST_ABI_V1, ProvenanceInventory,
)
from nodus_extensions.registry import ExtensionRegistry

_counter = itertools.count()


@pytest.fixture
def make_extension(tmp_path, monkeypatch):
    """Write an entry-point module with *body* and return (manifest, module name)."""
    monkeypatch.syspath_prepend(str(tmp_path))

    def make(name, body, fn="setup"):
        module = f"ext6_entry_{next(_counter)}"
        (tmp_path / f"{module}.py").write_text(body)
        importlib.invalidate_caches()
        manifest = ExtensionManifest(name=name, version="1.0.0", abi_version=MANIFEST_ABI_V1,
                                     entry_point=f"{module}:{fn}")
        return manifest, module
    yield make
    for mod in [m for m in sys.modules if m.startswith("ext6_entry_")]:
        del sys.modules[mod]


_SETUP = '''
CALLED = []
def setup(hooks):
    CALLED.append(hooks)
    hooks.register("init", lambda p: "hello")
'''


def test_without_a_hook_runner_the_entry_point_still_runs(make_extension):
    manifest, module = make_extension("myext", _SETUP)
    reg = ExtensionRegistry()
    reg.load(manifest)
    # Through 0.1.0: setup was imported and never called.
    assert len(sys.modules[module].CALLED) == 1
    assert isinstance(reg.hook_runner, HookRunner)
    assert reg.hook_runner.hook_count() == 1


def test_a_given_hook_runner_is_the_one_used(make_extension):
    manifest, _ = make_extension("myext", _SETUP)
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(manifest)
    assert reg.hook_runner is runner and runner.hook_count() == 1


def test_a_missing_entry_function_fails_load(make_extension):
    manifest, _ = make_extension("myext", _SETUP, fn="no_such_fn")
    reg = ExtensionRegistry()
    with pytest.raises(ExtensionLoadError, match="has no callable 'no_such_fn'"):
        reg.load(manifest)
    # Through 0.1.0 it was listed as loaded.
    assert "myext" not in reg


def test_a_non_callable_entry_attribute_fails_load(make_extension):
    manifest, _ = make_extension("myext", "setup = 42\n")
    with pytest.raises(ExtensionLoadError, match="has no callable 'setup'"):
        ExtensionRegistry().load(manifest)


def test_a_module_that_fails_to_import_fails_load():
    manifest = ExtensionManifest(name="ghost", version="1.0.0", abi_version=MANIFEST_ABI_V1,
                                 entry_point="no_such_module_anywhere:setup")
    reg = ExtensionRegistry()
    with pytest.raises(ExtensionLoadError, match="cannot import 'no_such_module_anywhere'") as info:
        reg.load(manifest)
    assert isinstance(info.value.__cause__, ImportError)
    assert "ghost" not in reg


def test_a_setup_that_raises_fails_load_and_its_hooks_are_removed(make_extension):
    manifest, _ = make_extension("myext", '''
def setup(hooks):
    hooks.register("init", lambda p: "half")
    raise RuntimeError("config missing")
''')
    loaded = []
    provenance = ProvenanceInventory()
    reg = ExtensionRegistry(provenance=provenance, on_load=loaded.append)
    with pytest.raises(ExtensionLoadError, match="raised RuntimeError: config missing") as info:
        reg.load(manifest)
    assert isinstance(info.value.__cause__, RuntimeError)
    assert "myext" not in reg
    assert reg.hook_runner.hook_count() == 0      # the half-registered hook is gone
    assert provenance.get("myext") is None        # no provenance for a failed load
    assert loaded == []                           # on_load never called


def test_a_failed_reload_keeps_the_loaded_version(make_extension):
    good, _ = make_extension("myext", _SETUP)
    reg = ExtensionRegistry()
    reg.load(good)
    bad, _ = make_extension("myext", 'def setup(hooks):\n    raise RuntimeError("bad")\n')
    with pytest.raises(ExtensionLoadError):
        reg.load(bad)
    assert reg.get("myext") is good
    assert reg.hook_runner.hook_count() == 1      # the loaded version's hook stays


def test_a_manifest_without_an_entry_point_loads_as_before():
    reg = ExtensionRegistry()
    reg.load(ExtensionManifest(name="plain", version="1.0.0", abi_version=MANIFEST_ABI_V1))
    assert "plain" in reg and reg.hook_runner.hook_count() == 0
