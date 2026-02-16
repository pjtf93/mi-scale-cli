#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bleak import BleakScanner

SERVICE_SCALE_V1 = "0000181d-0000-1000-8000-00805f9b34fb"
SERVICE_SCALE_V2 = "0000181b-0000-1000-8000-00805f9b34fb"


@dataclass(slots=True)
class Measurement:
    timestamp: str
    scale_timestamp: str | None
    address: str
    name: str | None
    service_uuid: str
    unit: str
    weight: float
    weight_kg: float
    stable: bool
    removed: bool
    impedance_ohm: int | None
    rssi: int | None
    raw_hex: str

    @property
    def dedupe_key(self) -> str:
        return f"{self.address}:{self.service_uuid}:{self.raw_hex}"


class OutputWriter:
    def __init__(self, output_dir: Path, output_format: str) -> None:
        self.output_dir = output_dir
        self.output_format = output_format
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.csv_path = self.output_dir / "weights.csv"
        self.jsonl_path = self.output_dir / "weights.jsonl"

    def write(self, measurement: Measurement) -> None:
        row = asdict(measurement)
        if self.output_format in {"csv", "both"}:
            self._append_csv(row)
        if self.output_format in {"json", "both"}:
            self._append_jsonl(row)

    def _append_csv(self, row: dict[str, Any]) -> None:
        file_exists = self.csv_path.exists()
        with self.csv_path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(row.keys()))
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)

    def _append_jsonl(self, row: dict[str, Any]) -> None:
        with self.jsonl_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def parse_scale_timestamp(payload: bytes, start: int) -> str | None:
    if len(payload) < start + 7:
        return None

    year = int.from_bytes(payload[start : start + 2], byteorder="little")
    month = payload[start + 2]
    day = payload[start + 3]
    hour = payload[start + 4]
    minute = payload[start + 5]
    second = payload[start + 6]

    if year < 2000 or year > 2099:
        return None

    try:
        return datetime(year, month, day, hour, minute, second).isoformat(sep=" ", timespec="seconds")
    except ValueError:
        return None


def convert_weight(mass_raw: float, mass_in_pounds: bool, mass_in_catty: bool) -> tuple[str, float, float]:
    if not mass_in_pounds and not mass_in_catty:
        weight = mass_raw / 200.0
        return "kg", weight, weight

    if mass_in_pounds:
        pounds = mass_raw / 100.0
        return "lb", pounds, pounds * 0.45359237

    catty = mass_raw / 100.0
    return "catty", catty, catty * 0.5


def parse_scale_v1(address: str, name: str | None, rssi: int | None, payload: bytes) -> Measurement | None:
    if len(payload) < 10:
        return None

    control_byte = payload[0]
    mass_raw = float(int.from_bytes(payload[1:3], byteorder="little"))

    mass_in_pounds = bool(control_byte & (1 << 0))
    mass_in_catty = bool(control_byte & (1 << 4))
    stable = bool(control_byte & (1 << 5))
    removed = bool(control_byte & (1 << 7))

    unit, weight, weight_kg = convert_weight(mass_raw, mass_in_pounds, mass_in_catty)

    return Measurement(
        timestamp=now_iso(),
        scale_timestamp=parse_scale_timestamp(payload, 3),
        address=address,
        name=name,
        service_uuid=SERVICE_SCALE_V1,
        unit=unit,
        weight=round(weight, 2),
        weight_kg=round(weight_kg, 2),
        stable=stable,
        removed=removed,
        impedance_ohm=None,
        rssi=rssi,
        raw_hex=payload.hex(),
    )


def parse_scale_v2(address: str, name: str | None, rssi: int | None, payload: bytes) -> Measurement | None:
    if len(payload) < 13:
        return None

    payload = payload[:13]

    control_byte_0 = payload[0]
    control_byte_1 = payload[1]
    impedance = int.from_bytes(payload[9:11], byteorder="little")
    mass_raw = float(int.from_bytes(payload[11:13], byteorder="little"))

    mass_in_pounds = bool(control_byte_0 & (1 << 0))
    mass_in_catty = bool(control_byte_1 & (1 << 6))
    stable = bool(control_byte_1 & (1 << 5))
    removed = bool(control_byte_1 & (1 << 7))
    impedance_stable = bool(control_byte_1 & (1 << 1))

    unit, weight, weight_kg = convert_weight(mass_raw, mass_in_pounds, mass_in_catty)

    return Measurement(
        timestamp=now_iso(),
        scale_timestamp=parse_scale_timestamp(payload, 2),
        address=address,
        name=name,
        service_uuid=SERVICE_SCALE_V2,
        unit=unit,
        weight=round(weight, 2),
        weight_kg=round(weight_kg, 2),
        stable=stable,
        removed=removed,
        impedance_ohm=impedance if (stable and impedance_stable and not removed) else None,
        rssi=rssi,
        raw_hex=payload.hex(),
    )


def parse_measurement(address: str, name: str | None, rssi: int | None, uuid: str, payload: bytes) -> Measurement | None:
    uuid = uuid.lower()
    if uuid == SERVICE_SCALE_V1:
        return parse_scale_v1(address, name, rssi, payload)
    if uuid == SERVICE_SCALE_V2:
        return parse_scale_v2(address, name, rssi, payload)
    return None


def format_measurement(measurement: Measurement) -> str:
    stable_label = "stable" if measurement.stable else "unstable"
    scale_time = f" scale_time={measurement.scale_timestamp}" if measurement.scale_timestamp else ""
    return (
        f"{measurement.timestamp} {measurement.address} "
        f"{measurement.weight_kg:.2f}kg ({measurement.weight:.2f} {measurement.unit}) "
        f"[{stable_label}] rssi={measurement.rssi}{scale_time}"
    )


async def listen(args: argparse.Namespace) -> None:
    writer = OutputWriter(Path(args.output_dir), args.format)
    seen: set[str] = set()
    stop_event = asyncio.Event()

    print("Scanning BLE advertisements... step on the scale now.")
    if args.timeout:
        print(f"Timeout: {args.timeout}s")

    def callback(device: Any, advertisement_data: Any) -> None:
        if args.address and device.address.lower() != args.address.lower():
            return

        service_data: dict[str, bytes] = advertisement_data.service_data or {}
        for uuid, payload in service_data.items():
            normalized_uuid = uuid.lower()
            if normalized_uuid not in {SERVICE_SCALE_V1, SERVICE_SCALE_V2}:
                continue

            measurement = parse_measurement(
                address=device.address,
                name=device.name,
                rssi=getattr(advertisement_data, "rssi", None),
                uuid=normalized_uuid,
                payload=payload,
            )
            if not measurement:
                if args.debug_raw:
                    print(f"ignored packet uuid={normalized_uuid} len={len(payload)} raw={payload.hex()}")
                continue

            if args.stable_only and not measurement.stable:
                if args.debug_raw:
                    print(f"unstable {device.address} {measurement.weight_kg:.2f}kg raw={measurement.raw_hex}")
                continue

            if measurement.dedupe_key in seen:
                continue
            seen.add(measurement.dedupe_key)

            writer.write(measurement)
            print(format_measurement(measurement))

            if args.once:
                stop_event.set()

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()

    try:
        if args.timeout and args.timeout > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=args.timeout)
            except asyncio.TimeoutError:
                pass
        else:
            await stop_event.wait()
    finally:
        await scanner.stop()

    print("Done.")
    if args.format in {"csv", "both"}:
        print(f"CSV: {(Path(args.output_dir) / 'weights.csv').resolve()}")
    if args.format in {"json", "both"}:
        print(f"JSONL: {(Path(args.output_dir) / 'weights.jsonl').resolve()}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Capture Xiaomi Mi Scale BLE measurements")
    subparsers = parser.add_subparsers(dest="command", required=True)

    listen_parser = subparsers.add_parser("listen", help="Listen for Mi Scale BLE broadcasts")
    listen_parser.add_argument("--timeout", type=int, default=0, help="Stop after N seconds (0 = no timeout)")
    listen_parser.add_argument("--once", action="store_true", help="Stop after first stored measurement")
    listen_parser.add_argument("--format", choices=["csv", "json", "both"], default="both")
    listen_parser.add_argument("--output-dir", default="data", help="Output folder")
    listen_parser.add_argument("--address", help="Only accept this BLE MAC address")
    listen_parser.add_argument("--stable-only", dest="stable_only", action="store_true", default=True)
    listen_parser.add_argument("--include-unstable", dest="stable_only", action="store_false")
    listen_parser.add_argument("--debug-raw", action="store_true", help="Print ignored/unstable packets")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "listen":
        try:
            asyncio.run(listen(args))
        except KeyboardInterrupt:
            print("Interrupted.")


if __name__ == "__main__":
    main()
