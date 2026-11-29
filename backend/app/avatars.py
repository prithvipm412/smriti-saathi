NAVY_SHADES = ["#1E4BA3", "#13306B", "#0B1B3A", "#2E9E6B"]


def initials(name: str) -> str:
    parts = [p for p in name.split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[1][0]).upper()


def generate_svg_avatar(name: str, seed: int = 0) -> str:
    color = NAVY_SHADES[seed % len(NAVY_SHADES)]
    text = initials(name)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200" viewBox="0 0 200 200">
<rect width="200" height="200" rx="32" fill="{color}" />
<circle cx="100" cy="100" r="78" fill="#E6ECF8" opacity="0.12" />
<text x="100" y="118" font-family="Noto Sans, sans-serif" font-size="68" fill="#F5F7FB"
  text-anchor="middle" font-weight="600">{text}</text>
</svg>"""
