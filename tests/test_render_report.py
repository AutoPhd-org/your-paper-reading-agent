from __future__ import annotations

import json
from pathlib import Path

import pytest

import render_report
from conftest import run_script
from render_report import Problems, parse_front_matter, split_sections, validate_front_matter

FRONT = """---
paper_type: method
mode: {mode}
tldr: >
  The method improves accuracy from 31.0% to 44.1% on Knights and Knaves
  without labels.
keywords: [self-evolution, "DPO, offline", verifier]
affiliations:
  - Google Research
  - "Harvard University"
code_url: https://github.com/org/repo
generator: Test Agent (model-x)   # trailing comment
---
"""

DEEP_BODY = "\n".join(f"## {n}. Section {n}\n\nText for section {n} with $x_{n}$.\n" for n in range(1, 13))
DEEP_BODY += "\n## Related Papers\n\n- [DPO](https://arxiv.org/abs/2305.18290) (2305.18290): the objective.\n"

STANDARD_BODY = """## Previous Work & Limitations

### Key Prior Approaches
- **[DPO](https://arxiv.org/abs/2305.18290)**: offline preference optimization.

## Method

```python
## not a section
x = 1
```

![Figure 1: Overview.](figures/figure_1.png)

## Benchmarks

Knights and Knaves.

## Performance Evaluation

| Method | Acc |
|---|---|
| Base | 31.0 |

## Critical Analysis

Overall solid.

- **[HIGH]** Single model family.
- **[LOW]** Minor typo.

## Related Papers

- [DPO](https://arxiv.org/abs/2305.18290) (2305.18290): baseline objective.
"""


def make_report(root: Path, analysis: str) -> Path:
    report = root / "26-05-Test-Paper"
    (report / "figures").mkdir(parents=True)
    (report / "figures" / "figure_1.png").write_bytes(b"png")
    (report / "paper.json").write_text(json.dumps({
        "id": "2606.01075",
        "title": "Test Paper",
        "authors": ["A. Author", "B. Author"],
        "published": "2026-05-31",
        "primary_category": "cs.CL",
        "links": {"arxiv": "https://arxiv.org/abs/2606.01075", "pdf": "https://arxiv.org/pdf/2606.01075",
                  "hf": "https://huggingface.co/papers/2606.01075"},
    }))
    (report / "analysis.md").write_text(analysis)
    return report


def test_front_matter_subset() -> None:
    problems = Problems()
    data, body, line = parse_front_matter(FRONT.format(mode="deep") + "\n## 1. A\n", problems)
    assert problems.errors == []
    assert data["tldr"] == "The method improves accuracy from 31.0% to 44.1% on Knights and Knaves without labels."
    assert data["keywords"] == ["self-evolution", "DPO, offline", "verifier"]
    assert data["affiliations"] == ["Google Research", "Harvard University"]
    assert data["generator"] == "Test Agent (model-x)"
    assert data["code_url"] == "https://github.com/org/repo"
    assert body.strip() == "## 1. A"
    assert line == 14  # 1-based line of the first body line


def test_front_matter_errors() -> None:
    problems = Problems()
    parse_front_matter("## no front matter\n", problems)
    assert "must start with a front matter block" in problems.errors[0]
    problems = Problems()
    parse_front_matter("---\npaper_type: method\n", problems)
    assert "not closed" in problems.errors[0]


def test_validation() -> None:
    problems = Problems()
    meta = validate_front_matter({"paper_type": "novel", "mode": "quick", "keywords": "a, b", "blog_url": "not a url", "extra": 1}, problems)
    assert len(problems.errors) == 3  # type, mode, tldr
    assert meta["keywords"] == ["a", "b"]
    assert meta["blog_url"] == ""
    assert any("unknown front matter keys ignored: extra" in w for w in problems.warnings)


def test_split_sections_ignores_headings_in_code() -> None:
    preamble, sections = split_sections("intro\n\n## One\n\n```\n## code\n```\n\n## Two\ntext\n")
    assert preamble == "intro"
    assert [s["title"] for s in sections] == ["One", "Two"]
    assert "## code" in sections[0]["markdown"]


def test_render_standard_report(isolated_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    report = make_report(isolated_env, FRONT.format(mode="standard") + STANDARD_BODY)
    assert run_script(render_report, [str(report)], monkeypatch) == 0
    out = capsys.readouterr().out
    assert "ERROR" not in out and "WARNING" not in out, out

    md = (report / "report.md").read_text()
    assert md.startswith("# Test Paper\n\n> **TL;DR:** The method improves accuracy")
    assert "| **Code** | [https://github.com/org/repo](https://github.com/org/repo) |" in md
    assert "| **Paper type** | Method · Standard report |" in md
    assert "## Critical Analysis" in md and md.rstrip().endswith("with Test Agent (model-x).*")

    html = (report / "report.html").read_text()
    assert "{{" not in html
    assert "<title>Test Paper</title>" in html
    assert 'href="#critical-analysis"' in html
    assert "**[HIGH]** Single model family." in html  # raw Markdown, rendered client-side
    assert html.count('class="report-section"') == 6

    data = json.loads((report / "report.json").read_text())
    assert data["paper_type"] == "method" and data["mode"] == "standard"
    assert data["figures"] == ["figures/figure_1.png"]
    assert data["links"]["code"] == "https://github.com/org/repo"


def test_markdown_cannot_break_out_of_the_html_shell(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = DEEP_BODY.replace("Text for section 3", "</pre><script>alert(1)</script> Text for section 3")
    report = make_report(isolated_env, FRONT.format(mode="deep") + body)
    run_script(render_report, [str(report)], monkeypatch)
    html = (report / "report.html").read_text()
    assert "<script>alert(1)" not in html
    assert "&lt;/pre&gt;&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_lint_catches_problems(isolated_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    body = (
        "# Test Paper\n\n## 1. Problem\n\nSee [search](https://www.google.com/search?q=dpo) — and — this — that.\n"
        "It isn't just a test. 这不是测试而是检查。 A groundbreaking idea. TODO.\n\n"
        "![missing](figures/nope.png)\n\n## 2. Prior\n\nText.\n"
    )
    report = make_report(isolated_env, FRONT.format(mode="deep") + body)
    assert run_script(render_report, [str(report)], monkeypatch) == 1
    out = capsys.readouterr().out
    assert "ERROR   line 21: image 'figures/nope.png' does not exist" in out
    for needle in ("search link", "em dashes", "'isn't just'", "不是测试而是", "groundbreaking", "placeholder text 'TODO'",
                   "drop the '# Title' line", "deep-read sections missing or unnumbered: 3, 4"):
        assert needle in out, needle
    assert not (report / "report.html").exists()


def test_standard_report_needs_severity_tags(isolated_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    body = STANDARD_BODY.replace("**[HIGH]**", "HIGH:").replace("**[LOW]**", "LOW:")
    report = make_report(isolated_env, FRONT.format(mode="standard") + body)
    assert run_script(render_report, [str(report), "--check"], monkeypatch) == 0
    assert "severity-tagged findings" in capsys.readouterr().out
    assert not (report / "report.md").exists()


def test_missing_inputs_are_explained(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(render_report.PpagentError, match="Run fetch_paper.py first"):
        run_script(render_report, [str(isolated_env / "nowhere")], monkeypatch)


def test_style_lints_ignore_cited_titles(isolated_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    body = DEEP_BODY.replace(
        "the objective.",
        "the objective. Also [Logic-RL: Unleashing LLM Reasoning with Rule-Based RL](https://arxiv.org/abs/2502.14768).",
    )
    report = make_report(isolated_env, FRONT.format(mode="deep") + body)
    assert run_script(render_report, [str(report), "--check"], monkeypatch) == 0
    assert "WARNING" not in capsys.readouterr().out
