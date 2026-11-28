import sys
import cv2
import numpy as np
from PIL import Image
from rembg import remove

def prep_photo(input_path: str, output_path: str = "source-prepped.jpg") -> None:
    src = Image.open(input_path).convert("RGBA")
    cutout = remove(src)
    rgba = np.array(cutout)

    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3:4].astype(np.float32) / 255.0

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray).astype(np.float32)

    composited = enhanced * alpha[:, :, 0] + 255.0 * (1.0 - alpha[:, :, 0])
    result = np.clip(composited, 0, 255).astype(np.uint8)

    cv2.imwrite(output_path, result)
    print(f"Saved {output_path}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/prep_photo.py <input_image> [output_image]")
        sys.exit(1)
    out = sys.argv[2] if len(sys.argv) > 2 else "source-prepped.png"
    prep_photo(sys.argv[1], out)
