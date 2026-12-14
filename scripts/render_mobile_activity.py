#!/usr/bin/env python3
"""Render the narrow-screen activity and contribution-statistics card.

The monthly chart uses the complete width of the mobile canvas. Snapshot
statistics are calculated from the same daily records as the desktop card and
are placed below the chart in a two-column, readable arrangement.
"""

from __future__ import annotations

import datetime as dt

try:
    from .editorial import (
        ACCENT,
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
    from .render_activity import (
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        compute_stats,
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
        RULE,
        SERIF,
        escape,
    )
    from mobile_common import WIDTH as MOBILE_WIDTH  # type: ignore
    from mobile_common import accessible_svg, measure  # type: ignore
    from render_activity import (  # type: ignore
        REVEAL_DURATION,
        REVEAL_START,
        REVEAL_STEP,
        compute_stats,
    )

WIDTH = MOBILE_WIDTH
HEIGHT = 830
PAD = 24
RIGHT = WIDTH - PAD

CHART_X = PAD
CHART_W = WIDTH - 2 * PAD
BASELINE = 350
MAX_BAR_H = 120
BAR_W = 18
BAR_R = 4

TOTAL_SIZE = 72
TOTAL_WORD_SIZE = 30
DESCRIPTION_SIZE = 18
AXIS_SIZE = 14.2
COUNT_SIZE = 15.5
META_SIZE = 15.5
STAT_VALUE_SIZE = 36


def _fmt_date(date: dt.date) -> str:
    return date.strftime("%b %d, %Y").replace(" 0", " ")


def _fmt_date_short(date: dt.date) -> str:
    return date.strftime("%b %d, %Y").upper().replace(" 0", " ")


def _stat(
    parts: list[str],
    x: int,
    label_y: int,
    value_y: int,
    label: str,
    value: str,
    unit: str,
    note: str | None = None,
) -> None:
    parts.append(
        f'<text class="metadata" x="{x}" y="{label_y}" font-family="{MONO}" '
        f'font-size="16" letter-spacing="0.8" fill="{MUTED}">'
        f"{escape(label)}</text>"
    )
    parts.append(
        f'<text class="card-heading" x="{x}" y="{value_y}" '
        f'font-family="{SERIF}" font-size="{STAT_VALUE_SIZE}" fill="{INK}">'
        f"{value}</text>"
    )
    value_width = measure(value, STAT_VALUE_SIZE, face="instrument-serif")
    parts.append(
        f'<text class="metadata" x="{x + value_width + 7:.2f}" y="{value_y}" '
        f'font-family="{MONO}" font-size="{META_SIZE}" fill="{MUTED}">'
        f"{escape(unit)}</text>"
    )
    if note:
        for line_index, line in enumerate(note):
            parts.append(
                f'<text class="metadata" x="{x}" y="{value_y + 22 + line_index * 20}" '
                f'font-family="{MONO}" font-size="14.2" fill="{MUTED}">'
                f"{escape(line)}</text>"
            )


def build_mobile_activity_svg(data: dict, static: bool = False) -> str:
    """Build the mobile activity card from validated daily records."""
    stats = compute_stats(data["days"])
    monthly = stats["monthly"]
    parts: list[str] = []

    parts.append(
        f'<text class="metadata" x="{PAD}" y="32" font-family="{MONO}" '
        f'font-size="16" letter-spacing="1" fill="{MUTED}">'
        "GITHUB CONTRIBUTION ACTIVITY</text>"
    )
    total = str(stats["total"])
    total_width = measure(total, TOTAL_SIZE, face="instrument-serif")
    parts.append(
        f'<text class="major" x="{PAD}" y="102" font-family="{SERIF}" '
        f'font-size="{TOTAL_SIZE}" letter-spacing="-1.5" fill="{INK}">'
        f"{total}</text>"
    )
    parts.append(
        f'<text class="major" x="{PAD + total_width + 7:.2f}" y="102" '
        f'font-family="{SERIF}" font-style="italic" '
        f'font-size="{TOTAL_WORD_SIZE}" fill="{INK}">contributions</text>'
    )
    description_lines = (
        f"Recorded across {stats['total_days']} days, from "
        f"{_fmt_date(stats['first_date'])}",
        f"to {_fmt_date(stats['last_date'])}.",
    )
    for line_index, line in enumerate(description_lines):
        parts.append(
            f'<text class="body" x="{PAD}" y="{140 + line_index * 24}" '
            f'font-family="{GEIST}" font-size="{DESCRIPTION_SIZE}" '
            f'fill="{MUTED}">{escape(line)}</text>'
        )

    parts.append(
        f'<text class="metadata" x="{PAD}" y="202" font-family="{MONO}" '
        f'font-size="16" letter-spacing="1" fill="{MUTED}">'
        "MONTHLY CONTRIBUTIONS</text>"
    )

    slot = CHART_W / len(monthly)
    scale = (MAX_BAR_H / stats["busiest_month_total"]) if stats["busiest_month_total"] else 0
    busiest_key = stats["busiest_month"]["key"]
    for index, bucket in enumerate(monthly):
        centre = CHART_X + slot * (index + 0.5)
        total = bucket["total"]
        if total <= 0:
            continue
        height = total * scale
        y = BASELINE - height
        x = centre - BAR_W / 2
        if bucket["key"] == busiest_key:
            fill = ACCENT
            stroke = "none"
            stroke_width = 0
        elif bucket["partial"]:
            fill = "none"
            stroke = INK
            stroke_width = 1.5
        else:
            fill = INK
            stroke = "none"
            stroke_width = 0
        delay = REVEAL_START + REVEAL_STEP * index
        attrs = "" if static else f' class="bar" style="animation-delay:{delay:.3f}s"'
        bar_title = "{}: {} contributions".format(bucket["label"], total)
        parts.append(
            f'<rect{attrs} x="{x:.2f}" y="{y:.2f}" width="{BAR_W}" '
            f'height="{height:.2f}" rx="{BAR_R}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{stroke_width}">'
            f"<title>{escape(bar_title)}</title></rect>"
        )
        if bucket["key"] == busiest_key:
            parts.append(
                f'<text class="chart-label" x="{centre:.2f}" y="{y - 9:.2f}" '
                f'font-family="{MONO}" font-size="{COUNT_SIZE}" '
                f'text-anchor="middle" fill="{INK}">{total}</text>'
            )

    # Alternate month labels keep the full chart readable. Every bar retains a
    # full month-and-total tooltip, so no source date or statistic is lost.
    for index, bucket in enumerate(monthly):
        if index % 3:
            continue
        centre = CHART_X + slot * (index + 0.5)
        parts.append(
            f'<text class="chart-label" x="{centre:.2f}" y="374" '
            f'font-family="{MONO}" font-size="{AXIS_SIZE}" text-anchor="middle" '
            f'fill="{MUTED}">{escape(bucket["axis_label"])}</text>'
        )

    parts.append(
        f'<text class="metadata" x="{PAD}" y="410" font-family="{MONO}" '
        f'font-size="15.5" fill="{MUTED}">* PARTIAL MONTH</text>'
    )
    partials = [bucket for bucket in monthly if bucket["partial"]]
    for line_index, bucket in enumerate(partials):
        line = (
            f"{bucket['label'].upper()} COVERS "
            f"{bucket['days_covered']}/{bucket['days_in_month']} DAYS"
        )
        parts.append(
            f'<text class="metadata" x="{PAD}" y="{432 + line_index * 22}" '
            f'font-family="{MONO}" font-size="15.5" fill="{MUTED}">'
            f"{escape(line)}</text>"
        )
    source_lines = (
        f"SNAPSHOT {_fmt_date_short(stats['last_date'])}",
        "SOURCE: GITHUB CONTRIBUTIONS CALENDAR",
        f"FOR {str(data.get('username', 'GITHUB')).upper()}",
    )
    for line_index, line in enumerate(source_lines):
        parts.append(
            f'<text class="metadata" x="{PAD}" y="{482 + line_index * 22}" '
            f'font-family="{MONO}" font-size="15.5" fill="{MUTED}">'
            f"{escape(line)}</text>"
        )

    parts.append(
        f'<text class="metadata" x="{PAD}" y="562" font-family="{MONO}" '
        f'font-size="16" letter-spacing="1" fill="{MUTED}">'
        "SNAPSHOT STATISTICS</text>"
    )
    _stat(parts, PAD, 584, 630, "LONGEST STREAK", str(stats["longest_streak"]), "DAYS")
    _stat(
        parts,
        228,
        584,
        630,
        "CURRENT STREAK",
        str(stats["current_streak"]),
        "DAYS",
        ("AS OF SNAPSHOT DAY", _fmt_date_short(stats["last_date"])),
    )
    parts.append(
        f'<line x1="{PAD}" y1="696" x2="{RIGHT}" y2="696" '
        f'stroke="{RULE}" stroke-width="1"/>'
    )
    _stat(
        parts,
        PAD,
        726,
        772,
        "ACTIVE DAYS",
        str(stats["active_days"]),
        f"OF {stats['total_days']} DAYS",
    )
    _stat(
        parts,
        228,
        726,
        772,
        "BUSIEST DAY",
        str(stats["busiest_day_count"]),
        f"ON {_fmt_date_short(stats['busiest_day'])}",
    )

    css = ""
    if not static:
        css = (
            "@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
            ".bar{opacity:1;transform-box:fill-box;transform-origin:bottom center;"
            f"animation:grow {REVEAL_DURATION:.2f}s cubic-bezier(.22,.61,.36,1) backwards}}"
            "@media (prefers-reduced-motion: reduce){"
            ".bar{animation:none!important;transform:none!important;opacity:1!important}}"
        )

    label = (
        f"{stats['total']} GitHub contributions by {data.get('username', 'GitHub')} "
        f"between {_fmt_date(stats['first_date'])} and {_fmt_date(stats['last_date'])}"
    )
    description = (
        f"Activity card: {stats['total']} contributions across {stats['total_days']} days, "
        f"{stats['active_days']} active days, longest streak {stats['longest_streak']} days, "
        f"current streak {stats['current_streak']} days at the snapshot date, busiest day "
        f"{_fmt_date(stats['busiest_day'])} with {stats['busiest_day_count']} contributions, "
        f"busiest month {stats['busiest_month']['label']} with "
        f"{stats['busiest_month_total']} contributions. The bar chart shows monthly totals; "
        f"partial months are marked with an asterisk."
    )
    body = (
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}" fill="{PAPER}"/>'
        f"{''.join(parts)}"
    )
    return accessible_svg(WIDTH, HEIGHT, body, css, label, description)
