"""#7: unload() removes every hook an extension's entry point installed, and an
extension cannot unregister another extension's hooks."""
import asyncio
import importlib
import itertools
import logging
import sys

import pytest

from nodus_extensions import ExtensionHooks, ExtensionManifest, HookRunner, MANIFEST_ABI_V1
from nodus_extensions.registry import ExtensionRegistry

_counter = itertools.count()


@pytest.fixture
def make_extension(tmp_path, monkeypatch):
    """Write an entry-point module with *body* (defining setup) and return
    a manifest for it. Each gets a unique module name."""
    monkeypatch.syspath_prepend(str(tmp_path))

    def make(name, body):
        module = f"ext7_entry_{next(_counter)}"
        (tmp_path / f"{module}.py").write_text(body)
        importlib.invalidate_caches()   # the finder caches the directory listing
        return ExtensionManifest(name=name, version="1.0.0", abi_version=MANIFEST_ABI_V1,
                                 entry_point=f"{module}:setup")
    yield make
    for mod in [m for m in sys.modules if m.startswith("ext7_entry_")]:
        del sys.modules[mod]


def _run(runner, phase="init"):
    return asyncio.run(runner.run(phase, {}))


def test_hooks_registered_under_another_id_are_removed_on_unload(make_extension):
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(make_extension("myext", '''
def setup(hooks):
    hooks.register("init", lambda p: "hello from myext", extension_id="myext-hooks")
'''))
    assert _run(runner) == ["hello from myext"]
    assert reg.unload("myext") is True
    # Through 0.1.0: hook_count() was still 1 and the hook kept running.
    assert runner.hook_count() == 0
    assert _run(runner) == []


def test_hooks_registered_without_an_id_are_attributed_to_the_extension(make_extension):
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(make_extension("myext", '''
def setup(hooks):
    hooks.register("init", lambda p: "a")
    hooks.register("shutdown", lambda p: "b", priority=5)
'''))
    assert runner.hook_count() == 2
    reg.unload("myext")
    assert runner.hook_count() == 0


def test_hooks_registered_after_setup_through_the_kept_view_are_removed_too(make_extension):
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(make_extension("myext", '''
KEPT = []
def setup(hooks):
    KEPT.append(hooks)
'''))
    kept = sys.modules[[m for m in sys.modules if m.startswith("ext7_entry_")][-1]].KEPT[0]
    kept.register("init", lambda p: "late", extension_id="anything")
    assert runner.hook_count() == 1
    reg.unload("myext")
    assert runner.hook_count() == 0


def test_the_entry_point_gets_a_view_bound_to_the_manifest_name(make_extension):
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(make_extension("acme/notifier", '''
SEEN = []
def setup(hooks):
    SEEN.append(hooks)
'''))
    view = sys.modules[[m for m in sys.modules if m.startswith("ext7_entry_")][-1]].SEEN[0]
    assert isinstance(view, ExtensionHooks)
    assert view.extension_id == "acme/notifier"


def test_unloading_one_extension_leaves_another_alone(make_extension):
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(make_extension("one", 'def setup(h):\n    h.register("init", lambda p: "one", extension_id="x")\n'))
    reg.load(make_extension("two", 'def setup(h):\n    h.register("init", lambda p: "two", extension_id="x")\n'))
    reg.unload("one")
    assert _run(runner) == ["two"]


def test_an_extension_cannot_unregister_another_extensions_hooks(make_extension):
    runner = HookRunner()
    reg = ExtensionRegistry(hook_runner=runner)
    reg.load(make_extension("victim", 'def setup(h):\n    h.register("init", lambda p: "victim")\n'))
    reg.load(make_extension("rogue", '''
REMOVED = []
def setup(hooks):
    REMOVED.append(hooks.unregister("victim"))
'''))
    removed = sys.modules[[m for m in sys.modules if m.startswith("ext7_entry_")][-1]].REMOVED[0]
    # Through 0.1.0 the shared runner's unregister("victim") removed it.
    assert removed == 0
    assert _run(runner) == ["victim"]


def test_the_view_still_reads_and_runs_the_shared_runner():
    runner = HookRunner()
    runner.register("init", lambda p: "host", extension_id="host")
    view = ExtensionHooks(runner, "ext")
    view.register("init", lambda p: "ext")
    assert view.hook_count() == 2
    assert sorted(view.registered_phases()) == ["init"]
    assert sorted(asyncio.run(view.run("init", {}))) == ["ext", "host"]
    assert view.unregister() == 1
    assert runner.hook_count() == 1


def test_a_failing_unregister_is_logged_not_swallowed(make_extension, caplog):
    class Failing(HookRunner):
        def unregister(self, extension_id):
            raise RuntimeError("store unavailable")

    reg = ExtensionRegistry(hook_runner=Failing())
    reg.load(make_extension("myext", "def setup(h):\n    pass\n"))
    with caplog.at_level(logging.WARNING):
        assert reg.unload("myext") is True
    assert "removing myext's hooks failed: store unavailable" in caplog.text
