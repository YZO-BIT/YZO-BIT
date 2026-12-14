#!/usr/bin/env python3
"""Render the editorial contribution heatmap as a standalone SVG card.

The card is built from the real GitHub contribution dataset in
``data/contributions.json`` (written by ``scripts/fetch_contributions.py``).
Nothing is invented: every rendered square corresponds to a dated row in that
file, and invalid data aborts the render with a report instead of silently
filling gaps.

Usage:
    python scripts/render_heatmap.py [--out cards/heatmap.svg]
    STATIC=1 python scripts/render_heatmap.py --out <preview.svg>
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from pathlib import Path

try:
    from .editorial import (
        INK,
        MONO,
        MUTED,
        PAPER,
        RADIUS,
        SERIF,
        escape,
        font_face_css,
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
        font_face_css,
    )

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "data" / "contributions.json"
DEFAULT_OUTPUT = ROOT / "cards" / "heatmap.svg"

WIDTH = 880
HEIGHT = 245
PAD = 40

# Contribution levels are supplied by the dataset (GitHub's data-level).
# This fallback is only used when a row has no level, and mirrors the
# thresholds present in the current data: 0, 1-3, 4-6, 7-9, 10+.
LEVEL_COLORS = {
    0: "#e0e0d9",
    1: "#9be9a8",
    2: "#40c463",
    3: "#30a14e",
    4: "#216e39",
}
GREEN = LEVEL_COLORS[4]

# Calendar geometry
CELL = 11.5
GAP = 3
STEP = CELL + GAP
LABEL_W = 30
GRID_LEFT = PAD + LABEL_W
GRID_TOP = 103

# Typography anchors
HEADING_SIZE = 34
HEADING_Y = 62
MONTH_SIZE = 9.5
MONTH_Y = 96
WEEKDAY_SIZE = 9
META_SIZE = 10
LEGEND_SIZE = 9.5
LEGEND_Y = 222
RIGHT = WIDTH - PAD

# Reveal: one calm left-to-right sweep, ~1.94 s end to end.
REVEAL_START = 0.08
REVEAL_STEP = 0.030
REVEAL_DURATION = 0.30


def count_to_level(count: int) -> int:
    """Deterministic fallback mapping when a row has no usable level."""
    if count <= 0:
        return 0
    if count <= 3:
        return 1
    if count <= 6:
        return 2
    if count <= 9:
        return 3
    return 4


def validate_days(days: list[dict]) -> list[str]:
    """Report every structural problem in the contribution rows."""
    issues: list[str] = []
    if not days:
        return ["dataset contains no days"]

    seen: dict[str, int] = {}
    parsed: list[tuple[dt.date, dict]] = []
    for row in days:
        raw_date = row.get("date")
        if not isinstance(raw_date, str):
            issues.append(f"row without a date: {row!r}")
            continue
        try:
            date = dt.date.fromisoformat(raw_date)
        except ValueError:
            issues.append(f"invalid date: {raw_date!r}")
            continue
        count = row.get("count")
        if not isinstance(count, int) or isinstance(count, bool):
            issues.append(f"{raw_date}: non-integer count {count!r}")
            continue
        if count < 0:
            issues.append(f"{raw_date}: negative count {count}")
        level = row.get("level")
        if level is not None:
            if not isinstance(level, int) or isinstance(level, bool):
                issues.append(f"{raw_date}: non-integer level {level!r}")
            elif level not in LEVEL_COLORS:
                issues.append(f"{raw_date}: level {level} outside 0-4")
        seen[raw_date] = seen.get(raw_date, 0) + 1
        parsed.append((date, row))

    for raw_date, hits in seen.items():
        if hits > 1:
            issues.append(f"duplicate date: {raw_date} ({hits} rows)")

    ordered = [date for date, _row in parsed]
    if ordered != sorted(ordered):
        issues.append("days are not sorted ascending by date")

    unique = set(ordered)
    if unique:
        cursor = min(unique)
        end = max(unique)
        while cursor <= end:
            if cursor not in unique:
                issues.append(f"missing date: {cursor.isoformat()}")
            cursor += dt.timedelta(days=1)
    return issues


def load_dataset(path: Path = DEFAULT_INPUT) -> tuple[dict, list[str]]:
    """Load the dataset and return it together with any validation issues."""
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    days = data.get("days")
    if not isinstance(days, list):
        return data, ["dataset has no 'days' list"]
    return data, validate_days(days)


def build_weeks(days: list[dict]) -> list[list[dict | None]]:
    """Lay the dated rows out as Sunday-first week columns of seven days."""
    if not days:
        return []
    dates = [dt.date.fromisoformat(row["date"]) for row in days]
    lead = (dates[0].weekday() + 1) % 7  # Python: Monday=0 .. Sunday=6
    weeks: list[list[dict | None]] = []
    column: list[dict | None] = [None] * lead
    for row in days:
        date = dt.date.fromisoformat(row["date"])
        slot = (date.weekday() + 1) % 7
        if len(column) < slot:
            # A gap in the data: leave the missing weekday empty rather than
            # inventing a contribution for it.
            column.extend([None] * (slot - len(column)))
        column.append(row)
        if len(column) == 7:
            weeks.append(column)
            column = []
    if column:
        column.extend([None] * (7 - len(column)))
        weeks.append(column)
    return weeks


def month_labels(weeks: list[list[dict | None]]) -> list[tuple[str, int]]:
    """Month abbreviations and the column each one starts in.

    A month is labelled in the week column that contains its first day, so the
    label always sits directly above the first square of that month.
    """
    labels: list[tuple[str, int]] = []
    seen: set[tuple[int, int]] = set()
    for index, column in enumerate(weeks):
        for cell in column:
            if cell is None:
                continue
            date = dt.date.fromisoformat(cell["date"])
            key = (date.year, date.month)
            if date.day == 1 and key not in seen:
                seen.add(key)
                labels.append((date.strftime("%b"), index))
    if weeks:
        first = next((cell for cell in weeks[0] if cell is not None), None)
        if first is not None:
            date = dt.date.fromisoformat(first["date"])
            key = (date.year, date.month)
            if key not in seen:
                seen.add(key)
                labels.insert(0, (date.strftime("%b"), 0))
    return labels


def _month_day_label(date: dt.date) -> str:
    return date.strftime("%b %d, %Y").replace(" 0", " ")


def build_heatmap_svg(data: dict, static: bool = False) -> str:
    """Build the heatmap SVG from a validated contribution dataset."""
    days = data["days"]
    weeks = build_weeks(days)
    if not weeks:
        raise ValueError("no contribution rows to render")

    counts = {row["date"]: int(row["count"]) for row in days}
    levels = {row["date"]: int(row["count"]) for row in days}
    for row in days:
        level = row.get("level")
        if isinstance(level, int) and not isinstance(level, bool) and level in LEVEL_COLORS:
            levels[row["date"]] = level
        else:
            levels[row["date"]] = count_to_level(int(row["count"]))

    total = sum(counts.values())
    active = sum(1 for value in counts.values() if value > 0)
    first_date = min(counts)
    last_date = max(counts)
    longest = int(data.get("longest_streak", 0) or 0)

    parts: list[str] = []

    # Heading: one text element, two typographic voices.
    parts.append(
        f'<text x="{PAD}" y="{HEADING_Y}" font-family="{SERIF}" '
        f'font-size="{HEADING_SIZE}" letter-spacing="-0.4" fill="{INK}">'
        f'<tspan>Every day, </tspan>'
        f'<tspan font-style="italic" fill="{GREEN}">in green</tspan>'
        f"</text>"
    )

    # Right-aligned metadata.
    parts.append(
        f'<text x="{RIGHT}" y="48" font-family="{MONO}" font-size="11" '
        f'letter-spacing="1.2" text-anchor="end" fill="{INK}">GITHUB ACTIVITY</text>'
    )
    parts.append(
        f'<text x="{RIGHT}" y="66" font-family="{MONO}" font-size="{META_SIZE}" '
        f'text-anchor="end" fill="{MUTED}">'
        f"{escape(f'{total} CONTRIBUTIONS · {active} ACTIVE DAYS')}</text>"
    )

    # Month labels above the grid.
    for label, column in month_labels(weeks):
        x = GRID_LEFT + column * STEP
        parts.append(
            f'<text class="month" x="{x:.2f}" y="{MONTH_Y}" font-family="{MONO}" '
            f'font-size="{MONTH_SIZE}" fill="{MUTED}">{escape(label)}</text>'
        )

    # Weekday gutter.
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        y = GRID_TOP + row * STEP + CELL * 0.78
        parts.append(
            f'<text x="{GRID_LEFT - 6}" y="{y:.2f}" font-family="{MONO}" '
            f'font-size="{WEEKDAY_SIZE}" text-anchor="end" fill="{MUTED}">'
            f"{name}</text>"
        )

    # Calendar cells.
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
            if static:
                attrs = ""
            else:
                attrs = f' class="cell" style="animation-delay:{delay:.3f}s"'
            parts.append(
                f'<rect{attrs} x="{x:.2f}" y="{y:.2f}" width="{CELL}" '
                f'height="{CELL}" rx="2.6" fill="{LEVEL_COLORS[level]}">'
                f"<title>{escape(title)}</title></rect>"
            )

    # Bottom-left provenance line.
    parts.append(
        f'<text x="{PAD}" y="{LEGEND_Y}" font-family="{MONO}" '
        f'font-size="{LEGEND_SIZE}" fill="{MUTED}">'
        f"{escape(f'{len(days)} DAYS · {_month_day_label(dt.date.fromisoformat(first_date)).upper()} — {_month_day_label(dt.date.fromisoformat(last_date)).upper()} · LONGEST STREAK {longest}')}"
        f"</text>"
    )

    # Legend, right aligned: Less -> More.
    swatch = 9
    swatch_gap = 3
    legend_width = 5 * swatch + 4 * swatch_gap
    more_width = 23
    less_width = 24
    group_width = less_width + 8 + legend_width + 8 + more_width
    cursor = RIGHT - group_width
    parts.append(
        f'<text x="{cursor + less_width:.2f}" y="{LEGEND_Y}" font-family="{MONO}" '
        f'font-size="{LEGEND_SIZE}" text-anchor="end" fill="{MUTED}">Less</text>'
    )
    cursor += less_width + 8
    for level in range(5):
        parts.append(
            f'<rect x="{cursor:.2f}" y="{LEGEND_Y - swatch + 1:.2f}" width="{swatch}" '
            f'height="{swatch}" rx="2" fill="{LEVEL_COLORS[level]}"/>'
        )
        cursor += swatch + swatch_gap
    parts.append(
        f'<text x="{RIGHT}" y="{LEGEND_Y}" font-family="{MONO}" '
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
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
        f'aria-labelledby="heatmap-title heatmap-desc">'
        f'<title id="heatmap-title">{escape(label)}</title>'
        f'<desc id="heatmap-desc">{escape(description)}</desc>'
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
        "--static", action="store_true", help="omit the reveal animation"
    )
    args = parser.parse_args()

    env_static = os.environ.get("STATIC", "").lower() in {"1", "true", "yes"}
    static = bool(args.static or env_static)

    data, issues = load_dataset(args.input)
    if issues:
        print("Contribution data problems:", file=os.sys.stderr)
        for issue in issues:
            print(f"  - {issue}", file=os.sys.stderr)
        raise SystemExit(1)

    svg = build_heatmap_svg(data, static=static)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(svg, encoding="utf-8")
    days = data["days"]
    print(
        f"wrote {args.out} ({len(svg.encode('utf-8')) // 1024} KB, "
        f"{len(days)} days, {len(build_weeks(days))} weeks, "
        f"{'static' if static else 'animated'})"
    )


if __name__ == "__main__":
    main()
