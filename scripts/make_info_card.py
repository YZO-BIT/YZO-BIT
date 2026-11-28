#!/usr/bin/env python3
"""
Generate info-card.svg on an 840x880 terminal canvas that lines up 1:1 with
yash-ascii.svg. Neofetch-style key/value card with SMIL row reveal.
"""
import html
import os
from pathlib import Path

TITLE = "yash@gehu-dehradun"
SUBTITLE = "yash@gehu \u2014 neofetch"
STATUS = "zsh \u00b7 0 errors \u00b7 SMIL"

ROWS = [
    ("OS", "Windows 11 / Linux (GEHU Lab)"),
    ("Role", "B.Tech CSE \u00b7 IEEE Event Lead"),
    ("Now", "log-sentinel & MemSim"),
    ("Prev", "SAARTHI'26 & ML ArIEEEna"),
    ("Rank", "TCS CodeVita S13 (Top 9%)"),
    ("Stack", "C/C++, Python, Java, FastAPI, SQL"),
    ("Focus", "Static Analysis, Systems & AI"),
    ("Location", "Dehradun, India"),
]

SWATCHES = [
    "#ff5f56", "#ffbd2e", "#27c93f", "#58a6ff", "#bc8cff", "#39d353", "#79c0ff", "#c9d1d9",
    "#d73a49", "#f0883e", "#3fb950", "#1f6feb", "#a371f7", "#2ea043", "#388bfd", "#8b949e",
]

# Canvas
W, H = 840, 880
PAD = 20
TITLEBAR_H = 30
STATUS_H = 30

# Colors
BG = "#0d1117"
FRAME = "#30363d"
MUTED = "#7d8590"
TITLE_TEXT = "#7d8590"
HEADER_COLOR = "#58a6ff"
KEY_COLOR = "#7ee787"
VAL_COLOR = "#e6edf3"

FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

# Typography / layout
PAD_X = 64
HEADER_SIZE = 24
ROW_SIZE = 21
ROW_H = 52
VAL_X = PAD_X + 200

# Timing
ROW_DUR = 0.45
STAGGER = 0.15

STATIC = os.environ.get("STATIC", "0") == "1"


def build():
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="{FONT}">',
        "  <style>",
        f"    .hdr {{ font-size: {HEADER_SIZE}px; font-weight: 700; fill: {HEADER_COLOR}; }}",
        f"    .key {{ font-size: {ROW_SIZE}px; font-weight: 700; fill: {KEY_COLOR}; }}",
        f"    .val {{ font-size: {ROW_SIZE}px; fill: {VAL_COLOR}; }}",
        "    .chrome { font-size: 12px; fill: " + TITLE_TEXT + "; }",
        "    .status { font-size: 13px; fill: " + TITLE_TEXT + "; }",
        "  </style>",
        f'  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="10" fill="{BG}" '
        f'stroke="{FRAME}" stroke-width="1" />',
        # top titlebar separator + dots + label
        f'  <line x1="0" y1="{TITLEBAR_H}" x2="{W}" y2="{TITLEBAR_H}" stroke="{FRAME}" />',
    ]

    for i, dot in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        parts.append(f'  <circle cx="{PAD + i * 16}" cy="{TITLEBAR_H / 2}" r="5" fill="{dot}" />')

    parts.append(
        f'  <text class="chrome" x="{W / 2}" y="{TITLEBAR_H / 2 + 4}" text-anchor="middle">'
        f'{html.escape(SUBTITLE)}</text>'
    )

    # header + dashed divider
    parts.append(f'  <text class="hdr" x="{PAD_X}" y="96">{html.escape(TITLE)}</text>')
    parts.append(
        f'  <line x1="{PAD_X}" y1="120" x2="{W - PAD_X}" y2="120" '
        f'stroke="{FRAME}" stroke-width="1.5" stroke-dasharray="6 5" />'
    )

    # key/value rows
    start_y = 176
    for idx, (key, val) in enumerate(ROWS):
        y = start_y + idx * ROW_H
        begin = round(idx * STAGGER, 3)
        op = "1" if STATIC else "0"
        parts.append(f'  <g opacity="{op}">')
        if not STATIC:
            parts.append(
                f'    <animate attributeName="opacity" from="0" to="1" '
                f'begin="{begin}s" dur="{ROW_DUR}s" fill="freeze" />'
            )
            parts.append(
                f'    <animateTransform attributeName="transform" type="translate" '
                f'from="-14 0" to="0 0" begin="{begin}s" dur="{ROW_DUR}s" fill="freeze" />'
            )
        parts.append(f'    <text class="key" x="{PAD_X}" y="{y}">{html.escape(key)}</text>')
        parts.append(f'    <text class="val" x="{VAL_X}" y="{y}">{html.escape(val)}</text>')
        parts.append("  </g>")

    # palette swatch grid: two rows of 8 x 52x26 rounded blocks
    sw = 52
    sh = 26
    gap = 12
    grid_w = 8 * sw + 7 * gap
    start_x = (W - grid_w) / 2
    step = sw + gap
    row_ys = [640, 750]
    for r in range(2):
        for c in range(8):
            color = SWATCHES[r * 8 + c]
            x = start_x + c * step
            parts.append(
                f'  <rect x="{x:.1f}" y="{row_ys[r]}" width="{sw}" height="{sh}" '
                f'rx="5" ry="5" fill="{color}" />'
            )

    # bottom status bar
    status_line_y = H - STATUS_H
    parts.append(f'  <line x1="0" y1="{status_line_y}" x2="{W}" y2="{status_line_y}" stroke="{FRAME}" />')
    parts.append(
        f'  <text class="status" x="{PAD}" y="{status_line_y + 20}">{html.escape(STATUS)}</text>'
    )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def make_info_card(output_path: str = "info-card.svg") -> None:
    svg = build()
    Path(output_path).write_text(svg, encoding="utf-8")
    print(f"Saved {output_path} ({W}x{H}) {'[STATIC]' if STATIC else '[ANIMATED]'}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    make_info_card(str(root / "info-card.svg"))