#!/usr/bin/env python3
"""
Generate a neofetch-style profile SVG info card.
Outputs to info-card.svg in the project root.
"""

import html
import os
from pathlib import Path


TITLE = "yash@gehu-dehradun"

ROWS = [
    ("Now", "Building log-sentinel (static-analysis + LLM observability agent) & MemSim"),
    ("Prev", "Organized SAARTHI'26 & ML ArIEEEna hackathons; TCS CodeVita S13 Top 9%"),
    ("Stack", "C / C++, Python, Java, FastAPI, NetworkX, Tree-sitter, Oracle SQL"),
    ("Highlights", "B.Tech CSE @ GEHU \u00b7 Competitive Programmer (CF / LeetCode) \u00b7 Systems & AI"),
]

KEY_COLOR = "#58a6ff"
VALUE_COLOR = "#c9d1d9"
TITLE_BAR_BG = "#161b22"
TITLE_BAR_FG = "#c9d1d9"
CARD_BG = "#0d1117"
BORDER_COLOR = "#30363d"
FONT_STACK = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
FONT_SIZE = 13
LINE_HEIGHT = 22
PADDING = 16
TITLE_BAR_HEIGHT = 28
SEPARATOR_Y = TITLE_BAR_HEIGHT
ROW_START_Y = TITLE_BAR_HEIGHT + 16
ROW_GAP = 6

STATIC = os.environ.get("STATIC") == "1"

# Calculate content width based on longest row
def text_width(text, font_size=FONT_SIZE):
    return len(text) * (font_size * 0.6)

max_key_width = max(text_width(k) for k, _ in ROWS)
max_val_width = max(text_width(v) for _, v in ROWS)
title_width = text_width(TITLE)

content_width = max(max_key_width + max_val_width + 40, title_width + 40)
CARD_WIDTH = int(content_width + PADDING * 2)
CARD_HEIGHT = int(ROW_START_Y + len(ROWS) * (FONT_SIZE + ROW_GAP) + PADDING)


def escape(text):
    return html.escape(text, quote=True)


def make_row(key, value, idx, y):
    key_esc = escape(key)
    val_esc = escape(value)
    delay = idx * 0.12

    if STATIC:
        return f'''    <text x="{PADDING}" y="{y}" fill="{KEY_COLOR}" font-family="{FONT_STACK}" font-size="{FONT_SIZE}" font-weight="600">{key_esc}</text>
    <text x="{PADDING + max_key_width + 24}" y="{y}" fill="{VALUE_COLOR}" font-family="{FONT_STACK}" font-size="{FONT_SIZE}">{val_esc}</text>'''

    return f'''    <g opacity="0">
      <animate attributeName="opacity" from="0" to="1" begin="{delay}s" dur="0.25s" fill="freeze" />
      <animateTransform attributeName="transform" type="translate" from="-10 0" to="0 0" begin="{delay}s" dur="0.3s" fill="freeze" />
      <text x="{PADDING}" y="{y}" fill="{KEY_COLOR}" font-family="{FONT_STACK}" font-size="{FONT_SIZE}" font-weight="600">{key_esc}</text>
      <text x="{PADDING + max_key_width + 24}" y="{y}" fill="{VALUE_COLOR}" font-family="{FONT_STACK}" font-size="{FONT_SIZE}">{val_esc}</text>
    </g>'''


def make_title_bar():
    title_esc = escape(TITLE)
    if STATIC:
        return f'''  <rect x="0" y="0" width="{CARD_WIDTH}" height="{TITLE_BAR_HEIGHT}" fill="{TITLE_BAR_BG}" rx="6" ry="6" />
  <rect x="0" y="{TITLE_BAR_HEIGHT}" width="{CARD_WIDTH}" height="1" fill="{BORDER_COLOR}" />
  <text x="{PADDING}" y="{TITLE_BAR_HEIGHT - 7}" fill="{TITLE_BAR_FG}" font-family="{FONT_STACK}" font-size="{FONT_SIZE}" font-weight="600">{title_esc}</text>'''

    return f'''  <rect x="0" y="0" width="{CARD_WIDTH}" height="{TITLE_BAR_HEIGHT}" fill="{TITLE_BAR_BG}" rx="6" ry="6" />
  <rect x="0" y="{TITLE_BAR_HEIGHT}" width="{CARD_WIDTH}" height="1" fill="{BORDER_COLOR}" />
  <g opacity="0">
    <animate attributeName="opacity" from="0" to="1" begin="0s" dur="0.2s" fill="freeze" />
    <animateTransform attributeName="transform" type="translate" from="-10 0" to="0 0" begin="0s" dur="0.25s" fill="freeze" />
    <text x="{PADDING}" y="{TITLE_BAR_HEIGHT - 7}" fill="{TITLE_BAR_FG}" font-family="{FONT_STACK}" font-size="{FONT_SIZE}" font-weight="600">{title_esc}</text>
  </g>'''


def generate_svg():
    rows_svg = []
    y = ROW_START_Y
    for idx, (key, value) in enumerate(ROWS):
        rows_svg.append(make_row(key, value, idx + 1, y))
        y += FONT_SIZE + ROW_GAP

    rows_joined = "\n".join(rows_svg)

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CARD_WIDTH} {CARD_HEIGHT}" width="{CARD_WIDTH}" height="{CARD_HEIGHT}">
  <style>
    text {{ font-family: {FONT_STACK}; font-size: {FONT_SIZE}px; }}
  </style>
  <rect x="0.5" y="0.5" width="{CARD_WIDTH - 1}" height="{CARD_HEIGHT - 1}" fill="{CARD_BG}" stroke="{BORDER_COLOR}" stroke-width="1" rx="6" ry="6" />
{make_title_bar()}
{rows_joined}
</svg>'''

    return svg


def main():
    out_path = Path(__file__).parent.parent / "info-card.svg"
    svg_content = generate_svg()
    out_path.write_text(svg_content, encoding="utf-8")
    print(f"Generated {out_path} ({CARD_WIDTH}x{CARD_HEIGHT}) {'[STATIC]' if STATIC else '[ANIMATED]'}")


if __name__ == "__main__":
    main()