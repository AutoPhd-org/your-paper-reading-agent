# Related work

How to find the papers that frame this one, and how to write the `## Related Papers`
section that closes every report. The same search also feeds Previous Work (standard
reports) and sections 2, 3 and 12 (deep-read reports).

## Search

- Run at least three to five distinct searches: the core method or idea, the problem
  domain, the main benchmark, the strongest baselines, and recent follow-ups. When a
  search leaves you unsure, search again with a sharper query. One query is never
  enough.
- Two tools, use both:
  - `search_papers.py "<query>"` (arXiv and Hugging Face) returns real arXiv IDs,
    titles, dates and abstracts. Use it to resolve every paper you cite to its
    `https://arxiv.org/abs/<id>` page.
  - Your own web search, for non-arXiv work (conference pages, blogs, GitHub repos,
    datasets) and for recent discussion of the paper.
- Prefer seminal works and recent, impactful ones. The references section of
  `paper.md` lists what the authors cite; it is a good starting point, not the whole
  answer.
- Verify each entry: the ID must resolve to the paper you mean. Never guess an arXiv
  ID from memory.

## The `## Related Papers` section

1. **Landscape.** One to three short paragraphs: the lines of work this paper sits
   between and where it moves the field. Hyperlink every named work.
2. **List.** Four to eight entries, most relevant first:

```markdown
- [FlashAttention](https://arxiv.org/abs/2205.14135) (2205.14135): the exact-attention
  kernel the paper's speedups are measured against.
```

Each entry is a hyperlinked title, the ID in parentheses (for arXiv papers), and one
or two sentences on the specific relationship: the prior work it extends, the
baseline it beats, the problem it shares, or the technique it adopts. No generic
"this is also about LLMs" entries. Non-arXiv entries link to their real page and
skip the ID.
