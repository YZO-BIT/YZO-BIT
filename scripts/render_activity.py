#!/usr/bin/env python3
"""Render the editorial activity statistics card as a standalone SVG.

Every figure on the card is calculated from the validated daily records in
``data/contributions.json``; the precomputed metadata is only used as a
cross-check and is never trusted for display.

Usage:
    python scripts/render_activity.py [--out cards/activity.svg]
    STATIC=1 python scripts/render_activity.py --out <preview.svg>
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import os
from pathlib import Path

try:
    from .editorial import (
        ACCENT,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        GEIST,
        escape,
        font_face_css,
    )
except ImportError:  # direct script execution
    from editorial import (  # type: ignore
        ACCENT,
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        RULE,
        SERIF,
        GEIST,
        escape,
        font_face_css,
    )

try:
    from .render_heatmap import validate_days
except ImportError:  # direct script execution
    from render_heatmap import validate_days  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "data" / "contributions.json"
DEFAULT_OUTPUT = ROOT / "cards" / "activity.svg"

WIDTH = 880
HEIGHT = 340
PAD = 40
RIGHT = WIDTH - PAD

# Column split: the chart owns ~68% of the content width, the stat list ~32%.
COLUMN_GAP = 32
LEFT_W = 544
RIGHT_X = PAD + LEFT_W + COLUMN_GAP  # 616

# Chart geometry
CHART_X = PAD
CHART_W = 520
BASELINE = 276
MAX_BAR_H = 84
BAR_W = 22
BAR_R = 4

# Typography anchors
EYEBROW_Y = 52
TOTAL_Y = 132
TOTAL_SIZE = 76
TOTAL_WORD_SIZE = 38
DESCRIPTION_Y = 162
COUNT_LABEL_SIZE = 10
MONTH_LABEL_SIZE = 8
MONTH_LABEL_Y = 290
CAPTION_Y = 306
SOURCE_Y = 322

# Right column anchors
STAT_EYEBROW_Y = 52
STAT_UNIT_SIZE = 9.5
STAT_NOTE_SIZE = 8.5
STAT_VALUE_SIZE = 30

# Reveal: one calm left-to-right growth, ~1.76 s end to end.
REVEAL_START = 0.06
REVEAL_STEP = 0.10
REVEAL_DURATION = 0.50


def month_buckets(days: list[dict]) -> list[dict]:
    """Group the daily records into calendar-month buckets.

    A bucket is flagged as partial when the dataset does not cover every day
    of that month (the first and last month of the window always are).
    """
    buckets: dict[str, dict] = {}
    for row in days:
        date = dt.date.fromisoformat(row["date"])
        key = f"{date.year:04d}-{date.month:02d}"
        bucket = buckets.setdefault(
            key,
            {
                "key": key,
                "year": date.year,
                "month": date.month,
                "total": 0,
                "days_covered": 0,
                "days_in_month": calendar.monthrange(date.year, date.month)[1],
            },
        )
        bucket["total"] += int(row["count"])
        bucket["days_covered"] += 1
    ordered = [buckets[key] for key in sorted(buckets)]
    for bucket in ordered:
        bucket["partial"] = bucket["days_covered"] < bucket["days_in_month"]
        bucket["label"] = f"{dt.date(bucket['year'], bucket['month'], 1):%b} {bucket['year'] % 100:02d}"
        bucket["axis_label"] = bucket["label"].upper() + ("*" if bucket["partial"] else "")
    return ordered


def longest_streak(days: list[dict]) -> int:
    """Longest run of consecutive days with at least one contribution."""
    best = 0
    run = 0
    for row in days:
        if int(row["count"]) > 0:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best


def current_streak(days: list[dict], include_snapshot_day: bool = True) -> int:
    """Run of contributing days ending at the dataset's latest date.

    The snapshot day is the dataset's last date. By default it counts like any
    other day, so a snapshot day without contributions ends the streak (the
    value GitHub's own metadata reports). Passing ``include_snapshot_day=False``
    treats that possibly incomplete day as "not yet finished" and measures the
    run that ends the day before it.
    """
    ordered = list(days)
    if not include_snapshot_day and ordered and int(ordered[-1]["count"]) == 0:
        ordered = ordered[:-1]
    streak = 0
    for row in reversed(ordered):
        if int(row["count"]) > 0:
            streak += 1
        else:
            break
    return streak


def busiest_day(days: list[dict]) -> tuple[dt.date, int]:
    """The day with the most contributions (earliest date wins a tie)."""
    best_date = dt.date.fromisoformat(days[0]["date"])
    best_count = int(days[0]["count"])
    for row in days:
        count = int(row["count"])
        if count > best_count:
            best_date = dt.date.fromisoformat(row["date"])
            best_count = count
    return best_date, best_count


def busiest_month(buckets: list[dict]) -> tuple[dict, int]:
    """The month with the most contributions (earliest month wins a tie)."""
    best = buckets[0]
    for bucket in buckets:
        if bucket["total"] > best["total"]:
            best = bucket
    return best, best["total"]


def compute_stats(days: list[dict]) -> dict:
    """Calculate every displayed statistic from the daily records."""
    if not days:
        raise ValueError("no contribution rows to summarise")
    buckets = month_buckets(days)
    total = sum(int(row["count"]) for row in days)
    active = sum(1 for row in days if int(row["count"]) > 0)
    best_date, best_count = busiest_day(days)
    best_bucket, best_total = busiest_month(buckets)
    return {
        "total": total,
        "total_days": len(days),
        "active_days": active,
        "longest_streak": longest_streak(days),
        "current_streak": current_streak(days, include_snapshot_day=True),
        "current_streak_excluding_snapshot": current_streak(
            days, include_snapshot_day=False
        ),
        "busiest_day": best_date,
        "busiest_day_count": best_count,
        "busiest_month": best_bucket,
        "busiest_month_total": best_total,
        "monthly": buckets,
        "first_date": dt.date.fromisoformat(days[0]["date"]),
        "last_date": dt.date.fromisoformat(days[-1]["date"]),
    }


def load_days(path: Path = DEFAULT_INPUT) -> tuple[dict, list[str]]:
    """Load and validate the contribution dataset."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    days = data.get("days")
    if not isinstance(days, list):
        return data, ["dataset has no 'days' list"]
    return data, validate_days(days)


def _fmt_date(date: dt.date) -> str:
    return date.strftime("%b %d, %Y").replace(" 0", " ")


def _fmt_date_short(date: dt.date) -> str:
    return date.strftime("%b %d, %Y").upper().replace(" 0", " ")


def build_activity_svg(data: dict, static: bool = False) -> str:
    """Build the activity card from the validated contribution records."""
    days = data["days"]
    stats = compute_stats(days)
    monthly = stats["monthly"]

    parts: list[str] = []

    # Left column ------------------------------------------------------------
    parts.append(
        f'<text x="{PAD}" y="{EYEBROW_Y}" font-family="{MONO}" font-size="10" '
        f'letter-spacing="1.3" fill="{MUTED}">GITHUB CONTRIBUTION ACTIVITY</text>'
    )
    parts.append(
        f'<text x="{PAD}" y="{TOTAL_Y}" font-family="{SERIF}" '
        f'font-size="{TOTAL_SIZE}" letter-spacing="-1.5" fill="{INK}">'
        f'<tspan>{stats["total"]}</tspan>'
        f'<tspan font-style="italic" font-size="{TOTAL_WORD_SIZE}" dx="6">'
        f"&#160;contributions</tspan>"
        f"</text>"
    )
    description = (
        f"Recorded across {stats['total_days']} days, from "
        f"{_fmt_date(stats['first_date'])} to {_fmt_date(stats['last_date'])}."
    )
    parts.append(
        f'<text x="{PAD}" y="{DESCRIPTION_Y}" font-family="{GEIST}" font-size="13" '
        f'fill="{MUTED}">{escape(description)}</text>'
    )

    # Monthly bars
    slot = CHART_W / len(monthly)
    scale = (MAX_BAR_H / stats["busiest_month_total"]) if stats["busiest_month_total"] else 0
    busiest_key = stats["busiest_month"]["key"]
    for index, bucket in enumerate(monthly):
        centre = CHART_X + slot * (index + 0.5)
        total = bucket["total"]
        if total <= 0:
            continue  # zero months get no bar at all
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
            f"<title>{escape(bar_title)}</title>"
            f"</rect>"
        )
        if bucket["key"] == busiest_key:
            parts.append(
                f'<text x="{centre:.2f}" y="{y - 9:.2f}" font-family="{MONO}" '
                f'font-size="{COUNT_LABEL_SIZE}" text-anchor="middle" fill="{INK}">'
                f"{total}</text>"
            )

    for index, bucket in enumerate(monthly):
        centre = CHART_X + slot * (index + 0.5)
        parts.append(
            f'<text x="{centre:.2f}" y="{MONTH_LABEL_Y}" font-family="{MONO}" '
            f'font-size="{MONTH_LABEL_SIZE}" text-anchor="middle" fill="{MUTED}">'
            f"{escape(bucket['axis_label'])}</text>"
        )

    partials = [bucket for bucket in monthly if bucket["partial"]]
    if partials:
        detail = " · ".join(
            f"{bucket['label']} covers {bucket['days_covered']}/{bucket['days_in_month']} days"
            for bucket in partials
        )
        parts.append(
            f'<text x="{PAD}" y="{CAPTION_Y}" font-family="{MONO}" '
            f'font-size="8" fill="{MUTED}">'
            f"{escape('* PARTIAL MONTH — ' + detail)}</text>"
        )
    source = (
        f"SNAPSHOT {_fmt_date_short(stats['last_date'])} · SOURCE: GITHUB CONTRIBUTIONS "
        f"CALENDAR FOR {str(data.get('username', 'GITHUB')).upper()}"
    )
    parts.append(
        f'<text x="{PAD}" y="{SOURCE_Y}" font-family="{MONO}" font-size="8" '
        f'fill="{MUTED}">{escape(source)}</text>'
    )

    # Right column -----------------------------------------------------------
    parts.append(
        f'<text x="{RIGHT_X}" y="{STAT_EYEBROW_Y}" font-family="{MONO}" '
        f'font-size="10" letter-spacing="1.3" fill="{MUTED}">SNAPSHOT STATISTICS</text>'
    )

    def stat_label(y: int, text: str) -> None:
        parts.append(
            f'<text x="{RIGHT_X}" y="{y}" font-family="{MONO}" font-size="9" '
            f'letter-spacing="1.1" fill="{MUTED}">{escape(text)}</text>'
        )

    def stat_value(y: int, value: str, unit: str) -> None:
        parts.append(
            f'<text x="{RIGHT_X}" y="{y}" font-family="{SERIF}" '
            f'font-size="{STAT_VALUE_SIZE}" fill="{INK}">{value}'
            f'<tspan font-family="{MONO}" font-size="{STAT_UNIT_SIZE}" dx="7" '
            f'fill="{MUTED}">{escape(unit)}</tspan></text>'
        )

    def rule(y: int) -> None:
        parts.append(
            f'<line x1="{RIGHT_X}" y1="{y}" x2="{RIGHT}" y2="{y}" '
            f'stroke="{RULE}" stroke-width="1"/>'
        )

    stat_label(82, "LONGEST STREAK")
    stat_value(112, str(stats["longest_streak"]), "DAYS")
    rule(126)

    stat_label(148, "CURRENT STREAK")
    stat_value(178, str(stats["current_streak"]), "DAYS")
    streak_note = "AS OF SNAPSHOT DAY {}".format(_fmt_date_short(stats["last_date"]))
    parts.append(
        f'<text x="{RIGHT_X}" y="191" font-family="{MONO}" '
        f'font-size="{STAT_NOTE_SIZE}" fill="{MUTED}">'
        f"{escape(streak_note)}</text>"
    )
    rule(202)

    stat_label(224, "ACTIVE DAYS")
    stat_value(254, str(stats["active_days"]), f"OF {stats['total_days']} DAYS")
    rule(268)

    stat_label(290, "BUSIEST DAY")
    stat_value(
        320,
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
    description_text = (
        f"Activity card: {stats['total']} contributions across {stats['total_days']} days, "
        f"{stats['active_days']} active days, longest streak {stats['longest_streak']} days, "
        f"current streak {stats['current_streak']} days at the snapshot date, busiest day "
        f"{_fmt_date(stats['busiest_day'])} with {stats['busiest_day_count']} contributions, "
        f"busiest month {stats['busiest_month']['label']} with "
        f"{stats['busiest_month_total']} contributions. The bar chart shows monthly totals; "
        f"partial months are marked with an asterisk."
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-labelledby="activity-title activity-desc">'
        f'<title id="activity-title">{escape(label)}</title>'
        f'<desc id="activity-desc">{escape(description_text)}</desc>'
        f"<style><![CDATA[{font_face_css()}{css}]]></style>"
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="{RADIUS}" fill="{PAPER}"/>'
        f"{''.join(parts)}"
        f"</svg>"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--static", action="store_true", help="omit the bar reveal animation"
    )
    args = parser.parse_args()

    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)

    data, issues = load_days(args.input)
    if issues:
        print("Contribution data problems:", file=os.sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=os.sys.stderr)
        raise SystemExit(1)

    svg = build_activity_svg(data, static=static)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding="utf-8")
    stats = compute_stats(data["days"])
    print(
        f"wrote {args.out} ({len(svg.encode('utf-8')) // 1024} KB, "
        f"{stats['total']} contributions, {len(stats['monthly'])} month buckets, "
        f"{'static' if static else 'animated'})"
    )


if __name__ == "__main__":
    main()
