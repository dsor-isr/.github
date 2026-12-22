#!/usr/bin/env python3
"""Build the Vehicles block of profile/README.md as one image per theme.

GitHub has no way to put two text columns side by side without table borders,
so the Vehicles list is drawn as an image (floated left in the README) and the
Projects list stays as text next to it. The icons come from
profile/assets/vehicles/*.svg. Writes profile/assets/vehicles-dark.svg and
profile/assets/vehicles-light.svg.

    python3 tools/profile/build_vehicles.py
"""
import html
import re
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[2] / "profile" / "assets"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
THEMES = {"dark": ("#f0f6fc", "#9198a1"), "light": ("#1f2328", "#59636e")}

# (icons, name, description)
VEHICLES = [
    (["medusa-red", "medusa-yellow", "medusa-black"], "Medusa", "AUVs"),
    (["bluerov"], "BlueROV2", "fully actuated underwater vehicle"),
    (["delfim"], "DELFIM", "autonomous catamaran"),
    (["magicelectric"], "MagicElectric", "autonomous surface vehicle"),
]

WIDTH, PAD_RIGHT = 460, 24          # padding keeps the floated image off the text beside it
TITLE_H, ROW_H, ICON_H = 30, 34, 28
ICON_W = 64 * ICON_H / 40


def icon(name, x, y):
    svg = (ASSETS / "vehicles" / f"{name}.svg").read_text(encoding="utf-8")
    inner = re.sub(r"^.*?<svg[^>]*>|</svg>\s*$", "", svg, flags=re.S)
    inner = re.sub(r"<title>.*?</title>", "", inner, flags=re.S)
    return f'<svg x="{x:.1f}" y="{y}" width="{ICON_W:.1f}" height="{ICON_H}" viewBox="0 0 64 40">{inner}</svg>'


def build(fg, muted):
    height = TITLE_H + ROW_H * len(VEHICLES)
    parts = [f'<text x="0" y="20" font-family="{FONT}" font-size="16" font-weight="600" fill="{fg}">Vehicles</text>']
    for i, (icons, name, desc) in enumerate(VEHICLES):
        y = TITLE_H + ROW_H * i
        for j, ic in enumerate(icons):
            parts.append(icon(ic, j * (ICON_W + 2), y))
        tx = len(icons) * (ICON_W + 2) + 8
        parts.append(
            f'<text x="{tx:.1f}" y="{y + 19}" font-family="{FONT}" font-size="16" fill="{muted}">'
            f'<tspan font-weight="600" fill="{fg}">{html.escape(name)}</tspan> · {html.escape(desc)}</text>')
    label = "Vehicles: " + "; ".join(f"{n}, {d}" for _, n, d in VEHICLES)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH + PAD_RIGHT}" height="{height}" '
            f'viewBox="0 0 {WIDTH + PAD_RIGHT} {height}" role="img" aria-label="{html.escape(label)}">'
            f'<title>{html.escape(label)}</title>' + "".join(parts) + "</svg>\n")


if __name__ == "__main__":
    for theme, (fg, muted) in THEMES.items():
        out = ASSETS / f"vehicles-{theme}.svg"
        out.write_text(build(fg, muted), encoding="utf-8")
        print("wrote", out)
