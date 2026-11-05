"""Parse arXiv's HTML rendering (LaTeXML) into Markdown plus figure records.

arXiv serves most papers submitted since late 2023 at ``https://arxiv.org/html/<id>``,
and ar5iv (``https://ar5iv.labs.arxiv.org/html/<id>``) renders many older papers
with the same LaTeXML markup. This module turns that markup into Markdown an agent
can read:

- LaTeX is recovered from each ``<math>`` element (``alttext`` or the TeX
  annotation) and emitted as ``$...$`` / ``$$...$$``.
- Data tables (``<figure class="ltx_table">``) are kept as pipe-separated rows,
  so result numbers survive.
- Image figures are recorded as :class:`RawFigure` entries and replaced in the
  text by a ``[[ppagent-figure-group:N]]`` marker followed by the caption;
  ``fetch_paper.py`` swaps each marker for the downloaded file names.
- The bibliography is kept, because cited titles and arXiv ids help the agent
  resolve related work.

Standard library only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Optional
from urllib.parse import urljoin

# Report sections a figure most likely illustrates, used as a hint for the agent.
FIGURE_SECTIONS: tuple[str, ...] = ("method", "evaluation", "benchmarks", "previous_works")

# (keyword in the paper's section title or the caption) -> report section.
# The first matching row wins; the section title is checked before the caption.
_SECTION_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("previous work", "previous_works"),
    ("related", "previous_works"),
    ("prior", "previous_works"),
    ("benchmark", "benchmarks"),
    ("dataset", "benchmarks"),
    ("setup", "benchmarks"),
    ("eval", "evaluation"),
    ("result", "evaluation"),
    ("experiment", "evaluation"),
    ("finding", "evaluation"),
    ("analysis", "evaluation"),
    ("intro", "method"),
    ("method", "method"),
    ("approach", "method"),
    ("framework", "method"),
    ("model", "method"),
    ("architecture", "method"),
    ("preliminar", "method"),
)

# Leading section numbers such as "3 ", "3.4 " or appendix "A.2 ".
_NUMERIC_PREFIX_RE = re.compile(r"^\s*(?:\d+|[A-Z]\.\d+)(?:\.\d+)*\s+")

_IMAGE_EXT_RE = re.compile(r"\.(png|jpe?g|gif|webp|svg)(?:[?#].*)?$", re.IGNORECASE)

FIGURE_MARKER_RE = re.compile(r"\[\[ppagent-figure-group:(\d+)\]\]")

_HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")
# Elements whose whole subtree is dropped.
_SKIP_TAGS = ("script", "style", "noscript", "nav", "button")
_VOID_TAGS = frozenset(
    ("area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
     "source", "track", "wbr")
)
# Classes whose subtree is dropped wherever they appear.
_SKIP_CLASSES = (
    "ltx_page_header",
    "ltx_page_footer",
    "ltx_page_logo",
    "ltx_ERROR",  # undefined LaTeX macros rendered as text
    "ltx_note_mark",  # footnote numbers; the note body is kept inline
    "ltx_tag_note",
)
# Footnote bodies are noise inside headings and captions (kept in body text).
_NOTE_CLASS = "ltx_note_outer"
# Images smaller than this (largest side, in px) are icons, not figures.
_MIN_FIGURE_PX = 48

_ARTICLE_OPEN_RE = re.compile(r"<article\b[^>]*>", re.IGNORECASE)
_ARTICLE_TAG_RE = re.compile(r"<(/?)article\b[^>]*>", re.IGNORECASE)
_BASE_HREF_RE = re.compile(r"<base\b[^>]*\bhref=[\"']([^\"']+)[\"']", re.IGNORECASE)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def normalize_section_title(title: str) -> str:
    """Lowercase, strip the leading section number and surrounding whitespace."""
    return _NUMERIC_PREFIX_RE.sub("", title).strip().lower()


def map_section(paper_section_title: str, caption: str) -> str:
    """Map a figure to the report section it most likely illustrates.

    The paper section the figure appears in is the primary signal; caption
    keywords break ties when the title is generic. Defaults to ``"method"``.
    """
    for haystack in (normalize_section_title(paper_section_title), (caption or "").lower()):
        for keyword, target in _SECTION_KEYWORDS:
            if keyword in haystack:
                return target
    return "method"


@dataclass
class RawFigure:
    """One figure image found in the HTML, before download."""

    number: int  # 1-based image index in document order (figures/figure_<number>.<ext>)
    group: int  # 1-based index of the <figure> it belongs to (images can share a caption)
    caption: str
    src_url: str
    section_title: str


@dataclass
class ParsedArticle:
    markdown: str  # contains [[ppagent-figure-group:N]] markers
    figures: list[RawFigure]
    title: str
    conversion_errors: int = 0  # LaTeXML ltx_ERROR marks: content may be missing


@dataclass
class _Frame:
    """A <figure> being accumulated (they nest for sub-figures)."""

    imgs: list[str] = field(default_factory=list)
    caption: list[str] = field(default_factory=list)
    body: list[str] = field(default_factory=list)
    subcaptions: list[str] = field(default_factory=list)
    caption_depth: int = 0


def _clean_inline(text: str) -> str:
    return " ".join(text.split())


def _img_is_skippable(src: str, attrs: dict[str, Optional[str]]) -> bool:
    if not src or src.startswith("data:"):
        return True
    if src.startswith("/static/") or "static.arxiv.org" in src:
        return True  # arXiv chrome
    sizes = []
    for key in ("width", "height"):
        value = attrs.get(key) or ""
        if value.isdigit():
            sizes.append(int(value))
    if len(sizes) == 2 and max(sizes) < _MIN_FIGURE_PX:
        return True
    return False


def extract_article(html: str) -> str:
    """Inner HTML of the first <article> (the paper itself), else the whole page."""
    open_match = _ARTICLE_OPEN_RE.search(html)
    if not open_match:
        return html
    start = pos = open_match.end()
    depth = 1
    while depth > 0:
        match = _ARTICLE_TAG_RE.search(html, pos)
        if not match:
            return html[start:]
        if match.group(1) == "/":
            depth -= 1
            if depth == 0:
                return html[start : match.start()]
        else:
            depth += 1
        pos = match.end()
    return html[start:]


class ArxivHtmlParser(HTMLParser):
    """Single pass over LaTeXML HTML producing Markdown and raw figures.

    Keeps a stack of open elements with a *role* each, because LaTeXML renders
    the same structure in different ways (a resized table is a tree of
    ``<span class="ltx_tabular|ltx_tr|ltx_td">`` instead of ``<table>``), and a
    closing ``</span>`` only makes sense once we know what it closes.
    """

    def __init__(self, page_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = page_url
        self.title = ""
        self.figures: list[RawFigure] = []
        self.conversion_errors = 0
        self.current_section = ""
        self._main: list[str] = []
        self._stack: list[tuple[str, Optional[str]]] = []
        self._skipping = 0
        self._heading: Optional[list[str]] = None
        self._heading_level = 0
        self._heading_is_title = False
        self._frames: list[_Frame] = []
        self._tables: list[str] = []  # "data" or "eqn"
        self._inline = 0  # >0 inside bibliography items and footnote bodies
        # LaTeXML draws TikZ pictures and tcolorbox panels (often prompts or worked
        # examples) as <svg>; their text lives in <foreignObject>. Keep that text and
        # drop the drawing commands.
        self._svg_depth = 0
        self._foreign_depth = 0
        self._pre_depth = 0
        self._anchors: list[tuple[Optional[str], list[str], int]] = []
        self._math_depth = 0
        self._math_block = False
        self._math_tex: Optional[str] = None
        self._annotation: Optional[list[str]] = None
        self._next_number = 1
        self._next_group = 1

    # -- output routing ------------------------------------------------------

    def _sink(self) -> list[str]:
        if self._heading is not None:
            return self._heading
        if self._frames:
            frame = self._frames[-1]
            return frame.caption if frame.caption_depth > 0 else frame.body
        return self._main

    def _emit(self, text: str) -> None:
        self._sink().append(text)

    def _in_data_table(self) -> bool:
        return bool(self._tables) and self._tables[-1] == "data"

    def _collapsing(self) -> bool:
        """True where line structure must not leak (table cells, references, notes)."""
        if self._pre_depth:
            return False
        return self._inline > 0 or self._in_data_table()

    def _in_svg_drawing(self) -> bool:
        return self._svg_depth > 0 and self._foreign_depth == 0

    def _in_caption_or_heading(self) -> bool:
        return self._heading is not None or bool(self._frames and self._frames[-1].caption_depth)

    # -- element roles -------------------------------------------------------

    def _role_for(self, tag: str, classes: list[str], attrs: dict[str, Optional[str]]) -> Optional[str]:
        if self._skipping:
            return None
        if "ltx_ERROR" in classes:
            self.conversion_errors += 1
        if tag in _SKIP_TAGS or any(c in _SKIP_CLASSES for c in classes):
            return "skip"
        if _NOTE_CLASS in classes and self._in_caption_or_heading():
            return "skip"
        if self._math_depth:
            if tag == "annotation" and attrs.get("encoding") == "application/x-tex":
                return "tex"
            return None
        if tag == "svg":
            return "svg"
        if self._in_svg_drawing():
            return "foreign" if tag == "foreignobject" else None
        if tag == "math":
            return "math"
        if tag == "object":
            # arXiv embeds vector figures as <object type="image/svg+xml" data=...>;
            # anything inside is fallback content.
            return "object"
        if tag in _HEADING_TAGS:
            return "heading"
        if tag == "figure":
            return "figure"
        if tag == "figcaption":
            return "figcaption" if self._frames else None
        is_eqn = any(c.startswith(("ltx_eqn", "ltx_equation")) for c in classes)
        if tag == "table":
            return "table-eqn" if is_eqn else "table-data"
        if "ltx_tabular" in classes:
            return "table-data"
        if self._tables and (tag == "tr" or "ltx_tr" in classes):
            return "tr"
        if self._tables and (tag in ("td", "th") or "ltx_td" in classes or "ltx_th" in classes):
            return "td"
        if tag == "a":
            return "a"
        if tag == "p" or "ltx_p" in classes:
            return "p"
        if tag == "pre":
            return "pre"
        if tag == "li":
            return "bibitem" if "ltx_bibitem" in classes else "li"
        if "ltx_note_content" in classes:
            return "note"
        if tag in ("ul", "ol"):
            return "list"
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        d = dict(attrs)
        if tag in _VOID_TAGS:
            if not self._skipping and not self._math_depth:
                if tag == "img":
                    self._handle_img(d)
                elif tag == "br":
                    self._emit(" " if self._collapsing() else "\n")
            return
        classes = (d.get("class") or "").split()
        role = self._role_for(tag, classes, d)
        self._stack.append((tag, role))
        self._on_start(role, d, classes, tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS or not any(open_tag == tag for open_tag, _ in self._stack):
            return  # void or stray end tag
        while self._stack:
            open_tag, role = self._stack.pop()
            self._on_end(role)
            if open_tag == tag:
                break

    def handle_data(self, data: str) -> None:
        if self._skipping:
            return
        if self._math_depth:
            if self._annotation is not None:
                self._annotation.append(data)
            return
        if self._in_svg_drawing():
            return
        if self._collapsing():
            data = re.sub(r"\s+", " ", data)
        self._emit(data)

    def _on_start(self, role: Optional[str], d: dict[str, Optional[str]], classes: list[str], tag: str) -> None:
        if role is None:
            return
        if role == "skip":
            self._skipping += 1
        elif role == "svg":
            self._svg_depth += 1
        elif role == "foreign":
            self._foreign_depth += 1
            self._emit("\n\n")
        elif role == "pre":
            self._pre_depth += 1
            self._emit("\n\n```text\n")
        elif role == "object":
            data = d.get("data") or ""
            if (d.get("type") or "").startswith("image/") or _IMAGE_EXT_RE.search(data):
                self._handle_img({"src": data, "width": d.get("width"), "height": d.get("height")})
            self._skipping += 1
        elif role == "math":
            self._math_depth = 1
            self._math_block = d.get("display") == "block"
            self._math_tex = d.get("alttext")
        elif role == "tex":
            self._annotation = []
        elif role == "heading":
            self._heading = []
            self._heading_level = int(tag[1])
            self._heading_is_title = "ltx_title_document" in classes
        elif role == "figure":
            self._frames.append(_Frame())
        elif role == "figcaption":
            self._frames[-1].caption_depth += 1
        elif role in ("table-data", "table-eqn"):
            self._tables.append("data" if role == "table-data" else "eqn")
            self._emit("\n\n")
        elif role == "tr":
            self._emit("\n| " if self._tables[-1] == "data" else "\n")
        elif role == "a":
            sink = self._sink()
            self._anchors.append((d.get("href"), sink, len(sink)))
        elif role == "li":
            self._emit("\n- ")
        elif role == "bibitem":
            self._inline += 1
            self._emit("\n- ")
        elif role == "note":
            self._inline += 1
            self._emit(" [footnote: ")
        elif role == "list":
            self._emit("\n")

    def _on_end(self, role: Optional[str]) -> None:
        if role is None:
            return
        if role in ("skip", "object"):
            self._skipping -= 1
        elif role == "svg":
            self._svg_depth -= 1
        elif role == "foreign":
            self._foreign_depth -= 1
            self._emit("\n\n")
        elif role == "pre":
            self._pre_depth -= 1
            self._emit("\n```\n\n")
        elif role == "math":
            self._math_depth = 0
            self._emit_math()
        elif role == "tex":
            if self._annotation is not None:
                self._math_tex = "".join(self._annotation)
            self._annotation = None
        elif role == "heading":
            self._close_heading()
        elif role == "figure":
            self._close_figure()
        elif role == "figcaption":
            if self._frames and self._frames[-1].caption_depth:
                self._frames[-1].caption_depth -= 1
        elif role in ("table-data", "table-eqn"):
            if self._tables:
                self._tables.pop()
            self._emit("\n\n")
        elif role == "td":
            self._emit(" | " if self._in_data_table() else " ")
        elif role == "a":
            self._close_anchor()
        elif role == "p":
            self._emit(" " if self._collapsing() else "\n\n")
        elif role == "bibitem":
            self._inline -= 1
            self._emit("\n")
        elif role == "note":
            self._inline -= 1
            self._emit("] ")
        elif role == "list":
            self._emit("\n\n")

    # -- helpers -------------------------------------------------------------

    def _close_heading(self) -> None:
        raw = _clean_inline("".join(self._heading or []))
        self._heading = None
        if not raw:
            return
        if self._heading_is_title and not self.title:
            self.title = raw
        else:
            self.current_section = raw
        cleaned = _NUMERIC_PREFIX_RE.sub("", raw).strip() or raw
        self._emit("\n\n" + "#" * self._heading_level + " " + cleaned + "\n\n")

    def _close_anchor(self) -> None:
        if not self._anchors:
            return
        href, sink, start = self._anchors.pop()
        if href and re.match(r"https?://", href) and "arxiv.org/html/" not in href:
            text = "".join(sink[start:])
            if "http" not in text and href not in text:
                sink.append(f" ({href})")

    def _emit_math(self) -> None:
        tex = (self._math_tex or "").strip()
        self._math_tex = None
        if not tex:
            return
        if self._math_block and not self._in_caption_or_heading():
            self._emit(f"\n$${tex}$$\n")
        else:
            self._emit(f"${tex}$")

    def _handle_img(self, attrs: dict[str, Optional[str]]) -> None:
        src = attrs.get("src") or ""
        if _img_is_skippable(src, attrs):
            return
        absolute = urljoin(self.base_url, src)
        if self._frames:
            self._frames[-1].imgs.append(absolute)
        else:
            self._record_group([absolute], "")

    def _record_group(self, srcs: list[str], caption: str) -> None:
        group = self._next_group
        self._next_group += 1
        for src in srcs:
            self.figures.append(
                RawFigure(
                    number=self._next_number,
                    group=group,
                    caption=caption,
                    src_url=src,
                    section_title=self.current_section,
                )
            )
            self._next_number += 1
        self._emit(f"\n\n[[ppagent-figure-group:{group}]] {caption}\n\n")

    def _close_figure(self) -> None:
        if not self._frames:
            return
        frame = self._frames.pop()
        caption = _clean_inline("".join(frame.caption))
        body = "".join(frame.body)
        if self._frames:
            # A sub-figure: fold its images and caption into the parent figure.
            parent = self._frames[-1]
            parent.imgs.extend(frame.imgs)
            if caption and frame.imgs:
                parent.subcaptions.append(caption)
            elif caption:
                parent.body.append(f"\n\n{caption}\n\n")
            parent.body.append(body)
            parent.subcaptions.extend(frame.subcaptions)
            return
        if frame.subcaptions:
            panels = "; ".join(frame.subcaptions)
            caption = f"{caption} (panels: {panels})" if caption else f"(panels: {panels})"
        if frame.imgs:
            self._record_group(frame.imgs, caption)
            if len(body.strip()) > 40:
                self._emit(body)
        else:
            # Tables, algorithms and listings: keep their text in the document.
            self._emit(f"\n\n{caption}\n{body}\n\n" if caption else f"\n\n{body}\n\n")

    def markdown(self) -> str:
        text = "".join(self._main)
        lines = []
        in_code = False
        for line in text.split("\n"):
            if line.startswith("```"):
                in_code = not in_code
            if in_code:
                lines.append(line.rstrip())
                continue
            if line.startswith("|"):
                line = re.sub(r"[ \t]*\|[ \t]*", " | ", line).strip()
            elif line.startswith("- "):
                line = "- " + " ".join(line[2:].split())
            lines.append(line.rstrip())
        text = "\n".join(lines)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip() + "\n"


def parse_html(html: str, *, page_url: str) -> ParsedArticle:
    """Parse arXiv/ar5iv HTML into Markdown (with figure markers) and figures."""
    base_match = _BASE_HREF_RE.search(html)
    base_url = urljoin(page_url, base_match.group(1)) if base_match else page_url
    parser = ArxivHtmlParser(base_url)
    parser.feed(extract_article(html))
    parser.close()
    title = parser.title
    if not title:
        title_match = _TITLE_RE.search(html)
        if title_match:
            title = _clean_inline(re.sub(r"<[^>]+>", "", title_match.group(1)))
    return ParsedArticle(
        markdown=parser.markdown(),
        figures=parser.figures,
        title=title,
        conversion_errors=parser.conversion_errors,
    )


def outline(markdown: str, max_items: int = 60) -> list[tuple[int, str]]:
    """(line number, heading line) pairs for the Markdown's headings."""
    items: list[tuple[int, str]] = []
    for number, line in enumerate(markdown.splitlines(), start=1):
        if line.startswith("#"):
            items.append((number, line.strip()))
    if len(items) > max_items:
        # Keep the top levels when the outline is long.
        shallow = [item for item in items if item[1].startswith(("# ", "## ", "### "))]
        items = shallow[:max_items]
    return items
