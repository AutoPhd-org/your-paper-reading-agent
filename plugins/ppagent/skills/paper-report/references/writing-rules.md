# Writing rules

Rules shared by every report, in both modes. The deep-read voice rules in
`deep-read.md` add to these.

## Accuracy

- Every number, dataset, baseline and claim must come from the paper or from a source
  you actually read. Never invent results, IDs or URLs.
- When the paper is ambiguous or silent, say so instead of filling the gap.
- Keep the authors' claims and your judgment apart: "the paper reports X" versus
  "X is weak because ...".
- Write with information density: concrete claims, no filler openers, no hype words
  ("groundbreaking", "revolutionary", "paradigm shift").

## Language

Write the report (front matter `tldr` included) in the report language: the user's
explicit request first, otherwise `language` from the settings. Keep paper titles,
author names, technical terms and code identifiers in their original form.

## Math

- Use `$...$` for inline math and `$$...$$` (on their own lines) for display math. Do
  not use `\(...\)` or `\[...\]`.
- Put every math symbol, variable and expression in math delimiters, including in
  tables and figure captions: `$x_i$`, `$\mathcal{M}$`, `$\beta$`.
- Copy equations from `paper.md` (it preserves the paper's LaTeX) instead of
  retyping them from memory. Escape literal dollar signs as `\$`.

## Hyperlinks

Applies to every section. The front matter `tldr` has no links.

- Link every named method, model, dataset, benchmark, baseline, framework, metric and
  prior work on its first mention: `[Display Name](URL)`.
- Resolve the real URL first. For arXiv papers use `search_papers.py` and link
  `https://arxiv.org/abs/<id>`. For everything else use web search to find the
  official project page, GitHub repository, dataset page or blog post.
- The link must point at the entity itself. Never link a search or listing page (no
  `.../search?q=...`, no Google Scholar queries). If you cannot find a real URL after
  searching, write the name as plain text without a link.
- `render_report.py` warns about search links and unlinked placeholders. Fix every
  warning it prints.

## Figures

- `fetch_paper.py` downloads the paper's figures into `figures/` and prints each one
  with its caption and a section hint. Look at the figures you plan to use (open the
  image file) before choosing.
- Embed one to four figures where they carry the explanation: the overview figure in
  the method section, the key result plot next to the results. Use the relative path
  and a short caption:

  ```markdown
  ![Figure 1: Overview of the sparse retrieval pipeline.](figures/figure_1.png)
  ```

- For vector figures embed the `.svg` file. The `.preview.png` next to it exists only
  so you can look at the figure, and it is low resolution.
- Never reference a figure file that does not exist; the renderer checks.

## TL;DR

Two or three sentences in the front matter: what the paper does, how, and the key
result with one number. No links, no LaTeX (indexes show the TL;DR as plain text),
no hedging.
