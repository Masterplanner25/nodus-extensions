"""#8: every runner method reports a failure to run as SandboxError."""
import os
import subprocess

import pytest

from nodus_extensions.sandbox import OciSandboxRunner, SandboxError, SubprocessSandboxRunner

MISSING_PYTHON = os.path.join(os.getcwd(), "no-such-python.exe")


@pytest.fixture
def script(tmp_path):
    p = tmp_path / "ext.py"
    p.write_text("import json, sys; print(json.dumps({'n': json.load(sys.stdin)['n'] * 2}))")
    return str(p)


@pytest.mark.parametrize("method", ["run_code", "run_file"])
def test_a_missing_interpreter_is_a_sandbox_error(method, script):
    runner = SubprocessSandboxRunner(python_executable=MISSING_PYTHON)
    arg = "print(1)" if method == "run_code" else script
    with pytest.raises(SandboxError, match="Subprocess failed") as info:
        getattr(runner, method)(arg)
    # Through 0.1.0 run_file raised the FileNotFoundError itself.
    assert isinstance(info.value.__cause__, OSError)


@pytest.mark.parametrize("method", ["run_code", "run_file"])
def test_a_timeout_is_a_sandbox_error(method, tmp_path):
    slow = tmp_path / "slow.py"
    slow.write_text("import time; time.sleep(30)")
    runner = SubprocessSandboxRunner(timeout_seconds=1)
    arg = "import time; time.sleep(30)" if method == "run_code" else str(slow)
    with pytest.raises(SandboxError, match="timed out after 1s") as info:
        getattr(runner, method)(arg)
    assert isinstance(info.value.__cause__, subprocess.TimeoutExpired)


def test_run_file_still_runs_a_script(script):
    result = SubprocessSandboxRunner().run_file(script, input_data={"n": 21})
    assert result.ok and result.output == {"n": 42}


def test_a_missing_script_is_a_failed_result_not_an_error(tmp_path):
    # Python runs, reports the missing file, and exits non-zero.
    result = SubprocessSandboxRunner().run_file(str(tmp_path / "nope.py"))
    assert not result.ok and result.returncode != 0


def test_a_non_zero_exit_is_a_result():
    result = SubprocessSandboxRunner().run_code("raise SystemExit(3)")
    assert (result.ok, result.returncode) == (False, 3)


def test_env_overrides_still_reach_the_child(script):
    result = SubprocessSandboxRunner().run_code(
        "import os, json; print(json.dumps({'v': os.environ['NODUS_T']}))", env={"NODUS_T": "x"})
    assert result.output == {"v": "x"}


def _fake_docker(monkeypatch, raising):
    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/docker")

    def run(*args, **kwargs):
        raise raising

    monkeypatch.setattr(subprocess, "run", run)


def test_oci_an_oserror_launching_docker_is_a_sandbox_error(monkeypatch):
    _fake_docker(monkeypatch, PermissionError("permission denied: docker"))
    with pytest.raises(SandboxError) as info:
        OciSandboxRunner().run_code("print(1)")
    # Through 0.1.0 only FileNotFoundError was wrapped; PermissionError escaped.
    assert isinstance(info.value.__cause__, PermissionError)


def test_oci_a_timeout_is_a_sandbox_error(monkeypatch):
    _fake_docker(monkeypatch, subprocess.TimeoutExpired(["docker"], 30))
    with pytest.raises(SandboxError, match="timed out"):
        OciSandboxRunner().run_code("print(1)")


def test_oci_without_docker_is_still_a_sandbox_error(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: None)
    with pytest.raises(SandboxError, match="Docker not found"):
        OciSandboxRunner().run_code("print(1)")
