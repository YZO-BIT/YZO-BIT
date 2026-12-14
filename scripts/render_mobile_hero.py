#!/usr/bin/env python3
"""Render the narrow-screen variant of the editorial hero.

The approved ASCII portrait rows and desktop reveal timing are reused exactly;
only the surrounding composition is rearranged for a phone-width canvas.
"""

from __future__ import annotations

from pathlib import Path

try:
    from .editorial import (
        ACCENT,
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
    from .render_hero import (
        FOCUS,
        NAME_LINES,
        PORTRAIT,
        RANK,
        RANK_DETAIL,
        REVEAL_DURATION,
        ROLE,
        STACK,
        load_rows,
        portrait_markup,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        ACCENT,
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
    from render_hero import (  # type: ignore
        FOCUS,
        NAME_LINES,
        PORTRAIT,
        RANK,
        RANK_DETAIL,
        REVEAL_DURATION,
        ROLE,
        STACK,
        load_rows,
        portrait_markup,
    )

WIDTH = 440
HEIGHT = 690


def build_mobile_hero(rows: list[str], static: bool = False) -> str:
    """Build the mobile hero from the approved 85-row ASCII portrait."""
    role_head, role_branch = ROLE.split(" · ", 1)
    name_parts = []
    for text, italic, _desktop_x, _desktop_baseline in NAME_LINES:
        style = ' font-style="italic"' if italic else ""
        x = 18 if italic else 24
        baseline = 178 if italic else 120
        name_parts.append(
            f'<text class="major" x="{x}" y="{baseline}" '
            f'font-family="{SERIF}"{style} font-size="50" '
            f'letter-spacing="-1" fill="{INK}">{escape(text)}</text>'
        )

    # The desktop portrait markup is transformed as one group. This preserves
    # the exact row source, likeness, spacing and per-row reveal sequence.
    portrait = portrait_markup(rows, static)
    portrait = portrait.replace(
        "<g ",
        '<g transform="translate(-466 142)" ',
        1,
    )

    css = ""
    if not static:
        css = (
            "@keyframes print{from{opacity:0}to{opacity:1}}"
            ".reveal{opacity:1;animation:print "
            f"{REVEAL_DURATION:.2f}s ease-out backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".reveal{animation:none!important;opacity:1!important}}"
        )

    body = f"""
<rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}" fill="{PAPER}"/>
<rect x="24" y="24" width="7" height="7" rx="1" fill="{ACCENT}"/>
<text class="metadata" x="39" y="32" font-family="{MONO}" font-size="15.5" letter-spacing="0.8" fill="{MUTED}">{escape(role_head)} ·</text>
<text class="metadata" x="39" y="54" font-family="{MONO}" font-size="15.5" letter-spacing="0.8" fill="{MUTED}">{escape(role_branch)}</text>
{"".join(name_parts)}
{portrait}
<text class="body" x="24" y="585" font-family="{GEIST}" font-size="20" fill="{INK}">{escape(FOCUS)}</text>
<text class="body" x="24" y="622" font-family="{GEIST}" font-size="19" fill="{INK}">{escape(STACK)}</text>
<text class="metadata" x="24" y="660" font-family="{MONO}" font-size="16" letter-spacing="0.7" fill="{MUTED}">{escape(RANK)} (<tspan fill="{ACCENT}">{escape(RANK_DETAIL)}</tspan>)</text>
""".strip()

    label = (
        "Yash Gudiyal, Technical Head at IEEE Student Branch GEHU. Focused on "
        "systems, algorithms and applied machine learning. TCS CodeVita S13 "
        "top 9 percent."
    )
    return svg_document(WIDTH, HEIGHT, body, css, label)


def main() -> None:
    rows = load_rows(Path(PORTRAIT))
    output = Path(__file__).resolve().parent.parent / "cards" / "hero-mobile.svg"
    output.write_text(build_mobile_hero(rows), encoding="utf-8")
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
