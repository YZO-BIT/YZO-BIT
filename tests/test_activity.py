"""Focused checks for the editorial activity statistics card.

Every figure is recalculated from the validated daily records, so these tests
pin the aggregation, streak semantics, chart geometry and the animation and
static contracts.
"""

from __future__ import annotations

import datetime as dt
import hashlib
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

import render_activity  # noqa: E402

pytestmark = pytest.mark.visual

DATA = ROOT / "tests" / "fixtures" / "contributions.json"
FROZEN_ACTIVITY_SHA256 = "3173B609E22A5FC66E0B777B99ED12EADE7BB317B8D32C439740AF712789A19C"
SVG_NS = "{http://www.w3.org/2000/svg}"

FONT_FILES = {
    ("'Instrument Serif'", "normal"): "instrument-serif-400.woff",
    ("'Instrument Serif'", "italic"): "instrument-serif-400-italic.woff",
    ("Geist", "normal"): "geist-400.woff",
    ("'Geist Mono'", "normal"): "geist-mono-400.woff",
}


@pytest.fixture(scope="module")
def dataset() -> dict:
    data, issues = render_activity.load_days(DATA)
    assert issues == []
    return data


@pytest.fixture(scope="module")
def stats(dataset: dict) -> dict:
    return render_activity.compute_stats(dataset["days"])


@pytest.fixture(scope="module")
def animated(dataset: dict) -> str:
    return render_activity.build_activity_svg(dataset, static=False)


@pytest.fixture(scope="module")
def static(dataset: dict) -> str:
    return render_activity.build_activity_svg(dataset, static=True)


def rows(start: dt.date, end: dt.date, counts: dict[str, int] | None = None) -> list[dict]:
    counts = counts or {}
    days = []
    cursor = start
    while cursor <= end:
        days.append(
            {
                "date": cursor.isoformat(),
                "count": counts.get(cursor.isoformat(), 0),
                "level": 0,
            }
        )
        cursor += dt.timedelta(days=1)
    return days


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


def bars(svg: str) -> list[ET.Element]:
    root = ET.fromstring(svg)
    return [
        rect
        for rect in root.iter(f"{SVG_NS}rect")
        if rect.get("width") == str(render_activity.BAR_W)
    ]


def texts(svg: str) -> list[ET.Element]:
    root = ET.fromstring(svg)
    return list(root.iter(f"{SVG_NS}text"))


# --- aggregation ----------------------------------------------------------


def test_statistics_are_recalculated_from_daily_records(stats: dict) -> None:
    assert stats["total"] == 118
    assert stats["total_days"] == 370
    assert stats["active_days"] == 41
    assert stats["longest_streak"] == 9
    assert stats["current_streak"] == 0
    assert stats["busiest_day"] == dt.date(2026, 4, 2)
    assert stats["busiest_day_count"] == 16
    assert stats["busiest_month"]["key"] == "2026-03"
    assert stats["busiest_month_total"] == 34
    assert stats["first_date"] == dt.date(2025, 12, 7)
    assert stats["last_date"] == dt.date(2026, 12, 11)


def test_metadata_cross_check_matches_calculated_values(
    dataset: dict, stats: dict
) -> None:
    assert dataset["total"] == stats["total"]
    assert dataset["active_days"] == stats["active_days"]
    assert dataset["longest_streak"] == stats["longest_streak"]
    assert dataset["current_streak"] == stats["current_streak"]
    assert dataset["best_day"] == {
        "date": stats["busiest_day"].isoformat(),
        "count": stats["busiest_day_count"],
    }


def test_monthly_totals_reconcile_with_the_total(stats: dict) -> None:
    totals = {bucket["key"]: bucket["total"] for bucket in stats["monthly"]}
    assert totals == {
        "2025-12": 0,
        "2026-01": 5,
        "2026-02": 0,
        "2026-03": 34,
        "2026-04": 28,
        "2026-05": 0,
        "2026-06": 1,
        "2026-07": 0,
        "2026-08": 8,
        "2026-09": 8,
        "2026-10": 7,
        "2026-11": 18,
        "2026-12": 9,
    }
    assert sum(totals.values()) == stats["total"] == 118
    assert len(stats["monthly"]) == 13


def test_partial_first_and_last_months_are_flagged(stats: dict) -> None:
    first, last = stats["monthly"][0], stats["monthly"][-1]
    assert first["key"] == "2025-12"
    assert first["days_covered"] == 25
    assert first["days_in_month"] == 31
    assert first["partial"] is True
    assert last["key"] == "2026-12"
    assert last["days_covered"] == 11
    assert last["days_in_month"] == 31
    assert last["partial"] is True
    assert all(not bucket["partial"] for bucket in stats["monthly"][1:-1])
    # The two partial months are labelled unambiguously.
    assert first["axis_label"] == "DEC 25*"
    assert last["axis_label"] == "DEC 26*"


def test_december_to_january_transition_is_continuous(stats: dict) -> None:
    keys = [bucket["key"] for bucket in stats["monthly"]]
    assert keys[0] == "2025-12"
    assert keys[1] == "2026-01"
    assert keys[-2] == "2026-11"
    assert keys[-1] == "2026-12"
    assert len(keys) == len(set(keys))


def test_leap_year_buckets_use_29_days() -> None:
    days = rows(dt.date(2028, 2, 1), dt.date(2028, 2, 29), {"2028-02-29": 5})
    buckets = render_activity.month_buckets(days)
    assert buckets[0]["key"] == "2028-02"
    assert buckets[0]["days_in_month"] == 29
    assert buckets[0]["days_covered"] == 29
    assert buckets[0]["total"] == 5
    assert buckets[0]["partial"] is False


def test_zero_contribution_month_has_no_bar(animated: str, stats: dict) -> None:
    zero_months = {
        bucket["key"] for bucket in stats["monthly"] if bucket["total"] == 0
    }
    assert zero_months == {"2025-12", "2026-02", "2026-05", "2026-07"}
    titles = [rect.find(f"{SVG_NS}title").text for rect in bars(animated)]
    assert not any(title.startswith(key) for title in titles for key in zero_months)
    assert len(bars(animated)) == len(stats["monthly"]) - len(zero_months)


def test_all_zero_dataset_has_no_bars_and_no_division_by_zero() -> None:
    days = rows(dt.date(2026, 1, 1), dt.date(2026, 1, 31))
    stats = render_activity.compute_stats(days)
    assert stats["total"] == 0
    assert stats["active_days"] == 0
    assert stats["longest_streak"] == 0
    assert stats["current_streak"] == 0
    svg = render_activity.build_activity_svg({"username": "TEST", "days": days})
    assert bars(svg) == []


def test_single_day_dataset() -> None:
    days = [{"date": "2026-01-01", "count": 3, "level": 1}]
    stats = render_activity.compute_stats(days)
    assert stats["total"] == 3
    assert stats["total_days"] == 1
    assert stats["active_days"] == 1
    assert stats["longest_streak"] == 1
    assert stats["current_streak"] == 1
    assert stats["current_streak_excluding_snapshot"] == 1
    assert stats["busiest_day"] == dt.date(2026, 1, 1)
    assert stats["busiest_day_count"] == 3
    svg = render_activity.build_activity_svg({"username": "TEST", "days": days})
    assert len(bars(svg)) == 1


# --- streak semantics -----------------------------------------------------


def test_current_streak_semantics(stats: dict, dataset: dict) -> None:
    # Strict reading: the snapshot day counts, and it has no contributions.
    assert dataset["days"][-1]["date"] == "2026-12-11"
    assert dataset["days"][-1]["count"] == 0
    assert stats["current_streak"] == 0
    # Lenient reading: the snapshot day may still be in progress.
    assert stats["current_streak_excluding_snapshot"] == 9


def test_longest_streak_counts_consecutive_days() -> None:
    days = rows(
        dt.date(2026, 1, 1),
        dt.date(2026, 1, 8),
        {
            "2026-01-02": 1,
            "2026-01-03": 2,
            "2026-01-04": 1,
            "2026-01-07": 4,
        },
    )
    assert render_activity.longest_streak(days) == 3
    # The snapshot day (Jan 8) has no contributions: strictly it ends the
    # streak, while the lenient reading still counts Jan 7.
    assert render_activity.current_streak(days) == 0
    assert render_activity.current_streak(days, include_snapshot_day=False) == 1


def test_missing_and_duplicate_dates_are_rejected() -> None:
    good = rows(
        dt.date(2026, 1, 1), dt.date(2026, 1, 3), {"2026-01-02": 1}
    )
    from render_heatmap import validate_days

    assert validate_days(good) == []
    duplicated = good + [dict(good[-1])]
    assert any("duplicate date" in issue for issue in validate_days(duplicated))
    gapped = good[:1] + good[2:]
    assert any("missing date" in issue for issue in validate_days(gapped))


# --- chart geometry -------------------------------------------------------


def test_bar_scaling_and_baseline_alignment(animated: str, stats: dict) -> None:
    scale = render_activity.MAX_BAR_H / stats["busiest_month_total"]
    for rect in bars(animated):
        title = rect.find(f"{SVG_NS}title").text
        total = int(title.rsplit(": ", 1)[1].split()[0])
        height = float(rect.get("height"))
        assert height == pytest.approx(total * scale, abs=0.01)
        assert float(rect.get("y")) + height == pytest.approx(
            render_activity.BASELINE, abs=0.01
        )
        assert rect.get("rx") == str(render_activity.BAR_R)
    # The busiest month is the tallest bar and is painted in the accent.
    tallest = max(bars(animated), key=lambda rect: float(rect.get("height")))
    assert tallest.get("fill") == "#304ffe"
    assert float(tallest.get("height")) == pytest.approx(render_activity.MAX_BAR_H)


def test_partial_month_bar_is_visually_distinct(animated: str) -> None:
    partial = [
        rect
        for rect in bars(animated)
        if rect.find(f"{SVG_NS}title").text.startswith("Dec 26")
    ]
    assert len(partial) == 1
    assert partial[0].get("fill") == "none"
    assert partial[0].get("stroke") == "#111111"
    assert float(partial[0].get("stroke-width")) > 0


def test_month_labels_are_accurate(animated: str, stats: dict) -> None:
    root = ET.fromstring(animated)
    labels = [
        element
        for element in root.iter(f"{SVG_NS}text")
        if element.get("font-size") == str(render_activity.MONTH_LABEL_SIZE)
        and element.get("text-anchor") == "middle"
    ]
    assert len(labels) == 13
    assert [element.text for element in labels] == [
        bucket["axis_label"] for bucket in stats["monthly"]
    ]
    for element, bucket in zip(labels, stats["monthly"]):
        index = stats["monthly"].index(bucket)
        centre = render_activity.CHART_X + (render_activity.CHART_W / 13) * (index + 0.5)
        assert float(element.get("x")) == pytest.approx(centre, abs=0.01)


def test_busiest_month_carries_its_actual_count(animated: str, stats: dict) -> None:
    root = ET.fromstring(animated)
    counts = [
        element.text
        for element in root.iter(f"{SVG_NS}text")
        if element.get("font-size") == str(render_activity.COUNT_LABEL_SIZE)
        and element.get("text-anchor") == "middle"
    ]
    assert counts == [str(stats["busiest_month_total"])]


# --- document contract ----------------------------------------------------


def test_svg_is_well_formed_and_accessible(animated: str) -> None:
    root = ET.fromstring(animated)
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("width") == "880"
    assert root.get("height") == "340"
    assert root.get("viewBox") == "0 0 880 340"
    assert root.get("role") == "img"
    labelled = root.get("aria-labelledby", "").split()
    assert labelled == ["activity-title", "activity-desc"]
    ids = {element.get("id") for element in root.iter() if element.get("id")}
    assert set(labelled) <= ids
    assert root.find(f"{SVG_NS}title") is not None
    assert root.find(f"{SVG_NS}desc") is not None


def test_single_rounded_background_and_transparent_corners(animated: str) -> None:
    root = ET.fromstring(animated)
    rects = list(root.iter(f"{SVG_NS}rect"))
    backgrounds = [
        rect
        for rect in rects
        if rect.get("width") == str(render_activity.WIDTH)
        and rect.get("height") == str(render_activity.HEIGHT)
    ]
    assert len(backgrounds) == 1
    assert backgrounds[0].get("rx") == "14"
    assert backgrounds[0].get("fill") == "#f1f1ed"
    assert all(rect.get("fill") != "#f1f1ed" for rect in rects if rect is not backgrounds[0])


def test_no_script_or_external_requests(animated: str) -> None:
    lowered = animated.lower()
    assert "<script" not in lowered
    assert "https://" not in lowered
    assert "http://" not in lowered.replace("http://www.w3.org/2000/svg", "")
    assert "@import" not in lowered


def test_confirmed_statistics_are_displayed(animated: str, stats: dict) -> None:
    labels = {element.text for element in texts(animated)}
    for label in (
        "GITHUB CONTRIBUTION ACTIVITY",
        "SNAPSHOT STATISTICS",
        "LONGEST STREAK",
        "CURRENT STREAK",
        "ACTIVE DAYS",
        "BUSIEST DAY",
    ):
        assert label in labels
    assert "contributions" in "".join(
        "".join(element.itertext()) for element in texts(animated)
    )
    assert str(stats["busiest_month_total"]) in labels


def test_text_stays_inside_the_canvas(animated: str) -> None:
    for element in texts(animated):
        left, top, right, bottom = ink_bounds(element)
        assert left >= 0 and right <= render_activity.WIDTH, element.text
        assert top >= 0 and bottom <= render_activity.HEIGHT, element.text


def test_columns_do_not_overlap(animated: str) -> None:
    boxes = []
    for element in texts(animated):
        if element.get("font-size") == str(render_activity.MONTH_LABEL_SIZE):
            continue
        boxes.append((element.text or "", ink_bounds(element)))
    left_boxes = [box for box in boxes if box[1][2] <= render_activity.RIGHT_X]
    right_boxes = [box for box in boxes if box[1][0] >= render_activity.RIGHT_X - 2]
    for _text, box in left_boxes:
        for _other, other in right_boxes:
            assert box[2] <= other[0], f"{_text} overlaps {_other}"


def test_chart_does_not_overlap_the_caption(animated: str) -> None:
    root = ET.fromstring(animated)
    lowest = max(
        (float(rect.get("y")) + float(rect.get("height")) for rect in bars(animated)),
        default=render_activity.BASELINE,
    )
    assert lowest <= render_activity.BASELINE
    labels = [
        element
        for element in root.iter(f"{SVG_NS}text")
        if element.get("font-size") == str(render_activity.MONTH_LABEL_SIZE)
    ]
    assert min(float(element.get("y")) for element in labels) > render_activity.BASELINE


# --- animation ------------------------------------------------------------


def test_animation_is_one_shot_and_bounded(animated: str) -> None:
    assert "@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}" in animated
    assert "transform-origin:bottom center" in animated
    assert "opacity:1;" in animated
    assert "infinite" not in animated
    delays = sorted({float(v) for v in re.findall(r"animation-delay:([\d.]+)s", animated)})
    assert delays[0] >= 0.05
    total = delays[-1] + render_activity.REVEAL_DURATION
    assert 1.5 <= total <= 2.0


def test_reduced_motion_keeps_bars_visible(animated: str) -> None:
    assert "@media (prefers-reduced-motion: reduce)" in animated
    assert ".bar{animation:none!important;transform:none!important;opacity:1!important}" in animated


def test_static_build_has_no_animation(static: str) -> None:
    assert "@keyframes" not in static
    assert "animation" not in static
    assert "animation-delay" not in static
    root = ET.fromstring(static)
    assert len(list(root.iter(f"{SVG_NS}rect"))) >= 9


def test_static_environment_output(dataset: dict, tmp_path: Path) -> None:
    out = tmp_path / "activity-static.svg"
    env = dict(os.environ, STATIC="1")
    subprocess.run(
        [sys.executable, str(SCRIPTS / "render_activity.py"), "--input", str(DATA), "--out", str(out)],
        check=True,
        env=env,
        capture_output=True,
        text=True,
    )
    produced = out.read_text(encoding="utf-8")
    assert produced == render_activity.build_activity_svg(dataset, static=True)
    assert "animation" not in produced


def test_build_is_deterministic(dataset: dict, animated: str) -> None:
    assert render_activity.build_activity_svg(dataset) == animated
    assert hashlib.sha256(animated.encode("utf-8")).hexdigest().upper() == (
        FROZEN_ACTIVITY_SHA256
    )
