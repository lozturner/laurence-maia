"""
BleSource — wraps the bleak BLE client as a RemoteEvent source.

Until 03_capture_buttons.py has been run against a real remote and the
button → bytes signature table is saved to captures/active_button_map.json,
this source can still run — it will just log unknown notifies instead of
emitting BUTTON_* events.
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import AsyncIterator

from bleak import BleakClient, BleakScanner

from core.events import RemoteEvent, EventKind
from core.source import Source

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUTTON_MAP_PATH = PROJECT_ROOT / "captures" / "active_button_map.json"

ATVV_RX = "ab5e0003-5a21-4f05-bc7d-af01f617b664"


class BleSource(Source):
    name = "ble"

    def __init__(self, address: str, auto_restart: bool = True) -> None:
        super().__init__()
        self.address = address
        self.name = f"ble:{address}"
        self.auto_restart = auto_restart
        self.button_table: dict[tuple[str, str], str] = {}
        self._queue: asyncio.Queue[RemoteEvent] = asyncio.Queue()
        self._load_button_table()

    def _load_button_table(self) -> None:
        if not BUTTON_MAP_PATH.exists():
            self.log.warning("no button map at %s - unknown notifies will be logged only", BUTTON_MAP_PATH)
            return
        data = json.loads(BUTTON_MAP_PATH.read_text())
        for label, events in data.get("buttons", {}).items():
            for ev in events:
                self.button_table[(ev["char"].lower(), ev["hex"])] = label
        self.log.info("loaded %d BLE button signatures", len(self.button_table))

    def _make_notify_cb(self, char_uuid: str):
        def cb(_sender, data: bytearray) -> None:
            hex_ = bytes(data).hex()
            uuid_l = char_uuid.lower()
            # Voice audio: ATVV RX always goes through as voice frames.
            if uuid_l == ATVV_RX:
                self._queue.put_nowait(RemoteEvent(
                    kind=EventKind.VOICE_FRAME,
                    source=self.name,
                    payload=bytes(data),
                    meta={"char": uuid_l},
                ))
                return
            # Otherwise try to match against the button table.
            label = self.button_table.get((uuid_l, hex_))
            if label is None:
                # It might still be voice from a VoHoG path - defer decision
                # to the daemon by emitting a raw UNKNOWN event.
                self._queue.put_nowait(RemoteEvent(
                    kind=EventKind.BUTTON_TAP,
                    source=self.name,
                    label="",
                    meta={"unknown_char": uuid_l, "hex": hex_},
                ))
                return
            self._queue.put_nowait(RemoteEvent(
                kind=EventKind.BUTTON_TAP, source=self.name, label=label,
            ))
        return cb

    async def _run_one_connection(self) -> None:
        self.log.info("scanning for %s", self.address)
        device = await BleakScanner.find_device_by_address(self.address, timeout=15.0)
        if device is None:
            raise RuntimeError(f"device {self.address} not found")
        self.log.info("connecting...")
        async with BleakClient(device) as client:
            self._queue.put_nowait(RemoteEvent(kind=EventKind.SOURCE_UP, source=self.name))
            self.log.info("connected, subscribing to notify chars")
            for svc in client.services:
                for ch in svc.characteristics:
                    if "notify" in ch.properties or "indicate" in ch.properties:
                        try:
                            await client.start_notify(ch.uuid, self._make_notify_cb(ch.uuid))
                        except Exception as e:
                            self.log.debug("subscribe failed %s: %s", ch.uuid, e)
            self.log.info("running; ctrl-c to quit")
            while client.is_connected and not self.is_stopped:
                await asyncio.sleep(1.0)
        self._queue.put_nowait(RemoteEvent(kind=EventKind.SOURCE_DOWN, source=self.name))

    async def events(self) -> AsyncIterator[RemoteEvent]:
        async def runner():
            while not self.is_stopped:
                try:
                    await self._run_one_connection()
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    self.log.warning("ble connection error: %s", e)
                    self._queue.put_nowait(RemoteEvent(kind=EventKind.SOURCE_DOWN, source=self.name))
                if not self.auto_restart or self.is_stopped:
                    break
                await asyncio.sleep(2.0)

        task = asyncio.create_task(runner())
        try:
            while not (self.is_stopped and self._queue.empty()):
                try:
                    ev = await asyncio.wait_for(self._queue.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    if task.done():
                        break
                    continue
                yield ev
        finally:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
