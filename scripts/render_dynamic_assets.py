#!/usr/bin/env python3
"""Generate only the four contribution-driven editorial SVG assets."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from .contribution_data import validate_snapshot
    from .render_activity import build_activity_svg, compute_stats
    from .render_heatmap import build_heatmap_svg
    from .render_mobile_activity import build_mobile_activity_svg
    from .render_mobile_heatmap import build_mobile_heatmap_svg
except ImportError:  # direct script execution
    from contribution_data import validate_snapshot  # type: ignore
    from render_activity import build_activity_svg, compute_stats  # type: ignore
    from render_heatmap import build_heatmap_svg  # type: ignore
    from render_mobile_activity import build_mobile_activity_svg  # type: ignore
    from render_mobile_heatmap import build_mobile_heatmap_svg  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT = ROOT / "data" / "contributions.json"
DEFAULT_OUTPUT_DIR = ROOT / "cards"
SVG_NS = "{http://www.w3.org/2000/svg}"
OUTPUT_NAMES = (
    "heatmap.svg",
    "activity.svg",
    "heatmap-mobile.svg",
    "activity-mobile.svg",
)


def load_snapshot(
    path: Path,
    *,
    now: dt.datetime | None = None,
) -> dict:
    """Load and validate one complete contribution snapshot."""
    with Path(path).open("r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    return validate_snapshot(snapshot, now=now)


def _heatmap_titles(svg: str) -> list[str]:
    root = ET.fromstring(svg)
    titles = []
    for rect in root.iter(f"{SVG_NS}rect"):
        title = rect.find(f"{SVG_NS}title")
        if title is not None and title.text and "contribution" in title.text:
            titles.append(title.text)
    return titles


def _activity_bar_titles(svg: str) -> list[str]:
    root = ET.fromstring(svg)
    titles = []
    for rect in root.iter(f"{SVG_NS}rect"):
        title = rect.find(f"{SVG_NS}title")
        if title is not None and title.text and "contributions" in title.text:
            titles.append(title.text)
    return titles


def _visible_text(svg: str) -> str:
    root = ET.fromstring(svg)
    return " ".join(
        "".join(element.itertext()) for element in root.iter(f"{SVG_NS}text")
    )


def validate_dynamic_documents(documents: dict[str, str], data: dict) -> None:
    """Validate XML, standalone references and desktop/mobile parity."""
    if set(documents) != set(OUTPUT_NAMES):
        raise ValueError(f"dynamic output set must be exactly {OUTPUT_NAMES}")
    for name, svg in documents.items():
        try:
            ET.fromstring(svg)
        except ET.ParseError as exc:
            raise ValueError(f"{name} is not valid XML") from exc
        lowered = svg.lower()
        if "<script" in lowered or "@import" in lowered:
            raise ValueError(f"{name} contains executable or imported content")
        external = lowered.replace('xmlns="http://www.w3.org/2000/svg"', "")
        if "https://" in external or "http://" in external:
            raise ValueError(f"{name} contains an external reference")
        if "src:url(data:font/woff;base64," not in lowered:
            raise ValueError(f"{name} does not contain its embedded fonts")

    desktop_cells = _heatmap_titles(documents["heatmap.svg"])
    mobile_cells = _heatmap_titles(documents["heatmap-mobile.svg"])
    if desktop_cells != mobile_cells or not desktop_cells:
        raise ValueError("desktop and mobile heatmaps do not contain identical daily cells")
    if _activity_bar_titles(documents["activity.svg"]) != _activity_bar_titles(
        documents["activity-mobile.svg"]
    ):
        raise ValueError("desktop and mobile activity charts do not contain identical bars")

    stats = compute_stats(data["days"])
    required_values = (
        str(stats["total"]),
        str(stats["active_days"]),
        str(stats["longest_streak"]),
        str(stats["current_streak"]),
        str(stats["busiest_day_count"]),
        str(stats["busiest_month_total"]),
    )
    desktop_text = _visible_text(documents["activity.svg"])
    mobile_text = _visible_text(documents["activity-mobile.svg"])
    for value in required_values:
        if value not in desktop_text or value not in mobile_text:
            raise ValueError(f"activity statistics are missing {value}")


def render_dynamic_assets(
    input_path: Path = DEFAULT_INPUT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    static: bool = False,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Path]:
    """Load one snapshot and generate exactly four deterministic SVG files."""
    data = load_snapshot(input_path, now=now)
    documents = {
        "heatmap.svg": build_heatmap_svg(data, static=static),
        "activity.svg": build_activity_svg(data, static=static),
        "heatmap-mobile.svg": build_mobile_heatmap_svg(data, static=static),
        "activity-mobile.svg": build_mobile_activity_svg(data, static=static),
    }
    validate_dynamic_documents(documents, data)

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Path] = {}
    for name, svg in documents.items():
        output = destination / name
        temporary = output.with_name(output.name + ".tmp")
        temporary.write_text(svg, encoding="utf-8", newline="\n")
        temporary.replace(output)
        outputs[name] = output
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--static", action="store_true")
    args = parser.parse_args()

    outputs = render_dynamic_assets(
        args.input,
        args.out_dir,
        static=args.static,
    )
    for name, path in outputs.items():
        print(f"wrote {path} ({path.stat().st_size // 1024} KB, {name})")


if __name__ == "__main__":
    main()
