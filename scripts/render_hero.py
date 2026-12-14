#!/usr/bin/env python3
"""Render the editorial hero as a standalone animated SVG.

Usage:
    python scripts/render_hero.py [--out cards/hero.svg]
    STATIC=1 python scripts/render_hero.py --out <preview.svg>
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

try:
    from .editorial import (
        ACCENT,
        CARD_HEIGHT,
        CARD_WIDTH,
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        SERIF,
        escape,
        svg_document,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        ACCENT,
        CARD_HEIGHT,
        CARD_WIDTH,
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        SERIF,
        escape,
        svg_document,
    )

ROOT = Path(__file__).resolve().parent.parent
PORTRAIT = ROOT / "data" / "portrait-ascii.txt"
OUTPUT = ROOT / "cards" / "hero.svg"

DISPLAY_NAME = "Yash Gudiyal"
ROLE = "TECHNICAL HEAD · IEEE STUDENT BRANCH GEHU"
FOCUS = "Systems, Algorithms & Applied ML"
STACK = "C/C++ · Python · TypeScript · Java"
RANK = "TCS CODEVITA S13"
RANK_DETAIL = "TOP 9%"

# Two-line editorial name hierarchy: regular given name over italic surname.
# x positions align the *ink*, not the advance origin: the italic capital G
# carries a larger left side bearing than the regular Y (measured from the
# embedded font outlines, then confirmed against Chrome's rendered bounds).
NAME_SIZE = 108
NAME_TRACK = -2
NAME_LINES = (
    ("Yash", False, 48, 180),
    ("Gudiyal", True, 42, 280),
)
# Focus drops to Geist Regular so it no longer competes with the italic name.
FOCUS_SIZE = 21
FOCUS_Y = 338
STACK_Y = 372
RANK_Y = 400

PORTRAIT_X = 510
PORTRAIT_Y = 44
PORTRAIT_SIZE = 352
REVEAL_START = 0.12
REVEAL_SPAN = 2.30
REVEAL_DURATION = 0.36
# 85 rows over REVEAL_SPAN means a ~27 ms step per row; the whole reveal
# finishes at 0.12 + 2.30 + 0.36 = 2.78 s.


def load_rows(path: Path = PORTRAIT) -> list[str]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing ASCII portrait: {path}")
    rows = path.read_text(encoding="utf-8").splitlines()
    if not rows:
        raise ValueError(f"ASCII portrait is empty: {path}")
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("ASCII portrait rows must all have the same width")
    allowed = set(" .`:-=+*cs#%@")
    if any(ch not in allowed for row in rows for ch in row):
        raise ValueError("ASCII portrait contains characters outside the ramp")
    return rows


def portrait_markup(rows: list[str], static: bool) -> str:
    cell = PORTRAIT_SIZE / len(rows)
    font_size = cell * 0.88
    parts = [
        f'<g fill="{INK}" stroke="{INK}" stroke-width="0.24" '
        f'stroke-linejoin="round" font-family="{MONO}">'
    ]
    for index, row in enumerate(rows):
        baseline = PORTRAIT_Y + (index + 1) * cell - cell * 0.18
        if static:
            attrs = ""
        else:
            delay = REVEAL_START + REVEAL_SPAN * index / max(len(rows) - 1, 1)
            attrs = (
                f' class="reveal" style="animation-delay:{delay:.3f}s"'
            )
        escaped_row = row.replace(" ", "\u00a0")
        parts.append(
            f'<text{attrs} xml:space="preserve" x="{PORTRAIT_X}" y="{baseline:.2f}" '
            f'font-size="{font_size:.2f}" textLength="{PORTRAIT_SIZE}" '
            f'lengthAdjust="spacing">{escaped_row}</text>'
        )
    parts.append("</g>")
    return "".join(parts)


def build_hero(rows: list[str], static: bool = False) -> str:
    css = ""
    if not static:
        # Base opacity stays 1 so a renderer that ignores CSS animation still
        # shows the finished portrait; the backwards fill hides each row only
        # while its own fade is pending.
        css = (
            "@keyframes print{from{opacity:0}to{opacity:1}}"
            ".reveal{opacity:1;animation:print "
            f"{REVEAL_DURATION:.2f}s ease-out backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".reveal{animation:none!important;opacity:1!important}}"
        )

    role = escape(ROLE)
    name = []
    for text, italic, x, baseline in NAME_LINES:
        style = ' font-style="italic"' if italic else ""
        name.append(
            f'<text x="{x}" y="{baseline}" font-family="{SERIF}"{style} '
            f'font-size="{NAME_SIZE}" letter-spacing="{NAME_TRACK}" '
            f'fill="{INK}">{escape(text)}</text>'
        )
    name_markup = "".join(name)

    body = f"""
<rect width="{CARD_WIDTH}" height="{CARD_HEIGHT}" rx="{RADIUS}" fill="{PAPER}"/>
<rect x="48" y="46" width="6" height="6" rx="1" fill="{ACCENT}"/>
<text x="62" y="54" font-family="{MONO}" font-size="11.5" letter-spacing="1.1" fill="{MUTED}">{role}</text>
{name_markup}
<text x="48" y="{FOCUS_Y}" font-family="{GEIST}" font-size="{FOCUS_SIZE}" fill="{INK}">{escape(FOCUS)}</text>
<text x="48" y="{STACK_Y}" font-family="{GEIST}" font-size="15" fill="{INK}">{escape(STACK)}</text>
<text x="48" y="{RANK_Y}" font-family="{MONO}" font-size="12.5" letter-spacing="1" fill="{MUTED}">{escape(RANK)} (<tspan fill="{ACCENT}">{escape(RANK_DETAIL)}</tspan>)</text>
{portrait_markup(rows, static)}
""".strip()

    label = (
        f"{DISPLAY_NAME}, Technical Head at IEEE Student Branch GEHU. Focused on "
        "systems, algorithms and applied machine learning. TCS CodeVita S13 top 9 percent."
    )
    return svg_document(CARD_WIDTH, CARD_HEIGHT, body, css, label)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--portrait", type=Path, default=PORTRAIT)
    parser.add_argument(
        "--static", action="store_true", help="omit the reveal animation"
    )
    args = parser.parse_args()

    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)
    rows = load_rows(args.portrait)
    svg = build_hero(rows, static=static)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding="utf-8")
    print(
        f"wrote {args.out} ({len(svg.encode('utf-8')) // 1024} KB, "
        f"{len(rows)}x{len(rows[0])} portrait, {'static' if static else 'animated'})"
    )


if __name__ == "__main__":
    main()
