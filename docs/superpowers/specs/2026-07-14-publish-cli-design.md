# Standalone `ppagent publish` Command

## Summary

Add a `ppagent publish` CLI command that takes an **already-generated** report
sitting on disk and sends it to one or more registered publishers
(`github_pages` / `notion` / `wechat`). Today publishing only happens as an
automatic side-effect inside `report`/`run` (`pipeline._publish_report`); there
is no way to (re-)publish an existing report on demand without regenerating it.

The design also extracts the pipeline's confirm → iterate → publish → print
loop into a shared `publish_report()` helper so the CLI and the pipeline share
one implementation, and introduces `PublishConfig.publisher_configs()` as the
single source of truth for the publisher-name → config-submodel mapping (today
that mapping is a hardcoded `targets` list inside `pipeline._publish_report`).

**Approach chosen: B — shared orchestration helper.** See "Alternatives
considered" at the end for why A (CLI-only) and C (registry-driven
auto-discovery) were rejected.

**Scope (decided in brainstorming):**

| Concern | Decision |
|---|---|
| What the command does | **Standalone publish of an existing on-disk report.** No new backend; reuses the existing publisher registry. |
| Report input forms | **All four:** path to report dir, arXiv ID (resolved by local scan, no network), `--latest`, `--all`, plus an interactive picker when given nothing. |
| Publisher selection | **Config + `--to` override.** Default: every publisher whose `publish.<name>.enabled = true` (mirrors the pipeline). `--to NAME` (repeatable) publishes to a specific one regardless of its `enabled` flag. |
| Master flag & confirmation | **Respect `publish.enabled`, add a `y/N` prompt.** Fully consistent with the pipeline's existing behavior. `--dry-run` bypasses both (it does nothing). |
| New backends / config / TUI | **Out of scope.** No new publisher, no new config sub-model, no TUI menu changes. |
| Dead `load_custom_publishers` | **Left untouched.** Wiring it up is a separate concern. |

---

## 1. CLI Surface

```
ppagent publish [REPORT] [--to NAME]... [--latest] [--all] [--dry-run] [--yes]
```

| Argument / flag | Purpose |
|---|---|
| `REPORT` (optional positional) | A report-dir path (e.g. `output/25-06-My-Paper`) **or** an arXiv ID in any form `_normalize_paper_id` already handles (`2506.12345`, `arxiv:...`, `https://arxiv.org/abs/...`, HF URL). |
| `--to NAME` (repeatable) | Publish only to the named publisher(s), ignoring their `enabled` flag. Default (no `--to`): every publisher whose `publish.<name>.enabled = true`. |
| `--latest` | Publish the single most recently modified report dir in `output/`. |
| `--all` | Publish every report dir in `output/` (skips any missing `metadata.json` with a warning). |
| `--dry-run` | Resolve and print what *would* be published (reports × targets), but call no publisher. Bypasses the master-flag check and the confirmation. |
| `--yes` / `-y` | Skip the `y/N` confirmation prompt (scripting / CI). |

**Mutual exclusivity:** `--all` and `--latest` together, or either combined
with a positional `REPORT`, is an error (`typer.BadParameter`, exit 2).

**Interactive picker:** with no positional, no `--latest`, and no `--all`,
launch a numbered menu (title + arXiv id + date, read from each dir's
`metadata.json`) and prompt for a number. Empty `output/` → "No reports found.
Run `ppagent report <paper-id>` first." + exit 0.

---

## 2. Architecture — the shared helper

### 2.1 `PublishConfig.publisher_configs()` — single source of truth

Today `pipeline._publish_report` (`pipeline.py:533-537`) hardcodes:

```python
targets = [
    ("notion", self.config.publish.notion),
    ("wechat", self.config.publish.wechat),
    ("github_pages", self.config.publish.github_pages),
]
```

This becomes a method on `PublishConfig` (`config.py`), so both the pipeline
and the CLI resolve name → config-submodel in one place:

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
        both the automatic pipeline and the standalone `ppagent publish` command.
        """
        return [
            ("notion", self.notion),
            ("wechat", self.wechat),
            ("github_pages", self.github_pages),
        ]
```

### 2.2 `publish_report()` — shared orchestration helper

New function in `publishers/__init__.py`. Holds the confirm → iterate →
instantiate → publish → print core currently inlined in
`pipeline._publish_report` (`pipeline.py:506-576`):

```python
def publish_report(
    config: AppConfig,
    report: PaperReport,
    *,
    md_content: str,
    html_content: str,
    report_dir: Path | None = None,
    console: Console | None = None,
    targets_override: list[str] | None = None,
    prompt: bool = True,
    dry_run: bool = False,
) -> dict[str, bool]:
    """Run publishers against a report and report per-target success.

    Mirrors the pipeline's behavior: confirm before pushing (unless
    prompt=False), instantiate each target publisher from its config
    sub-model, invoke it, and print per-target results. A publisher failure
    is logged but never aborts sibling publishers.

    Args:
        config: AppConfig — read for ``config.publish`` and the name→config map.
        report: the in-memory PaperReport (publishers may read paper.title etc.).
        md_content / html_content: the report's rendered text (from disk for the
            CLI, in-memory for the pipeline).
        report_dir: on-disk dir holding report.html/md/metadata.json/figures/.
            File-based publishers (GitHub Pages) require it; webhook publishers
            may ignore it.
        console: rich Console for output. If None, a default is created.
        targets_override: when given, publish ONLY to these publisher names,
            ignoring their ``enabled`` flag. Used by ``ppagent publish --to``.
            A name not present in ``publisher_configs()`` raises ``KeyError``
            (the CLI validates against ``list_publishers()`` first, so this is
            a defensive check for direct API callers).
        prompt: when True, ask a y/N confirmation before publishing. The
            scheduler / ``--yes`` path passes False.
        dry_run: resolve targets and print what would happen, but do not call
            any publisher. Returns {name: False} for each resolved target.

    Returns:
        {publisher_name: success_bool} for each attempted target. Empty dict
        when no targets are selected. The CLI uses this to compute its exit code.
    """
```

**Target resolution (inside `publish_report`):**

- `targets_override` given → use exactly those names. For each, fetch its
  config via `config.publish.publisher_configs()`; a name with no matching
  config raises `KeyError`. The CLI validates names against
  `list_publishers()` *before* calling, so this is a defensive check for direct
  API callers. Ignore `enabled`.
- No override → `enabled = [(name, cfg) for name, cfg in config.publish.publisher_configs() if cfg.enabled]`.
- Empty target set → log "no publishers selected" and return `{}`.

**Per-target loop** (carried over verbatim from `pipeline._publish_report`):
for each `(name, cfg)`, instantiate via
`get_publisher(name, **cfg.model_dump(exclude={"enabled"}))` (the `enabled`
flag is config-only, not a ctor param), call `.publish(report, md_content=...,
html_content=..., report_dir=...)`, catch any exception → `False`, print
`✓`/`✗` per target. Returns the `{name: bool}` map.

**Confirmation:** when `prompt=True` and not `dry_run`, build the destination
label string and ask `y/N`. EOF / Ctrl-C / anything-but-yes → return `{}`
("Publishing skipped."). This reuses the pipeline's `_confirm_publish`
behavior; the helper owns its own confirm so it's self-contained.

### 2.3 Pipeline thinned to a wrapper

`pipeline._publish_report` keeps its `publish.enabled` early-return (it has
the console and the config right there) but delegates the loop:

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

The `publish.enabled` check stays in the pipeline method (not the helper) so
the helper is reusable by the CLI, which performs its own master-flag check
(see §3) — including the dry-run-bypasses-master-flag rule.

---

## 3. CLI command implementation (`cli.py`)

New `@app.command()` mirroring the existing `report` command's structure
(`_load()` for config, module-level `console`, `typer.Exit(1)` on failure):

```python
@app.command()
def publish(
    report: Optional[str] = typer.Argument(
        None, help="Report to publish: a report-dir path or an arXiv ID."
    ),
    to: list[str] = typer.Option(
        [], "--to", help="Publisher name (repeatable). Default: all enabled."
    ),
    latest: bool = typer.Option(False, "--latest", help="Publish the most recent report."),
    all_reports: bool = typer.Option(False, "--all", help="Publish every report in output/."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would publish, do nothing."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt."),
) -> None:
    """Publish an already-generated report to one or more publishers."""
```

### 3.1 Resolution flow (private helpers in `cli.py`)

1. **Mutual-exclusivity check** — `--all` + `--latest`, or either with a
   positional `REPORT` → `typer.BadParameter`, exit 2.
2. **Validate `--to` names** against `list_publishers()` up front (before any
   disk work). Unknown name → `typer.BadParameter` listing available names.
3. **Resolve report dirs** → `list[Path]`:
   - `--all` → `Storage(cfg.output_dir).list_reports()`, filtered to dirs
     containing `metadata.json` (others skipped with a warning).
   - `--latest` → the single dir whose `metadata.json` has the newest `mtime`
     (ties broken by lexicographically-highest dir name for determinism).
   - positional given → `_resolve_one(report)`:
     - if `Path(report)` exists and is a dir (or resolves to one containing
       `report.html`/`metadata.json`) → use it directly.
     - else treat as arXiv ID via `_normalize_paper_id`, then scan every
       `output/*/metadata.json`, parse `paper.id`, match the bare arXiv id.
       **No network call** — purely local. One match → use; zero → error
       "no report found for {id}, run `ppagent report {id}` first"; multiple
       → error listing the matches (defensive; shouldn't normally happen).
   - no positional, no flag → interactive picker (numbered menu via `console`).
4. **Load each resolved report dir from disk:**
   - `report_obj = PaperReport.model_validate_json((dir / "metadata.json").read_text())`
   - `md_content = (dir / "report.md").read_text()` if present else `""`
   - `html_content = (dir / "report.html").read_text()` if present else `""`

### 3.2 Master flag, dry-run, confirmation, exit code

- **Master flag:** if `not cfg.publish.enabled` **and not `dry_run`** → print
  "Publishing is disabled in config. Enable it with `ppagent config` or set
  `publish.enabled = true`." and exit 1. (Dry-run bypasses this — it does
  nothing, so it's safe to run regardless.)
- **Target set:** compute via `publish_report`'s `targets_override=list(to)`
  if `--to` given, else None (enabled-based). If empty and not `dry_run` →
  "No publishers enabled. Configure one with `ppagent config`, or use
  `--to <name>`." + exit 0 (not an error).
- **Dry-run:** print the resolved reports × targets matrix (one line per
  report: title, arXiv id, → target names) and exit 0. No publisher called.
- **Confirmation:** if not `yes` and not `dry_run` → `y/N` prompt listing the
  destinations (reuses the helper's confirm). A "no" / EOF → exit 0
  ("Publishing skipped.").
- **Publish:** call
  `publish_report(cfg, report_obj, md_content=..., html_content=..., report_dir=dir,
   console=console, targets_override=list(to) or None, prompt=False, dry_run=False)`.
- **Exit code:** `1` if any target returned `False` across any report, else
  `0`. Multi-report runs continue on per-report failure (mirrors the `report`
  command's `has_errors` pattern).

### 3.3 Interactive picker

Only when the user runs bare `ppagent publish`. Uses `console.print` to list
reports as a numbered table (title, arXiv id, date from `metadata.json`),
then `typer.prompt` for the number. Empty `output/` → "No reports found. Run
`ppagent report <paper-id>` first." + exit 0.

---

## 4. Error handling & edge cases

**Resolution errors (exit 2 / `BadParameter`):**
- `--all` + `--latest` together, or either combined with a positional `REPORT`.
- Unknown `--to NAME` (not in `list_publishers()`) — caught up front, before
  any disk work, listing available names.
- Positional that's neither an existing path nor matches any report's arXiv ID.

**Per-report soft failures (warn + skip under `--all`; error under single arg):**
- A resolved dir missing `metadata.json` (can't load `PaperReport`).
- `metadata.json` present but corrupt / fails Pydantic validation.
- `report.html` / `report.md` missing — load as empty string and proceed
  (Notion/WeChat only need `md_content`; GitHub Pages needs `report_dir` and
  tolerates missing files). Log a warning so it's visible.

**Publish-time failures (per-target, non-fatal — carried over from the pipeline):**
- A publisher raises → caught, logged, recorded as `False`, next publisher
  continues. This is the `try/except` in `pipeline.py:566-576`; the shared
  helper keeps it.
- A publisher's `validate_config()` returns `False` (e.g. GitHub Pages with
  empty `repo_path`) → `publish()` returns `False`, counted as failure. No
  crash.

**Master flag & dry-run:**
- `publish.enabled = false` → exit 1 with an actionable message pointing to
  `ppagent config`. **Dry-run bypasses this** (it does nothing, so it's a safe
  "what would happen?" even when publishing is off).
- Empty target set (no `--to`, none enabled) → exit 0 with a message. Under
  `--dry-run`, still print the (empty) target list and exit 0.

**Confirmation:**
- `--yes` skips the prompt. Non-interactive stdin (EOF) → treat as "no",
  exit 0, same as the pipeline's `_confirm_publish`.

---

## 5. Testing

Following existing conventions: `CliRunner` for CLI, `tmp_path` for isolation,
real-git-repo for publisher behavior, `unittest.mock.patch` for `_load`.

### 5.1 New file `tests/test_publish_cli.py` — CLI integration

1. **`test_publish_by_path`** — fake report dir under `tmp_path/output/`;
   `publish <path> --to github_pages --yes` with a mocked publisher → exit 0,
   correct `report_dir`/`report` passed, `--to` overrode the enabled flag.
2. **`test_publish_by_arxiv_id`** — same fake dir; `publish 2506.12345 --to notion --yes`
   → scanned `metadata.json`, matched `paper.id`, published. No network mock
   (local scan only).
3. **`test_publish_latest`** — two dirs with different `mtime`s; `--latest --yes`
   publishes only the newer one.
4. **`test_publish_all`** — three dirs; `--all --yes` publishes all three,
   continues past one missing-`metadata.json` dir (skipped + warned), exit 0.
5. **`test_publish_dry_run`** — `publish <path> --to github_pages --dry-run` →
   exit 0, prints the report×targets matrix, no publisher called. Works even
   with `publish.enabled = false`.
6. **`test_publish_master_flag_disabled`** — `publish.enabled = false`, no
   `--dry-run` → exit 1 with the "Publishing is disabled" message.
7. **`test_publish_confirm_no`** — stdin "n" → exit 0, "Publishing skipped.",
   no publisher called.
8. **`test_publish_unknown_to`** — `--to notionn` → exit non-zero, error
   mentions available publishers.
9. **`test_publish_mutually_exclusive`** — `--all --latest`, and
   `--all <positional>` → both exit non-zero.
10. **`test_publish_interactive_picker`** — no positional/flag, stdin "1" with
    two reports present → publishes the first. Empty `output/` → "No reports
    found" + exit 0.

### 5.2 New tests in `tests/test_publishers.py` — helper & config method

11. **`test_publisher_configs_returns_all_three`** —
    `PublishConfig().publisher_configs()` returns
    `[("notion", ...), ("wechat", ...), ("github_pages", ...)]`, each the
    right sub-model type.
12. **`test_publish_report_respects_enabled_flags`** — two publishers
    configured, one `enabled`, one not; `publish_report()` with no override
    only calls the enabled one (stub publishers under test-only names, or
    mock `get_publisher`).
13. **`test_publish_report_targets_override_ignores_enabled`** —
    `targets_override=["github_pages"]` with `github_pages.enabled = false` →
    still publishes to it.
14. **`test_publish_report_dry_run_calls_nothing`** — `dry_run=True` →
    resolves targets, returns `{name: False}`, no side effects.
15. **`test_publish_report_returns_per_target_map`** — one publisher succeeds,
    one raises → returns `{"a": True, "b": False}`.
16. **`test_publish_report_empty_targets_exit_clean`** — no override, none
    enabled → returns `{}`, no exception.

### 5.3 Pipeline regression (extend `test_publishers.py` or `test_cli.py`)

17. **`test_pipeline_publish_report_still_works`** — the thinned
    `_publish_report` still honors `publish.enabled = false` (early return,
    no call) and still publishes when enabled + `prompt_publish=False`. Guards
    the refactor.

### 5.4 Stub publisher helper

For tests 12–16, register a no-op `TestPublisher` under a throwaway name via
`@register_publisher` in a fixture (or monkeypatch the registry), so tests
don't hit real Notion/WeChat/git. The existing `sample_report` and
`_make_report_dir` fixtures in `test_publishers.py` are reused for report data.

---

## 6. Files touched

| File | Change |
|---|---|
| `src/ppagent/cli.py` | New `publish` `@app.command()` + private resolution helpers (`_resolve_one`, interactive picker). Reuses `_normalize_paper_id`, `_load`, `console`. |
| `src/ppagent/publishers/__init__.py` | New `publish_report()` orchestration helper. |
| `src/ppagent/config.py` | New `PublishConfig.publisher_configs()` method. |
| `src/ppagent/pipeline.py` | Thin `_publish_report` to delegate to `publish_report()`; delete the inlined loop + hardcoded `targets` list. |
| `tests/test_publish_cli.py` | New — tests 1–10. |
| `tests/test_publishers.py` | Add tests 11–17. |

No new dependencies (`httpx`, `rich`, `typer`, `pydantic` all already present).
No changes to `pyproject.toml`, config models, TUI, or templates.

---

## Alternatives considered

- **A — CLI-only (inline the publish loop in the command).** Rejected: it
  duplicates ~40 lines of confirm/iterate/publish/print logic already in
  `pipeline._publish_report`, plus the hardcoded `targets` list — the two
  copies would drift.
- **C — Registry-driven auto-discovery (derive the publisher list from
  `list_publishers()` by looking up `cfg.publish.<name>` by convention).**
  Rejected as over-engineering for three built-in publishers with a fixed
  config shape: the name→attribute convention is fragile (a publisher named
  `github_pages` must map to `cfg.publish.github_pages`), and it's more
  machinery than the current set justifies. B's explicit
  `publisher_configs()` is trivially upgradeable to C later if custom
  publishers ever matter.
