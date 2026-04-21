"""
Phase 1: Scan for the Sky remote.

Run this with the remote in pairing mode (typically hold 1+3 for ~3 seconds
on Sky Q remotes — we'll confirm the exact combo once we know which model).

Records every BLE advertisement we see, then prints anything with "sky",
"ec20", "urc11", "remote" in the name or that broadcasts a HID service.

Usage:
    python 01_scan.py            # 30 second scan
    python 01_scan.py --time 60  # custom duration
"""
import argparse
import asyncio
import sys
from datetime import datetime

from bleak import BleakScanner
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

HID_SERVICE = "00001812-0000-1000-8000-00805f9b34fb"
DEVICE_INFO = "0000180a-0000-1000-8000-00805f9b34fb"
BATTERY     = "0000180f-0000-1000-8000-00805f9b34fb"

INTEREST_NAMES = ("sky", "ec20", "ec21", "urc11", "remote", "voice")

seen: dict[str, dict] = {}


def callback(device: BLEDevice, adv: AdvertisementData) -> None:
    addr = device.address
    name = (device.name or adv.local_name or "").strip()
    services = [s.lower() for s in (adv.service_uuids or [])]
    is_hid = HID_SERVICE in services

    score = 0
    name_l = name.lower()
    for token in INTEREST_NAMES:
        if token in name_l:
            score += 5
    if is_hid:
        score += 3

    record = seen.setdefault(addr, {
        "addr": addr,
        "name": name or "(no name)",
        "rssi": adv.rssi,
        "services": set(),
        "manuf": dict(adv.manufacturer_data or {}),
        "score": 0,
        "first_seen": datetime.now().isoformat(timespec="seconds"),
    })
    if name and record["name"] == "(no name)":
        record["name"] = name
    record["services"].update(services)
    record["rssi"] = adv.rssi
    record["score"] = max(record["score"], score)

    if score >= 3:
        print(f"  [HOT] {addr}  rssi={adv.rssi:>4}  name={name!r}  hid={is_hid}")


async def main(scan_seconds: float) -> None:
    print(f"Scanning for {scan_seconds}s. Put the remote in pairing mode now.")
    print(f"  - Sky Q voice remote: hold buttons 1 + 3 for ~3 seconds")
    print(f"  - Other models: TBD once identified\n")

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    try:
        await asyncio.sleep(scan_seconds)
    finally:
        await scanner.stop()

    print("\n--- All advertisements seen ---")
    rows = sorted(seen.values(), key=lambda r: (-r["score"], r["rssi"]), reverse=False)
    rows.sort(key=lambda r: (-r["score"], -r["rssi"]))
    for r in rows:
        manuf_keys = ",".join(f"0x{k:04x}" for k in r["manuf"].keys()) or "-"
        svcs = "HID " if HID_SERVICE in r["services"] else ""
        svcs += "DIS " if DEVICE_INFO in r["services"] else ""
        svcs += "BAT " if BATTERY in r["services"] else ""
        print(
            f"  score={r['score']:>2}  rssi={r['rssi']:>4}  "
            f"manuf={manuf_keys:<10}  svcs={svcs:<12}  "
            f"{r['addr']}  {r['name']!r}"
        )

    if not seen:
        print("\nNothing seen. Either the remote isn't in pairing mode, you have")
        print("no BT radio active, or the remote is too far away.")
        sys.exit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--time", type=float, default=30.0, help="scan duration (s)")
    args = p.parse_args()
    asyncio.run(main(args.time))
