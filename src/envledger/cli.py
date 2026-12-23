from __future__ import annotations

import argparse
import json
import sys
import os
from tempfile import NamedTemporaryFile
from pathlib import Path
from typing import Any

from .core import (
    LedgerError,
    _privacy_path,
    capture,
    diff_snapshots,
    load_snapshot,
    markdown_diff_report,
    markdown_report,
)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    # A failed write never truncates an earlier report.
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        candidate = Path(temporary.name)
    try:
        candidate.write_text(data, encoding="utf-8")
        os.replace(candidate, path)
    finally:
        candidate.unlink(missing_ok=True)


def _reject_input_overwrite(output: Path | None, *inputs: Path) -> None:
    if output is None:
        return
    output_resolved = output.resolve(strict=False)
    if any(
        output_resolved == item.resolve(strict=False)
        or (output.exists() and item.exists() and output.samefile(item))
        for item in inputs
    ):
        raise LedgerError("--out must be a different path from every input snapshot")


def _emit(value: Any, as_json: bool = True, markdown_renderer=markdown_report, *, lang="en") -> None:
    if as_json:
        print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(markdown_renderer(value, lang=lang), end="")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="envledger", description="Capture and diff a privacy-aware developer environment fingerprint.")
    parser.add_argument("--version", action="version", version="EnvLedger 0.1.1")
    sub = parser.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("capture", help="run version probes and capture an environment snapshot")
    cap.add_argument("--privacy", choices=["default", "strict"], default="default")
    cap.add_argument("--out", type=Path)
    cap.add_argument("--markdown", action="store_true")
    diff = sub.add_parser("diff", help="compare two snapshots")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("current", type=Path)
    diff.add_argument("--out", type=Path)
    diff.add_argument("--markdown", action="store_true", help="format terminal output as Markdown; --out remains JSON")
    doctor = sub.add_parser("doctor", help="capture current state and fail if it drifts from baseline")
    doctor.add_argument("baseline", type=Path)
    doctor.add_argument("--privacy", choices=["default", "strict"], default=None,
                        help="override baseline privacy mode; omitted means inherit it")
    doctor.add_argument("--out", type=Path)
    doctor_output = doctor.add_mutually_exclusive_group()
    doctor_output.add_argument("--json", action="store_true", help="format terminal output as JSON (the default)")
    doctor_output.add_argument("--markdown", action="store_true", help="format terminal output as Markdown; --out remains JSON")
    for action in (cap, diff, doctor):
        action.add_argument("--lang", choices=("en", "zh", "zh-CN"), default="en",
                            help="Markdown language / 中文报告用 --markdown --lang zh；JSON 不变")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "capture":
            snapshot = capture(privacy=args.privacy)
            if args.out:
                _write_json(args.out, snapshot)
            _emit(snapshot, not args.markdown, lang=args.lang)
            return 0
        if args.command == "diff":
            _reject_input_overwrite(args.out, args.baseline, args.current)
            result = diff_snapshots(load_snapshot(args.baseline), load_snapshot(args.current))
            if args.out:
                _write_json(args.out, result)
            _emit(result, not args.markdown, markdown_diff_report, lang=args.lang)
            return 0 if result["compatible"] else 1
        if args.command == "doctor":
            baseline = load_snapshot(args.baseline)
            _reject_input_overwrite(args.out, args.baseline)
            metadata = baseline.get("privacy", {})
            baseline_mode = metadata.get("mode", "default") if isinstance(metadata, dict) else None
            privacy = args.privacy or baseline_mode
            if privacy not in ("default", "strict"):
                raise LedgerError("baseline has no supported privacy mode; pass --privacy explicitly")
            current = capture(privacy=privacy)
            result = diff_snapshots(baseline, current)
            result["baseline"] = _privacy_path(str(args.baseline), privacy)
            result["current_fingerprint"] = current["fingerprint"]
            if args.out:
                _write_json(args.out, result)
            _emit(result, not args.markdown, markdown_diff_report, lang=args.lang)
            return 0 if result["compatible"] else 1
    except (LedgerError, OSError, UnicodeError) as exc:
        print(f"envledger: error: {exc}", file=sys.stderr)
        return 2
    return 2


def main() -> None:
    raise SystemExit(run())
