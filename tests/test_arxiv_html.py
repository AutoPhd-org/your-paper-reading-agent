from __future__ import annotations

import pytest

from arxiv_html import FIGURE_MARKER_RE, map_section, outline, parse_html

PAGE = "https://arxiv.org/html/2501.00001v1"


def parse(body: str, head: str = ""):
    return parse_html(f"<html><head>{head}</head><body><article>{body}</article></body></html>", page_url=PAGE)


@pytest.mark.parametrize(
    ("section", "caption", "expected"),
    [
        ("1 Introduction", "", "method"),
        ("3.2 Our Approach", "", "method"),
        ("2 Preliminaries", "", "method"),
        ("4 Experiments", "", "evaluation"),
        ("5.1 Evaluation", "", "evaluation"),
        ("4 Experimental Setup", "", "benchmarks"),
        ("3 Datasets", "", "benchmarks"),
        ("7 Related Work", "", "previous_works"),
        ("Conclusions", "", "method"),
        ("Discussion", "Figure 2: benchmark comparison", "benchmarks"),
        ("A.2 Results on Math", "", "evaluation"),
    ],
)
def test_map_section(section: str, caption: str, expected: str) -> None:
    assert map_section(section, caption) == expected


def test_title_headings_and_numbering() -> None:
    article = parse(
        "<h1 class='ltx_title ltx_title_document'>My Paper</h1>"
        "<h2 class='ltx_title'>1 Introduction</h2><p>Hello world.</p>"
        "<h3 class='ltx_title'>A.1 Details</h3><p>More.</p>"
    )
    assert article.title == "My Paper"
    assert "# My Paper" in article.markdown
    assert "## Introduction" in article.markdown
    assert "### Details" in article.markdown
    assert article.figures == []


def test_figure_records_caption_section_and_marker() -> None:
    article = parse(
        "<h2>3 Method</h2>"
        "<figure class='ltx_figure'><img src='2501.00001v1/x1.png' width='400' height='200'/>"
        "<figcaption>Figure 1: The pipeline.</figcaption></figure>"
    )
    [fig] = article.figures
    assert (fig.number, fig.group) == (1, 1)
    assert fig.caption == "Figure 1: The pipeline."
    assert fig.src_url == "https://arxiv.org/html/2501.00001v1/x1.png"
    assert fig.section_title == "3 Method"
    assert "[[ppagent-figure-group:1]] Figure 1: The pipeline." in article.markdown


def test_skips_chrome_inline_and_icon_images() -> None:
    article = parse(
        "<figure><img src='data:image/png;base64,iVBOR='/><figcaption>a</figcaption></figure>"
        "<figure><img src='/static/browse/logo.png'/><figcaption>b</figcaption></figure>"
        "<figure><img src='icon.png' width='16' height='16'/><figcaption>c</figcaption></figure>"
    )
    assert article.figures == []


def test_svg_object_figures_are_captured_once() -> None:
    article = parse(
        "<figure class='ltx_figure'>"
        "<object type='image/svg+xml' data='2501.00001v1/overview.svg' width='471' height='238'>"
        "<img src='2501.00001v1/fallback.png'/></object>"
        "<figcaption>Figure 1: Overview.</figcaption></figure>"
    )
    assert [f.src_url.rsplit("/", 1)[-1] for f in article.figures] == ["overview.svg"]


def test_subfigures_share_a_group_and_collect_panel_captions() -> None:
    article = parse(
        "<h2>4 Results</h2>"
        "<figure class='ltx_figure'>"
        "<figure class='ltx_figure ltx_figure_panel'><img src='x1.png'/><figcaption>(a) Accuracy.</figcaption></figure>"
        "<figure class='ltx_figure ltx_figure_panel'><img src='x2.png'/><figcaption>(b) Cost.</figcaption></figure>"
        "<figcaption>Figure 2: Results.</figcaption></figure>"
    )
    assert [f.number for f in article.figures] == [1, 2]
    assert {f.group for f in article.figures} == {1}
    caption = article.figures[0].caption
    assert caption.startswith("Figure 2: Results.")
    assert "(a) Accuracy." in caption and "(b) Cost." in caption
    assert len(FIGURE_MARKER_RE.findall(article.markdown)) == 1


def test_tables_inside_figures_stay_in_the_text() -> None:
    article = parse(
        "<figure class='ltx_table'><figcaption>Table 1: Main results.</figcaption>"
        "<table class='ltx_tabular'><tr><th>Method</th><th>Acc</th></tr>"
        "<tr><td>Base</td><td>31.0</td></tr></table></figure>"
    )
    assert article.figures == []
    assert "Table 1: Main results." in article.markdown
    assert "| Method | Acc |" in article.markdown
    assert "| Base | 31.0 |" in article.markdown


def test_span_based_tabular_from_resized_tables() -> None:
    article = parse(
        "<figure class='ltx_table'><figcaption>Table 2: Ablation.</figcaption>"
        "<div class='ltx_inline-block'><span class='ltx_tabular'>"
        "<span class='ltx_tr'><span class='ltx_td'><span class='ltx_p'>Model</span></span>"
        "<span class='ltx_td'>F1</span></span>"
        "<span class='ltx_tr'><span class='ltx_td'>Ours <math alttext='\\tau=0.6'></math></span>"
        "<span class='ltx_td'>40.7</span></span>"
        "</span></div></figure>"
    )
    assert "| Model | F1 |" in article.markdown
    assert "| Ours $\\tau=0.6$ | 40.7 |" in article.markdown


def test_math_from_annotation_and_alttext() -> None:
    article = parse(
        "<p>Loss <math><mi>L</mi><annotation encoding='application/x-tex'>L = -\\log p</annotation></math>.</p>"
        "<p>Also <math alttext='x_i'><mi>x</mi></math>.</p>"
        "<table class='ltx_equation ltx_eqn_table'><tr><td>"
        "<math display='block' alttext='X = f(Y)'></math></td><td>(1)</td></tr></table>"
    )
    md = article.markdown
    assert "$L = -\\log p$" in md
    assert "$x_i$" in md
    assert "$$X = f(Y)$$" in md
    assert "| " not in md  # equation tables are not data tables


def test_bibliography_is_kept_compact() -> None:
    article = parse(
        "<p>Body.</p><section class='ltx_bibliography'><h2>References</h2><ul class='ltx_biblist'>"
        "<li class='ltx_bibitem'><span class='ltx_bibblock'>A. Author.</span>\n"
        "<span class='ltx_bibblock'>A paper title.</span>\n<span class='ltx_bibblock'>arXiv:2305.18290, 2023.</span></li>"
        "</ul></section>"
    )
    assert "## References" in article.markdown
    assert "- A. Author. A paper title. arXiv:2305.18290, 2023." in article.markdown


def test_footnotes_inline_without_marks() -> None:
    article = parse(
        "<p>Prompts are given.<span class='ltx_note ltx_role_footnote'><sup class='ltx_note_mark'>1</sup>"
        "<span class='ltx_note_outer'><span class='ltx_note_content'><sup class='ltx_note_mark'>1</sup>"
        "<span class='ltx_tag ltx_tag_note'>1</span>See Appendix C.</span></span></span> Next.</p>"
    )
    assert "Prompts are given. [footnote: See Appendix C.]" in " ".join(article.markdown.split())
    assert "1" not in article.markdown


def test_drops_scripts_styles_nav_errors_and_page_chrome() -> None:
    html = (
        "<html><head><style>body{color:red}</style></head><body>"
        "<nav>Menu</nav><div class='modal'>Report issue</div>"
        "<article><script>track()</script><noscript>Enable JS</noscript>"
        "<span class='ltx_ERROR undefined'>\\reportnumber</span><p>Real content.</p></article>"
        "<footer>arXiv footer</footer></body></html>"
    )
    md = parse_html(html, page_url=PAGE).markdown
    assert md.strip() == "Real content."


def test_external_links_keep_their_url() -> None:
    article = parse(
        "<p>Code is <a class='ltx_href' href='https://github.com/org/repo'>here</a>. "
        "Also <a href='https://example.org/x'>https://example.org/x</a> and <a href='#S3'>Section 3</a>.</p>"
    )
    md = " ".join(article.markdown.split())
    assert "here (https://github.com/org/repo)" in md
    assert md.count("https://example.org/x") == 1
    assert "Section 3." in md


def test_base_href_and_title_fallback() -> None:
    html = (
        "<html><head><title>Fallback Title</title><base href='/html/2501.00001v2/'></head>"
        "<body><article><figure><img src='x1.png'/><figcaption>F</figcaption></figure></article></body></html>"
    )
    article = parse_html(html, page_url="https://arxiv.org/html/2501.00001")
    assert article.title == "Fallback Title"
    assert article.figures[0].src_url == "https://arxiv.org/html/2501.00001v2/x1.png"


def test_outline_lists_headings_with_line_numbers() -> None:
    md = "# Title\n\ntext\n\n## Intro\n\n#### Detail\n"
    assert outline(md) == [(1, "# Title"), (5, "## Intro"), (7, "#### Detail")]


def test_svg_panels_keep_foreign_object_text_and_drop_drawings() -> None:
    article = parse(
        "<p>Prompts follow.</p><div class='ltx_para'><svg class='ltx_picture'><g><path d='M 0 0'></path>"
        "<text>axis label</text><foreignObject><span class='ltx_p'>Verifier Prompt</span>"
        "<pre class='ltx_verbatim'>CRITIC = \"Is it correct?\"\n  - answer yes or no</pre></foreignObject></g></svg></div>"
        "<p>After.</p>"
    )
    md = article.markdown
    assert "Verifier Prompt" in md
    assert '```text\nCRITIC = "Is it correct?"\n  - answer yes or no\n```' in md
    assert "axis label" not in md and "M 0 0" not in md
    assert md.index("Prompts follow.") < md.index("Verifier Prompt") < md.index("After.")


def test_conversion_errors_are_counted() -> None:
    article = parse("<p>Text <span class='ltx_ERROR undefined'>\\foo</span> and "
                    "<span class='ltx_ERROR'>\\bar</span>.</p>")
    assert article.conversion_errors == 2
    assert "\\foo" not in article.markdown
