# Mi Scale CLI (macOS)

Capture weight broadcasts from **Xiaomi Mi Smart Scale 2** over BLE.

## What it stores

- timestamp (local receive time)
- scale timestamp (from packet, when valid)
- weight in original unit (`kg`/`lb`/`catty`)
- normalized `weight_kg`
- stable/removed flags
- impedance (when available/stable)
- RSSI
- raw packet hex

Outputs:

- `data/weights.csv`
- `data/weights.jsonl`

## 1) Setup (uv)

```bash
uv sync
```

## 2) Run

```bash
uv run mi_scale_cli.py listen --once --timeout 60
```

Or keep listening:

```bash
uv run mi_scale_cli.py listen
```

## Useful options

```bash
uv run mi_scale_cli.py listen --format csv
uv run mi_scale_cli.py listen --format json
uv run mi_scale_cli.py listen --include-unstable
uv run mi_scale_cli.py listen --address AA:BB:CC:DD:EE:FF
uv run mi_scale_cli.py listen --debug-raw
```

## macOS permission

First run should ask for Bluetooth access.
If not:

- System Settings → Privacy & Security → Bluetooth
- allow your terminal app (Terminal/iTerm)

## Notes

- No pairing required for basic weight capture.
- Body composition metrics in Xiaomi app are app-derived; this CLI captures broadcasted values (weight + impedance when present).
