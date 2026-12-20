from __future__ import annotations

import hashlib
import json
import ntpath
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

SCHEMA = 1
MAX_OUTPUT = 8192
DEFAULT_TIMEOUT = 3.0
SENSITIVE = ("TOKEN", "SECRET", "PASSWORD", "PASS", "PWD", "KEY", "CREDENTIAL", "AUTH", "COOKIE")


class LedgerError(RuntimeError):
    pass


def _redact_name(name: str) -> bool:
    upper = name.upper()
    return any(part in upper for part in SENSITIVE)


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _privacy_path(path: str, mode: str) -> str:
    expanded = os.path.abspath(os.path.expandvars(os.path.expanduser(path)))
    if mode == "strict":
        return f"<path:{_hash_text(os.path.normcase(expanded))}>"
    home = os.path.abspath(str(Path.home()))
    if os.path.normcase(expanded).startswith(os.path.normcase(home)):
        return "<home>" + expanded[len(home):]
    return expanded


_WINDOWS_PATH = re.compile(
    r"(?ix)(?<![a-z0-9])(?:[a-z]:[\\/]|\\\\[^\\/\r\n]+[\\/]|//[^/\r\n]+/)[^\r\n,;\"\'<>|]+"
)
_VERSION = re.compile(
    r"(?:(?:git\s+version|python|pip|node|npm|uv)\s+)?v?"
    r"([0-9]+(?:\.[0-9]+){1,3}(?:\.windows\.[0-9]+|(?:a|b|rc)[0-9]+"
    r"|-(?:alpha|beta|rc)(?:\.[0-9]+)?)?\+?)(?=\s|$)",
    re.IGNORECASE | re.ASCII,
)


def _sanitize_text(text: str | None, mode: str, *, error: bool = False) -> str | None:
    if text is None:
        return None
    if mode == "strict":
        if error:
            if text == "not found" or re.fullmatch(r"timeout after [0-9]+(?:\.[0-9]+)?s", text):
                return text
            return "command failed"
        match = _VERSION.match(text)
        return match.group(1) if match else None
    # Version banners (pip is a common example) may embed an absolute install
    # path. Redact those paths before they enter a snapshot or fingerprint.
    return _WINDOWS_PATH.sub(lambda match: _privacy_path(match.group(0), mode), text)


@dataclass(frozen=True)
class CommandResult:
    name: str
    command: tuple[str, ...]
    available: bool
    exit_code: int | None
    version: str | None
    error: str | None


def run_command(name: str, command: list[str], *, timeout: float = DEFAULT_TIMEOUT,
                runner: Callable[..., subprocess.CompletedProcess[str]] | None = None) -> CommandResult:
    runner = runner or subprocess.run
    try:
        completed = runner(command, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, check=False)
    except FileNotFoundError:
        return CommandResult(name, tuple(command), False, None, None, "not found")
    except subprocess.TimeoutExpired:
        return CommandResult(name, tuple(command), False, None, None, f"timeout after {timeout:g}s")
    except OSError as exc:
        return CommandResult(name, tuple(command), False, None, None, str(exc))
    output = "\n".join((completed.stdout or "").splitlines()[:20]).strip()
    if completed.returncode != 0:
        return CommandResult(name, tuple(command), True, completed.returncode, None,
                             (completed.stderr or output or f"exit {completed.returncode}")[:MAX_OUTPUT])
    version = next((line.strip() for line in output.splitlines() if line.strip()), "")[:MAX_OUTPUT]
    return CommandResult(name, tuple(command), True, completed.returncode, version, None)


def _tool_specs() -> list[tuple[str, list[str]]]:
    def executable(name: str) -> str:
        # Resolve PATHEXT entries (notably npm.cmd on Windows) without a shell.
        return shutil.which(name) or name
    specs = [
        ("python", [sys.executable, "--version"]),
        ("pip", [sys.executable, "-m", "pip", "--version"]),
        ("node", [executable("node"), "--version"]),
        ("npm", [executable("npm"), "--version"]),
        ("uv", [executable("uv"), "--version"]),
        ("git", [executable("git"), "--version"]),
    ]
    return specs


def _disk_snapshot(mode: str) -> list[dict[str, Any]]:
    roots = [Path.home().anchor or os.getcwd()]
    if os.name == "nt" and Path("D:\\").exists():
        roots.append("D:\\")
    result = []
    for root in dict.fromkeys(roots):
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        result.append({"mount": _privacy_path(str(root), mode), "free_bytes": usage.free,
                       "total_bytes": usage.total})
    return sorted(result, key=lambda item: item["mount"])


def capture(*, privacy: str = "default", runner: Callable[..., subprocess.CompletedProcess[str]] | None = None) -> dict[str, Any]:
    if privacy not in {"default", "strict"}:
        raise LedgerError("privacy must be default or strict")
    env_names = sorted(os.environ.keys(), key=str.casefold)
    path_entries = []
    seen: set[str] = set()
    for raw in os.environ.get("PATH", "").split(os.pathsep):
        if not raw:
            continue
        normalized = os.path.normcase(os.path.abspath(os.path.expandvars(raw)))
        if normalized in seen:
            continue
        seen.add(normalized)
        path_entries.append(_privacy_path(raw, privacy))
    tools = []
    for name, command in _tool_specs():
        item = run_command(name, command, runner=runner)
        safe_command = [
            _privacy_path(arg, privacy)
            if os.path.isabs(arg) or (privacy == "strict" and (ntpath.isabs(arg) or "/" in arg or "\\" in arg)) else arg
            for arg in item.command
        ]
        tools.append({"name": item.name, "command": safe_command, "available": item.available,
                      "exit_code": item.exit_code, "version": _sanitize_text(item.version, privacy),
                      "error": _sanitize_text(item.error, privacy, error=True)})
    config_sources = []
    for name, raw in (("npmrc", "~/.npmrc"), ("pip", "~/.config/pip"), ("uv", "~/.config/uv"), ("git", "~/.gitconfig")):
        path = Path(os.path.expanduser(raw))
        config_sources.append({"name": name, "path": _privacy_path(str(path), privacy), "exists": path.exists()})
    data: dict[str, Any] = {
        "schema": SCHEMA,
        "privacy": {"mode": privacy, "environment_values": "not collected", "redacted_name_count": sum(_redact_name(n) for n in env_names)},
        "host": {"platform": platform.platform(), "system": platform.system(), "release": platform.release(),
                 "machine": platform.machine(), "python": platform.python_version()},
        "tools": sorted(tools, key=lambda item: item["name"]),
        "path": {"entries": path_entries, "entry_count": len(path_entries), "environment_names": ["<redacted>" if _redact_name(n) else n for n in env_names]},
        "config_sources": config_sources,
        "disk": _disk_snapshot(privacy),
    }
    canonical = canonical_json(_strip_volatile(data))
    data["fingerprint"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    data["generated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return data


def canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_snapshot(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise LedgerError(f"cannot read snapshot {path}: {exc}") from exc
    if not isinstance(value, dict) or type(value.get("schema")) is not int or value["schema"] != SCHEMA:
        raise LedgerError("unsupported or invalid snapshot schema")
    return value


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key in sorted(value):
            result.update(_flatten(value[key], f"{prefix}.{key}" if prefix else key))
        return result
    if isinstance(value, list):
        return {prefix: value}
    return {prefix: value}


def _strip_volatile(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _strip_volatile(v) for k, v in value.items()
                if k not in {"fingerprint", "generated_utc", "free_bytes"}}
    if isinstance(value, list):
        return [_strip_volatile(v) for v in value]
    return value


def diff_snapshots(base: Mapping[str, Any], current: Mapping[str, Any]) -> dict[str, Any]:
    left, right = _flatten(_strip_volatile(base)), _flatten(_strip_volatile(current))
    changes = []
    for key in sorted(set(left) | set(right)):
        if key not in left:
            changes.append({"path": key, "kind": "added", "current": right[key]})
        elif key not in right:
            changes.append({"path": key, "kind": "removed", "baseline": left[key]})
        elif left[key] != right[key]:
            changes.append({"path": key, "kind": "changed", "baseline": left[key], "current": right[key]})
    return {"schema": SCHEMA, "compatible": not changes, "change_count": len(changes), "changes": changes}


def markdown_report(snapshot: Mapping[str, Any]) -> str:
    tools = snapshot.get("tools", [])
    lines = ["# EnvLedger snapshot", "", f"- Fingerprint: `{snapshot.get('fingerprint', '')}`",
             f"- Privacy: `{snapshot.get('privacy', {}).get('mode', 'unknown')}`", "", "## Tools", "", "| Tool | Available | Version | Error |", "|---|---:|---|---|"]
    for item in tools:
        lines.append(f"| {item.get('name')} | {item.get('available')} | {item.get('version') or ''} | {item.get('error') or ''} |")
    lines += ["", "## PATH", "", *[f"- `{entry}`" for entry in snapshot.get("path", {}).get("entries", [])]]
    return "\n".join(lines) + "\n"


def _markdown_code(value: Any) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
    longest = max((len(run) for run in re.findall(r"`+", rendered)), default=0)
    fence = "`" * (longest + 1)
    return f"{fence}{rendered}{fence}"


def markdown_diff_report(result: Mapping[str, Any]) -> str:
    changes = result.get("changes", [])
    lines = [
        "# EnvLedger drift report",
        "",
        f"- Compatible: {'yes' if result.get('compatible') else 'no'}",
        f"- Changes: {result.get('change_count', len(changes))}",
    ]
    if "baseline" in result:
        lines.append(
            f"- Baseline: {_markdown_code(result['baseline'])}"
        )
    if "current_fingerprint" in result:
        lines.append(
            f"- Current fingerprint: {_markdown_code(result['current_fingerprint'])}"
        )
    if not changes:
        lines += ["", "No snapshot differences found."]
    else:
        lines += ["", "## Changes"]
        for change in changes:
            kind = str(change.get("kind", "unknown")).capitalize()
            path = _markdown_code(change.get("path", ""))
            lines += ["", f"### {kind}: {path}"]
            if "baseline" in change:
                lines.append(f"- Baseline: {_markdown_code(change['baseline'])}")
            if "current" in change:
                lines.append(f"- Current: {_markdown_code(change['current'])}")
    return "\n".join(lines) + "\n"
