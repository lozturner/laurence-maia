"""
Esp32Source — reads a DIY ESP32 remote over USB-serial.

Line protocol (newline-terminated, UTF-8):
    BTN <LABEL>                 -> BUTTON_TAP
    BTN_DOWN <LABEL>            -> BUTTON_DOWN
    BTN_UP <LABEL>              -> BUTTON_UP
    VOICE_START                 -> VOICE_START
    VOICE_END                   -> VOICE_END
    VOICE_FRAME <base64_pcm16>  -> VOICE_FRAME  (payload = raw bytes)
    HELLO <firmware_version>    -> SOURCE_UP
    BYE                         -> SOURCE_DOWN

The firmware decides the PCM rate (8k or 16k mono s16le) and puts it in
the HELLO metadata if it wants; the daemon trusts whatever the firmware
sends. See esp32/firmware/sky_remote_esp32.ino for a reference.
"""
from __future__ import annotations

import asyncio
import base64
from typing import AsyncIterator

import serial  # type: ignore
import serial.tools.list_ports  # type: ignore

from core.events import RemoteEvent, EventKind, BUTTONS
from core.source import Source


class Esp32Source(Source):
    name = "esp32"

    def __init__(self, port: str | None = None, baud: int = 115200,
                 auto_restart: bool = True) -> None:
        super().__init__()
        self.port = port  # None = auto-detect by USB VID
        self.baud = baud
        self.auto_restart = auto_restart
        self.name = f"esp32:{port or 'auto'}"
        self._ser: serial.Serial | None = None

    def _autodetect(self) -> str | None:
        """Find the first serial port that looks like an ESP32 bridge."""
        # Common USB-UART chips used on ESP32 dev boards:
        #   CP210x  VID 10C4
        #   CH340   VID 1A86
        #   FTDI    VID 0403
        wanted = {"10C4", "1A86", "0403"}
        for p in serial.tools.list_ports.comports():
            vid = f"{p.vid:04X}" if p.vid else ""
            if vid in wanted:
                self.log.info("auto-detected ESP32-class port: %s (VID=%s) %s",
                              p.device, vid, p.description)
                return p.device
        return None

    def _parse_line(self, line: str) -> RemoteEvent | None:
        line = line.strip()
        if not line:
            return None
        parts = line.split(" ", 1)
        tag = parts[0].upper()
        arg = parts[1] if len(parts) > 1 else ""
        if tag == "BTN" and arg in BUTTONS:
            return RemoteEvent(kind=EventKind.BUTTON_TAP, source=self.name, label=arg)
        if tag == "BTN_DOWN" and arg in BUTTONS:
            return RemoteEvent(kind=EventKind.BUTTON_DOWN, source=self.name, label=arg)
        if tag == "BTN_UP" and arg in BUTTONS:
            return RemoteEvent(kind=EventKind.BUTTON_UP, source=self.name, label=arg)
        if tag == "VOICE_START":
            return RemoteEvent(kind=EventKind.VOICE_START, source=self.name)
        if tag == "VOICE_END":
            return RemoteEvent(kind=EventKind.VOICE_END, source=self.name)
        if tag == "VOICE_FRAME":
            try:
                payload = base64.b64decode(arg)
            except Exception:
                self.log.warning("bad b64 in VOICE_FRAME")
                return None
            return RemoteEvent(
                kind=EventKind.VOICE_FRAME, source=self.name,
                payload=payload, meta={"codec": "pcm_s16le", "rate": 16000},
            )
        if tag == "HELLO":
            return RemoteEvent(
                kind=EventKind.SOURCE_UP, source=self.name,
                meta={"firmware": arg},
            )
        if tag == "BYE":
            return RemoteEvent(kind=EventKind.SOURCE_DOWN, source=self.name)
        self.log.debug("unknown line: %r", line[:120])
        return None

    async def _reader(self, queue: asyncio.Queue[RemoteEvent]) -> None:
        loop = asyncio.get_running_loop()
        while not self.is_stopped:
            port = self.port or self._autodetect()
            if port is None:
                self.log.debug("no ESP32 serial port found; retrying in 2s")
                await asyncio.sleep(2.0)
                continue
            try:
                self._ser = await loop.run_in_executor(
                    None, lambda: serial.Serial(port, self.baud, timeout=0.2)
                )
                self.log.info("opened %s @ %d", port, self.baud)
            except Exception as e:
                self.log.warning("open %s failed: %s", port, e)
                self._ser = None
                await asyncio.sleep(2.0)
                continue

            try:
                while not self.is_stopped:
                    line = await loop.run_in_executor(
                        None, self._ser.readline
                    )
                    if not line:
                        continue
                    try:
                        text = line.decode("utf-8", errors="replace")
                    except Exception:
                        continue
                    ev = self._parse_line(text)
                    if ev:
                        queue.put_nowait(ev)
            except Exception as e:
                self.log.warning("reader error: %s", e)
                queue.put_nowait(RemoteEvent(kind=EventKind.SOURCE_DOWN, source=self.name))
            finally:
                try:
                    if self._ser:
                        self._ser.close()
                except Exception:
                    pass
                self._ser = None

            if not self.auto_restart:
                break
            await asyncio.sleep(1.0)

    async def events(self) -> AsyncIterator[RemoteEvent]:
        queue: asyncio.Queue[RemoteEvent] = asyncio.Queue()
        task = asyncio.create_task(self._reader(queue))
        try:
            while not (self.is_stopped and queue.empty()):
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=0.5)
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
