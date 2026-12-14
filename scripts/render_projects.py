#!/usr/bin/env python3
"""Render the two owner-approved original-project cards.

Only SmartSlot and Device Fault Detection are included. Copy, stack lines and
classifications are fixed by the owner; the renderer never adds rankings,
stars, deployment claims or invented metrics. Both cards share one measured
layout so their content and metadata baselines line up exactly.

Each project is a standalone 432x240 SVG so the README can wrap it in its own
link; the SVGs themselves contain no links.

Usage:
    python scripts/render_projects.py [--out-dir cards]
    STATIC=1 python scripts/render_projects.py --out-dir <preview-dir>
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

# Two-column geometry.
WIDTH = 880
CARD_W = 432
CARD_H = 240
CARD_GAP = 16
CARD_PAD = 28
CONTENT_W = CARD_W - 2 * CARD_PAD  # 376

# Heading chip: same treatment as the achievement heading.
HEADING_W = 272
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
TITLE_SIZE = 34
TITLE_TRACK = -0.6
DESC_SIZE = 14.5
DESC_TRACK = 0.0
DESC_LH = 20
STACK_SIZE = 11.5
STACK_TRACK = 0.1
CLASS_SIZE = 10
CLASS_TRACK = 0.8

CATEGORY_Y = 36
TITLE_Y = 78
DESC_Y = 106
RULE_Y = 172
STACK_Y = 194
CLASS_Y = 214

# Reveal: two calm beats, ~1.06 s end to end.
REVEAL_START = 0.30
REVEAL_STEP = 0.28
REVEAL_DURATION = 0.48

SEPARATOR = " \u00b7 "

PROJECTS = (
    {
        "slug": "project-smartslot",
        "file": "project-smartslot.svg",
        "category": "FULL-STACK SYSTEMS",
        "title": "SmartSlot",
        "description": (
            "Academic timetable and room-scheduling platform with approval "
            "workflows and an interactive React weekly booking grid."
        ),
        "stack": "Java" + SEPARATOR + "Spring Boot" + SEPARATOR
        + "PostgreSQL" + SEPARATOR + "React",
        "classification": "TEAM PROJECT" + SEPARATOR + "BACKEND CONTRIBUTION",
        "repo": "https://github.com/YZO-BIT/SmartSlot",
        "repo_slug": "YZO-BIT/SmartSlot",
        "accent": "#304ffe",
        "aria": "SmartSlot \u2014 full-stack systems project",
        "alt": "SmartSlot \u2014 academic timetable and room-scheduling platform",
    },
    {
        "slug": "project-device-fault-detection",
        "file": "project-device-fault-detection.svg",
        "category": "APPLIED MACHINE LEARNING",
        "title": "Device Fault Detection",
        "description": (
            "XGBoost classifier using 47 numerical features, feature "
            "preprocessing and five-fold cross-validation to detect faulty "
            "devices."
        ),
        "stack": "Python" + SEPARATOR + "XGBoost" + SEPARATOR + "Scikit-learn",
        "classification": "MACHINE LEARNING PROJECT",
        "repo": "https://github.com/YZO-BIT/Ml-Alrieeena",
        "repo_slug": "YZO-BIT/Ml-Alrieeena",
        "accent": "#f03830",
        "aria": "Device Fault Detection \u2014 applied machine learning project",
        "alt": "Device Fault Detection \u2014 XGBoost classifier for faulty devices",
    },
)

_FONT_FILES = {
    ("serif", "normal"): "instrument-serif-400.woff",
    ("serif", "italic"): "instrument-serif-400-italic.woff",
    ("sans", "normal"): "geist-400.woff",
    ("mono", "normal"): "geist-mono-400.woff",
}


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


def description_lines(project: dict[str, object]) -> list[str]:
    return wrap_text(
        str(project["description"]), DESC_SIZE, CONTENT_W, DESC_TRACK
    )


def reveal_delay(index: int) -> float:
    return REVEAL_START + REVEAL_STEP * index


def build_heading_svg() -> str:
    """Build the standalone 'What I'm coding.' heading chip."""
    heading = "What I'm " + "coding."
    assert measure(
        heading, HEADING_SIZE, HEADING_TRACK, "instrument-serif-400.woff"
    ) <= HEADING_W - 2 * HEADING_PAD

    parts = [
        f'<g class="heading">',
        f'<rect x="0" y="0" width="{HEADING_W}" height="{HEADING_H}" '
        f'rx="{RADIUS}" fill="{PAPER}"/>',
        f'<text x="{HEADING_PAD}" y="{HEADING_BASELINE}" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="{HEADING_TRACK}" '
        f'fill="{INK}"><tspan>What I\'m </tspan>'
        f'<tspan font-style="italic">coding.</tspan></text>',
        "</g>",
    ]

    label = "What I'm coding \u2014 original projects"
    description = (
        "Section heading for two owner-approved original projects: SmartSlot "
        "and Device Fault Detection."
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{HEADING_W}" '
        f'height="{HEADING_H}" viewBox="0 0 {HEADING_W} {HEADING_H}" '
        f'role="img" aria-labelledby="projects-heading-title projects-heading-desc">'
        f'<title id="projects-heading-title">{escape(label)}</title>'
        f'<desc id="projects-heading-desc">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}]]></style>"
        f"{''.join(parts)}"
        f"</svg>"
    )


def build_project_svg(project: dict[str, object], index: int, static: bool = False) -> str:
    """Build one standalone project card from the approved copy."""
    lines = description_lines(project)
    assert 1 <= len(lines) <= 3, project["title"]
    for line in lines:
        assert measure(line, DESC_SIZE, DESC_TRACK) <= CONTENT_W, line
    assert measure(
        str(project["title"]), TITLE_SIZE, TITLE_TRACK, "instrument-serif-400.woff"
    ) <= CONTENT_W, project["title"]
    assert measure(
        str(project["stack"]), STACK_SIZE, STACK_TRACK, "geist-mono-400.woff"
    ) <= CONTENT_W, project["stack"]
    assert measure(
        str(project["classification"]), CLASS_SIZE, CLASS_TRACK,
        "geist-mono-400.woff",
    ) <= CONTENT_W - 24, project["classification"]

    slug = str(project["slug"])
    title_id = f"{slug}-title"
    desc_id = f"{slug}-desc"
    label = str(project["aria"])
    description = (
        f"{project['title']}. {project['description']} "
        f"Stack: {str(project['stack']).replace(SEPARATOR, ', ')}. "
        f"Classification: {str(project['classification']).lower()}. "
        f"Account-owned repository {project['repo_slug']}."
    )

    attrs = ' class="card"'
    if not static:
        attrs += f' style="animation-delay:{reveal_delay(index):.3f}s"'

    parts = [
        f"<g{attrs}>",
        f'<rect x="0" y="0" width="{CARD_W}" height="{CARD_H}" '
        f'rx="{RADIUS}" fill="{PAPER}"/>',
        f'<rect x="{CARD_PAD}" y="{CARD_PAD}" width="{SQUARE}" '
        f'height="{SQUARE}" rx="2" fill="{project["accent"]}"/>',
        f'<text x="{CARD_PAD + LABEL_TEXT_DX}" y="{CATEGORY_Y}" '
        f'font-family="{MONO}" font-size="{CATEGORY_SIZE}" '
        f'letter-spacing="{CATEGORY_TRACK}" fill="{INK}">'
        f'{escape(str(project["category"]))}</text>',
        f'<text x="{CARD_PAD}" y="{TITLE_Y}" font-family="{SERIF}" '
        f'font-size="{TITLE_SIZE}" letter-spacing="{TITLE_TRACK}" fill="{INK}">'
        f'{escape(str(project["title"]))}</text>',
    ]
    for line_index, line in enumerate(lines):
        parts.append(
            f'<text x="{CARD_PAD}" y="{DESC_Y + DESC_LH * line_index}" '
            f'font-family="{GEIST}" font-size="{DESC_SIZE}" '
            f'letter-spacing="{DESC_TRACK}" fill="{MUTED}">{escape(line)}</text>'
        )
    parts.extend(
        [
            f'<line x1="{CARD_PAD}" y1="{RULE_Y}" x2="{CARD_W - CARD_PAD}" '
            f'y2="{RULE_Y}" stroke="{RULE}" stroke-width="1"/>',
            f'<text x="{CARD_PAD}" y="{STACK_Y}" font-family="{MONO}" '
            f'font-size="{STACK_SIZE}" letter-spacing="{STACK_TRACK}" '
            f'fill="{INK}">{escape(str(project["stack"]))}</text>',
            f'<text x="{CARD_PAD}" y="{CLASS_Y}" font-family="{MONO}" '
            f'font-size="{CLASS_SIZE}" letter-spacing="{CLASS_TRACK}" '
            f'fill="{MUTED}">{escape(str(project["classification"]))}</text>',
            '<path d="M392 212 L403 201 M395 201 H403 V209" fill="none" '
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
            ".card{opacity:1;"
            f"animation:rise {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".card{animation:none!important;opacity:1!important;transform:none!important}}"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_W}" '
        f'height="{CARD_H}" viewBox="0 0 {CARD_W} {CARD_H}" role="img" '
        f'aria-labelledby="{title_id} {desc_id}">'
        f'<title id="{title_id}">{escape(label)}</title>'
        f'<desc id="{desc_id}">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f"{''.join(parts)}"
        f"</svg>"
    )


def outputs(static: bool = False) -> dict[str, str]:
    """All three standalone SVGs keyed by filename, in stable order."""
    rendered: dict[str, str] = {"projects-heading.svg": build_heading_svg()}
    for index, project in enumerate(PROJECTS):
        rendered[str(project["file"])] = build_project_svg(
            project, index, static=static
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
