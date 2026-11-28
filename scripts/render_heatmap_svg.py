#!/usr/bin/env python3
import datetime
import html
import json
import os

HERE = os.path.dirname(__file__)
IN_PATH = os.path.join(HERE, "..", "data", "contributions.json")
OUT_PATH = os.path.join(HERE, "..", "contrib-heatmap.svg")

PALETTE = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353", "#69f0a0"]

CELL = 12
GAP = 3
STEP = CELL + GAP
PAD = 22
LEFT_LABEL_W = 30
TOP_LABEL_H = 20
TITLEBAR_H = 30

BG = "#0d1117"
FRAME = "#30363d"
MUTED = "#8b949e"
TEXT = "#e6edf3"
ACCENT = "#22d3ee"
GREEN = "#39d353"
GOLD = "#f2cc60"

COL_T = 0.018
ROW_T = 0.045
CELL_DUR = 0.42


def level_for(count):
    if count == 0:
        return 0
    if count <= 5:
        return 1
    if count <= 15:
        return 2
    if count <= 30:
        return 3
    if count <= 50:
        return 4
    return 5


def build_grid(days):
    first = datetime.date.fromisoformat(days[0]["date"])
    lead_pad = (first.weekday() + 1) % 7
    grid = []
    col = [None] * lead_pad
    for day in days:
        date = datetime.date.fromisoformat(day["date"])
        weekday = (date.weekday() + 1) % 7
        while len(col) < weekday:
            col.append(None)
        col.append((day["date"], day["count"], level_for(day["count"])))
        if len(col) == 7:
            grid.append(col)
            col = []
    if col:
        while len(col) < 7:
            col.append(None)
        grid.append(col)
    return grid


def streak_len(value):
    if isinstance(value, dict):
        return int(value.get("length", 0))
    return int(value or 0)


def render(data):
    days = data["days"]
    grid = build_grid(days)
    n_cols = len(grid)
    art_w = n_cols * STEP
    art_h = 7 * STEP

    canvas_w = PAD + LEFT_LABEL_W + art_w + PAD
    canvas_h = TITLEBAR_H + TOP_LABEL_H + art_h + 33

    css = (
        "@keyframes cell {\n"
        "  0% { opacity: 0; transform: translateY(-6px); }\n"
        "  100% { opacity: 1; transform: translateY(0); }\n"
        "}\n"
        ".c {\n"
        "  opacity: 0;\n"
        "  animation-name: cell;\n"
        f"  animation-duration: {CELL_DUR:.2f}s;\n"
        "  animation-timing-function: cubic-bezier(.2,.8,.2,1);\n"
        "  animation-fill-mode: forwards;\n"
        "  animation-iteration-count: 1;\n"
        "}"
    )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" '
        'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">',
        f"<style>{css}</style>",
        f'<rect width="{canvas_w}" height="{canvas_h}" rx="6" fill="{BG}"/>',
        f'<rect x="0.5" y="0.5" width="{canvas_w - 1}" height="{canvas_h - 1}" rx="6" '
        f'fill="none" stroke="{FRAME}" stroke-width="1"/>',
        f'<line x1="0" y1="{TITLEBAR_H}" x2="{canvas_w}" y2="{TITLEBAR_H}" '
        f'stroke="{FRAME}" stroke-opacity="0.35"/>',
    ]

    for i, dot_color in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        parts.append(
            f'<circle cx="{PAD + i * 16}" cy="{TITLEBAR_H / 2}" r="5" fill="{dot_color}"/>'
        )
    parts.append(
        f'<text x="{canvas_w / 2}" y="{TITLEBAR_H / 2 + 4}" fill="{MUTED}" '
        f'font-size="12" text-anchor="middle">'
        f"{html.escape('yash@github — ./contributions.sh')}</text>"
    )

    grid_top = TITLEBAR_H + TOP_LABEL_H
    grid_left = PAD + LEFT_LABEL_W

    seen_months = set()
    for ci, column in enumerate(grid):
        first_cell = next((cell for cell in column if cell is not None), None)
        if first_cell is None:
            continue
        date = datetime.date.fromisoformat(first_cell[0])
        key = (date.year, date.month)
        if key not in seen_months and date.day <= 7:
            seen_months.add(key)
            x = grid_left + ci * STEP
            parts.append(
                f'<text x="{x}" y="{TITLEBAR_H + 14}" fill="{MUTED}" '
                f'font-size="10">{date.strftime("%b")}</text>'
            )

    for wi, wname in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = grid_top + wi * STEP + CELL * 0.78
        parts.append(
            f'<text x="{PAD}" y="{y:.1f}" fill="{MUTED}" font-size="9">{wname}</text>'
        )

    for ci, column in enumerate(grid):
        gx = grid_left + ci * STEP
        for ri, cell in enumerate(column):
            if cell is None:
                continue
            date_s, count, level = cell
            gy = grid_top + ri * STEP
            delay = ci * COL_T + ri * ROW_T
            plural = "s" if count != 1 else ""
            parts.append(
                f'<rect class="c" x="{gx}" y="{gy}" width="{CELL}" height="{CELL}" rx="2.5" '
                f'fill="{PALETTE[level]}" style="animation-delay:{delay:.3f}s">'
                f"<title>{html.escape(date_s)}: {count} contribution{plural}</title></rect>"
            )

    leg_y = grid_top + art_h + 2
    leg_x = canvas_w - PAD - (len(PALETTE) * (CELL - 1) + 70)
    parts.append(
        f'<text x="{leg_x}" y="{leg_y + CELL * 0.8:.1f}" fill="{MUTED}" '
        f'font-size="10" text-anchor="end">Less</text>'
    )
    lx = leg_x + 8
    for color in PALETTE:
        parts.append(
            f'<rect x="{lx}" y="{leg_y}" width="{CELL - 1}" height="{CELL - 1}" '
            f'rx="2.2" fill="{color}"/>'
        )
        lx += CELL
    parts.append(
        f'<text x="{lx + 4}" y="{leg_y + CELL * 0.8:.1f}" fill="{MUTED}" '
        f'font-size="10">More</text>'
    )

    sep_y = leg_y + CELL + 3
    parts.append(
        f'<line x1="{PAD}" y1="{sep_y}" x2="{canvas_w - PAD}" y2="{sep_y}" '
        f'stroke="{FRAME}" stroke-opacity="0.25"/>'
    )

    total = int(data.get("total", data.get("total_contributions", 0)))
    current = streak_len(data.get("current_streak", 0))
    longest = streak_len(data.get("longest_streak", 0))
    active = int(data.get("active_days", sum(1 for d in days if d["count"] > 0)))
    avg = data.get("daily_avg", round(total / len(days), 2) if days else 0)
    best = data.get("best_day") or {"date": "-", "count": 0}
    date_range = data.get("range") or {"start": days[0]["date"], "end": days[-1]["date"]}

    footer = (
        f"{total:,} contributions in the last year  ·  {active} active  ·  {avg}/day  ·  "
        f"current {current}d  ·  longest {longest}d  ·  "
        f"best {best['count']} on {best['date']}  ·  "
        f"{date_range['start']} → {date_range['end']}"
    )
    parts.append(
        f'<text x="{PAD}" y="{canvas_h - 7}" font-size="11" fill="{TEXT}">'
        f"{html.escape(footer)}</text>"
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    with open(IN_PATH, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    svg = render(data)
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(svg)
    print(f"wrote {OUT_PATH} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()