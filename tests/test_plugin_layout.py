"""Structural checks that keep the plugin installable in Claude Code, Codex and Antigravity."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest

import ppagent_common
from conftest import PLUGIN, ROOT, SCRIPTS, SKILLS

SKILL_NAMES = ("paper-report", "paper-daily", "paper-publish")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def frontmatter(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert match, f"{path} has no front matter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, match.group(2)


def test_manifests_agree() -> None:
    claude = load(PLUGIN / ".claude-plugin" / "plugin.json")
    codex = load(PLUGIN / ".codex-plugin" / "plugin.json")
    antigravity = load(PLUGIN / ".antigravity-plugin" / "plugin.json")
    for manifest in (claude, codex, antigravity):
        assert manifest["name"] == "ppagent"
        assert manifest["version"] == ppagent_common.VERSION
        assert manifest["description"] == claude["description"]
    assert codex["skills"] == "./skills"
    assert all(len(p) <= 128 for p in codex["interface"]["defaultPrompt"])
    assert len(antigravity["suggestedPrompts"]) <= 3
    for rel in (claude["icon"], codex["interface"]["logo"], antigravity["logo"]):
        assert (PLUGIN / rel).is_file()


def test_marketplaces_point_at_the_plugin() -> None:
    claude = load(ROOT / ".claude-plugin" / "marketplace.json")
    codex = load(ROOT / ".agents" / "plugins" / "marketplace.json")
    assert claude["name"] == codex["name"] == "daily-paper-reading"
    [claude_entry] = claude["plugins"]
    [codex_entry] = codex["plugins"]
    assert claude_entry["name"] == codex_entry["name"] == "ppagent"
    assert (ROOT / claude_entry["source"]).resolve() == PLUGIN
    assert (ROOT / codex_entry["source"]["path"]).resolve() == PLUGIN


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_frontmatter_fits_every_platform(name: str) -> None:
    fields, body = frontmatter(SKILLS / name / "SKILL.md")
    assert fields["name"] == name
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) and len(name) <= 64
    description = fields["description"]
    assert len(description) <= 330, "Codex truncates catalog descriptions at about 300 characters"
    assert "Use " in description[:330]
    assert len((SKILLS / name / "SKILL.md").read_bytes()) < 24_000  # Antigravity warns above 24 KB
    assert len(body.splitlines()) < 500
    assert "${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts" in fields["allowed-tools"]


@pytest.mark.parametrize("name", SKILL_NAMES)
def test_skill_references_exist(name: str) -> None:
    skill_dir = SKILLS / name
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    for script in set(re.findall(r"<scripts>/(\w+\.py)", text)):
        assert (SCRIPTS / script).is_file(), script
    for ref in set(re.findall(r"references/([\w-]+\.md)", text)):
        assert (SKILLS / "paper-report" / "references" / ref).is_file(), ref
    for asset in set(re.findall(r"assets/([\w.-]+)", text)):
        assert (skill_dir / "assets" / asset).is_file(), asset


def test_every_reference_file_is_used() -> None:
    text = "\n".join(p.read_text(encoding="utf-8") for p in SKILLS.rglob("*.md"))
    for ref in (SKILLS / "paper-report" / "references").glob("*.md"):
        assert f"references/{ref.name}" in text or f"`{ref.name}`" in text, f"{ref.name} is never referenced"


def test_deep_read_keeps_all_twelve_questions_and_attribution() -> None:
    text = (SKILLS / "paper-report" / "references" / "deep-read.md").read_text(encoding="utf-8")
    for n in range(1, 13):
        assert re.search(rf"^### {n}\. ", text, re.MULTILINE), f"question {n} missing"
        assert re.search(rf"^## {n}\. ", text, re.MULTILINE), f"layout heading {n} missing"
    assert text.count("(IMPORTANT)") == 3
    assert "无敌喵喵" in text
    for rule in ("Karpathy", "Kaiming He", "dashes", "it's not X, it's Y"):
        assert rule in text


def test_scripts_are_stdlib_only_and_python39_compatible() -> None:
    local = {p.stem for p in SCRIPTS.glob("*.py")}
    stdlib = getattr(sys, "stdlib_module_names", None)
    for path in SCRIPTS.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 9))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module.split(".")[0]]
            else:
                continue
            for module in modules:
                if module in local or module == "__future__" or module == "tomllib":
                    continue
                if stdlib is not None:
                    assert module in stdlib, f"{path.name} imports non-stdlib module {module}"


def test_template_tokens_are_all_filled() -> None:
    import render_report

    template = (SKILLS / "paper-report" / "assets" / "report-template.html").read_text(encoding="utf-8")
    tokens = set(re.findall(r"\{\{([A-Z_]+)\}\}", template))
    source = Path(render_report.__file__).read_text(encoding="utf-8")
    for token in tokens:
        assert f'"{token}"' in source, f"{token} is never filled by build_html"
