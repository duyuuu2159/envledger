> **Development has moved.** [Open the maintained project](https://github.com/duyuuu2159/opensource-lab/tree/main/kits/envledger). This repository preserves the original versions and history.

# EnvLedger

**Capture “works on my machine” as a privacy-aware, diffable environment fingerprint.**

EnvLedger is a Python CLI with no runtime dependencies. It compares developer-tool versions, normalized PATH entries, configuration-file presence and disk capacity. Use snapshots to investigate reproducibility issues or check for drift in CI.

[简体中文](README.zh-CN.md)

## Quick start

Use `envledger diff old.json new.json --markdown --lang zh` for Chinese tables. The language flag also works for capture and doctor. JSON files and exit codes are unchanged.

Use Python 3.12+ in a trusted checkout and a trusted environment. These examples use PowerShell; the virtual environment does not need to be activated.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install .
$ledger = ".\.venv\Scripts\envledger.exe"
& $ledger capture --privacy strict --out baseline.json
& $ledger doctor baseline.json
& $ledger capture --privacy strict --out current.json
& $ledger diff baseline.json current.json
& $ledger diff baseline.json current.json --markdown
& $ledger doctor baseline.json --markdown --out doctor-report.json
```

- `capture` writes JSON to stdout and optionally `--out`. Add `--markdown` to format stdout as Markdown while retaining JSON on disk.
- `diff BASE CURRENT` compares two saved snapshots without running version probes. It ignores timestamps, fingerprints and fluctuating free space. Add `--markdown` for a paste-ready change table.
- `doctor BASELINE` captures the current environment and compares it with the baseline. It inherits the baseline privacy mode unless you pass `--privacy`. Switching modes can itself cause drift. Add `--markdown` for a paste-ready change table; `--json` explicitly selects the default JSON output.
- `diff` and `doctor` exit `0` for a match, `1` for drift and `2` for invalid snapshots or arguments. If you pass `--out`, use a different file from every input snapshot.
- `--markdown` changes terminal output only. A report written with `--out` remains JSON, so it can still be consumed by scripts.

When upgrading from 0.1.0, recapture baselines: strict formatting changed and free
space no longer enters the fingerprint. Report files are replaced atomically.
An explicit `--out` can replace an existing non-input file.

## Trust and privacy

**Use a trusted PATH and working directory.** `capture` and `doctor` execute the running Python interpreter, `python -m pip --version` and the Node, npm, uv and Git version commands resolved on the host. EnvLedger supplies fixed argument lists and a timeout. It does not verify or sandbox those programs, their launchers or Python imports. They run with your permissions and may execute local code, write files or use the network. EnvLedger itself has no telemetry or upload client. Use `diff` to compare existing files without invoking these programs.

| Data | Default | Strict |
| --- | --- | --- |
| PATH, tool paths, configuration paths and mounts | Absolute paths, with home-directory substitution | Stable path hashes |
| Tool output | Version banners and diagnostic text, truncated | Recognized version numbers only; generic errors |
| Environment | Variable names with sensitive-looking names masked, plus normalized PATH entries | Same |

Strict mode limits what enters a new snapshot; it is not an anonymity guarantee or a sandbox. Unrecognized versions are `null`. A report can include values from an older or less private input. Review snapshots and reports before sharing them.

## Development

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python -m compileall -q src tests
python -m pip wheel . --no-deps --wheel-dir wheelhouse
```

[MIT license](LICENSE) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)
