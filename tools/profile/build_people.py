#!/usr/bin/env python3
"""Build the People section of profile/README.md from people.tsv.

Each person becomes one small SVG card (round photo, name underneath) in
profile/assets/people/cards/, with the photo embedded, so the photo and the
name always stay together when GitHub wraps the row. The README is updated
between the <!-- people:start --> and <!-- people:end --> markers.

Needs Python 3 and ImageMagick (magick or convert). GitHub avatars are
downloaded, so run it with network access:

    python3 tools/profile/build_people.py
"""
import base64
import html
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILE = ROOT / "profile"
README = PROFILE / "README.md"
CARDS = PROFILE / "assets" / "people" / "cards"
PEOPLE = Path(__file__).resolve().with_name("people.tsv")

GROUPS = [("current", "Current"), ("prof", "Professors"), ("past", "Past")]
FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
LINK = "#2f81f7"   # readable on both GitHub themes
MUTED = "#8b949e"
W, H, R = 88, 100, 30


def slug(name):
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")


def read_people():
    people = []
    for line in PEOPLE.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        group, name, github, photo, link = (line.split("\t") + [""] * 4)[:5]
        people.append(dict(group=group, name=name, github=github, photo=photo, link=link))
    return people


def imagemagick():
    for tool in ("magick", "convert"):
        if shutil.which(tool):
            return tool
    sys.exit("ImageMagick not found (need magick or convert)")


def avatar_jpeg(person, tool):
    if person["photo"]:
        data = (PROFILE / person["photo"]).read_bytes()
    elif person["github"]:
        url = f"https://github.com/{person['github']}.png?size=160"
        req = urllib.request.Request(url, headers={"User-Agent": "profile-builder"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = resp.read()
    else:
        return None
    cmd = [tool, "-", "-background", "white", "-flatten", "-strip",
           "-resize", "120x120^", "-gravity", "center", "-extent", "120x120",
           "-quality", "82", "jpg:-"]
    return subprocess.run(cmd, input=data, capture_output=True, check=True).stdout


def card_svg(person, jpeg):
    name = person["name"]
    first, _, rest = name.partition(" ")
    linked = bool(person["github"] or person["link"])
    color = LINK if linked else MUTED
    cx, cy = W / 2, R + 4
    if jpeg:
        b64 = base64.b64encode(jpeg).decode()
        face = (f'<clipPath id="c"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>'
                f'<image x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" clip-path="url(#c)" '
                f'preserveAspectRatio="xMidYMid slice" href="data:image/jpeg;base64,{b64}" '
                f'xlink:href="data:image/jpeg;base64,{b64}"/>')
    else:
        initials = "".join(w[0] for w in name.split()[:2]).upper()
        face = (f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{MUTED}" fill-opacity="0.2"/>'
                f'<text x="{cx}" y="{cy + 7}" text-anchor="middle" font-family="{FONT}" '
                f'font-size="20" font-weight="600" fill="{MUTED}">{html.escape(initials)}</text>')
    lines = [first] + ([rest] if rest else [])
    text = "".join(
        f'<text x="{cx}" y="{81 + 14 * i}" text-anchor="middle" font-family="{FONT}" '
        f'font-size="12" fill="{color}">{html.escape(t)}</text>' for i, t in enumerate(lines))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(name)}">'
            f'<title>{html.escape(name)}</title>{face}'
            f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{MUTED}" stroke-opacity="0.4"/>'
            f'{text}</svg>\n')


DIVIDER = (f'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="{H}" viewBox="0 0 20 {H}">'
           f'<rect x="9" y="10" width="2" height="76" rx="1" fill="{MUTED}" fill-opacity="0.6"/></svg>\n')


def card_html(person):
    img = (f'<img src="assets/people/cards/{slug(person["name"])}.svg" width="{W}" height="{H}" '
           f'alt="{html.escape(person["name"])}">')
    href = f"https://github.com/{person['github']}" if person["github"] else person["link"]
    return f'<a href="{href}">{img}</a>' if href else img


def main():
    tool = imagemagick()
    people = read_people()
    CARDS.mkdir(parents=True, exist_ok=True)
    keep = {"_divider.svg"}
    for p in people:
        out = CARDS / f"{slug(p['name'])}.svg"
        out.write_text(card_svg(p, avatar_jpeg(p, tool)), encoding="utf-8")
        keep.add(out.name)
        print("card", out.relative_to(ROOT))
    (CARDS / "_divider.svg").write_text(DIVIDER, encoding="utf-8")
    for stale in CARDS.glob("*.svg"):
        if stale.name not in keep:
            stale.unlink()
            print("removed", stale.relative_to(ROOT))

    def row(group):
        members = [p for p in people if p["group"] == group]
        if group in ("prof", "past"):
            members.sort(key=lambda p: p["name"].casefold())
        return [card_html(p) for p in members]

    blocks = []
    for group, label in GROUPS:
        cards = row(group)
        if group == "current":
            divider = f'<img src="assets/people/cards/_divider.svg" width="20" height="{H}" alt="">'
            cards += [divider] + row("tech")
        blocks.append(f"<p>\n<b>{label}</b><br>\n" + "\n".join(cards) + "\n</p>")
    section = "<!-- people:start -->\n" + "\n\n".join(blocks) + "\n<!-- people:end -->"

    readme = README.read_text(encoding="utf-8")
    updated, n = re.subn(r"<!-- people:start -->.*?<!-- people:end -->", lambda m: section, readme, flags=re.S)
    if n != 1:
        sys.exit("README.md needs exactly one <!-- people:start --> ... <!-- people:end --> block")
    README.write_text(updated, encoding="utf-8")
    print("updated", README.relative_to(ROOT))


if __name__ == "__main__":
    main()
