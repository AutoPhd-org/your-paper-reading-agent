"""Publisher registry for ppagent."""

from __future__ import annotations

import importlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rich.console import Console
    from ppagent.config import AppConfig
    from ppagent.models import PaperReport
    from ppagent.publishers.base import PublisherBase

logger = logging.getLogger(__name__)

_PUBLISHER_REGISTRY: dict[str, type[PublisherBase]] = {}


def register_publisher(cls: type[PublisherBase]) -> type[PublisherBase]:
    """Decorator to register a publisher class."""
    _PUBLISHER_REGISTRY[cls.name] = cls
    return cls


def get_publisher(name: str, **kwargs) -> PublisherBase:
    """Instantiate a registered publisher by name."""
    if name not in _PUBLISHER_REGISTRY:
        raise KeyError(
            f"Publisher '{name}' not registered. Available: {list(_PUBLISHER_REGISTRY.keys())}"
        )
    return _PUBLISHER_REGISTRY[name](**kwargs)


def list_publishers() -> list[str]:
    return list(_PUBLISHER_REGISTRY.keys())


def load_custom_publishers(directory: Path | None = None) -> None:
    """Dynamically import custom publisher modules from a directory."""
    if directory is None:
        directory = Path.home() / ".config" / "ppagent" / "publishers"
    if not directory.is_dir():
        return
    for py_file in sorted(directory.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        module_name = f"ppagent_custom_publishers_{py_file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(module_name, py_file)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                logger.info("Loaded custom publisher module: %s", py_file.name)
        except Exception:
            logger.exception("Failed to load custom publisher: %s", py_file)


def publish_report(
    config: "AppConfig",
    report: "PaperReport",
    *,
    md_content: str,
    html_content: str,
    report_dir: Path | None = None,
    console: "Console | None" = None,
    targets_override: list[str] | None = None,
    prompt: bool = True,
    dry_run: bool = False,
) -> dict[str, bool]:
    """Run publishers against a report and report per-target success.

    Mirrors the pipeline's behavior: confirm before pushing (unless
    ``prompt=False``), instantiate each target publisher from its config
    sub-model, invoke it, and print per-target results. A publisher failure
    is logged but never aborts sibling publishers.

    Args:
        config: AppConfig — read for ``config.publish`` and the name→config map.
        report: the in-memory PaperReport (publishers read paper.title etc.).
        md_content / html_content: the report's rendered text (from disk for
            the CLI, in-memory for the pipeline).
        report_dir: on-disk dir holding report.html/md/metadata.json/figures/.
            File-based publishers (GitHub Pages) require it; webhook publishers
            may ignore it.
        console: rich Console for output. If None, a default is created.
        targets_override: when given, publish ONLY to these publisher names,
            ignoring their ``enabled`` flag. A name with no matching config
            raises ``KeyError``. The CLI validates against ``list_publishers()``
            first, so this is a defensive check for direct API callers.
        prompt: when True, ask a y/N confirmation before publishing. The
            scheduler / ``--yes`` path passes False.
        dry_run: resolve targets and print what would happen, but do not call
            any publisher. Returns {name: False} for each resolved target.

    Returns:
        {publisher_name: success_bool} for each attempted target. Empty dict
        when no targets are selected or the user declined the prompt.
    """
    from rich.console import Console as _Console

    if console is None:
        console = _Console()

    cfg_map = dict(config.publish.publisher_configs())

    # Resolve the target list.
    if targets_override is not None:
        targets = []
        for name in targets_override:
            if name not in cfg_map:
                raise KeyError(
                    f"Publisher '{name}' has no config sub-model. "
                    f"Known: {list(cfg_map.keys())}"
                )
            targets.append((name, cfg_map[name]))
    else:
        targets = [
            (name, cfg) for name, cfg in config.publish.publisher_configs() if cfg.enabled
        ]

    if not targets:
        logger.debug("No publishers selected (no override and none enabled).")
        return {}

    dest_labels = ", ".join(name.replace("_", " ").title() for name, _ in targets)

    if dry_run:
        console.print(f"[dim]Dry run:[/dim] would publish to {dest_labels}.")
        return {name: False for name, _ in targets}

    if prompt:
        try:
            answer = console.input(
                f"Publish this report to {dest_labels}? [y/N] "
            ).strip().lower()
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer not in ("y", "yes"):
            console.print("[yellow]Publishing skipped.[/yellow]")
            return {}

    console.print("\n[bold cyan]📣 Publishing report...[/bold cyan]")
    results: dict[str, bool] = {}
    for name, pub_cfg in targets:
        label = name.replace("_", " ").title()
        try:
            publisher = get_publisher(name, **pub_cfg.model_dump(exclude={"enabled"}))
            ok = publisher.publish(
                report,
                md_content=md_content,
                html_content=html_content,
                report_dir=report_dir,
            )
        except Exception as exc:  # never let a publisher abort siblings
            logger.exception("%s publisher raised", name)
            ok = False
            err = str(exc)
        else:
            err = ""
        results[name] = bool(ok)
        if ok:
            console.print(f"  [green]✓[/green] {label}")
        else:
            msg = f" ({err})" if err else ""
            console.print(f"  [red]✗[/red] {label}{msg}")
    return results


# Import built-in publishers so their @register_publisher decorators run
from ppagent.publishers.wechat import WeChatPublisher  # noqa: F401, E402
from ppagent.publishers.notion import NotionPublisher  # noqa: F401, E402
from ppagent.publishers.github_pages import GithubPagesPublisher  # noqa: F401, E402
