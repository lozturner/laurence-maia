"""
End-to-end smoke test.

Spins up the bridge daemon with two sources:
  - A real VirtualSource subprocess (in headless SDL_VIDEODRIVER=dummy mode)
  - A FakeSource that injects a canned sequence of events

Runs for ~2 seconds, shuts down cleanly, prints a summary.
Fails if SOURCE_UP, BUTTON_TAP, VOICE_START, VOICE_END don't all arrive.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import AsyncIterator

# Run with pygame in dummy mode so no window pops
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.events import RemoteEvent, EventKind  # noqa: E402
from core.source import Source  # noqa: E402
from sources.virtual_source import VirtualSource  # noqa: E402
from sources.multi_source import MultiSource  # noqa: E402


class FakeSource(Source):
    name = "fake"

    async def events(self) -> AsyncIterator[RemoteEvent]:
        yield RemoteEvent(kind=EventKind.SOURCE_UP, source="fake")
        await asyncio.sleep(0.1)
        yield RemoteEvent(kind=EventKind.BUTTON_TAP, source="fake", label="POWER")
        await asyncio.sleep(0.05)
        yield RemoteEvent(kind=EventKind.BUTTON_TAP, source="fake", label="VOL_UP")
        await asyncio.sleep(0.05)
        yield RemoteEvent(kind=EventKind.VOICE_START, source="fake")
        yield RemoteEvent(
            kind=EventKind.VOICE_FRAME, source="fake",
            payload=b"\x00\x00" * 160,
            meta={"codec": "pcm_s16le", "rate": 8000},
        )
        yield RemoteEvent(kind=EventKind.VOICE_END, source="fake")
        await asyncio.sleep(0.05)
        yield RemoteEvent(kind=EventKind.SOURCE_DOWN, source="fake")


async def main() -> int:
    received: list[RemoteEvent] = []
    multi = MultiSource([VirtualSource(auto_restart=False), FakeSource()])

    async def run():
        async for ev in multi.events():
            received.append(ev)
            print(f"  {ev.kind.value:<12} src={ev.source:<12} label={ev.label!r}")
            # Stop when we've seen the fake source_down (means fake is done)
            # and at least one virtual source event
            if any(e.source == "fake" and e.kind is EventKind.SOURCE_DOWN for e in received) and \
               any(e.source == "virtual" for e in received):
                break

    try:
        await asyncio.wait_for(run(), timeout=8.0)
    except asyncio.TimeoutError:
        print("TIMEOUT")
    finally:
        await multi.stop()
        # Give subprocess time to exit cleanly
        await asyncio.sleep(0.3)

    # Expectations
    expectations = {
        "virtual SOURCE_UP": any(e.source == "virtual" and e.kind is EventKind.SOURCE_UP for e in received),
        "fake SOURCE_UP":    any(e.source == "fake" and e.kind is EventKind.SOURCE_UP for e in received),
        "fake BUTTON_TAP POWER": any(e.kind is EventKind.BUTTON_TAP and e.label == "POWER" for e in received),
        "fake BUTTON_TAP VOL_UP": any(e.kind is EventKind.BUTTON_TAP and e.label == "VOL_UP" for e in received),
        "fake VOICE_START":  any(e.source == "fake" and e.kind is EventKind.VOICE_START for e in received),
        "fake VOICE_FRAME":  any(e.source == "fake" and e.kind is EventKind.VOICE_FRAME for e in received),
        "fake VOICE_END":    any(e.source == "fake" and e.kind is EventKind.VOICE_END for e in received),
    }
    print()
    print("--- expectations ---")
    all_ok = True
    for name, ok in expectations.items():
        flag = "OK" if ok else "FAIL"
        print(f"  [{flag}] {name}")
        if not ok:
            all_ok = False
    print()
    print("PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
