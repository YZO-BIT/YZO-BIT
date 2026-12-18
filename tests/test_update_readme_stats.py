"""Tests for narrowly scoped README contribution-statistics synchronization."""

from __future__ import annotations

import copy
import datetime as dt
import inspect
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import contribution_data  # noqa: E402
import update_readme_stats  # noqa: E402

pytestmark = pytest.mark.production

README = ROOT / "tests" / "fixtures" / "README.md"
FIXTURE = ROOT / "tests" / "fixtures" / "contributions.json"
NOW = dt.datetime(2026, 12, 14, 6, 17, tzinfo=dt.timezone.utc)


def load_snapshot() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def changed_snapshot() -> dict:
    snapshot = load_snapshot()
    days = copy.deepcopy(snapshot["days"])
    changed_march = False
    for row in days:
        if row["date"] == "2026-04-02":
            row["count"] = 17
            row["level"] = 4
        elif not changed_march and row["date"].startswith("2026-03-"):
            row["count"] += 1
            row["level"] = contribution_data.level_for_count(row["count"])
            changed_march = True
    return contribution_data.build_snapshot(
        snapshot["username"],
        days,
        NOW,
    )


def test_candidate_readme_updater_has_no_legacy_timestamp_bypass() -> None:
    parameters = inspect.signature(
        update_readme_stats.update_readme_statistics
    ).parameters

    assert "allow_legacy_naive_timestamp" not in parameters


def test_current_readme_statistics_are_idempotent(
    aware_contribution_snapshot: dict,
) -> None:
    original = README.read_text(encoding="utf-8")
    updated = update_readme_stats.update_readme_statistics(
        original,
        aware_contribution_snapshot,
        now=NOW,
    )

    assert updated == original
    assert update_readme_stats.update_readme_statistics(
        updated,
        aware_contribution_snapshot,
        now=NOW,
    ) == updated


def test_candidate_readme_update_rejects_a_legacy_naive_timestamp_by_default() -> None:
    original = README.read_text(encoding="utf-8")

    with pytest.raises(
        contribution_data.ContributionDataError,
        match="fetched_at|UTC",
    ):
        update_readme_stats.update_readme_statistics(
            original,
            load_snapshot(),
            now=NOW,
        )


def test_changed_snapshot_updates_only_the_three_authorized_locations(
    aware_contribution_snapshot: dict,
) -> None:
    original = README.read_text(encoding="utf-8")
    snapshot = changed_snapshot()
    updated = update_readme_stats.update_readme_statistics(
        original,
        snapshot,
        now=NOW,
    )

    changed_lines = [
        (before, after)
        for before, after in zip(original.splitlines(), updated.splitlines())
        if before != after
    ]
    assert len(changed_lines) == 3
    assert any('src="./cards/heatmap.svg"' in after for _before, after in changed_lines)
    assert any('src="./cards/activity.svg"' in after for _before, after in changed_lines)
    assert any("<strong>Activity</strong>" in after for _before, after in changed_lines)
    stats = update_readme_stats.statistics_from_snapshot(snapshot, now=NOW)
    assert f"{stats['total']} contributions" in updated
    assert f"with {stats['busiest_day_count']} contributions" in updated
    assert (
        f"busiest month March with {stats['busiest_month_count']}" in updated
    )
    base_stats = update_readme_stats.statistics_from_snapshot(
        aware_contribution_snapshot,
        now=NOW,
    )
    assert (
        f"{base_stats['total']} contributions across 370 days" not in updated
    )


def test_synchronization_preserves_all_non_statistic_content() -> None:
    original = README.read_text(encoding="utf-8")
    updated = update_readme_stats.update_readme_statistics(
        original,
        changed_snapshot(),
        now=NOW,
    )

    def without_dynamic_lines(text: str) -> list[str]:
        return [
            line
            for line in text.splitlines()
            if 'src="./cards/heatmap.svg"' not in line
            and 'src="./cards/activity.svg"' not in line
            and "<strong>Activity</strong>" not in line
        ]

    assert without_dynamic_lines(original) == without_dynamic_lines(updated)
    for preserved in (
        'srcset="./cards/heatmap-mobile.svg"',
        'srcset="./cards/activity-mobile.svg"',
        "https://github.com/YZO-BIT/SmartSlot",
        "https://github.com/abhinavv-codes/MemSim/commit/",
        "<summary>Text summary of this profile</summary>",
        "Focused on systems, algorithms and applied machine learning.",
    ):
        assert preserved in updated


def test_unexpected_or_duplicate_readme_structure_fails_closed(
    aware_contribution_snapshot: dict,
) -> None:
    original = README.read_text(encoding="utf-8")

    with pytest.raises(update_readme_stats.ReadmeUpdateError, match="heatmap"):
        update_readme_stats.update_readme_statistics(
            original.replace('src="./cards/heatmap.svg"', 'src="./cards/missing.svg"'),
            aware_contribution_snapshot,
            now=NOW,
        )

    duplicated = original + original
    with pytest.raises(update_readme_stats.ReadmeUpdateError, match="exactly one"):
        update_readme_stats.update_readme_statistics(
            duplicated,
            aware_contribution_snapshot,
            now=NOW,
        )


def test_updater_writes_only_the_candidate_readme(tmp_path: Path) -> None:
    output = tmp_path / "README.md"
    before = README.read_bytes()
    update_readme_stats.write_synchronized_readme(
        README,
        changed_snapshot(),
        output,
        now=NOW,
    )

    assert output.is_file()
    assert output.read_bytes() != before
    assert README.read_bytes() == before
