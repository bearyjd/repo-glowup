#!/usr/bin/env python3
"""Generate on-brand hero/social SVG art for a repository.

Dependency-free (stdlib only). Emits three SVGs into the output directory:
  banner.svg        dark theme hero (README, dark mode)
  banner-light.svg  light theme hero (README, light mode)
  social-preview.svg  2:1 GitHub social card (rasterize -> PNG/JPG separately)

The motif is an isometric stack of "layers" (a tower) in a palette ramp with a
bright crown — generic enough for any project, evocative for layered systems
(container images, build pipelines, package stacks).

Usage:
  gen_branding.py --name NAME [--palette ocean] [--style tower] [--eyebrow ...]
                  [--tagline ...] [--subline ...] [--footnote ...] [--outdir docs/assets]
  gen_branding.py --config branding.json     # same keys as the flags

CLI flags override values from --config.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import unicodedata
from typing import NamedTuple

# --- palette presets: 6 base colours bottom->top; the 6th doubles as the crown.
PALETTES: dict[str, list[str]] = {
    "ocean":   ["#143A6B", "#1E50A2", "#1D74C8", "#1D99F3", "#28B8E6", "#76B900"],
    "ember":   ["#4A1709", "#7A2A11", "#A8431B", "#D86A24", "#F0942E", "#FFC44C"],
    "violet":  ["#241A57", "#392A86", "#553CBE", "#7C5CE0", "#A586F2", "#22D3EE"],
    "forest":  ["#0E3B33", "#115E4D", "#178F6B", "#20B886", "#3FD49E", "#A3E635"],
    "slate":   ["#1E2430", "#2A3340", "#3A4658", "#4E5B72", "#6E7C96", "#E2E8F0"],
    "crimson": ["#3A0F1C", "#5E1730", "#8A2347", "#C03060", "#E85C86", "#FBBF24"],
}

# --- layout styles: "tower" is the original left-tower/left-text layout (default,
# byte-identical to pre-style output). "centered" keeps the same text-size/avail-width
# budget (so SKILL.md's social-card char limits stay valid for every style) but
# centers the tower above the text instead of beside it.
STYLES: tuple[str, ...] = ("tower", "centered")

FONT = "Cantarell, 'Segoe UI', 'Noto Sans', sans-serif"
MONO = "'Fira Code', 'DejaVu Sans Mono', ui-monospace, monospace"

# Social card text geometry. SKILL.md's tagline/subline limits are derived from these
# (see social_text_limits and the SKILL.md limit test).
SIZE_FLOOR = 0.6          # fit() never shrinks below this fraction of size_max
CARD_RIGHT = 1240         # right edge of text on the social card and banner
SOCIAL_TX = 588           # social card text left edge
SOCIAL_FIELDS = {         # field -> (size_max, char-width factor)
    "tagline": (30, 0.50),
    "subline": (25, 0.62),
}


TEXT_KEYS = ("name", "eyebrow", "tagline", "subline", "footnote")
_RAMP_RE = re.compile(r"^#?(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")


def _hex(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _clamp(x: float) -> int:
    return max(0, min(255, int(round(x))))


def _rgb(r: float, g: float, b: float) -> str:
    return f"#{_clamp(r):02X}{_clamp(g):02X}{_clamp(b):02X}"


def lighten(h: str, f: float) -> str:
    r, g, b = _hex(h)
    return _rgb(r + (255 - r) * f, g + (255 - g) * f, b + (255 - b) * f)


def darken(h: str, f: float) -> str:
    r, g, b = _hex(h)
    return _rgb(r * (1 - f), g * (1 - f), b * (1 - f))


def parse_ramp(value) -> list[str]:
    """Validate a ramp (comma string or list) -> six '#RRGGBB' colours; ValueError if bad."""
    if isinstance(value, str):
        items = value.split(",")
    elif isinstance(value, (list, tuple)):
        items = [str(c) for c in value]
    else:
        raise ValueError("ramp must be a comma-separated string or a list of 6 hex colours")
    items = [c.strip() for c in items]
    if len(items) != 6:
        raise ValueError(f"ramp needs exactly 6 hex colours, got {len(items)}")
    for c in items:
        if not _RAMP_RE.match(c):
            raise ValueError(f"invalid ramp colour {c!r} (expected #RGB or #RRGGBB)")
    return [_rgb(*_hex(c)) for c in items]


def coerce_text(cfg: dict) -> dict:
    """Copy of cfg with the text keys as str (None/missing -> '')."""
    return {**cfg, **{k: "" if cfg.get(k) is None else str(cfg[k]) for k in TEXT_KEYS}}


def esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&#39;"))


def _char_width(ch: str) -> int:
    """Display cells for one code point: 0 combining/format, 2 wide/fullwidth, else 1."""
    if unicodedata.combining(ch) or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def display_width(text: str) -> int:
    """Width of `text` in character cells, so CJK and emoji count double."""
    return sum(_char_width(ch) for ch in text)


def fit(size_max: float, avail: float, text: str, factor: float = 0.56,
        size_min: float | None = None, spacing: float = 0.0) -> float:
    """Shrink a font size so `text` fits within `avail` px (rough advance model).

    `spacing` is letter-spacing as a fraction of font size; never goes below
    `size_min` (default SIZE_FLOOR of size_max) -- use truncate() for what still overflows.
    """
    if size_min is None:
        size_min = size_max * SIZE_FLOOR
    if not text:
        return size_max
    need = display_width(text) * (factor + spacing)
    return max(size_min, min(size_max, avail / need)) if need else size_max


def truncate(text: str, avail: float, size: float, factor: float = 0.56,
             spacing: float = 0.0) -> str:
    """Cut `text` with a trailing '\u2026' so it fits `avail` px at `size`.

    Width is measured in display cells (see display_width), so CJK/emoji count double.
    """
    per = size * (factor + spacing)
    # epsilon: fit() shrinks text to exactly `avail`, and float error must not cost a cell
    n = int(avail / per + 1e-6) if per else display_width(text)
    if display_width(text) <= n:
        return text
    out, used = "", 0
    for ch in text:
        w = _char_width(ch)
        if used + w > n - 1:
            break
        out, used = out + ch, used + w
    return out + "\u2026"


def fit_text(text: str, size_max: float, avail: float, factor: float = 0.56,
             spacing: float = 0.0) -> tuple[float, str]:
    """(font size, escaped text) shrunk to fit and truncated if the floor is not enough."""
    size = fit(size_max, avail, text, factor, spacing=spacing)
    return size, esc(truncate(text, avail, size, factor, spacing))


def social_text_limits(field: str) -> tuple[int, int]:
    """(chars at full size, chars where the ellipsis starts) for a social-card field."""
    size_max, factor = SOCIAL_FIELDS[field]
    avail = CARD_RIGHT - SOCIAL_TX
    return (int(avail / (size_max * factor) + 1e-6),
            int(avail / (size_max * SIZE_FLOOR * factor) + 1e-6))


class Geo(NamedTuple):
    cx: int
    w: int
    h: int
    t: int
    gap: int
    bottom_cy: int


def _slab(cx, cy, w, h, t, base) -> str:
    ct, cl, cr = lighten(base, 0.18), base, darken(base, 0.30)
    top = f"{cx},{cy-h} {cx+w},{cy} {cx},{cy+h} {cx-w},{cy}"
    left = f"{cx-w},{cy} {cx},{cy+h} {cx},{cy+h+t} {cx-w},{cy+t}"
    right = f"{cx+w},{cy} {cx},{cy+h} {cx},{cy+h+t} {cx+w},{cy+t}"
    return (f'    <polygon points="{left}" fill="{cl}"/>\n'
            f'    <polygon points="{right}" fill="{cr}"/>\n'
            f'    <polygon points="{top}" fill="{ct}"/>\n')


def _tower(g: Geo, ramp: list[str]) -> str:
    step = g.t + g.gap
    out = "".join(_slab(g.cx, g.bottom_cy - i * step, g.w, g.h, g.t, base)
                  for i, base in enumerate(ramp))
    cy = g.bottom_cy - (len(ramp) - 1) * step
    rim = lighten(ramp[-1], 0.35)
    out += (f'    <polygon points="{g.cx},{cy-g.h} {g.cx+g.w},{cy} {g.cx},{cy+g.h} '
            f'{g.cx-g.w},{cy}" fill="none" stroke="{rim}" stroke-width="2" opacity="0.9"/>\n')
    return out


def build(kind: str, theme: str, cfg: dict, ramp: list[str], style: str = "tower") -> str:
    accent = ramp[3]
    crown = ramp[5]
    cfg = coerce_text(cfg)
    centered = style == "centered"

    if theme == "dark":
        bg0, bg1, bg2 = "#0E1426", "#0A0E1C", "#070910"
        c_word, c_tag, c_sub, c_foot = "#F4F7FF", "#AEB9D6", "#6E7A9C", "#52607F"
        c_eye = lighten(accent, 0.40)
        c_div = accent
        dots = lighten(accent, 0.55)
    else:
        bg0, bg1, bg2 = "#FAFCFF", "#EFF3FA", "#E8EEF7"
        c_word, c_tag, c_sub, c_foot = "#10182B", "#44516B", "#7C8AA6", "#94A0B8"
        c_eye = darken(accent, 0.05)
        c_div = accent
        dots = darken(accent, 0.10)

    if kind == "social":
        W, H, rx = 1280, 640, 0
        # avail is a text-fit budget, not a literal pixel span, so "centered" reuses it
        # unchanged -- that's what keeps SKILL.md's social-card char limits style-agnostic.
        tx = SOCIAL_TX
        avail = CARD_RIGHT - tx
        ws, name = fit_text(cfg["name"], 84, avail)
        ts, tagline = fit_text(cfg["tagline"], SOCIAL_FIELDS["tagline"][0], avail,
                               SOCIAL_FIELDS["tagline"][1])
        es, eyebrow = fit_text(cfg["eyebrow"], 24, avail, 0.62, 0.25)
        ss, subline = fit_text(cfg["subline"], SOCIAL_FIELDS["subline"][0], avail,
                               SOCIAL_FIELDS["subline"][1])
        fs, footnote = fit_text(cfg["footnote"], 22, avail)
        if centered:
            g = Geo(cx=640, w=90, h=36, t=18, gap=6, bottom_cy=210)
            cx = g.cx
            body = (
                f'  <text x="{cx}" y="374" text-anchor="middle" font-family="{MONO}" '
                f'font-size="{es:g}" letter-spacing="{es/4:g}" fill="{c_eye}">{eyebrow}</text>\n'
                f'  <text x="{cx}" y="464" text-anchor="middle" font-family="{FONT}" '
                f'font-weight="800" font-size="{ws:.0f}" fill="{c_word}">{name}</text>\n'
                f'  <text x="{cx}" y="520" text-anchor="middle" font-family="{FONT}" '
                f'font-size="{ts:.0f}" fill="{c_tag}">{tagline}</text>\n'
                f'  <text x="{cx}" y="566" text-anchor="middle" font-family="{MONO}" '
                f'font-size="{ss:.0f}" fill="{c_sub}">{subline}</text>\n'
                f'  <text x="{cx}" y="606" text-anchor="middle" font-family="{FONT}" '
                f'font-size="{fs:.0f}" fill="{c_foot}">{footnote}</text>\n'
            )
        else:
            g = Geo(cx=352, w=165, h=82, t=40, gap=16, bottom_cy=476)
            body = (
                f'  <text x="{tx}" y="236" font-family="{MONO}" font-size="{es:g}" '
                f'letter-spacing="{es/4:g}" fill="{c_eye}">{eyebrow}</text>\n'
                f'  <text x="{tx}" y="322" font-family="{FONT}" font-weight="800" '
                f'font-size="{ws:.0f}" fill="{c_word}">{name}</text>\n'
                f'  <text x="{tx}" y="374" font-family="{FONT}" font-size="{ts:.0f}" '
                f'fill="{c_tag}">{tagline}</text>\n'
                f'  <rect x="{tx}" y="402" width="{avail}" height="2" rx="1" '
                f'fill="{c_div}" opacity="0.40"/>\n'
                f'  <text x="{tx}" y="446" font-family="{MONO}" font-size="{ss:.0f}" '
                f'fill="{c_sub}">{subline}</text>\n'
                f'  <text x="{tx}" y="486" font-family="{FONT}" font-size="{fs:.0f}" '
                f'fill="{c_foot}">{footnote}</text>\n'
            )
    else:  # banner
        W, H, rx = 1280, 340, 24
        tx = 300
        avail = CARD_RIGHT - tx
        ws, name = fit_text(cfg["name"], 78, avail)
        ts, tagline = fit_text(cfg["tagline"], 27, avail, 0.50)
        es, eyebrow = fit_text(cfg["eyebrow"], 20, avail, 0.62, 0.25)
        ss, subline = fit_text(cfg["subline"], 22, avail, 0.62)
        if centered:
            g = Geo(cx=640, w=36, h=16, t=8, gap=4, bottom_cy=90)
            cx = g.cx
            body = (
                f'  <text x="{cx}" y="170" text-anchor="middle" font-family="{MONO}" '
                f'font-size="{es:g}" letter-spacing="{es/4:g}" fill="{c_eye}">{eyebrow}</text>\n'
                f'  <text x="{cx}" y="244" text-anchor="middle" font-family="{FONT}" '
                f'font-weight="800" font-size="{ws:.0f}" fill="{c_word}">{name}</text>\n'
                f'  <text x="{cx}" y="288" text-anchor="middle" font-family="{FONT}" '
                f'font-size="{ts:.0f}" fill="{c_tag}">{tagline}</text>\n'
                f'  <text x="{cx}" y="324" text-anchor="middle" font-family="{MONO}" '
                f'font-size="{ss:.0f}" fill="{c_sub}">{subline}</text>\n'
            )
        else:
            g = Geo(cx=150, w=70, h=35, t=18, gap=8, bottom_cy=250)
            body = (
                f'  <text x="{tx}" y="128" font-family="{MONO}" font-size="{es:g}" '
                f'letter-spacing="{es/4:g}" fill="{c_eye}">{eyebrow}</text>\n'
                f'  <text x="{tx}" y="206" font-family="{FONT}" font-weight="800" '
                f'font-size="{ws:.0f}" fill="{c_word}">{name}</text>\n'
                f'  <text x="{tx}" y="252" font-family="{FONT}" font-size="{ts:.0f}" '
                f'fill="{c_tag}">{tagline}</text>\n'
                f'  <text x="{tx}" y="290" font-family="{MONO}" font-size="{ss:.0f}" '
                f'fill="{c_sub}">{subline}</text>\n'
            )

    # background depth: glows (dark) or a grounding shadow (light)
    if theme == "dark":
        depth = (
            f'    <circle cx="{g.cx}" cy="{g.bottom_cy-150}" r="{int(H*0.9)}" '
            f'fill="url(#glowA)"/>\n'
            f'    <circle cx="{g.cx}" cy="{g.bottom_cy-(len(ramp)-1)*(g.t+g.gap)-g.h}" '
            f'r="{int(H*0.45)}" fill="url(#glowB)"/>\n'
        )
    else:
        depth = (f'    <ellipse cx="{g.cx}" cy="{g.bottom_cy+g.h+10}" '
                 f'rx="{int(g.w*1.6)}" ry="{max(12,int(g.h*0.45))}" '
                 f'fill="#1D3A6B" opacity="0.12"/>\n')

    glow_defs = (
        f'    <radialGradient id="glowA" cx="0.5" cy="0.5" r="0.5">'
        f'<stop offset="0" stop-color="{accent}" stop-opacity="0.42"/>'
        f'<stop offset="1" stop-color="{accent}" stop-opacity="0"/></radialGradient>\n'
        f'    <radialGradient id="glowB" cx="0.5" cy="0.5" r="0.5">'
        f'<stop offset="0" stop-color="{crown}" stop-opacity="0.5"/>'
        f'<stop offset="1" stop-color="{crown}" stop-opacity="0"/></radialGradient>\n'
        if theme == "dark" else ""
    )
    clip = (f'  <clipPath id="r"><rect width="{W}" height="{H}" rx="{rx}"/></clipPath>\n'
            if rx else "")
    g_open = '<g clip-path="url(#r)">' if rx else "<g>"
    label = esc(f'{cfg["name"]} — {cfg["tagline"]}'.rstrip(" —"))

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'width="{W}" height="{H}" role="img" aria-label="{label}">\n'
        f'  <defs>\n'
        f'    <linearGradient id="bg" x1="0" y1="0" x2="0.3" y2="1">'
        f'<stop offset="0" stop-color="{bg0}"/>'
        f'<stop offset="0.55" stop-color="{bg1}"/>'
        f'<stop offset="1" stop-color="{bg2}"/></linearGradient>\n'
        f'{glow_defs}'
        f'    <pattern id="dots" width="34" height="34" patternUnits="userSpaceOnUse">'
        f'<circle cx="2" cy="2" r="1.4" fill="{dots}" opacity="0.05"/></pattern>\n'
        f'  </defs>\n'
        f'{clip}  {g_open}\n'
        f'    <rect width="{W}" height="{H}" fill="url(#bg)"/>\n'
        f'    <rect width="{W}" height="{H}" fill="url(#dots)"/>\n'
        f'{depth}'
        f'{_tower(g, ramp)}'
        f'{body}'
        f'  </g>\n'
        f'</svg>\n'
    )


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", help="JSON file with any of the keys below")
    p.add_argument("--name")
    p.add_argument("--eyebrow", default=None)
    p.add_argument("--tagline", default=None)
    p.add_argument("--subline", default=None)
    p.add_argument("--footnote", default=None)
    p.add_argument("--palette", default=None,
                   help=f"one of: {', '.join(PALETTES)} (or pass 6 hex via --ramp)")
    p.add_argument("--ramp", default=None,
                   help="comma-separated 6 hex colours bottom->top (overrides --palette)")
    p.add_argument("--style", default=None, help=f"one of: {', '.join(STYLES)}")
    p.add_argument("--outdir", default=None)
    args = p.parse_args()

    cfg: dict = {"palette": "ocean", "outdir": "docs/assets", "style": "tower"}
    if args.config:
        with open(args.config, encoding="utf-8") as f:
            cfg.update(json.load(f))
    for k in ("name", "eyebrow", "tagline", "subline", "footnote", "palette", "outdir",
              "ramp", "style"):
        v = getattr(args, k)
        if v is not None:
            cfg[k] = v

    if not cfg.get("name"):
        p.error("a repo name is required (--name or \"name\" in --config)")

    cfg = coerce_text(cfg)
    if cfg.get("ramp") is not None:
        try:
            ramp = parse_ramp(cfg["ramp"])
        except ValueError as e:
            p.error(f"--ramp/\"ramp\": {e}")
    else:
        ramp = PALETTES.get(str(cfg["palette"]))
        if not ramp:
            p.error(f"unknown palette {cfg['palette']!r}; choices: {', '.join(PALETTES)}")

    style = str(cfg.get("style")) if cfg.get("style") is not None else "tower"
    if style not in STYLES:
        p.error(f"unknown style {style!r}; choices: {', '.join(STYLES)}")

    outdir = cfg["outdir"]
    os.makedirs(outdir, exist_ok=True)
    outputs = {
        "banner.svg": build("banner", "dark", cfg, ramp, style),
        "banner-light.svg": build("banner", "light", cfg, ramp, style),
        "social-preview.svg": build("social", "dark", cfg, ramp, style),
    }
    for fname, svg in outputs.items():
        path = os.path.join(outdir, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
