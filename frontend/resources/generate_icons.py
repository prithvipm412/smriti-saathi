#!/usr/bin/env python3
"""Generate Smriti Saathi's app icon / splash source images for @capacitor/assets.

Run from anywhere:
    python3 frontend/resources/generate_icons.py

Writes, into this same directory:
    icon.png              1024x1024  full icon, beige bg + olive "स"
    splash.png            2732x2732  same colours, "स" centred and smaller
    icon-foreground.png   1024x1024  transparent bg, "स" sized for an
                                     adaptive icon's safe area (centre ~66%)
    icon-background.png   1024x1024  plain beige, for the adaptive icon

Then Mac B runs `npx @capacitor/assets generate --android` from `frontend/`
to produce every density/shape Android needs.

Colours and the glyph are both parameters at the top of this file — change
BG_COLOR / FG_COLOR / GLYPH there (not the generated PNGs) and re-run.
"""
import os

from PIL import Image, ImageDraw, ImageFont

BG_COLOR = (243, 233, 215, 255)   # warm beige #F3E9D7
FG_COLOR = (85, 107, 47, 255)     # olive green #556B2F
GLYPH = "स"                  # Devanagari "स"

HERE = os.path.dirname(os.path.abspath(__file__))

# Prefer a bundled/Noto font if present; otherwise fall back to a Devanagari
# font already on this machine. Any Devanagari-capable TTF/TTC works here —
# only the *rendered* PNGs are committed, not a font dependency.
FONT_CANDIDATES = [
    os.path.join(HERE, "NotoSansDevanagari-Bold.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/System/Library/Fonts/Supplemental/DevanagariMT.ttc",  # macOS fallback (Bold face index below)
]


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if not os.path.exists(path):
            continue
        if path.endswith(".ttc"):
            # DevanagariMT.ttc: face 0 is Bold on macOS.
            for index in (0, 1, 2, 3):
                try:
                    return ImageFont.truetype(path, size, index=index)
                except OSError:
                    continue
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    raise SystemExit(
        "No Devanagari font found. Install Noto Sans Devanagari Bold (e.g. "
        "`apt install fonts-noto-core` / download from Google Fonts) and "
        "place it at frontend/resources/NotoSansDevanagari-Bold.ttf, or add "
        "another Devanagari TTF/TTC path to FONT_CANDIDATES."
    )


def _glyph_canvas(canvas_size: int, glyph_height_fraction: float, bg) -> Image.Image:
    img = Image.new("RGBA", (canvas_size, canvas_size), bg)
    draw = ImageDraw.Draw(img)

    target_h = canvas_size * glyph_height_fraction
    font = _load_font(int(target_h))
    bbox = draw.textbbox((0, 0), GLYPH, font=font)
    glyph_w, glyph_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    # Re-scale font size so the glyph's actual ink height matches target_h
    # (a raw point size doesn't map 1:1 to rendered ink height).
    if glyph_h > 0:
        font = _load_font(int(target_h * (target_h / glyph_h)))
        bbox = draw.textbbox((0, 0), GLYPH, font=font)
        glyph_w, glyph_h = bbox[2] - bbox[0], bbox[3] - bbox[1]

    x = (canvas_size - glyph_w) / 2 - bbox[0]
    y = (canvas_size - glyph_h) / 2 - bbox[1]
    draw.text((x, y), GLYPH, font=font, fill=FG_COLOR)
    return img


def main() -> None:
    # Full icon: beige background, olive "स" at ~60% of icon height.
    icon = _glyph_canvas(1024, 0.60, BG_COLOR)
    icon.convert("RGB").save(os.path.join(HERE, "icon.png"))

    # Splash: same colours, same proportions, bigger canvas.
    splash = _glyph_canvas(2732, 0.60, BG_COLOR)
    splash.convert("RGB").save(os.path.join(HERE, "splash.png"))

    # Adaptive icon foreground: transparent background, glyph sized to sit
    # inside Android's ~66%-diameter central safe area.
    foreground = _glyph_canvas(1024, 0.42, (0, 0, 0, 0))
    foreground.save(os.path.join(HERE, "icon-foreground.png"))

    # Adaptive icon background: plain beige, no glyph.
    background = Image.new("RGB", (1024, 1024), BG_COLOR[:3])
    background.save(os.path.join(HERE, "icon-background.png"))

    print("Wrote icon.png, splash.png, icon-foreground.png, icon-background.png")
    print("Next: cd frontend && npx @capacitor/assets generate --android")


if __name__ == "__main__":
    main()
