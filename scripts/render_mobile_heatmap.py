#!/usr/bin/env python3
"""Render the narrow-screen contribution heatmap.

Every dated contribution remains represented by one cell. The compact grid
reduces label density geometrically; it never filters, aggregates or invents
calendar data.
"""

from __future__ import annotations

import datetime as dt

try:
    from .editorial import (
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        SERIF,
        escape,
    )
    from .mobile_common import WIDTH as MOBILE_WIDTH
    from .mobile_common import accessible_svg, measure
    from .render_activity import longest_streak
    from .render_heatmap import (
        GREEN,
        LEVEL_COLORS,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        build_weeks,
        count_to_level,
        month_labels,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        SERIF,
        escape,
    )
    from mobile_common import WIDTH as MOBILE_WIDTH  # type: ignore
    from mobile_common import accessible_svg, measure  # type: ignore
    from render_activity import longest_streak  # type: ignore
    from render_heatmap import (  # type: ignore
        GREEN,
        LEVEL_COLORS,
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        build_weeks,
        count_to_level,
        month_labels,
    )

WIDTH = MOBILE_WIDTH
HEIGHT = 310
PAD = 24
RIGHT = WIDTH - PAD

CELL = 5.3
STEP = 6.7
GRID_LEFT = 51
GRID_TOP = 155

HEADING_SIZE = 32
META_SIZE = 16
MONTH_SIZE = 15.5
WEEKDAY_SIZE = 14.2
LEGEND_SIZE = 14.2


def _month_day_label(date: dt.date) -> str:
    return date.strftime("%b %d, %Y").replace(" 0", " ")


def build_mobile_heatmap_svg(data: dict, static: bool = False) -> str:
    """Build the mobile heatmap from a validated contribution dataset."""
    days = data["days"]
    weeks = build_weeks(days)
    if not weeks:
        raise ValueError("no contribution rows to render")

    counts = {row["date"]: int(row["count"]) for row in days}
    levels = {row["date"]: count_to_level(int(row["count"])) for row in days}
    for row in days:
        level = row.get("level")
        if isinstance(level, int) and not isinstance(level, bool) and level in LEVEL_COLORS:
            levels[row["date"]] = level

    total = sum(counts.values())
    active = sum(1 for value in counts.values() if value > 0)
    first_date = min(counts)
    last_date = max(counts)
    longest = longest_streak(days)

    parts: list[str] = []
    parts.append(
        f'<text class="metadata" x="{PAD}" y="32" font-family="{MONO}" '
        f'font-size="{META_SIZE}" letter-spacing="1" fill="{MUTED}">'
        "GITHUB ACTIVITY</text>"
    )
    parts.append(
        f'<text class="major" x="{PAD}" y="76" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="-0.4" fill="{INK}">'
        f'<tspan>Every day, </tspan>'
        f'<tspan font-style="italic" fill="{GREEN}">in green</tspan>'
        "</text>"
    )
    parts.append(
        f'<text class="metadata" x="{PAD}" y="108" font-family="{MONO}" '
        f'font-size="{META_SIZE}" fill="{INK}">'
        f"{escape(f'{total} CONTRIBUTIONS · {active} ACTIVE DAYS')}</text>"
    )

    for label_index, (label, column) in enumerate(month_labels(weeks)):
        if label_index % 2:
            continue
        x = GRID_LEFT + column * STEP
        parts.append(
            f'<text class="chart-label" x="{x:.2f}" y="140" '
            f'font-family="{MONO}" font-size="{MONTH_SIZE}" fill="{MUTED}">'
            f"{escape(label)}</text>"
        )

    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        y = GRID_TOP + row * STEP + CELL * 0.78
        parts.append(
            f'<text class="chart-label" x="{GRID_LEFT - 6}" y="{y:.2f}" '
            f'font-family="{MONO}" font-size="{WEEKDAY_SIZE}" '
            f'text-anchor="end" fill="{MUTED}">{name}</text>'
        )

    for column, week in enumerate(weeks):
        delay = REVEAL_START + REVEAL_STEP * column
        for row, cell in enumerate(week):
            if cell is None:
                continue
            date = dt.date.fromisoformat(cell["date"])
            count = counts[cell["date"]]
            level = levels[cell["date"]]
            x = GRID_LEFT + column * STEP
            y = GRID_TOP + row * STEP
            plural = "" if count == 1 else "s"
            title = f"{_month_day_label(date)}: {count} contribution{plural}"
            attrs = "" if static else f' class="cell" style="animation-delay:{delay:.3f}s"'
            parts.append(
                f'<rect{attrs} x="{x:.2f}" y="{y:.2f}" width="{CELL}" '
                f'height="{CELL}" rx="1.6" fill="{LEVEL_COLORS[level]}">'
                f"<title>{escape(title)}</title></rect>"
            )

    range_line = (
        f"{len(days)} DAYS · {_month_day_label(dt.date.fromisoformat(first_date)).upper()} "
        f"— {_month_day_label(dt.date.fromisoformat(last_date)).upper()}"
    )
    assert measure(range_line, 15.5, face="geist-mono") <= WIDTH - 2 * PAD
    parts.append(
        f'<text class="metadata" x="{PAD}" y="235" font-family="{MONO}" '
        f'font-size="15.5" fill="{MUTED}">{escape(range_line)}</text>'
    )
    parts.append(
        f'<text class="metadata" x="{PAD}" y="258" font-family="{MONO}" '
        f'font-size="15.5" fill="{MUTED}">'
        f"{escape(f'LONGEST STREAK {longest} DAYS')}</text>"
    )

    swatch = 10
    swatch_gap = 3
    legend_width = 5 * swatch + 4 * swatch_gap
    less_width = 25
    more_width = 27
    group_width = less_width + 8 + legend_width + 8 + more_width
    cursor = RIGHT - group_width
    parts.append(
        f'<text class="chart-label" x="{cursor + less_width:.2f}" y="294" '
        f'font-family="{MONO}" font-size="{LEGEND_SIZE}" text-anchor="end" '
        f'fill="{MUTED}">Less</text>'
    )
    cursor += less_width + 8
    for level in range(5):
        parts.append(
            f'<rect x="{cursor:.2f}" y="284" width="{swatch}" height="{swatch}" '
            f'rx="2" fill="{LEVEL_COLORS[level]}"/>'
        )
        cursor += swatch + swatch_gap
    parts.append(
        f'<text class="chart-label" x="{RIGHT}" y="294" font-family="{MONO}" '
        f'font-size="{LEGEND_SIZE}" text-anchor="end" fill="{MUTED}">More</text>'
    )

    css = ""
    if not static:
        css = (
            "@keyframes wash{from{opacity:0}to{opacity:1}}"
            ".cell{opacity:1;animation:wash "
            f"{REVEAL_DURATION:.2f}s ease-out backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".cell{animation:none!important;opacity:1!important}}"
        )

    label = (
        f"{data.get('username', 'GitHub')} contribution activity, every day, in green"
    )
    description = (
        f"Contribution heatmap for {data.get('username', 'GitHub')} covering "
        f"{len(days)} days from {first_date} to {last_date}: {total} contributions "
        f"across {active} active days, longest streak {longest} days. Each rounded "
        "square is one day, shaded from light to dark green by contribution count."
    )
    body = (
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}" fill="{PAPER}"/>'
        f"{''.join(parts)}"
    )
    return accessible_svg(WIDTH, HEIGHT, body, css, label, description)
