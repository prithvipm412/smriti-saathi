# Beige + olive palette (matches frontend/src/styles.css). One (tile, initials) pair per
# family member so neighbouring photos in the memory game stay easy to tell apart; every
# pair is >= 4.5:1 contrast for the initials.
BEIGE = "#F3E9D7"
OLIVE = "#556B2F"
AVATAR_STYLES = [
    (OLIVE, BEIGE),      # olive tile, beige initials        (4.9:1)
    ("#3E4F22", BEIGE),  # deep olive tile                   (7.4:1)
    (BEIGE, OLIVE),      # beige tile, olive initials        (4.9:1)
    ("#6B5A3A", BEIGE),  # warm brown-olive tile             (5.6:1)
]


def initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


def generate_svg_avatar(name: str, seed: int = 0) -> str:
    tile, ink = AVATAR_STYLES[seed % len(AVATAR_STYLES)]
    text = initials(name)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200" viewBox="0 0 200 200">
<rect width="200" height="200" rx="32" fill="{tile}" />
<circle cx="100" cy="100" r="78" fill="{ink}" opacity="0.12" />
<text x="100" y="118" font-family="Noto Sans, sans-serif" font-size="68" fill="{ink}"
  text-anchor="middle" font-weight="600">{text}</text>
</svg>"""
