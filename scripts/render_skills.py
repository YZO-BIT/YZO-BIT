#!/usr/bin/env python3
"""Render the editorial technical-skills section as a standalone SVG.

The categories and core stack are owner-confirmed and organised by technical
domain. Skill names are wrapped with real glyph advances from the embedded
Geist subset, so no line is clipped and no name is split. The card uses one
rounded paper surface; the outer corners stay transparent.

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
FULL_W = WIDTH - 2 * PAD  # 800

# Category accents, in the confirmed order. A category with ``span`` 2 takes a
# full-width row of its own so the two-column grid never leaves an empty cell.
CATEGORIES = (
    {
        "label": "PROGRAMMING",
        "accent": "#304ffe",
        "skills": (
            "Python",
            "C",
            "C++",
            "Java",
            "JavaScript",
            "TypeScript",
            "HTML",
            "CSS",
            "SQL",
        ),
    },
    {
        "label": "AI & MACHINE LEARNING",
        "accent": "#f03830",
        "skills": (
            "Machine Learning",
            "Deep Learning",
            "NLP",
            "Computer Vision",
            "Reinforcement Learning",
            "Generative AI",
            "LLMs",
            "Prompt Engineering",
            "PyTorch",
            "Scikit-learn",
            "Pandas",
            "NumPy",
            "OpenCV",
            "TensorFlow",
            "XGBoost",
            "TF-IDF",
            "ARIMA/SARIMA",
        ),
    },
    {
        "label": "WEB DEVELOPMENT",
        "accent": "#ffc928",
        "skills": (
            "React",
            "React Native",
            "Next.js",
            "Node.js",
            "Express.js",
            "Flask",
            "Django",
            "FastAPI",
            "Spring Boot",
            "REST APIs",
        ),
    },
    {
        "label": "CORE AREAS",
        "accent": "#30a14e",
        "skills": (
            "Data Structures & Algorithms",
            "DBMS",
            "Software Development",
            "Data Analytics",
            "Testing",
            "JWT",
            "RBAC",
            "API Integration",
            "OOP",
            "Database design",
            "Low-latency system design",
            "Agile/Scrum",
        ),
    },
    {
        "label": "OPERATING SYSTEMS",
        "accent": "#6b6b6b",
        "skills": (
            "Windows",
            "Linux (Ubuntu)",
        ),
    },
    {
        "label": "DATABASES",
        "accent": "#304ffe",
        "skills": (
            "MySQL",
            "PostgreSQL",
            "MongoDB",
            "Neo4j",
            "Oracle Database",
            "Firebase",
        ),
    },
    {
        "label": "TOOLS & PLATFORMS",
        "accent": "#f03830",
        "span": 2,
        "skills": (
            "Git",
            "GitHub",
            "VS Code",
            "Cisco Packet Tracer",
            "Google Workspace",
            "Microsoft Office",
            "Canva",
            "Cloudinary",
            "Vercel",
            "Docker",
            "Postman",
            "CMake",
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
CATEGORY_TOP = 150
ROW_GAP = 24

# Core stack footer
FOOTER_GAP = 24
FOOTER_LABEL_DY = 26
CORE_SIZE = 28
CORE_TRACK = -0.3
CORE_DY = 40
FOOTER_BOTTOM = 40

# Reveal: calm beats, ~1.3 s end to end.
REVEAL_START = 0.10
REVEAL_STEP = 0.14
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


def category_width(category: dict[str, object]) -> int:
    """Column width available to a category block."""
    return FULL_W if category.get("span") == 2 else COL_W


def category_lines(category: dict[str, object]) -> list[str]:
    return wrap_skills(category["skills"], SKILL_SIZE, category_width(category))  # type: ignore[arg-type]


def _block_height(category: dict[str, object]) -> int:
    return SKILL_FIRST_DY + SKILL_LH * len(category_lines(category))


def _rows() -> list[list[int]]:
    """Category indices per grid row; a spanning category owns its row."""
    rows: list[list[int]] = []
    pending: list[int] = []
    for index, category in enumerate(CATEGORIES):
        if category.get("span") == 2:
            if pending:
                rows.append(pending)
                pending = []
            rows.append([index])
            continue
        pending.append(index)
        if len(pending) == 2:
            rows.append(pending)
            pending = []
    if pending:
        rows.append(pending)
    return rows


def category_positions() -> list[tuple[int, int]]:
    """Top-left anchor (column x, label baseline) of every category block."""
    positions: dict[int, tuple[int, int]] = {}
    top = CATEGORY_TOP
    for row in _rows():
        for column, index in enumerate(row):
            positions[index] = (PAD + column * (COL_W + COL_GAP), top)
        top += max(_block_height(CATEGORIES[index]) for index in row) + ROW_GAP
    return [positions[index] for index in range(len(CATEGORIES))]


def _last_row_bottom() -> int:
    positions = category_positions()
    return max(
        positions[index][1] + _block_height(CATEGORIES[index])
        for index in _rows()[-1]
    )


def _footer_rule_y() -> int:
    return _last_row_bottom() + FOOTER_GAP


def _layout_height() -> int:
    return _footer_rule_y() + FOOTER_LABEL_DY + CORE_DY + FOOTER_BOTTOM


# Layout values exposed for contract tests; always derived from the content.
HEIGHT = _layout_height()
FOOTER_RULE_Y = _footer_rule_y()


def build_skills_svg(static: bool = False) -> str:
    """Build the skills card from the confirmed content."""
    for category in CATEGORIES:
        lines = category_lines(category)
        width = category_width(category)
        assert lines, category["label"]
        for line in lines:
            assert measure(line, SKILL_SIZE) <= width + 1, (category["label"], line)
        joined = SEPARATOR.join(lines).split(SEPARATOR)
        assert tuple(joined) == category["skills"], category["label"]

    positions = category_positions()
    footer_rule_y = FOOTER_RULE_Y
    footer_label_y = footer_rule_y + FOOTER_LABEL_DY
    core_y = footer_label_y + CORE_DY

    parts: list[str] = []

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

    for index, (category, (x, label_y)) in enumerate(zip(CATEGORIES, positions)):
        delay = REVEAL_START + REVEAL_STEP * index
        width = category_width(category)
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
            f'x2="{x + width}" y2="{label_y + RULE_DY}" '
            f'stroke="{RULE}" stroke-width="1"/>'
        )
        for line_index, line in enumerate(category_lines(category)):
            baseline = label_y + SKILL_FIRST_DY + SKILL_LH * line_index
            parts.append(
                f'<text x="{x}" y="{baseline}" font-family="{GEIST}" '
                f'font-size="{SKILL_SIZE}" letter-spacing="{SKILL_TRACK}" '
                f'fill="{INK}">{escape(line)}</text>'
            )
        parts.append("</g>")

    parts.append(
        f'<line x1="{PAD}" y1="{footer_rule_y}" x2="{WIDTH - PAD}" '
        f'y2="{footer_rule_y}" stroke="{RULE}" stroke-width="1"/>'
    )
    parts.append(
        f'<text x="{PAD}" y="{footer_label_y}" font-family="{MONO}" '
        f'font-size="{LABEL_SIZE}" letter-spacing="{LABEL_TRACK}" '
        f'fill="{INK}">CORE STACK</text>'
    )
    parts.append(
        f'<text x="{PAD}" y="{core_y}" font-family="{SERIF}" '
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

    label = "What I work with - technical skills"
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
