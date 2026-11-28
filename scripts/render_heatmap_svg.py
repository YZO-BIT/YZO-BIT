#!/usr/bin/env python3
"""
Render GitHub-style contribution heatmap SVG from contributions.json.
Outputs contrib-heatmap.svg in the project root.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path

PALETTE = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353", "#69f0a0"]

CELL_SIZE = 11
CELL_GAP = 2
WEEK_COUNT = 53
DAY_COUNT = 7

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
LEFT_LABELS = ["Mon", "", "Wed", "", "Fri", "", ""]

LEGEND_LABELS = ["Less", "", "", "", "", "More"]

PADDING_LEFT = 48
PADDING_TOP = 24
PADDING_BOTTOM = 48
PADDING_RIGHT = 16

CALENDAR_WIDTH = WEEK_COUNT * (CELL_SIZE + CELL_GAP) - CELL_GAP
CALENDAR_HEIGHT = DAY_COUNT * (CELL_SIZE + CELL_GAP) - CELL_GAP

SVG_WIDTH = PADDING_LEFT + CALENDAR_WIDTH + PADDING_RIGHT
SVG_HEIGHT = PADDING_TOP + CALENDAR_HEIGHT + PADDING_BOTTOM + 40


def load_contributions():
    data_path = Path(__file__).parent.parent / "data" / "contributions.json"
    with open(data_path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_color_for_count(count, max_count):
    if count == 0:
        return PALETTE[0]
    if max_count == 0:
        return PALETTE[1]
    if count >= max_count * 0.9:
        return PALETTE[5]
    if count >= max_count * 0.7:
        return PALETTE[4]
    if count >= max_count * 0.4:
        return PALETTE[3]
    if count >= max_count * 0.2:
        return PALETTE[2]
    return PALETTE[1]


def get_week_day_offsets(date_str):
    date = datetime.fromisoformat(date_str)
    year_start = datetime(date.year, 1, 1)
    days_diff = (date - year_start).days
    week = days_diff // 7
    day_of_week = date.weekday()
    return week, day_of_week


def build_cells(data):
    days = data["days"]
    max_count = max((d["count"] for d in days), default=0)

    cells_by_week_day = {}
    for day in days:
        week, dow = get_week_day_offsets(day["date"])
        if 0 <= week < WEEK_COUNT and 0 <= dow < DAY_COUNT:
            cells_by_week_day[(week, dow)] = day

    cells_svg = []
    for week in range(WEEK_COUNT):
        for dow in range(DAY_COUNT):
            x = PADDING_LEFT + week * (CELL_SIZE + CELL_GAP)
            y = PADDING_TOP + dow * (CELL_SIZE + CELL_GAP)

            day_data = cells_by_week_day.get((week, dow))
            if day_data:
                count = day_data["count"]
                date_str = day_data["date"]
            else:
                count = 0
                date_obj = datetime.now() - timedelta(weeks=WEEK_COUNT - week, days=6 - dow)
                date_str = date_obj.date().isoformat()

            color = get_color_for_count(count, max_count)
            tooltip = f"{count} contribution{'s' if count != 1 else ''} on {date_str}"

            delay = (week * DAY_COUNT + dow) * 0.008

            cells_svg.append(f'''      <rect x="{x}" y="{y}" width="{CELL_SIZE}" height="{CELL_SIZE}" rx="2" ry="2" fill="{color}" style="animation-delay: {delay:.3f}s;">
        <title>{tooltip}</title>
      </rect>''')

    return "\n".join(cells_svg)


def build_month_labels():
    labels = []
    current_month = -1
    for week in range(WEEK_COUNT):
        x = PADDING_LEFT + week * (CELL_SIZE + CELL_GAP) + CELL_SIZE // 2
        date_obj = datetime.now() - timedelta(weeks=WEEK_COUNT - week)
        month = date_obj.month - 1
        if month != current_month:
            current_month = month
            labels.append(f'''    <text x="{x}" y="{PADDING_TOP - 6}" text-anchor="middle" font-size="10" fill="#8b949e" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">{MONTH_LABELS[month]}</text>''')
    return "\n".join(labels)


def build_day_labels():
    labels = []
    for i, label in enumerate(LEFT_LABELS):
        if label:
            y = PADDING_TOP + i * (CELL_SIZE + CELL_GAP) + CELL_SIZE // 2 + 4
            labels.append(f'''    <text x="{PADDING_LEFT - 8}" y="{y}" text-anchor="end" font-size="9" fill="#8b949e" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">{label}</text>''')
    return "\n".join(labels)


def build_legend():
    legend_y = SVG_HEIGHT - 30
    legend_x = PADDING_LEFT
    swatch_size = 11
    swatch_gap = 3

    items = []
    for i, color in enumerate(PALETTE):
        x = legend_x + i * (swatch_size + swatch_gap)
        items.append(f'''      <rect x="{x}" y="{legend_y}" width="{swatch_size}" height="{swatch_size}" rx="2" ry="2" fill="{color}" />''')

    label_x = legend_x + len(PALETTE) * (swatch_size + swatch_gap) + 8
    items.append(f'''    <text x="{label_x}" y="{legend_y + 8}" font-size="10" fill="#8b949e" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">Less</text>''')
    label_x2 = label_x + 40
    items.append(f'''    <text x="{label_x2}" y="{legend_y + 8}" font-size="10" fill="#8b949e" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">More</text>''')

    return "\n".join(items)


def build_stats_footer(data):
    total = data.get("total", 0)
    current_streak = data.get("current_streak", 0)
    longest_streak = data.get("longest_streak", 0)

    footer_y = SVG_HEIGHT - 6
    return f'''    <text x="{PADDING_LEFT}" y="{footer_y}" font-size="11" fill="#c9d1d9" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-weight="600">{total} total</text>
    <text x="{PADDING_LEFT + 100}" y="{footer_y}" font-size="11" fill="#8b949e" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">Current streak: {current_streak}</text>
    <text x="{PADDING_LEFT + 260}" y="{footer_y}" font-size="11" fill="#8b949e" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace">Longest streak: {longest_streak}</text>'''


def generate_svg(data):
    cells = build_cells(data)
    month_labels = build_month_labels()
    day_labels = build_day_labels()
    legend = build_legend()
    stats = build_stats_footer(data)

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}">
  <style>
    @keyframes cellReveal {{
      from {{
        opacity: 0;
        transform: translate(-4px, -4px);
      }}
      to {{
        opacity: 1;
        transform: translate(0, 0);
      }}
    }}
    rect[data-cell] {{
      animation: cellReveal 0.4s ease-out forwards;
      opacity: 0;
    }}
  </style>
  <rect width="100%" height="100%" fill="#0d1117" />
  <g transform="translate(0, 0)">
{month_labels}
{day_labels}
{cells}
{legend}
{stats}
  </g>
</svg>'''
    return svg


def main():
    data = load_contributions()
    svg = generate_svg(data)

    out_path = Path(__file__).parent.parent / "contrib-heatmap.svg"
    out_path.write_text(svg, encoding="utf-8")
    print(f"Generated {out_path} ({SVG_WIDTH}x{SVG_HEIGHT})")


if __name__ == "__main__":
    main()