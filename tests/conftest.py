"""Shared fixtures for strict, timezone-aware contribution test data."""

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

CONTRIBUTION_FIXTURE = ROOT / "tests" / "fixtures" / "contributions.json"


@pytest.fixture
def aware_contribution_snapshot() -> dict:
    """Return the frozen fixture with an explicit UTC fetch timestamp."""
    raw = json.loads(CONTRIBUTION_FIXTURE.read_text(encoding="utf-8"))
    fetched_at = dt.datetime.fromisoformat(raw["fetched_at"]).replace(
        tzinfo=dt.timezone.utc
    )
    return contribution_data.build_snapshot(
        raw["username"],
        raw["days"],
        fetched_at,
    )


@pytest.fixture
def aware_contribution_file(
    tmp_path: Path,
    aware_contribution_snapshot: dict,
) -> Path:
    """Write an aware candidate snapshot for strict candidate APIs."""
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    path = input_dir / "contributions.candidate.json"
    path.write_text(
        contribution_data.serialize_snapshot(aware_contribution_snapshot),
        encoding="utf-8",
    )
    return path
