#!/usr/bin/env python3
"""Render the narrow-screen technical toolkit.

All owner-confirmed skills and categories are reused from the desktop renderer.
Categories are rewrapped with real Geist glyph advances and stacked vertically
for phone-width reading.
"""

from __future__ import annotations

try:
    from .editorial import (
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        escape,
    )
    from .mobile_common import WIDTH as MOBILE_WIDTH
    from .mobile_common import accessible_svg, measure
    from .render_skills import (
        CATEGORIES,
        CORE_STACK,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        wrap_skills,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        GEIST,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        escape,
    )
    from mobile_common import WIDTH as MOBILE_WIDTH  # type: ignore
    from mobile_common import accessible_svg, measure  # type: ignore
    from render_skills import (  # type: ignore
        CATEGORIES,
        CORE_STACK,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        wrap_skills,
    )

WIDTH = MOBILE_WIDTH
PAD = 24
CONTENT_W = WIDTH - 2 * PAD

EYEBROW_SIZE = 16
HEADING_SIZE = 34
LABEL_SIZE = 16
SKILL_SIZE = 19
CORE_SIZE = 28


def build_mobile_skills_svg(static: bool = False) -> str:
    """Build the mobile technical toolkit from the confirmed content."""
    parts: list[str] = []
    parts.append(
        f'<text class="metadata" x="{PAD}" y="34" font-family="{MONO}" '
        f'font-size="{EYEBROW_SIZE}" letter-spacing="1" fill="{MUTED}">'
        "TECHNICAL TOOLKIT</text>"
    )
    parts.append(
        f'<text class="major" x="{PAD}" y="80" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="-0.8" fill="{INK}">'
        f"<tspan>What I </tspan>"
        f'<tspan font-style="italic">work with.</tspan>'
        f"</text>"
    )

    cursor = 126
    for index, category in enumerate(CATEGORIES):
        delay = REVEAL_START + REVEAL_STEP * index
        attrs = ' class="category"'
        if not static:
            attrs += f' style="animation-delay:{delay:.3f}s"'
        lines = wrap_skills(category["skills"], SKILL_SIZE, CONTENT_W)
        assert lines, category["label"]
        parts.append(f"<g{attrs}>")
        parts.append(
            f'<rect x="{PAD}" y="{cursor - 10}" width="9" height="9" '
            f'rx="2" fill="{category["accent"]}"/>'
        )
        parts.append(
            f'<text class="metadata" x="{PAD + 18}" y="{cursor}" '
            f'font-family="{MONO}" font-size="{LABEL_SIZE}" letter-spacing="0.8" '
            f'fill="{INK}">{escape(category["label"])}</text>'
        )
        parts.append(
            f'<line x1="{PAD}" y1="{cursor + 15}" x2="{WIDTH - PAD}" '
            f'y2="{cursor + 15}" stroke="{RULE}" stroke-width="1"/>'
        )
        for line_index, line in enumerate(lines):
            assert measure(line, SKILL_SIZE) <= CONTENT_W + 1, (category["label"], line)
            parts.append(
                f'<text class="body" x="{PAD}" y="{cursor + 50 + line_index * 27}" '
                f'font-family="{GEIST}" font-size="{SKILL_SIZE}" fill="{INK}">'
                f"{escape(line)}</text>"
            )
        parts.append("</g>")
        cursor += 50 + (len(lines) - 1) * 27 + 42

    core_rule = cursor + 26
    core_label = cursor + 56
    core_value = cursor + 96
    parts.append(
        f'<line x1="{PAD}" y1="{core_rule}" x2="{WIDTH - PAD}" y2="{core_rule}" '
        f'stroke="{RULE}" stroke-width="1"/>'
    )
    parts.append(
        f'<text class="metadata" x="{PAD}" y="{core_label}" font-family="{MONO}" '
        f'font-size="{LABEL_SIZE}" letter-spacing="0.8" fill="{INK}">'
        "CORE STACK</text>"
    )
    core = ", ".join(CORE_STACK)
    assert measure(core, CORE_SIZE, face="instrument-serif") <= CONTENT_W + 1
    parts.append(
        f'<text class="major" x="{PAD}" y="{core_value}" font-family="{SERIF}" '
        f'font-size="{CORE_SIZE}" letter-spacing="-0.3" fill="{INK}">'
        f"{escape(core)}</text>"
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
    height = core_value + 24
    body = (
        f'<rect width="{WIDTH}" height="{height}" rx="{RADIUS}" fill="{PAPER}"/>'
        f"{''.join(parts)}"
    )
    return accessible_svg(WIDTH, height, body, css, label, description)


def main() -> None:
    import argparse
    import os
    from pathlib import Path

    default_out = Path(__file__).resolve().parent.parent / "cards" / "skills-mobile.svg"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=default_out)
    parser.add_argument(
        "--static", action="store_true", help="omit the category reveal animation"
    )
    args = parser.parse_args()
    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)
    svg = build_mobile_skills_svg(static=static)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding="utf-8")
    print(f"wrote {args.out} ({len(svg.encode('utf-8')) // 1024} KB, {'static' if static else 'animated'})")


if __name__ == "__main__":
    main()
