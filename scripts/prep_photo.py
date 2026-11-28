#!/usr/bin/env python3
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rembg import remove


PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def resolve_input():
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    for extension in EXTENSIONS:
        candidate = PROJECT_ROOT / f"source-prepped2{extension}"
        if candidate.exists():
            return candidate
    searched = ", ".join(f"source-prepped2{e}" for e in EXTENSIONS)
    raise FileNotFoundError(f"No input found; searched: {searched}")


def resolve_output():
    if len(sys.argv) > 2:
        return Path(sys.argv[2])
    return PROJECT_ROOT / "source-prepped2.png"


def crop_head_and_upper_chest(rgba):
    alpha = rgba[:, :, 3]
    coords = np.argwhere(alpha > 10)
    if coords.size:
        y0, x0 = coords.min(axis=0)
        y1, x1 = coords.max(axis=0)
        pad_y = int((y1 - y0) * 0.04)
        pad_x = int((x1 - x0) * 0.04)
        y0 = max(0, y0 - pad_y)
        x0 = max(0, x0 - pad_x)
        y1 = min(rgba.shape[0], y1 + pad_y + 1)
        x1 = min(rgba.shape[1], x1 + pad_x + 1)
        rgba = rgba[y0:y1, x0:x1]

    h, w = rgba.shape[:2]
    crop_h = max(1, int(h * 0.62))
    crop_w = max(1, int(w * 0.80))
    x0 = (w - crop_w) // 2
    return rgba[:crop_h, x0:x0 + crop_w]


def prep_photo(input_path, output_path):
    src = Image.open(input_path).convert("RGBA")
    rgba = np.array(remove(src))
    rgba = crop_head_and_upper_chest(rgba)

    alpha_f = rgba[:, :, 3:4].astype(np.float32) / 255.0
    gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY)
    fg_mask = alpha_f[:, :, 0] > 0.1

    clahe = cv2.createCLAHE(clipLimit=3.2, tileGridSize=(8, 8))
    gray_eq = clahe.apply(gray)

    if fg_mask.any():
        p_low, p_high = np.percentile(gray_eq[fg_mask], [4, 92])
        if p_high > p_low:
            gray_eq = np.clip(
                (gray_eq - p_low) * 220.0 / (p_high - p_low) + 15, 0, 255
            ).astype(np.uint8)

    gray_eq = np.clip(np.power(gray_eq / 255.0, 1.35) * 255, 0, 255).astype(np.uint8)

    lap = cv2.Laplacian(gray_eq, cv2.CV_32F, ksize=3)
    edge_mask = np.abs(lap) > 25
    darken = np.clip(gray_eq.astype(np.float32) - np.abs(lap) * 0.4, 0, 255).astype(np.uint8)
    gray_eq[edge_mask & fg_mask] = darken[edge_mask & fg_mask]

    composited = gray_eq.astype(np.float32) * alpha_f[:, :, 0] + 255.0 * (1.0 - alpha_f[:, :, 0])
    result = np.clip(composited, 0, 255).astype(np.uint8)

    cv2.imwrite(str(output_path), result)
    print(f"Saved {output_path} ({result.shape[1]}x{result.shape[0]})")


if __name__ == "__main__":
    prep_photo(resolve_input(), resolve_output())