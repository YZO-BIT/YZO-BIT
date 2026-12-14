#!/usr/bin/env python3
"""Render the three verified contribution cards.

Only MemSim, SAARTHI-26 and ieee.web are included. Each card describes a
contribution that is supported by repository history; ownership, merge and
licensing claims are deliberately narrow. MemSim is marked as a public commit
that is not merged to upstream main, and no card claims a license.

Each contribution is a standalone SVG so the README can wrap it in its own
link; the SVGs themselves contain no links.

Usage:
    python scripts/render_contributions.py [--out-dir cards]
    STATIC=1 python scripts/render_contributions.py --out-dir <preview-dir>
"""

from __future__ import annotations

import argparse
import os
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont

try:
    from .editorial import (
        FONT_DIR,
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        escape,
        font_face_css,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        FONT_DIR,
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        escape,
        font_face_css,
    )

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = ROOT / "cards"

# Three-column geometry.
WIDTH = 880
CARD_GAP = 16
CARD_W = (WIDTH - 2 * CARD_GAP) / 3  # 282.666...
CARD_H = 260
CARD_PAD = 24
CONTENT_W = CARD_W - 2 * CARD_PAD  # 234.666...

# Heading chip: same treatment as the project heading.
HEADING_W = 320
HEADING_H = 54
HEADING_SIZE = 28
HEADING_TRACK = -0.4
HEADING_PAD = 26
HEADING_BASELINE = 36

# Card typography and vertical rhythm.
CATEGORY_SIZE = 11
CATEGORY_TRACK = 1.0
SQUARE = 8
LABEL_TEXT_DX = 16
TITLE_SIZE = 32
TITLE_TRACK = -0.5
DESC_SIZE = 14.5
DESC_TRACK = 0.0
DESC_LH = 20
META_SIZE = 10
META_TRACK = 0.2
CLASS_SIZE = 9.5
CLASS_TRACK = 0.7

CATEGORY_Y = 33
TITLE_Y = 73
DESC_Y = 97
RULE_Y = 194
META_Y = 214
CLASS_Y = 232

# Reveal: three calm beats, ~1.26 s end to end.
REVEAL_START = 0.30
REVEAL_STEP = 0.24
REVEAL_DURATION = 0.48

SEPARATOR = " \u00b7 "

CONTRIBUTIONS = (
    {
        "slug": "contribution-memsim",
        "file": "contribution-memsim.svg",
        "category": "SYSTEMS ENGINEERING",
        "title": "MemSim",
        "description": (
            "Phase 5 commit adding the Optimal page-replacement policy and "
            "expanded C++20 engine tests for the dual-layer memory simulator."
        ),
        "meta": "C++20" + SEPARATOR + "CMake" + SEPARATOR + "Engine tests",
        "classification": "PUBLIC COMMIT" + SEPARATOR + "NOT MERGED",
        "repo": (
            "https://github.com/abhinavv-codes/MemSim/commit/"
            "fc7b1f15eed3b5f50c36085bc72cbd5c278c972f"
        ),
        "repo_slug": "abhinavv-codes/MemSim",
        "accent": "#304ffe",
        "aria": "MemSim \u2014 systems engineering contribution",
        "alt": "MemSim \u2014 Phase 5 C++20 engine contribution",
        "evidence": (
            "Public commit fc7b1f1 by YZO-BIT in abhinavv-codes/MemSim; no "
            "license file is present and the commit is not merged to upstream "
            "main."
        ),
    },
    {
        "slug": "contribution-saarthi",
        "file": "contribution-saarthi.svg",
        "category": "FRONTEND ENGINEERING",
        "title": "SAARTHI-26",
        "description": (
            "Initial React and TypeScript frontend for the SAARTHI-26 "
            "hackathon portal, followed by repository cleanup and "
            "architecture documentation."
        ),
        "meta": "React 19" + SEPARATOR + "TypeScript" + SEPARATOR + "Vite",
        "classification": "INITIAL FRONTEND CONTRIBUTION",
        "repo": "https://github.com/IEEE-Student-Branch-GEHU/SAARTHI-26",
        "repo_slug": "IEEE-Student-Branch-GEHU/SAARTHI-26",
        "accent": "#f03830",
        "aria": "SAARTHI-26 \u2014 frontend engineering contribution",
        "alt": "SAARTHI-26 \u2014 React and TypeScript hackathon portal frontend",
        "evidence": (
            "Five commits by YZO-BIT in IEEE-Student-Branch-GEHU/SAARTHI-26, "
            "beginning with 25c9f77, the initial React, TypeScript and Vite "
            "frontend."
        ),
    },
    {
        "slug": "contribution-ieee-web",
        "file": "contribution-ieee-web.svg",
        "category": "MEMBER PROFILES",
        "title": "ieee.web",
        "description": (
            "Merged PR #90 adding public member profiles with permanent QR "
            "codes to the IEEE GEHU website."
        ),
        "meta": "Next.js" + SEPARATOR + "React" + SEPARATOR + "QR"
        + SEPARATOR + "Express",
        "classification": "MERGED PULL REQUEST" + SEPARATOR + "#90",
        "repo": "https://github.com/IEEE-Student-Branch-GEHU/ieee.web/pull/90",
        "repo_slug": "IEEE-Student-Branch-GEHU/ieee.web",
        "accent": "#ffc928",
        "aria": "ieee.web \u2014 member profiles contribution",
        "alt": "ieee.web \u2014 public member profiles with permanent QR codes",
        "evidence": (
            "Pull request #90 by YZO-BIT in IEEE-Student-Branch-GEHU/ieee.web, "
            "merged as 5308d87 on 2026-10-20."
        ),
    },
)

_FONT_FILES = {
    ("serif", "normal"): "instrument-serif-400.woff",
    ("serif", "italic"): "instrument-serif-400-italic.woff",
    ("sans", "normal"): "geist-400.woff",
    ("mono", "normal"): "geist-mono-400.woff",
}


def fmt(value: float) -> str:
    """Compact fixed-point number for SVG attributes."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return text or "0"


@lru_cache(maxsize=4)
def _font(filename: str) -> TTFont:
    path = FONT_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing font file: {path}")
    return TTFont(path)


def measure(
    text: str,
    size: float,
    track: float = 0.0,
    filename: str = "geist-400.woff",
) -> float:
    """Advance width of ``text`` in user units, from the real font metrics."""
    font = _font(filename)
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    width = 0.0
    for char in text:
        width += glyphs[cmap[ord(char)]].width * scale + track
    return width - (track if text else 0.0)


def wrap_text(
    text: str, size: float, max_width: float, track: float = 0.0
) -> list[str]:
    """Greedy wrap on word boundaries using measured Geist advances."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = word if not current else current + " " + word
        if current and measure(candidate, size, track) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def description_lines(contribution: dict[str, object]) -> list[str]:
    return wrap_text(
        str(contribution["description"]), DESC_SIZE, CONTENT_W, DESC_TRACK
    )


def reveal_delay(index: int) -> float:
    return REVEAL_START + REVEAL_STEP * index


def build_heading_svg() -> str:
    """Build the standalone 'Open-source contributions.' heading chip."""
    heading = "Open-source " + "contributions."
    width = measure(
        "Open-source ", HEADING_SIZE, HEADING_TRACK, "instrument-serif-400.woff"
    ) + measure(
        "contributions.",
        HEADING_SIZE,
        HEADING_TRACK,
        "instrument-serif-400-italic.woff",
    )
    assert width - HEADING_TRACK <= HEADING_W - 2 * HEADING_PAD

    parts = [
        '<g class="heading">',
        f'<rect x="0" y="0" width="{HEADING_W}" height="{HEADING_H}" '
        f'rx="{RADIUS}" fill="{PAPER}"/>',
        f'<text x="{HEADING_PAD}" y="{HEADING_BASELINE}" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="{HEADING_TRACK}" '
        f'fill="{INK}"><tspan>Open-source </tspan>'
        f'<tspan font-style="italic">contributions.</tspan></text>',
        "</g>",
    ]

    label = "Open-source contributions"
    description = (
        "Section heading for three verified contribution cards: MemSim, "
        "SAARTHI-26 and ieee.web."
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{HEADING_W}" '
        f'height="{HEADING_H}" viewBox="0 0 {HEADING_W} {HEADING_H}" '
        f'role="img" aria-labelledby="contributions-heading-title '
        f'contributions-heading-desc">'
        f'<title id="contributions-heading-title">{escape(label)}</title>'
        f'<desc id="contributions-heading-desc">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}]]></style>"
        f"{''.join(parts)}"
        f"</svg>"
    )


def build_contribution_svg(
    contribution: dict[str, object], index: int, static: bool = False
) -> str:
    """Build one standalone contribution card from verified copy."""
    lines = description_lines(contribution)
    assert 2 <= len(lines) <= 5, contribution["title"]
    for line in lines:
        assert measure(line, DESC_SIZE, DESC_TRACK) <= CONTENT_W, line
    assert measure(
        str(contribution["title"]),
        TITLE_SIZE,
        TITLE_TRACK,
        "instrument-serif-400.woff",
    ) <= CONTENT_W, contribution["title"]
    assert measure(
        str(contribution["meta"]), META_SIZE, META_TRACK, "geist-mono-400.woff"
    ) <= CONTENT_W, contribution["meta"]
    assert measure(
        str(contribution["classification"]),
        CLASS_SIZE,
        CLASS_TRACK,
        "geist-mono-400.woff",
    ) <= CONTENT_W - 20, contribution["classification"]

    slug = str(contribution["slug"])
    title_id = f"{slug}-title"
    desc_id = f"{slug}-desc"
    label = str(contribution["aria"])
    description = (
        f"{contribution['title']}. {contribution['description']} "
        f"Stack: {str(contribution['meta']).replace(SEPARATOR, ', ')}. "
        f"Classification: {str(contribution['classification']).lower()}. "
        f"{contribution['evidence']}"
    )

    attrs = ' class="contribution"'
    if not static:
        attrs += f' style="animation-delay:{reveal_delay(index):.3f}s"'

    right = CARD_W - CARD_PAD
    arrow_left = right - 12
    parts = [
        f"<g{attrs}>",
        f'<rect x="0" y="0" width="{fmt(CARD_W)}" height="{CARD_H}" '
        f'rx="{RADIUS}" fill="{PAPER}"/>',
        f'<rect x="{CARD_PAD}" y="{CARD_PAD}" width="{SQUARE}" '
        f'height="{SQUARE}" rx="2" fill="{contribution["accent"]}"/>',
        f'<text x="{CARD_PAD + LABEL_TEXT_DX}" y="{CATEGORY_Y}" '
        f'font-family="{MONO}" font-size="{CATEGORY_SIZE}" '
        f'letter-spacing="{CATEGORY_TRACK}" fill="{INK}">'
        f'{escape(str(contribution["category"]))}</text>',
        f'<text x="{CARD_PAD}" y="{TITLE_Y}" font-family="{SERIF}" '
        f'font-size="{TITLE_SIZE}" letter-spacing="{TITLE_TRACK}" fill="{INK}">'
        f'{escape(str(contribution["title"]))}</text>',
    ]
    for line_index, line in enumerate(lines):
        parts.append(
            f'<text x="{CARD_PAD}" y="{DESC_Y + DESC_LH * line_index}" '
            f'font-family="{GEIST}" font-size="{DESC_SIZE}" '
            f'letter-spacing="{DESC_TRACK}" fill="{MUTED}">{escape(line)}</text>'
        )
    parts.extend(
        [
            f'<line x1="{CARD_PAD}" y1="{RULE_Y}" x2="{fmt(right)}" '
            f'y2="{RULE_Y}" stroke="{RULE}" stroke-width="1"/>',
            f'<text x="{CARD_PAD}" y="{META_Y}" font-family="{MONO}" '
            f'font-size="{META_SIZE}" letter-spacing="{META_TRACK}" '
            f'fill="{INK}">{escape(str(contribution["meta"]))}</text>',
            f'<text x="{CARD_PAD}" y="{CLASS_Y}" font-family="{MONO}" '
            f'font-size="{CLASS_SIZE}" letter-spacing="{CLASS_TRACK}" '
            f'fill="{MUTED}">{escape(str(contribution["classification"]))}</text>',
            f'<path d="M{fmt(arrow_left)} 232 L{fmt(right)} 220 '
            f'M{fmt(arrow_left + 4)} 220 H{fmt(right)} V228" fill="none" '
            f'stroke="{MUTED}" stroke-width="1.2" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true"/>',
            "</g>",
        ]
    )

    css = ""
    if not static:
        css = (
            "@keyframes rise{from{opacity:0;transform:translateY(6px)}"
            "to{opacity:1;transform:translateY(0)}}"
            ".contribution{opacity:1;"
            f"animation:rise {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".contribution{animation:none!important;opacity:1!important;"
            "transform:none!important}}"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{fmt(CARD_W)}" '
        f'height="{CARD_H}" viewBox="0 0 {fmt(CARD_W)} {CARD_H}" role="img" '
        f'aria-labelledby="{title_id} {desc_id}">'
        f'<title id="{title_id}">{escape(label)}</title>'
        f'<desc id="{desc_id}">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f"{''.join(parts)}"
        f"</svg>"
    )


def outputs(static: bool = False) -> dict[str, str]:
    """All four standalone SVGs keyed by filename, in stable order."""
    rendered: dict[str, str] = {
        "contributions-heading.svg": build_heading_svg()
    }
    for index, contribution in enumerate(CONTRIBUTIONS):
        rendered[str(contribution["file"])] = build_contribution_svg(
            contribution, index, static=static
        )
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--static", action="store_true", help="omit the card reveal animation"
    )
    args = parser.parse_args()

    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for filename, svg in outputs(static=static).items():
        path = args.out_dir / filename
        path.write_text(svg, encoding="utf-8")
        print(
            f"wrote {path} ({len(svg.encode('utf-8')) // 1024} KB, "
            f"{'static' if static else 'animated'})"
        )


if __name__ == "__main__":
    main()
