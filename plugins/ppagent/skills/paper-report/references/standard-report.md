# Standard report

The structured, scannable report. Use it for the types routed to standard mode in
`paper-types.md` (by default `benchmark`, `survey`, `framework`, `position`,
`application`) and for any paper when the user asks for a standard report.

## Format rules

These apply to every section except the TL;DR (which lives in the front matter).

- Structure each section with `###` subsections as specified below.
- Use bullet lists for enumerations and numbered lists for sequential steps.
- Use Markdown tables to compare methods, datasets or results side by side.
- Keep paragraphs short (two or three sentences). A reader skimming only the
  subsection headings and bold text should get the gist.
- Follow `writing-rules.md` (links, math, figures, accuracy, language).

## Layout of `analysis.md`

After the front matter, write these level-2 sections in this order. The three
headings in angle brackets depend on the paper type (table below).

```markdown
## Previous Work & Limitations
## <Core heading>
## <Setup heading>
## <Results heading>
## Critical Analysis
## Related Papers
```

| Type | Core heading | Setup heading | Results heading |
|------|--------------|---------------|-----------------|
| `method` | Method | Benchmarks | Performance Evaluation |
| `benchmark` | Benchmark Design & Scope | Benchmark Overview | Baseline Results & Analysis |
| `survey` | Taxonomy & Organization | Surveyed Benchmarks & Datasets | Key Findings & Open Challenges |
| `analysis` | Core Analysis & Insights | Experimental Setup | Evidence & Validation |
| `empirical` | Experimental Design | Benchmarks & Experimental Setup | Key Findings & Comparisons |
| `framework` | Architecture & Design | Performance Metrics | Performance & Capabilities |
| `position` | Core Argument | Supporting Experiments | Supporting Evidence & Counterarguments |
| `application` | Problem & Solution Approach | Domain Benchmarks & Metrics | Results & Impact |

`Critical Analysis` follows `critique.md`. `Related Papers` follows `related-work.md`.
Translate headings when the report language is not English.

## Previous Work & Limitations (all types)

### Key Prior Approaches
One entry per major prior method or baseline: **[Name](URL)**: one or two sentences
on what it does. Walk through it step by step when it is central to understanding
this paper's contribution.

### Limitations & Gaps
Which specific limitations of that work does this paper address? A bullet list that
maps each limitation to the prior work it applies to. Every prior work, method,
baseline, framework or dataset named here must be hyperlinked.

## Per-type sections

### `method`

**Method**
- `### What It Does`: the mechanics step by step, with a minimal concrete example
  that shows inputs → transformations → outputs. Include key equations, architecture
  details and pseudocode-style steps where they help.
- `### How Previous Methods Work`: the closest prior method(s) in the same
  step-by-step format, so the two can be contrasted directly. Skip only when nothing
  is comparable.
- `### Why: Motivation & Design Rationale`: why each key design choice was made, which
  problem it solves and which failure mode of prior work it addresses.

**Benchmarks**
- `### Datasets`: per dataset, **Name** (link): domain, scale, what it measures.
- `### Evaluation Metrics`: the metrics, with a short explanation of non-standard
  ones.
- `### Experimental Setup`: model sizes, training compute, hardware, key
  hyperparameters. Use a table when comparing configurations.

**Performance Evaluation**
- `### Main Results`: headline results with a Markdown table (method vs. baselines
  on the key benchmarks) and specific numbers.
- `### Ablation Studies`: one bullet per ablation finding: which components matter
  most.
- `### Key Takeaways`: two or three bullets with the most important empirical
  conclusions.

### `benchmark`

**Benchmark Design & Scope**
- `### What It Measures`: the task taxonomy step by step: inputs given, outputs
  expected, how correctness is judged, illustrated with one concrete task.
- `### How Previous Benchmarks Work`: one or two of the closest prior benchmarks in
  the same format. Skip only when nothing is comparable.
- `### Design & Construction`: data collection, annotation guidelines, quality
  control, scale (samples, tasks, languages), and any new metrics or protocols.
- `### Why: Motivation & Gap`: the shortcomings of prior benchmarks it addresses,
  mapping each design choice to the gap it fills.

**Benchmark Overview**
- `### The Benchmark Itself`: name, domain, scale, data sources, annotation process.
- `### External Benchmarks`: other benchmarks used for comparison or validation.
- `### Evaluation Protocol`: metrics, splits, submission format.

**Baseline Results & Analysis**
- `### Main Results`: which models were evaluated, with a table of key results and
  rankings.
- `### Analysis & Insights`: failure modes revealed, surprising findings, what the
  results say about the state of the field.
- `### Key Takeaways`: two or three bullets.

### `survey`

**Taxonomy & Organization**
- `### Organizational Framework`: the main dimensions or axes used to organize the
  field, shown as a short outline or table.
- `### Category Breakdown`: per category, the key methods as bullets with **bold
  names** and one-sentence descriptions.
- `### Why This Taxonomy`: what makes the scheme useful and how it differs from
  earlier surveys' categorizations.

**Surveyed Benchmarks & Datasets**
- A structured list, one entry per benchmark or dataset discussed across the surveyed
  literature, plus a brief note on the survey's own taxonomy if it proposes one.

**Key Findings & Open Challenges**
- `### Key Findings`: main trends, what works best and under which conditions.
- `### Open Challenges`: limitations of current approaches.
- `### Future Directions`: the most promising directions the survey highlights.

### `analysis`

**Core Analysis & Insights**
- `### What Is Analyzed`: the concept, method or phenomenon under study, made concrete
  with a step-by-step example where possible.
- `### Analytical Approach`: the methodology (theory, controlled experiments,
  visualization, probing), walked through step by step.
- `### How Previous Analyses Approached This`: how earlier work studied the same or a
  similar phenomenon. Skip only when nothing is comparable.
- `### Why: Motivation`: the misconception or gap in understanding it addresses.
- `### Key Insights`: the main findings or explanations, with key equations or
  theoretical results.

**Experimental Setup**
- The benchmarks, datasets or setups used, each with name, domain and role in the
  analysis. Write "Primarily theoretical analysis." when there are none.

**Evidence & Validation**
- `### Experimental Evidence`: the experiments that validate the analysis, with
  tables or bullets and specific results.
- `### Surprising Findings`: counter-intuitive results.
- `### Key Takeaways`: two or three bullets.

### `empirical`

**Experimental Design**
- `### Research Questions`: the hypotheses or questions, as a numbered list.
- `### Compared Approaches`: each compared method in one or two sentences.
- `### Experimental Protocol`: data splits, hyperparameter ranges, compute and
  controls, step by step.
- `### Why These Comparisons`: what makes the comparisons informative and which gap
  in prior empirical work they fill.

**Benchmarks & Experimental Setup**
- `### Datasets & Benchmarks`: name, domain, scale, what it measures.
- `### Evaluation Metrics`: with explanations of non-standard ones.
- `### Experimental Conditions`: controlled variables and compared conditions.

**Key Findings & Comparisons**
- `### Main Results`: a table comparing approaches across benchmarks, with
  statistical significance where reported.
- `### Key Findings`: which factors matter most, scaling trends.
- `### Practical Recommendations`: actionable advice that follows from the study.

### `framework`

**Architecture & Design**
- `### System Overview`: core components and how they interact, as a walkthrough of
  one typical request or workflow through the system.
- `### Key Components`: per component, its responsibility and interface, as bullets
  with **bold component names**.
- `### How Previous Systems Work`: the architecture of one or two of the closest
  prior systems. Skip only when nothing is comparable.
- `### Why: Design Rationale`: each engineering innovation tied to the bottleneck or
  limitation it removes.

**Performance Metrics**
- The metrics used to evaluate the system (throughput, latency, memory, scalability
  ...): name, what it measures, and the conditions.

**Performance & Capabilities**
- `### Performance Results`: a table comparing throughput, latency, scalability and
  resource use against existing systems.
- `### Feature Comparison`: capabilities this system has that alternatives lack, as
  a table when useful.
- `### Key Takeaways`: two or three bullets on main advantages and acknowledged
  limitations.

### `position`

**Core Argument**
- `### Central Thesis`: the position in one or two sentences.
- `### Argument Structure`: the claims in order and how each builds on the previous,
  as a numbered list.
- `### What It Argues Against`: the prevailing view or assumption being challenged.
- `### Why This Matters`: the stakes for the field.

**Supporting Experiments**
- Benchmarks, experiments or case studies used to support the argument. Write
  "Argumentative paper, no benchmarks." when there are none.

**Supporting Evidence & Counterarguments**
- `### Evidence Presented`: case studies, experiments, historical examples or
  reasoning.
- `### Counterarguments Addressed`: how the paper handles opposing views.
- `### Recommendations`: its concrete calls to action.

### `application`

**Problem & Solution Approach**
- `### Domain Problem`: the target problem and why it is hard, with a concrete
  example.
- `### Solution Walkthrough`: methods applied, domain-specific modifications, and
  integration with existing workflows, shown as inputs → processing → outputs.
- `### How Previous Solutions Work`: prior approaches in the same format. Skip only
  when nothing is comparable.
- `### Why This Approach`: why it suits the domain better than generic methods.

**Domain Benchmarks & Metrics**
- `### Domain-Specific Datasets`: name, domain, scale, what it measures.
- `### Evaluation Metrics`: domain-specific metrics and any new protocols.

**Results & Impact**
- `### Main Results`: a table against domain-specific baselines.
- `### Practical Impact`: deployment outcomes, user studies, qualitative gains.
- `### Key Takeaways`: two or three bullets.
