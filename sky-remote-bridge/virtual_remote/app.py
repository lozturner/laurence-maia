"""
Virtual remote — the real Sky Q voice remote image, sectioned into
clickable hotspots.

The image (virtual_remote/assets/sky_q_voice_remote.png) is a product shot
(CC-licensed retailer image, white background magic-erased to alpha).
Hotspot coordinates live in virtual_remote/hotspots_sky_q_voice.json and
are edited either by hand or via the built-in calibrator mode (press F2).

This process is a SOURCE. It runs in its own subprocess and speaks one
JSON line per RemoteEvent on stdout. The parent bridge reads stdin.

Run standalone:
    python -m virtual_remote.app
    python -m virtual_remote.app --image assets/sky_q_voice_remote.png --hotspots hotspots_sky_q_voice.json
    python -m virtual_remote.app --calibrate      # drag hotspots, S to save

Controls:
    Mouse click       = BUTTON_TAP for whichever hotspot you hit
    Mouse hold on mic = VOICE_PRESS / silent frames / VOICE_RELEASE
    Escape            = quit
    F1                = toggle hotspot overlay (visualise hitboxes)
    F2                = toggle calibrate mode (drag circles to fix alignment)
    F3                = toggle labels
    S  (in calibrate) = save hotspots JSON back to disk
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import pygame

# Import the event bus contract
try:
    from core.events import RemoteEvent, EventKind
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from core.events import RemoteEvent, EventKind


HERE = Path(__file__).resolve().parent


# --- Palette ---
BG           = (16, 18, 28)
PANEL        = (28, 30, 42)
LABEL        = (220, 225, 240)
LABEL_DIM    = (140, 148, 170)
ACCENT       = (120, 200, 255)

HOTSPOT_IDLE   = (0,   200, 255, 64)   # translucent cyan
HOTSPOT_HOVER  = (80,  230, 255, 140)
HOTSPOT_DOWN   = (255, 210, 80,  200)
HOTSPOT_VOICE  = (200, 80,  200, 180)
HOTSPOT_EDGE   = (0,   220, 255, 220)

CAL_COLOUR     = (255, 120, 120)  # hotspot outline in calibrator
CAL_SELECTED   = (255, 220, 80)


@dataclass
class Hotspot:
    label: str
    cx: int
    cy: int
    r: int
    is_voice: bool = False
    kind: str = "circle"

    def hit(self, x: int, y: int) -> bool:
        return (x - self.cx) ** 2 + (y - self.cy) ** 2 <= self.r * self.r


def emit(ev: RemoteEvent) -> None:
    sys.stdout.write(ev.to_line() + "\n")
    sys.stdout.flush()


def load_hotspots(path: Path) -> tuple[list[Hotspot], dict]:
    data = json.loads(path.read_text())
    hotspots = [
        Hotspot(
            label=h["label"],
            cx=int(h["cx"]),
            cy=int(h["cy"]),
            r=int(h["r"]),
            is_voice=bool(h.get("is_voice", False)),
        )
        for h in data.get("hotspots", [])
    ]
    return hotspots, data


def save_hotspots(path: Path, hotspots: list[Hotspot], original: dict) -> None:
    original["hotspots"] = [
        {
            "label": h.label,
            "cx": h.cx,
            "cy": h.cy,
            "r": h.r,
            **({"is_voice": True} if h.is_voice else {}),
        }
        for h in hotspots
    ]
    path.write_text(json.dumps(original, indent=2))


def draw_hotspot_overlay(screen: pygame.Surface, hotspots: list[Hotspot],
                          offset: tuple[int, int], scale: float,
                          hover: Hotspot | None, held: set[str],
                          font: pygame.font.Font, show_labels: bool) -> None:
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    for h in hotspots:
        cx = int(h.cx * scale) + offset[0]
        cy = int(h.cy * scale) + offset[1]
        r  = max(3, int(h.r * scale))
        if h.label in held:
            colour = HOTSPOT_DOWN
        elif hover is h:
            colour = HOTSPOT_VOICE if h.is_voice else HOTSPOT_HOVER
        else:
            colour = HOTSPOT_IDLE
        pygame.draw.circle(overlay, colour, (cx, cy), r)
        pygame.draw.circle(overlay, HOTSPOT_EDGE, (cx, cy), r, 2)
        if show_labels:
            text = font.render(h.label, True, LABEL)
            rect = text.get_rect(center=(cx, cy + r + 8))
            overlay.blit(text, rect)
    screen.blit(overlay, (0, 0))


def draw_calibrator(screen: pygame.Surface, hotspots: list[Hotspot],
                    offset: tuple[int, int], scale: float,
                    selected: int | None, font: pygame.font.Font) -> None:
    overlay = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
    for i, h in enumerate(hotspots):
        cx = int(h.cx * scale) + offset[0]
        cy = int(h.cy * scale) + offset[1]
        r  = max(3, int(h.r * scale))
        colour = CAL_SELECTED if i == selected else CAL_COLOUR
        pygame.draw.circle(overlay, (*colour, 80), (cx, cy), r)
        pygame.draw.circle(overlay, (*colour, 255), (cx, cy), r, 2)
        text = font.render(h.label, True, colour)
        overlay.blit(text, (cx + r + 3, cy - 7))
    screen.blit(overlay, (0, 0))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--image", default="assets/sky_q_voice_remote.png")
    p.add_argument("--hotspots", default="hotspots_sky_q_voice.json")
    p.add_argument("--calibrate", action="store_true")
    p.add_argument("--scale", type=float, default=1.0, help="UI scale factor")
    args = p.parse_args()

    image_path    = HERE / args.image
    hotspots_path = HERE / args.hotspots

    if not image_path.exists():
        sys.stderr.write(f"image not found: {image_path}\n")
        sys.exit(2)
    if not hotspots_path.exists():
        sys.stderr.write(f"hotspots not found: {hotspots_path}\n")
        sys.exit(2)

    pygame.init()
    pygame.display.set_caption("Virtual Remote — Sky Remote Bridge")

    # Load the remote image
    raw = pygame.image.load(str(image_path))
    raw_w, raw_h = raw.get_size()
    scale = args.scale

    # Compute window size: remote image area + margin + status bar
    margin = 30
    status_h = 38
    canvas_w = int(raw_w * scale) + margin * 2
    canvas_h = int(raw_h * scale) + margin + status_h + 10
    screen = pygame.display.set_mode((canvas_w, canvas_h))
    clock = pygame.time.Clock()

    image = pygame.transform.smoothscale(raw, (int(raw_w * scale), int(raw_h * scale))).convert_alpha()
    image_pos = (margin, margin)

    font_sm = pygame.font.SysFont("segoeui", 11, bold=True)
    font_md = pygame.font.SysFont("segoeui", 14, bold=True)
    font_lg = pygame.font.SysFont("segoeui", 18, bold=True)

    hotspots, raw_json = load_hotspots(hotspots_path)

    show_overlay = False
    show_labels  = False
    calibrate    = args.calibrate
    held: set[str] = set()
    hover: Hotspot | None = None
    voice_held = False
    last_voice_frame_at: float | None = None

    # Calibrator state
    selected_idx: int | None = None
    drag_offset: tuple[int, int] | None = None
    unsaved = False

    def hit_test(mx: int, my: int) -> Hotspot | None:
        # Convert window coords -> image coords
        ix = (mx - image_pos[0]) / scale
        iy = (my - image_pos[1]) / scale
        for h in hotspots:
            if h.hit(int(ix), int(iy)):
                return h
        return None

    def hit_test_index(mx: int, my: int) -> int | None:
        ix = (mx - image_pos[0]) / scale
        iy = (my - image_pos[1]) / scale
        for i, h in enumerate(hotspots):
            if h.hit(int(ix), int(iy)):
                return i
        return None

    emit(RemoteEvent(kind=EventKind.SOURCE_UP, source="virtual",
                     meta={"image": args.image, "hotspot_count": len(hotspots)}))

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.MOUSEMOTION:
                hover = hit_test(*event.pos)
                if calibrate and selected_idx is not None and drag_offset is not None:
                    hs = hotspots[selected_idx]
                    # Drag with image-space delta
                    ix = int((event.pos[0] - image_pos[0]) / scale - drag_offset[0])
                    iy = int((event.pos[1] - image_pos[1]) / scale - drag_offset[1])
                    hs.cx = max(0, min(raw_w - 1, ix))
                    hs.cy = max(0, min(raw_h - 1, iy))
                    unsaved = True

            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if calibrate:
                    idx = hit_test_index(*event.pos)
                    if idx is not None:
                        selected_idx = idx
                        hs = hotspots[idx]
                        ix = (event.pos[0] - image_pos[0]) / scale
                        iy = (event.pos[1] - image_pos[1]) / scale
                        drag_offset = (ix - hs.cx, iy - hs.cy)
                else:
                    target = hit_test(*event.pos)
                    if target is not None:
                        held.add(target.label)
                        if target.is_voice:
                            voice_held = True
                            last_voice_frame_at = time.monotonic()
                            emit(RemoteEvent(kind=EventKind.VOICE_START, source="virtual"))
                            emit(RemoteEvent(kind=EventKind.BUTTON_DOWN, source="virtual", label="VOICE_PRESS"))
                        else:
                            emit(RemoteEvent(kind=EventKind.BUTTON_DOWN, source="virtual", label=target.label))

            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if calibrate:
                    drag_offset = None
                else:
                    for label in list(held):
                        hs = next((h for h in hotspots if h.label == label), None)
                        if hs and hs.is_voice:
                            voice_held = False
                            emit(RemoteEvent(kind=EventKind.VOICE_END, source="virtual"))
                            emit(RemoteEvent(kind=EventKind.BUTTON_UP, source="virtual", label="VOICE_RELEASE"))
                        else:
                            emit(RemoteEvent(kind=EventKind.BUTTON_UP, source="virtual", label=label))
                            emit(RemoteEvent(kind=EventKind.BUTTON_TAP, source="virtual", label=label))
                    held.clear()

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_F1:
                    show_overlay = not show_overlay
                elif event.key == pygame.K_F2:
                    calibrate = not calibrate
                    selected_idx = None
                    drag_offset = None
                elif event.key == pygame.K_F3:
                    show_labels = not show_labels
                elif event.key == pygame.K_s and calibrate:
                    save_hotspots(hotspots_path, hotspots, raw_json)
                    unsaved = False
                elif calibrate and selected_idx is not None:
                    hs = hotspots[selected_idx]
                    # Arrow keys nudge by 1 px; with shift nudge by 5
                    step = 5 if event.mod & pygame.KMOD_SHIFT else 1
                    if event.key == pygame.K_LEFT:   hs.cx -= step; unsaved = True
                    elif event.key == pygame.K_RIGHT:hs.cx += step; unsaved = True
                    elif event.key == pygame.K_UP:   hs.cy -= step; unsaved = True
                    elif event.key == pygame.K_DOWN: hs.cy += step; unsaved = True
                    elif event.key == pygame.K_PLUS or event.key == pygame.K_EQUALS:
                        hs.r += 1; unsaved = True
                    elif event.key == pygame.K_MINUS:
                        hs.r = max(3, hs.r - 1); unsaved = True

        # Synthesise voice frames while held
        if voice_held and last_voice_frame_at is not None:
            now = time.monotonic()
            while now - last_voice_frame_at >= 0.02:
                last_voice_frame_at += 0.02
                emit(RemoteEvent(
                    kind=EventKind.VOICE_FRAME, source="virtual",
                    payload=b"\x00\x00" * 160,
                    meta={"codec": "pcm_s16le", "rate": 8000},
                ))

        # Render
        screen.fill(BG)
        pygame.draw.rect(screen, PANEL,
                         (10, 10, canvas_w - 20, canvas_h - 20), border_radius=20)
        screen.blit(image, image_pos)

        if show_overlay or calibrate:
            if calibrate:
                draw_calibrator(screen, hotspots, image_pos, scale, selected_idx, font_sm)
            else:
                draw_hotspot_overlay(screen, hotspots, image_pos, scale,
                                      hover, held, font_sm, show_labels)

        # Status bar
        y0 = canvas_h - status_h - 6
        pygame.draw.rect(screen, (10, 12, 18), (15, y0, canvas_w - 30, status_h), border_radius=8)

        if calibrate:
            sel_label = hotspots[selected_idx].label if selected_idx is not None else "(none)"
            txt = f"CALIBRATE  sel={sel_label}  drag or arrows / shift+arrow  S=save  F2=exit"
            if unsaved:
                txt += "   *unsaved*"
            colour = (255, 220, 80)
        else:
            mode = []
            if show_overlay: mode.append("overlay")
            if show_labels:  mode.append("labels")
            mode_str = " + ".join(mode) if mode else "clean"
            hover_str = f"hover={hover.label}" if hover else "hover=—"
            voice_str = "VOICE ACTIVE" if voice_held else ""
            txt = f"mode: {mode_str}   {hover_str}   {voice_str}   F1=overlay F2=calibrate F3=labels"
            colour = LABEL_DIM if not voice_held else (255, 120, 180)

        surf = font_md.render(txt, True, colour)
        screen.blit(surf, (25, y0 + (status_h - surf.get_height()) // 2))

        pygame.display.flip()
        clock.tick(60)

    emit(RemoteEvent(kind=EventKind.SOURCE_DOWN, source="virtual"))
    pygame.quit()


if __name__ == "__main__":
    main()
