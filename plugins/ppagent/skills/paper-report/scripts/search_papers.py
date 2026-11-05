#!/usr/bin/env python3
"""Search arXiv and Hugging Face papers and print real arXiv ids and links.

Usage:
  search_papers.py QUERY [--limit N] [--source all|arxiv|hf] [--abstracts] [--json]

QUERY is a title, keywords or an arXiv id/URL. Use it to resolve every paper you
cite to https://arxiv.org/abs/<id> instead of guessing ids from memory.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

sys.dont_write_bytecode = True  # keep installed plugin folders clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ppagent_common import (  # noqa: E402
    PpagentError,
    arxiv_api_get,
    describe_http_error,
    http_get_json,
    normalize_or_none,
    run_main,
    truncate,
)

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_API = "https://export.arxiv.org/api/query"
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is", "it",
    "of", "on", "or", "the", "to", "via", "with", "without", "we", "our", "your", "towards", "toward",
}


def _norm(text: Any) -> str:
    return " ".join(str(text or "").split())


def _arxiv_entries(search_query: str = "", id_list: str = "", limit: int = 5) -> list[dict[str, Any]]:
    params = {"start": 0, "max_results": limit}
    if search_query:
        params.update({"search_query": search_query, "sortBy": "relevance"})
    if id_list:
        params["id_list"] = id_list
    body, _ = arxiv_api_get(f"{ARXIV_API}?{urlencode(params)}")
    results = []
    for entry in ET.fromstring(body).findall(f"{ATOM}entry"):
        entry_id = entry.findtext(f"{ATOM}id") or ""
        paper_id = normalize_or_none(entry_id)
        title = _norm(entry.findtext(f"{ATOM}title"))
        if not paper_id or not title or title.lower() == "error":
            continue
        results.append(
            {
                "id": paper_id,
                "title": title,
                "published": (entry.findtext(f"{ATOM}published") or "")[:10],
                "authors": [_norm(a.findtext(f"{ATOM}name")) for a in entry.findall(f"{ATOM}author")],
                "abstract": _norm(entry.findtext(f"{ATOM}summary")),
                "source": "arxiv",
            }
        )
    return results


def search_arxiv(query: str, limit: int) -> list[dict[str, Any]]:
    paper_id = normalize_or_none(query) if re.search(r"\d{4}\.\d{4,5}|/\d{7}", query) else None
    if paper_id:
        return _arxiv_entries(id_list=paper_id, limit=1)
    results: list[dict[str, Any]] = []
    words = re.findall(r"[\w][\w.\-+]*", query)
    if len(words) >= 3:
        # Probably a title: try the exact phrase first.
        phrase = " ".join(words).replace('"', "")
        results += _arxiv_entries(search_query=f'ti:"{phrase}"', limit=limit)
    terms = [w for w in words if w.lower() not in STOPWORDS][:8]
    if terms:
        query_terms = " AND ".join(f'all:"{t}"' if "-" in t else f"all:{t}" for t in terms)
        results += _arxiv_entries(search_query=query_terms, limit=limit)
    return results


def search_hf(query: str, limit: int) -> list[dict[str, Any]]:
    data = http_get_json(f"https://huggingface.co/api/papers/search?q={quote(query)}&limit={limit}", timeout=30, retries=1)
    results = []
    for item in data if isinstance(data, list) else []:
        paper = item.get("paper", item) if isinstance(item, dict) else {}
        paper_id = normalize_or_none(str(paper.get("id", "")))
        if not paper_id:
            continue
        results.append(
            {
                "id": paper_id,
                "title": _norm(paper.get("title")),
                "published": (paper.get("publishedAt") or "")[:10],
                "authors": [_norm(a.get("name")) for a in paper.get("authors") or [] if isinstance(a, dict)],
                "abstract": _norm(paper.get("summary")),
                "upvotes": paper.get("upvotes"),
                "code": paper.get("githubRepo") or "",
                "source": "hf",
            }
        )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", nargs="+", help="title, keywords, or an arXiv id/URL")
    parser.add_argument("--limit", type=int, default=5, help="results per source (default 5)")
    parser.add_argument("--source", choices=("all", "arxiv", "hf"), default="all")
    parser.add_argument("--abstracts", action="store_true", help="show the first 300 characters of each abstract")
    parser.add_argument("--abstract-chars", type=int, help="abstract length to show, 0 = full (implies --abstracts)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()
    query = " ".join(args.query).strip()
    if not query:
        raise PpagentError("empty query")

    results: list[dict[str, Any]] = []
    errors: list[str] = []
    searches = []
    is_id_lookup = bool(re.search(r"\d{4}\.\d{4,5}|/\d{7}", query)) and normalize_or_none(query) is not None
    if args.source in ("all", "arxiv") or is_id_lookup:
        searches.append(("arXiv", search_arxiv))
    if args.source in ("all", "hf") and not is_id_lookup:
        searches.append(("Hugging Face", search_hf))
    for label, search in searches:
        try:
            results += search(query, args.limit)
        except (urllib.error.URLError, OSError, ET.ParseError, ValueError) as exc:
            errors.append(f"{label}: {describe_http_error(exc)}")

    merged: dict[str, dict[str, Any]] = {}
    for result in results:
        existing = merged.get(result["id"])
        if existing:
            existing["sources"].add(result["source"])
            existing.setdefault("code", result.get("code", ""))
            if result.get("code") and not existing.get("code"):
                existing["code"] = result["code"]
        else:
            merged[result["id"]] = {**result, "sources": {result["source"]}}
    ranked = list(merged.values())

    if args.json:
        print(json.dumps([{**r, "sources": sorted(r["sources"]), "url": f"https://arxiv.org/abs/{r['id']}"} for r in ranked],
                         indent=2, ensure_ascii=False))
        return 2 if errors else 0
    if errors:
        print(f"WARNING: {'; '.join(errors)}. Results below are incomplete; verify them or retry in a minute.")
    if not ranked:
        print(f"No results for {query!r}.")
    labels = {"arxiv": "arXiv", "hf": "HF"}
    chars = args.abstract_chars if args.abstract_chars is not None else (300 if args.abstracts else -1)
    for result in ranked:
        year = result.get("published", "")[:4] or "????"
        source = "+".join(labels[s] for s in sorted(result["sources"]))
        print(f"{result['id']:<12} {year}  {truncate(result['title'], 110)}  [{source}]")
        line = f"             https://arxiv.org/abs/{result['id']}"
        if result.get("code"):
            line += f" · code: {result['code']}"
        print(line)
        if chars >= 0 and result.get("abstract"):
            print(f"             {result['abstract'] if chars == 0 else truncate(result['abstract'], chars)}")
    return 2 if errors else 0


if __name__ == "__main__":
    run_main(main)
