"""Tests for the `ppagent publish` CLI command."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from ppagent.cli import app
from ppagent.config import AppConfig
from ppagent.models import Paper, PaperReport, ReportSection


@pytest.fixture
def mock_config(tmp_path):
    cfg = AppConfig()
    cfg.root = tmp_path
    cfg.report.output_dir = str(tmp_path / "output")
    # Default to enabled so the happy-path tests run publish_report; tests that
    # exercise the disabled master flag override this to False explicitly.
    cfg.publish.enabled = True
    return cfg


def _make_report_dir(output_dir: Path, title: str, arxiv_id: str) -> Path:
    """Create a fake report dir mirroring what the assembler writes."""
    from ppagent.storage import Storage

    paper = Paper(id=arxiv_id, title=title, published_at=datetime(2025, 6, 10))
    safe = Storage._safe_filename(paper.title, paper.published_at)
    d = output_dir / safe
    d.mkdir(parents=True, exist_ok=True)
    (d / "report.md").write_text(f"# {title}")
    (d / "report.html").write_text(f"<h1>{title}</h1>")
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
    (d / "metadata.json").write_text(report.model_dump_json(indent=2))
    return d


def test_publish_by_path(mock_config, tmp_path):
    """publish <path> --to <name> --yes resolves the dir and calls the helper."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "My Paper", "2506.12345")

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        mock_pub.return_value = {"github_pages": True}
        result = runner.invoke(
            app,
            ["publish", str(report_dir), "--to", "github_pages", "--yes"],
        )

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_called_once()
    # The report_dir passed to the helper matches the resolved path.
    assert mock_pub.call_args.kwargs["report_dir"] == report_dir
    assert mock_pub.call_args.kwargs["targets_override"] == ["github_pages"]
    assert mock_pub.call_args.kwargs["prompt"] is False


def test_publish_by_arxiv_id(mock_config, tmp_path):
    """publish <arxiv-id> resolves by scanning metadata.json (no network)."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Attention Paper", "2506.99999")

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
        patch("ppagent.hf.paper_info"),  # ensure no network call is attempted
    ):
        mock_pub.return_value = {"notion": True}
        result = runner.invoke(
            app, ["publish", "2506.99999", "--to", "notion", "--yes"]
        )

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_called_once()
    assert mock_pub.call_args.kwargs["report_dir"] == report_dir


def test_publish_latest(mock_config, tmp_path):
    """--latest publishes only the newest report by metadata.json mtime."""
    import os, time

    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    old_dir = _make_report_dir(output_dir, "Old Paper", "2501.00001")
    new_dir = _make_report_dir(output_dir, "New Paper", "2506.00002")
    # Force new_dir's metadata.json to be strictly newer.
    later = time.time() + 100
    os.utime(new_dir / "metadata.json", (later, later))

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        mock_pub.return_value = {"github_pages": True}
        result = runner.invoke(app, ["publish", "--latest", "--to", "github_pages", "--yes"])

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_called_once()
    assert mock_pub.call_args.kwargs["report_dir"] == new_dir


def test_publish_all(mock_config, tmp_path):
    """--all publishes every report, skipping dirs missing metadata.json."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    d1 = _make_report_dir(output_dir, "Paper A", "2501.00001")
    d2 = _make_report_dir(output_dir, "Paper B", "2501.00002")
    # A dir without metadata.json — should be skipped, not crash.
    bad = output_dir / "25-01-Broken"
    bad.mkdir(parents=True)

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        mock_pub.return_value = {"github_pages": True}
        result = runner.invoke(app, ["publish", "--all", "--to", "github_pages", "--yes"])

    assert result.exit_code == 0, result.stdout
    assert mock_pub.call_count == 2  # d1 and d2, not bad


def test_publish_dry_run(mock_config, tmp_path):
    """--dry-run prints the matrix and calls no publisher, even when disabled."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Dry Run Paper", "2506.00003")
    mock_config.publish.enabled = False  # dry-run must bypass the master flag

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        result = runner.invoke(
            app, ["publish", str(report_dir), "--to", "github_pages", "--dry-run"]
        )

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_not_called()
    assert "would publish" in result.stdout


def test_publish_master_flag_disabled(mock_config, tmp_path):
    """publish.enabled=False (no --dry-run) → exit 1 with a message."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Flagged Paper", "2506.00004")
    mock_config.publish.enabled = False

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        result = runner.invoke(
            app, ["publish", str(report_dir), "--to", "github_pages", "--yes"]
        )

    assert result.exit_code == 1, result.stdout
    mock_pub.assert_not_called()
    assert "Publishing is disabled" in result.stdout


def test_publish_confirm_no(mock_config, tmp_path):
    """A 'no' to the prompt publishes nothing and exits 0.

    Uses the REAL publish_report (not mocked) so the helper itself prints the
    "Publishing skipped." message on decline — this locks in that the CLI does
    not duplicate it.
    """
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Confirm Paper", "2506.00005")
    mock_config.publish.enabled = True

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("rich.console.Console.input", return_value="n"),
    ):
        result = runner.invoke(
            app, ["publish", str(report_dir), "--to", "github_pages"], input="n\n"
        )

    assert result.exit_code == 0, result.stdout
    # The real helper owns the decline message and prints it exactly once.
    assert "Publishing skipped" in result.stdout
    assert result.stdout.count("Publishing skipped") == 1


def test_publish_no_publishers_enabled(mock_config, tmp_path):
    """publish.enabled=True but no publisher sub-config enabled and no --to
    → distinct 'No publishers enabled' message, exit 0 (not an error)."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "No Pub Paper", "2506.00008")
    mock_config.publish.enabled = True
    # Default AppConfig has all sub-publishers enabled=False; leave them so.

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        result = runner.invoke(app, ["publish", str(report_dir)])

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_not_called()
    assert "No publishers enabled" in result.stdout


def test_publish_unknown_to(mock_config, tmp_path):
    """Unknown --to name → exit non-zero, error mentions available publishers."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Some Paper", "2506.00006")

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        result = runner.invoke(
            app, ["publish", str(report_dir), "--to", "notionn", "--yes"]
        )

    assert result.exit_code != 0
    mock_pub.assert_not_called()
    assert "Unknown publisher" in result.stdout


def test_publish_mutually_exclusive(mock_config, tmp_path):
    """--all and --latest together, and --all with a positional, both error."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Mutex Paper", "2506.00007")

    with patch("ppagent.cli._load", return_value=mock_config):
        r1 = runner.invoke(app, ["publish", "--all", "--latest"])
        assert r1.exit_code != 0

        r2 = runner.invoke(app, ["publish", str(report_dir), "--all"])
        assert r2.exit_code != 0


def test_publish_interactive_picker(mock_config, tmp_path):
    """No arg/flag → numbered menu; stdin '1' picks the first report."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    _make_report_dir(output_dir, "First Paper", "2501.00001")
    _make_report_dir(output_dir, "Second Paper", "2501.00002")
    mock_config.publish.enabled = True

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        mock_pub.return_value = {"github_pages": True}
        result = runner.invoke(app, ["publish", "--to", "github_pages", "--yes"], input="1\n")

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_called_once()


def test_publish_interactive_picker_empty(mock_config, tmp_path):
    """No reports → 'No reports found' message, exit 0, nothing published."""
    runner = CliRunner()

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        result = runner.invoke(app, ["publish", "--to", "github_pages"])

    assert result.exit_code == 0, result.stdout
    mock_pub.assert_not_called()
    assert "No reports found" in result.stdout
