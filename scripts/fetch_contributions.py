#!/usr/bin/env python3
"""
Fetch GitHub contribution calendar HTML and parse daily contribution data.
Writes structured JSON to data/contributions.json
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import requests
from bs4 import BeautifulSoup


DEFAULT_USERNAME = "YZO-BIT"
URL_TEMPLATE = "https://github.com/users/{username}/contributions"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def get_username():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return os.environ.get("GITHUB_USER", DEFAULT_USERNAME)


def fetch_contributions_html(username):
    url = URL_TEMPLATE.format(username=username)
    headers = {"User-Agent": USER_AGENT}
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.text


def parse_contributions(html):
    soup = BeautifulSoup(html, "html.parser")

    days = []
    tooltips = {}

    for tooltip in soup.select("tool-tip[for]"):
        for_id = tooltip.get("for")
        text = tooltip.get_text(strip=True)
        tooltips[for_id] = text

    for td in soup.select("td.ContributionCalendar-day[data-date]"):
        date_str = td.get("data-date")
        data_level = td.get("data-level")
        data_count = td.get("data-count")
        for_id = td.get("id")

        count = 0
        level = 0

        if data_count and data_count.isdigit():
            count = int(data_count)
        elif for_id and for_id in tooltips:
            tooltip_text = tooltips[for_id]
            import re
            match = re.search(r"(\d+)\s+contribution", tooltip_text)
            if match:
                count = int(match.group(1))

        if data_level and data_level.isdigit():
            level = int(data_level)

        days.append({
            "date": date_str,
            "count": count,
            "level": level
        })

    days.sort(key=lambda d: d["date"])
    return days


def compute_streaks(days):
    if not days:
        return 0, 0

    date_counts = {d["date"]: d["count"] for d in days}

    today = datetime.now().date()
    current_streak = 0
    check_date = today

    while True:
        date_str = check_date.isoformat()
        if date_str in date_counts and date_counts[date_str] > 0:
            current_streak += 1
            check_date -= timedelta(days=1)
        else:
            break

    longest_streak = 0
    temp_streak = 0
    for day in days:
        if day["count"] > 0:
            temp_streak += 1
            longest_streak = max(longest_streak, temp_streak)
        else:
            temp_streak = 0

    return current_streak, longest_streak


def compute_monthly_totals(days):
    monthly = {}
    for day in days:
        date_str = day["date"]
        year_month = date_str[:7]
        monthly[year_month] = monthly.get(year_month, 0) + day["count"]
    return monthly


def compute_best_day(days):
    if not days:
        return None, 0
    best = max(days, key=lambda d: d["count"])
    return best["date"], best["count"]


def main():
    username = get_username()
    print(f"Fetching contributions for {username}...")

    try:
        html = fetch_contributions_html(username)
    except requests.RequestException as e:
        print(f"Error fetching contributions: {e}", file=sys.stderr)
        sys.exit(1)

    days = parse_contributions(html)

    if not days:
        print("No contribution data found", file=sys.stderr)
        sys.exit(1)

    total = sum(d["count"] for d in days)
    current_streak, longest_streak = compute_streaks(days)
    best_date, best_count = compute_best_day(days)
    monthly_totals = compute_monthly_totals(days)

    output = {
        "username": username,
        "fetched_at": datetime.now().isoformat(),
        "total": total,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_day": {"date": best_date, "count": best_count} if best_date else None,
        "monthly_totals": monthly_totals,
        "days": days
    }

    out_path = Path(__file__).parent.parent / "data" / "contributions.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(f"Written {len(days)} days to {out_path}")
    print(f"Total: {total}, Current streak: {current_streak}, Longest streak: {longest_streak}")


if __name__ == "__main__":
    main()