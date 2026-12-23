#!/usr/bin/env python3
"""Build the Vehicles and Projects cards of the org profile.

Vehicles: one card per vehicle, drawn in the water (surface craft on the
waterline, the rest below it), from the icons in profile/assets/vehicles/.
Projects: one card per repo, like GitHub's pinned-repo cards, with the
project logo from profile/assets/projects/. The language and star count are
read from the GitHub API, so run it with network access; they do not update
on their own, so run it again when they change.

Each card is drawn twice, for GitHub's light and dark themes. The cards go in
profile/assets/{vehicles,projects}/cards/, and the README markup goes between
the <!-- cards:start --> and <!-- cards:end --> markers of every
profile/README*.md that has them.

    python3 tools/profile/build_cards.py
"""
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "profile"
ASSETS = PROFILE / "assets"
ORG = "dsor-isr"
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"

THEMES = {  # GitHub's own colours
    "light": dict(fg="#1f2328", muted="#59636e", border="#d1d9e0", link="#0969da",
                  sky=("#f7fbff", "#e7f1fb"), sea=("#bcd8f3", "#8fbbe6"), wave="#ffffff"),
    "dark": dict(fg="#f0f6fc", muted="#9198a1", border="#3d444d", link="#4493f8",
                 sky=("#121a26", "#15243a"), sea=("#0f3a63", "#0a2440"), wave="#5b8fc4"),
}

# Vehicles: icons are (file, x, top) in card units; x=None centres the icon.
# Surface craft sit with their hull at the waterline, the rest are below it.
VEHICLES = [
    ("medusa", "Medusa", "Autonomous surface/underwater test-bed", 1.0, [
        ("medusa-red", 10, 124),      # diving, just under the surface
        ("medusa-black", 78, 103),    # at the surface
        ("medusa-yellow", 146, 146),  # diving deeper
    ]),
    ("bluerov", "BlueROV2", "Semi-autonomous underwater observation", 1.55, [("bluerov", None, 126)]),
    ("delfim", "DELFIM", "Autonomous coastal survey", 2.0, [("delfim", None, 56)]),
    ("magicelectric", "Magic Electric", "Autonomous oceanic survey", 2.0, [("magicelectric", None, 57)]),
]

# Projects: repo, name, description, logo (light theme, dark theme), tile colour
PROJECTS = [
    ("farol2", "FAROL 2", "Guidance, navigation and control for all our vehicles, on ROS 2.",
     ("farol.svg", "farol.svg"), "#D94D46"),
    ("polar", "POLAR", "Browser-based ground control station.",
     ("polar-on-light.svg", "polar-on-dark.svg"), "#4a90d9"),
    ("Farol-Isaac", "Farol-Isaac", "Isaac Sim simulator for our vehicles, and the tooling to develop on it.",
     ("farol-isaac-on-light.svg", "farol-isaac-on-dark.svg"), "#76B900"),
]
LANG_COLOURS = {"C++": "#f34b7d", "TypeScript": "#3178c6", "Shell": "#89e051", "Python": "#3572A5",
                "JavaScript": "#f1e05a", "C": "#555555", "CMake": "#DA3434", "MATLAB": "#e16737"}

STAR = ("M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791"
        "L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"
        "m0 2.445L6.615 5.5a.75.75 0 0 1-.564.41l-3.097.45 2.24 2.184a.75.75 0 0 1 .216.664l-.528 3.084 2.769-1.456a.75.75 0 0 1 .698 0"
        "l2.77 1.456-.53-3.084a.75.75 0 0 1 .216-.664l2.24-2.183-3.096-.45a.75.75 0 0 1-.564-.41L8 2.694Z")  # Octicons star-16 (MIT)

VW, VH, WL = 220, 200, 118   # vehicle card size and waterline (5 px margin each side is the gap)
PW, PH = 300, 128            # project card size


def text_width(s, size, bold=False):
    """Rough width of s in px, erring wide so wider fallback fonts still fit."""
    w = 0
    for c in s:
        if c in "il.,:;'|!I": w += 0.28
        elif c in "fjrt ()-": w += 0.36
        elif c in "mwMW": w += 0.86
        elif c.isupper(): w += 0.66
        elif c.isdigit(): w += 0.57
        else: w += 0.56
    return w * size * (1.06 if bold else 1)


def wrap(s, size, width):
    """Break s into lines at most width wide, at spaces or after a slash."""
    lines, cur = [], ""
    for sep, word in re.findall(r"(\s*)([^\s/]+/?)", s):
        t = cur + (" " if sep and cur else "") + word
        if cur and text_width(t, size) > width:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + [cur] if cur else lines


def text(x, y, s, size, fill, weight=400, anchor="start"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}">{html.escape(s)}</text>')


def place(path, x, y, w, h):
    """Inline another SVG file at (x, y), w by h."""
    svg = path.read_text(encoding="utf-8")
    vb = re.search(r'viewBox="([^"]+)"', svg).group(1)
    inner = re.sub(r"^.*?<svg[^>]*>|</svg>\s*$", "", svg, flags=re.S)
    inner = re.sub(r"<title[^>]*>.*?</title>|<desc[^>]*>.*?</desc>", "", inner, flags=re.S)
    return f'<svg x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" viewBox="{vb}">{inner}</svg>'


def document(w, h, label, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{html.escape(label)}">'
            f'<title>{html.escape(label)}</title>{"<defs>" + defs + "</defs>" if defs else ""}{body}</svg>\n')


def vehicle_card(vehicle, c):
    key, name, kind, scale, icons = vehicle
    iw, ih = 64 * scale, 40 * scale
    art = "".join(place(ASSETS / "vehicles" / f"{f}.svg", (VW - iw) / 2 if x is None else x, top, iw, ih)
                  for f, x, top in icons)
    defs = (f'<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c["sky"][0]}"/>'
            f'<stop offset="1" stop-color="{c["sky"][1]}"/></linearGradient>'
            f'<linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c["sea"][0]}"/>'
            f'<stop offset="1" stop-color="{c["sea"][1]}"/></linearGradient>'
            f'<clipPath id="card"><rect x="5" y="4" width="{VW - 10}" height="{VH - 8}" rx="10"/></clipPath>')
    wave = f"M5 {WL} " + " ".join(f"q 7.5 {-3 if i % 2 == 0 else 3} 15 0" for i in range(14))
    body = (f'<g clip-path="url(#card)">'
            f'<rect x="5" y="4" width="{VW - 10}" height="{VH - 8}" fill="url(#sky)"/>'
            f'<rect x="5" y="{WL}" width="{VW - 10}" height="{VH - WL}" fill="url(#sea)"/>'
            + art +  # then a light wash of water over everything below the waterline
            f'<rect x="5" y="{WL}" width="{VW - 10}" height="{VH - WL}" fill="{c["sea"][0]}" opacity="0.28"/>'
            f'<path d="{wave}" fill="none" stroke="{c["wave"]}" stroke-width="1.6" opacity="0.9"/></g>'
            f'<rect x="5.5" y="4.5" width="{VW - 11}" height="{VH - 9}" rx="10" fill="none" stroke="{c["border"]}"/>'
            + text(18, 30, name, 15, c["fg"], 600)
            + "".join(text(18, 48 + i * 15, s, 12, c["muted"]) for i, s in enumerate(wrap(kind, 12, VW - 40))))
    return document(VW, VH, f"{name}: {kind}", body, defs)


def logo(files, theme, x, y, size):
    f = ASSETS / "projects" / files[0 if theme == "light" else 1]
    vb = [float(n) for n in re.search(r'viewBox="([^"]+)"', f.read_text(encoding="utf-8")).group(1).split()]
    ratio = vb[2] / vb[3]
    w, h = (size, size / ratio) if ratio >= 1 else (size * ratio, size)
    return place(f, x + (size - w) / 2, y + (size - h) / 2, w, h)


def project_card(project, info, theme, c):
    repo, name, desc, logos, tile = project
    tx = 98
    pill_x, pill_w = tx + text_width(name, 15, True) + 8, text_width("Public", 11.5) + 14
    lang, stars = info["language"], info["stars"]
    meta = ""
    if lang:
        meta += (f'<circle cx="27" cy="106" r="6" fill="{LANG_COLOURS.get(lang, "#8b949e")}"/>'
                 + text(38, 110, lang, 12, c["muted"]))
    if stars:  # like GitHub's pinned cards: no star count when there are none
        sx = 38 + (text_width(lang, 12) + 16 if lang else -17)
        meta += (f'<path d="{STAR}" transform="translate({sx:.1f} 98) scale(0.875)" fill="{c["muted"]}"/>'
                 + text(sx + 19, 110, str(stars), 12, c["muted"]))
    body = (f'<rect x="5.5" y="4.5" width="{PW - 11}" height="{PH - 9}" rx="8" fill="none" stroke="{c["border"]}"/>'
            f'<rect x="19" y="19" width="64" height="64" rx="14" fill="{tile}" fill-opacity="{0.14 if theme == "light" else 0.22}"/>'
            + logo(logos, theme, 27, 27, 48)
            + text(tx, 36, name, 15, c["link"], 600)
            + f'<rect x="{pill_x:.1f}" y="21" width="{pill_w:.1f}" height="20" rx="10" fill="none" stroke="{c["border"]}"/>'
            + text(pill_x + pill_w / 2, 35, "Public", 11.5, c["muted"], 500, "middle")
            + "".join(text(tx, 57 + i * 16, s, 12, c["muted"]) for i, s in enumerate(wrap(desc, 12, PW - tx - 18)[:3]))
            + meta)
    return document(PW, PH, f"{name}: {desc}", body)


def repo_info(repo):
    req = urllib.request.Request(f"https://api.github.com/repos/{ORG}/{repo}",
                                 headers={"User-Agent": "profile-builder", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if data.get("private"):
        sys.exit(f"{ORG}/{repo} is private: visitors could not open it")
    return {"language": data.get("language") or "", "stars": data.get("stargazers_count", 0)}


def picture(src, img_attrs):
    """Image that follows the viewer's GitHub theme."""
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{src}-dark.svg">'
            f'<img src="{src}-light.svg" {img_attrs}></picture>')


def themed_links(src, img_attrs, link):
    """Linked image that follows the viewer's GitHub theme.

    <picture> cannot be used here: the browser only switches an <img> that is a
    direct child of <picture>, so a link in between keeps the light version.
    Instead there are two links, and github.com hides the one whose address ends
    in #gh-light-mode-only or #gh-dark-mode-only for the other theme. Viewers
    that do not know this rule (such as VS Code's preview) show both.
    """
    return "".join(f'<a href="{link}#gh-{theme}-mode-only"><img src="{src}-{theme}.svg" {img_attrs}></a>'
                   for theme in ("light", "dark"))


def main():
    out_v, out_p = ASSETS / "vehicles" / "cards", ASSETS / "projects" / "cards"
    for d in (out_v, out_p):
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.svg"):
            old.unlink()

    vehicles = []
    for v in VEHICLES:
        for theme, c in THEMES.items():
            (out_v / f"{v[0]}-{theme}.svg").write_text(vehicle_card(v, c), encoding="utf-8")
        vehicles.append(picture(f"assets/vehicles/cards/{v[0]}", f'width="25%" alt="{html.escape(f"{v[1]}: {v[2]}")}"'))

    projects = []
    for p in PROJECTS:
        info = repo_info(p[0])
        print(f"{p[0]}: {info['language'] or 'no language'}, {info['stars']} stars")
        slug = p[0].lower()
        for theme, c in THEMES.items():
            (out_p / f"{slug}-{theme}.svg").write_text(project_card(p, info, theme, c), encoding="utf-8")
        projects.append(themed_links(f"assets/projects/cards/{slug}", f'width="33.33%" alt="{html.escape(p[1])}"',
                                     f"https://github.com/{ORG}/{p[0]}"))

    section = ("<!-- cards:start -->\n### Vehicles\n\n" + "".join(vehicles)
               + "\n\n### Projects\n\n" + "".join(projects) + "\n<!-- cards:end -->")
    updated = 0
    for readme in sorted(PROFILE.glob("README*.md")):
        s = readme.read_text(encoding="utf-8")
        new, n = re.subn(r"<!-- cards:start -->.*?<!-- cards:end -->", lambda m: section, s, flags=re.S)
        if n:
            readme.write_text(new, encoding="utf-8")
            updated += 1
            print("updated", readme.relative_to(ROOT))
    if not updated:
        sys.exit("no profile/README*.md has a <!-- cards:start --> ... <!-- cards:end --> block")


if __name__ == "__main__":
    main()
