from __future__ import annotations

import json
import urllib.error
from pathlib import Path

import pytest

import fetch_paper
from conftest import run_script

ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2606.01075v2</id>
    <updated>2026-06-10T00:00:00Z</updated>
    <published>2026-05-31T12:00:00Z</published>
    <title>On the Generalization Gap in
      Self-Evolving Reasoning</title>
    <summary>We study closed-loop self-evolution.</summary>
    <author><name>Zhenting Qi</name></author>
    <author><name>Cyrus Rashtchian</name></author>
    <arxiv:comment>Published at ICML 2026</arxiv:comment>
    <arxiv:primary_category term="cs.CL"/>
    <category term="cs.CL"/><category term="cs.LG"/>
    <link title="pdf" href="https://arxiv.org/pdf/2606.01075v2"/>
  </entry>
</feed>"""

HTML = """<html><body><article>
<h1 class="ltx_title ltx_title_document">On the Generalization Gap</h1>
<h2 class="ltx_title">1 Introduction</h2>
<p>""" + ("Self-evolution trains a model on its own verified outputs. " * 40) + """</p>
<figure class="ltx_figure"><img src="2606.01075v2/x1.png" width="400" height="300"/>
<figcaption>Figure 1: The generator and verifier loop.</figcaption></figure>
<figure class="ltx_figure"><img src="2606.01075v2/missing.png" width="400" height="300"/>
<figcaption>Figure 2: An image that fails to download.</figcaption></figure>
</article></body></html>"""


class FakeNet:
    def __init__(self, *, html_status: int = 200, hf: dict | None = None) -> None:
        self.html_status = html_status
        self.hf = hf
        self.calls: list[str] = []

    def get(self, url: str, **_: object) -> tuple[bytes, str]:
        self.calls.append(url)
        if url.endswith("x1.png"):
            return b"\x89PNG fake", url
        if url.endswith("missing.png"):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)  # type: ignore[arg-type]
        if "export.arxiv.org" in url:
            return ATOM.encode(), url
        if "arxiv.org/html/" in url:
            if self.html_status != 200:
                raise urllib.error.HTTPError(url, self.html_status, "Not Found", None, None)  # type: ignore[arg-type]
            return HTML.encode(), url
        if "ar5iv" in url:
            return b"<html>redirect</html>", "https://arxiv.org/abs/2606.01075"
        if "/pdf/" in url:
            return b"%PDF-1.7 fake", url
        raise AssertionError(f"unexpected URL {url}")

    def get_json(self, url: str, **_: object) -> dict:
        self.calls.append(url)
        if self.hf is None:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)  # type: ignore[arg-type]
        return self.hf


@pytest.fixture
def net(monkeypatch: pytest.MonkeyPatch) -> FakeNet:
    fake = FakeNet(hf={"title": "x", "githubRepo": "https://github.com/org/repo", "upvotes": 12})
    patch_net(monkeypatch, fake)
    return fake


def patch_net(monkeypatch: pytest.MonkeyPatch, fake: FakeNet) -> None:
    monkeypatch.setattr(fetch_paper, "http_get", fake.get)
    monkeypatch.setattr(fetch_paper, "arxiv_api_get", fake.get)
    monkeypatch.setattr(fetch_paper, "http_get_json", fake.get_json)


def test_fetch_creates_report_folder(net: FakeNet, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, isolated_env: Path) -> None:
    assert run_script(fetch_paper, ["https://arxiv.org/abs/2606.01075"], monkeypatch) == 0
    out = capsys.readouterr().out
    report = isolated_env / "paper-reports" / "26-05-On-the-Generalization-Gap-in-Self-Evolving-Reasoning"
    assert f"Report dir : {report}" in out
    assert "Status     : new" in out
    assert "figures/figure_1.png" in out
    assert "figure 2: HTTP 404" in out

    paper = json.loads((report / "paper.json").read_text())
    assert paper["title"] == "On the Generalization Gap in Self-Evolving Reasoning"
    assert paper["authors"] == ["Zhenting Qi", "Cyrus Rashtchian"]
    assert paper["published"] == "2026-05-31"
    assert paper["primary_category"] == "cs.CL"
    assert paper["links"]["code"] == "https://github.com/org/repo"
    assert paper["content"]["source"] == "arxiv-html"
    assert [f["file"] for f in paper["figures"]] == ["figures/figure_1.png"]
    assert (report / "figures" / "figure_1.png").read_bytes() == b"\x89PNG fake"

    md = (report / "paper.md").read_text()
    assert "[FIGURE figures/figure_1.png] Figure 1: The generator and verifier loop." in md
    assert "[FIGURE not downloaded] Figure 2" in md


def test_second_fetch_reuses_the_folder_without_network(net: FakeNet, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    run_script(fetch_paper, ["2606.01075"], monkeypatch)
    calls = len(net.calls)
    capsys.readouterr()
    assert run_script(fetch_paper, ["arxiv:2606.01075v2"], monkeypatch) == 0
    assert len(net.calls) == calls
    assert "fetched earlier" in capsys.readouterr().out


def test_existing_report_is_flagged(net: FakeNet, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, isolated_env: Path) -> None:
    run_script(fetch_paper, ["2606.01075"], monkeypatch)
    report = next((isolated_env / "paper-reports").iterdir())
    (report / "report.html").write_text("<html></html>")
    capsys.readouterr()
    run_script(fetch_paper, ["2606.01075"], monkeypatch)
    assert "a finished report already exists" in capsys.readouterr().out


def test_pdf_fallback_when_no_html(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, isolated_env: Path) -> None:
    fake = FakeNet(html_status=404)
    patch_net(monkeypatch, fake)
    monkeypatch.setattr(fetch_paper.shutil, "which", lambda name: None)
    assert run_script(fetch_paper, ["2606.01075", "--out", "elsewhere"], monkeypatch) == 0
    report = next((isolated_env / "elsewhere").iterdir())
    paper = json.loads((report / "paper.json").read_text())
    assert paper["content"]["source"] == "pdf"
    assert (report / "paper.pdf").read_bytes().startswith(b"%PDF")
    assert "read paper.pdf directly" in capsys.readouterr().out


def test_unknown_paper_fails_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(url: str, **_: object):
        raise urllib.error.URLError("nodename nor servname provided")

    monkeypatch.setattr(fetch_paper, "http_get", offline)
    monkeypatch.setattr(fetch_paper, "arxiv_api_get", offline)
    monkeypatch.setattr(fetch_paper, "http_get_json", offline)
    with pytest.raises(fetch_paper.PpagentError, match="allow network access"):
        run_script(fetch_paper, ["2606.01075"], monkeypatch)


def test_finalize_markdown_replaces_markers() -> None:
    md = "a\n[[ppagent-figure-group:1]] Cap one\n[[ppagent-figure-group:2]] Cap two"
    figures = [{"group": 1, "file": "figures/figure_1.png"}, {"group": 1, "file": "figures/figure_2.png"}]
    result = fetch_paper.finalize_markdown(md, figures)
    assert "[FIGURE figures/figure_1.png, figures/figure_2.png] Cap one" in result
    assert "[FIGURE not downloaded] Cap two" in result


def test_summary_labels_panels_and_conversion_errors(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    html = HTML.replace(
        '<figure class="ltx_figure"><img src="2606.01075v2/missing.png" width="400" height="300"/>',
        '<figure class="ltx_figure"><img src="2606.01075v2/x1.png" width="400" height="300"/>'
        '<img src="2606.01075v2/x1.png" width="400" height="300"/>',
    ).replace("</article>", "<span class='ltx_ERROR'>\\undefined</span></article>")
    fake = FakeNet(hf=None)
    original = fake.get
    monkeypatch.setattr(fetch_paper, "http_get", lambda url, **kw: (html.encode(), url) if url.endswith("2606.01075") else original(url, **kw))
    monkeypatch.setattr(fetch_paper, "arxiv_api_get", fake.get)
    monkeypatch.setattr(fetch_paper, "http_get_json", fake.get_json)
    assert run_script(fetch_paper, ["2606.01075"], monkeypatch) == 0
    out = capsys.readouterr().out
    assert "(panel 1 of 2) Figure 2" in out and "(panel 2 of 2) Figure 2" in out
    assert "reported 1 error(s)" in out and "--pdf" in out
