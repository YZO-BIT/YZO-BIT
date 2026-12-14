#!/usr/bin/env python3
"""Render the editorial technical-skills section as a standalone SVG.

The four categories and the core stack are owner-confirmed. Skill names are
wrapped with real glyph advances from the embedded Geist subset, so no line is
clipped and no name is split. The card uses one rounded paper surface; the
outer corners stay transparent.

Usage:
    python scripts/render_skills.py [--out cards/skills.svg]
    STATIC=1 python scripts/render_skills.py --out <preview.svg>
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
DEFAULT_OUTPUT = ROOT / "cards" / "skills.svg"

WIDTH = 880
PAD = 40
COL_GAP = 32
COL_W = (WIDTH - 2 * PAD - COL_GAP) // 2  # 384

# Category accents, in the confirmed order.
CATEGORIES = (
    {
        "label": "USED IN PRODUCTION",
        "accent": "#304ffe",
        "skills": (
            "FastAPI",
            "React.js",
            "Spring Boot",
            "PostgreSQL",
            "OpenCV",
            "JWT/RBAC",
            "REST APIs",
        ),
    },
    {
        "label": "STRONG",
        "accent": "#f03830",
        "skills": (
            "Python",
            "JavaScript",
            "Java",
            "C++",
            "Node.js",
            "Pandas",
            "NumPy",
            "Scikit-learn",
            "PyTorch",
            "Git",
        ),
    },
    {
        "label": "FAMILIAR",
        "accent": "#ffc928",
        "skills": (
            "TensorFlow",
            "NLP/TF-IDF",
            "ARIMA/SARIMA",
            "Docker",
            "Postman",
        ),
    },
    {
        "label": "CONCEPTS",
        "accent": "#30a14e",
        "skills": (
            "Low-latency system design",
            "JWT/RBAC auth",
            "OOP",
            "DSA",
            "Database design",
            "Agile/Scrum",
        ),
    },
)

CORE_STACK = ("C/C++", "Python", "TypeScript", "Java")

SEPARATOR = " \u00b7 "

# Header
EYEBROW = "TECHNICAL TOOLKIT"
EYEBROW_SIZE = 10
EYEBROW_TRACK = 1.3
EYEBROW_Y = 44
HEADING_SIZE = 46
HEADING_TRACK = -0.8
HEADING_Y = 92

# Category blocks
LABEL_SIZE = 12
LABEL_TRACK = 1
SQUARE = 8
LABEL_TEXT_DX = 16
RULE_DY = 13
SKILL_SIZE = 17
SKILL_TRACK = 0
SKILL_FIRST_DY = 42
SKILL_LH = 23
ROW_LABEL_Y = (150, 265)

# Core stack footer
FOOTER_RULE_Y = 371
FOOTER_LABEL_Y = 397
CORE_SIZE = 28
CORE_TRACK = -0.3
CORE_Y = 437

HEIGHT = 486

# Reveal: four calm beats, ~1.12 s end to end.
REVEAL_START = 0.10
REVEAL_STEP = 0.20
REVEAL_DURATION = 0.42

_TTF = "geist-400.woff"


@lru_cache(maxsize=4)
def _font(filename: str) -> TTFont:
    path = FONT_DIR / filename
    if not path.is_file():
        raise FileNotFoundError(f"Missing font file: {path}")
    return TTFont(path)


def measure(text: str, size: float, track: float = 0.0, filename: str = _TTF) -> float:
    """Advance width of ``text`` in user units, from the real font metrics."""
    font = _font(filename)
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    width = 0.0
    for char in text:
        width += glyphs[cmap[ord(char)]].width * scale + track
    return width - (track if text else 0.0)


def wrap_skills(skills: tuple[str, ...], size: float, max_width: float) -> list[str]:
    """Greedy wrap on middle-dot boundaries using measured advances."""
    lines: list[str] = []
    current = ""
    for skill in skills:
        candidate = skill if not current else current + SEPARATOR + skill
        if current and measure(candidate, size) > max_width:
            lines.append(current)
            current = skill
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def category_positions() -> list[tuple[int, int]]:
    """Top-left anchor (column x, label baseline) of every category block."""
    positions = []
    for index, _ in enumerate(CATEGORIES):
        column = index % 2
        row = index // 2
        positions.append((PAD + column * (COL_W + COL_GAP), ROW_LABEL_Y[row]))
    return positions


def build_skills_svg(static: bool = False) -> str:
    """Build the skills card from the confirmed content."""
    # Verify the measured layout up front so content can never be clipped.
    for category in CATEGORIES:
        lines = wrap_skills(category["skills"], SKILL_SIZE, COL_W)
        assert lines, category["label"]
        for line in lines:
            assert measure(line, SKILL_SIZE) <= COL_W, line
        joined = SEPARATOR.join(lines).split(SEPARATOR)
        assert tuple(joined) == category["skills"], category["label"]

    parts: list[str] = []

    # Header ----------------------------------------------------------------
    parts.append(
        f'<text x="{PAD}" y="{EYEBROW_Y}" font-family="{MONO}" '
        f'font-size="{EYEBROW_SIZE}" letter-spacing="{EYEBROW_TRACK}" '
        f'fill="{MUTED}">{EYEBROW}</text>'
    )
    parts.append(
        f'<text x="{PAD}" y="{HEADING_Y}" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="{HEADING_TRACK}" fill="{INK}">'
        f"<tspan>What I </tspan>"
        f'<tspan font-style="italic">work with.</tspan>'
        f"</text>"
    )

    # Category blocks -------------------------------------------------------
    for index, (category, (x, label_y)) in enumerate(
        zip(CATEGORIES, category_positions())
    ):
        delay = REVEAL_START + REVEAL_STEP * index
        attrs = ' class="category"'
        if not static:
            attrs += f' style="animation-delay:{delay:.3f}s"'
        parts.append(f"<g{attrs}>")
        parts.append(
            f'<rect x="{x}" y="{label_y - SQUARE / 2 - 0.5}" width="{SQUARE}" '
            f'height="{SQUARE}" rx="2" fill="{category["accent"]}"/>'
        )
        parts.append(
            f'<text x="{x + LABEL_TEXT_DX}" y="{label_y}" font-family="{MONO}" '
            f'font-size="{LABEL_SIZE}" letter-spacing="{LABEL_TRACK}" '
            f'fill="{INK}">{escape(category["label"])}</text>'
        )
        parts.append(
            f'<line x1="{x}" y1="{label_y + RULE_DY}" '
            f'x2="{x + COL_W}" y2="{label_y + RULE_DY}" '
            f'stroke="{RULE}" stroke-width="1"/>'
        )
        for line_index, line in enumerate(
            wrap_skills(category["skills"], SKILL_SIZE, COL_W)
        ):
            baseline = label_y + SKILL_FIRST_DY + SKILL_LH * line_index
            parts.append(
                f'<text x="{x}" y="{baseline}" font-family="{GEIST}" '
                f'font-size="{SKILL_SIZE}" letter-spacing="{SKILL_TRACK}" '
                f'fill="{INK}">{escape(line)}</text>'
            )
        parts.append("</g>")

    # Core stack footer -----------------------------------------------------
    parts.append(
        f'<line x1="{PAD}" y1="{FOOTER_RULE_Y}" x2="{WIDTH - PAD}" '
        f'y2="{FOOTER_RULE_Y}" stroke="{RULE}" stroke-width="1"/>'
    )
    parts.append(
        f'<text x="{PAD}" y="{FOOTER_LABEL_Y}" font-family="{MONO}" '
        f'font-size="{LABEL_SIZE}" letter-spacing="{LABEL_TRACK}" '
        f'fill="{INK}">CORE STACK</text>'
    )
    parts.append(
        f'<text x="{PAD}" y="{CORE_Y}" font-family="{SERIF}" '
        f'font-size="{CORE_SIZE}" letter-spacing="{CORE_TRACK}" fill="{INK}">'
        f"{escape(', '.join(CORE_STACK))}</text>"
    )

    css = ""
    if not static:
        css = (
            "@keyframes rise{from{opacity:0;transform:translateY(6px)}"
            "to{opacity:1;transform:translateY(0)}}"
            ".category{opacity:1;"
            f"animation:rise {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".category{animation:none!important;opacity:1!important;transform:none!important}}"
        )

    label = "What I work with — technical skills"
    description_parts = []
    for category in CATEGORIES:
        description_parts.append(
            f"{category['label'].title()}: {', '.join(category['skills'])}"
        )
    description_parts.append(f"Core stack: {', '.join(CORE_STACK)}")
    description = (
        "Owner-confirmed technical skills. " + ". ".join(description_parts) + "."
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-labelledby="skills-title skills-desc">'
        f'<title id="skills-title">{escape(label)}</title>'
        f'<desc id="skills-desc">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}" fill="{PAPER}"/>'
        f"{''.join(parts)}"
        f"</svg>"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--static", action="store_true", help="omit the category reveal animation"
    )
    args = parser.parse_args()

    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)

    svg = build_skills_svg(static=static)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding="utf-8")
    total = sum(len(category["skills"]) for category in CATEGORIES)
    print(
        f"wrote {args.out} ({len(svg.encode('utf-8')) // 1024} KB, "
        f"{total} skills in {len(CATEGORIES)} categories, "
        f"{'static' if static else 'animated'})"
    )


if __name__ == "__main__":
    main()
