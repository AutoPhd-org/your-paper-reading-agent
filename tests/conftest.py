"""Test setup: import the plugin scripts and isolate every test from real config."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "ppagent"
SKILLS = PLUGIN / "skills"
SCRIPTS = SKILLS / "paper-report" / "scripts"

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Run each test in a temp workspace that never sees ~/.config/ppagent."""
    monkeypatch.setenv("PPAGENT_CONFIG", str(tmp_path / "user-config.json"))
    for var in ("PPAGENT_OUTPUT_DIR", "PPAGENT_LANGUAGE", "PPAGENT_MODE", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(var, raising=False)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    return workspace


def run_script(module, argv: list[str], monkeypatch: pytest.MonkeyPatch) -> int:
    """Call a script's main() with argv, returning its exit code."""
    monkeypatch.setattr(sys, "argv", [module.__name__, *argv])
    try:
        return module.main() or 0
    except SystemExit as exc:  # argparse errors
        return int(exc.code or 0)
