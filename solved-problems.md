# Solved Problems

## 2026-02-16 — Mi Smart Scale 2 BLE packet decoding

- **Problem**: Need reliable decode of Mi Smart Scale 2 BLE advertisements (stable flag, unit, impedance, kg conversion).
- **Root cause**: Xiaomi packet layout not obvious; easy to decode wrong bits/offsets.
- **Solution**:
  1. Validated packet structure against known Xiaomi BLE parser logic.
  2. Implemented explicit v2 bit decoding (`removed`, `stable`, `catty`, `pounds`, `impedance_stable`).
  3. Added v1 fallback parser and normalization to `weight_kg`.
  4. Added packet-level dedupe to avoid repeated writes from identical broadcasts.
- **Relevant files**: `mi_scale_cli.py`, `README.md`.
- **Commands used**: `uv sync`, `uv run mi_scale_cli.py listen --once --timeout 60`.
