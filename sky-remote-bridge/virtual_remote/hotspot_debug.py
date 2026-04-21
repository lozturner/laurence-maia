"""
Render the remote image with all hotspots from hotspots_sky_q_voice.json
overlaid as translucent circles with labels. Writes to
assets/_hotspots_overlay.png so you can eyeball alignment and iterate.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
HOTSPOTS = HERE / "hotspots_sky_q_voice.json"

PALETTE = [
    (255, 80,  80,  180),
    (80,  220, 120, 180),
    (80,  150, 255, 180),
    (240, 220, 80,  180),
    (220, 80,  220, 180),
    (80,  230, 230, 180),
]


def main() -> None:
    cfg = json.loads(HOTSPOTS.read_text())
    img_path = ASSETS / Path(cfg["image"]).name
    img = Image.open(img_path).convert("RGBA")
    print(f"image: {img.size}")

    # Composite on a dark background so the outline of the remote is visible
    bg = Image.new("RGBA", img.size, (30, 32, 42, 255))
    bg.paste(img, (0, 0), img)

    # Double for legibility
    scale = 2
    bg = bg.resize((bg.size[0] * scale, bg.size[1] * scale), Image.LANCZOS)

    draw = ImageDraw.Draw(bg, "RGBA")
    try:
        font = ImageFont.truetype("arial.ttf", 13)
        font_sm = ImageFont.truetype("arial.ttf", 10)
    except Exception:
        font = font_sm = ImageFont.load_default()

    for i, hs in enumerate(cfg["hotspots"]):
        cx = hs["cx"] * scale
        cy = hs["cy"] * scale
        r = hs["r"] * scale
        colour = PALETTE[i % len(PALETTE)]
        # translucent fill
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=colour, outline=(255, 255, 255, 220), width=2)
        # label centered
        label = hs["label"]
        draw.text((cx, cy - 4), label, fill=(255, 255, 255, 255), anchor="mm", font=font_sm)
        # coordinates below
        draw.text((cx, cy + r + 6), f"{hs['cx']},{hs['cy']} r={hs['r']}",
                  fill=(200, 220, 255, 255), anchor="mm", font=font_sm)

    out = ASSETS / "_hotspots_overlay.png"
    bg.convert("RGB").save(out, "PNG")
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
