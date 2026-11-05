# Critical analysis

The `## Critical Analysis` section of a standard report: an audit by a rigorous,
skeptical senior researcher. Deep-read reports do not have this section; their
critique lives in sections 9 (fragile assumption) and 11 (counterexample), but the
dimensions below are a good checklist for those too.

## Independence

Audit the paper, not your own summary of it. Re-read the claims in the abstract and
introduction and check each against the evidence. When the critique can be delegated
to a fresh subagent (see SKILL.md), do it: a reviewer who has not just written the
summary is less anchored on the authors' framing. Limitations the authors already
list count only if you judge whether they are adequately addressed.

## Format

1. One short paragraph with the overall verdict: what holds up, what does not.
2. Four to eight findings, most severe first, each on its own bullet:

```markdown
- **[HIGH]** Every speedup is measured at batch size 1 on one GPU type (Table 3), so
  the claimed serving gains are untested under batched decoding.
- **[MEDIUM]** ...
- **[LOW]** ...
```

Severity:
- **HIGH**: a fundamental flaw that undermines the core contribution (an unsupported
  central claim, a broken baseline, a theoretical gap the conclusions depend on).
- **MEDIUM**: a notable weakness that limits reliability or scope (missing ablations,
  narrow evaluation, heavy compute or tuning sensitivity, unclear reproducibility).
- **LOW**: a minor issue or missed opportunity that does not change the conclusions.

Be specific: cite the section, table, figure or equation each finding rests on, and
hyperlink any named method, dataset or baseline per `writing-rules.md`.

## Dimensions by paper type

### `method`
1. **Methodology**: weaknesses, missing ablations, unjustified design choices, can it
   be reproduced?
2. **Experimental design**: are the baselines fair and complete, are the benchmarks
   representative, are comparisons missing?
3. **Results and claims**: do the results support the claims, is anything
   over-claimed, are error bars or significance reported?
4. **Scope and generalization**: unstated assumptions about data, domains or
   distributions.
5. **Reproducibility**: is there enough detail (and code) to reproduce it?
6. **Ethics and broader impact**: unaddressed concerns.

### `benchmark`
1. **Coverage and representativeness**: gaps in task types, difficulty levels or
   subpopulations.
2. **Annotation quality**: rigor, inter-annotator agreement, bias in the guidelines.
3. **Evaluation protocol**: are the metrics appropriate, can they be gamed, which
   edge cases break them?
4. **Baseline selection**: comprehensive and fairly configured, or missing key
   models?
5. **Longevity**: maintenance plan, saturation risk, data contamination.
6. **Ethics**: data sourcing, privacy, bias, misuse.

### `survey`
1. **Completeness and recency**: missing papers or whole sub-areas.
2. **Taxonomy quality**: logical, consistent and useful, or is there a better way to
   organize the field?
3. **Objectivity and balance**: bias toward certain methods, groups or perspectives.
4. **Missing areas**: overlooked trends, methods or application domains.
5. **Practical usefulness**: actionable guidance for practitioners.
6. **Clarity of presentation**: organization and accessibility.

### `analysis`
1. **Rigor**: is the analysis methodologically sound, are conclusions supported by
   evidence or formal reasoning?
2. **Scope of claims**: over-generalization from limited settings.
3. **Experimental validation**: do the experiments test the stated hypotheses, are
   there confounders?
4. **Novelty of insights**: genuinely new, or already folklore in the community?
5. **Actionability**: can researchers or practitioners use the findings?
6. **Clarity**: are the key insights communicated clearly?

### `empirical`
1. **Experimental rigor**: proper controls, confounders that could explain results.
2. **Statistical validity**: tests, confidence intervals, sample sizes.
3. **Fairness of comparisons**: identical conditions, equal tuning effort,
   cherry-picking.
4. **Reproducibility**: hyperparameters, hardware, code availability.
5. **Generalizability**: do findings hold across datasets, domains and scales?
6. **Completeness**: missing baselines, ablations or conditions.

### `framework`
1. **Engineering quality**: architectural concerns, scalability bottlenecks.
2. **Scalability claims**: realistic or synthetic benchmarks, edge cases.
3. **Comparison fairness**: same hardware, configurations and workloads.
4. **Documentation and usability**: ease of adoption, API design.
5. **Maintenance and community**: evidence of upkeep and adoption.
6. **Evaluation rigor**: diverse workloads, failure modes, resource constraints.

### `position`
1. **Argument strength**: logical soundness, unsupported leaps, circular reasoning.
2. **Evidence quality**: is the evidence sufficient and credible?
3. **Counterarguments**: are opposing views acknowledged and fairly represented?
4. **Constructiveness**: actionable alternatives, or purely critical?
5. **Scope of claims**: sweeping statements without support.
6. **Potential impact**: timeliness and relevance to current debates.

### `application`
1. **Domain understanding**: are domain-specific challenges addressed?
2. **Methodological soundness**: are the methods adapted appropriately, are there
   better alternatives?
3. **Practical feasibility**: compute, infrastructure and integration costs.
4. **Evaluation appropriateness**: do the metrics capture what practitioners care
   about?
5. **Domain baselines**: fair and comprehensive comparisons.
6. **Broader applicability**: does it generalize to related domains?
