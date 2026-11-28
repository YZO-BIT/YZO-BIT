import sys
import cv2
import numpy as np
from PIL import Image
from rembg import remove


def prep_photo(input_path: str, output_path: str = "source-prepped.jpg") -> None:
    src = Image.open(input_path).convert("RGBA")
    cutout = remove(src)
    rgba = np.array(cutout)

    alpha = rgba[:, :, 3]
    coords = np.argwhere(alpha > 10)
    if coords.size:
        y0, x0 = coords.min(axis=0)
        y1, x1 = coords.max(axis=0)
        rgba = rgba[y0:y1+1, x0:x1+1]

    rgb = rgba[:, :, :3]
    alpha_f = rgba[:, :, 3:4].astype(np.float32) / 255.0

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    fg_mask = alpha_f[:, :, 0] > 0.1
    if fg_mask.any():
        fg_vals = gray[fg_mask]
        p_low, p_high = np.percentile(fg_vals, [2, 98])
        gray = np.clip((gray - p_low) * 255.0 / max(p_high - p_low, 1), 0, 255).astype(np.uint8)

    lap = cv2.Laplacian(gray, cv2.CV_32F, ksize=3)
    edge_mask = np.abs(lap) > 30
    gray[edge_mask & fg_mask] = np.clip(gray[edge_mask & fg_mask] * 0.85, 0, 255)

    composited = gray.astype(np.float32) * alpha_f[:, :, 0] + 255.0 * (1.0 - alpha_f[:, :, 0])
    result = np.clip(composited, 0, 255).astype(np.uint8)

    cv2.imwrite(output_path, result)
    print(f"Saved {output_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/prep_photo.py <input_image> [output_image]")
        sys.exit(1)
    out = sys.argv[2] if len(sys.argv) > 2 else "source-prepped.png"
    prep_photo(sys.argv[1], out)