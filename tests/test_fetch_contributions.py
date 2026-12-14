"""Network-boundary tests for the public contribution calendar fetcher."""

from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import contribution_data  # noqa: E402
import fetch_contributions  # noqa: E402

pytestmark = pytest.mark.production

NOW = dt.datetime(2026, 12, 14, 6, 17, tzinfo=dt.timezone.utc)


def make_days(length: int = 365) -> list[dict]:
    start = NOW.date() - dt.timedelta(days=length - 1)
    return [
        {
            "date": (start + dt.timedelta(days=offset)).isoformat(),
            "count": 0,
            "level": 0,
        }
        for offset in range(length)
    ]


def calendar_html(days: list[dict] | None = None, **overrides: str) -> str:
    days = days or make_days()
    cells = []
    for row in days:
        values = {
            "date": row["date"],
            "count": str(row["count"]),
            "level": str(row["level"]),
            **overrides,
        }
        cells.append(
            "<td class='ContributionCalendar-day' "
            f"data-date='{values['date']}' data-count='{values['count']}' "
            f"data-level='{values['level']}'></td>"
        )
    return "<html><body><table class='ContributionCalendar'>" + "".join(cells) + "</table></body></html>"


def tooltip_calendar_html(days: list[dict] | None = None) -> str:
    days = days or make_days()
    cells = []
    for index, row in enumerate(days):
        count = row["count"]
        cell_id = f"contribution-day-component-{index}"
        label = (
            "No contributions"
            if count == 0
            else f"{count} contribution" + ("" if count == 1 else "s")
        )
        cells.append(
            "<td class='ContributionCalendar-day' "
            f"id='{cell_id}' data-date='{row['date']}' "
            f"data-level='{row['level']}'></td>"
            f"<tool-tip for='{cell_id}'>{label} on January 1st.</tool-tip>"
        )
    return "<html><body><table class='ContributionCalendar'>" + "".join(cells) + "</table></body></html>"


class FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        text: str = "",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}
        self.encoding = "utf-8"
        self.url = "https://github.com/users/YZO-BIT/contributions"

    def iter_content(self, chunk_size: int = 1) -> list[bytes]:
        content = self.text.encode(self.encoding)
        return [
            content[offset : offset + chunk_size]
            for offset in range(0, len(content), chunk_size)
        ]

    def close(self) -> None:
        return None

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


class FakeSession:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[tuple[str, dict]] = []

    def get(self, url: str, **kwargs: object) -> FakeResponse:
        self.calls.append((url, kwargs))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, FakeResponse)
        return outcome


def test_parse_contributions_requires_complete_count_and_level() -> None:
    rows = fetch_contributions.parse_contributions(calendar_html(), "YZO-BIT")
    assert len(rows) == 365
    assert rows[0]["date"] == "2025-12-15"

    missing_count = calendar_html().replace(" data-count='0'", "", 1)
    with pytest.raises(contribution_data.ContributionDataError, match="count"):
        fetch_contributions.parse_contributions(missing_count, "YZO-BIT")

    malformed_count = calendar_html().replace("data-count='0'", "data-count='many'", 1)
    with pytest.raises(contribution_data.ContributionDataError, match="count"):
        fetch_contributions.parse_contributions(malformed_count, "YZO-BIT")

    missing_level = calendar_html().replace(" data-level='0'", "", 1)
    with pytest.raises(contribution_data.ContributionDataError, match="level"):
        fetch_contributions.parse_contributions(missing_level, "YZO-BIT")


def test_non_ascii_numeric_count_is_rejected_as_malformed() -> None:
    malformed = calendar_html().replace("data-count='0'", "data-count='²'", 1)

    with pytest.raises(contribution_data.ContributionDataError, match="count"):
        fetch_contributions.parse_contributions(malformed, "YZO-BIT")


def test_parse_contributions_reads_counts_from_live_tooltips() -> None:
    days = make_days()
    days[0] = {**days[0], "count": 1200, "level": 4}
    days[1] = {**days[1], "count": 7, "level": 4}
    html = tooltip_calendar_html(days)

    rows = fetch_contributions.parse_contributions(html, "YZO-BIT")

    assert len(rows) == 365
    counts = {row["date"]: row["count"] for row in rows}
    assert counts[days[0]["date"]] == 1200
    assert counts[days[1]["date"]] == 7
    assert counts[days[2]["date"]] == 0


def test_parse_contributions_rejects_missing_malformed_and_duplicate_tooltips() -> None:
    html = tooltip_calendar_html()
    missing = html.replace(
        "<tool-tip for='contribution-day-component-0'>No contributions on January 1st.</tool-tip>",
        "",
        1,
    )
    with pytest.raises(contribution_data.ContributionDataError, match="count"):
        fetch_contributions.parse_contributions(missing, "YZO-BIT")

    malformed = html.replace(
        "No contributions on January 1st.",
        "many contributions on January 1st.",
        1,
    )
    with pytest.raises(contribution_data.ContributionDataError, match="tooltip"):
        fetch_contributions.parse_contributions(malformed, "YZO-BIT")

    duplicate = html.replace(
        "</table>",
        "<tool-tip for='contribution-day-component-0'>No contributions on January 1st.</tool-tip></table>",
    )
    with pytest.raises(contribution_data.ContributionDataError, match="duplicate"):
        fetch_contributions.parse_contributions(duplicate, "YZO-BIT")


def test_parse_contributions_rejects_tooltip_count_disagreement() -> None:
    html = tooltip_calendar_html().replace(
        "data-level='0'",
        "data-count='0' data-level='0'",
        1,
    ).replace(
        "No contributions on January 1st.",
        "5 contributions on January 1st.",
        1,
    )

    with pytest.raises(contribution_data.ContributionDataError, match="disagrees"):
        fetch_contributions.parse_contributions(html, "YZO-BIT")


def test_empty_malformed_and_challenge_pages_are_rejected() -> None:
    for html, message in (
        ("<html><body>not a calendar</body></html>", "calendar"),
        ("<html><head><title>Sign in to GitHub</title></head></html>", "challenge|sign in"),
        ("<html><body>Verify you are human</body></html>", "challenge|human"),
    ):
        with pytest.raises(contribution_data.ContributionDataError, match=message):
            fetch_contributions.parse_contributions(html, "YZO-BIT")


def test_partial_duplicate_and_gapped_calendars_are_rejected() -> None:
    with pytest.raises(contribution_data.ContributionDataError, match="calendar"):
        fetch_contributions.fetch_snapshot(
            "YZO-BIT",
            session=FakeSession([FakeResponse(text=calendar_html(make_days(364)))]),
            now=NOW,
            sleep=lambda _seconds: None,
        )

    duplicate = make_days()
    duplicate[20] = {**duplicate[20], "date": duplicate[19]["date"]}
    with pytest.raises(contribution_data.ContributionDataError, match="duplicate"):
        fetch_contributions.fetch_snapshot(
            "YZO-BIT",
            session=FakeSession([FakeResponse(text=calendar_html(duplicate))]),
            now=NOW,
            sleep=lambda _seconds: None,
        )


def test_fetch_rejects_an_oversized_response() -> None:
    session = FakeSession(
        [
            FakeResponse(
                text="x" * (fetch_contributions.MAX_RESPONSE_BYTES + 1),
            )
        ]
    )

    with pytest.raises(fetch_contributions.FetchError, match="size limit"):
        fetch_contributions.fetch_contributions_html(
            "YZO-BIT",
            session=session,
            sleep=lambda _seconds: None,
        )

    assert len(session.calls) == 1
    assert session.calls[0][1]["stream"] is True


def test_non_finite_retry_after_is_ignored() -> None:
    assert fetch_contributions._retry_after_seconds(
        {"Retry-After": "NaN"}
    ) is None


def test_fetch_retries_429_and_honours_bounded_retry_after() -> None:
    session = FakeSession(
        [
            FakeResponse(429, headers={"Retry-After": "120"}),
            FakeResponse(200, text=calendar_html()),
        ]
    )
    sleeps: list[float] = []

    html = fetch_contributions.fetch_contributions_html(
        "YZO-BIT",
        session=session,
        sleep=sleeps.append,
    )

    assert "ContributionCalendar" in html
    assert len(session.calls) == 2
    assert sleeps == [30.0]
    assert session.calls[0][1]["timeout"] == (10, 30)


def test_fetch_retries_transient_5xx_with_exponential_backoff() -> None:
    session = FakeSession(
        [
            FakeResponse(500),
            FakeResponse(503),
            FakeResponse(200, text=calendar_html()),
        ]
    )
    sleeps: list[float] = []

    fetch_contributions.fetch_contributions_html(
        "YZO-BIT",
        session=session,
        sleep=sleeps.append,
    )

    assert len(session.calls) == 3
    assert sleeps == [1.0, 2.0]


def test_fetch_retries_network_failures_and_exhausts_after_three_attempts() -> None:
    session = FakeSession(
        [
            requests.Timeout("timed out"),
            requests.ConnectionError("offline"),
            requests.exceptions.ChunkedEncodingError("truncated response"),
        ]
    )
    sleeps: list[float] = []

    with pytest.raises(fetch_contributions.FetchError, match="3 attempts|three attempts"):
        fetch_contributions.fetch_contributions_html(
            "YZO-BIT",
            session=session,
            sleep=sleeps.append,
        )

    assert len(session.calls) == 3
    assert sleeps == [1.0, 2.0]


def test_permanent_http_errors_are_not_retried() -> None:
    session = FakeSession([FakeResponse(404)])

    with pytest.raises(fetch_contributions.FetchError, match="404"):
        fetch_contributions.fetch_contributions_html(
            "YZO-BIT",
            session=session,
            sleep=lambda _seconds: None,
        )
    assert len(session.calls) == 1


def test_fetch_snapshot_validates_and_records_utc_timestamp() -> None:
    session = FakeSession([FakeResponse(text=calendar_html())])
    snapshot = fetch_contributions.fetch_snapshot(
        "YZO-BIT",
        session=session,
        now=NOW,
        sleep=lambda _seconds: None,
    )

    assert snapshot["username"] == "YZO-BIT"
    assert snapshot["fetched_at"] == "2026-12-14T06:17:00+00:00"
    assert snapshot["total"] == 0
    assert len(snapshot["days"]) == 365


def test_fetch_cli_refuses_to_overwrite_the_tracked_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    production = tmp_path / "contributions.json"
    production.write_text("known-good", encoding="utf-8")
    monkeypatch.setattr(fetch_contributions, "PRODUCTION_OUTPUT", production)
    monkeypatch.setattr(
        sys,
        "argv",
        ["fetch_contributions.py", "--out", str(production)],
    )

    with pytest.raises(SystemExit) as exc:
        fetch_contributions.main()

    assert exc.value.code == 1
    assert production.read_text(encoding="utf-8") == "known-good"


def test_candidate_write_refuses_a_tracked_repository_file(
    tmp_path: Path,
) -> None:
    tracked = ROOT / "README.md"
    before = tracked.read_bytes()
    snapshot = fetch_contributions.fetch_snapshot(
        "YZO-BIT",
        session=FakeSession([FakeResponse(text=calendar_html())]),
        now=NOW,
        sleep=lambda _seconds: None,
    )

    with pytest.raises(fetch_contributions.FetchError, match="tracked|candidate"):
        fetch_contributions.write_candidate_snapshot(
            snapshot,
            tracked,
            now=NOW,
        )

    assert tracked.read_bytes() == before


def test_candidate_output_rejects_unrelated_existing_files(
    tmp_path: Path,
) -> None:
    unrelated = tmp_path / "unrelated.json"
    unrelated.write_text("keep-me", encoding="utf-8")

    with pytest.raises(fetch_contributions.FetchError, match="candidate"):
        fetch_contributions.ensure_candidate_output(unrelated)

    assert unrelated.read_text(encoding="utf-8") == "keep-me"


def test_candidate_output_rejects_a_tracked_case_variant(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repository"
    (repository / "Data").mkdir(parents=True)
    tracked = repository / "Data" / "Contributions.Candidate.json"
    tracked.write_text("keep-me", encoding="utf-8")
    requested = repository / "data" / "contributions.candidate.json"
    if not tracked.exists() or not requested.exists():
        pytest.skip("case-insensitive filesystems are required for this alias")
    subprocess.run(
        ["git", "init"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    subprocess.run(
        ["git", "add", "Data/Contributions.Candidate.json"],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    monkeypatch.setattr(fetch_contributions, "ROOT", repository)
    monkeypatch.setattr(
        fetch_contributions,
        "PRODUCTION_OUTPUT",
        repository / "data" / "contributions.json",
    )

    with pytest.raises(fetch_contributions.FetchError, match="tracked|candidate"):
        fetch_contributions.ensure_candidate_output(requested)

    assert tracked.read_text(encoding="utf-8") == "keep-me"


def test_candidate_output_rejects_a_symlinked_parent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repository"
    linked = repository / "linked"
    linked.mkdir(parents=True)
    monkeypatch.setattr(fetch_contributions, "ROOT", repository)
    monkeypatch.setattr(
        fetch_contributions,
        "PRODUCTION_OUTPUT",
        repository / "data" / "contributions.json",
    )
    original_is_symlink = Path.is_symlink

    def is_symlink(path: Path) -> bool:
        return path.name == "linked" or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", is_symlink)
    requested = linked / "contributions.candidate.json"

    with pytest.raises(fetch_contributions.FetchError, match="symbolic link|symlink"):
        fetch_contributions.ensure_candidate_output(requested)


def test_candidate_output_rejects_git_internals_without_mutation() -> None:
    git_config = ROOT / ".git" / "config"
    before = git_config.read_bytes()

    with pytest.raises(fetch_contributions.FetchError, match="candidate|Git"):
        fetch_contributions.ensure_candidate_output(git_config)

    assert git_config.read_bytes() == before


def test_candidate_write_never_replaces_existing_file_on_validation_failure(
    tmp_path: Path,
) -> None:
    output = tmp_path / "contributions.candidate.json"
    output.write_text("known-good", encoding="utf-8")

    with pytest.raises(contribution_data.ContributionDataError):
        fetch_contributions.write_candidate_snapshot(
            {"username": "bad", "days": []},
            output,
        )

    assert output.read_text(encoding="utf-8") == "known-good"


def test_candidate_write_is_atomic_and_replaces_only_after_success(
    tmp_path: Path,
) -> None:
    output = tmp_path / "contributions.candidate.json"
    output.write_text("known-good", encoding="utf-8")
    snapshot = fetch_contributions.fetch_snapshot(
        "YZO-BIT",
        session=FakeSession([FakeResponse(text=calendar_html())]),
        now=NOW,
        sleep=lambda _seconds: None,
    )

    fetch_contributions.write_candidate_snapshot(snapshot, output, now=NOW)
    assert output.read_text(encoding="utf-8") == contribution_data.serialize_snapshot(snapshot)
    assert not list(tmp_path.glob("*.tmp"))
