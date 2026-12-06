"""ExtensionRegistry — discover, validate, and register extensions."""
from __future__ import annotations

import importlib
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, Union

from .hooks import ExtensionHooks, HookRunner
from .manifest import ExtensionManifest, ManifestValidationError
from .provenance import ExtensionProvenance, ProvenanceInventory, derive_trust_class

logger = logging.getLogger(__name__)

_MANIFEST_FILENAMES = ("extension.json", "manifest.json", "nodus_extension.json")

LoadHook = Callable[[ExtensionManifest], None]


class ExtensionLoadError(Exception):
    """An extension's ``entry_point`` could not be run: its module failed to
    import, it names a function the module doesn't have, or the function
    raised. ``load()`` leaves the extension unregistered. The cause is
    ``__cause__``."""


class ExtensionRegistry:
    """Discover, validate, and register Nodus extensions.

    Extensions are loaded from directories on disk.  Each extension directory
    must contain a manifest file (``extension.json``, ``manifest.json``, or
    ``nodus_extension.json``).

    Usage::

        registry = ExtensionRegistry()
        manifests = registry.discover(["/opt/nodus/extensions", "~/.nodus/plugins"])
        for manifest in manifests:
            registry.load(manifest)

        # Run the hooks the extensions registered
        await registry.hook_runner.run("before_agent_start", params)
    """

    def __init__(
        self,
        *,
        hook_runner=None,     # Optional HookRunner (duck-typed)
        provenance: Optional[ProvenanceInventory] = None,
        on_load: Optional[LoadHook] = None,
    ) -> None:
        self._manifests: dict[str, ExtensionManifest] = {}
        # Without one, the registry makes its own, so an entry point always
        # runs. Through 0.1.0 a registry built without a hook_runner imported
        # entry points but never called them (#6).
        self._hooks = hook_runner if hook_runner is not None else HookRunner()
        self._provenance = provenance or ProvenanceInventory()
        self._on_load = on_load
        self._lock = threading.Lock()

    @property
    def hook_runner(self):
        """The runner extensions' hooks are registered with: the one passed
        to the constructor, or the registry's own."""
        return self._hooks

    def discover(
        self, paths: Union[str, "os.PathLike[str]", Iterable[Union[str, "os.PathLike[str]"]]]
    ) -> list[ExtensionManifest]:
        """Scan *paths* for extension manifests and return validated manifests.

        *paths* is one directory (a ``str`` or ``pathlib.Path``) or a list of
        them. Each subdirectory holding a manifest is one extension. Skips
        invalid manifests with a warning rather than raising; a path that
        isn't a directory is skipped, with a debug log.

        Through 0.1.0 a single string was iterated character by character, so
        ``discover("extensions")`` silently returned ``[]`` (#5).
        """
        if isinstance(paths, (str, os.PathLike)):
            paths = [paths]
        found: list[ExtensionManifest] = []
        for base in paths:
            expanded = os.path.expanduser(base)
            if not os.path.isdir(expanded):
                logger.debug("[ExtensionRegistry] not a directory, skipped: %s", expanded)
                continue
            for entry in os.scandir(expanded):
                if not entry.is_dir():
                    continue
                manifest = self._load_manifest_from_dir(entry.path)
                if manifest is not None:
                    found.append(manifest)
        return found

    def _load_manifest_from_dir(self, dirpath: str) -> Optional[ExtensionManifest]:
        for filename in _MANIFEST_FILENAMES:
            candidate = os.path.join(dirpath, filename)
            if os.path.isfile(candidate):
                try:
                    with open(candidate) as f:
                        data = json.load(f)
                    manifest = ExtensionManifest.from_dict(data)
                    manifest.validate()
                    return manifest
                except (json.JSONDecodeError, ManifestValidationError, Exception) as exc:
                    logger.warning("[ExtensionRegistry] skipping %s: %s", candidate, exc)
        return None

    def load(
        self,
        manifest: ExtensionManifest,
        *,
        source: str = "unknown",
        loaded_by: Optional[str] = None,
    ) -> None:
        """Validate and register an extension manifest.

        If the manifest has an ``entry_point`` (``"module:function"``, default
        function ``setup``), the function is called with an
        :class:`ExtensionHooks` view of the hook runner, which attributes every
        hook it registers to this extension, so :meth:`unload` removes them all.
        It runs before the extension is registered: if it can't run, the
        extension is not loaded.

        Raises:
            ManifestValidationError: If the manifest is invalid.
            ExtensionLoadError: If the entry point's module fails to import,
                lacks the named function, or the function raises. Nothing is
                registered, and hooks it registered before failing are removed.
        """
        manifest.validate()

        # The entry point first: a manifest that names one needs it to have
        # run, so an extension whose setup failed is not reported as loaded.
        # Through 0.1.0 each of these failures was logged or ignored and the
        # extension listed as loaded anyway (#6).
        if manifest.entry_point:
            self._run_entry_point(manifest)

        with self._lock:
            self._manifests[manifest.name] = manifest

        # Record provenance
        prov = ExtensionProvenance(
            extension_name=manifest.name,
            source=source,
            owner_class=manifest.owner_class,
            trust_class=derive_trust_class(manifest),
            loaded_by=loaded_by,
        )
        self._provenance.record(prov)

        if self._on_load is not None:
            try:
                self._on_load(manifest)
            except Exception as exc:
                logger.warning("[ExtensionRegistry] on_load callback failed: %s", exc)

        logger.info("[ExtensionRegistry] loaded %s v%s", manifest.name, manifest.version)

    def _run_entry_point(self, manifest: ExtensionManifest) -> None:
        """Import ``module:function`` and call it with the extension's view of
        the hook runner. Raises :class:`ExtensionLoadError` if it can't."""
        ep = manifest.entry_point or ""
        if ":" in ep:
            module_path, fn_name = ep.rsplit(":", 1)
        else:
            module_path, fn_name = ep, "setup"
        try:
            mod = importlib.import_module(module_path)
        except Exception as exc:
            raise ExtensionLoadError(
                f"{manifest.name}: entry_point {ep!r}: cannot import {module_path!r}: {exc}"
            ) from exc
        fn = getattr(mod, fn_name, None)
        if not callable(fn):
            raise ExtensionLoadError(
                f"{manifest.name}: entry_point {ep!r}: module {module_path!r} has no "
                f"callable {fn_name!r}"
            )
        with self._lock:
            reloading = manifest.name in self._manifests
        try:
            # A view bound to this extension, not the shared runner: the
            # registry, not the extension, decides what unload() removes (#7).
            fn(ExtensionHooks(self._hooks, manifest.name))
        except Exception as exc:
            # Undo what setup() registered before it failed. A reload's hooks
            # can't be told from the loaded version's, which keep running.
            if reloading:
                logger.warning(
                    "[ExtensionRegistry] reload of %s failed; hooks it registered "
                    "before failing are kept with the loaded version's", manifest.name,
                )
            else:
                self._hooks.unregister(manifest.name)
            raise ExtensionLoadError(
                f"{manifest.name}: entry_point {ep!r} raised {type(exc).__name__}: {exc}"
            ) from exc

    def get(self, name: str) -> Optional[ExtensionManifest]:
        with self._lock:
            return self._manifests.get(name)

    def list_all(self, *, owner_class: Optional[str] = None) -> list[ExtensionManifest]:
        with self._lock:
            manifests = list(self._manifests.values())
        if owner_class is not None:
            manifests = [m for m in manifests if m.owner_class == owner_class]
        return manifests

    def unload(self, name: str) -> bool:
        """Unload an extension. Returns True if it was registered."""
        with self._lock:
            removed = self._manifests.pop(name, None)
        if removed is not None:
            try:
                self._hooks.unregister(name)
            except Exception as exc:
                logger.warning("[ExtensionRegistry] removing %s's hooks failed: %s", name, exc)
        return removed is not None

    def provenance(self, name: str) -> Optional[ExtensionProvenance]:
        return self._provenance.get(name)

    def __len__(self) -> int:
        with self._lock:
            return len(self._manifests)

    def __contains__(self, name: str) -> bool:
        with self._lock:
            return name in self._manifests
