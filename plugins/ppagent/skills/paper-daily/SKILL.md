---
name: paper-daily
description: Rank Hugging Face Daily Papers (one day or trending) against the user's research profile, write a digest, and report on the best matches. Use when the user asks what to read today, wants a daily paper digest or routine, or wants new or trending papers in their area.
argument-hint: "[today|yesterday|YYYY-MM-DD|trending] [--top N] [--list-only]"
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts/*) WebSearch WebFetch
---

# Daily papers

Find the papers worth reading for this user, then report on the best ones with the
paper-report skill.

## Before you start

- **Script paths.** The scripts live in the sibling paper-report skill. `<scripts>`
  below means `${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts` in Claude Code, and
  the absolute path of `../paper-report/scripts` relative to this SKILL.md in other
  agents. Run them from the user's workspace by full path, never from the skill
  folder.
- **Network.** The scripts call huggingface.co and arxiv.org. Run them with network
  access if your agent sandboxes commands.

## Workflow

### 1. Load the profile and settings

```bash
python3 <scripts>/settings.py show
```

Read the research profile at the printed `Profile` path. If it is missing, ask the
user for their research areas, keywords, specific interests and topics to exclude.
Write the profile from `assets/profile-template.md` (next to this SKILL.md) to that
path once they answer; it lives outside the workspace, so say where you are writing
it. Without any profile, ask what they care about before ranking.

### 2. List candidates

```bash
python3 <scripts>/list_daily_papers.py                 # source from daily.sort setting
python3 <scripts>/list_daily_papers.py --date today    # or yesterday, or YYYY-MM-DD
python3 <scripts>/list_daily_papers.py --trending
```

Use the day or source the user asked for. An empty day early in the morning (UTC)
usually means the list is not out yet: try `--date yesterday`.

### 3. Rank

Score every paper from 0.0 to 1.0 against the profile, using the title, keywords
and abstract:

| Score | Meaning |
|-------|---------|
| 0.90 to 1.00 | directly addresses one of the user's core research areas |
| 0.70 to 0.89 | highly relevant to a specific interest |
| 0.50 to 0.69 | related; may contain useful ideas |
| 0.30 to 0.49 | tangential |
| 0.00 to 0.29 | not relevant, or in the profile's exclusions |

Spread the scores: a list where everything scores 0.7 is useless. Write one short,
specific justification per paper ("new verifier-free RL objective, matches your
RLHF interest"), not a generic one.

### 4. Write the digest

Write `<output_dir>/daily/<date or "trending-<date>">.md` (output_dir from the
settings): a ranked table with score, `[title](https://arxiv.org/abs/<id>)`,
upvotes and the justification, for every paper scoring 0.3 or more.

### 5. Select and report

Select papers scoring at least `daily.min_score`, best first, at most
`daily.max_reports` (or the user's `--top N`), skipping those marked
`REPORT EXISTS` unless the user asks to regenerate them.

- If the user only wanted a list (`--list-only`, "what should I read today?"),
  show the shortlist and offer to write the reports. Stop there.
- Otherwise write a report for each selected paper by following the paper-report
  skill (Claude Code: `/ppagent:paper-report`; Codex: `$ppagent:paper-report`;
  otherwise read `../paper-report/SKILL.md`). If you can start subagents, give each
  one a paper and the paper-report skill and run them in parallel; otherwise do them
  one after another.

### 6. Wrap up

Add a link to each new `report.html` in the digest. Tell the user the shortlist
with scores, the reports written (paths), and what was skipped and why. Offer to
publish the new reports with the paper-publish skill; never publish unasked.
