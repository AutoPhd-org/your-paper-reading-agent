---
name: paper-publish
description: Publish finished paper reports to the user's GitHub Pages site and rebuild its index page. Use only when the user asks to publish, upload, deploy or share paper reports on their blog or GitHub Pages.
argument-hint: "[latest|all|<arxiv-id>|<report-folder>] [--dry-run]"
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts/settings.py *)
---

# Publish reports to GitHub Pages

Publishing pushes to the user's public site. Only do it when the user asked, and
only for the reports they meant.

## Before you start

- **Script paths.** `<scripts>` below means
  `${CLAUDE_PLUGIN_ROOT}/skills/paper-report/scripts` in Claude Code, and the
  absolute path of `../paper-report/scripts` relative to this SKILL.md in other
  agents. Run them from the user's workspace.
- **Network.** `git push` needs network access and the user's GitHub credentials.

## Workflow

1. **Pick the reports.** The user's words decide: `latest` (the most recently
   rendered report, the default), an arXiv id, a report folder, or `all`. Every
   report must already have `report.html` (render it first if not).

2. **Check the configuration.**

   ```bash
   python3 <scripts>/settings.py show
   ```

   `github_pages.repo_path` must point at a local clone of their GitHub Pages
   repository. If it is empty, ask for the path and save it:

   ```bash
   python3 <scripts>/settings.py set github_pages.repo_path ~/path/to/pages-repo
   ```

   No Pages repository yet? Explain the setup: create a GitHub repository, enable
   Pages in its settings (deploy from the `main` branch, root folder), and clone it
   locally. `site_url`, `subdir` (default `papers`), `branch` and `site_title` are
   optional settings.

3. **Dry run.**

   ```bash
   python3 <scripts>/publish_github_pages.py <target> --dry-run
   ```

   It lists the files to copy into `<repo>/<subdir>/<report folder>/` and confirms
   the branch and remote.

4. **Confirm.** Show the user what will be pushed and where. Skip the question only
   when their request already named these reports and said to publish.

5. **Publish.**

   ```bash
   python3 <scripts>/publish_github_pages.py <target>
   ```

   This copies the report files and the figures they use, rebuilds `index.html`
   (older ppagent posts stay listed), commits, and pushes. Add `--no-push` to commit
   only. If the push fails (authentication, diverged branch), report the git error:
   the commit is still in the local clone and `git -C <repo> push` retries it.

6. **Report back** with the report URLs the script printed. GitHub Pages usually
   takes a minute or two to update.
