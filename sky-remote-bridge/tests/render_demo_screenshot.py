"""
Render the virtual remote in headless pygame and save the framebuffer to
PNG. Produces three shots:
  1. clean   - just the remote image
  2. overlay - F1 mode, hotspots visible with labels
  3. hover   - same but with POWER button highlighted as if hovered

Run:
    python tests/render_demo_screenshot.py
    -> writes three PNGs into virtual_remote/assets/demo_*.png
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

import pygame  # noqa: E402

# Import drawing helpers from the real app
from virtual_remote.app import (  # noqa: E402
    Hotspot, load_hotspots, draw_hotspot_overlay,
    BG, PANEL, LABEL_DIM, LABEL,
)


def render(mode: str, highlight_label: str | None = None) -> pygame.Surface:
    """Build the exact same scene the app renders, once, and return the surface."""
    hotspots, _ = load_hotspots(HERE / "virtual_remote" / "hotspots_sky_q_voice.json")

    pygame.init()
    image_path = HERE / "virtual_remote" / "assets" / "sky_q_voice_remote.png"
    raw = pygame.image.load(str(image_path))
    raw_w, raw_h = raw.get_size()
    scale = 1.0
    margin = 30
    status_h = 38
    canvas_w = int(raw_w * scale) + margin * 2
    canvas_h = int(raw_h * scale) + margin + status_h + 10

    screen = pygame.display.set_mode((canvas_w, canvas_h))
    image = pygame.transform.smoothscale(raw, (int(raw_w*scale), int(raw_h*scale))).convert_alpha()
    image_pos = (margin, margin)
    font_sm = pygame.font.SysFont("segoeui", 11, bold=True)
    font_md = pygame.font.SysFont("segoeui", 14, bold=True)

    screen.fill(BG)
    pygame.draw.rect(screen, PANEL, (10, 10, canvas_w - 20, canvas_h - 20), border_radius=20)
    screen.blit(image, image_pos)

    hover = None
    held: set[str] = set()
    if highlight_label:
        hover = next((h for h in hotspots if h.label == highlight_label), None)

    if mode == "overlay":
        draw_hotspot_overlay(screen, hotspots, image_pos, scale, hover, held, font_sm, True)
    elif mode == "hover":
        draw_hotspot_overlay(screen, hotspots, image_pos, scale, hover, held, font_sm, False)

    # status bar
    y0 = canvas_h - status_h - 6
    pygame.draw.rect(screen, (10, 12, 18), (15, y0, canvas_w - 30, status_h), border_radius=8)
    if mode == "clean":
        txt = "mode: clean   hover=—   F1=overlay F2=calibrate F3=labels"
    elif mode == "overlay":
        txt = "mode: overlay + labels   hover=—   F1=overlay F2=calibrate F3=labels"
    else:
        txt = f"mode: overlay   hover={highlight_label}   F1=overlay F2=calibrate F3=labels"
    surf = font_md.render(txt, True, LABEL_DIM)
    screen.blit(surf, (25, y0 + (status_h - surf.get_height()) // 2))

    pygame.display.flip()
    return screen


def main() -> None:
    out_dir = HERE / "virtual_remote" / "assets"
    for mode, label in [("clean", None), ("overlay", None), ("hover", "VOICE_PRESS")]:
        surf = render(mode, label)
        suffix = mode if label is None else f"{mode}_{label.lower()}"
        pygame.image.save(surf, str(out_dir / f"demo_{suffix}.png"))
        print(f"saved demo_{suffix}.png ({surf.get_size()})")
        pygame.quit()


if __name__ == "__main__":
    main()
