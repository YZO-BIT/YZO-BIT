#!/usr/bin/env python3
"""Fetch and validate the public GitHub contribution calendar.

The production refresh writes candidates only. A candidate is accepted after
three bounded attempts, strict parsing, calendar-period validation, aggregate
reconciliation and recency checks. The default output path is deliberately a
candidate file rather than the tracked production snapshot.
"""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import math
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

try:
    from .contribution_data import (
        ContributionDataError,
        build_snapshot,
        serialize_snapshot,
        validate_snapshot,
    )
except ImportError:  # direct script execution
    from contribution_data import (  # type: ignore
        ContributionDataError,
        build_snapshot,
        serialize_snapshot,
        validate_snapshot,
    )

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_USERNAME = "YZO-BIT"
DEFAULT_OUTPUT = ROOT / "data" / "contributions.candidate.json"
PRODUCTION_OUTPUT = ROOT / "data" / "contributions.json"
URL_TEMPLATE = "https://github.com/users/{username}/contributions"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
MAX_ATTEMPTS = 3
CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 30
MAX_BACKOFF_SECONDS = 30
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
CANDIDATE_FILENAME = "contributions.candidate.json"
TOOLTIP_COUNT_PATTERN = re.compile(
    r"^(?:No contributions|([0-9]+(?:,[0-9]{3})*) contributions?) on .+\.$"
)


class FetchError(RuntimeError):
    """Raised when a contribution calendar cannot be fetched safely."""


def get_username(argument: str | None = None) -> str:
    """Resolve the username from an argument, environment or safe default."""
    return argument or os.environ.get("GITHUB_USER", DEFAULT_USERNAME)


def _retry_after_seconds(headers: Any, now: dt.datetime | None = None) -> float | None:
    value = headers.get("Retry-After") if hasattr(headers, "get") else None
    if value is None:
        return None
    try:
        delay = float(value)
    except (TypeError, ValueError):
        try:
            retry_at = email.utils.parsedate_to_datetime(str(value))
        except (TypeError, ValueError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=dt.timezone.utc)
        current = now or dt.datetime.now(dt.timezone.utc)
        delay = (retry_at - current).total_seconds()
    if not math.isfinite(delay):
        return None
    return min(max(delay, 0.0), MAX_BACKOFF_SECONDS)


def _is_transient_status(status_code: int) -> bool:
    return status_code == 429 or 500 <= status_code <= 599


def _read_bounded_response(response: Any) -> str:
    """Read at most the approved response size and decode it safely."""
    raw_length = response.headers.get("Content-Length")
    if raw_length is not None:
        try:
            if int(raw_length) > MAX_RESPONSE_BYTES:
                raise FetchError("GitHub contribution response exceeded the size limit")
        except ValueError:
            pass

    content = bytearray()
    for chunk in response.iter_content(chunk_size=64 * 1024):
        if not chunk:
            continue
        content.extend(chunk)
        if len(content) > MAX_RESPONSE_BYTES:
            raise FetchError("GitHub contribution response exceeded the size limit")

    encoding = getattr(response, "encoding", None) or "utf-8"
    try:
        return bytes(content).decode(encoding)
    except (LookupError, UnicodeDecodeError) as exc:
        raise FetchError("GitHub contribution response was not valid UTF-8 text") from exc


def fetch_contributions_html(
    username: str = DEFAULT_USERNAME,
    *,
    session: requests.Session | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: dt.datetime | None = None,
) -> str:
    """Fetch the public calendar with bounded retries and bounded timeouts."""
    client = session or requests.Session()
    url = URL_TEMPLATE.format(username=username)
    last_error: Exception | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        response = None
        try:
            response = client.get(
                url,
                headers={"User-Agent": USER_AGENT},
                timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
                stream=True,
            )
            status_code = int(response.status_code)
            if _is_transient_status(status_code):
                last_error = FetchError(f"GitHub returned transient HTTP {status_code}")
                if attempt == MAX_ATTEMPTS:
                    break
                retry_delay = _retry_after_seconds(response.headers, now)
                if retry_delay is None:
                    retry_delay = float(2 ** (attempt - 1))
                response.close()
                sleep(min(retry_delay, MAX_BACKOFF_SECONDS))
                continue
            if status_code >= 400:
                raise FetchError(f"GitHub contribution request failed with HTTP {status_code}")
            return _read_bounded_response(response)
        except requests.RequestException as exc:
            last_error = exc
            if attempt == MAX_ATTEMPTS:
                break
            sleep(float(2 ** (attempt - 1)))
        finally:
            if response is not None:
                response.close()

    raise FetchError(
        f"GitHub contribution request failed after {MAX_ATTEMPTS} attempts: {last_error}"
    ) from last_error


def _reject_challenge_page(soup: BeautifulSoup) -> None:
    title = soup.title.get_text(" ", strip=True).lower() if soup.title else ""
    body = soup.get_text(" ", strip=True).lower()
    markers = (
        "sign in to github",
        "verify you are human",
        "checking your browser",
        "whoa there",
        "rate limit exceeded",
    )
    if any(marker in title or marker in body for marker in markers):
        raise ContributionDataError("GitHub returned a challenge or rate-limit page")


def _tooltip_count(tooltip: Any, raw_date: str) -> int:
    text = tooltip.get_text(" ", strip=True)
    match = TOOLTIP_COUNT_PATTERN.fullmatch(text)
    if match is None:
        raise ContributionDataError(
            f"{raw_date}: contribution tooltip count is missing or malformed"
        )
    raw_count = match.group(1)
    return 0 if raw_count is None else int(raw_count.replace(",", ""))


def parse_contributions(
    html: str,
    username: str = DEFAULT_USERNAME,
) -> list[dict]:
    """Parse strict daily records from the public contribution calendar."""
    if not isinstance(html, str) or not html.strip():
        raise ContributionDataError("GitHub returned an empty contribution calendar")
    soup = BeautifulSoup(html, "html.parser")
    _reject_challenge_page(soup)

    calendar = soup.select_one(".ContributionCalendar")
    if calendar is None:
        raise ContributionDataError("GitHub response does not contain a contribution calendar")
    cells = calendar.select("td.ContributionCalendar-day[data-date]")
    if not cells:
        raise ContributionDataError("GitHub response contains no contribution calendar cells")

    cell_ids = {
        cell.get("id")
        for cell in cells
        if isinstance(cell.get("id"), str) and cell.get("id")
    }
    tooltips: dict[str, Any] = {}
    for tooltip in soup.find_all("tool-tip", attrs={"for": True}):
        target = tooltip.get("for")
        if not isinstance(target, str) or target not in cell_ids:
            continue
        if target in tooltips:
            raise ContributionDataError(
                f"{target}: duplicate contribution tooltip"
            )
        tooltips[target] = tooltip

    days: list[dict] = []
    seen_ids: set[str] = set()
    for cell in cells:
        raw_date = cell.get("data-date")
        raw_count = cell.get("data-count")
        raw_level = cell.get("data-level")
        cell_id = cell.get("id")
        if not isinstance(raw_date, str) or not raw_date:
            raise ContributionDataError("contribution cell has no date")
        if isinstance(cell_id, str) and cell_id:
            if cell_id in seen_ids:
                raise ContributionDataError(f"{raw_date}: duplicate contribution cell id")
            seen_ids.add(cell_id)
        else:
            cell_id = None
        if (
            not isinstance(raw_level, str)
            or not raw_level.isascii()
            or not raw_level.isdigit()
        ):
            raise ContributionDataError(f"{raw_date}: contribution level is missing or malformed")
        tooltip = tooltips.get(cell_id) if cell_id else None
        tooltip_count = _tooltip_count(tooltip, raw_date) if tooltip else None
        if raw_count is None:
            if tooltip_count is None:
                raise ContributionDataError(
                    f"{raw_date}: contribution count is missing or malformed"
                )
            count = tooltip_count
        else:
            if (
                not isinstance(raw_count, str)
                or not raw_count.isascii()
                or not raw_count.isdigit()
            ):
                raise ContributionDataError(
                    f"{raw_date}: contribution count is missing or malformed"
                )
            count = int(raw_count)
            if tooltip_count is not None and tooltip_count != count:
                raise ContributionDataError(
                    f"{raw_date}: contribution count disagrees with its tooltip"
                )
        try:
            level = int(raw_level)
        except ValueError as exc:
            raise ContributionDataError(
                f"{raw_date}: contribution count or level is malformed"
            ) from exc
        if level not in range(5):
            raise ContributionDataError(f"{raw_date}: contribution level {level} outside 0-4")
        days.append({"date": raw_date, "count": count, "level": level})

    days.sort(key=lambda row: row["date"])
    return days


def fetch_snapshot(
    username: str = DEFAULT_USERNAME,
    *,
    session: requests.Session | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
    now: dt.datetime | None = None,
) -> dict:
    """Fetch, parse and fully validate one contribution snapshot."""
    fetch_time = now or dt.datetime.now(dt.timezone.utc)
    html = fetch_contributions_html(
        username,
        session=session,
        sleep=sleep,
        now=fetch_time,
    )
    days = parse_contributions(html, username)
    snapshot = build_snapshot(username, days, fetch_time)
    return validate_snapshot(
        snapshot,
        expected_username=username,
        now=fetch_time,
    )


def _absolute_path(path: Path) -> Path:
    """Return a normalized absolute path without resolving symlinks."""
    return Path(os.path.abspath(path))


def _tracked_repository_paths(repository_root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=repository_root,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
    )
    if result.returncode != 0:
        raise FetchError("cannot verify that the candidate output is untracked")
    return [
        (repository_root / relative).resolve()
        for relative in result.stdout.split("\0")
        if relative
    ]


def ensure_candidate_output(output: Path) -> Path:
    """Restrict writes to a dedicated, untracked candidate snapshot path."""
    requested = Path(output)
    destination = requested.resolve()
    if destination == PRODUCTION_OUTPUT.resolve():
        raise FetchError("the fetcher may only write a candidate snapshot")
    if requested.is_symlink():
        raise FetchError("candidate output must not be a symbolic link")
    if destination.name != CANDIDATE_FILENAME:
        raise FetchError(
            f"candidate output must be named {CANDIDATE_FILENAME}"
        )
    if any(part.casefold() == ".git" for part in destination.parts):
        raise FetchError("candidate output must not target Git internals")

    repository_root = _absolute_path(ROOT)
    absolute_requested = _absolute_path(requested)
    try:
        relative = absolute_requested.relative_to(repository_root)
    except ValueError:
        return destination

    current = repository_root
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise FetchError("candidate output must not traverse a symbolic link")

    normalized_destination = os.path.normcase(str(destination))
    for tracked in _tracked_repository_paths(repository_root):
        if os.path.normcase(str(tracked)) == normalized_destination:
            raise FetchError(
                "candidate output must not overwrite a tracked repository file"
            )
    return destination


def write_candidate_snapshot(
    snapshot: dict,
    output: Path = DEFAULT_OUTPUT,
    *,
    now: dt.datetime | None = None,
) -> Path:
    """Validate and atomically write a candidate snapshot."""
    output = ensure_candidate_output(output)
    validated = validate_snapshot(snapshot, now=now)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    try:
        temporary.write_bytes(serialize_snapshot(validated).encode("utf-8"))
        temporary.replace(output)
    finally:
        if temporary.exists():
            temporary.unlink()
    return output


def compute_streaks(days: list[dict]) -> tuple[int, int]:
    """Compatibility wrapper for the historical fetch helper."""
    snapshot = build_snapshot(
        DEFAULT_USERNAME,
        days,
        dt.datetime.now(dt.timezone.utc),
    )
    return snapshot["current_streak"], snapshot["longest_streak"]


def compute_best_day(days: list[dict]) -> dict | None:
    """Compatibility wrapper for the historical fetch helper."""
    if not days:
        return None
    snapshot = build_snapshot(
        DEFAULT_USERNAME,
        days,
        dt.datetime.now(dt.timezone.utc),
    )
    return snapshot["best_day"]


def compute_monthly_totals(days: list[dict]) -> dict[str, int]:
    """Compatibility wrapper for the historical fetch helper."""
    snapshot = build_snapshot(
        DEFAULT_USERNAME,
        days,
        dt.datetime.now(dt.timezone.utc),
    )
    return snapshot["monthly_totals"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username", nargs="?", default=None)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    username = get_username(args.username)
    try:
        ensure_candidate_output(args.out)
    except FetchError as exc:
        print(f"Contribution refresh failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(f"Fetching public contributions for {username}...")
    try:
        snapshot = fetch_snapshot(username)
        output = write_candidate_snapshot(snapshot, args.out)
    except (ContributionDataError, FetchError) as exc:
        print(f"Contribution refresh failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    print(f"Wrote {len(snapshot['days'])} days to {output}")
    print(
        f"total={snapshot['total']} current={snapshot['current_streak']} "
        f"longest={snapshot['longest_streak']} active={snapshot['active_days']}"
    )


if __name__ == "__main__":
    main()
