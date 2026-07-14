# `ppagent publish` CLI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a standalone `ppagent publish` command that sends an already-generated on-disk report to one or more registered publishers, by extracting the pipeline's publish loop into a shared helper.

**Architecture:** A new `publish_report()` orchestration helper in `publishers/__init__.py` holds the confirm → iterate → instantiate → publish → print core currently inlined in `pipeline._publish_report`. A new `PublishConfig.publisher_configs()` method is the single source of truth for the publisher-name → config-submodel mapping (replacing a hardcoded `targets` list). The pipeline's `_publish_report` is thinned to delegate. The new `publish` CLI command resolves report dir(s) from disk (path / arXiv ID / `--latest` / `--all` / interactive picker), loads `metadata.json` + `report.{md,html}`, and calls the same helper.

**Tech Stack:** Python 3.12+, Typer (CLI), Rich (console), Pydantic v2 (config/models), pytest (testing). All already present — no new dependencies.

## Global Constraints

- Python `>=3.12` (from `pyproject.toml`).
- No new dependencies. `typer`, `rich`, `pydantic`, `httpx` are all already in `pyproject.toml`.
- `enabled` is a config-only flag, never a publisher constructor param — always exclude it with `cfg.model_dump(exclude={"enabled"})` when instantiating a publisher (established pattern, `pipeline.py:559`).
- Report dirs live at `output/<YY-MM-slug>/` containing `report.md`, `report.html`, `metadata.json` (= `PaperReport.model_dump_json(indent=2)`), and optional `figures/`. The canonical dir-name function is `Storage._safe_filename(title, published_at)`.
- `Paper.id` holds the bare arXiv id (e.g. `2506.12345`) — this is the field to match for arXiv-ID resolution.
- Follow existing code style: `from __future__ import annotations` at the top of every module, module-level `logger = logging.getLogger(__name__)`, `console = Console()` in `cli.py`.
- Tests use `CliRunner` from `typer.testing`, `tmp_path` for isolation, `unittest.mock.patch` to mock `_load`. Real-git tests gate on `which git` and `pytest.skip` if absent (see `tests/test_publishers.py:152`).
- `docs/` is gitignored in this repo; use `git add -f` when committing the plan/spec (already done for the spec).

---

## File Structure

| File | Responsibility | Action |
|---|---|---|
| `src/ppagent/config.py` | Add `PublishConfig.publisher_configs()` — name→config-submodel mapping. | Modify |
| `src/ppagent/publishers/__init__.py` | Add `publish_report()` orchestration helper (confirm/iterate/publish/print, returns `{name: bool}`). | Modify |
| `src/ppagent/pipeline.py` | Thin `_publish_report` to delegate to `publish_report()`. | Modify |
| `src/ppagent/cli.py` | New `publish` `@app.command()` + private resolution helpers (`_resolve_report_dirs`, `_pick_report_interactively`). | Modify |
| `tests/test_publishers.py` | Tests for `publisher_configs()` and `publish_report()` + pipeline regression. | Modify |
| `tests/test_publish_cli.py` | CLI integration tests for the `publish` command. | Create |

Ordering rationale: Task 1 (`publisher_configs`) and Task 2 (`publish_report`) are the shared foundation. Task 3 (pipeline thin) validates the refactor before building the CLI on top. Task 4 (CLI command) consumes Tasks 1–2. Tasks 5–6 are the test files; their tests are written task-by-task alongside the code they cover (TDD), so each task below includes its own tests rather than deferring them to the end.

---

### Task 1: `PublishConfig.publisher_configs()`

**Files:**
- Modify: `src/ppagent/config.py` — add method to `PublishConfig` (class defined at `config.py:218-226`)
- Test: `tests/test_publishers.py`

**Interfaces:**
- Produces: `PublishConfig.publisher_configs(self) -> list[tuple[str, BaseModel]]` — returns `[("notion", self.notion), ("wechat", self.wechat), ("github_pages", self.github_pages)]`. Later tasks (`publish_report`, the CLI) call this to resolve name→config.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_publishers.py` (after the existing `test_github_pages_default_config`, around line 47):

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_publishers.py::test_publisher_configs_returns_all_three -v`
Expected: FAIL with `AttributeError: 'PublishConfig' object has no attribute 'publisher_configs'`

- [ ] **Step 3: Write minimal implementation**

In `src/ppagent/config.py`, add the method to `PublishConfig` (currently at lines 218-226). The class currently is:

```python
class PublishConfig(BaseModel):
    """Publishing configuration."""

    enabled: bool = False
    wechat: WechatPublishConfig = Field(default_factory=WechatPublishConfig)
    notion: NotionPublishConfig = Field(default_factory=NotionPublishConfig)
    github_pages: GithubPagesPublishConfig = Field(
        default_factory=GithubPagesPublishConfig
    )
```

Change it to:

```python
class PublishConfig(BaseModel):
    """Publishing configuration."""

    enabled: bool = False
    wechat: WechatPublishConfig = Field(default_factory=WechatPublishConfig)
    notion: NotionPublishConfig = Field(default_factory=NotionPublishConfig)
    github_pages: GithubPagesPublishConfig = Field(
        default_factory=GithubPagesPublishConfig
    )

    def publisher_configs(self) -> list[tuple[str, BaseModel]]:
        """Return [(name, config_submodel), ...] for all known publishers.

        Single source of truth for the publisher-name → config mapping used by
        both the automatic pipeline and the standalone ``ppagent publish``
        command. Adding a new built-in publisher means adding one tuple here
        (plus its config field above).
        """
        return [
            ("notion", self.notion),
            ("wechat", self.wechat),
            ("github_pages", self.github_pages),
        ]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_publishers.py::test_publisher_configs_returns_all_three -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/ppagent/config.py tests/test_publishers.py
git commit -m "feat: add PublishConfig.publisher_configs() name→config mapping"
```

---

### Task 2: `publish_report()` orchestration helper

**Files:**
- Modify: `src/ppagent/publishers/__init__.py` — add `publish_report()` function
- Test: `tests/test_publishers.py`

**Interfaces:**
- Consumes: `PublishConfig.publisher_configs()` (Task 1), `get_publisher(name, **kwargs)` (already in `__init__.py:24`), `list_publishers()` (already in `__init__.py:33`).
- Produces: `publish_report(config, report, *, md_content, html_content, report_dir=None, console=None, targets_override=None, prompt=True, dry_run=False) -> dict[str, bool]`. Task 3 (pipeline) and Task 4 (CLI) both call this.

**Stub publisher for tests:** Several tests need a no-op publisher that doesn't hit Notion/WeChat/git. Add a test-only fixture that registers a throwaway publisher by monkeypatching the registry dict directly (avoids polluting the global registry across test files).

- [ ] **Step 1: Write the failing tests**

Add these to `tests/test_publishers.py` (at the end of the file). First a helper + stub-publisher fixture:

```python
# ---------------------------------------------------------------------------
# publish_report() orchestration helper.
# ---------------------------------------------------------------------------


class _StubPublisher(PublisherBase):
    """No-op publisher for testing publish_report() without real backends.

    Records each call so tests can assert which publishers ran and in what
    order. ``should_raise`` simulates a publisher failure.
    """

    name = "_stub"

    def __init__(self, should_raise: bool = False) -> None:
        self.should_raise = should_raise
        self.calls: list[PaperReport] = []

    def publish(
        self,
        report: PaperReport,
        *,
        md_content: str,
        html_content: str,
        report_dir: Path | None = None,
    ) -> bool:
        self.calls.append(report)
        if self.should_raise:
            raise RuntimeError("stub failure")
        return True


@pytest.fixture
def stub_registry(monkeypatch):
    """Register two stub publishers under test-only names for one test.

    Returns a dict {name: _StubPublisher_instance} so the test can assert on
    which were called. Restores the real registry on teardown.
    """
    from ppagent.publishers import _PUBLISHER_REGISTRY
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stubs = {
        "_stub_a": _StubPublisher(),
        "_stub_b": _StubPublisher(should_raise=True),
    }
    # Register the class once; instances differ per name via get_publisher kwargs.
    monkeypatch.setitem(_PUBLISHER_REGISTRY, "_stub_a", _StubPublisher)
    monkeypatch.setitem(_PUBLISHER_REGISTRY, "_stub_b", _StubPublisher)
    _PUBLISHER_REGISTRY["_stub_a"].name = "_stub_a"
    _PUBLISHER_REGISTRY["_stub_b"].name = "_stub_b"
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
```

Now the behavior tests:

```python
def test_publish_report_respects_enabled_flags(sample_report, monkeypatch):
    """With no override, only publishers whose enabled=True run."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_a = _StubPublisher()
    stub_b = _StubPublisher()
    _PUBLISHER_REGISTRY["_stub_a"] = type(stub_a)
    _PUBLISHER_REGISTRY["_stub_a"].name = "_stub_a"
    _PUBLISHER_REGISTRY["_stub_b"] = type(stub_b)
    _PUBLISHER_REGISTRY["_stub_b"].name = "_stub_b"

    cfg = PublishConfig(enabled=True)
    # Make publisher_configs() return our stubs with controlled enabled flags.
    monkeypatch.setattr(
        cfg,
        "publisher_configs",
        lambda: [
            ("_stub_a", type("C", (), {"enabled": True})()),
            ("_stub_b", type("C", (), {"enabled": False})()),
        ],
    )
    try:
        result = publish_report(
            cfg,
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
    stub_a = _StubPublisher()
    _PUBLISHER_REGISTRY["_stub_a"] = type(stub_a)
    _PUBLISHER_REGISTRY["_stub_a"].name = "_stub_a"

    cfg = PublishConfig(enabled=True)
    monkeypatch.setattr(
        cfg,
        "publisher_configs",
        lambda: [("_stub_a", type("C", (), {"enabled": False})())],
    )
    try:
        result = publish_report(
            cfg,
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
    stub_a = _StubPublisher()
    _PUBLISHER_REGISTRY["_stub_a"] = type(stub_a)
    _PUBLISHER_REGISTRY["_stub_a"].name = "_stub_a"

    cfg = PublishConfig(enabled=True)
    monkeypatch.setattr(
        cfg,
        "publisher_configs",
        lambda: [("_stub_a", type("C", (), {"enabled": True})())],
    )
    try:
        result = publish_report(
            cfg,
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
    stub_ok = _StubPublisher(should_raise=False)
    stub_fail = _StubPublisher(should_raise=True)
    _PUBLISHER_REGISTRY["_stub_ok"] = type(stub_ok)
    _PUBLISHER_REGISTRY["_stub_ok"].name = "_stub_ok"
    _PUBLISHER_REGISTRY["_stub_fail"] = type(stub_fail)
    _PUBLISHER_REGISTRY["_stub_fail"].name = "_stub_fail"

    cfg = PublishConfig(enabled=True)
    monkeypatch.setattr(
        cfg,
        "publisher_configs",
        lambda: [
            ("_stub_ok", type("C", (), {"enabled": True})()),
            ("_stub_fail", type("C", (), {"enabled": True})()),
        ],
    )
    try:
        result = publish_report(
            cfg,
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


def test_publish_report_empty_targets_returns_empty(sample_report):
    """No override, none enabled → returns {} without error."""
    from ppagent.config import PublishConfig
    from ppagent.publishers import publish_report

    cfg = PublishConfig(enabled=True)  # all sub-publishers default enabled=False
    result = publish_report(
        cfg,
        sample_report,
        md_content="md",
        html_content="html",
        report_dir=Path("/tmp"),
        prompt=False,
    )
    assert result == {}


def test_publish_report_prompt_no_skips(sample_report):
    """A 'no' answer to the prompt publishes nothing and returns {}."""
    from ppagent.config import GithubPagesPublishConfig, PublishConfig
    from ppagent.publishers import _PUBLISHER_REGISTRY, publish_report
    import copy
    from unittest.mock import patch

    saved = copy.copy(_PUBLISHER_REGISTRY)
    stub_a = _StubPublisher()
    _PUBLISHER_REGISTRY["_stub_a"] = type(stub_a)
    _PUBLISHER_REGISTRY["_stub_a"].name = "_stub_a"

    cfg = PublishConfig(enabled=True)
    cfg.github_pages = GithubPagesPublishConfig(enabled=True)
    # Force publisher_configs to return our stub as enabled.
    import ppagent.publishers as pubmod

    orig = PublishConfig.publisher_configs
    PublishConfig.publisher_configs = lambda self: [
        ("_stub_a", type("C", (), {"enabled": True})())
    ]
    try:
        with patch("rich.console.Console.input", return_value="n"):
            result = publish_report(
                cfg,
                sample_report,
                md_content="md",
                html_content="html",
                report_dir=Path("/tmp"),
                prompt=True,
            )
    finally:
        PublishConfig.publisher_configs = orig
        _PUBLISHER_REGISTRY.clear()
        _PUBLISHER_REGISTRY.update(saved)

    assert result == {}
    assert len(stub_a.calls) == 0
```

Note: the imports needed at the top of `test_publishers.py` are `PublisherBase`, `PaperReport`, `Path`, `pytest` — check they're present. `PaperReport` and `Path` are already imported (lines 13-19). Add `PublisherBase`:

```python
from ppagent.publishers.base import PublisherBase
```

Add this import alongside the existing `from ppagent.publishers import get_publisher, list_publishers` (line 20).

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_publishers.py -k "publish_report" -v`
Expected: FAIL with `ImportError: cannot import name 'publish_report'`

- [ ] **Step 3: Write the implementation**

In `src/ppagent/publishers/__init__.py`, add the `publish_report` function. The file currently ends (lines 57-61) with the three built-in publisher imports. Add this **before** those imports (after the `load_custom_publishers` function, which ends at line 54), so the function is defined before it's potentially used:

```python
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
        targets = [(name, cfg) for name, cfg in config.publish.publisher_configs() if cfg.enabled]

    if not targets:
        logger.debug("No publishers selected (no override and none enabled).")
        return {}

    dest_labels = ", ".join(name.replace("_", " ").title() for name, _ in targets)

    if dry_run:
        console.print(f"[dim]Dry run:[/dim] would publish to {dest_labels}.")
        return {name: False for name, _ in targets}

    if prompt:
        try:
            answer = console.input(f"Publish this report to {dest_labels}? [y/N] ").strip().lower()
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
```

The type-checker imports (`AppConfig`, `PaperReport`, `Console`) are referenced only in string annotations, so guard them under `TYPE_CHECKING`. Add to the existing `if TYPE_CHECKING:` block at the top of the file (currently lines 10-12):

```python
if TYPE_CHECKING:
    from rich.console import Console
    from ppagent.config import AppConfig
    from ppagent.models import PaperReport
    from ppagent.publishers.base import PublisherBase
```

(The existing block already imports `PublisherBase`; merge rather than duplicate.)

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_publishers.py -k "publish_report" -v`
Expected: all 6 new tests PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ppagent/publishers/__init__.py tests/test_publishers.py
git commit -m "feat: add publish_report() orchestration helper in publishers package"
```

---

### Task 3: Thin `pipeline._publish_report` to delegate

**Files:**
- Modify: `src/ppagent/pipeline.py:506-576` — replace the inlined loop with a call to `publish_report()`
- Test: `tests/test_publishers.py`

**Interfaces:**
- Consumes: `publish_report()` (Task 2).
- Produces: no new interface — `_publish_report` keeps its existing signature (called from `pipeline.report` at line 478). Behavior unchanged: honors `publish.enabled`, prompts unless `prompt_publish=False`.

- [ ] **Step 1: Write the failing regression test**

Add to `tests/test_publishers.py`:

```python
# ---------------------------------------------------------------------------
# Pipeline regression: _publish_report delegates to publish_report().
# ---------------------------------------------------------------------------


def test_pipeline_publish_report_disabled_does_nothing(sample_report):
    """When publish.enabled=False, _publish_report returns without calling
    any publisher (early return preserved by the refactor)."""
    from ppagent.config import AppConfig
    from ppagent.pipeline import PaperPipeline
    from unittest.mock import patch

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
    from unittest.mock import patch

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
```

Note: `MagicMock` is already imported at the top of `test_cli.py` but not `test_publishers.py`. Add to `test_publishers.py` imports:

```python
from unittest.mock import MagicMock, patch
```

(The existing `test_publishers.py` has no `unittest.mock` import — add it near the other imports at the top.)

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_publishers.py -k "pipeline_publish_report" -v`
Expected: FAIL — the current `_publish_report` imports `get_publisher` internally and iterates the hardcoded `targets` list rather than calling `publish_report`, so the `mock_pub.assert_called_once()` assertion fails (and the disabled-path test may also fail if the current code path calls `get_publisher`).

- [ ] **Step 3: Implement the thinning**

In `src/ppagent/pipeline.py`, replace the body of `_publish_report` (lines 506-576). The current method spans from `def _publish_report(` through the end of the per-target `for` loop. Replace the entire method body with:

```python
    def _publish_report(
        self,
        report: PaperReport,
        *,
        md_content: str,
        html_content: str,
        report_dir: Path,
        prompt_publish: bool = True,
    ) -> None:
        """Run every enabled publisher against the freshly generated report.

        Delegates to :func:`ppagent.publishers.publish_report`, which owns the
        confirm → iterate → publish → print loop. The ``publish.enabled``
        master switch is checked here (not in the helper) so the helper stays
        reusable by the standalone ``ppagent publish`` CLI command, which
        applies its own master-flag rules (including the dry-run bypass).

        Args:
            prompt_publish: When True, ask for a y/N confirmation before
                publishing. Headless callers (the scheduler) pass False to
                publish without prompting.
        """
        if not self.config.publish.enabled:
            return

        from ppagent.publishers import publish_report

        publish_report(
            self.config,
            report,
            md_content=md_content,
            html_content=html_content,
            report_dir=report_dir,
            console=self.console,
            prompt=prompt_publish,
        )
```

This deletes: the `from ppagent.publishers import get_publisher` local import, the hardcoded `targets = [...]` list, the `enabled` filter, the `_confirm_publish` call (now inside the helper), the per-target `for` loop, and the `✓`/`✗` printing (now inside the helper). Keep `_confirm_publish` as a method on the class for now if anything else references it — check with a grep first (see Step 3b).

**Step 3b: Check whether `_confirm_publish` is still referenced.**

Run: `grep -n "_confirm_publish" src/ppagent/pipeline.py`

If the only references are inside the old `_publish_report` body (which you just replaced), the method is now dead code. **Leave it in place** rather than deleting — it's harmless and keeps the diff focused. (Deleting it is a separate cleanup; the spec scopes this task to the delegation refactor.)

- [ ] **Step 4: Run the regression tests**

Run: `uv run pytest tests/test_publishers.py -k "pipeline_publish_report" -v`
Expected: both PASS.

Then run the full existing publisher + pipeline test suites to confirm no regression:

Run: `uv run pytest tests/test_publishers.py tests/test_cli.py -v`
Expected: all PASS (including the existing `test_publish_copies_files_and_commits` real-git test and `test_cli_report_multiple_papers`).

- [ ] **Step 5: Commit**

```bash
git add src/ppagent/pipeline.py tests/test_publishers.py
git commit -m "refactor: thin pipeline._publish_report to delegate to publish_report()"
```

---

### Task 4: `ppagent publish` CLI command + resolution helpers

**Files:**
- Modify: `src/ppagent/cli.py` — add `publish` command and private helpers
- Test: `tests/test_publish_cli.py` (new file)

**Interfaces:**
- Consumes: `publish_report()` (Task 2), `list_publishers()` (`publishers/__init__.py:33`), `_normalize_paper_id` (`cli.py:54`), `_load` (`cli.py:36`), `Storage.list_reports` (`storage.py:78`), `Storage._safe_filename` (`storage.py:22`), `PaperReport.model_validate_json` (Pydantic).
- Produces: the `ppagent publish` CLI command.

This is the largest task. It's split into resolution helpers (4a), then the command itself (4b), each with its own tests.

- [ ] **Step 1: Create the test file with the first failing test (resolution by path)**

Create `tests/test_publish_cli.py`:

```python
"""Tests for the `ppagent publish` CLI command."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_publish_cli.py::test_publish_by_path -v`
Expected: FAIL — `publish` command doesn't exist yet; Typer reports "No such command 'publish'".

- [ ] **Step 3: Implement the resolution helpers + `publish` command**

In `src/ppagent/cli.py`, add the new command and helpers. Place them after the `report` command (which ends at line 284) and before the `run` command (line 290).

First, the resolution helpers (private functions, module-level):

```python
# ─── publish ─────────────────────────────────────────────────────────────────


def _load_report_from_disk(report_dir: Path) -> tuple[PaperReport, str, str]:
    """Load a report's metadata + rendered text from a report dir.

    Returns (report, md_content, html_content). Missing report.md/report.html
    default to empty strings (Notion/WeChat only need md; GitHub Pages needs
    the dir). A missing/corrupt metadata.json raises FileNotFoundError/ValidationError.
    """
    from ppagent.models import PaperReport

    meta_path = report_dir / "metadata.json"
    report = PaperReport.model_validate_json(meta_path.read_text(encoding="utf-8"))
    md_path = report_dir / "report.md"
    html_path = report_dir / "report.html"
    md_content = md_path.read_text(encoding="utf-8") if md_path.exists() else ""
    html_content = html_path.read_text(encoding="utf-8") if html_path.exists() else ""
    return report, md_content, html_content


def _resolve_report_dirs(
    report_arg: str | None,
    *,
    latest: bool,
    all_reports: bool,
    output_dir: Path,
    console: Console,
) -> list[Path]:
    """Resolve which report dir(s) to publish, per the CLI flags.

    Mutually-exclusive combinations and unknown names are rejected by the
    caller (the command) before this runs.
    """
    from ppagent.models import PaperReport

    storage = Storage(output_dir)

    if all_reports:
        dirs = [d for d in storage.list_reports() if (d / "metadata.json").exists()]
        if not dirs:
            console.print("[yellow]No reports found in output directory.[/yellow]")
        return dirs

    if latest:
        candidates = [d for d in storage.list_reports() if (d / "metadata.json").exists()]
        if not candidates:
            console.print("[yellow]No reports found in output directory.[/yellow]")
            return []
        # Newest metadata.json mtime; ties broken by lexicographically-highest name.
        return [max(candidates, key=lambda d: ((d / "metadata.json").stat().st_mtime, d.name))]

    if report_arg is not None:
        # Path form: an existing directory.
        as_path = Path(report_arg)
        if as_path.is_dir() and (as_path / "metadata.json").exists():
            return [as_path]
        # arXiv-ID form: scan output/*/metadata.json for a matching paper.id.
        arxiv_id = _normalize_paper_id(report_arg)
        matches: list[Path] = []
        for d in storage.list_reports():
            meta = d / "metadata.json"
            if not meta.exists():
                continue
            try:
                pr = PaperReport.model_validate_json(meta.read_text(encoding="utf-8"))
            except Exception:
                continue
            if pr.paper.id == arxiv_id:
                matches.append(d)
        if len(matches) == 1:
            return matches
        if not matches:
            raise typer.BadParameter(
                f"No report found for arXiv id '{arxiv_id}'. "
                f"Run `ppagent report {arxiv_id}` first."
            )
        raise typer.BadParameter(
            f"Multiple reports match arXiv id '{arxiv_id}':\n  "
            + "\n  ".join(str(m) for m in matches)
        )

    # No arg, no flags → interactive picker.
    return _pick_report_interactively(storage, console)


def _pick_report_interactively(storage: Storage, console: Console) -> list[Path]:
    """Numbered menu of existing reports; returns the chosen one (or [])."""
    from ppagent.models import PaperReport

    dirs = [d for d in storage.list_reports() if (d / "metadata.json").exists()]
    if not dirs:
        console.print(
            "[yellow]No reports found. Run [bold]ppagent report <paper-id>[/bold] first.[/yellow]"
        )
        return []

    table = Table(title="Available reports")
    table.add_column("#", style="cyan", justify="right")
    table.add_column("Title")
    table.add_column("arXiv ID")
    table.add_column("Published")
    for idx, d in enumerate(dirs, 1):
        try:
            pr = PaperReport.model_validate_json(
                (d / "metadata.json").read_text(encoding="utf-8")
            )
            title = pr.paper.title
            arxiv_id = pr.paper.id
            published = pr.paper.published_at.strftime("%Y-%m-%d") if pr.paper.published_at else "?"
        except Exception:
            title, arxiv_id, published = d.name, "?", "?"
        table.add_row(str(idx), title, arxiv_id, published)
    console.print(table)

    try:
        choice = typer.prompt("Publish which report? (number)", default="1")
        idx = int(choice) - 1
    except (ValueError, EOFError, KeyboardInterrupt):
        console.print("[yellow]Skipped.[/yellow]")
        return []
    if 0 <= idx < len(dirs):
        return [dirs[idx]]
    console.print("[red]Invalid selection.[/red]")
    return []
```

Then the command itself:

```python
@app.command()
def publish(
    report: Optional[str] = typer.Argument(
        None, help="Report to publish: a report-dir path or an arXiv ID."
    ),
    to: list[str] = typer.Option(
        [], "--to", help="Publisher name (repeatable). Default: all enabled."
    ),
    latest: bool = typer.Option(
        False, "--latest", help="Publish the most recent report in output/."
    ),
    all_reports: bool = typer.Option(
        False, "--all", help="Publish every report in output/."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Show what would be published, do nothing."
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y", help="Skip the confirmation prompt."
    ),
) -> None:
    """Publish an already-generated report to one or more publishers.

    Resolves a report from disk (by path, arXiv ID, --latest, --all, or an
    interactive picker) and sends it to the configured publishers. By default
    runs every publisher whose `publish.<name>.enabled` is true; use `--to` to
    target a specific one regardless of its enabled flag.

    Examples:
      ppagent publish 2506.12345 --to github_pages
      ppagent publish ./output/25-06-My-Paper --yes
      ppagent publish --latest --to notion
      ppagent publish --all --dry-run
    """
    from ppagent.publishers import list_publishers, publish_report

    cfg = _load()

    # Mutual exclusivity.
    flags = sum([latest, all_reports])
    if flags > 1 or (flags and report is not None):
        raise typer.BadParameter(
            "Pass a report path/ID, or --latest, or --all — not multiple."
        )

    # Validate --to names up front (before any disk work).
    available = list_publishers()
    for name in to:
        if name not in available:
            raise typer.BadParameter(
                f"Unknown publisher '{name}'. Available: {', '.join(available)}"
            )

    output_dir = cfg.output_dir
    resolved = _resolve_report_dirs(
        report,
        latest=latest,
        all_reports=all_reports,
        output_dir=output_dir,
        console=console,
    )
    if not resolved:
        return  # nothing to do (message already printed)

    # Master flag (dry-run bypasses — it does nothing).
    if not cfg.publish.enabled and not dry_run:
        console.print(
            "[red]Publishing is disabled in config.[/red] Enable it with "
            "[bold]ppagent config[/bold] or set `publish.enabled = true`."
        )
        raise typer.Exit(1)

    targets_override = list(to) if to else None

    # Dry-run: print the matrix, call no publisher.
    if dry_run:
        for d in resolved:
            try:
                rep, _md, _html = _load_report_from_disk(d)
            except Exception as exc:
                console.print(f"[yellow]Skipping {d.name}: {exc}[/yellow]")
                continue
            label = f"\"{rep.paper.title}\" ({rep.paper.id})"
            if targets_override:
                dests = ", ".join(targets_override)
            else:
                dests = ", ".join(
                    n for n, c in cfg.publish.publisher_configs() if c.enabled
                ) or "(none enabled)"
            console.print(f"[dim]would publish[/dim] {label} → {dests}")
        return

    has_errors = False
    for d in resolved:
        try:
            rep, md_content, html_content = _load_report_from_disk(d)
        except FileNotFoundError:
            console.print(f"[yellow]Skipping {d}: missing metadata.json[/yellow]")
            has_errors = True
            continue
        except Exception as exc:
            console.print(f"[yellow]Skipping {d}: {exc}[/yellow]")
            has_errors = True
            continue

        console.print(f"\n[bold]Publishing:[/bold] \"{rep.paper.title}\"")
        results = publish_report(
            cfg,
            rep,
            md_content=md_content,
            html_content=html_content,
            report_dir=d,
            console=console,
            targets_override=targets_override,
            prompt=not yes,
            dry_run=False,
        )
        if any(not ok for ok in results.values()):
            has_errors = True

    if has_errors:
        raise typer.Exit(1)
```

Add the import for `PaperReport` at the top of `cli.py` — check the existing imports (lines 12-20). `Storage` is imported; `PaperReport` is not (it's currently imported lazily inside functions). Follow the lazy-import pattern: the helpers above import `PaperReport` inside the function body (already done in the code above). No top-level import change needed.

- [ ] **Step 4: Run the first test to verify it passes**

Run: `uv run pytest tests/test_publish_cli.py::test_publish_by_path -v`
Expected: PASS.

- [ ] **Step 5: Add and run the remaining CLI tests**

Append the rest of the tests to `tests/test_publish_cli.py`:

```python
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
    """A 'no' to the prompt publishes nothing and exits 0."""
    runner = CliRunner()
    output_dir = Path(mock_config.report.output_dir)
    report_dir = _make_report_dir(output_dir, "Confirm Paper", "2506.00005")
    mock_config.publish.enabled = True

    with (
        patch("ppagent.cli._load", return_value=mock_config),
        patch("ppagent.publishers.publish_report") as mock_pub,
    ):
        mock_pub.return_value = {}
        result = runner.invoke(
            app, ["publish", str(report_dir), "--to", "github_pages"], input="n\n"
        )

    assert result.exit_code == 0, result.stdout
    # publish_report is still called (it owns the prompt); it returns {} on "no".
    mock_pub.assert_called_once()
    assert mock_pub.call_args.kwargs["prompt"] is True
    assert "Publishing skipped" in result.stdout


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
```

Run: `uv run pytest tests/test_publish_cli.py -v`
Expected: all 11 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add src/ppagent/cli.py tests/test_publish_cli.py
git commit -m "feat: add ppagent publish CLI command with path/arxiv-id/latest/all/picker resolution"
```

---

### Task 5: Update README command table + final verification

**Files:**
- Modify: `README.md:73-84` (the "All commands" table) — add the `publish` row
- No test (documentation only)

- [ ] **Step 1: Add the publish row to the README command table**

In `README.md`, the "All commands" table (inside the `<details>` block, lines 73-84) currently lists `report`, `run`, `search`, `config`, `config show`. Add a `publish` row after the `run` row:

The current table:

```markdown
| Command | What it does |
|---------|--------------|
| `ppagent report arxiv:xxxx.xxxxx` | Generate a full report for one or more papers |
| `ppagent run` | Search today's trending papers by your profile, then report each match |
| `ppagent search` | Just discover & rank papers (no report) |
| `ppagent config` | Interactive settings menu (LLM, profile, output, scheduler) |
| `ppagent config show` | Print the active configuration |
```

Change to:

```markdown
| Command | What it does |
|---------|--------------|
| `ppagent report arxiv:xxxx.xxxxx` | Generate a full report for one or more papers |
| `ppagent run` | Search today's trending papers by your profile, then report each match |
| `ppagent publish` | Publish an already-generated report to the web (GitHub Pages / Notion / WeChat) |
| `ppagent search` | Just discover & rank papers (no report) |
| `ppagent config` | Interactive settings menu (LLM, profile, output, scheduler) |
| `ppagent config show` | Print the active configuration |
```

- [ ] **Step 2: Run the full test suite**

Run: `uv run pytest -v`
Expected: all tests PASS (existing + the 18 new ones across `test_publishers.py` and `test_publish_cli.py`).

- [ ] **Step 3: Verify the CLI help renders the new command**

Run: `uv run ppagent publish --help`
Expected: prints the command's docstring and the `--to`/`--latest`/`--all`/`--dry-run`/`--yes` options.

Run: `uv run ppagent --help`
Expected: `publish` appears in the command list.

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: add ppagent publish to the README command table"
```

---

## Self-Review

**1. Spec coverage:**

| Spec section | Covered by |
|---|---|
| CLI surface (`REPORT`, `--to`, `--latest`, `--all`, `--dry-run`, `--yes`) | Task 4 |
| Mutual exclusivity | Task 4 (command body) |
| Interactive picker | Task 4 (`_pick_report_interactively`) |
| `publish_report()` helper + signature | Task 2 |
| `targets_override` ignores `enabled` | Task 2 (test `test_publish_report_targets_override_ignores_enabled`) |
| `dry_run` returns `{name: False}`, calls nothing | Task 2 (test `test_publish_report_dry_run_calls_nothing`) |
| `PublishConfig.publisher_configs()` | Task 1 |
| Pipeline thinning | Task 3 |
| Master flag respected (exit 1), dry-run bypasses | Task 4 (tests `test_publish_master_flag_disabled`, `test_publish_dry_run`) |
| Empty target set → exit 0 | Task 2 (`test_publish_report_empty_targets_returns_empty`) + Task 4 (helper returns `{}`, no error) |
| Per-target failures non-fatal, exit 1 if any fail | Task 2 (`test_publish_report_returns_per_target_map`) + Task 4 (`has_errors` + `typer.Exit(1)`) |
| arXiv-ID resolution via local scan, no network | Task 4 (`_resolve_report_dirs`, test `test_publish_by_arxiv_id` patches `hf.paper_info`) |
| `--all` skips missing-metadata dirs | Task 4 (test `test_publish_all`) |
| Unknown `--to` → error listing available | Task 4 (test `test_publish_unknown_to`) |
| Confirmation prompt, `--yes` skips | Task 4 (tests `test_publish_confirm_no`, `test_publish_by_path` uses `--yes`) |
| All 17 spec tests | Tasks 1–4 (test counts: 1 + 6 + 2 regression + 11 CLI = 20; superset of the 17) |

No gaps.

**2. Placeholder scan:** No TBD/TODO/"add error handling" placeholders. Every code step shows the actual code. ✓

**3. Type consistency:** `publish_report` signature is identical across Task 2 (definition), Task 3 (pipeline call), and Task 4 (CLI call): `(config, report, *, md_content, html_content, report_dir, console, targets_override, prompt, dry_run)`. `publisher_configs()` returns `list[tuple[str, BaseModel]]` in both Task 1 (definition) and Task 4 (dry-run call `cfg.publish.publisher_configs()`). `_load_report_from_disk` returns `tuple[PaperReport, str, str]` in both definition and call sites. ✓
