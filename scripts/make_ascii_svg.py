#!/usr/bin/env python3
import html
import os
import sys
from pathlib import Path

from PIL import Image, ImageEnhance


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else PROJECT_ROOT / "source-prepped2.png"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else PROJECT_ROOT / "yash-ascii.svg"

COLS = 180
ART_W_TARGET = 800
CELL_W = ART_W_TARGET / COLS
CELL_H = CELL_W * 15 / 8
ROWS = round(COLS * 8 / 15)
RAMP = " .`:-=+*cs#%@"

CANVAS_W = 840
CANVAS_H = 880
PAD = 20
TITLEBAR_H = 30
STATUS_H = 30
ART_H = ROWS * CELL_H

BG = "#0d1117"
BG2 = "#111722"
FRAME = "#30363d"
TITLE_TEXT = "#7d8590"
INK = "#c9d1d9"
CURSOR = "#c9d1d9"

CONTRAST = 1.0
BRIGHTNESS = 1.0
GAMMA = 1.0
WHITE_FLOOR = 0.80

ROW_DUR = 5.8 / ROWS
STAGGER = ROW_DUR
STATIC = os.environ.get("STATIC", "0") == "1"


def sample_rows():
    im = Image.open(SRC).convert("L")
    im = ImageEnhance.Brightness(im).enhance(BRIGHTNESS)
    im = ImageEnhance.Contrast(im).enhance(CONTRAST)
    im = im.resize((COLS, ROWS), Image.LANCZOS)
    px = im.load()

    rows = []
    for y in range(ROWS):
        chars = []
        for x in range(COLS):
            lum = pow(px[x, y] / 255.0, GAMMA)
            if lum >= WHITE_FLOOR:
                chars.append(" ")
                continue
            idx = int((1.0 - lum) * (len(RAMP) - 1) + 0.5)
            chars.append(RAMP[max(0, min(len(RAMP) - 1, idx))])
        rows.append("".join(chars))
    return rows


def build_svg(rows):
    art_top = TITLEBAR_H + PAD * 0.35
    font_size = CELL_H * 0.86
    defs = [
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">',
        f'<stop offset="0" stop-color="{BG2}"/><stop offset="1" stop-color="{BG}"/>',
        "</linearGradient>",
    ]
    body = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_W}" height="{CANVAS_H}" '
        f'viewBox="0 0 {CANVAS_W} {CANVAS_H}" '
        'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">'
    ]
    body.append(f'<rect width="{CANVAS_W}" height="{CANVAS_H}" rx="10" fill="url(#bg)"/>')
    body.append(
        f'<rect x="0.5" y="0.5" width="{CANVAS_W - 1}" height="{CANVAS_H - 1}" rx="10" '
        f'fill="none" stroke="{FRAME}" stroke-width="1"/>'
    )
    body.append(
        f'<line x1="0" y1="{TITLEBAR_H}" x2="{CANVAS_W}" y2="{TITLEBAR_H}" stroke="{FRAME}"/>'
    )
    for i, dot_color in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        body.append(
            f'<circle cx="{PAD + i * 16}" cy="{TITLEBAR_H / 2}" r="5" fill="{dot_color}"/>'
        )
    body.append(
        f'<text x="{CANVAS_W / 2}" y="{TITLEBAR_H / 2 + 4}" fill="{TITLE_TEXT}" '
        f'font-size="12" text-anchor="middle">yash@gehu — portrait.sh</text>'
    )

    for ry, line in enumerate(rows):
        y = art_top + ry * CELL_H + CELL_H * 0.74
        row_y = art_top + ry * CELL_H
        delay = ry * STAGGER
        text = (
            f'<text xml:space="preserve" x="{PAD}" y="{y:.1f}" fill="{INK}" '
            f'font-size="{font_size:.1f}" textLength="{ART_W_TARGET}" '
            f'lengthAdjust="spacing">{html.escape(line)}</text>'
        )

        if STATIC:
            body.append(text)
            continue

        defs.append(
            f'<clipPath id="r{ry}"><rect x="{PAD}" y="{row_y:.1f}" height="{CELL_H}" width="0">'
            f'<animate attributeName="width" from="0" to="{ART_W_TARGET}" '
            f'begin="{delay:.3f}s" dur="{ROW_DUR:.2f}s" fill="freeze" '
            f'repeatCount="1"/></rect></clipPath>'
        )
        body.append(f'<g clip-path="url(#r{ry})">{text}</g>')
        body.append(
            f'<rect x="{PAD}" y="{row_y + 1:.1f}" width="{CELL_W}" height="{CELL_H - 2}" '
            f'fill="{CURSOR}" opacity="0">'
            f'<animate attributeName="x" from="{PAD}" to="{PAD + ART_W_TARGET}" '
            f'begin="{delay:.3f}s" dur="{ROW_DUR:.2f}s" fill="freeze" repeatCount="1"/>'
            f'<set attributeName="opacity" to="0.85" begin="{delay:.3f}s" fill="freeze"/>'
            f'<set attributeName="opacity" to="0" begin="{delay + ROW_DUR:.3f}s" fill="freeze"/>'
            f"</rect>"
        )

    defs.append("</defs>")
    body.insert(1, "".join(defs))
    status_line_y = CANVAS_H - STATUS_H
    body.append(
        f'<line x1="0" y1="{status_line_y}" x2="{CANVAS_W}" y2="{status_line_y}" '
        f'stroke="{FRAME}"/>'
    )
    body.append(
        f'<text x="{PAD}" y="{status_line_y + 19}" fill="{TITLE_TEXT}" font-size="13">'
        f"180x96 · UTF-8 · SMIL</text>"
    )
    body.append("</svg>")
    return "".join(body)


def main():
    svg = build_svg(sample_rows())
    OUT.write_text(svg, encoding="utf-8")
    print(f"wrote {OUT}: {CANVAS_W} x {CANVAS_H}, {len(svg) // 1024} KB")


if __name__ == "__main__":
    main()