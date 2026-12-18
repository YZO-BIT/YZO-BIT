#!/usr/bin/env python3
"""Render original-project cards.

Only owner-approved original projects are included. Copy, stack lines and
classifications are fixed by verified repository evidence; the renderer never
adds rankings, stars, deployment claims or invented metrics.

Each project is a standalone SVG so the README can wrap it in its own link;
the SVGs themselves contain no links. The full-width mini-cache card carries a
compact architecture diagram generated from ``cache_diagram()``.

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

# Desktop geometry.
WIDTH = 880
CARD_GAP = 16
CARD_W = 432
CARD_H = 240
CARD_PAD = 28
CONTENT_W = CARD_W - 2 * CARD_PAD  # 376
FULL_W = 880
FULL_CONTENT_W = FULL_W - 2 * CARD_PAD  # 824

# Heading chip.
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

# Full-width card: copy on top, architecture diagram beneath it, metadata last.
FULL_DESC_Y = 106
DIAGRAM_X = CARD_PAD
DIAGRAM_Y = 152
DIAGRAM_W = FULL_CONTENT_W
DIAGRAM_H = 164
FULL_RULE_Y = DIAGRAM_Y + DIAGRAM_H + 26  # 336
FULL_STACK_Y = FULL_RULE_Y + 22
FULL_CLASS_Y = FULL_STACK_Y + 20
FULL_H = FULL_CLASS_Y + 26

# Diagram typography.
NODE_TITLE_SIZE = 12.5
NODE_SUB_SIZE = 11
CHIP_SIZE = 10.5
CHIP_TRACK = 0.6
NODE_FILL = "#ffffff"
NODE_STROKE = "#cfcbc0"
HIT_ACCENT = "#30a14e"
MISS_ACCENT = "#f03830"
LOAD_ACCENT = "#304ffe"

# Reveal
REVEAL_START = 0.30
REVEAL_STEP = 0.20
REVEAL_DURATION = 0.48

SEPARATOR = " \u00b7 "

PROJECTS = (
    {
        "slug": "project-smartslot",
        "file": "project-smartslot.svg",
        "category": "FULL-STACK SYSTEMS",
        "title": "SmartSlot",
        "description": (
            "Academic timetable and room scheduling with conflict detection, "
            "booking limits, capacity checks and HOD approval workflows. "
            "Contributed to the backend."
        ),
        "stack": "Java" + SEPARATOR + "Spring Boot" + SEPARATOR
        + "PostgreSQL" + SEPARATOR + "React",
        "classification": "FULL-STACK SYSTEMS" + SEPARATOR + "TEAM PROJECT",
        "repo": "https://github.com/YZO-BIT/SmartSlot",
        "repo_slug": "YZO-BIT/SmartSlot",
        "accent": "#304ffe",
        "aria": "SmartSlot - full-stack systems team project",
        "alt": "SmartSlot - academic timetable and room scheduling team project",
    },
    {
        "slug": "project-device-fault-detection",
        "file": "project-device-fault-detection.svg",
        "category": "APPLIED MACHINE LEARNING",
        "title": "Device Fault Detection",
        "description": (
            "Binary classification using 47 numerical features, feature "
            "engineering, power transformation, robust scaling, "
            "variance-based selection and XGBoost."
        ),
        "stack": "Python" + SEPARATOR + "XGBoost" + SEPARATOR + "Scikit-learn",
        "classification": "APPLIED MACHINE LEARNING",
        "repo": "https://github.com/YZO-BIT/Ml-Alrieeena",
        "repo_slug": "YZO-BIT/Ml-Alrieeena",
        "accent": "#f03830",
        "aria": "Device Fault Detection - applied machine learning project",
        "alt": "Device Fault Detection - binary classification with XGBoost",
    },
    {
        "slug": "project-mini-cache",
        "file": "project-mini-cache.svg",
        "category": "SYSTEMS PROGRAMMING",
        "title": "mini-cache",
        "description": (
            "A thread-safe, in-memory C++17 cache library with per-entry TTL, "
            "capacity and approximate memory limits, configurable eviction "
            "policies, and single-flight loading. Includes build, test and "
            "benchmark instructions."
        ),
        "stack": "C++17" + SEPARATOR + "CMake" + SEPARATOR + "Concurrency"
        + SEPARATOR + "Caching",
        "classification": "SYSTEMS PROGRAMMING",
        "repo": "https://github.com/YZO-BIT/mini-cache",
        "repo_slug": "YZO-BIT/mini-cache",
        "accent": "#30a14e",
        "aria": "mini-cache - systems programming project",
        "alt": "mini-cache - thread-safe C++17 in-memory cache library",
        "layout": "full",
        "diagram_summary": (
            "Architecture diagram: a request first purges TTL-expired entries and "
            "looks up the key. A hit returns the cached value. A miss starts one "
            "single-flight loader per key that waiting callers share, stores the "
            "entry, and evicts with LRU, LFU or FIFO when over the capacity or "
            "memory limit."
        ),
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


def measure(text: str, size: float, track: float = 0.0, filename: str = "geist-400.woff") -> float:
    """Advance width of ``text`` in user units, from the real font metrics."""
    font = _font(filename)
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = size / font["head"].unitsPerEm
    width = 0.0
    for char in text:
        width += glyphs[cmap[ord(char)]].width * scale + track
    return width - (track if text else 0.0)


def description_width(project: dict[str, object]) -> float:
    """Width available to the description column."""
    return FULL_CONTENT_W if project.get("layout") == "full" else CONTENT_W


def description_lines(project: dict[str, object]) -> list[str]:
    return wrap_text(
        str(project["description"]), DESC_SIZE, description_width(project), DESC_TRACK
    )


def wrap_text(text: str, size: float, max_width: float, track: float = 0.0) -> list[str]:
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


def reveal_delay(index: int) -> float:
    return REVEAL_START + REVEAL_STEP * index


def build_heading_svg() -> str:
    """Build the standalone 'What I'm coding.' heading chip."""
    heading = "What I'm " + "coding."
    assert measure(heading, HEADING_SIZE, HEADING_TRACK, "instrument-serif-400.woff") <= HEADING_W - 2 * HEADING_PAD
    parts = [
        '<g class="heading">',
        f'<rect x="0" y="0" width="{HEADING_W}" height="{HEADING_H}" rx="{RADIUS}" fill="{PAPER}"/>',
        f'<text x="{HEADING_PAD}" y="{HEADING_BASELINE}" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="{HEADING_TRACK}" '
        f'fill="{INK}"><tspan>What I\'m </tspan>'
        f'<tspan font-style="italic">coding.</tspan></text>',
        "</g>",
    ]
    label = "What I'm coding - original projects"
    description = (
        "Section heading for owner-approved original projects: SmartSlot, "
        "Device Fault Detection, and mini-cache."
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


def _node(
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    subs: tuple[str, ...] = (),
    stroke: str = NODE_STROKE,
) -> dict[str, object]:
    return {"kind": "node", "x": x, "y": y, "w": w, "h": h, "title": title, "subs": subs, "stroke": stroke}


def _chip(x: float, cy: float, w: float, label: str, stroke: str = NODE_STROKE, h: float = 22) -> dict[str, object]:
    return {"kind": "chip", "x": x, "y": cy - h / 2, "w": w, "h": h, "title": label, "subs": (), "stroke": stroke}


def cache_diagram() -> dict[str, object]:
    """Geometry of the architecture diagram, in card coordinates.

    The flow mirrors the verified implementation: expired entries are purged
    and the key is looked up under the cache lock; a hit returns the stored
    value; a miss registers one in-flight load per key (outside the lock) that
    concurrent callers wait on; the entry is stored and the eviction policy
    (LRU, LFU or FIFO) trims the cache to its capacity and memory limits.
    """
    left = DIAGRAM_X + 16
    top = DIAGRAM_Y + 16
    hit_cy = top + 24
    hit_h, miss_h = 48, 58
    miss_cy = DIAGRAM_Y + DIAGRAM_H - 16 - miss_h / 2
    mid_cy = (hit_cy + miss_cy) / 2

    request = _node(left, mid_cy - 24, 124, 48, "Request", ("get \u00b7 get_or_set",))
    lookup = _node(left + 148, mid_cy - 29, 120, 58, "Lookup", ("TTL-expired entries", "purged first"))
    chip_x = left + 296
    hit_chip = _chip(chip_x, hit_cy, 50, "HIT", HIT_ACCENT)
    miss_chip = _chip(chip_x, miss_cy, 50, "MISS", MISS_ACCENT)
    column_x = left + 370
    returned = _node(column_x, hit_cy - hit_h / 2, 160, hit_h, "Return value", ("served from cache",))
    loader = _node(
        column_x, miss_cy - miss_h / 2, 160, miss_h,
        "Single-flight loader", ("one load per key;", "waiters share result"), LOAD_ACCENT,
    )
    store = _node(column_x + 184, miss_cy - miss_h / 2, 100, miss_h, "Store", ("entry with TTL",))
    evict_x = column_x + 308
    evict_y = DIAGRAM_Y + 12
    evict_h = DIAGRAM_H - 24
    evict = _node(evict_x, evict_y, DIAGRAM_X + DIAGRAM_W - 16 - evict_x, evict_h, "Evict", ("over capacity", "or memory limit"))
    policy_w = evict["w"] - 16  # type: ignore[operator]
    policies = [
        _chip(evict_x + 8, evict_y + 70 + 22 * index + 9, policy_w, label, h=18)
        for index, label in enumerate(("LRU", "LFU", "FIFO"))
    ]

    def mid_right(node: dict[str, object], cy: float | None = None) -> tuple[float, float]:
        return (node["x"] + node["w"], cy if cy is not None else node["y"] + node["h"] / 2)  # type: ignore[operator]

    def mid_left(node: dict[str, object], cy: float | None = None) -> tuple[float, float]:
        return (node["x"], cy if cy is not None else node["y"] + node["h"] / 2)  # type: ignore[return-value]

    arrows: list[list[tuple[float, float]]] = []
    arrows.append([mid_right(request), mid_left(lookup)])
    split_x = lookup["x"] + lookup["w"] + 14  # type: ignore[operator]
    lookup_out = mid_right(lookup)
    arrows.append([lookup_out, (split_x, lookup_out[1]), (split_x, hit_cy), mid_left(hit_chip, hit_cy)])
    arrows.append([(split_x, lookup_out[1]), (split_x, miss_cy), mid_left(miss_chip, miss_cy)])
    arrows.append([mid_right(hit_chip, hit_cy), mid_left(returned)])
    arrows.append([mid_right(miss_chip, miss_cy), mid_left(loader)])
    arrows.append([mid_right(loader), mid_left(store)])
    arrows.append([mid_right(store), (evict_x, miss_cy)])

    return {
        "panel": (DIAGRAM_X, DIAGRAM_Y, DIAGRAM_W, DIAGRAM_H),
        "nodes": [request, lookup, hit_chip, miss_chip, returned, loader, store, evict, *policies],
        "arrows": arrows,
    }


def _centered_x(node: dict[str, object], text: str, size: float, track: float, filename: str) -> float:
    return node["x"] + (node["w"] - measure(text, size, track, filename)) / 2  # type: ignore[operator]


def _diagram_markup(static: bool = False) -> str:
    del static
    diagram = cache_diagram()
    px, py, pw, ph = diagram["panel"]  # type: ignore[misc]
    parts = [
        f'<rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="10" fill="none" '
        f'stroke="{RULE}" stroke-width="1"/>'
    ]
    for points in diagram["arrows"]:  # type: ignore[union-attr]
        d = "M" + " L".join(f"{x:g} {y:g}" for x, y in points)
        parts.append(f'<path d="{d}" fill="none" stroke="{MUTED}" stroke-width="1.2" stroke-linejoin="round"/>')
        (x0, y0), (x1, y1) = points[-2], points[-1]
        if y0 == y1:
            parts.append(
                f'<path d="M{x1 - 5:g} {y1 - 3.5:g} L{x1:g} {y1:g} L{x1 - 5:g} {y1 + 3.5:g}" '
                f'fill="none" stroke="{MUTED}" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/>'
            )
    for node in diagram["nodes"]:  # type: ignore[union-attr]
        x, y, w, h = node["x"], node["y"], node["w"], node["h"]
        radius = 11 if node["kind"] == "chip" else 7
        stroke_width = 1.4 if node["stroke"] != NODE_STROKE else 1
        parts.append(
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{radius}" '
            f'fill="{NODE_FILL}" stroke="{node["stroke"]}" stroke-width="{stroke_width}"/>'
        )
        title = str(node["title"])
        if node["kind"] == "chip":
            tx = _centered_x(node, title, CHIP_SIZE, CHIP_TRACK, "geist-mono-400.woff")
            ty = y + h / 2 + CHIP_SIZE * 0.36
            parts.append(
                f'<text x="{tx:.1f}" y="{ty:.1f}" font-family="{MONO}" font-size="{CHIP_SIZE}" '
                f'letter-spacing="{CHIP_TRACK}" fill="{INK}">{escape(title)}</text>'
            )
            continue
        subs = tuple(node["subs"])  # type: ignore[arg-type]
        span = 16 + 13 * (len(subs) - 1) if subs else 0
        block = 9 + span + (2 if subs else 0)
        if node["title"] == "Evict":
            top = y + 12
        else:
            top = y + (h - block) / 2
        baseline = top + 9
        parts.append(
            f'<text x="{x + 10:g}" y="{baseline:.1f}" font-family="{GEIST}" font-size="{NODE_TITLE_SIZE}" '
            f'fill="{INK}">{escape(title)}</text>'
        )
        for index, sub in enumerate(subs):
            parts.append(
                f'<text x="{x + 10:g}" y="{baseline + 16 + 13 * index:.1f}" font-family="{GEIST}" '
                f'font-size="{NODE_SUB_SIZE}" fill="{MUTED}">{escape(sub)}</text>'
            )
    return "".join(parts)


def build_project_svg(project: dict[str, object], index: int, static: bool = False) -> str:
    """Build one standalone project card from verified copy."""
    full = project.get("layout") == "full"
    width = FULL_W if full else CARD_W
    height = FULL_H if full else CARD_H
    content_w = description_width(project)
    desc_y = FULL_DESC_Y if full else DESC_Y
    rule_y = FULL_RULE_Y if full else RULE_Y
    stack_y = FULL_STACK_Y if full else STACK_Y
    class_y = FULL_CLASS_Y if full else CLASS_Y

    lines = wrap_text(str(project["description"]), DESC_SIZE, content_w, DESC_TRACK)
    assert 1 <= len(lines) <= (3 if full else 4), project["title"]
    if full:
        assert desc_y + DESC_LH * (len(lines) - 1) + 8 < DIAGRAM_Y, project["title"]
    for line in lines:
        assert measure(line, DESC_SIZE, DESC_TRACK) <= content_w + 1, (project["title"], line)
    assert measure(str(project["title"]), TITLE_SIZE, TITLE_TRACK, "instrument-serif-400.woff") <= content_w + 1
    assert measure(str(project["stack"]), STACK_SIZE, STACK_TRACK, "geist-mono-400.woff") <= (FULL_CONTENT_W if full else CONTENT_W) + 1
    assert measure(str(project["classification"]), CLASS_SIZE, CLASS_TRACK, "geist-mono-400.woff") <= (FULL_CONTENT_W if full else CONTENT_W) - 24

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
    if full:
        description += " " + str(project["diagram_summary"])

    attrs = ' class="card"'
    if not static:
        attrs += f' style="animation-delay:{reveal_delay(index):.3f}s"'

    parts = [
        f"<g{attrs}>",
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="{RADIUS}" fill="{PAPER}"/>',
        f'<rect x="{CARD_PAD}" y="{CARD_PAD}" width="{SQUARE}" height="{SQUARE}" rx="2" fill="{project["accent"]}"/>',
        f'<text x="{CARD_PAD + LABEL_TEXT_DX}" y="{CATEGORY_Y}" font-family="{MONO}" font-size="{CATEGORY_SIZE}" '
        f'letter-spacing="{CATEGORY_TRACK}" fill="{INK}">{escape(str(project["category"]))}</text>',
        f'<text x="{CARD_PAD}" y="{TITLE_Y}" font-family="{SERIF}" font-size="{TITLE_SIZE}" '
        f'letter-spacing="{TITLE_TRACK}" fill="{INK}">{escape(str(project["title"]))}</text>',
    ]
    for line_index, line in enumerate(lines):
        parts.append(
            f'<text x="{CARD_PAD}" y="{desc_y + DESC_LH * line_index}" font-family="{GEIST}" '
            f'font-size="{DESC_SIZE}" letter-spacing="{DESC_TRACK}" fill="{MUTED}">{escape(line)}</text>'
        )

    if full:
        parts.append(_diagram_markup(static))

    parts.extend([
        f'<line x1="{CARD_PAD}" y1="{rule_y}" x2="{width - CARD_PAD}" y2="{rule_y}" stroke="{RULE}" stroke-width="1"/>',
        f'<text x="{CARD_PAD}" y="{stack_y}" font-family="{MONO}" font-size="{STACK_SIZE}" '
        f'letter-spacing="{STACK_TRACK}" fill="{INK}">{escape(str(project["stack"]))}</text>',
        f'<text x="{CARD_PAD}" y="{class_y}" font-family="{MONO}" font-size="{CLASS_SIZE}" '
        f'letter-spacing="{CLASS_TRACK}" fill="{MUTED}">{escape(str(project["classification"]))}</text>',
        f'<path d="M{width - 40} {class_y - 2} L{width - 29} {class_y - 13} M{width - 37} {class_y - 13} H{width - 29} V{class_y - 5}" '
        f'fill="none" stroke="{MUTED}" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"/>',
        "</g>",
    ])

    css = ""
    if not static:
        css = (
            "@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:translateY(0)}}"
            ".card{opacity:1;"
            f"animation:rise {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){.card{animation:none!important;opacity:1!important;transform:none!important}}"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-labelledby="{title_id} {desc_id}">'
        f'<title id="{title_id}">{escape(label)}</title>'
        f'<desc id="{desc_id}">{escape(description)}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f"{''.join(parts)}"
        f"</svg>"
    )


def outputs(static: bool = False) -> dict[str, str]:
    """All project SVGs keyed by filename, in stable order."""
    rendered: dict[str, str] = {"projects-heading.svg": build_heading_svg()}
    for index, project in enumerate(PROJECTS):
        rendered[str(project["file"])] = build_project_svg(project, index, static=static)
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
