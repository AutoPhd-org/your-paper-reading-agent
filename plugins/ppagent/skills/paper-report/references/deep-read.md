# Deep-read report

Use this template when `paper-types.md` routes the paper to deep-read (by default:
`method`, `analysis`, `empirical`) or when the user asks for a deep read. The report
answers twelve questions in order. Sections 3, 9 and 11 are marked IMPORTANT: spend
the most thinking there.

> Translated and adapted from a Chinese paper-reading prompt by 无敌喵喵 (Zhihu).
> Copyright in the original prompt belongs to its author: non-commercial reuse must
> credit the source, and commercial reuse needs the author's permission.

## The reader

Write for one person: technically literate, fluent in ML vocabulary, weak at math,
and reading this paper to understand it well enough to explain it, attack it, and
build on it. Assume they have not read the paper.

## Voice

These rules are part of the template. They apply to every section and override the
general format rules in `writing-rules.md` where the two differ.

1. **Sound like a real person.** Take Andrej Karpathy and Kaiming He as the models:
   first-principles explanations, concrete examples, plain words, and the confidence
   to say "this step is unclear" or "I don't buy this claim".
2. **Make every sentence carry information.** Use detailed, accurate claims: which
   dataset, which number, which baseline, under which condition. Delete sentences
   that only announce, praise, or restate. No grand statements, no vague summaries.
3. **Write fluent, clean prose.** Do not overuse dashes or quotation marks; a comma,
   colon, parenthesis or new sentence almost always reads better. Use lists only for
   content that really is a list (pipeline stages, the chains in section 7).
4. **Use human logic.** Avoid the low-information "it's not X, it's Y" construction
   and its relatives ("rather than merely", "isn't just ..., it's"). Say what the
   thing is.

## Empirical and analysis papers

The questions are phrased for a paper that proposes a method. For an empirical study
or an analysis paper, read "the method" as the study design: the protocol, the arms
being compared, and what is measured. Section 4 states the central hypothesis or
finding, section 5 traces one concrete instance through the protocol and through its
control arm, and section 6 covers the formal model or the statistics the conclusions
rest on (or says there is none).

## Before writing

- Read the whole paper, including the appendix where derivations and experimental
  details usually live. Look at the key figures.
- Research the background for sections 1, 2 and 12 with web search and
  `search_papers.py`. A deep read that only paraphrases the paper fails sections 1,
  3 and 12.
- Collect related papers as described in `related-work.md`; they feed sections 2, 3
  and 12 as well as the closing Related Papers list.

## The twelve questions

Each item gives the question to answer (faithful to the original prompt) and then
how to answer it well.

### 1. The problem and why it matters

**Question.** What research problem does the paper pose and solve? Research and fill
in the background. Why is this problem important, and what value would solving it
bring?

**How.** Give the reader enough background to follow the paper without opening it.
State the problem in one precise sentence (input, desired output or property, and the
constraint that makes it hard). Then make the stakes concrete: who runs into this
problem, what it costs today in accuracy, compute, money or safety, and what changes
once it is solved.

### 2. Prior attempts and why they fall short

**Question.** Has this problem been solved before? Why are earlier studies
insufficient?

**How.** Name the main lines of prior work, each hyperlinked, and for each one say
what it does and exactly how it fails on this problem: a failure mode, an assumption
that does not hold, or a cost that does not scale. Separate "nobody tried this" from
"tried and failed" from "works but is too expensive". Group the work when there is a
lot of it.

### 3. How the authors could have arrived at the idea (IMPORTANT)

**Question.** Before presenting the method, reconstruct the authors' likely path of
thought. Do not use the paper's own contributions as premises. Use only what already
existed: prior background, known failure modes, empirical observations and related
work. Think through and simulate the authors' own reasoning, the inspiration and the
intuition behind it, and guide the reader to see why someone with that knowledge
could come up with this paper's idea.

**How.**
- Write a chain of four to seven steps. Each step is an observation, a tension or a
  hypothesis, and each rests on something that existed before the paper: a cited
  paper, a known phenomenon, a common engineering practice, a result people had seen.
  Cite it.
- Move from what was known, to what looked broken or puzzling, to the question the
  puzzle raises, to the candidate answers, to why the paper's answer is the natural
  one to try.
- Do not name or describe the method until the last step. The reader should feel the
  idea coming before you state it.
- When a step is your inference, mark it plainly ("a natural next thought is ...").
  When the paper tells its own origin story (introduction, footnote, a preliminary
  experiment), use it and say it comes from the paper.

### 4. The core intuition

**Question.** What is the intuition behind the method? Explain the essence of the
core idea in a way that is easy, clear and concise.

**How.** One short paragraph. After reading it, the reader should be able to explain
the idea to a colleague in two sentences. Use an analogy only when it is exact enough
to predict how the method behaves.

### 5. The method on a real example

**Question.** What exactly is the method? Explain it with a real example: the
complete pipeline of input, processing and output.

**How.** Pick one concrete instance from the paper's own task (a real prompt, image,
sample or query, ideally one the paper shows) and trace it through every stage: what
goes in, what each component computes (with shapes, counts or hyperparameters where
they help), and what comes out. Number the stages. Place the overview figure here if
the paper has one. After the trace, name any component the example did not exercise.

### 6. The math from zero

**Question.** What is the core mathematical derivation? Help a reader with zero
background understand the method from a theoretical angle. If there is a derivation,
fill in the theory the reader is missing (their math is weak) and explain its
foundations and intuition. If there is none, say so and skip this point.

**How.**
- If the paper has no real mathematical core (a system paper, a purely empirical
  study), say so in one sentence and move on.
- Otherwise, start with what the derivation needs: define every symbol in words, and
  state the standard result it builds on (for example the policy gradient theorem,
  the ELBO, a concentration bound) with a one-line intuition.
- Derive in small steps. After each equation, say in plain words what it states,
  what each term rewards or penalizes, and what happens at the extremes (a term going
  to zero, a hyperparameter going to infinity).
- Finish with the one equation worth remembering and why it captures the method.

### 7. How the experiments test the claims

**Question.** How did the paper design experiments to validate the method and its
claims? Summarize each one as: question asked → experiment designed to answer it →
the answer. Skip the numeric detail and keep the core logic.

**How.** One bullet per claim, written as **Question** → **Experiment** →
**Answer**, ordered by importance. Use at most one key number per answer. End with a
bullet for any important claim that the experiments do not actually test.

### 8. Take-aways

**Question.** What are the paper's take-aways?

**How.** Three to six items the reader should still remember in a month: transferable
lessons, surprising results, design rules. Each one specific enough to act on.

### 9. The most fragile assumption (IMPORTANT)

**Question.** What is the most fragile assumption in this paper?

**How.** Pick the one assumption, stated or implicit, whose failure would break the
most conclusions. State it precisely, show where the paper depends on it (method,
theory or experimental setup), give the evidence or the settings where it is likely
to fail, and say what would happen to the headline results if it did.

### 10. A one-week minimal reproduction

**Question.** With one week, which point of the paper could a minimal reproduction
experiment verify?

**How.** Choose the claim that is both central and cheap to test. Specify the setup
(model and size, data subset, a compute budget such as one GPU), the procedure step
by step, the metric, the baseline, and the result you expect if the paper is right
and if it is wrong. Link the official code when it exists.

### 11. Designing a counterexample (IMPORTANT)

**Question.** If I disagreed with the paper, how would I design a counterexample?

**How.** Build one to three concrete counterexamples: an input distribution, task,
scale or setting where the method's own mechanism predicts failure, or a loss to a
simpler baseline. For each, explain why the mechanism should fail there, how to set
up the test, and which outcome would refute the paper's claim. Prefer counterexamples
that attack the assumption from section 9.

### 12. A follow-up idea

**Question.** Research, think, and propose a follow-up idea based on what you know.
It must be novel research, not an incremental one: start from the method's
limitations and from real needs, and look for new work that would be valuable.

**How.**
- Start from a limitation found above (sections 9 and 11 are good sources) or from a
  real need the paper leaves unmet.
- Search before proposing. Check whether the idea already exists, cite the closest
  work, and state the difference. If it already exists, pick another idea.
- Present the problem, the key insight, a sketch of the approach, the first
  experiment that would test it, and the most likely reason it fails.
- Novel means it changes the problem framing, the mechanism or the assumptions. A new
  loss weight, a bigger model or one more benchmark does not qualify.

## Layout of `analysis.md`

After the front matter (see SKILL.md), write exactly these level-2 sections in this
order. Translate the headings when the report language is not English, but keep the
numbering and order.

```markdown
## 1. The Problem and Why It Matters
## 2. Prior Attempts and Why They Fall Short
## 3. How the Authors Could Have Arrived at the Idea
## 4. The Core Intuition
## 5. The Method on a Real Example
## 6. The Math from Zero
## 7. How the Experiments Test the Claims
## 8. Take-aways
## 9. The Most Fragile Assumption
## 10. A One-Week Minimal Reproduction
## 11. Designing a Counterexample
## 12. A Follow-up Idea
## Related Papers
```

Use `###` subsections inside a section only when it helps (for example one per
counterexample in section 11). The Related Papers section follows `related-work.md`.
