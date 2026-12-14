#!/usr/bin/env python3
"""Prepare the approved cartoon portrait for ASCII conversion.

The source is the owner-approved PNG. The script suppresses the beige paper
background with a border-connected colour flood fill, crops around the head,
neck and upper shoulders, then applies selective local contrast, edge-aware
sharpening and a gentle tone curve. It writes one grayscale PNG consumed by
portrait_to_ascii.py.

Three experimental tone profiles are available with --profile:

    A  balanced natural contrast (default)
    B  stronger facial linework
    C  higher character density and contrast

Usage:
    python scripts/prep_portrait.py [--profile A|B|C] [input.png] [output.png]
"""

from __future__ import annotations

import argparse
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "assets" / "portrait-source.png"
DEFAULT_OUTPUT = ROOT / "assets" / "portrait-prepped.png"

CROP_SIDE = 760
CROP_TOP = 40
OUTPUT_SIZE = 720

# A: keep the drawing's own tone, lift local contrast just enough to keep the
# glasses, brows, smile and hair curls readable after ASCII quantisation.
TONE_PROFILES: dict[str, dict[str, float | int]] = {
    "A": dict(
        clahe=0.25, tiles=6, clip=1.8,
        local=0.35, local_radius=14,
        sharp=1.35, sharp_radius=1.1, edge_percentile=90, edge_mix=0.60,
        low=2.0, high=98.0, s_curve=0.10, gamma=0.97,
    ),
    # B: push edges and midtone separation harder for a drawn, inked look.
    "B": dict(
        clahe=0.35, tiles=8, clip=2.4,
        local=0.55, local_radius=9, local_radius_2=32, local_2=0.25,
        sharp=1.85, sharp_radius=0.9, edge_percentile=86, edge_mix=0.72,
        low=1.0, high=99.0, s_curve=0.16, gamma=0.92,
    ),
    # C: maximum separation, intended for the densest ASCII ramp.
    "C": dict(
        clahe=0.45, tiles=8, clip=3.0,
        local=0.65, local_radius=7, local_radius_2=26, local_2=0.30,
        sharp=2.10, sharp_radius=1.3, edge_percentile=84, edge_mix=0.78,
        low=1.0, high=99.5, s_curve=0.22, gamma=0.87,
    ),
}


def background_mask(rgb: np.ndarray) -> np.ndarray:
    """Find low-saturation paper pixels connected to the image border."""
    data = rgb.astype(np.float32) / 255.0
    high = data.max(axis=2)
    low = data.min(axis=2)
    saturation = (high - low) / np.maximum(high, 1e-6)

    candidate = (saturation < 0.17) & (high > 0.58)
    height, width = candidate.shape
    visited = np.zeros_like(candidate, dtype=bool)
    queue: deque[tuple[int, int]] = deque()

    def seed(y: int, x: int) -> None:
        if candidate[y, x] and not visited[y, x]:
            visited[y, x] = True
            queue.append((y, x))

    for x in range(width):
        seed(0, x)
        seed(height - 1, x)
    for y in range(height):
        seed(y, 0)
        seed(y, width - 1)

    while queue:
        y, x = queue.popleft()
        if y > 0:
            seed(y - 1, x)
        if y + 1 < height:
            seed(y + 1, x)
        if x > 0:
            seed(y, x - 1)
        if x + 1 < width:
            seed(y, x + 1)

    return visited


def face_center_x(rgb: np.ndarray) -> int:
    """Use the warm skin-tone pixels to centre the crop on the face."""
    data = rgb.astype(np.float32) / 255.0
    red, green, blue = data[:, :, 0], data[:, :, 1], data[:, :, 2]
    high = data.max(axis=2)
    low = data.min(axis=2)
    saturation = (high - low) / np.maximum(high, 1e-6)

    warm = (
        (red > green)
        & (green >= blue)
        & (saturation > 0.25)
        & (high > 0.45)
        & (high < 0.98)
    )
    xs = np.where(warm)[1]
    if xs.size < 1000:
        return rgb.shape[1] // 2
    return int(np.median(xs))


def _blur(gray: np.ndarray, radius: float) -> np.ndarray:
    if radius <= 0:
        return gray
    return np.asarray(
        Image.fromarray((gray * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(radius)
        ),
        dtype=np.float32,
    ) / 255.0


def _sobel(gray: np.ndarray) -> np.ndarray:
    gx = np.zeros_like(gray)
    gy = np.zeros_like(gray)
    gx[1:-1, 1:-1] = (
        -gray[:-2, :-2] - 2 * gray[1:-1, :-2] - gray[2:, :-2]
        + gray[:-2, 2:] + 2 * gray[1:-1, 2:] + gray[2:, 2:]
    )
    gy[1:-1, 1:-1] = (
        -gray[:-2, :-2] - 2 * gray[:-2, 1:-1] - gray[:-2, 2:]
        + gray[2:, :-2] + 2 * gray[2:, 1:-1] + gray[2:, 2:]
    )
    return np.hypot(gx, gy) / 8.0


def _clahe(
    gray: np.ndarray, subject: np.ndarray, tiles: int, clip: float
) -> np.ndarray:
    """Contrast-limited adaptive histogram equalisation over subject tiles."""
    height, width = gray.shape
    tile_h, tile_w = height // tiles, width // tiles
    maps = np.zeros((tiles, tiles, 256), dtype=np.float32)

    for ty in range(tiles):
        for tx in range(tiles):
            patch = gray[
                ty * tile_h:(ty + 1) * tile_h, tx * tile_w:(tx + 1) * tile_w
            ]
            mask = subject[
                ty * tile_h:(ty + 1) * tile_h, tx * tile_w:(tx + 1) * tile_w
            ]
            values = (patch[mask] * 255).astype(np.uint8) if mask.any() else None
            hist = np.bincount(
                values.ravel() if values is not None else np.zeros(1, np.uint8),
                minlength=256,
            ).astype(np.float32)
            limit = clip * max(1.0, float(hist[hist > 0].mean()))
            hist = np.minimum(hist, limit)
            cdf = np.cumsum(hist)
            maps[ty, tx] = (cdf - cdf.min()) / max(float(cdf.max() - cdf.min()), 1e-6)

    values = (gray * 255).astype(np.uint8)
    columns = np.arange(width) / tile_w - 0.5
    x0 = np.clip(columns.astype(int), 0, tiles - 2)
    wx = np.clip(columns - x0, 0.0, 1.0)

    result = np.empty_like(gray)
    for y in range(height):
        fy = min(max(y / tile_h - 0.5, 0.0), tiles - 1.001)
        y0 = int(fy)
        wy = fy - y0
        lut = maps[y0] * (1.0 - wy) + maps[y0 + 1] * wy
        row = values[y]
        result[y] = (
            lut[x0, row] * (1.0 - wx) + lut[x0 + 1, row] * wx
        )
    return result


def apply_tone(
    gray: Image.Image, subject: np.ndarray, profile: str = "A"
) -> Image.Image:
    params = TONE_PROFILES[profile]
    data = np.asarray(gray, dtype=np.float32) / 255.0

    if params["clahe"]:
        equalised = _clahe(data, subject, int(params["tiles"]), float(params["clip"]))
        data = data * (1 - params["clahe"]) + equalised * params["clahe"]

    low_frequency = _blur(data, float(params["local_radius"]))
    data = np.clip(data + float(params["local"]) * (data - low_frequency), 0, 1)

    if params.get("local_2"):
        low_frequency_2 = _blur(data, float(params["local_radius_2"]))
        data = np.clip(data + float(params["local_2"]) * (data - low_frequency_2), 0, 1)

    edge = _sobel(data)
    reference = np.percentile(edge[subject], float(params["edge_percentile"])) + 1e-6
    edge = np.clip(edge / reference, 0, 1)
    sharpened = data + float(params["sharp"]) * (
        data - _blur(data, float(params["sharp_radius"]))
    )
    weight = float(params["edge_mix"]) * edge + (1 - float(params["edge_mix"]))
    data = np.clip(data * (1 - weight) + sharpened * weight, 0, 1)

    low, high = np.percentile(data[subject], [params["low"], params["high"]])
    data = np.clip((data - low) / max(high - low, 1e-6), 0, 1)

    curve = float(params["s_curve"])
    if curve:
        data = np.clip(data + curve * (data - 0.5) * (1 - np.abs(2 * data - 1)), 0, 1)

    data = np.power(data, float(params["gamma"]))
    data = np.where(subject, data, 1.0)
    return Image.fromarray((data * 255).astype(np.uint8))


def prepare(
    input_path: Path, output_path: Path, profile: str = "A"
) -> Image.Image:
    if profile not in TONE_PROFILES:
        raise ValueError(f"Unknown tone profile: {profile}")
    source = Image.open(input_path).convert("RGB")
    rgb = np.array(source)
    height, width = rgb.shape[:2]

    mask = background_mask(rgb)
    alpha = np.array(
        Image.fromarray((mask * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(2)
        ),
        dtype=np.float32,
    ) / 255.0
    white = np.full_like(rgb, 255, dtype=np.float32)
    composited = (
        rgb.astype(np.float32) * (1.0 - alpha[..., None])
        + white * alpha[..., None]
    ).clip(0, 255).astype(np.uint8)

    side = min(width, height, CROP_SIDE)
    left = max(0, min(width - side, face_center_x(rgb) - side // 2))
    top = min(CROP_TOP, max(0, height - side))
    crop = composited[top:top + side, left:left + side]
    subject = (~mask)[top:top + side, left:left + side]

    gray = Image.fromarray(crop).convert("L")
    gray = gray.filter(ImageFilter.MedianFilter(3))

    if OUTPUT_SIZE != side:
        gray = gray.resize((OUTPUT_SIZE, OUTPUT_SIZE), Image.LANCZOS)
        subject = np.array(
            Image.fromarray((subject * 255).astype(np.uint8)).resize(
                (OUTPUT_SIZE, OUTPUT_SIZE), Image.LANCZOS
            )
        ) > 96

    gray = apply_tone(gray, subject, profile)
    data = np.asarray(gray).copy()
    data[~subject] = 255
    gray = Image.fromarray(data)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    gray.save(output_path)
    return gray


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=sorted(TONE_PROFILES), default="A")
    parser.add_argument("input", nargs="?", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("output", nargs="?", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Missing portrait source: {args.input}")
    portrait = prepare(args.input, args.output, args.profile)
    print(
        f"wrote {args.output} ({portrait.width}x{portrait.height}, "
        f"profile {args.profile})"
    )


if __name__ == "__main__":
    main()
