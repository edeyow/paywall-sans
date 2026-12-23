#!/usr/bin/env python3
"""
Build script for Paywall Sans — an OpenType COLRv0/CPAL + GSUB color font
with a built-in word-counter state machine that paywalls and redacts text
mid-sentence with zero JavaScript.

Usage:
    uv run --with fonttools --with brotli --with uharfbuzz python build.py
"""

from __future__ import annotations

import math
import shutil
import urllib.request
from pathlib import Path

from fontTools import ttLib
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables._g_l_y_f import Glyph, GlyphComponent
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
DOCS_DIR = ROOT / "docs"
CACHE_DIR = ROOT / ".cache"

LOCAL_BASE_FONT = ROOT.parent / "_base-fonts" / "Geist-Variable.ttf"
LOCAL_BASE_OFL = ROOT.parent / "_base-fonts" / "Geist-OFL.txt"

REMOTE_BASE_FONT_URL = (
    "https://raw.githubusercontent.com/google/fonts/main/ofl/geist/Geist%5Bwght%5D.ttf"
)
REMOTE_BASE_OFL_URL = (
    "https://raw.githubusercontent.com/google/fonts/main/ofl/geist/OFL.txt"
)

FONT_FAMILY = "Paywall Sans"
FONT_SUBFAMILY = "Regular"
FONT_FULL_NAME = "Paywall Sans"
FONT_PS_NAME = "PaywallSans-Regular"
FONT_VERSION = "Version 1.000"
FONT_REPO_URL = "https://github.com/edeyow/paywall-sans"

# Editorial symbols & punctuation beyond printable ASCII
EXTRA_EDITORIAL_CODEPOINTS = [
    0x2018,  # ‘
    0x2019,  # ’
    0x201C,  # “
    0x201D,  # ”
    0x2013,  # –
    0x2014,  # —
    0x2026,  # …
    0x2022,  # •
    0x00A3,  # £
    0x20AC,  # €
    0x00A5,  # ¥
    0x00A2,  # ¢
    0x00A9,  # ©
    0x00AE,  # ®
    0x2122,  # ™
    0x00B7,  # ·
    0x00B0,  # °
    0x00D7,  # ×
    0x00F7,  # ÷
    0x00A7,  # §
    0x00AB,  # «
    0x00BB,  # »
    0x00A1,  # ¡
    0x00BF,  # ¿
]


def ensure_base_files() -> tuple[Path, Path]:
    """Return paths to Geist-Variable.ttf and OFL.txt, downloading if needed."""
    font_path = LOCAL_BASE_FONT
    if not font_path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        font_path = CACHE_DIR / "Geist-Variable.ttf"
        if not font_path.exists():
            print(f"Downloading Geist variable font from {REMOTE_BASE_FONT_URL} ...")
            urllib.request.urlretrieve(REMOTE_BASE_FONT_URL, font_path)

    ofl_path = LOCAL_BASE_OFL
    if not ofl_path.exists():
        if (ROOT / "OFL.txt").exists():
            ofl_path = ROOT / "OFL.txt"
        else:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            ofl_path = CACHE_DIR / "OFL.txt"
            if not ofl_path.exists():
                print(f"Downloading OFL.txt from {REMOTE_BASE_OFL_URL} ...")
                urllib.request.urlretrieve(REMOTE_BASE_OFL_URL, ofl_path)

    return font_path, ofl_path


# ---------------------------------------------------------------------------
# Vector drawing helpers (TrueType quadratic / polygonal paths)
# TrueType winding: clockwise = filled ink, counter-clockwise = hole/cutout.
# ---------------------------------------------------------------------------

def _ensure_winding(pts: list[tuple[int, int]], clockwise: bool) -> list[tuple[int, int]]:
    """Ensure polygon point order matches desired TrueType winding."""
    area2 = 0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += (x1 * y2) - (x2 * y1)
    # Positive shoelace area = CCW in standard y-up coordinates; negative = CW.
    is_cw = area2 < 0
    if is_cw != clockwise:
        return list(reversed(pts))
    return pts


def rounded_rect_points(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    r: float,
    steps: int = 8,
    clockwise: bool = True,
) -> list[tuple[int, int]]:
    """Generate smooth rounded rectangle contour points."""
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if r == 0:
        pts = [
            (round(x0), round(y0)),
            (round(x0), round(y1)),
            (round(x1), round(y1)),
            (round(x1), round(y0)),
        ]
        return _ensure_winding(pts, clockwise)

    corners = [
        # (cx, cy, start_deg, end_deg) walking clockwise
        (x0 + r, y1 - r, 180.0, 90.0),   # top-left
        (x1 - r, y1 - r, 90.0, 0.0),     # top-right
        (x1 - r, y0 + r, 0.0, -90.0),    # bottom-right
        (x0 + r, y0 + r, -90.0, -180.0), # bottom-left
    ]
    pts: list[tuple[int, int]] = []
    for cx, cy, a0, a1 in corners:
        for i in range(steps + 1):
            t = i / steps
            ang = math.radians(a0 + (a1 - a0) * t)
            pt = (round(cx + r * math.cos(ang)), round(cy + r * math.sin(ang)))
            if not pts or pts[-1] != pt:
                pts.append(pt)
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return _ensure_winding(pts, clockwise)


def circle_points(
    cx: float, cy: float, r: float, steps: int = 20, clockwise: bool = True
) -> list[tuple[int, int]]:
    pts: list[tuple[int, int]] = []
    for i in range(steps):
        ang = 2.0 * math.pi * i / steps
        pt = (round(cx + r * math.cos(ang)), round(cy + r * math.sin(ang)))
        if not pts or pts[-1] != pt:
            pts.append(pt)
    return _ensure_winding(pts, clockwise)


def draw_contours_to_glyph(contours: list[list[tuple[int, int]]]) -> Glyph:
    pen = TTGlyphPen(None)
    for pts in contours:
        if len(pts) < 3:
            continue
        pen.moveTo(pts[0])
        for pt in pts[1:]:
            pen.lineTo(pt)
        pen.closePath()
    return pen.glyph()


def make_composite_glyph(base_name: str, glyf_table) -> Glyph:
    """Create a 1-component TrueType composite referencing base_name."""
    base_glyph = glyf_table[base_name]
    if base_glyph.numberOfContours == 0:
        return Glyph()
    g = Glyph()
    g.numberOfContours = -1
    comp = GlyphComponent()
    comp.glyphName = base_name
    comp.x = 0
    comp.y = 0
    comp.flags = 0x0004  # ROUND_XY_TO_GRID
    g.components = [comp]
    return g


def build_padlock_contours(
    x_left: float, y_center: float
) -> tuple[list[list[tuple[int, int]]], float]:
    """
    Build crisp editorial padlock contours (shackle + body + keyhole cutout).
    Returns (contours, width).
    """
    width = 330.0
    x_right = x_left + width
    cx = (x_left + x_right) / 2.0

    # Body: 330w x 240h (optically centered on y_center)
    body_y0 = y_center - 210.0
    body_y1 = y_center + 30.0
    body_outer = rounded_rect_points(
        x_left, body_y0, x_right, body_y1, r=42.0, steps=6, clockwise=True
    )

    # Keyhole cutout (CCW hole inside body)
    kh_cy = body_y0 + 138.0
    kh_r = 34.0
    # Combine keyhole circle + stem into one clean CCW contour
    kh_pts: list[tuple[int, int]] = []
    # Arc from -65 deg CCW around top to 245 deg
    steps = 14
    a_start = math.radians(-62.0)
    a_end = math.radians(242.0)
    for i in range(steps + 1):
        ang = a_start + (a_end - a_start) * (i / steps)
        kh_pts.append((round(cx + kh_r * math.cos(ang)), round(kh_cy + kh_r * math.sin(ang))))
    stem_bot = round(body_y0 + 48.0)
    kh_pts.append((round(cx - 22.0), stem_bot))
    kh_pts.append((round(cx + 22.0), stem_bot))
    keyhole_hole = _ensure_winding(kh_pts, clockwise=False)

    # Shackle arch above body: single filled U-arch contour (CW)
    outer_r = 104.0
    inner_r = 56.0
    arch_cy = body_y1 + 78.0
    arch_steps = 16

    shackle_pts: list[tuple[int, int]] = []
    # Start at bottom-left outer foot (overlapping slightly into body by 12u)
    foot_y = round(body_y1 - 12.0)
    shackle_pts.append((round(cx - outer_r), foot_y))
    # Outer arch: 180 deg -> 0 deg (clockwise over top)
    for i in range(arch_steps + 1):
        ang = math.radians(180.0 - 180.0 * (i / arch_steps))
        shackle_pts.append(
            (round(cx + outer_r * math.cos(ang)), round(arch_cy + outer_r * math.sin(ang)))
        )
    shackle_pts.append((round(cx + outer_r), foot_y))
    shackle_pts.append((round(cx + inner_r), foot_y))
    # Inner arch: 0 deg -> 180 deg (returning along underside)
    for i in range(arch_steps + 1):
        ang = math.radians(180.0 * (i / arch_steps))
        shackle_pts.append(
            (round(cx + inner_r * math.cos(ang)), round(arch_cy + inner_r * math.sin(ang)))
        )
    shackle_pts.append((round(cx - inner_r), foot_y))
    shackle = _ensure_winding(shackle_pts, clockwise=True)

    return [body_outer, keyhole_hole, shackle], width


def build_badge_text_glyph(
    bold_font: TTFont,
    text: str,
    x_start: float,
    y_center: float,
    scale: float = 0.56,
    tracking: float = 26.0,
) -> tuple[Glyph, float]:
    """
    Compose uppercase badge lettering directly from Geist SemiBold outlines.
    Returns (TTGlyph, total_text_width).
    """
    cmap = bold_font.getBestCmap()
    glyph_set = bold_font.getGlyphSet()
    cap_height = bold_font["OS/2"].sCapHeight or 710
    y_baseline = y_center - (cap_height * scale) / 2.0

    tt_pen = TTGlyphPen(None)
    cursor_x = x_start

    for idx, ch in enumerate(text):
        gname = cmap[ord(ch)]
        adv = bold_font["hmtx"][gname][0]
        if ch != " ":
            rec = DecomposingRecordingPen(glyph_set)
            glyph_set[gname].draw(rec)
            tpen = TransformPen(tt_pen, (scale, 0, 0, scale, cursor_x, y_baseline))
            rec.replay(tpen)
        cursor_x += adv * scale
        if idx < len(text) - 1:
            cursor_x += tracking

    return tt_pen.glyph(), (cursor_x - x_start)


def build_paywall_badge_glyphs(
    font: TTFont, bold_font: TTFont
) -> dict[str, tuple[Glyph, int, int]]:
    """
    Create the 4 COLRv0 layer glyphs + composite fallback glyph for `paywall.badge`.
    Returns mapping: glyph_name -> (Glyph, advance_width, lsb).
    """
    y_bot = -85
    y_top = 795
    y_center = (y_bot + y_top) / 2.0  # 355
    pill_r = 140

    x0 = 40
    pad_left = 220
    pad_right = 230
    lock_gap = 150
    rsb = 210

    lock_x = x0 + pad_left
    lock_contours, lock_w = build_padlock_contours(lock_x, y_center)
    lock_glyph = draw_contours_to_glyph(lock_contours)

    text_x = lock_x + lock_w + lock_gap
    badge_label = "SUBSCRIBE $9.99/MO"
    text_glyph, text_w = build_badge_text_glyph(
        bold_font, badge_label, x_start=text_x, y_center=y_center, scale=0.55, tracking=24.0
    )

    x1 = round(text_x + text_w + pad_right)
    total_adv = x1 + rsb

    # Layer 1: Solid rounded pill background
    bg_contours = [rounded_rect_points(x0, y_bot, x1, y_top, r=pill_r, steps=8, clockwise=True)]
    bg_glyph = draw_contours_to_glyph(bg_contours)

    # Layer 2: Crisp inset editorial border frame
    inset = 26
    thickness = 22
    border_outer = rounded_rect_points(
        x0 + inset, y_bot + inset, x1 - inset, y_top - inset,
        r=pill_r - inset, steps=8, clockwise=True
    )
    border_inner = rounded_rect_points(
        x0 + inset + thickness, y_bot + inset + thickness,
        x1 - inset - thickness, y_top - inset - thickness,
        r=pill_r - inset - thickness, steps=8, clockwise=False
    )
    border_glyph = draw_contours_to_glyph([border_outer, border_inner])

    # Monochrome fallback glyph (outline border + padlock + text)
    fallback_pen = TTGlyphPen(None)
    for contour in [border_outer, border_inner] + lock_contours:
        fallback_pen.moveTo(contour[0])
        for pt in contour[1:]:
            fallback_pen.lineTo(pt)
        fallback_pen.closePath()
    # Replay text glyph onto fallback pen
    bold_cmap = bold_font.getBestCmap()
    bold_gs = bold_font.getGlyphSet()
    cap_height = bold_font["OS/2"].sCapHeight or 710
    y_baseline = y_center - (cap_height * 0.55) / 2.0
    cx = text_x
    for idx, ch in enumerate(badge_label):
        gn = bold_cmap[ord(ch)]
        adv = bold_font["hmtx"][gn][0]
        if ch != " ":
            rec = DecomposingRecordingPen(bold_gs)
            bold_gs[gn].draw(rec)
            tpen = TransformPen(fallback_pen, (0.55, 0, 0, 0.55, cx, y_baseline))
            rec.replay(tpen)
        cx += adv * 0.55 + (24.0 if idx < len(badge_label) - 1 else 0.0)
    fallback_glyph = fallback_pen.glyph()

    return {
        "paywall.badge": (fallback_glyph, total_adv, x0),
        "badge.bg": (bg_glyph, total_adv, x0),
        "badge.border": (border_glyph, total_adv, x0 + inset),
        "badge.lock": (lock_glyph, total_adv, round(lock_x)),
        "badge.text": (text_glyph, total_adv, round(text_x)),
    }


def build_redact_glyphs() -> dict[str, tuple[Glyph, int, int]]:
    """
    Build 3 width-matched soft blurred redaction bar glyphs + halo/bar COLR layers
    plus an empty `redact.space` glyph.
    Adjacent redacted characters overlap slightly (-10..adv+10) so each redacted
    word fuses into a smooth continuous skeleton/blur bar.
    """
    specs = [
        ("redact.narrow", 260),
        ("redact.med", 510),
        ("redact.wide", 740),
    ]
    out: dict[str, tuple[Glyph, int, int]] = {}
    for name, adv in specs:
        # Exact [0, adv] edge-to-edge tiles avoid semi-transparent double-alpha seams
        halo_pts = rounded_rect_points(
            0, 75, adv, 525, r=0, steps=1, clockwise=True
        )
        bar_pts = rounded_rect_points(
            0, 130, adv, 470, r=0, steps=1, clockwise=True
        )
        halo_g = draw_contours_to_glyph([halo_pts])
        bar_g = draw_contours_to_glyph([bar_pts])
        # Monochrome fallback uses the inner bar
        fallback_g = draw_contours_to_glyph([bar_pts])

        out[name] = (fallback_g, adv, 0)
        out[f"{name}.halo"] = (halo_g, adv, 0)
        out[f"{name}.bar"] = (bar_g, adv, 0)

    out["redact.space"] = (Glyph(), 250, 0)
    return out


def collect_tracked_glyphs(font: TTFont) -> tuple[list[str], list[str]]:
    """
    Collect unique tracked glyph names for NONSPACE and SPACES.
    Covers all printable ASCII, common editorial symbols, and Latin-1 accented letters.
    """
    cmap = font.getBestCmap()

    space_names: list[str] = []
    for cp in (0x0020, 0x00A0):
        gn = cmap.get(cp)
        if gn and gn not in space_names:
            space_names.append(gn)

    nonspace_cps = (
        list(range(0x0021, 0x007F))
        + EXTRA_EDITORIAL_CODEPOINTS
        + list(range(0x00C0, 0x0100))
    )
    nonspace_names: list[str] = []
    seen = set(space_names)
    for cp in nonspace_cps:
        gn = cmap.get(cp)
        if gn and gn not in seen:
            seen.add(gn)
            nonspace_names.append(gn)

    return nonspace_names, space_names


def add_state_glyphs(
    font: TTFont, nonspace: list[str], spaces: list[str]
) -> dict[str, list[str]]:
    """
    Create word-state composite glyphs for w0..w5, fade1, fade2, and space state tokens.
    Returns state -> list of glyph names aligned 1-to-1 with `nonspace`.
    """
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    glyph_order = list(font.getGlyphOrder())

    states = ["w0", "w1", "w2", "w3", "w4", "w5", "fade1", "fade2"]
    state_lists: dict[str, list[str]] = {st: [] for st in states}

    for st in states:
        for base in nonspace:
            new_name = f"{base}.{st}"
            glyf[new_name] = make_composite_glyph(base, glyf)
            hmtx[new_name] = hmtx[base]
            glyph_order.append(new_name)
            state_lists[st].append(new_name)

    space_adv = hmtx[spaces[0]]
    space_states = [
        "space.lead",
        "space.w1",
        "space.w2",
        "space.w3",
        "space.w4",
        "space.w5",
        "space.fade1",
        "space.fade2",
        "space.paywall",
        "space.nobadge",
    ]
    for sname in space_states:
        glyf[sname] = Glyph()
        hmtx[sname] = space_adv
        glyph_order.append(sname)

    font.setGlyphOrder(glyph_order)
    return state_lists


def build_feature_code(
    font: TTFont,
    nonspace: list[str],
    spaces: list[str],
    state_lists: dict[str, list[str]],
) -> str:
    """
    Generate OpenType FEA code for the Paywall Sans word-counter state machine.

    Modes:
    - Default (`calt=1`): Words 1–6 crisp, Word 7 fade1 (60%), Word 8 fade2 (30%),
      Word 9 char 0 -> paywall.badge, Word 9+ -> width-matched redacted bars.
    - Strict (`ss01=1`): Redirects space.w2 -> space.fade1 so paywall slams down
      after 4 words (2 crisp + 2 fading + badge + redaction).
    - Fade Only (`ss02=1`): Redirects space.paywall -> space.nobadge so text fades
      directly into redacted bars without showing the pill badge.
    - Unlocked (`calt=0`): Zero substitutions run -> 100% normal crisp text.
    """
    hmtx = font["hmtx"]
    narrow: list[str] = []
    med: list[str] = []
    wide: list[str] = []
    for gn in nonspace:
        adv = hmtx[gn][0]
        if adv < 360:
            narrow.append(gn)
        elif adv < 660:
            med.append(gn)
        else:
            wide.append(gn)

    def fmt_cls(name: str, glyphs: list[str]) -> str:
        return f"@{name} = [{' '.join(glyphs)}];"

    lines: list[str] = [
        "languagesystem DFLT dflt;",
        "languagesystem latn dflt;",
        "",
        fmt_cls("NONSPACE", nonspace),
        fmt_cls("NONSPACE_NARROW", narrow),
        fmt_cls("NONSPACE_MED", med),
        fmt_cls("NONSPACE_WIDE", wide),
        fmt_cls("SPACES", spaces),
        fmt_cls("TRACKED", nonspace + spaces),
    ]

    for st, glist in state_lists.items():
        lines.append(fmt_cls(st.upper(), glist))

    any_preceding = nonspace + spaces + state_lists["w0"] + ["space.lead"]
    lines.append(fmt_cls("ANY_PRECEDING", any_preceding))
    lines.append(
        "@REDACT_TRIGGERS = [paywall.badge redact.narrow redact.med redact.wide redact.space];"
    )
    lines.append("")

    # Lookups MUST be defined in exact execution order!
    lines.extend([
        "# 0. Seed character index 0 of each run / line",
        "lookup seed_line {",
        "    ignore sub @ANY_PRECEDING @TRACKED';",
        "    sub @NONSPACE' by @W0;",
        "    sub @SPACES' by space.lead;",
        "} seed_line;",
        "",
        "# 1-2. Word 1 (crisp)",
        "lookup prop_w0 {",
        "    sub space.lead @SPACES' by space.lead;",
        "    sub space.lead @NONSPACE' by @W0;",
        "    sub @W0 @NONSPACE' by @W0;",
        "} prop_w0;",
        "",
        "lookup space_to_w1 {",
        "    sub @W0 @SPACES' by space.w1;",
        "    sub space.w1 @SPACES' by space.w1;",
        "} space_to_w1;",
        "",
        "# 3-4. Word 2 (crisp)",
        "lookup prop_w1 {",
        "    sub space.w1 @NONSPACE' by @W1;",
        "    sub @W1 @NONSPACE' by @W1;",
        "} prop_w1;",
        "",
        "lookup space_to_w2 {",
        "    sub @W1 @SPACES' by space.w2;",
        "    sub space.w2 @SPACES' by space.w2;",
        "} space_to_w2;",
        "",
        "# 5. ss01 hook: Strict Paywall jumps straight from Word 2 -> fade1 (4-word paywall)",
        "lookup strict_cut {",
        "    sub space.w2 by space.fade1;",
        "} strict_cut;",
        "",
        "# 6-7. Word 3 (crisp)",
        "lookup prop_w2 {",
        "    sub space.w2 @NONSPACE' by @W2;",
        "    sub @W2 @NONSPACE' by @W2;",
        "} prop_w2;",
        "",
        "lookup space_to_w3 {",
        "    sub @W2 @SPACES' by space.w3;",
        "    sub space.w3 @SPACES' by space.w3;",
        "} space_to_w3;",
        "",
        "# 8-9. Word 4 (crisp)",
        "lookup prop_w3 {",
        "    sub space.w3 @NONSPACE' by @W3;",
        "    sub @W3 @NONSPACE' by @W3;",
        "} prop_w3;",
        "",
        "lookup space_to_w4 {",
        "    sub @W3 @SPACES' by space.w4;",
        "    sub space.w4 @SPACES' by space.w4;",
        "} space_to_w4;",
        "",
        "# 10-11. Word 5 (crisp)",
        "lookup prop_w4 {",
        "    sub space.w4 @NONSPACE' by @W4;",
        "    sub @W4 @NONSPACE' by @W4;",
        "} prop_w4;",
        "",
        "lookup space_to_w5 {",
        "    sub @W4 @SPACES' by space.w5;",
        "    sub space.w5 @SPACES' by space.w5;",
        "} space_to_w5;",
        "",
        "# 12-13. Word 6 (crisp)",
        "lookup prop_w5 {",
        "    sub space.w5 @NONSPACE' by @W5;",
        "    sub @W5 @NONSPACE' by @W5;",
        "} prop_w5;",
        "",
        "lookup space_to_fade1 {",
        "    sub @W5 @SPACES' by space.fade1;",
        "    sub space.fade1 @SPACES' by space.fade1;",
        "} space_to_fade1;",
        "",
        "# 14-15. Word 7 (or Word 3 in ss01): Fade step 1 (60% ink)",
        "lookup prop_fade1 {",
        "    sub space.fade1 @NONSPACE' by @FADE1;",
        "    sub @FADE1 @NONSPACE' by @FADE1;",
        "} prop_fade1;",
        "",
        "lookup space_to_fade2 {",
        "    sub @FADE1 @SPACES' by space.fade2;",
        "    sub space.fade2 @SPACES' by space.fade2;",
        "} space_to_fade2;",
        "",
        "# 16-17. Word 8 (or Word 4 in ss01): Fade step 2 (30% ink)",
        "lookup prop_fade2 {",
        "    sub space.fade2 @NONSPACE' by @FADE2;",
        "    sub @FADE2 @NONSPACE' by @FADE2;",
        "} prop_fade2;",
        "",
        "lookup space_to_paywall {",
        "    sub @FADE2 @SPACES' by space.paywall;",
        "    sub space.paywall @SPACES' by space.paywall;",
        "} space_to_paywall;",
        "",
        "# 18. ss02 hook: Subtle Fade Only skips the pill badge",
        "lookup fade_only {",
        "    sub space.paywall by space.nobadge;",
        "} fade_only;",
        "",
        "# 19. Word 9 char 0 (or Word 5 char 0 in ss01): Paywall Badge (or direct redact in ss02)",
        "lookup enter_paywall {",
        "    sub space.paywall @NONSPACE' by paywall.badge;",
        "    sub space.nobadge @NONSPACE_NARROW' by redact.narrow;",
        "    sub space.nobadge @NONSPACE_MED' by redact.med;",
        "    sub space.nobadge @NONSPACE_WIDE' by redact.wide;",
        "} enter_paywall;",
        "",
        "# 20. Propagate redacted placeholder bars across all remaining characters and spaces",
        "lookup prop_redact {",
        "    sub @REDACT_TRIGGERS @NONSPACE_NARROW' by redact.narrow;",
        "    sub @REDACT_TRIGGERS @NONSPACE_MED' by redact.med;",
        "    sub @REDACT_TRIGGERS @NONSPACE_WIDE' by redact.wide;",
        "    sub @REDACT_TRIGGERS @SPACES' by redact.space;",
        "} prop_redact;",
        "",
        "feature calt {",
        "    lookup seed_line;",
        "    lookup prop_w0;",
        "    lookup space_to_w1;",
        "    lookup prop_w1;",
        "    lookup space_to_w2;",
        "    lookup prop_w2;",
        "    lookup space_to_w3;",
        "    lookup prop_w3;",
        "    lookup space_to_w4;",
        "    lookup prop_w4;",
        "    lookup space_to_w5;",
        "    lookup prop_w5;",
        "    lookup space_to_fade1;",
        "    lookup prop_fade1;",
        "    lookup space_to_fade2;",
        "    lookup prop_fade2;",
        "    lookup space_to_paywall;",
        "    lookup enter_paywall;",
        "    lookup prop_redact;",
        "} calt;",
        "",
        "feature ss01 {",
        "    featureNames {",
        '        name "Strict Paywall (4 words)";',
        "    };",
        "    lookup strict_cut;",
        "} ss01;",
        "",
        "feature ss02 {",
        "    featureNames {",
        '        name "Subtle Fade Only (No Badge)";',
        "    };",
        "    lookup fade_only;",
        "} ss02;",
        "",
    ])
    return "\n".join(lines)


def _rgba(hex_rgb: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    h = hex_rgb.lstrip("#")
    return (
        int(h[0:2], 16) / 255.0,
        int(h[2:4], 16) / 255.0,
        int(h[4:6], 16) / 255.0,
        alpha,
    )


def add_colr_cpal(
    font: TTFont, nonspace: list[str], state_lists: dict[str, list[str]]
) -> None:
    """
    Build COLRv0 + CPAL v1 tables with 3 palettes:
      0 = Paper Light (default, USABLE_WITH_LIGHT_BACKGROUND)
      1 = Night Dark  (USABLE_WITH_DARK_BACKGROUND)
      2 = Editorial Salmon / FT (USABLE_WITH_LIGHT_BACKGROUND)

    Palette index map:
      0: fade1 ink (60% alpha)
      1: fade2 ink (30% alpha)
      2: redact outer blur halo (~9% alpha)
      3: redact inner skeleton bar (~18% alpha)
      4: badge background fill
      5: badge inset accent border
      6: badge padlock icon
      7: badge lettering
    """
    palettes = [
        # 0: Paper Light (NYT / Prestige Broadsheet)
        [
            _rgba("#141413", 0.58),
            _rgba("#141413", 0.28),
            _rgba("#141413", 0.08),
            _rgba("#141413", 0.18),
            _rgba("#141413", 1.00),
            _rgba("#D4A12A", 1.00),
            _rgba("#F2C14E", 1.00),
            _rgba("#FAF8F4", 1.00),
        ],
        # 1: Night Dark
        [
            _rgba("#F4F1EA", 0.58),
            _rgba("#F4F1EA", 0.28),
            _rgba("#F4F1EA", 0.09),
            _rgba("#F4F1EA", 0.20),
            _rgba("#F4EFE6", 1.00),
            _rgba("#C8921E", 1.00),
            _rgba("#B37700", 1.00),
            _rgba("#141413", 1.00),
        ],
        # 2: Editorial Salmon (Financial Times)
        [
            _rgba("#33302E", 0.58),
            _rgba("#33302E", 0.28),
            _rgba("#990F3D", 0.08),
            _rgba("#593E3B", 0.19),
            _rgba("#990F3D", 1.00),
            _rgba("#E093A3", 1.00),
            _rgba("#FFF1E5", 1.00),
            _rgba("#FFF1E5", 1.00),
        ],
    ]

    color_layers: dict[str, list[tuple[str, int]]] = {}

    # Fading words reference original base glyph directly (zero self-reference, zero outline bloat)
    for base, f1, f2 in zip(nonspace, state_lists["fade1"], state_lists["fade2"]):
        color_layers[f1] = [(base, 0)]
        color_layers[f2] = [(base, 1)]

    # Blurred redacted skeleton bars
    for rname in ("redact.narrow", "redact.med", "redact.wide"):
        color_layers[rname] = [
            (f"{rname}.halo", 2),
            (f"{rname}.bar", 3),
        ]

    # Paywall pill badge
    color_layers["paywall.badge"] = [
        ("badge.bg", 4),
        ("badge.border", 5),
        ("badge.lock", 6),
        ("badge.text", 7),
    ]

    font["COLR"] = buildCOLR(color_layers, version=0)
    font["CPAL"] = buildCPAL(
        palettes,
        paletteTypes=[1, 2, 1],  # Light, Dark, Light (Editorial)
        paletteLabels=["Light", "Dark", "Editorial"],
        paletteEntryLabels=[
            "Fade Step 1",
            "Fade Step 2",
            "Redaction Halo",
            "Redaction Bar",
            "Badge Background",
            "Badge Border",
            "Badge Padlock",
            "Badge Text",
        ],
        nameTable=font["name"],
    )


def update_gdef(font: TTFont, extra_base_glyphs: list[str]) -> None:
    """Register newly added glyphs as Base (class 1) in GDEF if GDEF exists."""
    if "GDEF" not in font:
        return
    gdef = font["GDEF"].table
    if gdef.GlyphClassDef and gdef.GlyphClassDef.classDefs is not None:
        for gn in extra_base_glyphs:
            gdef.GlyphClassDef.classDefs[gn] = 1


def set_name_table(font: TTFont) -> None:
    """Set clean OpenType name records for Paywall Sans."""
    name_table = font["name"]
    # Remove existing standard IDs (0..17, 25) so no stale Geist names linger
    name_table.names = [
        rec for rec in name_table.names if rec.nameID not in set(range(0, 20)) | {25}
    ]

    records = {
        0: "Paywall Sans (derived from Geist, SIL OFL 1.1)",
        1: FONT_FAMILY,
        2: FONT_SUBFAMILY,
        3: f"1.000;PYWL;{FONT_PS_NAME}",
        4: FONT_FULL_NAME,
        5: FONT_VERSION,
        6: FONT_PS_NAME,
        8: "edeyow",
        9: "edeyow (based on Geist by Vercel)",
        10: "An OpenType color font with a built-in GSUB word-counter state machine that fades and paywalls text mid-sentence with zero JavaScript.",
        11: FONT_REPO_URL,
        12: FONT_REPO_URL,
        13: "SIL Open Font License 1.1",
        14: "https://openfontlicense.org",
        16: FONT_FAMILY,
        17: FONT_SUBFAMILY,
    }
    for name_id, value in records.items():
        name_table.setName(value, name_id, 3, 1, 0x409)
        name_table.setName(value, name_id, 1, 0, 0)


def build() -> None:
    base_font_path, ofl_path = ensure_base_files()
    print(f"Base font: {base_font_path}")

    # Instantiate static Regular (wght=400) and SemiBold (wght=650 for crisp badge lettering)
    reg_font = instantiateVariableFont(TTFont(base_font_path), {"wght": 400})
    bold_font = instantiateVariableFont(TTFont(base_font_path), {"wght": 650})

    # Clean out old GSUB & STAT so Geist's liga/ss01/ss02 don't conflict with our state machine
    for tag in ("GSUB", "STAT"):
        if tag in reg_font:
            del reg_font[tag]

    # Collect tracked glyphs
    nonspace, spaces = collect_tracked_glyphs(reg_font)
    print(f"Tracked glyphs: {len(nonspace)} non-space, {len(spaces)} spaces")

    # Add word-counter state glyphs
    state_lists = add_state_glyphs(reg_font, nonspace, spaces)

    # Add badge & redaction vector glyphs
    badge_glyphs = build_paywall_badge_glyphs(reg_font, bold_font)
    redact_glyphs = build_redact_glyphs()

    glyf = reg_font["glyf"]
    hmtx = reg_font["hmtx"]
    glyph_order = list(reg_font.getGlyphOrder())

    added_special: list[str] = []
    for gname, (glyph_obj, adv, lsb) in {**badge_glyphs, **redact_glyphs}.items():
        glyf[gname] = glyph_obj
        hmtx[gname] = (adv, lsb)
        glyph_order.append(gname)
        added_special.append(gname)

    reg_font.setGlyphOrder(glyph_order)

    # Update GDEF with all newly added glyphs
    all_new_glyphs = (
        [g for gl in state_lists.values() for g in gl]
        + [
            "space.lead", "space.w1", "space.w2", "space.w3", "space.w4",
            "space.w5", "space.fade1", "space.fade2", "space.paywall", "space.nobadge",
        ]
        + added_special
    )
    update_gdef(reg_font, all_new_glyphs)

    # Set clean metadata BEFORE CPAL adds palette label nameIDs
    set_name_table(reg_font)

    # Compile GSUB word-counter state machine
    fea_code = build_feature_code(reg_font, nonspace, spaces, state_lists)
    addOpenTypeFeaturesFromString(reg_font, fea_code, tables=["GSUB"])

    # Build COLRv0 + CPAL v1
    add_colr_cpal(reg_font, nonspace, state_lists)

    # Recalculate glyph bounding boxes & OS/2 metrics cleanly
    reg_font["head"].fontRevision = 1.0

    # Ensure output dirs exist
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    # Preserve OFL.txt in repo root and docs/
    shutil.copyfile(ofl_path, ROOT / "OFL.txt")
    shutil.copyfile(ofl_path, DOCS_DIR / "OFL.txt")

    ttf_path = DIST_DIR / f"{FONT_PS_NAME}.ttf"
    woff2_path = DIST_DIR / f"{FONT_PS_NAME}.woff2"

    reg_font.save(ttf_path)
    print(f"Saved {ttf_path} ({ttf_path.stat().st_size:,} bytes, {len(reg_font.getGlyphOrder())} glyphs)")

    # Save WOFF2 cleanly from reloaded TTF
    woff_font = TTFont(ttf_path)
    woff_font.flavor = "woff2"
    woff_font.save(woff2_path)
    print(f"Saved {woff2_path} ({woff2_path.stat().st_size:,} bytes)")

    # Copy binaries into docs/ for the live GitHub Pages playground
    shutil.copyfile(ttf_path, DOCS_DIR / ttf_path.name)
    shutil.copyfile(woff2_path, DOCS_DIR / woff2_path.name)
    print(f"Copied font artifacts + OFL.txt to {DOCS_DIR}")


if __name__ == "__main__":
    build()
