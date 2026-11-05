<div align="center">

# ppagent

**Read arXiv papers inside your coding agent.**

A plugin for **Claude Code**, **Codex** and **Antigravity**. Give your agent an arXiv id and
it writes an illustrated report: a 12-question deep read for method papers, a structured
review with a severity-tagged critique for the rest. No API keys, no separate LLM bill: the
agent you already use does the reading, and small standard-library Python scripts handle
fetching, checking and rendering.

[Install](#install) · [Use](#use) · [Report modes](#report-modes) · [Settings](#settings) · [How it works](#how-it-works)

</div>

<p align="center">
  <img src="assets/report-top.png" alt="A deep-read report for arXiv:2606.01075: badges, title, authors, links, keywords, TL;DR and the first section" width="760">
</p>
<p align="center"><em>A real deep read of <a href="https://arxiv.org/abs/2606.01075">arXiv:2606.01075</a>, written by Claude Code with this plugin.
Full report: <a href="examples/26-05-On-the-Generalization-Gap-in-Self-Evolving-Language-Model-Reasoning/report.md">examples/</a>.</em></p>

---

## What it does

| Skill | What it does |
|-------|--------------|
| `paper-report` | Fetches a paper (arXiv HTML with tables, math and figures; PDF fallback), classifies it, researches related work, and writes `report.md` plus a self-contained `report.html`. |
| `paper-daily` | Ranks Hugging Face Daily Papers (one day or trending) against your research profile, writes a digest, and reports on the best matches. |
| `paper-publish` | Publishes reports to your GitHub Pages site and rebuilds a searchable index. |

Each report lands in `paper-reports/<YY-MM-Title>/` in your workspace:

```
report.html    the report to read or publish (sidebar TOC, figures, MathJax, light/dark)
report.md      the same report as Markdown
analysis.md    what the agent wrote (front matter + sections); edit it and re-render
paper.md       the paper's full text, extracted for the agent
paper.json     metadata and the figure list
figures/       figures from the paper
```

## Install

You need `python3` (3.9 or newer, no packages) on the machine where the agent runs, and
network access to arxiv.org and huggingface.co.

### Claude Code

```bash
claude plugin marketplace add AutoPhd-org/your-paper-reading-agent
```

```bash
claude plugin install ppagent@daily-paper-reading
```

Inside a session the same works as `/plugin marketplace add AutoPhd-org/your-paper-reading-agent`
followed by `/plugin install ppagent@daily-paper-reading`, or in one step on Claude Code
2.1.275+:

```
/plugin install ppagent --marketplace AutoPhd-org/your-paper-reading-agent
```

### Codex

Plugins work in the Codex CLI and the ChatGPT desktop app (not in the IDE extension).

```bash
codex plugin marketplace add AutoPhd-org/your-paper-reading-agent
```

```bash
codex plugin add ppagent@daily-paper-reading
```

Start a new session afterwards. Codex runs commands in a sandbox without network by
default: approve the network escalation when the skill runs its scripts, or allow it for
good in `~/.codex/config.toml`:

```toml
[sandbox_workspace_write]
network_access = true
```

### Antigravity

```bash
git clone https://github.com/AutoPhd-org/your-paper-reading-agent.git
```

```bash
agy plugin install ./your-paper-reading-agent/plugins/ppagent
```

For the Antigravity app or IDE without the CLI, copy `plugins/ppagent` to
`~/.gemini/config/plugins/ppagent` (all workspaces) or `<workspace>/.agents/plugins/ppagent`.
When the agent first runs a script, grant network access to arxiv.org and huggingface.co.

### Everything at once

`install.sh` installs the plugin into every agent CLI it finds (`claude`, `codex`, `agy`):

```bash
curl -fsSL https://raw.githubusercontent.com/AutoPhd-org/your-paper-reading-agent/main/install.sh | bash
```

Piped like this it clones the repository to `~/.local/share/ppagent` first (Antigravity
installs from a folder). From a clone, run `./install.sh`; `--local` installs from the clone
instead of GitHub and `--dry-run` prints the commands.

## Use

Plain requests work in every agent ("deep-read arXiv 2606.01075", "what should I read
today?", "publish that report"). To call a skill explicitly:

| | Claude Code | Codex | Antigravity |
|-|-------------|-------|-------------|
| Report one paper | `/ppagent:paper-report 2606.01075` | `$ppagent:paper-report 2606.01075` | `/paper-report 2606.01075` |
| Daily digest | `/ppagent:paper-daily` | `$ppagent:paper-daily` | `/paper-daily` |
| Publish | `/ppagent:paper-publish latest` | `$ppagent:paper-publish latest` | `/paper-publish latest` |

Useful options, in words or as flags: `--deep` or `--standard` to force a mode, `--lang
Chinese` (any language), `--force` to regenerate a report, and for the daily skill a day
(`yesterday`, `2026-11-04`, `trending`), `--top 3` or `--list-only`. Several papers in one
request are handled one by one, or in parallel when the agent can start subagents.

## Report modes

The agent classifies each paper into one of eight types and picks the mode:

| Type | Default mode |
|------|--------------|
| method, analysis, empirical | **deep read** |
| benchmark, survey, framework, position, application | **standard report** |

**Deep read** answers twelve questions, with the most effort on the three marked ★:

1. The problem and why it matters
2. Prior attempts and why they fall short
3. ★ How the authors could have arrived at the idea, reconstructed only from what existed before the paper
4. The core intuition
5. The method on a real example: input, processing, output
6. The math from zero, with the background a reader with weak math needs
7. How the experiments test the claims: question → experiment → answer
8. Take-aways
9. ★ The most fragile assumption
10. A one-week minimal reproduction
11. ★ Designing a counterexample
12. A novel (not incremental) follow-up idea

<p align="center">
  <img src="assets/report-math.png" alt="Section 6 of a deep read: the DPO loss and a voting filter explained from scratch, with rendered equations" width="560">
</p>

It is written in a plain, information-dense voice (Karpathy and Kaiming He are the models),
and the renderer flags dash overuse, "it's not X, it's Y" constructions and hype words. The
template is adapted from a Chinese paper-reading prompt by 无敌喵喵 on Zhihu; see the
attribution note in
[`deep-read.md`](plugins/ppagent/skills/paper-report/references/deep-read.md).

**Standard report** keeps ppagent's type-specific structure: previous work and its gaps,
the method (or benchmark design, taxonomy, architecture...), setup, results, a critical
analysis with **HIGH / MEDIUM / LOW** findings, and related papers.

Both modes link every named method, dataset and baseline to its real page (arXiv ids are
resolved with a search script, never guessed), embed the paper's own figures, and render
LaTeX.

## Settings

Ask the agent ("set my paper reports to Chinese", "show my ppagent settings"), or run the
settings script from the installed plugin or a clone:

```bash
python3 plugins/ppagent/skills/paper-report/scripts/settings.py show
```

| Key | Default | Meaning |
|-----|---------|---------|
| `output_dir` | `paper-reports` | Report folder, relative to the workspace |
| `language` | `English` | Report language |
| `mode` | `auto` | `auto`, `deep` or `standard` |
| `deep_read_types` | `["method", "analysis", "empirical"]` | Types that get a deep read in `auto` mode |
| `max_figures` | `12` | Figure images downloaded per paper |
| `profile` | `~/.config/ppagent/profile.md` | Research profile for `paper-daily` |
| `daily.sort` / `limit` / `max_reports` / `min_score` | `trending` / 50 / 5 / 0.6 | Daily ranking |
| `github_pages.repo_path` / `branch` / `subdir` / `site_url` / `site_title` | | Publishing target |

Settings live in `~/.config/ppagent/config.json`; a `.ppagent.json` in a project overrides
them there, and `PPAGENT_OUTPUT_DIR`, `PPAGENT_LANGUAGE` and `PPAGENT_MODE` override both.

**Coming from ppagent 0.x?** `settings.py migrate` (Python 3.11+) imports the output folder,
language, daily search and GitHub Pages settings from `~/.config/ppagent/settings.toml`. LLM
keys are no longer needed. Existing reports are still recognized, and posts already on your
GitHub Pages site stay in the rebuilt index.

## How it works

```mermaid
flowchart LR
    A[arXiv id or URL] --> B[fetch_paper.py<br/>metadata, full text,<br/>tables, figures]
    B --> C[agent reads paper.md<br/>and the figures]
    C --> D[classify type,<br/>choose mode]
    D --> E[research: related work,<br/>real links, background]
    E --> F[agent writes analysis.md]
    F --> G[render_report.py<br/>lint + report.md/html]
    G -->|warnings| F
    G --> H[publish_github_pages.py<br/>optional]
```

The agent does all of the reading, reasoning and writing. The scripts in
`skills/paper-report/scripts/` do the deterministic parts:

| Script | Job |
|--------|-----|
| `fetch_paper.py` | arXiv API + Hugging Face metadata; arXiv HTML (or ar5iv, or the PDF) to Markdown with LaTeX, table rows and figure markers; figure downloads with PNG previews of SVGs |
| `search_papers.py` | arXiv and Hugging Face search, to resolve real ids for cited work |
| `render_report.py` | Validates `analysis.md` (front matter, sections, figure paths, search links, placeholders, deep-read style) and renders `report.md`, `report.html`, `report.json` |
| `list_daily_papers.py` | Hugging Face Daily Papers by day or trending, marking papers already reported |
| `publish_github_pages.py` | Copies reports into your Pages repo, rebuilds `index.html`, commits and pushes |
| `settings.py` | Show, set, init and migrate settings |

All of them use only the Python standard library and run on Python 3.9+, so nothing needs
installing inside the agent's environment.

## Repository layout

```
.claude-plugin/marketplace.json     Claude Code marketplace (this repo)
.agents/plugins/marketplace.json    Codex marketplace (this repo)
plugins/ppagent/                    the plugin
├── .claude-plugin/plugin.json      Claude Code manifest
├── .codex-plugin/plugin.json       Codex manifest
├── .antigravity-plugin/plugin.json Antigravity manifest
└── skills/
    ├── paper-report/               SKILL.md, references/, scripts/, assets/
    ├── paper-daily/                SKILL.md, assets/profile-template.md
    └── paper-publish/              SKILL.md
tests/                              pytest suite for scripts and plugin layout
```

## Development

```bash
uv sync --dev
```

```bash
uv run pytest
```

```bash
claude plugin validate ./plugins/ppagent && claude plugin validate .
```

```bash
agy plugin validate ./plugins/ppagent --strict
```

To try local changes, start Claude Code with `claude --plugin-dir ./plugins/ppagent`. See
[AGENTS.md](AGENTS.md) for conventions.

## License

MIT. The deep-read template in `references/deep-read.md` is adapted from 无敌喵喵's
Zhihu post, whose author reserves copyright: reuse it non-commercially with attribution,
and ask the author before any commercial use.
