#!/usr/bin/env python3
"""Render narrow-screen original-project cards.

Reuses the verified project copy from the desktop renderer and reflows it for
phone-width reading. Every text size clears the mobile typography targets
(body >= 12 px and metadata >= 11 px once the 440-unit canvas is scaled to a
375 px phone). The mini-cache card stacks its architecture diagram vertically.

Usage:
    python scripts/render_mobile_projects.py [--out-dir cards]
    STATIC=1 python scripts/render_mobile_projects.py --out-dir <preview-dir>
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

try:
    from .editorial import GEIST, INK, MONO, MUTED, PAPER, RADIUS, RULE, SERIF, escape
    from .mobile_common import WIDTH as MOBILE_WIDTH, accessible_svg, measure, wrap_words
    from .render_projects import (
        HIT_ACCENT,
        LOAD_ACCENT,
        MISS_ACCENT,
        NODE_FILL,
        NODE_STROKE,
        PROJECTS,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        SEPARATOR,
    )
except ImportError:  # direct script execution
    from editorial import GEIST, INK, MONO, MUTED, PAPER, RADIUS, RULE, SERIF, escape  # type: ignore
    from mobile_common import WIDTH as MOBILE_WIDTH, accessible_svg, measure, wrap_words  # type: ignore
    from render_projects import (  # type: ignore
        HIT_ACCENT,
        LOAD_ACCENT,
        MISS_ACCENT,
        NODE_FILL,
        NODE_STROKE,
        PROJECTS,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        SEPARATOR,
    )

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = ROOT / "cards"

WIDTH = MOBILE_WIDTH
PAD = 24
CONTENT_W = WIDTH - 2 * PAD

CATEGORY_SIZE = 15
TITLE_SIZE = 34
TITLE_LH = 38
DESC_SIZE = 16
DESC_LH = 23
STACK_SIZE = 15
STACK_LH = 21
CLASS_SIZE = 14.5
CLASS_LH = 19

NODE_TITLE_SIZE = 16
NODE_SUB_SIZE = 14.5
CHIP_SIZE = 14.5
CHIP_TRACK = 0.6

MOBILE_FILES = {
    "project-smartslot": "project-smartslot-mobile.svg",
    "project-device-fault-detection": "project-device-fault-detection-mobile.svg",
    "project-mini-cache": "project-mini-cache-mobile.svg",
}


def _wrap_mono(text: str, size: float, track: float) -> list[str]:
    """Wrap ``text`` on separator boundaries using real Geist Mono advances."""
    lines: list[str] = []
    current = ""
    for part in text.split(SEPARATOR):
        candidate = part if not current else current + SEPARATOR + part
        if current and measure(candidate, size, track, face="geist-mono") > CONTENT_W:
            lines.append(current)
            current = part
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _down_arrow(x: float, y0: float, y1: float) -> str:
    return (
        f'<path d="M{x:g} {y0:g} L{x:g} {y1:g} M{x - 4:g} {y1 - 5.5:g} L{x:g} {y1:g} L{x + 4:g} {y1 - 5.5:g}" '
        f'fill="none" stroke="{MUTED}" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def _node(x: float, y: float, w: float, h: float, title: str, subs: tuple[str, ...], stroke: str = NODE_STROKE) -> str:
    assert measure(title, NODE_TITLE_SIZE) <= w - 20, title
    stroke_width = 1.4 if stroke != NODE_STROKE else 1
    parts = [
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="8" fill="{NODE_FILL}" '
        f'stroke="{stroke}" stroke-width="{stroke_width}"/>',
        f'<text class="body" x="{x + 12:g}" y="{y + 26:g}" font-family="{GEIST}" '
        f'font-size="{NODE_TITLE_SIZE}" fill="{INK}">{escape(title)}</text>',
    ]
    for index, sub in enumerate(subs):
        assert measure(sub, NODE_SUB_SIZE) <= w - 20, sub
        parts.append(
            f'<text class="metadata" x="{x + 12:g}" y="{y + 47 + 19 * index:g}" font-family="{GEIST}" '
            f'font-size="{NODE_SUB_SIZE}" fill="{MUTED}">{escape(sub)}</text>'
        )
    return "".join(parts)


def _chip(x: float, y: float, w: float, h: float, label: str, stroke: str = NODE_STROKE) -> str:
    text_w = measure(label, CHIP_SIZE, CHIP_TRACK, face="geist-mono")
    assert text_w <= w - 12, label
    return (
        f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{h / 2:g}" fill="{NODE_FILL}" '
        f'stroke="{stroke}" stroke-width="{1.4 if stroke != NODE_STROKE else 1}"/>'
        f'<text class="metadata" x="{x + (w - text_w) / 2:.1f}" y="{y + h / 2 + CHIP_SIZE * 0.36:.1f}" '
        f'font-family="{MONO}" font-size="{CHIP_SIZE}" letter-spacing="{CHIP_TRACK}" fill="{INK}">{escape(label)}</text>'
    )


def mobile_cache_diagram(top: float) -> tuple[str, float]:
    """Vertical architecture diagram starting at ``top``; returns markup and bottom."""
    inner_x = PAD + 14
    inner_w = CONTENT_W - 28
    col_gap = 14
    col_w = (inner_w - col_gap) / 2
    left_x = inner_x
    right_x = inner_x + col_w + col_gap
    left_c = left_x + col_w / 2
    right_c = right_x + col_w / 2
    node_h = 78

    body: list[str] = []
    y = top + 14

    markup = _node(inner_x, y, inner_w, node_h, "Lookup", ("get \u00b7 get_or_set", "TTL-expired entries purged first"))
    body.append(markup)
    y += node_h

    mid = inner_x + inner_w / 2
    split_y = y + 13
    chip_y = y + 26
    body.append(
        f'<path d="M{mid:g} {y:g} L{mid:g} {split_y:g} M{left_c:g} {split_y:g} L{right_c:g} {split_y:g}" '
        f'fill="none" stroke="{MUTED}" stroke-width="1.3" stroke-linecap="round"/>'
    )
    body.append(_down_arrow(left_c, split_y, chip_y))
    body.append(_down_arrow(right_c, split_y, chip_y))
    chip_h = 28
    body.append(_chip(left_c - 32, chip_y, 64, chip_h, "HIT", HIT_ACCENT))
    body.append(_chip(right_c - 32, chip_y, 64, chip_h, "MISS", MISS_ACCENT))
    y = chip_y + chip_h

    nodes_y = y + 14
    body.append(_down_arrow(left_c, y, nodes_y))
    body.append(_down_arrow(right_c, y, nodes_y))
    markup = _node(left_x, nodes_y, col_w, node_h, "Return value", ("served from cache",))
    body.append(markup)
    markup = _node(
        right_x, nodes_y, col_w, node_h, "Single-flight loader",
        ("one load per key;", "waiters share result"), LOAD_ACCENT,
    )
    body.append(markup)
    y = nodes_y + node_h

    store_y = y + 18
    body.append(_down_arrow(right_c, y, store_y))
    store_h = 100
    markup = _node(inner_x, store_y, inner_w, store_h, "Store, then evict", ("over capacity or memory limit",))
    body.append(markup)
    chips_y = store_y + 58
    chip_w = 80
    for index, label in enumerate(("LRU", "LFU", "FIFO")):
        body.append(_chip(inner_x + 12 + index * (chip_w + 10), chips_y, chip_w, chip_h, label))
    bottom = store_y + store_h + 14

    panel = (
        f'<rect x="{PAD}" y="{top:g}" width="{CONTENT_W}" height="{bottom - top:g}" rx="10" fill="none" '
        f'stroke="{RULE}" stroke-width="1"/>'
    )
    return panel + "".join(body), bottom


def build_mobile_project_svg(project: dict[str, object], index: int, static: bool = False) -> str:
    title = str(project["title"])
    category = str(project["category"])
    description = str(project["description"])
    stack = str(project["stack"])
    classification = str(project["classification"])
    accent = str(project["accent"])

    desc_lines = wrap_words(description, DESC_SIZE, CONTENT_W)
    stack_lines = _wrap_mono(stack, STACK_SIZE, 0.1)
    class_lines = _wrap_mono(classification, CLASS_SIZE, 0.6)
    title_lines = wrap_words(title, TITLE_SIZE, CONTENT_W)
    for line in desc_lines:
        assert measure(line, DESC_SIZE) <= CONTENT_W + 1, (title, line)
    for line in stack_lines:
        assert measure(line, STACK_SIZE, 0.1, face="geist-mono") <= CONTENT_W + 1, (title, line)
    for line in class_lines:
        assert measure(line, CLASS_SIZE, 0.6, face="geist-mono") <= CONTENT_W - 28, (title, line)
    for line in title_lines:
        assert measure(line, TITLE_SIZE, -0.5, face="instrument-serif") <= CONTENT_W + 1, (title, line)

    attrs = ' class="card"'
    if not static:
        attrs += f' style="animation-delay:{(REVEAL_START + REVEAL_STEP * index):.3f}s"'

    parts: list[str] = []
    parts.append(f'<rect x="{PAD}" y="28" width="8" height="8" rx="2" fill="{accent}"/>')
    parts.append(
        f'<text class="metadata" x="{PAD + 16}" y="37" font-family="{MONO}" font-size="{CATEGORY_SIZE}" '
        f'letter-spacing="0.8" fill="{INK}">{escape(category)}</text>'
    )
    y = 78
    for line_index, line in enumerate(title_lines):
        parts.append(
            f'<text class="major" x="{PAD}" y="{y + line_index * TITLE_LH}" font-family="{SERIF}" '
            f'font-size="{TITLE_SIZE}" letter-spacing="-0.5" fill="{INK}">{escape(line)}</text>'
        )
    y += (len(title_lines) - 1) * TITLE_LH + 34
    for line_index, line in enumerate(desc_lines):
        parts.append(
            f'<text class="body" x="{PAD}" y="{y + line_index * DESC_LH}" font-family="{GEIST}" '
            f'font-size="{DESC_SIZE}" fill="{MUTED}">{escape(line)}</text>'
        )
    y += (len(desc_lines) - 1) * DESC_LH + 26

    if project.get("layout") == "full":
        markup, y = mobile_cache_diagram(y)
        parts.append(markup)
        y += 28
    else:
        y += 2

    parts.append(f'<line x1="{PAD}" y1="{y:g}" x2="{WIDTH - PAD}" y2="{y:g}" stroke="{RULE}" stroke-width="1"/>')
    y += 28
    for line_index, line in enumerate(stack_lines):
        parts.append(
            f'<text class="metadata" x="{PAD}" y="{y + line_index * STACK_LH:g}" font-family="{MONO}" '
            f'font-size="{STACK_SIZE}" letter-spacing="0.1" fill="{INK}">{escape(line)}</text>'
        )
    y += (len(stack_lines) - 1) * STACK_LH + 26
    for line_index, line in enumerate(class_lines):
        parts.append(
            f'<text class="metadata" x="{PAD}" y="{y + line_index * CLASS_LH:g}" font-family="{MONO}" '
            f'font-size="{CLASS_SIZE}" letter-spacing="0.6" fill="{MUTED}">{escape(line)}</text>'
        )
    y += (len(class_lines) - 1) * CLASS_LH
    parts.append(
        f'<path d="M{WIDTH - PAD - 12} {y - 2:g} L{WIDTH - PAD - 1} {y - 13:g} M{WIDTH - PAD - 9} {y - 13:g} '
        f'H{WIDTH - PAD - 1} V{y - 5:g}" fill="none" stroke="{MUTED}" stroke-width="1.3" '
        f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"/>'
    )
    height = int(y + 30)
    body = f'<g{attrs}><rect width="{WIDTH}" height="{height}" rx="{RADIUS}" fill="{PAPER}"/>{"".join(parts)}</g>'

    css = ""
    if not static:
        css = (
            "@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}"
            ".card{opacity:1;"
            f"animation:rise {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){.card{animation:none!important;opacity:1!important;transform:none!important}}"
        )

    label = str(project["aria"])
    description_text = (
        f"{title}. {description} Stack: {stack.replace(SEPARATOR, ', ')}. "
        f"Classification: {classification.lower()}. Account-owned repository {project['repo_slug']}."
    )
    if project.get("layout") == "full":
        description_text += " " + str(project["diagram_summary"])
    return accessible_svg(WIDTH, height, body, css, label, description_text)


def outputs(static: bool = False) -> dict[str, str]:
    """All mobile project SVGs keyed by filename, in stable order."""
    rendered: dict[str, str] = {}
    for index, project in enumerate(PROJECTS):
        rendered[MOBILE_FILES[str(project["slug"])]] = build_mobile_project_svg(project, index, static=static)
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--static", action="store_true", help="omit the card reveal animation")
    args = parser.parse_args()
    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for filename, svg in outputs(static=static).items():
        path = args.out_dir / filename
        path.write_text(svg, encoding="utf-8")
        print(f"wrote {path} ({len(svg.encode('utf-8')) // 1024} KB, {'static' if static else 'animated'})")


if __name__ == "__main__":
    main()
