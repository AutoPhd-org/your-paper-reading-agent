# ppagent

Read arXiv papers inside your coding agent. Works in Claude Code, Codex and Antigravity.

- **paper-report**: give it an arXiv id or URL and it writes `report.md` and `report.html`
  in `paper-reports/` of your workspace. Method, analysis and empirical papers get a
  12-question deep read (problem, prior attempts, how the authors could have found the
  idea, intuition, method on a real example, math from zero, experiments, take-aways,
  most fragile assumption, one-week reproduction, counterexample, follow-up idea). Other
  papers get a structured review with a HIGH/MEDIUM/LOW critique.
- **paper-daily**: ranks Hugging Face Daily Papers against your research profile and
  reports on the best matches.
- **paper-publish**: publishes reports to your GitHub Pages site with a searchable index.

Requirements: `python3` 3.9+ (standard library only) and network access to arxiv.org and
huggingface.co for the helper scripts.

Documentation, installation for each agent, and settings:
https://github.com/AutoPhd-org/your-paper-reading-agent
