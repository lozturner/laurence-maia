"""
Phase 2: Connect to the remote and dump every GATT service / characteristic
/ descriptor it exposes.

Prerequisites:
  - Remote is paired via Windows Settings (or we'll attempt connect-without-
    pair, which works for some BLE peripherals)
  - You know the BT MAC address from 01_scan.py

Usage:
    python 02_pair_enumerate.py XX:XX:XX:XX:XX:XX
"""
import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from bleak import BleakClient

# Standard GATT services we already know about — annotate them
KNOWN_SERVICES = {
    "00001800-0000-1000-8000-00805f9b34fb": "Generic Access",
    "00001801-0000-1000-8000-00805f9b34fb": "Generic Attribute",
    "0000180a-0000-1000-8000-00805f9b34fb": "Device Information",
    "0000180f-0000-1000-8000-00805f9b34fb": "Battery Service",
    "00001812-0000-1000-8000-00805f9b34fb": "Human Interface Device",
    "00001844-0000-1000-8000-00805f9b34fb": "Volume Control",
    "00001843-0000-1000-8000-00805f9b34fb": "Audio Input Control",
}

KNOWN_CHARS = {
    "00002a00-0000-1000-8000-00805f9b34fb": "Device Name",
    "00002a01-0000-1000-8000-00805f9b34fb": "Appearance",
    "00002a19-0000-1000-8000-00805f9b34fb": "Battery Level",
    "00002a24-0000-1000-8000-00805f9b34fb": "Model Number",
    "00002a25-0000-1000-8000-00805f9b34fb": "Serial Number",
    "00002a26-0000-1000-8000-00805f9b34fb": "Firmware Revision",
    "00002a27-0000-1000-8000-00805f9b34fb": "Hardware Revision",
    "00002a28-0000-1000-8000-00805f9b34fb": "Software Revision",
    "00002a29-0000-1000-8000-00805f9b34fb": "Manufacturer Name",
    "00002a4a-0000-1000-8000-00805f9b34fb": "HID Information",
    "00002a4b-0000-1000-8000-00805f9b34fb": "Report Map",
    "00002a4c-0000-1000-8000-00805f9b34fb": "HID Control Point",
    "00002a4d-0000-1000-8000-00805f9b34fb": "Report",
    "00002a4e-0000-1000-8000-00805f9b34fb": "Protocol Mode",
    "00002a22-0000-1000-8000-00805f9b34fb": "Boot Keyboard Input Report",
    # Google ATV Voice service (ATVV) - confirmed UUIDs from bluez#1086
    # and the Nordic ATVV reference. Sky/Ruwido remotes are highly likely
    # to either expose this verbatim or a vendor variant of it.
    "ab5e0001-5a21-4f05-bc7d-af01f617b664": "[ATVV] Service",
    "ab5e0002-5a21-4f05-bc7d-af01f617b664": "[ATVV] TX (host -> remote, write)",
    "ab5e0003-5a21-4f05-bc7d-af01f617b664": "[ATVV] RX (remote -> host, audio, notify)",
    "ab5e0004-5a21-4f05-bc7d-af01f617b664": "[ATVV] CTL (state, notify)",
}

KNOWN_SERVICES["ab5e0001-5a21-4f05-bc7d-af01f617b664"] = "[ATVV] Google/Android-TV Voice"


def annotate(uuid: str, table: dict) -> str:
    return table.get(uuid.lower(), "(unknown / custom)")


async def main(addr: str) -> None:
    print(f"Connecting to {addr}...")
    out_dir = Path(__file__).parent / "captures"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"gatt_dump_{addr.replace(':', '')}_{stamp}.json"

    dump = {
        "address": addr,
        "captured_at": stamp,
        "services": [],
    }

    async with BleakClient(addr, timeout=20.0) as client:
        print(f"  connected = {client.is_connected}")
        if not client.is_connected:
            print("Connect failed.")
            sys.exit(2)

        for svc in client.services:
            svc_label = annotate(svc.uuid, KNOWN_SERVICES)
            print(f"\n[svc] {svc.uuid}  {svc_label}")
            svc_entry = {
                "uuid": svc.uuid,
                "label": svc_label,
                "handle": svc.handle,
                "characteristics": [],
            }
            for ch in svc.characteristics:
                ch_label = annotate(ch.uuid, KNOWN_CHARS)
                props = ",".join(ch.properties)
                value_hex = None
                value_text = None
                if "read" in ch.properties:
                    try:
                        v = await client.read_gatt_char(ch.uuid)
                        value_hex = v.hex()
                        try:
                            value_text = v.decode("utf-8").strip("\x00")
                            if not value_text.isprintable():
                                value_text = None
                        except UnicodeDecodeError:
                            value_text = None
                    except Exception as e:
                        value_hex = f"<read error: {e}>"
                print(
                    f"  [chr] {ch.uuid}  {ch_label}  [{props}]  "
                    f"value={value_hex}  text={value_text!r}"
                )
                ch_entry = {
                    "uuid": ch.uuid,
                    "label": ch_label,
                    "handle": ch.handle,
                    "properties": list(ch.properties),
                    "value_hex": value_hex,
                    "value_text": value_text,
                    "descriptors": [],
                }
                for d in ch.descriptors:
                    print(f"    [dsc] {d.uuid} handle={d.handle}")
                    ch_entry["descriptors"].append({
                        "uuid": d.uuid,
                        "handle": d.handle,
                    })
                svc_entry["characteristics"].append(ch_entry)
            dump["services"].append(svc_entry)

    out_path.write_text(json.dumps(dump, indent=2))
    print(f"\nFull dump written to: {out_path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("address", help="BT MAC address (XX:XX:XX:XX:XX:XX)")
    args = p.parse_args()
    asyncio.run(main(args.address))
