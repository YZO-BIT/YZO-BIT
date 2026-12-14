#!/usr/bin/env python3
"""Render the owner-confirmed achievement cards as a standalone SVG section.

Every claim below is owner-confirmed; the renderer never invents rankings,
qualifiers or extra achievements. The section is a two-by-two grid of colour
cards with a light heading surface, so it stays readable on both light and
dark GitHub backgrounds.

Usage:
    python scripts/render_achievements.py [--out cards/achievements.svg]
    STATIC=1 python scripts/render_achievements.py --out <preview.svg>
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

try:
    from .editorial import (
        INK,
        MONO,
        PAPER,
        RADIUS,
        SERIF,
        GEIST,
        escape,
        font_face_css,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        INK,
        MONO,
        PAPER,
        RADIUS,
        SERIF,
        GEIST,
        escape,
        font_face_css,
    )

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "cards" / "achievements.svg"

WIDTH = 880
CARD_W = 432
CARD_H = 224
CARD_GAP = 16
CARD_PAD = 28

# Heading sits on a light paper surface: the text colour then stays readable
# on light and dark GitHub backgrounds alike.
HEADING_W = 272
HEADING_H = 54
HEADING_SIZE = 28
HEADING_PAD = 26
HEADING_BASELINE = 36

ROW_TOP = HEADING_H + CARD_GAP  # 70
ROW_BOTTOM = ROW_TOP + CARD_H + CARD_GAP  # 310
HEIGHT = ROW_BOTTOM + CARD_H  # 534

# Card typography
CATEGORY_SIZE = 12
CATEGORY_TRACK = 1
STAT_SIZE = 54
STAT_TRACK = -1.5
TITLE_SIZE = 18
DESCRIPTION_SIZE = 15
CATEGORY_Y = 38
STAT_Y = 106
TITLE_Y = 144
DESCRIPTION_Y = 174
DESCRIPTION_STEP = 22

# Reveal: one calm sequential entrance, ~1.02 s end to end.
REVEAL_START = 0.08
REVEAL_STEP = 0.18
REVEAL_DURATION = 0.40

NBSP = "\u00a0"

ACHIEVEMENTS = (
    {
        "category": "COMPETITIVE PROGRAMMING",
        "stat": ("Top" + NBSP, "9%"),
        "title": "TCS CodeVita S13",
        "description_text": "",
        "description": (),
        "background": "#304ffe",
        "text": "#ffffff",
    },
    {
        "category": "NATIONAL HACKATHON",
        "stat": ("16th", NBSP + "/ 200+"),
        "title": "SAARTHI25 National Hackathon",
        "description_text": "AI Accessibility track; shortlisted Top 30 nationwide.",
        "description": (
            "AI Accessibility track; shortlisted",
            "Top 30 nationwide.",
        ),
        "background": "#f03830",
        "text": "#111111",
    },
    {
        "category": "72-HOUR HACKATHON",
        "stat": ("14th", NBSP + "/ 100"),
        "title": "Graphathon",
        "description_text": (
            "National Level Hackathon; team shortlisted Top 50 at the 48-hour checkpoint."
        ),
        "description": (
            "National Level Hackathon; team shortlisted",
            "Top 50 at the 48-hour checkpoint.",
        ),
        "background": "#ffc928",
        "text": "#111111",
    },
    {
        "category": "MACHINE LEARNING",
        "stat": ("7th", NBSP + "place"),
        "title": "State-Level Machine Learning Challenge",
        "description_text": "Graphic Era Hill University.",
        "description": ("Graphic Era Hill University.",),
        "background": "#d3e7d4",
        "text": "#111111",
    },
)


def card_positions() -> list[tuple[int, int]]:
    """Top-left corner of every card in reading order."""
    return [
        (0, ROW_TOP),
        (CARD_W + CARD_GAP, ROW_TOP),
        (0, ROW_BOTTOM),
        (CARD_W + CARD_GAP, ROW_BOTTOM),
    ]


def build_achievements_svg(static: bool = False) -> str:
    """Build the achievement section from the confirmed content."""
    parts: list[str] = []

    # Heading on a light surface.
    parts.append(
        f'<g class="heading">'
        f'<rect x="0" y="0" width="{HEADING_W}" height="{HEADING_H}" '
        f'rx="{RADIUS}" fill="{PAPER}"/>'
        f'<text x="{HEADING_PAD}" y="{HEADING_BASELINE}" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="-0.4" fill="{INK}">'
        f"<tspan>Selected{NBSP}</tspan>"
        f'<tspan font-style="italic">achievements.</tspan>'
        f"</text></g>"
    )

    for index, (card, (x, y)) in enumerate(zip(ACHIEVEMENTS, card_positions())):
        delay = REVEAL_START + REVEAL_STEP * index
        attrs = ' class="card"'
        if not static:
            attrs += f' style="animation-delay:{delay:.3f}s"'
        card_title = "{} — {}{}".format(card["title"], card["stat"][0], card["stat"][1])
        parts.append(f"<g{attrs}>")
        parts.append(
            f'<rect x="{x}" y="{y}" width="{CARD_W}" height="{CARD_H}" '
            f'rx="{RADIUS}" fill="{card["background"]}"/>'
        )
        parts.append(f"<title>{escape(card_title)}</title>")
        parts.append(
            f'<text x="{x + CARD_PAD}" y="{y + CATEGORY_Y}" font-family="{MONO}" '
            f'font-size="{CATEGORY_SIZE}" letter-spacing="{CATEGORY_TRACK}" '
            f'fill="{card["text"]}">{escape(card["category"])}</text>'
        )
        parts.append(
            f'<text x="{x + CARD_PAD}" y="{y + STAT_Y}" font-family="{SERIF}" '
            f'font-size="{STAT_SIZE}" letter-spacing="{STAT_TRACK}" '
            f'fill="{card["text"]}">'
            f"<tspan>{escape(card['stat'][0])}</tspan>"
            f'<tspan font-style="italic">{escape(card["stat"][1])}</tspan>'
            f"</text>"
        )
        parts.append(
            f'<text x="{x + CARD_PAD}" y="{y + TITLE_Y}" font-family="{GEIST}" '
            f'font-size="{TITLE_SIZE}" fill="{card["text"]}">'
            f"{escape(card['title'])}</text>"
        )
        for line_index, line in enumerate(card["description"]):
            baseline = y + DESCRIPTION_Y + DESCRIPTION_STEP * line_index
            parts.append(
                f'<text x="{x + CARD_PAD}" y="{baseline}" font-family="{GEIST}" '
                f'font-size="{DESCRIPTION_SIZE}" fill="{card["text"]}">'
                f"{escape(line)}</text>"
            )
        parts.append("</g>")

    css = ""
    if not static:
        css = (
            "@keyframes rise{from{opacity:0;transform:translateY(8px)}"
            "to{opacity:1;transform:translateY(0)}}"
            ".card{opacity:1;"
            f"animation:rise {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".card{animation:none!important;opacity:1!important;transform:none!important}}"
        )

    label = "Selected achievements"
    description = (
        "Four owner-confirmed achievements. Competitive programming: TCS CodeVita S13, "
        "top 9 percent. National hackathon: SAARTHI25 National Hackathon, 16th of 200 "
        "plus teams, AI Accessibility track, shortlisted top 30 nationwide. 72-hour "
        "hackathon: Graphathon, 14th of 100 teams, national level, team shortlisted top "
        "50 at the 48-hour checkpoint. Machine learning: State-Level Machine Learning "
        "Challenge, 7th place, Graphic Era Hill University."
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-labelledby="achievements-title achievements-desc">'
        f'<title id="achievements-title">{escape(label)}</title>'
        f'<desc id="achievements-desc">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f"{''.join(parts)}"
        f"</svg>"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--static", action="store_true", help="omit the card entrance animation"
    )
    args = parser.parse_args()

    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)

    svg = build_achievements_svg(static=static)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding="utf-8")
    print(
        f"wrote {args.out} ({len(svg.encode('utf-8')) // 1024} KB, "
        f"{len(ACHIEVEMENTS)} cards, {'static' if static else 'animated'})"
    )


if __name__ == "__main__":
    main()
