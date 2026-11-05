# ppagent development guide

This repository ships one plugin, `plugins/ppagent/`, for three coding agents. The agent
that installs it does the reading and writing; the repository holds instructions (skills
and reference docs) and small helper scripts. There is no LLM client and no API key
anywhere, and there should never be one again.

## Layout

- `plugins/ppagent/skills/paper-report/`: the core skill. `SKILL.md` is the workflow,
  `references/*.md` hold the report templates and rules, `scripts/` the helpers, and
  `assets/` the HTML templates.
- `plugins/ppagent/skills/paper-daily/` and `paper-publish/`: thin skills that call the
  scripts in `paper-report/scripts/`.
- Manifests: `plugins/ppagent/.claude-plugin/`, `.codex-plugin/`, `.antigravity-plugin/`.
  Marketplaces: `.claude-plugin/marketplace.json` (Claude Code) and
  `.agents/plugins/marketplace.json` (Codex) at the repository root. Antigravity installs
  from the plugin folder directly.
- `tests/`: pytest for the scripts and for the plugin structure.

## Rules for the scripts

- Standard library only, Python 3.9+. No f-string tricks newer than 3.9, no `match`.
  `tests/test_plugin_layout.py` parses every script with the 3.9 grammar and checks imports.
- Scripts run from the user's workspace by absolute path and write only below the working
  directory (`ensure_outside_plugin` guards this). Never assume the plugin folder is writable.
- Network goes through `ppagent_common.http_get`/`http_get_json`. Tests never touch the
  network: monkeypatch those names in the script module under test.
- Errors the agent must act on are `PpagentError` with a sentence that says what to do.
- Output is plain text meant for an agent to read: short labeled lines, no colors.

## Rules for the skills

- Keep each `description` under about 300 characters and put the trigger words first:
  Codex truncates longer catalog descriptions. Antigravity requires `name` to equal the
  folder name.
- Refer to scripts as `<scripts>/name.py` and keep the sentence that defines `<scripts>`
  for Claude Code (`${CLAUDE_PLUGIN_ROOT}/...`) and for other agents (relative to the
  SKILL.md). `allowed-tools` uses the `${CLAUDE_PLUGIN_ROOT}` form.
- `SKILL.md` stays short; detail goes into `references/`, which the skill names
  explicitly. Every reference file must be referenced from somewhere.
- `references/deep-read.md` is the English version of a prompt written by 无敌喵喵 on
  Zhihu. Keep the attribution, all twelve questions and the voice rules.
- Write instructions in the voice the reports must have: concrete, short sentences, few
  dashes, no "it's not X, it's Y".

## Versioning

`VERSION` in `ppagent_common.py`, the three plugin manifests and the Claude marketplace
entry carry the same version; `test_manifests_agree` enforces it. Bump them together.

## Checks before committing

```bash
uv run pytest
uv run ruff check plugins tests
claude plugin validate ./plugins/ppagent && claude plugin validate .
agy plugin validate ./plugins/ppagent --strict
```

To see what Codex exposes, install into a throwaway home:
`CODEX_HOME=$(mktemp -d) codex plugin marketplace add "$PWD" && codex plugin add ppagent@daily-paper-reading`,
then `codex debug prompt-input hi` lists the skills it would show the model.
