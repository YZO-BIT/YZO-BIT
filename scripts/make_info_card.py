import html
import os
from pathlib import Path

TITLE = "yash@gehu-dehradun"
ROWS = [
    ("OS", "Windows 11 / Linux (GEHU Lab)"),
    ("Now", "Building log-sentinel & MemSim"),
    ("Prev", "SAARTHI'26 & ML ArIEEEna Lead"),
    ("Rank", "TCS CodeVita S13 \u2014 Top 9% Global"),
    ("Stack", "C/C++, Python, Java, FastAPI, SQL"),
    ("Focus", "Static Analysis, Systems & AI Agents"),
]
SWATCHES = ["#ff5f56", "#ffbd2e", "#27c93f", "#58a6ff", "#bc8cff", "#39d353", "#79c0ff", "#c9d1d9"]


def make_info_card(output_path: str = "info-card.svg") -> None:
    static = os.environ.get("STATIC", "0") == "1"
    width, height = 490, 365
    pad_x = 24
    stagger, dur = 0.16, 0.32

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        "  <style>",
        "    .bg { fill: #0d1117; stroke: #30363d; stroke-width: 1.2; }",
        "    .bar { fill: #161b22; }",
        "    .hdr { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; fill: #8b949e; }",
        "    .title { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 15px; font-weight: 700; fill: #58a6ff; }",
        "    .sep { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13px; fill: #30363d; }",
        "    .key { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13.5px; font-weight: 700; fill: #7ee787; }",
        "    .colon { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13.5px; fill: #8b949e; }",
        "    .val { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 13.5px; fill: #e6edf3; }",
        "  </style>",
        f'  <rect class="bg" x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" />',
        f'  <path class="bar" d="M1 10 Q1 1 10 1 H{width - 10} Q{width - 1} 1 {width - 1} 10 V34 H1 Z" />',
        '  <circle cx="18" cy="17" r="5.5" fill="#ff5f56" />',
        '  <circle cx="36" cy="17" r="5.5" fill="#ffbd2e" />',
        '  <circle cx="54" cy="17" r="5.5" fill="#27c93f" />',
        f'  <text class="hdr" x="{width // 2}" y="21" text-anchor="middle">zsh \u2014 neofetch</text>',
        f'  <text class="title" x="{pad_x}" y="64">{html.escape(TITLE)}</text>',
        f'  <text class="sep" x="{pad_x}" y="82">------------------------------------------</text>',
    ]

    start_y, row_h = 112, 34
    val_x = pad_x + 86

    for idx, (key, val) in enumerate(ROWS):
        y = start_y + idx * row_h
        begin = round(0.12 + idx * stagger, 3)
        op = "1" if static else "0"
        lines.append(f'  <g opacity="{op}">')
        if not static:
            lines.append(f'    <animate attributeName="opacity" from="0" to="1" begin="{begin}s" dur="{dur}s" fill="freeze" />')
            lines.append(f'    <animateTransform attributeName="transform" type="translate" from="-8 0" to="0 0" begin="{begin}s" dur="{dur}s" fill="freeze" />')
        lines.append(f'    <text class="key" x="{pad_x}" y="{y}">{html.escape(key)}</text>')
        lines.append(f'    <text class="colon" x="{val_x - 14}" y="{y}">:</text>')
        lines.append(f'    <text class="val" x="{val_x}" y="{y}">{html.escape(val)}</text>')
        lines.append("  </g>")

    swatch_y = 322
    for i, col in enumerate(SWATCHES):
        sx = pad_x + i * 32
        lines.append(f'  <rect x="{sx}" y="{swatch_y}" width="26" height="16" rx="3" fill="{col}" />')

    lines.append("</svg>")
    Path(output_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {output_path}")


if __name__ == "__main__":
    make_info_card()