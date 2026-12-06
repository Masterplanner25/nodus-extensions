# Security Policy

## Supported versions

Fixes go into a new release of the latest minor version. They are not backported.

| Version | Supported |
|---|---|
| 0.2.x | Yes |
| 0.1.x | No: an unloaded extension's hooks can keep running, and one extension can unregister another's (#7). Upgrade to 0.2.x |

## Sandbox tier warning

`SubprocessSandboxRunner` (`SandboxTier.INSECURE_DEV`) runs extension code as
a child process with the **same OS user permissions as the host**. Do not use
this tier for untrusted third-party extensions. Use `OciSandboxRunner`
(`SandboxTier.CONTAINER`) for production isolation.

`OciSandboxRunner` runs code with `docker run --cap-drop ALL --security-opt
no-new-privileges --network none`. CI's `container` job starts real containers on
every change and checks three things: no outbound network, no effective or
permitted capabilities, and `NoNewPrivs` set. The container shares the host
kernel, so it is not a VM boundary (`SandboxTier.STRONG`, which `make_runner`
does not provide).

## Reporting a vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Report privately to: **shawnknight@the-master-plan.com**

Include a description, steps to reproduce, and potential impact.
You will receive a response within 72 hours.
