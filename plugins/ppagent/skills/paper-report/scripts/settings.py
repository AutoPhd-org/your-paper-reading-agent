#!/usr/bin/env python3
"""Show and edit ppagent settings.

Usage:
  settings.py show                    effective settings and where they come from
  settings.py path                    config file locations
  settings.py init [--project]        write a starter config (user or ./.ppagent.json)
  settings.py set KEY VALUE [--project]
                                      e.g. set language Chinese
                                           set github_pages.repo_path ~/blog
                                           set deep_read_types '["method","analysis"]'
  settings.py migrate [--from PATH]   import ppagent 0.x settings.toml (Python 3.11+)

Settings merge in this order: defaults < ~/.config/ppagent/config.json <
nearest ./.ppagent.json < PPAGENT_OUTPUT_DIR / PPAGENT_LANGUAGE / PPAGENT_MODE.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # keep installed plugin folders clean
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ppagent_common import (  # noqa: E402
    DEFAULT_SETTINGS,
    MODES,
    PAPER_TYPES,
    PROJECT_CONFIG_NAME,
    PpagentError,
    deep_merge,
    load_settings,
    project_config_path,
    read_json_file,
    run_main,
    user_config_path,
    write_json,
)

LEGACY_SETTINGS = Path.home() / ".config" / "ppagent" / "settings.toml"


def _target(project: bool) -> Path:
    if project:
        return project_config_path() or Path.cwd() / PROJECT_CONFIG_NAME
    return user_config_path()


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = read_json_file(path)
    if not isinstance(data, dict):
        raise PpagentError(f"{path} must contain a JSON object")
    return data


def _parse_value(raw: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _validate(key: str, value: Any) -> None:
    head = key.split(".")[0]
    if head not in DEFAULT_SETTINGS:
        raise PpagentError(f"unknown setting {key!r}. Known: {', '.join(DEFAULT_SETTINGS)}")
    if key == "mode" and value not in (*MODES, "auto"):
        raise PpagentError("mode must be auto, deep or standard")
    if key == "deep_read_types":
        if not isinstance(value, list) or any(v not in PAPER_TYPES for v in value):
            raise PpagentError(f"deep_read_types must be a JSON list drawn from: {', '.join(PAPER_TYPES)}")


def cmd_show(_: argparse.Namespace) -> int:
    settings, sources = load_settings()
    print(json.dumps(settings, indent=2, ensure_ascii=False))
    print(f"\nSources : {' < '.join(sources)}")
    profile = Path(str(settings.get("profile") or "")).expanduser()
    print(f"Profile : {profile} ({'found' if profile.is_file() else 'missing'})")
    return 0


def cmd_path(_: argparse.Namespace) -> int:
    user = user_config_path()
    project = project_config_path()
    print(f"User config    : {user} ({'exists' if user.is_file() else 'not created'})")
    print(f"Project config : {project if project else Path.cwd() / PROJECT_CONFIG_NAME} ({'exists' if project else 'not created'})")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    path = _target(args.project)
    if path.is_file() and not args.force:
        raise PpagentError(f"{path} already exists (use --force to overwrite, or 'set' to change one value)")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, copy.deepcopy(DEFAULT_SETTINGS))
    print(f"Wrote {path}")
    return 0


def cmd_set(args: argparse.Namespace) -> int:
    value = _parse_value(args.value)
    _validate(args.key, value)
    path = _target(args.project)
    data = _load(path)
    holder = data
    parts = args.key.split(".")
    for part in parts[:-1]:
        holder = holder.setdefault(part, {})
        if not isinstance(holder, dict):
            raise PpagentError(f"{part!r} is not a section in {path}")
    holder[parts[-1]] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, data)
    print(f"Set {args.key} = {json.dumps(value, ensure_ascii=False)} in {path}")
    return 0


def migrate_legacy(old: dict[str, Any]) -> dict[str, Any]:
    """Map ppagent 0.x settings.toml to the new config (LLM keys are dropped)."""
    new: dict[str, Any] = {}
    report, search = old.get("report") or {}, old.get("search") or {}
    pages = (old.get("publish") or {}).get("github_pages") or {}
    if report.get("output_dir"):
        new["output_dir"] = report["output_dir"]
    if report.get("language"):
        new["language"] = report["language"]
    profile = search.get("profile_path")
    if profile:
        candidate = Path(profile).expanduser()
        if candidate.is_file():
            new["profile"] = str(candidate.resolve())
        elif candidate.is_absolute():
            new["profile"] = str(candidate)
        # A relative path pointed into the old project checkout; keep the default.
    daily: dict[str, Any] = {}
    if search.get("sort"):
        daily["sort"] = "trending" if search["sort"] == "trending" else "date"
    for old_key, new_key in (("default_limit", "limit"), ("max_reports_per_run", "max_reports"),
                             ("relevance_threshold", "min_score")):
        if search.get(old_key) is not None:
            daily[new_key] = search[old_key]
    if daily:
        new["daily"] = daily
    gh: dict[str, Any] = {}
    for old_key, new_key in (("repo_path", "repo_path"), ("branch", "branch"), ("posts_subdir", "subdir")):
        if pages.get(old_key):
            gh[new_key] = pages[old_key]
    user, repo = pages.get("username"), pages.get("repo")
    if user and repo:
        gh["site_url"] = (f"https://{user.lower()}.github.io/" if repo.lower() == f"{user.lower()}.github.io"
                          else f"https://{user.lower()}.github.io/{repo}/")
    if gh:
        new["github_pages"] = gh
    return new


def cmd_migrate(args: argparse.Namespace) -> int:
    source = Path(args.source).expanduser() if args.source else LEGACY_SETTINGS
    if not source.is_file():
        raise PpagentError(f"{source} not found; nothing to migrate")
    try:
        import tomllib  # Python 3.11+
    except ImportError as exc:
        raise PpagentError("migrate needs Python 3.11+ (tomllib); run it with a newer python3") from exc
    with source.open("rb") as handle:
        old = tomllib.load(handle)
    migrated = migrate_legacy(old)
    path = _target(args.project)
    data = deep_merge(_load(path), migrated)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, data)
    print(f"Migrated {source} -> {path} (LLM provider settings are no longer used and were skipped):")
    print(json.dumps(migrated, indent=2, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show").set_defaults(func=cmd_show)
    sub.add_parser("path").set_defaults(func=cmd_path)
    init = sub.add_parser("init")
    init.add_argument("--project", action="store_true", help=f"write ./{PROJECT_CONFIG_NAME} instead")
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init)
    set_ = sub.add_parser("set")
    set_.add_argument("key")
    set_.add_argument("value")
    set_.add_argument("--project", action="store_true", help=f"write ./{PROJECT_CONFIG_NAME} instead")
    set_.set_defaults(func=cmd_set)
    migrate = sub.add_parser("migrate")
    migrate.add_argument("--from", dest="source", help=f"old settings file (default {LEGACY_SETTINGS})")
    migrate.add_argument("--project", action="store_true")
    migrate.set_defaults(func=cmd_migrate)
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    run_main(main)
