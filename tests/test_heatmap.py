"""Focused checks for the editorial contribution heatmap.

The heatmap is rendered from the real GitHub contribution dataset, so these
tests verify calendar geometry, date/count fidelity, colour mapping, the
animation contract and the accessible/static fallbacks.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import render_heatmap  # noqa: E402

pytestmark = pytest.mark.visual

DATA = ROOT / "tests" / "fixtures" / "contributions.json"
FROZEN_HEATMAP_SHA256 = "B16B7F6D0CF033F12DE2D17DCF46E941B9F9BF50FD653990A68D75B17684D532"
SVG_NS = "{http://www.w3.org/2000/svg}"

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}


@pytest.fixture(scope="module")
def dataset() -> dict:
    data, issues = render_heatmap.load_dataset(DATA)
    assert issues == []
    return data


@pytest.fixture(scope="module")
def weeks(dataset: dict) -> list[list[dict | None]]:
    return render_heatmap.build_weeks(dataset["days"])


@pytest.fixture(scope="module")
def animated(dataset: dict) -> str:
    return render_heatmap.build_heatmap_svg(dataset, static=False)


@pytest.fixture(scope="module")
def static(dataset: dict) -> str:
    return render_heatmap.build_heatmap_svg(dataset, static=True)


def cells(svg: str) -> list[tuple[ET.Element, dt.date, int]]:
    """Every calendar square with its date and contribution count."""
    root = ET.fromstring(svg)
    found = []
    for rect in root.iter(f"{SVG_NS}rect"):
        title = rect.find(f"{SVG_NS}title")
        if title is None or not title.text:
            continue
        match = re.fullmatch(
            r"([A-Z][a-z]{2}) (\d{1,2}), (\d{4}): (\d+) contributions?",
            title.text,
        )
        assert match, title.text
        date = dt.datetime.strptime(
            f"{match.group(3)} {match.group(1)} {match.group(2)}", "%Y %b %d"
        ).date()
        found.append((rect, date, int(match.group(4))))
    return found


def ink_bounds(element: ET.Element) -> tuple[float, float, float, float]:
    """Tight glyph bounds for a text element, in SVG coordinates."""
    family = (element.get("font-family") or "").split(",")[0]
    style = element.get("font-style", "normal")
    font = TTFont(ROOT / "fonts" / FONT_FILES[(family, style)])
    cmap = font.getBestCmap()
    glyphs = font.getGlyphSet()
    scale = float(element.get("font-size", "0")) / font["head"].unitsPerEm
    track = float(element.get("letter-spacing", "0"))
    origin = float(element.get("x", "0"))
    baseline = float(element.get("y", "0"))
    anchor = element.get("text-anchor", "start")

    pen_x = 0.0
    boxes = []
    for char in "".join(element.itertext()):
        glyph = glyphs[cmap[ord(char)]]
        pen = BoundsPen(glyphs)
        glyph.draw(pen)
        if pen.bounds:
            x0, y0, x1, y1 = pen.bounds
            boxes.append(
                (
                    origin + pen_x + x0 * scale,
                    baseline - y1 * scale,
                    origin + pen_x + x1 * scale,
                    baseline - y0 * scale,
                )
            )
        pen_x += glyph.width * scale + track
    left = min(box[0] for box in boxes)
    right = max(box[2] for box in boxes)
    if anchor == "end":
        left -= pen_x - track
        right -= pen_x - track
    elif anchor == "middle":
        shift = (pen_x - track) / 2
        left -= shift
        right -= shift
    return (
        left,
        min(box[1] for box in boxes),
        right,
        max(box[3] for box in boxes),
    )


def synthetic(start: dt.date, end: dt.date) -> list[dict]:
    days = []
    cursor = start
    while cursor <= end:
        days.append({"date": cursor.isoformat(), "count": 0, "level": 0})
        cursor += dt.timedelta(days=1)
    return days


def test_dataset_is_real_and_clean(dataset: dict) -> None:
    assert dataset["username"] == "YZO-BIT"
    days = dataset["days"]
    assert len(days) == 370
    assert days[0]["date"] == "2025-12-07"
    assert days[-1]["date"] == "2026-12-11"
    assert sum(day["count"] for day in days) == dataset["total"] == 118
    assert sum(1 for day in days if day["count"] > 0) == dataset["active_days"] == 41


def test_dataset_has_no_duplicates_gaps_or_negatives(dataset: dict) -> None:
    days = dataset["days"]
    dates = [day["date"] for day in days]
    assert len(dates) == len(set(dates)), "duplicate dates"
    parsed = [dt.date.fromisoformat(value) for value in dates]
    assert parsed == sorted(parsed)
    for previous, current in zip(parsed, parsed[1:]):
        assert (current - previous).days == 1, f"gap before {current}"
    assert all(day["count"] >= 0 for day in days)
    assert render_heatmap.validate_days(days) == []


def test_dataset_snapshot_matches_fetch_time(dataset: dict) -> None:
    fetched = dt.datetime.fromisoformat(dataset["fetched_at"])
    assert fetched.date() == dt.date.fromisoformat(dataset["days"][-1]["date"])


def test_missing_and_duplicate_dates_are_reported() -> None:
    good = synthetic(dt.date(2026, 1, 1), dt.date(2026, 1, 10))
    assert render_heatmap.validate_days(good) == []

    duplicated = good + [dict(good[-1])]
    issues = render_heatmap.validate_days(duplicated)
    assert any("duplicate date" in issue for issue in issues)

    gapped = good[:4] + good[5:]
    issues = render_heatmap.validate_days(gapped)
    assert any("missing date" in issue for issue in issues)

    negative = [dict(day) for day in good]
    negative[2]["count"] = -1
    issues = render_heatmap.validate_days(negative)
    assert any("negative count" in issue for issue in issues)

    unsorted = [dict(day) for day in good]
    unsorted[0], unsorted[1] = unsorted[1], unsorted[0]
    issues = render_heatmap.validate_days(unsorted)
    assert any("not sorted" in issue for issue in issues)


def test_calendar_is_sunday_first_and_aligned(weeks: list[list[dict | None]]) -> None:
    assert len(weeks) == 53
    assert all(len(week) == 7 for week in weeks)
    populated = [cell for week in weeks for cell in week if cell is not None]
    assert len(populated) == 370

    for column, week in enumerate(weeks):
        for row, cell in enumerate(week):
            if cell is None:
                continue
            date = dt.date.fromisoformat(cell["date"])
            assert (date.weekday() + 1) % 7 == row, (column, row, cell["date"])
    # First day of the dataset is a Sunday, so column 0 has no empty lead.
    assert weeks[0][0] is not None
    assert dt.date.fromisoformat(weeks[0][0]["date"]).weekday() == 6
    # The final week stops on Friday: Saturday stays empty.
    assert weeks[-1][5] is not None
    assert weeks[-1][6] is None


def test_leap_year_and_partial_weeks() -> None:
    days = synthetic(dt.date(2028, 2, 1), dt.date(2028, 3, 5))
    weeks = render_heatmap.build_weeks(days)
    # 2028-02-01 is a Tuesday: the first column is padded with Sunday/Monday.
    assert weeks[0][0] is None and weeks[0][1] is None
    assert weeks[0][2] is not None
    assert weeks[0][2]["date"] == "2028-02-01"

    leap = [
        cell
        for week in weeks
        for cell in week
        if cell is not None and cell["date"] == "2028-02-29"
    ]
    assert len(leap) == 1, "leap day must be present exactly once"
    position = [
        (column, row)
        for column, week in enumerate(weeks)
        for row, cell in enumerate(week)
        if cell is not None and cell["date"] == "2028-02-29"
    ][0]
    assert position[1] == 2  # Tuesday
    # The trailing partial week is padded, never invented.
    assert weeks[-1][6] is None
    rendered = sum(1 for week in weeks for cell in week if cell is not None)
    assert rendered == len(days)


def test_cell_dates_and_counts_match_the_dataset(
    animated: str, dataset: dict
) -> None:
    found = cells(animated)
    assert len(found) == len(dataset["days"])
    expected = {
        (day["date"], day["count"]) for day in dataset["days"]
    }
    actual = {(date.isoformat(), count) for _rect, date, count in found}
    assert actual == expected
    assert sum(count for _rect, _date, count in found) == 118


def test_cell_colours_follow_the_supplied_levels(
    animated: str, dataset: dict
) -> None:
    found = cells(animated)
    level_of = {day["date"]: day["level"] for day in dataset["days"]}
    for rect, date, _count in found:
        assert rect.get("fill") == render_heatmap.LEVEL_COLORS[level_of[date.isoformat()]]
    counts = {level: 0 for level in render_heatmap.LEVEL_COLORS}
    for _rect, date, _count in found:
        counts[level_of[date.isoformat()]] += 1
    assert counts == {0: 329, 1: 30, 2: 7, 3: 2, 4: 2}


def test_level_mapping_is_documented_and_consistent(dataset: dict) -> None:
    assert render_heatmap.count_to_level(0) == 0
    assert render_heatmap.count_to_level(1) == 1
    assert render_heatmap.count_to_level(3) == 1
    assert render_heatmap.count_to_level(4) == 2
    assert render_heatmap.count_to_level(6) == 2
    assert render_heatmap.count_to_level(7) == 3
    assert render_heatmap.count_to_level(9) == 3
    assert render_heatmap.count_to_level(10) == 4
    for day in dataset["days"]:
        assert day["level"] == render_heatmap.count_to_level(day["count"])


def test_svg_is_well_formed_and_accessible(animated: str) -> None:
    root = ET.fromstring(animated)
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("width") == "880"
    assert root.get("height") == "245"
    assert root.get("viewBox") == "0 0 880 245"
    assert root.get("role") == "img"
    labelled = root.get("aria-labelledby", "").split()
    assert labelled == ["heatmap-title", "heatmap-desc"]
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    assert set(labelled) <= ids
    assert root.find(f"{SVG_NS}title") is not None
    assert root.find(f"{SVG_NS}desc") is not None


def test_no_script_or_external_requests(animated: str) -> None:
    lowered = animated.lower()
    assert "<script" not in lowered
    assert "http://" not in lowered.replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in lowered
    assert "@import" not in lowered
    assert "xlink:href" not in lowered
    assert "onload" not in lowered


def test_month_labels_are_placed_on_their_month(dataset: dict) -> None:
    root = ET.fromstring(render_heatmap.build_heatmap_svg(dataset))
    months = [
        element
        for element in root.iter(f"{SVG_NS}text")
        if element.get("class") == "month"
    ]
    labels = [element.text for element in months]
    assert labels == [
        "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]
    weeks = render_heatmap.build_weeks(dataset["days"])
    for element, (label, column) in zip(months, render_heatmap.month_labels(weeks)):
        assert element.text == label
        assert float(element.get("x")) == pytest.approx(
            render_heatmap.GRID_LEFT + column * render_heatmap.STEP, abs=0.01
        )
    # Labels never overlap each other.
    boxes = [ink_bounds(element) for element in months]
    for previous, current in zip(boxes, boxes[1:]):
        assert previous[2] < current[0]


def test_legend_is_ordered_and_right_aligned(animated: str) -> None:
    root = ET.fromstring(animated)
    swatches = [
        rect
        for rect in root.iter(f"{SVG_NS}rect")
        if rect.find(f"{SVG_NS}title") is None and rect.get("width") == "9"
    ]
    assert [rect.get("fill") for rect in swatches] == [
        render_heatmap.LEVEL_COLORS[level] for level in range(5)
    ]
    xs = [float(rect.get("x")) for rect in swatches]
    assert xs == sorted(xs)
    assert xs[-1] + 9 <= render_heatmap.RIGHT

    labels = {
        element.text: element
        for element in root.iter(f"{SVG_NS}text")
        if element.text in {"Less", "More"}
    }
    assert set(labels) == {"Less", "More"}
    less_box = ink_bounds(labels["Less"])
    more_box = ink_bounds(labels["More"])
    assert less_box[2] <= xs[0]
    assert more_box[0] >= xs[-1] + 9
    assert more_box[2] <= render_heatmap.RIGHT + 1


def test_card_is_one_rounded_rect_with_transparent_corners(animated: str) -> None:
    root = ET.fromstring(animated)
    rects = list(root.iter(f"{SVG_NS}rect"))
    backgrounds = [
        rect
        for rect in rects
        if rect.get("width") == str(render_heatmap.WIDTH)
        and rect.get("height") == str(render_heatmap.HEIGHT)
    ]
    assert len(backgrounds) == 1, "only one card background may be painted"
    assert backgrounds[0].get("rx") == "14"
    assert backgrounds[0].get("fill") == "#f1f1ed"
    # Nothing else paints the paper, so the outer corners stay transparent.
    assert all(rect.get("fill") != "#f1f1ed" for rect in rects if rect is not backgrounds[0])


def test_nothing_is_clipped_or_overlapping(animated: str) -> None:
    root = ET.fromstring(animated)
    for rect in root.iter(f"{SVG_NS}rect"):
        x = float(rect.get("x", 0))
        y = float(rect.get("y", 0))
        width = float(rect.get("width", 0))
        height = float(rect.get("height", 0))
        assert x >= 0 and y >= 0
        assert x + width <= render_heatmap.WIDTH
        assert y + height <= render_heatmap.HEIGHT

    texts = [
        element
        for element in root.iter(f"{SVG_NS}text")
        if not element.get("class") == "month"
    ]
    for element in texts:
        left, top, right, bottom = ink_bounds(element)
        assert left >= 0 and right <= render_heatmap.WIDTH, element.text
        assert top >= 0 and bottom <= render_heatmap.HEIGHT, element.text

    heading = next(
        element for element in texts if "".join(element.itertext()).startswith("Every day")
    )
    activity = next(
        element for element in texts if element.text == "GITHUB ACTIVITY"
    )
    heading_box = ink_bounds(heading)
    activity_box = ink_bounds(activity)
    assert heading_box[2] < activity_box[0], "heading collides with metadata"

    # Grid and legend stay in separate bands.
    grid_bottom = render_heatmap.GRID_TOP + 7 * render_heatmap.STEP
    legend_top = render_heatmap.LEGEND_Y - 9 + 1
    assert grid_bottom < legend_top


def test_animation_is_one_shot_and_bounded(animated: str) -> None:
    assert "@keyframes wash{from{opacity:0}to{opacity:1}}" in animated
    assert f"animation:wash {render_heatmap.REVEAL_DURATION:.2f}s ease-out backwards" in animated
    assert "opacity:1;" in animated
    assert "infinite" not in animated
    delays = sorted({float(v) for v in re.findall(r"animation-delay:([\d.]+)s", animated)})
    assert len(delays) == 53  # one stagger per week column
    assert delays[0] == pytest.approx(render_heatmap.REVEAL_START)
    assert delays[-1] == pytest.approx(
        render_heatmap.REVEAL_START
        + render_heatmap.REVEAL_STEP * (len(delays) - 1)
    )
    total = delays[-1] + render_heatmap.REVEAL_DURATION
    assert 1.5 <= total <= 2.5


def test_reduced_motion_keeps_every_cell_visible(animated: str) -> None:
    assert "@media (prefers-reduced-motion: reduce)" in animated
    assert ".cell{animation:none!important;opacity:1!important}" in animated


def test_static_build_has_no_animation(static: str) -> None:
    assert "@keyframes" not in static
    assert "animation" not in static
    assert "animation-delay" not in static
    root = ET.fromstring(static)
    assert len(cells(static)) == 370


def test_static_environment_output(dataset: dict, tmp_path: Path) -> None:
    out = tmp_path / "heatmap-static.svg"
    env = dict(os.environ, STATIC="1")
    subprocess.run(
        [sys.executable, str(SCRIPTS / "render_heatmap.py"), "--input", str(DATA), "--out", str(out)],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    produced = out.read_text(encoding="utf-8")
    assert produced == render_heatmap.build_heatmap_svg(dataset, static=True)
    assert "animation" not in produced


def test_build_is_deterministic(dataset: dict, animated: str) -> None:
    assert render_heatmap.build_heatmap_svg(dataset) == animated
    assert hashlib.sha256(animated.encode("utf-8")).hexdigest().upper() == (
        FROZEN_HEATMAP_SHA256
    )


def test_dataset_file_is_valid_json() -> None:
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    assert payload["username"] == "YZO-BIT"
    assert isinstance(payload["days"], list)
