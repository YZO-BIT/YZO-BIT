#!/usr/bin/env python3
"""Synchronize the three authorized dynamic statistics locations in README.md."""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path
from typing import Any

try:
    from .contribution_data import validate_snapshot
except ImportError:  # direct script execution
    from contribution_data import validate_snapshot  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_README = ROOT / "README.md"

HEATMAP_PATTERN = re.compile(
    r'(<img\s+src="\./cards/heatmap\.svg"\s+alt=")([^"]*)("\s*/>)'
)
ACTIVITY_PATTERN = re.compile(
    r'(<img\s+src="\./cards/activity\.svg"\s+alt=")([^"]*)("\s*/>)'
)
SUMMARY_PATTERN = re.compile(
    r'(<li><strong>Activity</strong> — )([^<]*)(</li>)'
)


class ReadmeUpdateError(ValueError):
    """Raised when README structure is not the exact approved shape."""


def _replace_exactly_once(
    text: str,
    pattern: re.Pattern[str],
    replacement: str,
    label: str,
) -> str:
    matches = list(pattern.finditer(text))
    if len(matches) != 1:
        raise ReadmeUpdateError(
            f"expected exactly one {label} statistics location, found {len(matches)}"
        )
    match = matches[0]
    return text[: match.start()] + match.expand(replacement) + text[match.end() :]


def _month_name(key: str) -> str:
    return dt.datetime.strptime(key, "%Y-%m").strftime("%B")


def _date_text(value: str) -> str:
    date = dt.date.fromisoformat(value)
    return f"{date.strftime('%B')} {date.day}, {date.year}"


def statistics_from_snapshot(
    snapshot: dict[str, Any],
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Return the exact dynamic values authorized for README synchronization."""
    validated = validate_snapshot(snapshot, now=now)
    monthly = validated["monthly_totals"]
    busiest_month_key = max(sorted(monthly), key=lambda key: monthly[key])
    return {
        "total": validated["total"],
        "period_days": len(validated["days"]),
        "active_days": validated["active_days"],
        "longest_streak": validated["longest_streak"],
        "current_streak": validated["current_streak"],
        "busiest_day": validated["best_day"]["date"],
        "busiest_day_count": validated["best_day"]["count"],
        "busiest_month": busiest_month_key,
        "busiest_month_count": monthly[busiest_month_key],
    }


def update_readme_statistics(
    readme: str,
    snapshot: dict[str, Any],
    *,
    now: dt.datetime | None = None,
) -> str:
    """Return README text with only the authorized statistics locations changed."""
    stats = statistics_from_snapshot(snapshot, now=now)
    heatmap_alt = (
        f"Contribution heatmap: {stats['total']} contributions across "
        f"{stats['period_days']} days, {stats['active_days']} active days, "
        f"longest streak {stats['longest_streak']} days."
    )
    activity_alt = (
        f"Activity over {stats['period_days']} days: {stats['total']} contributions, "
        f"{stats['active_days']} active days, longest streak "
        f"{stats['longest_streak']} days, current streak {stats['current_streak']}, "
        f"busiest day {_date_text(stats['busiest_day'])} with "
        f"{stats['busiest_day_count']} contributions, busiest month "
        f"{_month_name(stats['busiest_month'])} with {stats['busiest_month_count']}."
    )
    summary = (
        f"{stats['total']} contributions across {stats['period_days']} days, "
        f"{stats['active_days']} active days, longest streak "
        f"{stats['longest_streak']} days."
    )

    updated = _replace_exactly_once(
        readme,
        HEATMAP_PATTERN,
        f"\\g<1>{heatmap_alt}\\g<3>",
        "heatmap",
    )
    updated = _replace_exactly_once(
        updated,
        ACTIVITY_PATTERN,
        f"\\g<1>{activity_alt}\\g<3>",
        "activity",
    )
    updated = _replace_exactly_once(
        updated,
        SUMMARY_PATTERN,
        f"\\g<1>{summary}\\g<3>",
        "summary",
    )
    return updated


def write_synchronized_readme(
    readme_path: Path,
    snapshot: dict[str, Any],
    output_path: Path,
    *,
    now: dt.datetime | None = None,
) -> Path:
    """Write a candidate README without modifying the source README."""
    source = Path(readme_path).read_bytes().decode("utf-8")
    updated = update_readme_statistics(source, snapshot, now=now)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".tmp")
    try:
        temporary.write_bytes(updated.encode("utf-8"))
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data" / "contributions.json")
    parser.add_argument("--readme", type=Path, default=DEFAULT_README)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    import json

    snapshot = json.loads(args.input.read_text(encoding="utf-8"))
    try:
        output = write_synchronized_readme(
            args.readme,
            snapshot,
            args.out,
        )
    except (ReadmeUpdateError, ValueError) as exc:
        print(f"README synchronization failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
