#!/usr/bin/env python3
"""
Fetch the public GitHub contribution calendar for a user (no token needed),
parse every day cell + its <tool-tip>, derive stats, and write
data/contributions.json.
"""

import json
import os
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup


DEFAULT_USERNAME = "YZO-BIT"
URL_TEMPLATE = "https://github.com/users/{username}/contributions"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def get_username():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return os.environ.get("GITHUB_USER", DEFAULT_USERNAME)


def fetch_contributions_html(username):
    response = requests.get(
        URL_TEMPLATE.format(username=username),
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.text


def parse_contributions(html):
    soup = BeautifulSoup(html, "html.parser")

    tooltips = {}
    for tip in soup.select("tool-tip[for]"):
        tooltips[tip.get("for")] = tip.get_text(strip=True)

    pattern = re.compile(r"(\d+)\s+contribution")
    days = []
    for td in soup.select("td.ContributionCalendar-day[data-date]"):
        date_str = td.get("data-date")
        raw_count = td.get("data-count")
        raw_level = td.get("data-level")
        for_id = td.get("id")

        count = int(raw_count) if raw_count and raw_count.isdigit() else 0
        if count == 0 and for_id and for_id in tooltips:
            match = pattern.search(tooltips[for_id])
            if match:
                count = int(match.group(1))

        level = int(raw_level) if raw_level and raw_level.isdigit() else 0
        days.append({"date": date_str, "count": count, "level": level})

    days.sort(key=lambda d: d["date"])
    return days


def compute_streaks(days):
    if not days:
        return 0, 0

    counts = {d["date"]: d["count"] for d in days}
    check = datetime.fromisoformat(days[-1]["date"]).date()
    current = 0
    while counts.get(check.isoformat(), 0) > 0:
        current += 1
        check -= timedelta(days=1)

    longest = 0
    run = 0
    for day in days:
        if day["count"] > 0:
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return current, longest


def compute_best_day(days):
    if not days:
        return None
    best = max(days, key=lambda d: d["count"])
    return {"date": best["date"], "count": best["count"]}


def compute_monthly_totals(days):
    monthly = {}
    for day in days:
        month = day["date"][:7]
        monthly[month] = monthly.get(month, 0) + day["count"]
    return monthly


def main():
    username = get_username()
    print(f"Fetching contributions for {username}...")

    try:
        html = fetch_contributions_html(username)
    except requests.RequestException as exc:
        print(f"Error fetching contributions: {exc}", file=sys.stderr)
        sys.exit(1)

    days = parse_contributions(html)
    if not days:
        print("No contribution data found", file=sys.stderr)
        sys.exit(1)

    total = sum(d["count"] for d in days)
    current_streak, longest_streak = compute_streaks(days)
    active_days = sum(1 for d in days if d["count"] > 0)
    daily_avg = round(total / len(days), 2)

    output = {
        "username": username,
        "fetched_at": datetime.now().isoformat(),
        "total": total,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_day": compute_best_day(days),
        "active_days": active_days,
        "daily_avg": daily_avg,
        "monthly_totals": compute_monthly_totals(days),
        "days": days,
    }

    out_path = Path(__file__).resolve().parent.parent / "data" / "contributions.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(f"Wrote {len(days)} days to {out_path}")
    print(
        f"total={total} current={current_streak} longest={longest_streak} "
        f"active={active_days} avg={daily_avg}"
    )


if __name__ == "__main__":
    main()