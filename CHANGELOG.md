# CHANGELOG

## Session session-2026-02-16-0046
- Date: 2026-02-16 00:46 CET
- Added `mi_scale_cli.py` BLE listener for Xiaomi Mi Scale v1/v2 service data.
- Added parsing for weight, unit conversion, stable/removed flags, impedance (v2), packet timestamp.
- Added dedupe + output writers (`data/weights.csv`, `data/weights.jsonl`).
- Added CLI options: `listen`, `--timeout`, `--once`, `--format`, `--stable-only`, `--include-unstable`, `--address`, `--debug-raw`.
- Added project setup/docs: `pyproject.toml`, `README.md`, `.gitignore`.
