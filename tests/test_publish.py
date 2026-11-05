from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import publish_github_pages as publish
from conftest import run_script

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is required")


def git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def pages_repo(tmp_path: Path) -> Path:
    remote = tmp_path / "remote.git"
    clone = tmp_path / "pages"
    git("init", "-q", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    git("clone", "-q", str(remote), str(clone), cwd=tmp_path)
    git("config", "user.email", "test@example.com", cwd=clone)
    git("config", "user.name", "Test", cwd=clone)
    git("checkout", "-q", "-b", "main", cwd=clone)
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=clone)
    git("push", "-q", "origin", "main", cwd=clone)
    # An older post from ppagent 0.x must stay in the index.
    legacy = clone / "papers" / "25-01-Legacy-Paper"
    legacy.mkdir(parents=True)
    (legacy / "report.html").write_text("<html></html>")
    (legacy / "metadata.json").write_text(json.dumps({
        "paper": {"id": "2501.00001", "title": "Legacy Paper", "authors": ["Old Author"],
                  "published_at": "2025-01-02T00:00:00", "arxiv_url": "https://arxiv.org/abs/2501.00001"},
        "tldr": {"content": "An older report."},
        "metadata": {"content": "| **Keywords** | alpha, beta |"},
        "paper_type": "method",
    }))
    git("add", ".", cwd=clone)
    git("commit", "-q", "-m", "legacy post", cwd=clone)
    git("push", "-q", "origin", "main", cwd=clone)
    return clone


@pytest.fixture
def rendered_report(isolated_env: Path) -> Path:
    report = isolated_env / "paper-reports" / "26-05-New-Paper"
    (report / "figures").mkdir(parents=True)
    (report / "figures" / "figure_1.png").write_bytes(b"used")
    (report / "figures" / "figure_2.png").write_bytes(b"unused")
    (report / "paper.json").write_text(json.dumps({"id": "2606.01075"}))
    (report / "paper.md").write_text("full text that must not be published")
    (report / "report.html").write_text("<html>report</html>")
    (report / "report.md").write_text("# New Paper\n\n![Figure 1](figures/figure_1.png)\n")
    (report / "report.json").write_text(json.dumps({
        "id": "2606.01075", "title": "New Paper", "authors": ["A", "B", "C", "D"], "published": "2026-05-31",
        "tldr": "A new result.", "keywords": ["gamma"], "paper_type": "analysis", "mode": "deep",
        "links": {"arxiv": "https://arxiv.org/abs/2606.01075"},
    }))
    return report


def test_publish_copies_report_rebuilds_index_and_pushes(pages_repo: Path, rendered_report: Path,
                                                         monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    code = run_script(publish, ["2606.01075", "--repo-path", str(pages_repo), "--site-url", "https://me.github.io/reads"], monkeypatch)
    assert code == 0
    out = capsys.readouterr().out
    assert "Pushed     : origin/main" in out
    assert "Report URL : https://me.github.io/reads/papers/26-05-New-Paper/report.html" in out

    dest = pages_repo / "papers" / "26-05-New-Paper"
    assert sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()) == [
        "figures/figure_1.png", "report.html", "report.json", "report.md",
    ]
    index = (pages_repo / "index.html").read_text()
    assert index.index("New Paper") < index.index("Legacy Paper")  # newest first
    assert "papers/25-01-Legacy-Paper/report.html" in index
    assert "Deep read" in index and "A, B, C, et al." in index and "alpha" in index
    assert "{{" not in index
    assert (pages_repo / ".nojekyll").exists()
    assert "Publish: New Paper" in git("log", "--oneline", "origin/main", cwd=pages_repo)

    capsys.readouterr()
    run_script(publish, ["latest", "--repo-path", str(pages_repo)], monkeypatch)
    assert "nothing changed" in capsys.readouterr().out


def test_dry_run_changes_nothing(pages_repo: Path, rendered_report: Path, monkeypatch: pytest.MonkeyPatch,
                                 capsys: pytest.CaptureFixture) -> None:
    before = git("status", "--porcelain", cwd=pages_repo)
    assert run_script(publish, ["all", "--repo-path", str(pages_repo), "--dry-run"], monkeypatch) == 0
    assert "Dry run" in capsys.readouterr().out
    assert git("status", "--porcelain", cwd=pages_repo) == before
    assert not (pages_repo / "papers" / "26-05-New-Paper").exists()


def test_requires_a_configured_repo(rendered_report: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(publish.PpagentError, match="github_pages.repo_path"):
        run_script(publish, ["latest"], monkeypatch)


def test_unrendered_report_is_rejected(pages_repo: Path, rendered_report: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (rendered_report / "report.html").unlink()
    with pytest.raises(publish.PpagentError, match="no rendered reports"):
        run_script(publish, ["latest", "--repo-path", str(pages_repo)], monkeypatch)


@pytest.mark.parametrize(
    ("remote", "expected"),
    [
        ("git@github.com:Me/me.github.io.git", "https://me.github.io/"),
        ("https://github.com/Me/paper-reading.git", "https://me.github.io/paper-reading/"),
        ("https://gitlab.com/me/site.git", ""),
    ],
)
def test_guess_site_url(tmp_path: Path, remote: str, expected: str) -> None:
    git("init", "-q", str(tmp_path / "r"), cwd=tmp_path)
    git("remote", "add", "origin", remote, cwd=tmp_path / "r")
    assert publish.guess_site_url(tmp_path / "r", "origin") == expected
