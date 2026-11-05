#!/usr/bin/env python3
"""Publish rendered reports to a GitHub Pages repository and rebuild its index.

Usage:
  publish_github_pages.py REPORT [REPORT ...] [--repo-path PATH] [--subdir papers]
                          [--branch main] [--remote origin] [--site-url URL]
                          [--site-title TITLE] [--dry-run] [--no-push] [--index-only]

REPORT is a report folder, an arXiv id, "latest" or "all" (looked up in the
output folder). Each report's report.html, report.md, report.json and the
figures it uses are copied to <repo>/<subdir>/<report-folder>/, index.html at
the repository root is regenerated, and the change is committed and pushed.
Settings default to the github_pages section of the ppagent config.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # keep installed plugin folders clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ppagent_common import (  # noqa: E402
    ASSETS_DIR,
    PpagentError,
    find_report_dir,
    load_settings,
    normalize_or_none,
    output_root,
    report_dirs,
    run_main,
    truncate,
)

FIGURE_REF_RE = re.compile(r"figures/[\w.\-]+\.(?:png|jpe?g|gif|webp|svg)", re.IGNORECASE)
TYPE_LABELS = {
    "method": "Method", "analysis": "Analysis", "empirical": "Empirical", "benchmark": "Benchmark",
    "survey": "Survey", "framework": "Framework", "position": "Position", "application": "Application",
}


# ---------------------------------------------------------------------------
# Resolving what to publish
# ---------------------------------------------------------------------------


def resolve_reports(targets: list[str], root: Path) -> list[Path]:
    rendered = [d for d in report_dirs(root) if (d / "report.html").is_file()]
    found: list[Path] = []
    for target in targets:
        if target == "all":
            found += rendered
            continue
        if target == "latest":
            if not rendered:
                raise PpagentError(f"no rendered reports in {root}")
            found.append(max(rendered, key=lambda d: (d / "report.html").stat().st_mtime))
            continue
        path = Path(target).expanduser()
        if path.is_dir():
            found.append(path.resolve())
            continue
        paper_id = normalize_or_none(target)
        directory = find_report_dir(root, paper_id) if paper_id else None
        if not directory:
            raise PpagentError(f"cannot find a report for {target!r} (looked in {root})")
        found.append(directory)
    unique: list[Path] = []
    for directory in found:
        if not (directory / "report.html").is_file():
            raise PpagentError(f"{directory} has no report.html; run render_report.py first")
        if directory not in unique:
            unique.append(directory)
    return unique


def files_to_copy(report_dir: Path) -> list[str]:
    names = [n for n in ("report.html", "report.md", "report.json") if (report_dir / n).is_file()]
    text = (report_dir / "report.md").read_text(encoding="utf-8") if (report_dir / "report.md").is_file() else ""
    figures = sorted({ref for ref in FIGURE_REF_RE.findall(text) if (report_dir / ref).is_file()})
    return names + figures


# ---------------------------------------------------------------------------
# Index page
# ---------------------------------------------------------------------------


def _legacy_entry(data: dict[str, Any]) -> dict[str, Any]:
    """Read a ppagent 0.x metadata.json so older posts stay in the index."""
    paper = data.get("paper") or {}
    keywords: list[str] = []
    match = re.search(r"\*\*Keywords\*\*\s*\|\s*([^|\n]+)", (data.get("metadata") or {}).get("content", ""))
    if match:
        keywords = [k.strip() for k in match.group(1).split(",") if k.strip()]
    return {
        "id": paper.get("id", ""),
        "title": paper.get("title", ""),
        "authors": paper.get("authors") or [],
        "published": str(paper.get("published_at") or "")[:10],
        "tldr": (data.get("tldr") or {}).get("content", "") or paper.get("summary", ""),
        "keywords": keywords,
        "paper_type": data.get("paper_type", ""),
        "mode": "",
        "arxiv": paper.get("arxiv_url", ""),
    }


def collect_entries(posts_root: Path) -> list[dict[str, Any]]:
    entries = []
    if not posts_root.is_dir():
        return entries
    for directory in sorted(p for p in posts_root.iterdir() if p.is_dir()):
        if not (directory / "report.html").is_file():
            continue
        try:
            if (directory / "report.json").is_file():
                data = json.loads((directory / "report.json").read_text(encoding="utf-8"))
                entry = {
                    "id": data.get("id", ""),
                    "title": data.get("title", ""),
                    "authors": data.get("authors") or [],
                    "published": data.get("published", ""),
                    "tldr": data.get("tldr", ""),
                    "keywords": data.get("keywords") or [],
                    "paper_type": data.get("paper_type", ""),
                    "mode": data.get("mode", ""),
                    "arxiv": (data.get("links") or {}).get("arxiv", ""),
                }
            elif (directory / "metadata.json").is_file():
                entry = _legacy_entry(json.loads((directory / "metadata.json").read_text(encoding="utf-8")))
            else:
                continue
        except (OSError, json.JSONDecodeError):
            continue
        entry["link"] = f"{posts_root.name}/{directory.name}/report.html"
        entries.append(entry)
    entries.sort(key=lambda e: (e.get("published") or "", e.get("title") or ""), reverse=True)
    return entries


def render_index(entries: list[dict[str, Any]], site_title: str) -> str:
    template = (ASSETS_DIR / "index-template.html").read_text(encoding="utf-8")
    cards = []
    for entry in entries:
        esc = lambda value: html.escape(str(value or ""), quote=True)  # noqa: E731
        authors = entry.get("authors") or []
        author_text = ", ".join(authors[:3]) + (", et al." if len(authors) > 3 else "")
        keywords = entry.get("keywords") or []
        searchable = " ".join([entry.get("title", ""), " ".join(authors), " ".join(keywords), entry.get("id", "")]).lower()
        badges = ""
        if entry.get("paper_type"):
            badges += f'<span class="tag">{esc(TYPE_LABELS.get(entry["paper_type"], entry["paper_type"]))}</span>'
        if entry.get("mode") == "deep":
            badges += '<span class="tag tag-deep">Deep read</span>'
        arxiv = f'<a class="btn btn-ghost" href="{esc(entry["arxiv"])}" target="_blank" rel="noopener">arXiv</a>' if entry.get("arxiv") else ""
        cards.append(
            f'<article class="card" data-search="{esc(searchable)}">\n'
            f'  <div class="card-top">{badges}<span class="date">{esc(entry.get("published"))}</span></div>\n'
            f'  <h2><a href="{esc(entry["link"])}">{esc(entry.get("title"))}</a></h2>\n'
            f'  <p class="tldr">{esc(truncate(entry.get("tldr", ""), 360))}</p>\n'
            f'  <p class="authors">{esc(author_text)}</p>\n'
            f'  <div class="chips">{"".join(f"<span>{esc(k)}</span>" for k in keywords[:6])}</div>\n'
            f'  <div class="actions"><a class="btn" href="{esc(entry["link"])}">Read report</a>{arxiv}</div>\n'
            f"</article>"
        )
    values = {
        "SITE_TITLE": html.escape(site_title),
        "COUNT": str(len(entries)),
        "CARDS": "\n".join(cards) or '<p class="empty">No reports yet.</p>',
        "UPDATED": datetime.now().strftime("%Y-%m-%d"),
    }
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values.get(m.group(1), m.group(0)), template)


# ---------------------------------------------------------------------------
# Git
# ---------------------------------------------------------------------------


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=False)
    if check and proc.returncode != 0:
        raise PpagentError(f"git {' '.join(args)} failed: {(proc.stderr or proc.stdout).strip()}")
    return proc


def guess_site_url(repo: Path, remote: str) -> str:
    proc = git(repo, "remote", "get-url", remote, check=False)
    match = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", proc.stdout.strip())
    if not match:
        return ""
    owner, name = match.group(1), match.group(2)
    if name.lower() == f"{owner.lower()}.github.io":
        return f"https://{owner.lower()}.github.io/"
    return f"https://{owner.lower()}.github.io/{name}/"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reports", nargs="*", help='report folder, arXiv id, "latest" or "all"')
    parser.add_argument("--repo-path", help="local clone of the GitHub Pages repository")
    parser.add_argument("--subdir", help="folder inside the repository for reports (default papers)")
    parser.add_argument("--branch", help="branch GitHub Pages serves (default main)")
    parser.add_argument("--remote", help="git remote to push to (default origin)")
    parser.add_argument("--site-url", help="public base URL, e.g. https://you.github.io/papers/")
    parser.add_argument("--site-title", help="title of the index page")
    parser.add_argument("--out", help="report output root used to resolve ids, latest and all")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen, change nothing")
    parser.add_argument("--no-push", action="store_true", help="commit but do not push")
    parser.add_argument("--index-only", action="store_true", help="only rebuild index.html")
    args = parser.parse_args()

    settings, _ = load_settings()
    pages = settings.get("github_pages") or {}
    repo_value = args.repo_path or pages.get("repo_path") or ""
    if not repo_value:
        raise PpagentError(
            "no GitHub Pages repository configured. Clone your Pages repo, then run "
            "settings.py set github_pages.repo_path /path/to/clone (or pass --repo-path)."
        )
    repo = Path(repo_value).expanduser().resolve()
    if not (repo / ".git").exists():
        raise PpagentError(f"{repo} is not a git repository (clone your GitHub Pages repo there first)")
    subdir = (args.subdir or pages.get("subdir") or "papers").strip("/")
    branch = args.branch or pages.get("branch") or "main"
    remote = args.remote or pages.get("remote") or "origin"
    site_title = args.site_title or pages.get("site_title") or "Paper Readings"
    site_url = args.site_url or pages.get("site_url") or guess_site_url(repo, remote)
    if site_url and not site_url.endswith("/"):
        site_url += "/"

    reports = [] if args.index_only else resolve_reports(args.reports or ["latest"], output_root(settings, args.out))
    posts_root = repo / subdir
    plan = [(d, posts_root / d.name, files_to_copy(d)) for d in reports]

    print(f"Repository : {repo} (branch {branch}, remote {remote})")
    for source, dest, files in plan:
        print(f"Publish    : {source.name} -> {dest.relative_to(repo)}/ ({len(files)} files: {', '.join(files)})")
    if args.dry_run:
        existing = len(collect_entries(posts_root))
        print(f"Dry run    : would rebuild index.html ({existing} existing posts) and commit"
              + ("" if args.no_push else f" and push to {remote}/{branch}"))
        return 0

    for source, dest, files in plan:
        if dest.exists():
            shutil.rmtree(dest)
        for name in files:
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / name, target)

    entries = collect_entries(posts_root)
    (repo / "index.html").write_text(render_index(entries, site_title), encoding="utf-8")
    if not (repo / ".nojekyll").exists():
        (repo / ".nojekyll").write_text("", encoding="utf-8")  # serve files as-is

    git(repo, "add", "index.html", ".nojekyll", *[str(dest.relative_to(repo)) for _, dest, _ in plan])
    titles = [json.loads((d / "report.json").read_text(encoding="utf-8")).get("title", d.name)
              if (d / "report.json").is_file() else d.name for d, _, _ in plan]
    message = f"Publish: {titles[0]}" if len(titles) == 1 else (f"Publish {len(titles)} reports" if titles else "Rebuild index")
    commit = git(repo, "commit", "-m", message, check=False)
    if commit.returncode != 0 and "nothing to commit" not in (commit.stdout + commit.stderr).lower():
        raise PpagentError(f"git commit failed: {(commit.stderr or commit.stdout).strip()}")
    committed = commit.returncode == 0
    print(f"Commit     : {message}" if committed else "Commit     : nothing changed")
    if committed and not args.no_push:
        git(repo, "push", remote, branch)
        print(f"Pushed     : {remote}/{branch}")
    elif committed:
        print("Pushed     : no (--no-push)")
    if site_url:
        print(f"Site       : {site_url}")
        for _, dest, _ in plan:
            print(f"Report URL : {site_url}{subdir}/{dest.name}/report.html")
    return 0


if __name__ == "__main__":
    run_main(main)
