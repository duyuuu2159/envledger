# Changelog

## Unreleased

- Add Markdown output for `diff` and `doctor`; `--out` remains JSON.

## 0.1.1

- Strict snapshots retain recognized version numbers, not arbitrary tool output.
- Doctor inherits the baseline privacy mode. Diff and doctor guard against input aliases.
- Replace reports atomically. Reject malformed snapshots and report filesystem errors with exit 2.
- Exclude changing free space from the fingerprint as well as from drift comparisons.
  Recapture baselines when upgrading: fingerprints and strict output have changed.

## 0.1.0 — 2026-12-18

- Initial privacy-aware capture, canonical fingerprint, diff, and doctor commands.
- Windows CI matrix and zero-dependency wheel packaging.
