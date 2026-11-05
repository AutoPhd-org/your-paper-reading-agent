#!/usr/bin/env python3
"""Validate analysis.md and render report.md, report.html and report.json.

Usage:
  render_report.py REPORT_DIR [--check]

REPORT_DIR is a folder created by fetch_paper.py that now also holds the
agent-written analysis.md (YAML front matter + ``##`` sections). The script
prints every problem it finds. Errors (exit code 1) must be fixed; warnings
should be. With --check nothing is written.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

sys.dont_write_bytecode = True  # keep installed plugin folders clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ppagent_common import (  # noqa: E402
    ASSETS_DIR,
    MODES,
    PAPER_TYPES,
    VERSION,
    PpagentError,
    run_main,
    write_json,
)

TYPE_LABELS = {
    "method": "Method",
    "analysis": "Analysis",
    "empirical": "Empirical Study",
    "benchmark": "Benchmark",
    "survey": "Survey",
    "framework": "System / Framework",
    "position": "Position",
    "application": "Application",
}
MODE_LABELS = {"deep": "Deep read", "standard": "Standard report"}
KNOWN_KEYS = {
    "title",
    "paper_type",
    "mode",
    "tldr",
    "keywords",
    "affiliations",
    "code_url",
    "project_url",
    "blog_url",
    "language",
    "generator",
}

SEARCH_LINK_RE = re.compile(
    r"(google\.[a-z.]+/search|bing\.com/search|duckduckgo\.com/\?|scholar\.google\.[a-z.]+/scholar\?"
    r"|semanticscholar\.org/search|/search\?|/search/\?|[?&](q|query|search_query)=)",
    re.IGNORECASE,
)
ARXIV_ABS_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/([^\s)#?]+)", re.IGNORECASE)
VALID_ARXIV_ID_RE = re.compile(r"^(\d{4}\.\d{4,5}|[a-z][a-z-]*(\.[A-Z]{2})?/\d{7})(v\d+)?(\.pdf)?$")
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME)\b|XXXX\.XXXXX|\[Paper Title\]|<paper_id>|lorem ipsum", re.IGNORECASE)
LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|<img[^>]+src=[\"']([^\"']+)[\"']", re.IGNORECASE)
NOT_X_BUT_Y_RES = (
    re.compile(r"\b(?:is|are|was|were|does|do)n['’]t (?:just|merely|simply|only)\b", re.IGNORECASE),
    re.compile(r"\bnot (?:just|merely|simply|only)\b[^.;\n]{0,80}?\bbut\b", re.IGNORECASE),
    re.compile(r"\bnot (?:about|a|an|the)\b[^.;\n]{0,60}?[,;—–-]\s*(?:but|it['’]s|rather)\b", re.IGNORECASE),
    re.compile(r"\brather than (?:just|merely|simply)\b", re.IGNORECASE),
    re.compile(r"不是[^。；\n]{0,30}?而是"),
)
HYPE_RE = re.compile(
    r"\b(groundbreaking|revolutionary|game[- ]chang\w*|paradigm[- ]shift\w*|delv(?:e|es|ing) into|"
    r"tapestry|in the realm of|it['’]s worth noting|it is worth noting|unleash\w*)\b",
    re.IGNORECASE,
)


class Problems:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


# ---------------------------------------------------------------------------
# Front matter (a small, forgiving YAML subset)
# ---------------------------------------------------------------------------


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return str(json.loads(value))
        except json.JSONDecodeError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return re.sub(r"\s+#.*$", "", value)


def _flow_list(value: str) -> list[str]:
    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    inner = value.strip()[1:-1]
    items, current, quote = [], "", ""
    for char in inner:
        if quote:
            current += char
            if char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            current += char
        elif char == ",":
            items.append(current)
            current = ""
        else:
            current += char
    items.append(current)
    return [_unquote(item) for item in items if item.strip()]


def parse_front_matter(text: str, problems: Problems) -> tuple[dict[str, Any], str, int]:
    """Split ``text`` into (front matter dict, body, body start line)."""
    text = text.lstrip("\ufeff")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        problems.error("analysis.md must start with a front matter block: a '---' line, the fields, then '---'.")
        return {}, text, 1
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() in ("---", "..."))
    except StopIteration:
        problems.error("the front matter block is not closed with a '---' line.")
        return {}, text, 1
    data: dict[str, Any] = {}
    fm = lines[1:end]
    i = 0
    while i < len(fm):
        line = fm[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        match = re.match(r"^([A-Za-z_][\w-]*)\s*:(.*)$", line)
        if not match:
            problems.error(f"front matter line {i + 2}: cannot parse {line.strip()!r} (expected 'key: value').")
            i += 1
            continue
        key, rest = match.group(1).strip(), match.group(2).strip()
        i += 1
        if rest in ("|", "|-", "|+", ">", ">-", ">+"):
            block: list[str] = []
            while i < len(fm) and (not fm[i].strip() or fm[i][:1] in (" ", "\t")):
                block.append(fm[i].strip())
                i += 1
            joiner = "\n" if rest.startswith("|") else " "
            data[key] = joiner.join(block).strip()
        elif rest == "":
            items: list[str] = []
            while i < len(fm) and re.match(r"^\s*-\s+", fm[i]):
                items.append(_unquote(re.sub(r"^\s*-\s+", "", fm[i])))
                i += 1
            data[key] = items
        elif rest.startswith("["):
            while not rest.rstrip().endswith("]") and i < len(fm):
                rest += " " + fm[i].strip()
                i += 1
            data[key] = _flow_list(rest)
        else:
            data[key] = _unquote(rest)
    return data, "\n".join(lines[end + 1 :]), end + 2


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str) and value.strip():
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def validate_front_matter(fm: dict[str, Any], problems: Problems) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    paper_type = str(fm.get("paper_type", "")).strip().lower()
    if paper_type not in PAPER_TYPES:
        problems.error(f"front matter 'paper_type' must be one of {', '.join(PAPER_TYPES)} (got {paper_type or 'nothing'!r}).")
    meta["paper_type"] = paper_type
    mode = str(fm.get("mode", "")).strip().lower()
    if mode not in MODES:
        problems.error(f"front matter 'mode' must be 'deep' or 'standard' (got {mode or 'nothing'!r}).")
    meta["mode"] = mode
    tldr = str(fm.get("tldr", "")).strip()
    if not tldr:
        problems.error("front matter 'tldr' is required: two or three plain sentences.")
    elif LINK_RE.search(tldr) or "http" in tldr:
        problems.warn("the TL;DR contains a link; keep it plain text.")
    elif len(tldr) > 700:
        problems.warn(f"the TL;DR is {len(tldr)} characters; aim for two or three sentences.")
    meta["tldr"] = tldr
    meta["keywords"] = _as_list(fm.get("keywords"))
    if not meta["keywords"]:
        problems.warn("front matter 'keywords' is empty; list 5 to 8 key terms.")
    meta["affiliations"] = _as_list(fm.get("affiliations"))
    for key in ("code_url", "project_url", "blog_url"):
        value = str(fm.get(key, "") or "").strip()
        if value and not re.match(r"^https?://", value):
            problems.warn(f"front matter '{key}' should be a full http(s) URL (got {value!r}); ignored.")
            value = ""
        meta[key] = value
    for key in ("title", "language", "generator"):
        meta[key] = str(fm.get(key, "") or "").strip()
    unknown = sorted(set(fm) - KNOWN_KEYS)
    if unknown:
        problems.warn(f"unknown front matter keys ignored: {', '.join(unknown)}.")
    return meta


# ---------------------------------------------------------------------------
# Body
# ---------------------------------------------------------------------------


def split_sections(body: str) -> tuple[str, list[dict[str, str]]]:
    """Split the body on level-2 headings outside fenced code."""
    preamble: list[str] = []
    sections: list[dict[str, str]] = []
    fence = ""
    for line in body.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            fence = "" if fence == marker else (fence or marker)
        if not fence and line.startswith("## "):
            sections.append({"title": line[3:].strip(), "markdown": ""})
            continue
        if sections:
            sections[-1]["markdown"] += line + "\n"
        else:
            preamble.append(line)
    for section in sections:
        section["markdown"] = section["markdown"].strip("\n") + "\n"
    return "\n".join(preamble).strip(), sections


def _strip_code(text: str) -> str:
    text = re.sub(r"```.*?```|~~~.*?~~~", "", text, flags=re.DOTALL)
    return re.sub(r"`[^`\n]*`", "", text)


def _line_of(text: str, index: int, offset: int) -> int:
    return text.count("\n", 0, index) + offset


def lint_body(body: str, body_line: int, meta: dict[str, Any], report_dir: Path, problems: Problems) -> list[str]:
    """Check links, figures and style. Returns the local figure paths used."""
    used: list[str] = []
    for match in IMAGE_RE.finditer(body):
        target = match.group(2) or match.group(3) or ""
        if re.match(r"^(https?:|data:)", target):
            continue
        line = _line_of(body, match.start(), body_line)
        path = (report_dir / target).resolve()
        try:
            path.relative_to(report_dir.resolve())
        except ValueError:
            problems.error(f"line {line}: image {target!r} points outside the report folder; use figures/... paths.")
            continue
        if not path.is_file():
            problems.error(f"line {line}: image {target!r} does not exist in the report folder.")
            continue
        if target.endswith(".preview.png"):
            problems.warn(f"line {line}: {target!r} is a low-resolution preview; embed the .svg original instead.")
        used.append(target)

    prose = _strip_code(body)
    for match in LINK_RE.finditer(prose):
        url = match.group(2)
        line = _line_of(prose, match.start(), body_line)
        if not re.match(r"^(https?://|#|mailto:)", url) and not (report_dir / url).exists():
            problems.warn(f"line ~{line}: link target {url!r} is not a URL or a file in the report folder.")
            continue
        if SEARCH_LINK_RE.search(url):
            problems.warn(f"line ~{line}: {url} is a search link. Link the entity's real page, or drop the link.")
        arxiv = ARXIV_ABS_RE.search(url)
        if arxiv and not VALID_ARXIV_ID_RE.match(arxiv.group(1)):
            problems.warn(f"line ~{line}: {url} does not contain a valid arXiv id.")
        host = urlparse(url).netloc
        if host and "." not in host:
            problems.warn(f"line ~{line}: {url} has an invalid host.")

    for match in PLACEHOLDER_RE.finditer(prose):
        problems.warn(f"line ~{_line_of(prose, match.start(), body_line)}: placeholder text {match.group(0)!r}.")
    if prose.count("$$") % 2:
        problems.warn("odd number of '$$' delimiters: a display equation is not closed.")
    if re.search(r"\\\(|\\\[", prose):
        problems.warn(r"use $...$ and $$...$$ for math instead of \( \) and \[ \].")

    if meta.get("mode") == "deep":
        # Style rules apply to the report's own prose, not to cited titles in link labels.
        prose = LINK_RE.sub(lambda m: "\n" * m.group(0).count("\n"), prose)
        words = max(1, len(re.findall(r"\w+", prose)))
        dashes = prose.count("—") + prose.count(" – ")
        if dashes and dashes * 1000 / words > 2:
            problems.warn(
                f"{dashes} em dashes in {words} words; the deep-read voice asks for few dashes. "
                "Rewrite most of them with commas, colons, parentheses or new sentences."
            )
        for pattern in NOT_X_BUT_Y_RES:
            for match in pattern.finditer(prose):
                line = _line_of(prose, match.start(), body_line)
                problems.warn(f"line ~{line}: '{match.group(0)}' reads like the 'not X but Y' pattern; state the point directly.")
        for match in HYPE_RE.finditer(prose):
            line = _line_of(prose, match.start(), body_line)
            problems.warn(f"line ~{line}: filler or hype phrase '{match.group(0)}'.")
    return used


def lint_sections(preamble: str, sections: list[dict[str, str]], meta: dict[str, Any], problems: Problems) -> None:
    if re.search(r"^# ", preamble, re.MULTILINE):
        problems.warn("drop the '# Title' line: the renderer adds the title, TL;DR and metadata itself.")
    if not sections:
        problems.error("analysis.md has no '## ' sections.")
        return
    for section in sections:
        if not section["markdown"].strip():
            problems.warn(f"section '{section['title']}' is empty.")
    if meta.get("mode") == "deep":
        numbers = {int(m.group(1)) for s in sections if (m := re.match(r"^(\d{1,2})[.)、]", s["title"]))}
        missing = [n for n in range(1, 13) if n not in numbers]
        if missing:
            problems.warn(f"deep-read sections missing or unnumbered: {', '.join(map(str, missing))} (expected '## 1.' to '## 12.').")
        if len(sections) < 13:
            problems.warn("deep-read reports end with a Related Papers section after section 12.")
    elif meta.get("mode") == "standard":
        if len(sections) < 6:
            problems.warn(f"standard reports have 6 sections (found {len(sections)}); see standard-report.md.")
        if not any(re.search(r"\*\*\[(HIGH|MEDIUM|LOW)\]\*\*", s["markdown"]) for s in sections):
            problems.warn("no '- **[HIGH]** ...' style findings found; the Critical Analysis needs severity-tagged findings.")


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def slugify(text: str, used: set[str]) -> str:
    base = re.sub(r"[^\w\s-]", "", text.lower(), flags=re.UNICODE).strip()
    base = re.sub(r"[\s_]+", "-", base) or "section"
    slug, n = base, 2
    while slug in used:
        slug = f"{base}-{n}"
        n += 1
    used.add(slug)
    return slug


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def build_markdown(paper: dict[str, Any], meta: dict[str, Any], preamble: str, sections: list[dict[str, str]], generated: str) -> str:
    links = paper.get("links", {})
    title = meta["title"] or paper.get("title", "")
    rows = [
        ("Paper", " · ".join(
            part for part in (
                f"[arXiv:{paper['id']}]({links.get('arxiv')})" if links.get("arxiv") else "",
                f"[PDF]({links['pdf']})" if links.get("pdf") else "",
                f"[Hugging Face]({links['hf']})" if links.get("hf") else "",
            ) if part
        )),
        ("Code", f"[{meta['code_url']}]({meta['code_url']})" if meta.get("code_url") else ""),
        ("Project", f"[{meta['project_url']}]({meta['project_url']})" if meta.get("project_url") else ""),
        ("Blog", f"[{meta['blog_url']}]({meta['blog_url']})" if meta.get("blog_url") else ""),
        ("Published", paper.get("published") or "unknown"),
        ("Authors", ", ".join(paper.get("authors") or []) or "unknown"),
        ("Affiliations", ", ".join(meta.get("affiliations") or [])),
        ("Keywords", ", ".join(meta.get("keywords") or [])),
        ("Paper type", f"{TYPE_LABELS.get(meta['paper_type'], meta['paper_type'])} · {MODE_LABELS.get(meta['mode'], meta['mode'])}"),
    ]
    out = [f"# {title}", "", f"> **TL;DR:** {meta['tldr']}", "", "| | |", "|---|---|"]
    out += [f"| **{label}** | {_md_cell(value)} |" for label, value in rows if value]
    out.append("")
    if preamble and not re.match(r"^# ", preamble):
        out += [preamble, ""]
    for section in sections:
        out += [f"## {section['title']}", "", section["markdown"].rstrip(), ""]
    footer = f"*Generated by ppagent {VERSION} ({MODE_LABELS.get(meta['mode'], meta['mode']).lower()}) on {generated}"
    footer += f" with {meta['generator']}.*" if meta.get("generator") else ".*"
    out += ["---", footer, ""]
    return "\n".join(out)


def _esc(text: str) -> str:
    return html.escape(text or "", quote=True)


def build_html(paper: dict[str, Any], meta: dict[str, Any], preamble: str, sections: list[dict[str, str]], generated: str) -> str:
    template = (ASSETS_DIR / "report-template.html").read_text(encoding="utf-8")
    links = paper.get("links", {})
    title = meta["title"] or paper.get("title", "")
    used: set[str] = set()
    toc, blocks = [], []
    if preamble and not re.match(r"^# ", preamble):
        blocks.append(f'<section class="report-section intro"><div class="md"><pre class="md-source">{_esc(preamble)}</pre></div></section>')
    for section in sections:
        slug = slugify(section["title"], used)
        toc.append(f'<a href="#{slug}">{_esc(section["title"])}</a>')
        blocks.append(
            f'<section class="report-section" id="{slug}">\n<h2>{_esc(section["title"])}</h2>\n'
            f'<div class="md"><pre class="md-source">{_esc(section["markdown"])}</pre></div>\n</section>'
        )
    buttons = []
    for label, url in (
        (f"arXiv:{paper['id']}", links.get("arxiv")),
        ("PDF", links.get("pdf")),
        ("Hugging Face", links.get("hf")),
        ("Code", meta.get("code_url")),
        ("Project", meta.get("project_url")),
        ("Blog", meta.get("blog_url")),
    ):
        if url:
            buttons.append(f'<a class="link-btn" href="{_esc(url)}" target="_blank" rel="noopener">{_esc(label)}</a>')
    chips = "".join(f'<span class="chip">{_esc(k)}</span>' for k in meta.get("keywords") or [])
    authors = paper.get("authors") or []
    category = paper.get("primary_category") or ""
    meta_line = " · ".join(part for part in (f"Published {paper.get('published')}" if paper.get("published") else "", category) if part)
    footer = f"Generated by ppagent {VERSION} on {generated}" + (f" with {meta['generator']}" if meta.get("generator") else "")
    values = {
        "LANG": _esc(_lang_code(meta.get("language", ""))),
        "TITLE": _esc(title),
        "DESCRIPTION": _esc(meta["tldr"][:300]),
        "TYPE": _esc(TYPE_LABELS.get(meta["paper_type"], meta["paper_type"])),
        "MODE": _esc(MODE_LABELS.get(meta["mode"], meta["mode"])),
        "MODE_KEY": _esc(meta["mode"]),
        "AUTHORS": _esc(", ".join(authors)),
        "AFFILIATIONS": _esc(" · ".join(meta.get("affiliations") or [])),
        "META_LINE": _esc(meta_line),
        "LINK_BUTTONS": "".join(buttons),
        "KEYWORDS": chips,
        "TLDR": _esc(meta["tldr"]),
        "TOC": "\n".join(toc),
        "SECTIONS": "\n".join(blocks),
        "FOOTER": _esc(footer),
    }
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values.get(m.group(1), m.group(0)), template)


def _lang_code(language: str) -> str:
    table = {
        "english": "en", "chinese": "zh", "中文": "zh", "简体中文": "zh-Hans", "繁體中文": "zh-Hant",
        "japanese": "ja", "日本語": "ja", "korean": "ko", "한국어": "ko", "french": "fr", "français": "fr",
        "german": "de", "deutsch": "de", "spanish": "es", "español": "es", "russian": "ru", "portuguese": "pt",
    }
    return table.get(language.strip().lower(), "en")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report_dir", help="report folder created by fetch_paper.py")
    parser.add_argument("--check", action="store_true", help="validate only, write nothing")
    args = parser.parse_args()

    report_dir = Path(args.report_dir).expanduser().resolve()
    paper_path, analysis_path = report_dir / "paper.json", report_dir / "analysis.md"
    if not paper_path.is_file():
        raise PpagentError(f"{paper_path} not found. Run fetch_paper.py first and pass the report dir it printed.")
    if not analysis_path.is_file():
        raise PpagentError(f"{analysis_path} not found. Write the analysis first (see SKILL.md).")
    paper = json.loads(paper_path.read_text(encoding="utf-8"))
    problems = Problems()
    front, body, body_line = parse_front_matter(analysis_path.read_text(encoding="utf-8"), problems)
    meta = validate_front_matter(front, problems) if front else {}
    if meta:
        preamble, sections = split_sections(body)
        lint_sections(preamble, sections, meta, problems)
        used_figures = lint_body(body, body_line, meta, report_dir, problems)

    for message in problems.errors:
        print(f"ERROR   {message}")
    for message in problems.warnings:
        print(f"WARNING {message}")
    if problems.errors:
        print(f"\n{len(problems.errors)} error(s): fix analysis.md and rerun.")
        return 1
    if args.check:
        print(f"OK: analysis.md passes ({len(problems.warnings)} warning(s)).")
        return 0

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    (report_dir / "report.md").write_text(build_markdown(paper, meta, preamble, sections, generated), encoding="utf-8")
    (report_dir / "report.html").write_text(build_html(paper, meta, preamble, sections, generated), encoding="utf-8")
    write_json(
        report_dir / "report.json",
        {
            "id": paper.get("id"),
            "title": meta["title"] or paper.get("title"),
            "authors": paper.get("authors", []),
            "published": paper.get("published", ""),
            "primary_category": paper.get("primary_category", ""),
            "paper_type": meta["paper_type"],
            "mode": meta["mode"],
            "tldr": meta["tldr"],
            "keywords": meta["keywords"],
            "affiliations": meta["affiliations"],
            "language": meta["language"],
            "generator": meta["generator"],
            "links": {**paper.get("links", {}), **{k[:-4]: meta[k] for k in ("code_url", "project_url", "blog_url") if meta.get(k)}},
            "figures": sorted(set(used_figures)),
            "sections": [s["title"] for s in sections],
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "ppagent_version": VERSION,
        },
    )
    print(f"\nRendered {len(sections)} sections ({len(problems.warnings)} warning(s)):")
    for name in ("report.html", "report.md", "report.json"):
        print(f"  {report_dir / name}")
    return 0


if __name__ == "__main__":
    run_main(main)
