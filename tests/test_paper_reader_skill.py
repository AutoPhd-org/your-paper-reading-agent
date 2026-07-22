from __future__ import annotations

from pathlib import Path
import pytest

SKILL_PATH = Path(".agents/skills/paper-reader/SKILL.md")


def test_paper_reader_skill_file_exists() -> None:
    """Verify that .agents/skills/paper-reader/SKILL.md exists."""
    assert SKILL_PATH.exists(), f"Skill file not found at {SKILL_PATH}"
    assert SKILL_PATH.is_file(), f"Path {SKILL_PATH} is not a file"


def test_paper_reader_skill_frontmatter() -> None:
    """Verify SKILL.md frontmatter format and metadata."""
    content = SKILL_PATH.read_text(encoding="utf-8")
    assert content.startswith("---"), "Frontmatter must start with '---'"
    assert "name: paper-reader" in content, "Frontmatter must contain 'name: paper-reader'"
    assert "description:" in content, "Frontmatter must contain 'description:'"


def test_paper_reader_skill_required_roles() -> None:
    """Verify SKILL.md includes instructions for all required roles."""
    content = SKILL_PATH.read_text(encoding="utf-8")
    required_roles = [
        "Searcher",
        "Classifier",
        "Writer",
        "Finder",
        "Criticizer",
        "Assembler",
    ]
    for role in required_roles:
        assert role in content, f"Skill content missing required role instruction: {role}"


def test_paper_reader_skill_required_outputs_and_tags() -> None:
    """Verify SKILL.md contains required output files and severity tags."""
    content = SKILL_PATH.read_text(encoding="utf-8")
    required_items = [
        "report.md",
        "report.html",
        "assets/figure1.png",
        "HIGH",
        "MEDIUM",
        "LOW",
    ]
    for item in required_items:
        assert item in content, f"Skill content missing required item or tag: {item}"
