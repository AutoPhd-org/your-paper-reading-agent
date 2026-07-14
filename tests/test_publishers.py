"""Tests for the publisher framework: registration, config wiring, and the
GitHub Pages file-copy + git-commit behavior.

The GitHub Pages test builds a real throwaway git repo under ``tmp_path`` so
we assert the actual end state (files landed in the repo + a commit was made)
rather than mocking subprocess.
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from unittest.mock import MagicMock, patch

from ppagent.config import AppConfig, GithubPagesPublishConfig
from ppagent.models import Paper, PaperReport, ReportSection
from ppagent.publishers import get_publisher, list_publishers
from ppagent.publishers.base import PublisherBase
from ppagent.publishers.github_pages import GithubPagesPublisher
from ppagent.storage import Storage


# ---------------------------------------------------------------------------
# Registry & config wiring.
# ---------------------------------------------------------------------------


def test_github_pages_publisher_is_registered():
    """The new publisher registers under 'github_pages' and the old 'blog'
    name is gone."""
    assert "github_pages" in list_publishers()
    assert "blog" not in list_publishers()


def test_github_pages_default_config():
    """AppConfig ships the new config block with sensible defaults."""
    cfg = AppConfig()
    ghp = cfg.publish.github_pages
    assert isinstance(ghp, GithubPagesPublishConfig)
    assert ghp.enabled is False
    assert ghp.username == ""
    assert ghp.repo == ""
    assert ghp.repo_path == ""
    assert ghp.branch == "main"
    assert ghp.posts_subdir == "papers"


def test_publisher_configs_returns_all_three():
    """publisher_configs() is the single source of truth for the name→config
    mapping — returns all three built-in publishers with their sub-models."""
    from ppagent.config import (
        AppConfig,
        GithubPagesPublishConfig,
        NotionPublishConfig,
        WechatPublishConfig,
    )

    cfg = AppConfig().publish
    pairs = cfg.publisher_configs()
    names = [name for name, _ in pairs]
    assert names == ["notion", "wechat", "github_pages"]

    by_name = dict(pairs)
    assert isinstance(by_name["notion"], NotionPublishConfig)
    assert isinstance(by_name["wechat"], WechatPublishConfig)
    assert isinstance(by_name["github_pages"], GithubPagesPublishConfig)


def test_github_pages_env_override(monkeypatch):
    """PPA_GH_PAGES_* env vars populate the github_pages config block."""
    monkeypatch.setenv("PPA_GH_PAGES_USERNAME", "octocat")
    monkeypatch.setenv("PPA_GH_PAGES_REPO", "my-paper-blog")
    monkeypatch.setenv("PPA_GH_PAGES_REPO_PATH", "/tmp/blog")
    monkeypatch.setenv("PPA_GH_PAGES_BRANCH", "gh-pages")
    monkeypatch.setenv("PPA_GH_PAGES_POSTS_SUBDIR", "posts")

    # Reload the override function in isolation against a fresh dict.
    from ppagent.config import _apply_env_overrides

    raw = _apply_env_overrides({})
    ghp = raw["publish"]["github_pages"]
    assert ghp["username"] == "octocat"
    assert ghp["repo"] == "my-paper-blog"
    assert ghp["repo_path"] == "/tmp/blog"
    assert ghp["branch"] == "gh-pages"
    assert ghp["posts_subdir"] == "posts"


# ---------------------------------------------------------------------------
# Validation.
# ---------------------------------------------------------------------------


def test_validate_config_rejects_empty_fields():
    p = GithubPagesPublisher()
    assert p.validate_config() is False

    p = GithubPagesPublisher(username="octocat", repo="blog", repo_path="/tmp/blog")
    assert p.validate_config() is True


def test_publish_without_report_dir_returns_false(sample_report):
    p = GithubPagesPublisher(username="octocat", repo="blog", repo_path="/tmp/blog")
    assert p.publish(sample_report, md_content="md", html_content="html") is False


# ---------------------------------------------------------------------------
# Behavioral end-to-end test using a real throwaway git repo.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def git_env(monkeypatch):
    """Ensure git identity env vars are configured for all subprocesses in these tests."""
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.com")


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    """Run a git command inside ``repo`` with a deterministic identity."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env=env,
        text=True,
    )


def _make_report_dir(tmp_path: Path) -> Path:
    """Stand up a fake report dir mirroring what the assembler writes."""
    report_dir = tmp_path / "src_report" / "25-06-My-Paper"
    report_dir.mkdir(parents=True)
    (report_dir / "report.html").write_text("<h1>hi</h1>")
    (report_dir / "report.md").write_text("# hi")

    import json

    metadata = {
        "paper": {
            "title": "My Paper",
            "published_at": "2025-06-10T00:00:00Z",
            "authors": ["Author One", "Author Two"],
            "arxiv_url": "https://arxiv.org/abs/2506.12345",
        },
        "tldr": {"content": "A short summary of the paper."},
        "metadata": {
            "content": "| **Keywords** | test-driven-development, unit-tests |"
        },
        "paper_type": "method",
    }
    (report_dir / "metadata.json").write_text(json.dumps(metadata))
    (report_dir / "figures").mkdir()
    (report_dir / "figures" / "figure_1.png").write_bytes(b"\x89PNG fake")
    return report_dir


def test_publish_copies_files_and_commits(tmp_path, monkeypatch):
    """publish() copies the report dir into the repo, commits, and pushes
    (to a local 'origin' remote inside tmp_path so no network is needed)."""
    # Skip the test entirely if git isn't available.
    if subprocess.run(["which", "git"], capture_output=True).returncode != 0:
        pytest.skip("git not installed")

    # --- Set up the blog repo as a bare "remote" + a working clone. ---
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", str(remote))
    repo = tmp_path / "blog"
    _git(tmp_path, "init", str(repo))
    _git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    _git(repo, "remote", "add", "origin", str(remote))
    (repo / ".gitkeep").write_text("")
    _git(repo, "add", ".gitkeep")
    _git(repo, "commit", "-m", "init")

    # --- Configure the publisher against the working clone. ---
    report_dir = _make_report_dir(tmp_path)
    paper = Paper(id="2506.12345", title="My Paper", published_at=datetime(2025, 6, 10))
    report = PaperReport(
        paper=paper,
        metadata=ReportSection(name="metadata", content=""),
        benchmarks=ReportSection(name="benchmarks", content=""),
        tldr=ReportSection(name="tldr", content=""),
        previous_works=ReportSection(name="previous_works", content=""),
        method=ReportSection(name="method", content=""),
        evaluation=ReportSection(name="evaluation", content=""),
        critique=ReportSection(name="critique", content=""),
    )

    publisher = GithubPagesPublisher(
        username="octocat",
        repo="blog",
        repo_path=str(repo),
        branch="main",
        posts_subdir="papers",
    )

    ok = publisher.publish(
        report, md_content="# hi", html_content="<h1>hi</h1>", report_dir=report_dir
    )
    assert ok is True

    # --- Assert files landed in the repo working copy. ---
    safe_name = Storage._safe_filename(paper.title, paper.published_at)
    dest = repo / "papers" / safe_name
    assert (dest / "report.html").read_text() == "<h1>hi</h1>"
    assert (dest / "figures" / "figure_1.png").read_bytes() == b"\x89PNG fake"

    # --- Assert index.html was generated at root and has expected content ---
    index_file = repo / "index.html"
    assert index_file.is_file()
    index_content = index_file.read_text()
    assert "My Paper" in index_content
    assert "Author One" in index_content
    assert "test-driven-development" in index_content

    # --- Assert a commit was made and pushed to the remote. ---
    log = _git(repo, "log", "--oneline").stdout
    assert "Publish: My Paper" in log
    # The push landed on the remote.
    remote_main = _git(repo, "ls-remote", "origin", "refs/heads/main").stdout
    assert remote_main.strip() != ""


def test_publish_is_idempotent_when_unchanged(tmp_path):
    """Re-publishing an identical report must not raise (no-op commit)."""
    if subprocess.run(["which", "git"], capture_output=True).returncode != 0:
        pytest.skip("git not installed")

    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "--bare", str(remote))
    repo = tmp_path / "blog"
    _git(tmp_path, "init", str(repo))
    _git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    _git(repo, "remote", "add", "origin", str(remote))
    (repo / ".gitkeep").write_text("")
    _git(repo, "add", ".gitkeep")
    _git(repo, "commit", "-m", "init")

    report_dir = _make_report_dir(tmp_path)
    paper = Paper(id="2506.12345", title="My Paper", published_at=datetime(2025, 6, 10))
    report = PaperReport(
        paper=paper,
        metadata=ReportSection(name="metadata", content=""),
        benchmarks=ReportSection(name="benchmarks", content=""),
        tldr=ReportSection(name="tldr", content=""),
        previous_works=ReportSection(name="previous_works", content=""),
        method=ReportSection(name="method", content=""),
        evaluation=ReportSection(name="evaluation", content=""),
        critique=ReportSection(name="critique", content=""),
    )
    publisher = GithubPagesPublisher(
        username="octocat",
        repo="blog",
        repo_path=str(repo),
        branch="main",
        posts_subdir="papers",
    )

    assert (
        publisher.publish(
            report, md_content="# hi", html_content="<h1>hi</h1>", report_dir=report_dir
        )
        is True
    )
    # Second publish with identical content: commit is a no-op, must not raise.
    assert (
        publisher.publish(
            report, md_content="# hi", html_content="<h1>hi</h1>", report_dir=report_dir
        )
        is True
    )


def test_get_publisher_instantiates_from_config_dump():
    """get_publisher(name, **cfg.model_dump(exclude={'enabled'})) round-trips
    the config fields — this is how the pipeline constructs publishers
    (``enabled`` is a config-only flag, not a ctor param)."""
    cfg = GithubPagesPublishConfig(
        enabled=True,
        username="octocat",
        repo="blog",
        repo_path="/tmp/blog",
        branch="main",
        posts_subdir="papers",
    )
    p = get_publisher("github_pages", **cfg.model_dump(exclude={"enabled"}))
    assert isinstance(p, GithubPagesPublisher)
    assert p.username == "octocat"
    assert p.repo == "blog"


# ---------------------------------------------------------------------------
# publish_report() orchestration helper.
# ---------------------------------------------------------------------------


class _StubPublisher(PublisherBase):
    """No-op publisher for testing publish_report() without real backends.

    Records each call so tests can assert which publishers ran and in what
    order. ``should_raise`` simulates a publisher failure. Call state
    (``calls``/``should_raise``) is kept on the class so that the fresh
    instance ``get_publisher`` builds each time still shares one record —
    tests assert on the registered class, not a one-off instance.
    """

    name = "_stub"
    should_raise: bool = False
    calls: list[PaperReport] = []

    def __init__(self, **kwargs) -> None:  # noqa: D401 - ignore config kwargs
        """Accept and ignore the publisher ctor kwargs ``model_dump`` yields."""

    def publish(
        self,
        report: PaperReport,
        *,
        md_content: str,
        html_content: str,
        report_dir: Path | None = None,
    ) -> bool:
        type(self).calls.append(report)
        if type(self).should_raise:
            raise RuntimeError("stub failure")
        return True


def _make_stub(name: str, should_raise: bool = False) -> type[_StubPublisher]:
    """Create a per-name subclass of _StubPublisher with isolated state."""
    cls = type(name, (_StubPublisher,), {
        "name": name,
        "should_raise": should_raise,
        "calls": [],
    })
    return cls


@pytest.fixture
def stub_registry(monkeypatch):
    """Register two stub publishers under test-only names for one test.

    Returns a dict {name: stub_subclass} so the test can assert on
    ``cls.calls``. Restores the real registry on teardown.
    """
    from ppagent.publishers import _PUBLISHER_REGISTRY
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stubs = {
        "_stub_a": _make_stub("_stub_a"),
        "_stub_b": _make_stub("_stub_b", should_raise=True),
    }
    for name, cls in stubs.items():
        monkeypatch.setitem(_PUBLISHER_REGISTRY, name, cls)
    yield stubs
    _PUBLISHER_REGISTRY.clear()
    _PUBLISHER_REGISTRY.update(saved)


def _stub_publish_config(enabled_a=True, enabled_b=False):
    """Build a PublishConfig whose publisher_configs() yields the two stubs.

    publisher_configs() returns the real notion/wechat/github_pages sub-models;
    publish_report() looks up targets_override names in that list. For the
    override tests we pass names directly, so the sub-models' enabled flags
    don't matter. For the enabled-flag test we monkeypatch publisher_configs().
    """
    from ppagent.config import PublishConfig

    return PublishConfig(enabled=True)


def _stub_cfg(enabled: bool):
    """A minimal config sub-model stand-in: carries ``enabled`` plus the
    ``model_dump`` method publish_report() calls to seed a publisher's ctor.

    _StubPublisher.__init__ ignores the dumped kwargs, so an empty dict is
    fine — the point is just to exercise the resolve→instantiate→publish path.
    """
    return type(
        "C",
        (),
        {"enabled": enabled, "model_dump": lambda self, exclude=None: {}},
    )()


def test_publish_report_respects_enabled_flags(sample_report, monkeypatch):
    """With no override, only publishers whose enabled=True run."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_a = _make_stub("_stub_a")
    stub_b = _make_stub("_stub_b")
    _PUBLISHER_REGISTRY["_stub_a"] = stub_a
    _PUBLISHER_REGISTRY["_stub_b"] = stub_b

    app_cfg = AppConfig()
    app_cfg.publish.enabled = True
    # Make publisher_configs() return our stubs with controlled enabled flags.
    # (Patch at class level: PublishConfig is a pydantic model that rejects
    # setting non-field attributes on instances.)
    monkeypatch.setattr(
        PublishConfig,
        "publisher_configs",
        lambda self: [
            ("_stub_a", _stub_cfg(True)),
            ("_stub_b", _stub_cfg(False)),
        ],
    )
    try:
        result = publish_report(
            app_cfg,
            sample_report,
            md_content="md",
            html_content="html",
            report_dir=Path("/tmp"),
            prompt=False,
        )
    finally:
        _PUBLISHER_REGISTRY.clear()
        _PUBLISHER_REGISTRY.update(saved)

    assert result == {"_stub_a": True}
    assert len(stub_a.calls) == 1
    assert len(stub_b.calls) == 0


def test_publish_report_targets_override_ignores_enabled(sample_report, monkeypatch):
    """targets_override publishes to named publishers regardless of enabled."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_a = _make_stub("_stub_a")
    _PUBLISHER_REGISTRY["_stub_a"] = stub_a

    app_cfg = AppConfig()
    app_cfg.publish.enabled = True
    monkeypatch.setattr(
        PublishConfig,
        "publisher_configs",
        lambda self: [("_stub_a", _stub_cfg(False))],
    )
    try:
        result = publish_report(
            app_cfg,
            sample_report,
            md_content="md",
            html_content="html",
            report_dir=Path("/tmp"),
            targets_override=["_stub_a"],
            prompt=False,
        )
    finally:
        _PUBLISHER_REGISTRY.clear()
        _PUBLISHER_REGISTRY.update(saved)

    assert result == {"_stub_a": True}
    assert len(stub_a.calls) == 1  # ran despite enabled=False


def test_publish_report_dry_run_calls_nothing(sample_report, monkeypatch):
    """dry_run=True resolves targets but never calls publish()."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_a = _make_stub("_stub_a")
    _PUBLISHER_REGISTRY["_stub_a"] = stub_a

    app_cfg = AppConfig()
    app_cfg.publish.enabled = True
    monkeypatch.setattr(
        PublishConfig,
        "publisher_configs",
        lambda self: [("_stub_a", _stub_cfg(True))],
    )
    try:
        result = publish_report(
            app_cfg,
            sample_report,
            md_content="md",
            html_content="html",
            report_dir=Path("/tmp"),
            dry_run=True,
        )
    finally:
        _PUBLISHER_REGISTRY.clear()
        _PUBLISHER_REGISTRY.update(saved)

    assert result == {"_stub_a": False}
    assert len(stub_a.calls) == 0  # nothing published


def test_publish_report_returns_per_target_map(sample_report, monkeypatch):
    """One publisher succeeds, one raises → {a: True, b: False}."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_ok = _make_stub("_stub_ok", should_raise=False)
    stub_fail = _make_stub("_stub_fail", should_raise=True)
    _PUBLISHER_REGISTRY["_stub_ok"] = stub_ok
    _PUBLISHER_REGISTRY["_stub_fail"] = stub_fail

    app_cfg = AppConfig()
    app_cfg.publish.enabled = True
    monkeypatch.setattr(
        PublishConfig,
        "publisher_configs",
        lambda self: [
            ("_stub_ok", _stub_cfg(True)),
            ("_stub_fail", _stub_cfg(True)),
        ],
    )
    try:
        result = publish_report(
            app_cfg,
            sample_report,
            md_content="md",
            html_content="html",
            report_dir=Path("/tmp"),
            prompt=False,
        )
    finally:
        _PUBLISHER_REGISTRY.clear()
        _PUBLISHER_REGISTRY.update(saved)

    assert result == {"_stub_ok": True, "_stub_fail": False}
    assert len(stub_ok.calls) == 1  # succeeded
    # stub_fail raised — publish_report caught it and recorded False; the stub
    # itself appended the call before raising, so the count is informational.


def test_publish_report_empty_targets_returns_empty(sample_report):
    """No override, none enabled → returns {} without error."""
    from ppagent.publishers import publish_report

    app_cfg = AppConfig()  # all sub-publishers default enabled=False
    app_cfg.publish.enabled = True
    result = publish_report(
        app_cfg,
        sample_report,
        md_content="md",
        html_content="html",
        report_dir=Path("/tmp"),
        prompt=False,
    )
    assert result == {}


def test_publish_report_prompt_no_skips(sample_report, monkeypatch):
    """A 'no' answer to the prompt publishes nothing and returns {}."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy
    from unittest.mock import patch

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_a = _make_stub("_stub_a")
    _PUBLISHER_REGISTRY["_stub_a"] = stub_a

    app_cfg = AppConfig()
    app_cfg.publish.enabled = True
    monkeypatch.setattr(
        PublishConfig,
        "publisher_configs",
        lambda self: [("_stub_a", _stub_cfg(True))],
    )
    try:
        with patch("rich.console.Console.input", return_value="n"):
            result = publish_report(
                app_cfg,
                sample_report,
                md_content="md",
                html_content="html",
                report_dir=Path("/tmp"),
                prompt=True,
            )
    finally:
        _PUBLISHER_REGISTRY.clear()
        _PUBLISHER_REGISTRY.update(saved)

    assert result == {}
    assert len(stub_a.calls) == 0


# ---------------------------------------------------------------------------
# Pipeline regression: _publish_report delegates to publish_report().
# ---------------------------------------------------------------------------


def test_pipeline_publish_report_disabled_does_nothing(sample_report):
    """When publish.enabled=False, _publish_report returns without calling
    any publisher (early return preserved by the refactor)."""
    from ppagent.config import AppConfig
    from ppagent.pipeline import PaperPipeline

    cfg = AppConfig()
    cfg.publish.enabled = False
    pipeline = PaperPipeline.__new__(PaperPipeline)  # bypass __init__
    pipeline.config = cfg
    pipeline.console = MagicMock()

    with patch("ppagent.publishers.publish_report") as mock_pub:
        pipeline._publish_report(
            sample_report,
            md_content="md",
            html_content="html",
            report_dir=Path("/tmp"),
            prompt_publish=False,
        )
    mock_pub.assert_not_called()


def test_pipeline_publish_report_enabled_delegates(sample_report):
    """When publish.enabled=True, _publish_report delegates to publish_report
    passing through the report, contents, dir, console, and prompt flag."""
    from ppagent.config import AppConfig
    from ppagent.pipeline import PaperPipeline

    cfg = AppConfig()
    cfg.publish.enabled = True
    pipeline = PaperPipeline.__new__(PaperPipeline)
    pipeline.config = cfg
    pipeline.console = MagicMock()

    with patch("ppagent.publishers.publish_report") as mock_pub:
        pipeline._publish_report(
            sample_report,
            md_content="md",
            html_content="html",
            report_dir=Path("/tmp/x"),
            prompt_publish=False,
        )
    mock_pub.assert_called_once()
    call_kwargs = mock_pub.call_args
    assert call_kwargs.args[1] is sample_report  # report positional
    assert call_kwargs.kwargs["md_content"] == "md"
    assert call_kwargs.kwargs["html_content"] == "html"
    assert call_kwargs.kwargs["report_dir"] == Path("/tmp/x")
    assert call_kwargs.kwargs["prompt"] is False
