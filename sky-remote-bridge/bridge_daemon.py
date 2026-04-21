"""
Bridge daemon — single event bus, pluggable input sources.

  [VirtualSource] ─┐
  [BleSource]      ─┼─> MultiSource ─> this daemon ─> action_dispatch
  [Esp32Source]    ─┘

The daemon does not care which source an event came from — it routes
strictly on `label` and the current foreground app. This is the
"unilateral" property the user asked for: one driver, many inputs.

Usage:
    python bridge_daemon.py                         # virtual only
    python bridge_daemon.py --ble XX:XX:XX:XX:XX:XX # virtual + BLE
    python bridge_daemon.py --esp32 COM5            # virtual + ESP32
    python bridge_daemon.py --esp32 auto --ble XX:XX... --no-virtual
    python bridge_daemon.py --list-sources          # show what's available
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import tomllib
from pathlib import Path

# We need to import sibling modules, so ensure the project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.events import RemoteEvent, EventKind
from core.source import Source
from sources.multi_source import MultiSource
from sources.virtual_source import VirtualSource

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)-20s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bridge")

CONFIG_PATH = Path(__file__).parent / "config.toml"


class Bridge:
    def __init__(self) -> None:
        self.config: dict = {}
        self._voice_buffer: bytearray = bytearray()
        self._voice_active: bool = False
        self._voice_src: str = ""

    def load_config(self) -> None:
        if not CONFIG_PATH.exists():
            log.warning("no config.toml - using empty action table")
            return
        with CONFIG_PATH.open("rb") as f:
            self.config = tomllib.load(f)
        log.info("loaded config: %d global actions, %d per-app",
                 len(self.config.get("global", {})),
                 len(self.config.get("per_app", {})))

    def dispatch_button(self, label: str) -> None:
        from action_dispatch import current_app, run_action
        if not label:
            return
        app = current_app()
        per_app = self.config.get("per_app", {}).get(app, {})
        action = per_app.get(label) or self.config.get("global", {}).get(label)
        if not action:
            log.info("  %s in %s -> no action", label, app or "<unknown>")
            return
        log.info("  %s in %s -> %s", label, app or "<unknown>", action)
        try:
            run_action(action)
        except Exception:
            log.exception("dispatch failed: %s", action)

    def handle_voice_start(self, src: str) -> None:
        self._voice_buffer.clear()
        self._voice_active = True
        self._voice_src = src
        log.info("voice start (%s)", src)

    def handle_voice_frame(self, ev: RemoteEvent) -> None:
        if not self._voice_active:
            return
        self._voice_buffer.extend(ev.payload)

    def handle_voice_end(self) -> None:
        self._voice_active = False
        total = len(self._voice_buffer)
        log.info("voice end (%s): %d bytes", self._voice_src, total)
        if total == 0:
            return
        # Try Vosk STT if configured. Silent-frame buffers from the
        # virtual remote will produce an empty transcript - that's fine,
        # it proves the pipeline is wired end-to-end.
        try:
            from stt_pipeline import VoiceSession, text_to_action
            session = VoiceSession(sample_rate=16000)
            session.feed(bytes(self._voice_buffer))
            text = session.finalize()
            log.info("  STT -> %r", text)
            if text:
                action = text_to_action(text)
                if action:
                    log.info("  intent -> %s", action)
                    from action_dispatch import run_action
                    run_action(action)
        except FileNotFoundError:
            log.info("  vosk model not downloaded - skipping STT")
        except Exception:
            log.exception("STT pipeline failed")
        self._voice_buffer.clear()

    async def run(self, sources: list[Source]) -> None:
        self.load_config()
        if not sources:
            log.error("no sources configured. Use --help.")
            return
        multi = MultiSource(sources)
        log.info("bridge running. ctrl-c to quit.")
        try:
            async for ev in multi.events():
                if ev.kind is EventKind.SOURCE_UP:
                    log.info("[+] %s up", ev.source)
                elif ev.kind is EventKind.SOURCE_DOWN:
                    log.info("[-] %s down", ev.source)
                elif ev.kind is EventKind.BUTTON_DOWN:
                    pass  # we act on taps, not downs (can change per-button)
                elif ev.kind is EventKind.BUTTON_UP:
                    pass
                elif ev.kind is EventKind.BUTTON_TAP:
                    self.dispatch_button(ev.label)
                elif ev.kind is EventKind.VOICE_START:
                    self.handle_voice_start(ev.source)
                elif ev.kind is EventKind.VOICE_FRAME:
                    self.handle_voice_frame(ev)
                elif ev.kind is EventKind.VOICE_END:
                    self.handle_voice_end()
        except asyncio.CancelledError:
            pass
        finally:
            await multi.stop()


def build_sources(args: argparse.Namespace) -> list[Source]:
    sources: list[Source] = []
    if not args.no_virtual:
        sources.append(VirtualSource())
    if args.ble:
        from sources.ble_source import BleSource
        sources.append(BleSource(args.ble))
    if args.esp32:
        from sources.esp32_source import Esp32Source
        port = None if args.esp32 == "auto" else args.esp32
        sources.append(Esp32Source(port=port))
    return sources


async def amain() -> None:
    p = argparse.ArgumentParser(description="Sky remote bridge daemon")
    p.add_argument("--ble", metavar="MAC", help="BLE MAC address to pair to")
    p.add_argument("--esp32", metavar="PORT", help="ESP32 serial port (or 'auto')")
    p.add_argument("--no-virtual", action="store_true", help="don't launch the virtual remote")
    p.add_argument("--list-sources", action="store_true", help="list configured sources and exit")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    sources = build_sources(args)
    if args.list_sources:
        print("Configured sources:")
        for s in sources:
            print(f"  - {s.name}")
        return

    bridge = Bridge()
    await bridge.run(sources)


def main() -> None:
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
