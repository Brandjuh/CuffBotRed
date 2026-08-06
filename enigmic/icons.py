"""Hand-drawn object pictograms for the board renderer.

Every bundled object renders as a small line-art icon instead of a lettered
chip. Icons are drawn with Pillow primitives in unit coordinates, so the same
painter works at legend size (~20 px) and board size (~80 px).

Matching is keyword-based on ``f"{id} {name}"`` — a custom case whose objects
use recognizable words ("oak table", "silver kettle") gets icons for free;
anything unmatched falls back to the renderer's classic symbol chip, so an
exotic custom object can never break a render.

This module imports Pillow but never discord or redbot.
"""

from __future__ import annotations

from typing import Callable, Optional

from PIL import ImageDraw

# --------------------------------------------------------------------------- #
# Unit-coordinate helpers: painters describe shapes in a 0..1 square and the
# helpers scale them into the actual pixel box.
# --------------------------------------------------------------------------- #

Box = tuple[float, float, float, float]


def _xy(box: Box, fx0: float, fy0: float, fx1: float, fy1: float) -> Box:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    return (x0 + fx0 * w, y0 + fy0 * h, x0 + fx1 * w, y0 + fy1 * h)


def _pts(box: Box, coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    return [(x0 + fx * w, y0 + fy * h) for fx, fy in coords]


def _line(draw: ImageDraw.ImageDraw, box: Box, coords, lw: int, color) -> None:
    draw.line(_pts(box, coords), fill=color, width=lw, joint="curve")


# --------------------------------------------------------------------------- #
# Painters.  Each draws one pictogram inside ``box``; ``lw`` is the stroke
# width already scaled to the box size.
# --------------------------------------------------------------------------- #


def _paint_table(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.05, 0.30, 0.95, 0.44), outline=color, width=lw)
    _line(draw, box, [(0.16, 0.44), (0.16, 0.92)], lw, color)
    _line(draw, box, [(0.84, 0.44), (0.84, 0.92)], lw, color)


def _paint_clock(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.30, 0.04, 0.70, 0.94), outline=color, width=lw)
    draw.ellipse(_xy(box, 0.36, 0.10, 0.64, 0.38), outline=color, width=lw)
    _line(draw, box, [(0.50, 0.24), (0.50, 0.16)], lw, color)   # hour hand
    _line(draw, box, [(0.50, 0.24), (0.58, 0.24)], lw, color)   # minute hand
    _line(draw, box, [(0.50, 0.44), (0.50, 0.74)], lw, color)   # pendulum
    draw.ellipse(_xy(box, 0.44, 0.72, 0.56, 0.84), outline=color, width=lw)


def _paint_telescope(draw, box, lw, color):
    _line(draw, box, [(0.12, 0.42), (0.82, 0.10)], lw * 3, color)   # tube
    _line(draw, box, [(0.47, 0.30), (0.22, 0.92)], lw, color)       # tripod
    _line(draw, box, [(0.47, 0.30), (0.72, 0.92)], lw, color)
    _line(draw, box, [(0.47, 0.30), (0.47, 0.92)], lw, color)


def _paint_piano(draw, box, lw, color):
    draw.polygon(
        _pts(box, [(0.10, 0.55), (0.28, 0.14), (0.92, 0.28), (0.92, 0.55)]),
        outline=color, width=lw,
    )  # open lid
    draw.rectangle(_xy(box, 0.06, 0.55, 0.94, 0.76), outline=color, width=lw)
    for fx in (0.28, 0.50, 0.72):  # keys
        _line(draw, box, [(fx, 0.55), (fx, 0.76)], lw, color)
    _line(draw, box, [(0.16, 0.76), (0.16, 0.94)], lw, color)   # legs
    _line(draw, box, [(0.84, 0.76), (0.84, 0.94)], lw, color)


def _paint_fireplace(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.08, 0.12, 0.92, 0.94), outline=color, width=lw)
    _line(draw, box, [(0.04, 0.12), (0.96, 0.12)], lw, color)   # mantel
    draw.arc(_xy(box, 0.24, 0.38, 0.76, 0.98), 180, 360, fill=color, width=lw)
    _line(draw, box, [(0.24, 0.68), (0.24, 0.94)], lw, color)
    _line(draw, box, [(0.76, 0.68), (0.76, 0.94)], lw, color)
    _line(draw, box, [(0.42, 0.88), (0.50, 0.66), (0.58, 0.88)], lw, color)  # flame


def _paint_crate(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.12, 0.20, 0.88, 0.90), outline=color, width=lw)
    _line(draw, box, [(0.12, 0.20), (0.88, 0.90)], lw, color)
    _line(draw, box, [(0.12, 0.90), (0.88, 0.20)], lw, color)


def _paint_chest(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.10, 0.48, 0.90, 0.90), outline=color, width=lw)
    draw.arc(_xy(box, 0.10, 0.16, 0.90, 0.80), 180, 360, fill=color, width=lw)
    draw.rectangle(_xy(box, 0.44, 0.48, 0.56, 0.66), outline=color, width=lw)  # lock


def _paint_armor(draw, box, lw, color):
    draw.ellipse(_xy(box, 0.38, 0.04, 0.62, 0.28), outline=color, width=lw)   # helmet
    _line(draw, box, [(0.40, 0.18), (0.60, 0.18)], lw, color)                 # visor
    draw.polygon(
        _pts(box, [(0.32, 0.34), (0.68, 0.34), (0.72, 0.60), (0.50, 0.92), (0.28, 0.60)]),
        outline=color, width=lw,
    )  # cuirass
    _line(draw, box, [(0.32, 0.38), (0.12, 0.62)], lw, color)                 # arms
    _line(draw, box, [(0.68, 0.38), (0.88, 0.62)], lw, color)


def _paint_rack(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.14, 0.08, 0.86, 0.92), outline=color, width=lw)
    _line(draw, box, [(0.14, 0.08), (0.86, 0.92)], lw, color)   # lattice
    _line(draw, box, [(0.14, 0.50), (0.62, 0.92)], lw, color)
    _line(draw, box, [(0.86, 0.08), (0.14, 0.62)], lw, color)
    _line(draw, box, [(0.86, 0.50), (0.50, 0.92)], lw, color)


def _paint_winerack(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.14, 0.10, 0.86, 0.92), outline=color, width=lw)
    _line(draw, box, [(0.14, 0.37), (0.86, 0.37)], lw, color)   # shelves
    _line(draw, box, [(0.14, 0.64), (0.86, 0.64)], lw, color)
    for fy in (0.14, 0.41, 0.68):  # bottles seen end-on
        draw.ellipse(_xy(box, 0.24, fy, 0.42, fy + 0.19), outline=color, width=lw)
        draw.ellipse(_xy(box, 0.58, fy, 0.76, fy + 0.19), outline=color, width=lw)


def _paint_globe(draw, box, lw, color):
    draw.ellipse(_xy(box, 0.22, 0.10, 0.78, 0.66), outline=color, width=lw)
    draw.ellipse(_xy(box, 0.42, 0.10, 0.58, 0.66), outline=color, width=lw)   # meridian
    _line(draw, box, [(0.22, 0.38), (0.78, 0.38)], lw, color)                 # equator
    _line(draw, box, [(0.50, 0.66), (0.50, 0.84)], lw, color)                 # stem
    _line(draw, box, [(0.30, 0.92), (0.70, 0.92)], lw, color)                 # base
    _line(draw, box, [(0.50, 0.84), (0.50, 0.92)], lw, color)


def _paint_kettle(draw, box, lw, color):
    draw.ellipse(_xy(box, 0.18, 0.38, 0.72, 0.90), outline=color, width=lw)   # body
    _line(draw, box, [(0.70, 0.52), (0.92, 0.36)], lw, color)                 # spout
    draw.arc(_xy(box, 0.24, 0.14, 0.66, 0.52), 180, 360, fill=color, width=lw)  # handle
    draw.ellipse(_xy(box, 0.41, 0.32, 0.49, 0.40), outline=color, width=lw)   # knob


def _paint_bust(draw, box, lw, color):
    draw.ellipse(_xy(box, 0.38, 0.06, 0.62, 0.32), outline=color, width=lw)   # head
    draw.arc(_xy(box, 0.24, 0.34, 0.76, 0.86), 180, 360, fill=color, width=lw)  # shoulders
    _line(draw, box, [(0.24, 0.60), (0.76, 0.60)], lw, color)
    draw.rectangle(_xy(box, 0.32, 0.68, 0.68, 0.92), outline=color, width=lw)  # plinth


def _paint_painting(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.08, 0.14, 0.92, 0.86), outline=color, width=lw)
    draw.rectangle(_xy(box, 0.18, 0.24, 0.82, 0.76), outline=color, width=lw)
    _line(draw, box, [(0.22, 0.68), (0.40, 0.44), (0.54, 0.60), (0.68, 0.38), (0.78, 0.52)],
          lw, color)  # mountains
    draw.ellipse(_xy(box, 0.64, 0.28, 0.74, 0.38), outline=color, width=lw)   # sun


def _paint_podium(draw, box, lw, color):
    draw.polygon(
        _pts(box, [(0.16, 0.14), (0.84, 0.14), (0.90, 0.32), (0.10, 0.32)]),
        outline=color, width=lw,
    )  # slanted top
    draw.polygon(
        _pts(box, [(0.28, 0.32), (0.72, 0.32), (0.62, 0.92), (0.38, 0.92)]),
        outline=color, width=lw,
    )  # column


def _paint_font(draw, box, lw, color):
    draw.arc(_xy(box, 0.16, -0.16, 0.84, 0.52), 0, 180, fill=color, width=lw)  # bowl
    _line(draw, box, [(0.16, 0.18), (0.84, 0.18)], lw, color)                  # rim
    _line(draw, box, [(0.50, 0.52), (0.50, 0.78)], lw, color)                  # stem
    _line(draw, box, [(0.28, 0.90), (0.72, 0.90)], lw, color)                  # base
    _line(draw, box, [(0.50, 0.78), (0.50, 0.90)], lw, color)


def _paint_spotlight(draw, box, lw, color):
    draw.ellipse(_xy(box, 0.12, 0.08, 0.46, 0.42), outline=color, width=lw)    # lamp head
    _line(draw, box, [(0.44, 0.34), (0.90, 0.66)], lw, color)                  # beam
    _line(draw, box, [(0.36, 0.44), (0.68, 0.90)], lw, color)
    _line(draw, box, [(0.28, 0.42), (0.16, 0.92)], lw, color)                  # stand
    _line(draw, box, [(0.06, 0.92), (0.30, 0.92)], lw, color)


def _paint_trophy(draw, box, lw, color):
    draw.polygon(
        _pts(box, [(0.32, 0.42), (0.68, 0.42), (0.64, 0.74), (0.50, 0.92), (0.36, 0.74)]),
        outline=color, width=lw,
    )  # shield
    _line(draw, box, [(0.40, 0.42), (0.34, 0.20), (0.22, 0.10)], lw, color)    # antlers
    _line(draw, box, [(0.34, 0.20), (0.40, 0.08)], lw, color)
    _line(draw, box, [(0.60, 0.42), (0.66, 0.20), (0.78, 0.10)], lw, color)
    _line(draw, box, [(0.66, 0.20), (0.60, 0.08)], lw, color)


def _paint_press(draw, box, lw, color):
    _line(draw, box, [(0.16, 0.94), (0.16, 0.10), (0.84, 0.10), (0.84, 0.94)], lw, color)
    _line(draw, box, [(0.50, 0.10), (0.50, 0.42)], lw, color)                  # screw
    _line(draw, box, [(0.38, 0.22), (0.62, 0.22)], lw, color)
    _line(draw, box, [(0.38, 0.32), (0.62, 0.32)], lw, color)
    draw.rectangle(_xy(box, 0.28, 0.52, 0.72, 0.90), outline=color, width=lw)  # basket
    _line(draw, box, [(0.28, 0.66), (0.72, 0.66)], lw, color)
    _line(draw, box, [(0.28, 0.78), (0.72, 0.78)], lw, color)


def _paint_cake(draw, box, lw, color):
    draw.rectangle(_xy(box, 0.36, 0.34, 0.64, 0.52), outline=color, width=lw)  # top tier
    draw.rectangle(_xy(box, 0.26, 0.52, 0.74, 0.72), outline=color, width=lw)  # bottom tier
    _line(draw, box, [(0.16, 0.72), (0.84, 0.72)], lw, color)                  # plate
    _line(draw, box, [(0.50, 0.72), (0.50, 0.86)], lw, color)                  # stem
    _line(draw, box, [(0.32, 0.92), (0.68, 0.92)], lw, color)                  # base
    _line(draw, box, [(0.50, 0.34), (0.50, 0.20)], lw, color)                  # candle
    draw.ellipse(_xy(box, 0.46, 0.08, 0.54, 0.18), outline=color, width=lw)    # flame


ICON_PAINTERS: dict[str, Callable] = {
    "table": _paint_table,
    "clock": _paint_clock,
    "telescope": _paint_telescope,
    "piano": _paint_piano,
    "fireplace": _paint_fireplace,
    "crate": _paint_crate,
    "chest": _paint_chest,
    "armor": _paint_armor,
    "rack": _paint_rack,
    "winerack": _paint_winerack,
    "globe": _paint_globe,
    "kettle": _paint_kettle,
    "bust": _paint_bust,
    "painting": _paint_painting,
    "podium": _paint_podium,
    "font": _paint_font,
    "spotlight": _paint_spotlight,
    "trophy": _paint_trophy,
    "press": _paint_press,
    "cake": _paint_cake,
}

#: First match wins, so the specific goes before the generic ("crated
#: painting" must hit "painting" before "crate").
_KEYWORD_KINDS: tuple[tuple[str, str], ...] = (
    ("painting", "painting"), ("portrait", "painting"), ("canvas", "painting"),
    ("piano", "piano"), ("organ", "piano"), ("harpsichord", "piano"),
    ("clock", "clock"),
    ("telescope", "telescope"),
    ("fireplace", "fireplace"), ("hearth", "fireplace"), ("stove", "fireplace"),
    ("chest", "chest"), ("trunk", "chest"),
    ("crate", "crate"), ("barrel", "crate"),
    ("armor", "armor"), ("armour", "armor"),
    ("wine", "winerack"), ("bottle", "winerack"),
    ("rack", "rack"), ("bookcase", "rack"), ("bookshelf", "rack"), ("shelf", "rack"),
    ("orrery", "globe"), ("globe", "globe"),
    ("kettle", "kettle"), ("samovar", "kettle"), ("teapot", "kettle"),
    ("cauldron", "kettle"),
    ("bust", "bust"), ("statue", "bust"),
    ("podium", "podium"), ("lectern", "podium"),
    ("font", "font"), ("basin", "font"), ("fountain", "font"),
    ("spotlight", "spotlight"), ("lamp", "spotlight"), ("lantern", "spotlight"),
    ("chandelier", "spotlight"),
    ("trophy", "trophy"), ("antler", "trophy"),
    ("press", "press"),
    ("cake", "cake"),
    ("table", "table"), ("desk", "table"), ("bench", "table"), ("sideboard", "table"),
)


def icon_kind(object_id: str, name: str) -> Optional[str]:
    """The pictogram kind for an object, or ``None`` for the chip fallback."""
    haystack = f"{object_id} {name}".lower()
    for keyword, kind in _KEYWORD_KINDS:
        if keyword in haystack:
            return kind
    return None


def draw_object_icon(
    draw: ImageDraw.ImageDraw, box: Box, kind: str, *, color
) -> None:
    """Draw the ``kind`` pictogram inside ``box`` (raises KeyError if unknown).

    Stroke width scales with the box so the same art works at legend size
    and board size.
    """
    x0, y0, x1, y1 = box
    lw = max(1, round(min(x1 - x0, y1 - y0) / 16))
    ICON_PAINTERS[kind](draw, box, lw, color)
