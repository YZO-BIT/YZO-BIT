"""Validation contract for contribution snapshots and aggregate metadata."""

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

pytestmark = pytest.mark.production

NOW = dt.datetime(2026, 12, 14, 6, 17, tzinfo=dt.timezone.utc)


def make_days(
    start: dt.date | None = None,
    length: int = 365,
    counts: dict[dt.date, int] | None = None,
    levels: dict[dt.date, int] | None = None,
) -> list[dict]:
    counts = counts or {}
    levels = levels or {}
    if start is None:
        start = NOW.date() - dt.timedelta(days=length - 1)
    rows = []
    for offset in range(length):
        day = start + dt.timedelta(days=offset)
        count = counts.get(day, 0)
        rows.append(
            {
                "date": day.isoformat(),
                "count": count,
                "level": levels.get(day, contribution_data.level_for_count(count)),
            }
        )
    return rows


def make_snapshot(days: list[dict] | None = None) -> dict:
    return contribution_data.build_snapshot(
        "YZO-BIT",
        days or make_days(),
        NOW,
    )


def test_build_snapshot_recomputes_all_aggregate_metadata() -> None:
    days = make_days(counts={dt.date(2026, 4, 2): 16})
    snapshot = make_snapshot(days)

    assert snapshot["username"] == "YZO-BIT"
    assert snapshot["total"] == 16
    assert snapshot["active_days"] == 1
    assert snapshot["current_streak"] == 0
    assert snapshot["longest_streak"] == 1
    assert snapshot["best_day"] == {"date": "2026-04-02", "count": 16}
    assert snapshot["monthly_totals"]["2026-04"] == 16
    assert snapshot["daily_avg"] == pytest.approx(round(16 / 365, 2))
    assert snapshot["fetched_at"] == "2026-12-14T06:17:00+00:00"


def test_strict_current_streak_includes_the_snapshot_day() -> None:
    days = make_days(
        counts={
            dt.date(2026, 12, 10): 1,
            dt.date(2026, 12, 11): 1,
            dt.date(2026, 12, 12): 1,
            dt.date(2026, 12, 13): 0,
        }
    )
    snapshot = make_snapshot(days)

    assert snapshot["current_streak"] == 0
    assert snapshot["longest_streak"] == 3


def test_all_zero_calendar_is_valid_and_has_zero_streaks() -> None:
    snapshot = make_snapshot()
    validated = contribution_data.validate_snapshot(snapshot, now=NOW)

    assert validated["total"] == 0
    assert validated["active_days"] == 0
    assert validated["current_streak"] == 0
    assert validated["longest_streak"] == 0
    assert validated["best_day"] == {"date": "2025-12-15", "count": 0}


def test_year_boundary_streak_is_continuous() -> None:
    days = make_days(
        start=dt.date(2025, 12, 15),
        counts={
            dt.date(2025, 12, 31): 1,
            dt.date(2026, 1, 1): 1,
            dt.date(2026, 1, 2): 1,
        },
    )
    snapshot = make_snapshot(days)

    assert snapshot["longest_streak"] == 3
    assert snapshot["monthly_totals"]["2025-12"] == 1
    assert snapshot["monthly_totals"]["2026-01"] == 2


@pytest.mark.parametrize(
    ("mutate", "message"),
    (
        (lambda days: days.__setitem__(10, {**days[10], "count": -1}), "negative"),
        (lambda days: days.__setitem__(10, {**days[10], "count": True}), "integer"),
        (lambda days: days.__setitem__(10, {**days[10], "level": 5}), "level"),
        (lambda days: days.__setitem__(10, {**days[10], "level": "1"}), "level"),
        (lambda days: days.__setitem__(10, {**days[10], "count": 4, "level": 1}), "level.*count|count.*level"),
        (lambda days: days.__setitem__(10, {**days[10], "date": "bad"}), "date"),
    ),
)
def test_invalid_daily_records_are_rejected(mutate, message: str) -> None:
    days = make_days()
    mutate(days)

    with pytest.raises(contribution_data.ContributionDataError, match=message):
        contribution_data.build_snapshot("YZO-BIT", days, NOW)


def test_duplicate_and_non_contiguous_dates_are_rejected() -> None:
    days = make_days()
    days[20] = {**days[20], "date": days[19]["date"]}

    with pytest.raises(contribution_data.ContributionDataError, match="duplicate"):
        contribution_data.build_snapshot("YZO-BIT", days, NOW)

    gapped = make_days()
    gapped.pop(20)
    with pytest.raises(contribution_data.ContributionDataError, match="sorted|gap"):
        contribution_data.build_snapshot("YZO-BIT", gapped, NOW)


def test_calendar_length_allows_boundary_variations_but_rejects_partials() -> None:
    for length in (365, 370, 371):
        snapshot = make_snapshot(make_days(length=length))
        contribution_data.validate_snapshot(snapshot, now=NOW)

    with pytest.raises(contribution_data.ContributionDataError, match="365.*371|calendar"):
        contribution_data.validate_snapshot(make_snapshot(make_days(length=364)), now=NOW)


def test_stale_and_future_snapshots_are_rejected() -> None:
    stale = make_snapshot(make_days(start=dt.date(2025, 11, 1), length=365))
    with pytest.raises(contribution_data.ContributionDataError, match="stale"):
        contribution_data.validate_snapshot(stale, now=NOW)

    future = make_snapshot(make_days(start=dt.date(2026, 1, 1), length=365))
    with pytest.raises(contribution_data.ContributionDataError, match="future"):
        contribution_data.validate_snapshot(future, now=NOW)


def test_username_and_aggregate_metadata_are_validated() -> None:
    snapshot = make_snapshot()
    wrong_user = {**snapshot, "username": "someone-else"}
    with pytest.raises(contribution_data.ContributionDataError, match="username"):
        contribution_data.validate_snapshot(wrong_user, expected_username="YZO-BIT", now=NOW)

    stale_total = {**snapshot, "total": snapshot["total"] + 1}
    with pytest.raises(contribution_data.ContributionDataError, match="total"):
        contribution_data.validate_snapshot(stale_total, now=NOW)


def test_fetch_timestamp_must_be_utc_aware() -> None:
    snapshot = make_snapshot()
    naive = {**snapshot, "fetched_at": "2026-12-14T06:17:00"}

    with pytest.raises(contribution_data.ContributionDataError, match="UTC|fetched_at"):
        contribution_data.validate_snapshot(snapshot | naive, now=NOW)


def test_legacy_naive_timestamp_is_accepted_only_for_known_good_migration() -> None:
    snapshot = make_snapshot()
    legacy = {**snapshot, "fetched_at": "2026-12-14T06:17:00"}

    with pytest.raises(contribution_data.ContributionDataError, match="UTC|fetched_at"):
        contribution_data.validate_snapshot(legacy, now=NOW)

    migrated = contribution_data.validate_known_good_snapshot(legacy, now=NOW)
    assert migrated["fetched_at"] == "2026-12-14T06:17:00+00:00"
    parameters = inspect.signature(
        contribution_data.validate_snapshot
    ).parameters
    assert "allow_legacy_naive_timestamp" not in parameters


def test_future_fetch_timestamp_is_rejected() -> None:
    snapshot = make_snapshot()
    future = {**snapshot, "fetched_at": "2026-12-14T06:17:01+00:00"}

    with pytest.raises(contribution_data.ContributionDataError, match="future"):
        contribution_data.validate_snapshot(future, now=NOW)


def test_meaningful_change_detection_ignores_fetch_timestamp_only() -> None:
    first = make_snapshot()
    second = {**copy.deepcopy(first), "fetched_at": "2026-12-14T07:18:00+00:00"}

    assert contribution_data.snapshots_meaningfully_equal(first, second)
    assert contribution_data.meaningful_snapshot(first) == contribution_data.meaningful_snapshot(second)

    changed = copy.deepcopy(second)
    changed["days"][100]["count"] += 1
    changed["days"][100]["level"] = contribution_data.level_for_count(
        changed["days"][100]["count"]
    )
    changed = contribution_data.build_snapshot("YZO-BIT", changed["days"], NOW)
    assert not contribution_data.snapshots_meaningfully_equal(first, changed)


def test_compact_dates_are_rejected_as_non_canonical() -> None:
    days = make_days()
    days[0]["date"] = days[0]["date"].replace("-", "")

    with pytest.raises(contribution_data.ContributionDataError, match="date"):
        contribution_data.build_snapshot("YZO-BIT", days, NOW)


def test_unknown_daily_and_snapshot_fields_are_rejected() -> None:
    days = make_days()
    days[0]["unexpected"] = "value"

    with pytest.raises(contribution_data.ContributionDataError, match="unknown|fields"):
        contribution_data.build_snapshot("YZO-BIT", days, NOW)

    snapshot = make_snapshot()
    snapshot["unexpected"] = "value"

    with pytest.raises(contribution_data.ContributionDataError, match="unknown|fields"):
        contribution_data.validate_snapshot(snapshot, now=NOW)


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("total", False),
        ("active_days", False),
        ("current_streak", False),
        ("longest_streak", False),
        ("daily_avg", False),
    ),
)
def test_boolean_aggregate_metadata_is_rejected(
    field: str,
    value: bool,
) -> None:
    snapshot = make_snapshot()
    snapshot[field] = value

    with pytest.raises(contribution_data.ContributionDataError, match=field):
        contribution_data.validate_snapshot(snapshot, now=NOW)


def test_old_fetch_timestamp_is_rejected_even_with_current_daily_records() -> None:
    snapshot = make_snapshot()
    snapshot["fetched_at"] = (
        NOW - dt.timedelta(days=6)
    ).isoformat(timespec="seconds")

    with pytest.raises(contribution_data.ContributionDataError, match="fetched_at.*stale|stale.*fetched_at"):
        contribution_data.validate_snapshot(snapshot, now=NOW)


def test_known_good_base_is_validated_at_its_historical_snapshot_time() -> None:
    fetched_at = NOW - dt.timedelta(days=6)
    days = make_days(
        start=NOW.date() - dt.timedelta(days=370),
        length=365,
    )
    snapshot = contribution_data.build_snapshot("YZO-BIT", days, fetched_at)

    with pytest.raises(contribution_data.ContributionDataError, match="stale"):
        contribution_data.validate_snapshot(snapshot, now=NOW)

    validated = contribution_data.validate_known_good_snapshot(snapshot, now=NOW)
    assert validated["username"] == "YZO-BIT"
    assert validated["days"] == days


def test_known_good_base_rejects_a_future_fetch_timestamp() -> None:
    snapshot = make_snapshot()
    snapshot["fetched_at"] = (
        NOW + dt.timedelta(seconds=1)
    ).isoformat(timespec="seconds")

    with pytest.raises(contribution_data.ContributionDataError, match="future"):
        contribution_data.validate_known_good_snapshot(snapshot, now=NOW)


def test_snapshot_serialization_is_deterministic_and_round_trips() -> None:
    snapshot = make_snapshot()
    encoded = contribution_data.serialize_snapshot(snapshot)

    assert json.loads(encoded) == snapshot
    assert "\r" not in encoded
    assert contribution_data.serialize_snapshot(json.loads(encoded)) == encoded
