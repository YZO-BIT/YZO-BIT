"""Mutable production-data invariants, independent of frozen visual baselines."""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import contribution_data  # noqa: E402
import render_dynamic_assets  # noqa: E402
import update_readme_stats  # noqa: E402

pytestmark = pytest.mark.production

PRODUCTION_SNAPSHOT = ROOT / "data" / "contributions.json"
PRODUCTION_README = ROOT / "README.md"
DYNAMIC_CARDS = (
    "heatmap.svg",
    "activity.svg",
    "heatmap-mobile.svg",
    "activity-mobile.svg",
)


def load_production_snapshot() -> dict:
    return json.loads(PRODUCTION_SNAPSHOT.read_text(encoding="utf-8"))


def normalized_production_snapshot() -> dict:
    raw = load_production_snapshot()
    return contribution_data.validate_known_good_snapshot(
        raw,
        now=dt.datetime.now(dt.timezone.utc),
    )


def production_validation_time(snapshot: dict) -> dt.datetime:
    return dt.datetime.fromisoformat(snapshot["fetched_at"])


def test_production_validation_rejects_a_future_fetch_timestamp() -> None:
    raw = load_production_snapshot()
    future = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    raw["fetched_at"] = future.isoformat(timespec="seconds")

    with pytest.raises(
        contribution_data.ContributionDataError,
        match="future",
    ):
        contribution_data.validate_known_good_snapshot(
            raw,
            now=dt.datetime.now(dt.timezone.utc),
        )


def test_production_snapshot_reconciles_every_aggregate() -> None:
    raw = load_production_snapshot()
    validated = contribution_data.validate_known_good_snapshot(
        raw,
        now=dt.datetime.now(dt.timezone.utc),
    )

    assert validated["username"] == raw["username"]
    assert len(validated["days"]) == len(raw["days"])
    assert validated["total"] == sum(row["count"] for row in validated["days"])
    assert validated["active_days"] == sum(
        row["count"] > 0 for row in validated["days"]
    )
    assert validated["current_streak"] == contribution_data.compute_aggregates(
        validated["days"]
    )["current_streak"]
    assert validated["longest_streak"] == contribution_data.compute_aggregates(
        validated["days"]
    )["longest_streak"]


def test_production_dynamic_cards_match_the_production_snapshot(
    tmp_path: Path,
) -> None:
    validated = normalized_production_snapshot()
    candidate = tmp_path / "contributions.candidate.json"
    candidate.write_text(
        contribution_data.serialize_snapshot(validated),
        encoding="utf-8",
    )
    outputs = render_dynamic_assets.render_dynamic_assets(
        candidate,
        tmp_path / "cards",
        now=production_validation_time(validated),
    )

    for name in DYNAMIC_CARDS:
        assert outputs[name].read_bytes() == (ROOT / "cards" / name).read_bytes(), name


def test_production_readme_statistics_are_synchronized() -> None:
    validated = normalized_production_snapshot()
    source = PRODUCTION_README.read_bytes()
    expected = update_readme_stats.update_readme_statistics(
        source.decode("utf-8"),
        validated,
        now=production_validation_time(validated),
    ).encode("utf-8")

    assert expected == source
