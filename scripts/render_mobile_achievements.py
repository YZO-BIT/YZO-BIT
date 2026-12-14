#!/usr/bin/env python3
"""Render the narrow-screen achievement stack.

The owner-confirmed achievement content, order, colours and card styling are
reused from the desktop renderer. Only the layout changes from a 2x2 grid to
four readable, vertically stacked cards.
"""

from __future__ import annotations

try:
    from .editorial import (
        INK,
        MONO,
        PAPER,
        RADIUS,
        SERIF,
        GEIST,
        escape,
    )
    from .mobile_common import WIDTH as MOBILE_WIDTH
    from .mobile_common import accessible_svg, wrap_words
    from .render_achievements import ACHIEVEMENTS, REVEAL_DURATION, REVEAL_START, REVEAL_STEP
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        INK,
        MONO,
        PAPER,
        RADIUS,
        SERIF,
        GEIST,
        escape,
    )
    from mobile_common import WIDTH as MOBILE_WIDTH  # type: ignore
    from mobile_common import accessible_svg, wrap_words  # type: ignore
    from render_achievements import (  # type: ignore
        ACHIEVEMENTS,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
    )

WIDTH = MOBILE_WIDTH
HEIGHT = 1122
CARD_X = 24
CARD_W = 392
CARD_H = 244
CARD_GAP = 16
CARD_PAD = 24
ROW_TOP = 82

HEADING_W = 320
HEADING_H = 66
HEADING_SIZE = 30

CATEGORY_SIZE = 16
RESULT_SIZE = 36
TITLE_SIZE = 24
DESCRIPTION_SIZE = 17


def build_mobile_achievements_svg(static: bool = False) -> str:
    """Build the mobile achievement stack from the confirmed content."""
    parts: list[str] = []
    parts.append(
        f'<g class="heading">'
        f'<rect x="0" y="0" width="{HEADING_W}" height="{HEADING_H}" '
        f'rx="{RADIUS}" fill="{PAPER}"/>'
        f'<text class="major" x="24" y="44" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="-0.4" fill="{INK}">'
        f"<tspan>Selected </tspan>"
        f'<tspan font-style="italic">achievements.</tspan>'
        f"</text></g>"
    )

    for index, card in enumerate(ACHIEVEMENTS):
        x = CARD_X
        y = ROW_TOP + index * (CARD_H + CARD_GAP)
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
            f'<text class="metadata" x="{x + CARD_PAD}" y="{y + 32}" '
            f'font-family="{MONO}" font-size="{CATEGORY_SIZE}" letter-spacing="0.8" '
            f'fill="{card["text"]}">{escape(card["category"])}</text>'
        )
        parts.append(
            f'<text class="achievement-result" x="{x + CARD_PAD}" y="{y + 88}" '
            f'font-family="{SERIF}" font-size="{RESULT_SIZE}" letter-spacing="-1" '
            f'fill="{card["text"]}">'
            f"<tspan>{escape(card['stat'][0])}</tspan>"
            f'<tspan font-style="italic">{escape(card["stat"][1])}</tspan>'
            f"</text>"
        )

        title_lines = wrap_words(card["title"], TITLE_SIZE, CARD_W - 2 * CARD_PAD)
        for line_index, line in enumerate(title_lines):
            parts.append(
                f'<text class="card-heading" x="{x + CARD_PAD}" '
                f'y="{y + 128 + line_index * 28}" font-family="{GEIST}" '
                f'font-size="{TITLE_SIZE}" fill="{card["text"]}">'
                f"{escape(line)}</text>"
            )

        description_lines = wrap_words(
            card["description_text"], DESCRIPTION_SIZE, CARD_W - 2 * CARD_PAD
        )
        for line_index, line in enumerate(description_lines):
            parts.append(
                f'<text class="body" x="{x + CARD_PAD}" '
                f'y="{y + 184 + line_index * 23}" font-family="{GEIST}" '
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
    return accessible_svg(WIDTH, HEIGHT, "".join(parts), css, label, description)
