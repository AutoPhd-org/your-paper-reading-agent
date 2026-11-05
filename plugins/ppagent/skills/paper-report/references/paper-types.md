# Paper types and report routing

Classify every paper into exactly one type by its primary contribution: the thing the
paper would name in its own one-sentence pitch. The type selects the report mode and,
for standard reports, the section layout in `standard-report.md`.

| Type | Choose it when the paper ... | Default mode |
|------|------------------------------|--------------|
| `method` | proposes a new method, model, architecture, loss, algorithm or training recipe and evaluates it | deep |
| `analysis` | analyzes, explains or demystifies existing methods or phenomena (theory, probing, mechanistic or controlled studies) | deep |
| `empirical` | runs systematic experiments to compare approaches or to study scaling and other phenomena | deep |
| `benchmark` | introduces a benchmark, dataset or evaluation protocol | standard |
| `survey` | reviews and organizes a research area into a taxonomy | standard |
| `framework` | presents an engineering system, library, toolkit or serving infrastructure | standard |
| `position` | argues for or against an approach, challenges assumptions or proposes directions | standard |
| `application` | applies existing methods to a specific domain or real-world problem | standard |

## Choosing the mode

1. An explicit request wins: `--deep` or "deep read" forces deep mode, `--standard`
   or "quick/standard report" forces standard mode, for any type.
2. Otherwise use `mode` from the settings printed by `fetch_paper.py`. When it is
   `auto`, route by type using `deep_read_types` from the same settings (default
   `method, analysis, empirical`); every other type gets a standard report.

## Tie-breakers

- A benchmark paper that also ships a strong baseline is still `benchmark` when the
  dataset is the headline. A method paper that releases a dataset on the side is
  `method`.
- Agent and LLM-system papers: `framework` when the contribution is engineering
  (APIs, orchestration, infrastructure); `method` when they claim a new algorithmic
  idea backed by ablations.
- `analysis` and `empirical` overlap for controlled studies. Pick `analysis` when the
  headline is an explanation (why something happens, often with theory or probes)
  and `empirical` when it is a measurement (how much, which works better, how it
  scales). Both get a deep read by default, so the choice rarely changes the report.
- A paper that mostly surveys but argues for one direction is `position` only when
  the argument, not the coverage, is the point.

Record the type and the chosen mode in the `analysis.md` front matter
(`paper_type`, `mode`), and mention both when you report back to the user.
