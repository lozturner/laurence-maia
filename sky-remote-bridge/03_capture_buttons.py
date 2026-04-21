"""
Phase 3: Subscribe to every notify-capable characteristic on the remote
and record what bytes come out when each button is pressed.

Usage:
    python 03_capture_buttons.py XX:XX:XX:XX:XX:XX

Workflow:
    1. Script connects, subscribes to every notify char
    2. You're prompted "press button: POWER", press it once, hit Enter
    3. Script logs the bytes that arrived between the two events
    4. Repeats for every button on a default Sky Q remote button list
    5. Saves the mapping to captures/button_map_<addr>_<stamp>.json
"""
import argparse
import asyncio
import json
import sys
from collections import deque
from datetime import datetime
from pathlib import Path

from bleak import BleakClient

# Default Sky Q voice remote button list - tweak after we know the model
SKY_Q_BUTTONS = [
    "POWER", "TV_GUIDE", "HOME", "BACK",
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "DPAD_CENTER",
    "VOL_UP", "VOL_DOWN", "MUTE",
    "CH_UP", "CH_DOWN",
    "PLAY_PAUSE", "REWIND", "FAST_FORWARD", "STOP", "RECORD",
    "RED", "GREEN", "YELLOW", "BLUE",
    "0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
    "VOICE_PRESS", "VOICE_RELEASE",
    "SEARCH", "OPTIONS", "INFO",
]

events_log: deque = deque()


def make_handler(uuid: str):
    def handler(_sender, data: bytearray) -> None:
        ts = datetime.now().isoformat(timespec="microseconds")
        events_log.append({
            "ts": ts,
            "char": uuid,
            "hex": data.hex(),
            "len": len(data),
        })
    return handler


async def main(addr: str) -> None:
    out_dir = Path(__file__).parent / "captures"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"button_map_{addr.replace(':', '')}_{stamp}.json"

    print(f"Connecting to {addr}...")
    async with BleakClient(addr, timeout=20.0) as client:
        if not client.is_connected:
            print("Connect failed.")
            sys.exit(2)
        print("connected\n")

        notify_chars = []
        for svc in client.services:
            for ch in svc.characteristics:
                if "notify" in ch.properties or "indicate" in ch.properties:
                    try:
                        await client.start_notify(ch.uuid, make_handler(ch.uuid))
                        notify_chars.append(ch.uuid)
                        print(f"  subscribed: {ch.uuid}")
                    except Exception as e:
                        print(f"  FAILED   : {ch.uuid}  {e}")

        if not notify_chars:
            print("No notify-capable characteristics. Aborting.")
            sys.exit(3)

        print(f"\nSubscribed to {len(notify_chars)} characteristics.")
        print("For each prompt, press the button on the remote ONCE then Enter.")
        print("Type 'skip' to skip a button (e.g. if it doesn't exist on your model).")
        print("Type 'quit' to stop early and save what we have.\n")

        button_map: dict[str, list[dict]] = {}

        for label in SKY_Q_BUTTONS:
            events_log.clear()
            try:
                ans = input(f"  press [{label}] then Enter (or 'skip' / 'quit'): ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                break
            if ans == "quit":
                break
            if ans == "skip":
                continue
            await asyncio.sleep(0.05)  # let any trailing notifies land
            captured = list(events_log)
            button_map[label] = captured
            if captured:
                summary = ", ".join(f"{e['char'][:8]}:{e['hex']}" for e in captured[:4])
                print(f"      -> {len(captured)} events  {summary}")
            else:
                print("      -> NO EVENTS")

        print("\nUnsubscribing...")
        for u in notify_chars:
            try:
                await client.stop_notify(u)
            except Exception:
                pass

    out_path.write_text(json.dumps({
        "address": addr,
        "captured_at": stamp,
        "buttons": button_map,
    }, indent=2))
    print(f"\nMapping written to: {out_path}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("address", help="BT MAC address (XX:XX:XX:XX:XX:XX)")
    args = p.parse_args()
    asyncio.run(main(args.address))
