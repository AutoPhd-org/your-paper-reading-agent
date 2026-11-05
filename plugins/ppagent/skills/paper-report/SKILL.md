---
name: paper-report
description: Read an arXiv paper and write an illustrated report: a 12-question deep read for method, analysis and empirical papers, a structured review for the rest. Use when the user gives an arXiv id or URL (arxiv.org, huggingface.co/papers, alphaxiv) or names a paper to read, explain, analyze, review, summarize or deep-read.
argument-hint: "<arxiv-id-or-url> [--deep|--standard] [--lang <language>] [--force]"
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts/*) WebSearch WebFetch
---

# Paper report

Turn one arXiv paper into `report.md` and `report.html` in the user's workspace. You
do the reading, research and writing; the bundled scripts fetch the paper, check
your draft and render it.

## Before you start

- **Script paths.** `<scripts>` below means this skill's `scripts/` folder. In Claude
  Code it is `${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts`. In other agents,
  use the absolute path of the `scripts/` folder next to this SKILL.md. The
  `references/` files sit next to this SKILL.md as well.
- **Working directory.** Run every script from the user's workspace (your current
  directory) by its full path. Never `cd` into the skill folder: reports are written
  relative to the working directory, and the plugin folder may be read-only.
- **Network.** The scripts call arxiv.org and huggingface.co. If your commands run
  in a sandbox without network (the Codex and Antigravity defaults), run them with
  network access: request escalated permissions, or ask the user to allow it.
- **Inputs.** Take the paper id or URL from the request. Given only a title, find
  the id with `python3 <scripts>/search_papers.py "<title>"` and confirm with the
  user if the match is ambiguous. Honor `--deep`/"deep read", `--standard`,
  `--lang`/"in Chinese" and `--force`/"regenerate" when the user asks for them.
- **Several papers.** Run this workflow once per paper. If you can start subagents,
  give each one a paper and this skill; otherwise go one at a time. Some agents do
  not let subagents write files: then have each subagent return the finished
  `analysis.md` text, write it into the report folder yourself, and render.

## Workflow

### 1. Fetch

```bash
python3 <scripts>/fetch_paper.py <arxiv-id-or-url>
```

The summary gives the report folder, status, settings (language, mode,
deep_read_types), an outline of `paper.md` with line numbers, and the downloaded
figures with captions.

- `Status: ... a finished report already exists`: tell the user where it is and
  stop, unless they asked to regenerate (then continue and overwrite).
- `Status: ... analysis.md exists`: an earlier run left a draft. Revise and
  finish it.
- When `Content` says there is no full text, read `paper.pdf` in the report folder.
- When the summary reports HTML conversion errors, or something the paper points
  to (a prompt, a table, an appendix) is missing from `paper.md`, rerun with
  `--pdf` and read `paper.pdf` for that part.
- `--refresh` refetches a paper that was fetched before.

### 2. Read the paper

Read all of `paper.md`, appendix included, using the outline to read it in
chunks. Tables appear as `| ... |` rows; figures appear as
`[FIGURE figures/figure_N.ext] Caption`. Open the figure images you may use (for
SVG figures, the `.preview.png` next to them).

### 3. Classify and choose the mode

Follow `references/paper-types.md`: pick one of the eight types, then the mode
(an explicit user request wins; otherwise `mode` and `deep_read_types` from the
settings decide). In deep mode, read `references/deep-read.md` now: its sections
1, 2, 3 and 12 decide what step 4 has to research.

### 4. Research

- Follow `references/related-work.md`: several searches, every cited paper resolved
  with `python3 <scripts>/search_papers.py "<title or keywords>"`.
- Resolve a real URL for every named method, dataset and baseline you will mention
  (`references/writing-rules.md`).
- Deep mode also needs background research for sections 1 and 2 and a novelty check
  for section 12.
- If you can start subagents, run the related-work search and an independent
  critique in fresh subagents while you read. Give each the report folder, the path
  of `paper.md` and what to follow: `references/related-work.md` for the search;
  `references/critique.md` for a standard-mode critique; sections 9 and 11 of
  `references/deep-read.md` plus the checklist for the paper type in
  `references/critique.md` for a deep-mode adversarial pass. Ask them to return
  findings with sources as text, and check their numbers before you use them. You
  write the report yourself.

### 5. Write `analysis.md`

Create `<report folder>/analysis.md`: front matter, then the `##` sections of the
chosen mode. Do not write the title, TL;DR or metadata table in the body; the
renderer adds them from the front matter and `paper.json`.

```markdown
---
paper_type: method        # one of the eight types in references/paper-types.md
mode: deep                # deep | standard
tldr: >
  Two or three plain sentences: what the paper does, how, and the key result
  with one number. No links, no LaTeX.
keywords: [sparse attention, long context, KV cache, retrieval, inference efficiency]
affiliations: [Example University, Example AI Lab]
code_url: https://github.com/org/repo     # optional: only real, verified URLs
project_url:                              # optional
blog_url:                                 # optional
language: English                         # the report language
generator: Claude Code (claude-opus-5-5)  # your agent and model
---

## 1. The Problem and Why It Matters

...
```

- Deep mode: `references/deep-read.md` (twelve sections, then Related Papers).
- Standard mode: `references/standard-report.md` and `references/critique.md`.
- Both modes: `references/writing-rules.md` and `references/related-work.md`.
- Write everything, front matter `tldr` included, in the report language.

### 6. Render and fix

```bash
python3 <scripts>/render_report.py <report folder>
```

Fix every `ERROR` and every `WARNING` that points at a real problem (broken
figure path, search link, missing section, style issue), then render again until
it is clean. `--check` validates without writing files.

### 7. Report back

Tell the user the paper type and mode, the paths of `report.html` and
`report.md`, and three to five bullets: the TL;DR, the most important take-away,
and the most fragile assumption (deep) or the top HIGH finding (standard). Offer to
publish it with the paper-publish skill. Never publish unless the user asks.

## Settings

`python3 <scripts>/settings.py show` prints the effective settings and where they
come from. Users change them with `settings.py set <key> <value>` (for example
`set language Chinese`, `set mode deep`, `set output_dir ~/papers`). A
`.ppagent.json` in the workspace overrides the user config for that project.
