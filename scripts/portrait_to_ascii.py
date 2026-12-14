#!/usr/bin/env python3
"""Convert the prepared portrait to deterministic ASCII rows.

The output is plain text: one fixed-width row per line, using a density ramp
from blank paper to dense ink. Rows are sized with an 8:15 character aspect
ratio so 160x85 rows display as a square portrait.

Cells are averaged with a slight bias toward their darkest pixels so thin
features (glasses rims, brows, the smile) survive downsampling, then a fixed
Bayer matrix breaks up flat character bands without random noise.

Usage:
    python scripts/portrait_to_ascii.py [--profile A|B|C] [--cols 160]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "assets" / "portrait-prepped.png"
DEFAULT_OUTPUT = ROOT / "data" / "portrait-ascii.txt"

RAMP = " .`:-=+*cs#%@"
DEFAULT_COLS = 160
SUPERSAMPLE = 10

BAYER = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)

# pool: share of the cell's 18th percentile mixed into its mean, so dark
# linework is not washed out by averaging. floor: luminance above which a cell
# stays blank. dither: strength of the fixed 4x4 ordered dither.
ASCII_PROFILES: dict[str, dict[str, float | str]] = {
    "A": dict(pool=0.15, gamma=1.00, ramp=RAMP, floor=0.982, dither=0.12),
    "B": dict(pool=0.30, gamma=0.98, ramp=" .:-=+*cs#%@", floor=0.985, dither=0.16),
    "C": dict(pool=0.45, gamma=0.95, ramp=RAMP, floor=0.995, dither=0.28),
}


def rows_for(cols: int) -> int:
    """Rows that keep the character grid visually square (8:15 cells)."""
    return round(cols * 8 / 15)


def _bayer_field(rows: int, cols: int) -> np.ndarray:
    matrix = np.asarray(BAYER, dtype=np.float32) / 16.0 - 0.5
    repeats = (rows // 4 + 1, cols // 4 + 1)
    return np.tile(matrix, repeats)[:rows, :cols]


def pooled_values(
    image: Image.Image, cols: int, rows: int, pool: float
) -> np.ndarray:
    """Per-cell luminance: a blend of the cell mean and its dark percentile."""
    big = image.convert("L").resize(
        (cols * SUPERSAMPLE, rows * SUPERSAMPLE), Image.LANCZOS
    )
    data = np.asarray(big, dtype=np.float32) / 255.0
    blocks = (
        data.reshape(rows, SUPERSAMPLE, cols, SUPERSAMPLE)
        .transpose(0, 2, 1, 3)
        .reshape(rows, cols, SUPERSAMPLE * SUPERSAMPLE)
    )
    mean = blocks.mean(axis=-1)
    dark = np.percentile(blocks, 18, axis=-1)
    return np.clip(mean * (1.0 - pool) + dark * pool, 0.0, 1.0)


def image_to_rows(
    image: Image.Image,
    cols: int = DEFAULT_COLS,
    rows: int | None = None,
    profile: str = "A",
) -> list[str]:
    if rows is None:
        rows = rows_for(cols)
    if cols < 1 or rows < 1:
        raise ValueError("cols and rows must be positive")
    params = ASCII_PROFILES[profile]
    ramp = str(params["ramp"])

    values = np.power(
        pooled_values(image, cols, rows, float(params["pool"])),
        float(params["gamma"]),
    )
    indexes = (1.0 - values) * (len(ramp) - 1)
    indexes = indexes + _bayer_field(rows, cols) * float(params["dither"])
    indexes = np.clip((indexes + 0.5).astype(np.int16), 0, len(ramp) - 1)

    chars = np.asarray(list(ramp), dtype="<U1")[indexes]
    chars[values >= float(params["floor"])] = " "
    return ["".join(row) for row in chars]


def render(
    input_path: Path = DEFAULT_INPUT,
    output_path: Path = DEFAULT_OUTPUT,
    cols: int = DEFAULT_COLS,
    rows: int | None = None,
    profile: str = "A",
) -> list[str]:
    if not input_path.is_file():
        raise FileNotFoundError(f"Missing prepared portrait: {input_path}")
    with Image.open(input_path) as portrait:
        lines = image_to_rows(portrait, cols=cols, rows=rows, profile=profile)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--cols", type=int, default=DEFAULT_COLS)
    parser.add_argument("--rows", type=int, default=None)
    parser.add_argument("--profile", choices=sorted(ASCII_PROFILES), default="A")
    args = parser.parse_args()

    lines = render(
        args.input, args.output, cols=args.cols, rows=args.rows, profile=args.profile
    )
    width = len(lines[0]) if lines else 0
    density = sum(ch != " " for line in lines for ch in line) / max(
        width * len(lines), 1
    )
    print(
        f"wrote {args.output} ({width}x{len(lines)}, density {density:.3f}, "
        f"profile {args.profile})"
    )


if __name__ == "__main__":
    main()
