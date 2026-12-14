"""Validation and aggregate semantics for GitHub contribution snapshots.

The public contribution calendar is a rolling year. GitHub may legitimately
change the number of populated cells at a calendar boundary, so validation
accepts 365 through 371 contiguous dates rather than pinning one exact
length. Dates remain in GitHub's contribution-date semantics; this module does
not convert them to a different timezone.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import re
from collections.abc import Iterable
from typing import Any

MIN_CALENDAR_DAYS = 365
MAX_CALENDAR_DAYS = 371
MAX_SNAPSHOT_AGE_DAYS = 4
MAX_FETCH_AGE_DAYS = 4
MAX_FUTURE_DAYS = 1
DAILY_FIELDS = frozenset({"date", "count", "level"})
SNAPSHOT_FIELDS = frozenset(
    {
        "username",
        "fetched_at",
        "total",
        "current_streak",
        "longest_streak",
        "best_day",
        "active_days",
        "daily_avg",
        "monthly_totals",
        "days",
    }
)
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")


class ContributionDataError(ValueError):
    """Raised when a contribution snapshot is unsafe or internally inconsistent."""


def level_for_count(count: int) -> int:
    """Return the approved contribution colour level for a count."""
    if count <= 0:
        return 0
    if count <= 3:
        return 1
    if count <= 6:
        return 2
    if count <= 9:
        return 3
    return 4


def _issue(message: str) -> ContributionDataError:
    return ContributionDataError(message)


def validate_daily_records(days: Any) -> list[dict]:
    """Validate and return a normalized copy of the daily contribution rows."""
    if not isinstance(days, list):
        raise _issue("days must be a list")
    if not days:
        raise _issue("dataset contains no days")

    normalized: list[dict] = []
    parsed_dates: list[dt.date] = []
    seen: set[str] = set()
    for index, row in enumerate(days):
        if not isinstance(row, dict):
            raise _issue(f"row {index} must be an object")
        unknown_fields = set(row) - DAILY_FIELDS
        if unknown_fields:
            raise _issue(
                f"row {index} contains unknown fields: {sorted(unknown_fields)}"
            )
        raw_date = row.get("date")
        if not isinstance(raw_date, str):
            raise _issue(f"row {index} has no string date")
        try:
            date = dt.date.fromisoformat(raw_date)
        except ValueError as exc:
            raise _issue(f"invalid date: {raw_date}") from exc
        if date.isoformat() != raw_date:
            raise _issue(f"date must use canonical YYYY-MM-DD format: {raw_date}")
        if raw_date in seen:
            raise _issue(f"duplicate date: {raw_date}")
        seen.add(raw_date)

        count = row.get("count")
        if not isinstance(count, int) or isinstance(count, bool):
            raise _issue(f"{raw_date}: count must be an integer")
        if count < 0:
            raise _issue(f"{raw_date}: negative count {count}")

        level = row.get("level")
        if not isinstance(level, int) or isinstance(level, bool):
            raise _issue(f"{raw_date}: level must be an integer")
        if level not in range(5):
            raise _issue(f"{raw_date}: level {level} outside 0-4")
        expected_level = level_for_count(count)
        if level != expected_level:
            raise _issue(
                f"{raw_date}: level {level} does not match count {count} "
                f"(expected level {expected_level})"
            )

        normalized.append({"date": raw_date, "count": count, "level": level})
        parsed_dates.append(date)

    if parsed_dates != sorted(parsed_dates):
        raise _issue("days are not sorted ascending by date")
    for previous, current in zip(parsed_dates, parsed_dates[1:]):
        if (current - previous).days != 1:
            raise _issue(f"missing date gap before {current.isoformat()}")
    return normalized


def _strict_current_streak(days: list[dict]) -> int:
    streak = 0
    for row in reversed(days):
        if row["count"] <= 0:
            break
        streak += 1
    return streak


def _longest_streak(days: list[dict]) -> int:
    longest = 0
    run = 0
    for row in days:
        if row["count"] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return longest


def _busiest_day(days: list[dict]) -> dict[str, Any]:
    best = days[0]
    for row in days[1:]:
        if row["count"] > best["count"]:
            best = row
    return {"date": best["date"], "count": best["count"]}


def compute_aggregates(days: list[dict]) -> dict[str, Any]:
    """Recalculate every aggregate from validated daily contribution rows."""
    normalized = validate_daily_records(days)
    total = sum(row["count"] for row in normalized)
    active_days = sum(1 for row in normalized if row["count"] > 0)
    monthly_totals: dict[str, int] = {}
    for row in normalized:
        date = dt.date.fromisoformat(row["date"])
        month = f"{date.year:04d}-{date.month:02d}"
        monthly_totals[month] = monthly_totals.get(month, 0) + row["count"]
    return {
        "total": total,
        "current_streak": _strict_current_streak(normalized),
        "longest_streak": _longest_streak(normalized),
        "best_day": _busiest_day(normalized),
        "active_days": active_days,
        "daily_avg": round(total / len(normalized), 2),
        "monthly_totals": monthly_totals,
    }


def _utc_timestamp(value: dt.datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise _issue("fetched_at must be timezone-aware UTC")
    return value.astimezone(dt.timezone.utc).isoformat(timespec="seconds")


def build_snapshot(
    username: str,
    days: list[dict],
    fetched_at: dt.datetime,
) -> dict[str, Any]:
    """Build a complete snapshot from raw daily records and UTC fetch time."""
    if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username):
        raise _issue("username is invalid")
    normalized = validate_daily_records(days)
    aggregates = compute_aggregates(normalized)
    return {
        "username": username,
        "fetched_at": _utc_timestamp(fetched_at),
        **aggregates,
        "days": normalized,
    }


def _parse_fetched_at(
    value: Any,
    allow_legacy_naive_timestamp: bool = False,
) -> dt.datetime:
    if not isinstance(value, str):
        raise _issue("fetched_at must be an ISO timestamp")
    try:
        parsed = dt.datetime.fromisoformat(value)
    except ValueError as exc:
        raise _issue("fetched_at is not a valid ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        if not allow_legacy_naive_timestamp:
            raise _issue("fetched_at must be timezone-aware UTC")
        return parsed.replace(tzinfo=dt.timezone.utc)
    if parsed.utcoffset() != dt.timedelta(0):
        raise _issue("fetched_at must use UTC")
    return parsed


def _validate_aggregate_metadata(
    snapshot: dict[str, Any],
    aggregates: dict[str, Any],
) -> None:
    """Require aggregate fields to have their exact non-boolean value types."""
    for key in ("total", "current_streak", "longest_streak", "active_days"):
        value = snapshot.get(key)
        if type(value) is not int:
            raise _issue(f"aggregate {key} must be an integer")
        if value != aggregates[key]:
            raise _issue(f"aggregate {key} does not match the daily records")

    daily_average = snapshot.get("daily_avg")
    if type(daily_average) is not float:
        raise _issue("aggregate daily_avg must be a number")
    if daily_average != aggregates["daily_avg"]:
        raise _issue("aggregate daily_avg does not match the daily records")

    best_day = snapshot.get("best_day")
    expected_best_day = aggregates["best_day"]
    if not isinstance(best_day, dict) or set(best_day) != {"date", "count"}:
        raise _issue("aggregate best_day has an invalid shape")
    if not isinstance(best_day.get("date"), str):
        raise _issue("aggregate best_day date must be a string")
    try:
        parsed_best_day = dt.date.fromisoformat(best_day["date"])
    except ValueError as exc:
        raise _issue("aggregate best_day date is invalid") from exc
    if parsed_best_day.isoformat() != best_day["date"]:
        raise _issue("aggregate best_day date must use canonical YYYY-MM-DD format")
    if type(best_day.get("count")) is not int:
        raise _issue("aggregate best_day count must be an integer")
    if best_day != expected_best_day:
        raise _issue("aggregate best_day does not match the daily records")

    monthly_totals = snapshot.get("monthly_totals")
    expected_monthly_totals = aggregates["monthly_totals"]
    if not isinstance(monthly_totals, dict):
        raise _issue("aggregate monthly_totals must be an object")
    if set(monthly_totals) != set(expected_monthly_totals):
        raise _issue("aggregate monthly_totals does not match the daily records")
    for month, total in monthly_totals.items():
        if type(total) is not int:
            raise _issue(f"aggregate monthly_totals[{month}] must be an integer")
        if total != expected_monthly_totals[month]:
            raise _issue("aggregate monthly_totals does not match the daily records")


def _validate_snapshot(
    snapshot: Any,
    expected_username: str | None = None,
    now: dt.datetime | None = None,
    allow_legacy_naive_timestamp: bool = False,
) -> dict[str, Any]:
    """Validate a complete snapshot and return a normalized defensive copy."""
    if not isinstance(snapshot, dict):
        raise _issue("snapshot must be an object")
    unknown_fields = set(snapshot) - SNAPSHOT_FIELDS
    if unknown_fields:
        raise _issue(f"snapshot contains unknown fields: {sorted(unknown_fields)}")
    missing_fields = SNAPSHOT_FIELDS - set(snapshot)
    if missing_fields:
        raise _issue(f"snapshot is missing fields: {sorted(missing_fields)}")
    username = snapshot.get("username")
    if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username):
        raise _issue("username is invalid")
    if expected_username is not None and username != expected_username:
        raise _issue(f"username {username!r} does not match {expected_username!r}")

    days = validate_daily_records(snapshot.get("days"))
    period_days = len(days)
    if not MIN_CALENDAR_DAYS <= period_days <= MAX_CALENDAR_DAYS:
        raise _issue(
            "calendar period must contain between "
            f"{MIN_CALENDAR_DAYS} and {MAX_CALENDAR_DAYS} days"
        )

    current_time = now or dt.datetime.now(dt.timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise _issue("now must be timezone-aware")
    current_time = current_time.astimezone(dt.timezone.utc)
    last_date = dt.date.fromisoformat(days[-1]["date"])
    age = (current_time.date() - last_date).days
    if age > MAX_SNAPSHOT_AGE_DAYS:
        raise _issue(f"snapshot is stale: last contribution date is {age} days old")
    if age < -MAX_FUTURE_DAYS:
        raise _issue("snapshot contains unexpected future contribution dates")

    fetched_at = _parse_fetched_at(
        snapshot.get("fetched_at"),
        allow_legacy_naive_timestamp=allow_legacy_naive_timestamp,
    )
    if fetched_at > current_time:
        raise _issue("fetched_at is in the future")
    if current_time - fetched_at > dt.timedelta(days=MAX_FETCH_AGE_DAYS):
        raise _issue("fetched_at is stale")
    snapshot_day = dt.datetime.combine(
        last_date,
        dt.time.min,
        tzinfo=dt.timezone.utc,
    )
    if fetched_at < snapshot_day - dt.timedelta(days=1):
        raise _issue("fetched_at predates the contribution snapshot period")
    aggregates = compute_aggregates(days)
    _validate_aggregate_metadata(snapshot, aggregates)
    return {
        "username": username,
        "fetched_at": _utc_timestamp(fetched_at),
        **aggregates,
        "days": days,
    }


def validate_snapshot(
    snapshot: Any,
    expected_username: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Validate one strict, UTC-aware contribution snapshot."""
    return _validate_snapshot(
        snapshot,
        expected_username=expected_username,
        now=now,
    )


def validate_known_good_snapshot(
    snapshot: Any,
    expected_username: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Validate the legacy base at its own snapshot time, not publication time."""
    if not isinstance(snapshot, dict):
        raise _issue("snapshot must be an object")
    current_time = now or dt.datetime.now(dt.timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise _issue("now must be timezone-aware")
    current_time = current_time.astimezone(dt.timezone.utc)

    fetched_at = _parse_fetched_at(
        snapshot.get("fetched_at"),
        allow_legacy_naive_timestamp=True,
    )
    if fetched_at > current_time:
        raise _issue("fetched_at is in the future")

    days = validate_daily_records(snapshot.get("days"))
    last_date = dt.date.fromisoformat(days[-1]["date"])
    snapshot_day = dt.datetime.combine(
        last_date,
        dt.time.min,
        tzinfo=dt.timezone.utc,
    )
    if snapshot_day.date() > current_time.date() + dt.timedelta(
        days=MAX_FUTURE_DAYS
    ):
        raise _issue("snapshot contains unexpected future contribution dates")

    historical_time = max(fetched_at, snapshot_day)
    return _validate_snapshot(
        snapshot,
        expected_username=expected_username,
        now=historical_time,
        allow_legacy_naive_timestamp=True,
    )


def meaningful_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return only fields whose change should affect generated publication."""
    days = validate_daily_records(snapshot.get("days"))
    return {
        "username": snapshot.get("username"),
        "period_start": days[0]["date"],
        "period_end": days[-1]["date"],
        "period_days": len(days),
        "days": [(row["date"], row["count"], row["level"]) for row in days],
    }


def snapshots_meaningfully_equal(
    left: dict[str, Any], right: dict[str, Any]
) -> bool:
    """Compare normalized contribution records and reporting-period identity."""
    return meaningful_snapshot(left) == meaningful_snapshot(right)


def serialize_snapshot(snapshot: dict[str, Any]) -> str:
    """Serialize a snapshot deterministically using the repository's JSON shape."""
    return json.dumps(snapshot, indent=2, ensure_ascii=False)


def copy_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return a defensive copy of a snapshot."""
    return copy.deepcopy(snapshot)
