import sys
import html
from pathlib import Path
import numpy as np
from PIL import Image

RAMP = " .`:-=+*cs#%@"

def make_ascii_svg(
    input_path: str = "source-prepped.png",
    output_path: str = "avi-ascii.svg",
    cols: int = 100,
    rows: int = 53,
) -> None:
    img = Image.open(input_path).convert("L").resize((cols, rows), Image.Resampling.LANCZOS)
    pixels = np.array(img, dtype=np.float32)

    # Invert brightness: 255 (white) -> 0 (space), 0 (black) -> len(RAMP)-1 (@)
    indices = np.round((255.0 - pixels) / 255.0 * (len(RAMP) - 1)).astype(int)

    char_w = 7.2
    line_h = 13.0
    pad_x = 12.0
    pad_y = 16.0
    width = round(cols * char_w + pad_x * 2, 1)
    height = round(rows * line_h + pad_y * 2, 1)

    row_dur = 0.22
    stagger = 0.045

    defs = []
    body = []

    for r in range(rows):
        line_chars = "".join(RAMP[idx] for idx in indices[r])
        if not line_chars.strip():
            continue

        y = round(pad_y + (r + 1) * line_h - 3.0, 1)
        begin = round(r * stagger, 3)
        clip_id = f"clip-{r}"
        text_w = round(cols * char_w, 1)

        defs.append(
            f'    <clipPath id="{clip_id}">'
            f'<rect x="{pad_x}" y="{round(y - line_h + 3, 1)}" width="0" height="{line_h}">'
            f'<animate attributeName="width" from="0" to="{text_w}" begin="{begin}s" dur="{row_dur}s" fill="freeze" />'
            f'</rect></clipPath>'
        )

        escaped = html.escape(line_chars)
        body.append(
            f'  <text x="{pad_x}" y="{y}" clip-path="url(#{clip_id})" xml:space="preserve">{escaped}</text>'
        )
        body.append(
            f'  <rect x="{pad_x}" y="{round(y - line_h + 4, 1)}" width="6" height="{round(line_h - 2, 1)}" fill="#c9d1d9" opacity="0">'
            f'<set attributeName="opacity" to="0.85" begin="{begin}s" />'
            f'<animate attributeName="x" from="{pad_x}" to="{round(pad_x + text_w, 1)}" begin="{begin}s" dur="{row_dur}s" fill="freeze" />'
            f'<set attributeName="opacity" to="0" begin="{round(begin + row_dur, 3)}s" />'
            f'</rect>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">\n'
        f'  <style>\n'
        f'    text {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; fill: #c9d1d9; }}\n'
        f'  </style>\n'
        f'  <defs>\n' + "\n".join(defs) + "\n  </defs>\n"
        + "\n".join(body)
        + "\n</svg>\n"
    )

    Path(output_path).write_text(svg, encoding="utf-8")
    print(f"Saved {output_path}")

if __name__ == "__main__":
    in_file = sys.argv[1] if len(sys.argv) > 1 else "source-prepped.png"
    out_file = sys.argv[2] if len(sys.argv) > 2 else "avi-ascii.svg"
    make_ascii_svg(in_file, out_file)
