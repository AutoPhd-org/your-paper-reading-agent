#!/usr/bin/env python3
"""Fetch an arXiv paper into a report folder: metadata, full text and figures.

Usage:
  fetch_paper.py PAPER [--out DIR] [--max-figures N] [--refresh] [--json]

PAPER is an arXiv id or URL (arxiv.org, huggingface.co/papers, alphaxiv, DOI).
Creates or reuses <output_dir>/<YY-MM-Title>/ containing:
  paper.json   metadata, links and the figure list
  paper.md     full text as Markdown (LaTeX kept, tables as rows, figures marked)
  figures/     figure images, figure_<n>.<ext>
and prints a summary for planning the report. Run it from the user's workspace.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

sys.dont_write_bytecode = True  # keep installed plugin folders clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

import arxiv_html  # noqa: E402
from ppagent_common import (  # noqa: E402
    PpagentError,
    arxiv_api_get,
    describe_http_error,
    ensure_outside_plugin,
    find_report_dir,
    http_get,
    http_get_json,
    id_month,
    load_settings,
    output_root,
    parse_date,
    parse_paper_ref,
    run_main,
    safe_dirname,
    truncate,
    write_json,
)

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
MIN_ARTICLE_CHARS = 1500  # anything shorter is an error page, not a paper


def _norm(text: Optional[str]) -> str:
    return " ".join((text or "").split())


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------


def fetch_arxiv_meta(paper_id: str) -> dict[str, Any]:
    url = f"https://export.arxiv.org/api/query?id_list={quote(paper_id)}&max_results=1"
    body, _ = arxiv_api_get(url)
    entry = ET.fromstring(body).find(f"{ATOM}entry")
    if entry is None:
        raise PpagentError(f"arXiv has no entry for {paper_id}")
    title = _norm(entry.findtext(f"{ATOM}title"))
    if not title or title.lower() == "error":
        raise PpagentError(f"arXiv has no entry for {paper_id}")
    primary = entry.find(f"{ARXIV}primary_category")
    entry_id = entry.findtext(f"{ATOM}id") or ""
    version = re.search(r"(v\d+)$", entry_id)
    pdf_link = ""
    for link in entry.findall(f"{ATOM}link"):
        if link.get("title") == "pdf":
            pdf_link = link.get("href") or ""
    return {
        "title": title,
        "authors": [_norm(a.findtext(f"{ATOM}name")) for a in entry.findall(f"{ATOM}author")],
        "abstract": _norm(entry.findtext(f"{ATOM}summary")),
        "published": (entry.findtext(f"{ATOM}published") or "")[:10],
        "updated": (entry.findtext(f"{ATOM}updated") or "")[:10],
        "latest_version": version.group(1) if version else "",
        "primary_category": primary.get("term", "") if primary is not None else "",
        "categories": [c.get("term", "") for c in entry.findall(f"{ATOM}category") if c.get("term")],
        "comment": _norm(entry.findtext(f"{ARXIV}comment")),
        "journal_ref": _norm(entry.findtext(f"{ARXIV}journal_ref")),
        "doi": _norm(entry.findtext(f"{ARXIV}doi")),
        "pdf_url": pdf_link,
    }


def fetch_hf_meta(paper_id: str) -> Optional[dict[str, Any]]:
    """Hugging Face paper page data (upvotes, code repo); None when not listed."""
    try:
        data = http_get_json(f"https://huggingface.co/api/papers/{quote(paper_id)}", timeout=20, retries=0)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if not isinstance(data, dict) or data.get("error"):
        return None
    return {
        "title": _norm(data.get("title")),
        "authors": [_norm(a.get("name")) for a in data.get("authors") or [] if isinstance(a, dict)],
        "published": (data.get("publishedAt") or "")[:10],
        "upvotes": data.get("upvotes") or 0,
        "github_repo": data.get("githubRepo") or "",
        "github_stars": data.get("githubStars"),
        "project_page": data.get("projectPage") or "",
        "ai_summary": _norm(data.get("ai_summary")),
        "ai_keywords": data.get("ai_keywords") or [],
    }


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------


def fetch_article(paper_id: str, version: str, errors: list[str]) -> Optional[tuple[arxiv_html.ParsedArticle, str, str]]:
    sources = (
        ("arxiv-html", f"https://arxiv.org/html/{paper_id}{version}"),
        ("ar5iv", f"https://ar5iv.labs.arxiv.org/html/{paper_id}"),
    )
    for name, url in sources:
        try:
            body, final_url = http_get(url, timeout=120)
        except (urllib.error.URLError, OSError, PpagentError) as exc:
            errors.append(f"{name}: {describe_http_error(exc)}")
            continue
        if name == "ar5iv" and "ar5iv" not in final_url:
            errors.append(f"{name}: redirected to {final_url} (no rendering)")
            continue
        article = arxiv_html.parse_html(body.decode("utf-8", errors="replace"), page_url=final_url)
        if len(article.markdown) < MIN_ARTICLE_CHARS:
            errors.append(f"{name}: page has no paper body ({len(article.markdown)} chars)")
            continue
        return article, name, final_url
    return None


def _image_ext(url: str) -> str:
    last = url.split("?", 1)[0].split("#", 1)[0].rsplit("/", 1)[-1]
    if "." in last:
        ext = last.rsplit(".", 1)[-1].lower()
        ext = "jpg" if ext == "jpeg" else ext
        if ext.isalnum() and len(ext) <= 5:
            return ext
    return "png"


def make_preview(svg_path: Path) -> Optional[Path]:
    """Best-effort PNG preview of an SVG figure, so agents that only view raster
    images can still look at it. Returns None when no converter is installed."""
    out = svg_path.with_suffix(".preview.png")
    commands = [
        ["rsvg-convert", "-w", "1600", "-o", str(out), str(svg_path)],
        ["magick", "-density", "200", str(svg_path), str(out)],
    ]
    if sys.platform != "win32":  # convert.exe on Windows is a disk tool
        commands.append(["convert", "-density", "200", str(svg_path), str(out)])
    if sys.platform == "darwin":
        commands.append(["sips", "-s", "format", "png", str(svg_path), "--out", str(out)])
    for command in commands:
        if not shutil.which(command[0]):
            continue
        try:
            subprocess.run(command, capture_output=True, timeout=60, check=False)
        except (subprocess.TimeoutExpired, OSError):
            continue
        if out.is_file() and out.stat().st_size > 0:
            return out
    return None


def download_figures(
    article: arxiv_html.ParsedArticle, report_dir: Path, max_figures: int, errors: list[str]
) -> list[dict[str, Any]]:
    figures_dir = report_dir / "figures"
    if figures_dir.is_dir():
        for old in figures_dir.glob("figure_*"):
            if old.is_file():
                old.unlink()
    downloaded: list[dict[str, Any]] = []
    for raw in article.figures:
        if len(downloaded) >= max_figures:
            break
        ext = _image_ext(raw.src_url)
        rel = f"figures/figure_{raw.number}.{ext}"
        try:
            body, _ = http_get(raw.src_url, timeout=60, retries=1)
        except (urllib.error.URLError, OSError, PpagentError) as exc:
            errors.append(f"figure {raw.number}: {describe_http_error(exc)}")
            continue
        figures_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / rel).write_bytes(body)
        preview = make_preview(report_dir / rel) if ext == "svg" else None
        downloaded.append(
            {
                "file": rel,
                "preview": f"figures/{preview.name}" if preview else "",
                "group": raw.group,
                "caption": raw.caption,
                "paper_section": raw.section_title,
                "section_hint": arxiv_html.map_section(raw.section_title, raw.caption),
                "format": ext,
                "bytes": len(body),
                "src": raw.src_url,
            }
        )
    return downloaded


def finalize_markdown(markdown: str, figures: list[dict[str, Any]]) -> str:
    by_group: dict[int, list[str]] = {}
    for fig in figures:
        by_group.setdefault(fig["group"], []).append(fig["file"])

    def replace(match: re.Match) -> str:
        files = by_group.get(int(match.group(1)))
        return f"[FIGURE {', '.join(files)}]" if files else "[FIGURE not downloaded]"

    return arxiv_html.FIGURE_MARKER_RE.sub(replace, markdown)


def save_pdf(paper_id: str, version: str, report_dir: Path) -> Path:
    body, _ = http_get(f"https://arxiv.org/pdf/{paper_id}{version}", timeout=120)
    path = report_dir / "paper.pdf"
    path.write_bytes(body)
    return path


def pdf_fallback(paper_id: str, version: str, report_dir: Path, abstract: str, errors: list[str]) -> tuple[str, str]:
    """Download the PDF; extract text with pdftotext when available.

    Returns (content_source, markdown).
    """
    url = f"https://arxiv.org/pdf/{paper_id}{version}"
    try:
        body, _ = http_get(url, timeout=120)
    except (urllib.error.URLError, OSError, PpagentError) as exc:
        errors.append(f"pdf: {describe_http_error(exc)}")
        note = "Full text unavailable (no HTML, PDF download failed). Only the abstract is available."
        return "abstract-only", f"<!-- ppagent: {note} -->\n\n## Abstract\n\n{abstract}\n"
    (report_dir / "paper.pdf").write_bytes(body)
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        proc = subprocess.run(
            [pdftotext, "-enc", "UTF-8", str(report_dir / "paper.pdf"), "-"],
            capture_output=True,
            check=False,
        )
        text = proc.stdout.decode("utf-8", errors="replace")
        if proc.returncode == 0 and len(text) > MIN_ARTICLE_CHARS:
            note = (
                "Text extracted from paper.pdf with pdftotext: equations and tables may be "
                "garbled, and figures are not marked. Check paper.pdf when in doubt."
            )
            return "pdf-text", f"<!-- ppagent: {note} -->\n\n{text}"
    note = (
        "No HTML rendering exists for this paper. The PDF is saved as paper.pdf: read it "
        "directly (most agents can read PDFs), or install poppler's pdftotext and rerun."
    )
    return "pdf", f"<!-- ppagent: {note} -->\n\n## Abstract\n\n{abstract}\n"


# ---------------------------------------------------------------------------
# Status + summary
# ---------------------------------------------------------------------------


def report_status(report_dir: Path) -> str:
    if (report_dir / "report.html").is_file():
        return "done"
    if (report_dir / "analysis.md").is_file():
        return "draft"
    return "fetched"


STATUS_TEXT = {
    "new": "new: paper fetched, no analysis yet",
    "fetched": "fetched earlier: paper.md is ready, no analysis.md yet",
    "draft": "analysis.md exists but is not rendered: continue it or rerun render_report.py",
    "done": "a finished report already exists: ask the user before regenerating it",
}


def print_summary(report_dir: Path, paper: dict[str, Any], status: str, settings: dict[str, Any], errors: list[str]) -> None:
    content = paper.get("content", {})
    md_path = report_dir / "paper.md"
    markdown = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    authors = paper.get("authors") or []
    author_text = ", ".join(authors[:6]) + (f", … ({len(authors)} authors)" if len(authors) > 6 else "")
    links = paper.get("links", {})
    print("ppagent fetch_paper: OK")
    print(f"Report dir : {report_dir}")
    print(f"Paper      : arXiv:{paper['id']} · {paper.get('title', '')}")
    print(f"Authors    : {author_text or 'unknown'}")
    print(f"Published  : {paper.get('published') or 'unknown'} · {paper.get('primary_category') or 'n/a'}")
    extras = [f"{label}: {links[key]}" for key, label in (("code", "code"), ("project", "project page")) if links.get(key)]
    if extras:
        print(f"Links      : {' · '.join(extras)} (from Hugging Face; check they are official before citing)")
    if paper.get("comment"):
        print(f"Comment    : {truncate(paper['comment'], 160)}")
    chars = len(markdown)
    print(
        f"Content    : paper.md from {content.get('source', 'n/a')} "
        f"({chars:,} chars, ~{chars // 4:,} tokens, {markdown.count(chr(10)) + 1:,} lines)"
    )
    if content.get("source") in ("pdf", "abstract-only"):
        print("             NOTE: no full text in paper.md; read paper.pdf directly if it exists.")
    if content.get("conversion_errors"):
        print(
            f"             NOTE: the HTML conversion reported {content['conversion_errors']} error(s); something "
            "may be missing. If paper.md looks incomplete, rerun with --pdf and check paper.pdf."
        )
    if (report_dir / "paper.pdf").is_file():
        print("PDF        : paper.pdf")
    print(f"Status     : {STATUS_TEXT.get(status, status)}")
    deep_types = ",".join(settings.get("deep_read_types") or [])
    print(
        f"Settings   : language={settings.get('language')} · mode={settings.get('mode')} · "
        f"deep_read_types={deep_types}"
    )
    if errors:
        print("Warnings   : " + "; ".join(errors))
    heads = arxiv_html.outline(markdown)
    if heads:
        print("\nOutline of paper.md (line: heading)")
        for line_no, heading in heads:
            print(f"  {line_no:>5}  {truncate(heading, 100)}")
    figures = paper.get("figures") or []
    if figures:
        print(f"\nFigures in figures/ ({len(figures)}; view the ones you plan to use)")
        group_sizes: dict[int, int] = {}
        for fig in figures:
            group_sizes[fig.get("group", 0)] = group_sizes.get(fig.get("group", 0), 0) + 1
        seen: dict[int, int] = {}
        for fig in figures:
            group = fig.get("group", 0)
            seen[group] = seen.get(group, 0) + 1
            panel = f"(panel {seen[group]} of {group_sizes[group]}) " if group_sizes[group] > 1 else ""
            note = ""
            if fig.get("preview"):
                note = f" (vector; view {fig['preview']})"
            elif fig.get("format") == "svg":
                note = " (SVG; you may not be able to view it, rely on the caption)"
            print(f"  {fig['file']:<24} [{fig['section_hint']}] {panel}{truncate(fig['caption'], 110)}{note}")
    elif content.get("source") in ("arxiv-html", "ar5iv"):
        print("\nFigures    : none extracted (the HTML has no raster figures)")
    print(
        "\nNext: read paper.md, classify the paper, write analysis.md in the report dir, "
        "then run render_report.py on the report dir."
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paper", help="arXiv id or URL")
    parser.add_argument("--out", help="output root (default: output_dir setting, 'paper-reports')")
    parser.add_argument("--max-figures", type=int, help="max figure images to download (default 12)")
    parser.add_argument("--refresh", action="store_true", help="refetch even if the paper was fetched before")
    parser.add_argument("--pdf", action="store_true", help="also save the PDF as paper.pdf (for content the HTML lost)")
    parser.add_argument("--json", action="store_true", help="print paper.json instead of the summary")
    args = parser.parse_args()

    settings, _ = load_settings()
    root = output_root(settings, args.out)
    ensure_outside_plugin(root)
    paper_id, version = parse_paper_ref(args.paper)
    version = version or ""
    max_figures = args.max_figures if args.max_figures is not None else int(settings.get("max_figures", 12))

    existing = find_report_dir(root, paper_id)
    if existing and (existing / "paper.json").is_file() and not args.refresh:
        paper = json.loads((existing / "paper.json").read_text(encoding="utf-8"))
        reuse_errors: list[str] = []
        if args.pdf and not (existing / "paper.pdf").is_file():
            try:
                save_pdf(paper_id, version, existing)
            except (urllib.error.URLError, OSError, PpagentError) as exc:
                reuse_errors.append(f"pdf: {describe_http_error(exc)}")
        if (existing / "paper.md").is_file():
            status = report_status(existing)
            if args.json:
                print(json.dumps({"report_dir": str(existing), "status": status, **paper}, indent=2, ensure_ascii=False))
            else:
                print_summary(existing, paper, status, settings, reuse_errors)
            return 0

    errors: list[str] = []
    meta: dict[str, Any] = {}
    try:
        meta = fetch_arxiv_meta(paper_id)
    except PpagentError as exc:
        errors.append(str(exc))
    except (urllib.error.URLError, OSError, ET.ParseError) as exc:
        errors.append(f"arXiv API: {describe_http_error(exc)}")
    hf: Optional[dict[str, Any]] = None
    try:
        hf = fetch_hf_meta(paper_id)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        errors.append(f"Hugging Face: {describe_http_error(exc)}")

    article_result = fetch_article(paper_id, version, errors)
    if not meta and not hf and not article_result:
        raise PpagentError(
            f"could not fetch arXiv:{paper_id} from any source ({'; '.join(errors)}). "
            "Check the id, and allow network access if your agent sandboxes commands."
        )

    title = meta.get("title") or (hf or {}).get("title") or (article_result[0].title if article_result else "") or paper_id
    published = meta.get("published") or (hf or {}).get("published") or ""
    published_dt = parse_date(published) or id_month(paper_id)
    report_dir = existing or root / safe_dirname(title, published_dt)
    report_dir.mkdir(parents=True, exist_ok=True)

    figures: list[dict[str, Any]] = []
    if article_result:
        article, source, source_url = article_result
        figures = download_figures(article, report_dir, max_figures, errors)
        body = finalize_markdown(article.markdown, figures)
        header = (
            f"<!-- ppagent: full text of arXiv:{paper_id} from {source_url} ({source}). "
            "Figures appear as [FIGURE file(s)] followed by their caption. -->\n\n"
        )
        (report_dir / "paper.md").write_text(header + body, encoding="utf-8")
        content = {"source": source, "url": source_url, "conversion_errors": article.conversion_errors}
        if args.pdf:
            try:
                save_pdf(paper_id, version, report_dir)
            except (urllib.error.URLError, OSError, PpagentError) as exc:
                errors.append(f"pdf: {describe_http_error(exc)}")
    else:
        source, text = pdf_fallback(paper_id, version, report_dir, meta.get("abstract", ""), errors)
        (report_dir / "paper.md").write_text(text, encoding="utf-8")
        content = {"source": source, "url": f"https://arxiv.org/pdf/{paper_id}{version}"}

    links = {
        "arxiv": f"https://arxiv.org/abs/{paper_id}",
        "pdf": f"https://arxiv.org/pdf/{paper_id}",
        "html": f"https://arxiv.org/html/{paper_id}",
        "hf": f"https://huggingface.co/papers/{paper_id}",
    }
    if hf and hf.get("github_repo"):
        links["code"] = hf["github_repo"]
    if hf and hf.get("project_page"):
        links["project"] = hf["project_page"]

    paper = {
        "id": paper_id,
        "version": version or meta.get("latest_version", ""),
        "title": title,
        "authors": meta.get("authors") or (hf or {}).get("authors") or [],
        "published": published,
        "updated": meta.get("updated", ""),
        "abstract": meta.get("abstract", ""),
        "primary_category": meta.get("primary_category", ""),
        "categories": meta.get("categories", []),
        "comment": meta.get("comment", ""),
        "journal_ref": meta.get("journal_ref", ""),
        "doi": meta.get("doi", ""),
        "links": links,
        "huggingface": {k: v for k, v in (hf or {}).items() if k in ("upvotes", "github_stars", "ai_summary", "ai_keywords")},
        "content": content,
        "figures": figures,
        "fetched_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    }
    write_json(report_dir / "paper.json", paper)
    status = "new" if not existing else report_status(report_dir)
    if args.json:
        print(json.dumps({"report_dir": str(report_dir), "status": status, **paper}, indent=2, ensure_ascii=False))
    else:
        print_summary(report_dir, paper, status, settings, errors)
    return 0


if __name__ == "__main__":
    run_main(main)
