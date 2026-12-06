"""Exercise OciSandboxRunner (SandboxTier.CONTAINER) against a real Docker.

Run by the `container` CI job. The test suite only checks that make_runner()
returns an OciSandboxRunner; this starts containers and checks what the README
and SECURITY.md promise of the tier: code runs with stdin/stdout JSON, and it
has no network, no capabilities, and cannot gain privileges.
"""
import json
import sys

from nodus_extensions import OciSandboxRunner, SandboxTier, make_runner

IMAGE = "python:3.11-slim"


def run(code, **kw):
    runner = make_runner(SandboxTier.CONTAINER, image=IMAGE, timeout_seconds=120)
    assert isinstance(runner, OciSandboxRunner), type(runner)
    result = runner.run_code(code, **kw)
    print(f"--- returncode={result.returncode} stdout={result.stdout.strip()!r} stderr={result.stderr.strip()[-300:]!r}")
    return result


failures = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failures.append(name)


# 1. The README's round trip: input_data on stdin, JSON on stdout.
r = run("import json, sys; d = json.load(sys.stdin); print(json.dumps({'greeting': 'hi ' + d['name']}))",
        input_data={"name": "Alice"})
check("round trip", r.ok and r.output == {"greeting": "hi Alice"})

# 2. --network none: no outbound connection is possible.
r = run(
    "import json, socket\n"
    "try:\n"
    "    socket.create_connection(('1.1.1.1', 53), timeout=3)\n"
    "    print(json.dumps({'network': 'reachable'}))\n"
    "except OSError as e:\n"
    "    print(json.dumps({'network': 'blocked', 'error': type(e).__name__}))\n"
)
check("network blocked", r.ok and r.output.get("network") == "blocked")

# 3. --cap-drop ALL and --security-opt no-new-privileges, as the kernel reports them.
r = run(
    "import json\n"
    "status = dict(l.split(':', 1) for l in open('/proc/self/status') if ':' in l)\n"
    "print(json.dumps({k: status[k].strip() for k in ('CapEff', 'CapPrm', 'NoNewPrivs')}))\n"
)
caps = r.output if r.ok and isinstance(r.output, dict) else {}
check("no effective capabilities", int(caps.get("CapEff", "1"), 16) == 0)
check("no permitted capabilities", int(caps.get("CapPrm", "1"), 16) == 0)
check("no new privileges", caps.get("NoNewPrivs") == "1")

# 4. A failing extension reports a non-zero exit, not success.
r = run("raise SystemExit(3)")
check("failure is reported", (not r.ok) and r.returncode == 3)

print(json.dumps({"failures": failures}))
sys.exit(1 if failures else 0)
