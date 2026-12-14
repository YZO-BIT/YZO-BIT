#!/usr/bin/env python3
"""Generate all five responsive mobile editorial SVG components.

The command is deterministic and uses only the approved portrait rows,
validated contribution snapshot, embedded fonts and owner-confirmed copy.
"""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from .render_heatmap import load_dataset
    from .render_hero import load_rows
    from .render_mobile_achievements import build_mobile_achievements_svg
    from .render_mobile_activity import build_mobile_activity_svg
    from .render_mobile_heatmap import build_mobile_heatmap_svg
    from .render_mobile_hero import build_mobile_hero
    from .render_mobile_skills import build_mobile_skills_svg
except ImportError:  # direct script execution
    from render_heatmap import load_dataset  # type: ignore
    from render_hero import load_rows  # type: ignore
    from render_mobile_achievements import build_mobile_achievements_svg  # type: ignore
    from render_mobile_activity import build_mobile_activity_svg  # type: ignore
    from render_mobile_heatmap import build_mobile_heatmap_svg  # type: ignore
    from render_mobile_hero import build_mobile_hero  # type: ignore
    from render_mobile_skills import build_mobile_skills_svg  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "contributions.json"
PORTRAIT = ROOT / "data" / "portrait-ascii.txt"
DEFAULT_OUT_DIR = ROOT / "cards"

OUTPUT_NAMES = {
    "hero": "hero-mobile.svg",
    "heatmap": "heatmap-mobile.svg",
    "activity": "activity-mobile.svg",
    "achievements": "achievements-mobile.svg",
    "skills": "skills-mobile.svg",
}


def build_all(
    static: bool = False,
    input_path: Path = DATA,
    portrait_path: Path = PORTRAIT,
) -> dict[str, str]:
    """Build every mobile component from the approved source data."""
    data, issues = load_dataset(input_path)
    if issues:
        raise ValueError("Contribution data problems: " + "; ".join(issues))
    rows = load_rows(portrait_path)
    return {
        "hero": build_mobile_hero(rows, static=static),
        "heatmap": build_mobile_heatmap_svg(data, static=static),
        "activity": build_mobile_activity_svg(data, static=static),
        "achievements": build_mobile_achievements_svg(static=static),
        "skills": build_mobile_skills_svg(static=static),
    }


def write_all(
    out_dir: Path = DEFAULT_OUT_DIR,
    static: bool = False,
    input_path: Path = DATA,
    portrait_path: Path = PORTRAIT,
) -> dict[str, Path]:
    """Write all mobile components and return their output paths."""
    documents = build_all(
        static=static,
        input_path=input_path,
        portrait_path=portrait_path,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = {}
    for name, document in documents.items():
        path = out_dir / OUTPUT_NAMES[name]
        path.write_text(document, encoding="utf-8")
        outputs[name] = path
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--input", type=Path, default=DATA)
    parser.add_argument("--portrait", type=Path, default=PORTRAIT)
    parser.add_argument(
        "--static", action="store_true", help="omit all reveal animations"
    )
    args = parser.parse_args()
    outputs = write_all(
        args.out_dir,
        static=args.static,
        input_path=args.input,
        portrait_path=args.portrait,
    )
    for name, path in outputs.items():
        size = path.stat().st_size
        print(f"wrote {path} ({size // 1024} KB, {name})")


if __name__ == "__main__":
    main()
