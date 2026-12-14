"""Tests for the dynamic-only contribution asset orchestrator."""

from __future__ import annotations

import datetime as dt
import hashlib
import inspect
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import contribution_data  # noqa: E402
import render_activity  # noqa: E402
import render_dynamic_assets  # noqa: E402

pytestmark = pytest.mark.visual

FIXTURE = ROOT / "tests" / "fixtures" / "contributions.json"
NOW = dt.datetime(2026, 12, 14, 6, 17, tzinfo=dt.timezone.utc)
SVG_NS = "{http://www.w3.org/2000/svg}"
EXPECTED_NAMES = {
    "heatmap.svg",
    "activity.svg",
    "heatmap-mobile.svg",
    "activity-mobile.svg",
}
FROZEN_SHA256 = {
    "heatmap.svg": "B16B7F6D0CF033F12DE2D17DCF46E941B9F9BF50FD653990A68D75B17684D532",
    "activity.svg": "3173B609E22A5FC66E0B777B99ED12EADE7BB317B8D32C439740AF712789A19C",
    "heatmap-mobile.svg": "41A28DC305AE66703558ECB725522E0664F90A5FA7C1671A174E6E463CBC6D6E",
    "activity-mobile.svg": "DC635F569D0BFD7268BDCEAEF7513ADC24DC96D15F1440E14516DFD1B3F711F3",
}


def test_canonical_and_activity_statistics_are_identical(
    aware_contribution_snapshot: dict,
) -> None:
    canonical = contribution_data.compute_aggregates(
        aware_contribution_snapshot["days"]
    )
    displayed = render_activity.compute_stats(
        aware_contribution_snapshot["days"]
    )

    assert displayed["total"] == canonical["total"]
    assert displayed["active_days"] == canonical["active_days"]
    assert displayed["longest_streak"] == canonical["longest_streak"]
    assert displayed["current_streak"] == canonical["current_streak"]
    assert displayed["busiest_day"].isoformat() == canonical["best_day"]["date"]
    assert displayed["busiest_day_count"] == canonical["best_day"]["count"]
    assert displayed["busiest_month"]["key"] == max(
        sorted(canonical["monthly_totals"]),
        key=canonical["monthly_totals"].get,
    )
    assert displayed["busiest_month_total"] == canonical["monthly_totals"][
        displayed["busiest_month"]["key"]
    ]


def test_candidate_renderer_has_no_legacy_timestamp_bypass() -> None:
    parameters = inspect.signature(
        render_dynamic_assets.render_dynamic_assets
    ).parameters

    assert "allow_legacy_naive_timestamp" not in parameters


def test_dynamic_orchestrator_generates_exactly_four_approved_assets(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    output_dir = tmp_path / "output"
    outputs = render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        output_dir,
        now=NOW,
    )

    assert {path.name for path in outputs.values()} == EXPECTED_NAMES
    assert {path.name for path in output_dir.iterdir()} == EXPECTED_NAMES
    assert all(path.is_file() and not path.is_symlink() for path in outputs.values())


def test_candidate_renderer_rejects_a_legacy_naive_timestamp_by_default(
    tmp_path: Path,
) -> None:
    with pytest.raises(
        contribution_data.ContributionDataError,
        match="fetched_at|UTC",
    ):
        render_dynamic_assets.render_dynamic_assets(
            FIXTURE,
            tmp_path,
            now=NOW,
        )


def test_frozen_fixture_reproduces_the_approved_visual_baseline(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    outputs = render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        tmp_path,
        now=NOW,
    )

    for name in EXPECTED_NAMES:
        digest = hashlib.sha256(outputs[name].read_bytes()).hexdigest().upper()
        assert digest == FROZEN_SHA256[name], name


def test_dynamic_orchestrator_is_deterministic(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        first,
        now=NOW,
    )
    render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        second,
        now=NOW,
    )

    for name in EXPECTED_NAMES:
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_static_mode_preserves_geometry_without_animation(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    outputs = render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        tmp_path,
        static=True,
        now=NOW,
    )

    for path in outputs.values():
        svg = path.read_text(encoding="utf-8")
        assert "@keyframes" not in svg
        assert "animation" not in svg
        ET.fromstring(svg)


def test_orchestrator_rejects_invalid_snapshot_before_writing(tmp_path: Path) -> None:
    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"username":"YZO-BIT","days":[]}', encoding="utf-8")

    with pytest.raises(contribution_data.ContributionDataError):
        render_dynamic_assets.render_dynamic_assets(invalid, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_generated_svgs_are_valid_standalone_xml_without_external_references(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    outputs = render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        tmp_path,
        now=NOW,
    )

    for path in outputs.values():
        svg = path.read_text(encoding="utf-8")
        ET.fromstring(svg)
        assert "<script" not in svg.lower()
        assert "https://" not in svg.lower()
        assert "http://" not in svg.lower().replace(
            'xmlns="http://www.w3.org/2000/svg"', ""
        )
        assert "@import" not in svg.lower()


def test_desktop_and_mobile_heatmaps_have_identical_daily_cells(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    outputs = render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        tmp_path,
        now=NOW,
    )

    def titles(path: Path) -> list[str]:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        return [
            rect.find(f"{SVG_NS}title").text
            for rect in root.iter(f"{SVG_NS}rect")
            if rect.find(f"{SVG_NS}title") is not None
            and "contribution" in rect.find(f"{SVG_NS}title").text
        ]

    assert titles(outputs["heatmap.svg"]) == titles(outputs["heatmap-mobile.svg"])
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert len(titles(outputs["heatmap.svg"])) == len(snapshot["days"])


def test_desktop_and_mobile_activity_share_identical_statistics(
    tmp_path: Path,
    aware_contribution_file: Path,
) -> None:
    outputs = render_dynamic_assets.render_dynamic_assets(
        aware_contribution_file,
        tmp_path,
        now=NOW,
    )

    def visible_text(path: Path) -> str:
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        return " ".join(
            "".join(element.itertext()) for element in root.iter(f"{SVG_NS}text")
        )

    desktop = visible_text(outputs["activity.svg"])
    mobile = visible_text(outputs["activity-mobile.svg"])
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    stats = render_activity.compute_stats(snapshot["days"])
    for value in (
        stats["total"],
        stats["active_days"],
        stats["longest_streak"],
        stats["current_streak"],
        stats["busiest_day_count"],
        stats["busiest_month_total"],
    ):
        assert str(value) in desktop
        assert str(value) in mobile
