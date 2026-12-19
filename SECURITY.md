# EnvLedger security

Please report privacy leaks, unexpected command execution and reliability issues privately to the maintainer. Include the EnvLedger version, OS, Python version and a minimal reproduction using synthetic data. Do not attach real snapshots or tool diagnostics to public issues.

## Trust boundary

Use `capture` and `doctor` only with a trusted current directory, interpreter, Python module search path and PATH. EnvLedger runs local version probes with the current user's permissions. They are neither authenticated nor sandboxed and may perform I/O or network requests. The timeout and saved text limits do not constrain the memory or privileges of those processes. `diff` reads existing snapshots without running version probes.

Strict mode hashes structured paths, accepts only recognized version tokens and uses generic diagnostics. It does not hide every identifying detail, protect against malicious tools or sanitize data already stored in an input snapshot. Review both snapshots and comparison reports before sharing them.
