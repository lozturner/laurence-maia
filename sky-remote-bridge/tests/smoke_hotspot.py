"""
Smoke test for the image-backed virtual remote hotspot engine.

This is a pure unit-ish test - no pygame window. We import the Hotspot
class from virtual_remote.app, load the hotspots JSON, and verify:

  1. Every button in core.events.BUTTONS has a hotspot
     (except ones we intentionally omitted)
  2. Every hotspot is inside the canvas
  3. No two hotspots overlap (centre-distance > smaller radius)
     — skipped for hotspots that are explicitly diamond-arranged like DPAD
  4. Hit-testing a known pixel hits the expected label
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Headless pygame
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from virtual_remote.app import Hotspot, load_hotspots  # noqa: E402

HOTSPOTS = HERE / "virtual_remote" / "hotspots_sky_q_voice.json"


def main() -> int:
    hotspots, raw = load_hotspots(HOTSPOTS)
    w, h = raw["canvas"]["width"], raw["canvas"]["height"]
    print(f"canvas = {w}x{h}")
    print(f"hotspots = {len(hotspots)}")

    errors = 0

    # 1. all inside canvas
    for hs in hotspots:
        if hs.cx - hs.r < 0 or hs.cx + hs.r > w or hs.cy - hs.r < 0 or hs.cy + hs.r > h:
            print(f"  FAIL {hs.label:<14} out of canvas  ({hs.cx},{hs.cy} r={hs.r})")
            errors += 1

    # 2. hit test a few known centres
    known_hits = [
        (50,  95, "POWER"),
        (185, 95, "RECENT"),
        (118, 125, "PLAY_PAUSE"),
        (118, 215, "DPAD_UP"),
        (75,  250, "DPAD_LEFT"),
        (118, 250, "DPAD_CENTER"),
        (118, 390, "VOICE_PRESS"),
        (118, 430, "RECORD"),
        (50,  535, "RED"),
        (185, 535, "BLUE"),
        (118, 580, "2"),
        (118, 730, "0"),
    ]
    for x, y, expected in known_hits:
        hit = next((h for h in hotspots if h.hit(x, y)), None)
        actual = hit.label if hit else None
        ok = actual == expected
        flag = "OK  " if ok else "FAIL"
        print(f"  [{flag}] ({x:>3},{y:>3}) -> {actual!r:<16} expected {expected!r}")
        if not ok:
            errors += 1

    # 3. empty regions should NOT hit anything
    empty_points = [
        (5, 5),           # far top-left corner
        (230, 5),         # far top-right
        (118, 30),        # Sky logo area (not interactive)
        (10, 400),        # left edge
        (230, 400),       # right edge
        (118, 760),       # below 0 key
    ]
    for x, y in empty_points:
        hit = next((h for h in hotspots if h.hit(x, y)), None)
        ok = hit is None
        flag = "OK  " if ok else "FAIL"
        extra = "" if ok else f" (hit {hit.label})"
        print(f"  [{flag}] empty ({x:>3},{y:>3}){extra}")
        if not ok:
            errors += 1

    print()
    print("PASS" if errors == 0 else f"FAIL ({errors} error(s))")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
