#!/usr/bin/env python3
"""List candidate papers from Hugging Face Daily Papers for profile-based ranking.

Usage:
  list_daily_papers.py [--trending | --date YYYY-MM-DD|today|yesterday]
                       [--limit N] [--abstract-chars N] [--json] [--out DIR]

Default source comes from the daily.sort setting ("trending" or "date").
Papers that already have a report in the output folder are marked, so they can
be skipped. The research profile path is printed for the ranking step.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

sys.dont_write_bytecode = True  # keep installed plugin folders clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ppagent_common import (  # noqa: E402
    PpagentError,
    describe_http_error,
    existing_report_ids,
    http_get_json,
    load_settings,
    normalize_or_none,
    output_root,
    run_main,
    truncate,
)

DAILY_API = "https://huggingface.co/api/daily_papers"


def resolve_date(value: str) -> str:
    today = date.today()
    if value == "today":
        return today.isoformat()
    if value == "yesterday":
        return (today - timedelta(days=1)).isoformat()
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise PpagentError(f"--date must be YYYY-MM-DD, 'today' or 'yesterday' (got {value!r})") from exc


def fetch_papers(*, day: str = "", trending: bool = False, limit: int = 50) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limit": limit}
    if trending:
        params["sort"] = "trending"
    else:
        params["date"] = day
    try:
        data = http_get_json(f"{DAILY_API}?{urlencode(params)}", timeout=60)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise PpagentError(f"Hugging Face Daily Papers request failed: {describe_http_error(exc)}") from exc
    papers = []
    for item in data if isinstance(data, list) else []:
        paper = item.get("paper") or {}
        paper_id = normalize_or_none(str(paper.get("id", "")))
        if not paper_id:
            continue
        papers.append(
            {
                "id": paper_id,
                "title": " ".join(str(paper.get("title") or item.get("title") or "").split()),
                "abstract": " ".join(str(paper.get("summary") or item.get("summary") or "").split()),
                "ai_summary": " ".join(str(paper.get("ai_summary") or "").split()),
                "keywords": paper.get("ai_keywords") or [],
                "upvotes": int(paper.get("upvotes") or 0),
                "comments": int(item.get("numComments") or 0),
                "published": str(paper.get("publishedAt") or "")[:10],
                "listed": str(paper.get("submittedOnDailyAt") or "")[:10],
                "code": paper.get("githubRepo") or "",
                "url": f"https://arxiv.org/abs/{paper_id}",
            }
        )
    if not trending:
        papers.sort(key=lambda p: p["upvotes"], reverse=True)
    return papers


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--trending", action="store_true", help="Hugging Face trending papers")
    source.add_argument("--date", help="one day's list: YYYY-MM-DD, today or yesterday")
    parser.add_argument("--limit", type=int, help="number of papers to fetch (default: daily.limit, 50)")
    parser.add_argument("--abstract-chars", type=int, default=600, help="abstract length to print, 0 = full (default 600)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--out", help="report output root used to mark existing reports")
    args = parser.parse_args()

    settings, _ = load_settings()
    daily = settings.get("daily") or {}
    limit = args.limit or int(daily.get("limit", 50))
    trending = args.trending or (not args.date and daily.get("sort", "trending") == "trending")
    day = "" if trending else resolve_date(args.date or "today")
    papers = fetch_papers(day=day, trending=trending, limit=limit)

    done = existing_report_ids(output_root(settings, args.out))
    for paper in papers:
        paper["report_dir"] = str(done[paper["id"]]) if paper["id"] in done else ""

    profile = Path(str(settings.get("profile") or "")).expanduser()
    if args.json:
        print(json.dumps({"source": "trending" if trending else f"date:{day}", "profile": str(profile),
                          "profile_exists": profile.is_file(), "papers": papers}, indent=2, ensure_ascii=False))
        return 0

    label = "trending papers" if trending else f"daily papers for {day}"
    print(f"Hugging Face {label}: {len(papers)} found")
    print(f"Profile : {profile} ({'found' if profile.is_file() else 'MISSING'})")
    print(f"Ranking : keep score >= {daily.get('min_score', 0.6)}, at most {daily.get('max_reports', 5)} reports")
    if not papers and not trending:
        print("No papers listed for that day yet. Try --date yesterday or --trending.")
    for index, paper in enumerate(papers, start=1):
        print(f"\n[{index}] {paper['id']} · ▲{paper['upvotes']} · {paper['title']}")
        extra = [paper["url"]]
        if paper["code"]:
            extra.append(f"code: {paper['code']}")
        if paper["report_dir"]:
            extra.append(f"REPORT EXISTS: {paper['report_dir']}")
        print("    " + " · ".join(extra))
        if paper["keywords"]:
            print(f"    Keywords: {', '.join(paper['keywords'][:8])}")
        abstract = paper["abstract"] if args.abstract_chars == 0 else truncate(paper["abstract"], args.abstract_chars)
        print(f"    {abstract}")
    return 0


if __name__ == "__main__":
    run_main(main)
