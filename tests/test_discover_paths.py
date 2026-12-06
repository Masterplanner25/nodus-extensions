"""#5: discover() takes one directory as well as a list of them."""
import json
import pathlib

import pytest

from nodus_extensions.manifest import MANIFEST_ABI_V1
from nodus_extensions.registry import ExtensionRegistry


def _extension(parent, name):
    d = parent / name
    d.mkdir(parents=True)
    (d / "extension.json").write_text(json.dumps(
        {"name": name, "version": "1.0.0", "abi_version": MANIFEST_ABI_V1}))


@pytest.fixture
def root(tmp_path):
    _extension(tmp_path / "exts", "myext")
    return tmp_path / "exts"


def _names(manifests):
    return sorted(m.name for m in manifests)


def test_a_single_string_is_one_directory(root):
    # Through 0.1.0: [] (it iterated the string's characters).
    assert _names(ExtensionRegistry().discover(str(root))) == ["myext"]


def test_a_single_path_object_is_one_directory(root):
    # Through 0.1.0: TypeError, since a Path isn't iterable.
    assert _names(ExtensionRegistry().discover(root)) == ["myext"]


def test_a_list_still_works_and_may_mix_str_and_path(root, tmp_path):
    _extension(tmp_path / "more", "other")
    reg = ExtensionRegistry()
    assert _names(reg.discover([str(root), tmp_path / "more"])) == ["myext", "other"]
    assert _names(reg.discover(p for p in (root,))) == ["myext"]       # any iterable


def test_a_relative_path_is_not_split_into_characters(tmp_path, monkeypatch):
    # "./exts" split into characters includes ".", which IS a directory: the
    # old code scanned the current directory instead of ./exts.
    _extension(tmp_path / "exts", "wanted")
    _extension(tmp_path, "decoy")
    monkeypatch.chdir(tmp_path)
    assert _names(ExtensionRegistry().discover("./exts")) == ["wanted"]


def test_a_missing_directory_finds_nothing():
    assert ExtensionRegistry().discover("no/such/dir/anywhere") == []
