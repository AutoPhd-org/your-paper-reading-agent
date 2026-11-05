# On the Generalization Gap in Self-Evolving Language Model Reasoning

> **TL;DR:** The paper measures how much of the benefit of ground-truth labels a language model can recover when it labels its own training data, comparing four offline self-evolution recipes (self-verification, critique and revision, repeated rounds, an easy-to-hard curriculum) against the same DPO pipeline trained on oracle labels. On Knights-and-Knaves logic puzzles the best self-labeled recipe lifts Gemma 3 4B from 31.0% to 44.8% accuracy while oracle labels reach 53.3%, and only critique and revision with the 12B model nearly closes the gap. Gains on math benchmarks after training on OpenThoughts3 prompts are 1 to 3 points.

| | |
|---|---|
| **Paper** | [arXiv:2606.01075](https://arxiv.org/abs/2606.01075) · [PDF](https://arxiv.org/pdf/2606.01075) · [Hugging Face](https://huggingface.co/papers/2606.01075) |
| **Published** | 2026-05-31 |
| **Authors** | Zhenting Qi, Susanna Maria Baby, Stefanie Anna Baby, Kan Yuan, Andrew Tomkins, Tu Vu, Da-Cheng Juan, Cyrus Rashtchian |
| **Affiliations** | Google Research, Google, Harvard University, Virginia Tech |
| **Keywords** | self-evolution, self-verification, preference optimization, DPO, Knights and Knaves, easy-to-hard generalization, LLM reasoning |
| **Paper type** | Empirical Study · Deep read |

## 1. The Problem and Why It Matters

Most of the recent progress in LLM reasoning came from post-training against an external signal. [DeepSeek-R1](https://arxiv.org/abs/2501.12948) and the reinforcement learning from verifiable rewards ([RLVR](https://arxiv.org/abs/2411.15124)) recipe reward a model when a program confirms its final answer; supervised fine-tuning needs curated solutions; [RLHF](https://arxiv.org/abs/2203.02155) needs human preference labels. Each signal is expensive or unavailable outside domains with checkable answers. There is no answer checker for a proof sketch, a scientific explanation or most agent tasks, and human labels cost money and carry annotator bias.

Self-evolution (SE) is the bet that the model can supply the signal itself: it samples answers, judges or critiques them, and trains on the result. A wave of 2025 papers reported large label-free gains. [TTRL](https://arxiv.org/abs/2504.16084) uses majority votes over the model's own answers as rewards on unlabeled questions and reports a 211% relative [pass@1](https://arxiv.org/abs/2107.03374) gain on [AIME 2024](https://huggingface.co/datasets/HuggingFaceH4/aime_2024) for [Qwen2.5-Math-7B](https://arxiv.org/abs/2409.12122); [INTUITOR](https://arxiv.org/abs/2505.19590) rewards the model's own confidence and reports matching [GRPO](https://arxiv.org/abs/2402.03300) with gold rewards on math. Other results call for caution. [Spurious Rewards](https://arxiv.org/abs/2506.10947) found that random rewards raised Qwen2.5-Math-7B on [MATH500](https://huggingface.co/datasets/HuggingFaceH4/MATH-500) by 21.4 points, against 29.1 points for true rewards, so a gain under a self-generated signal does not prove that the signal carried information.

The paper states the problem precisely. Given only a base model $\mathcal{M}$ and a set of unlabeled prompts $\mathcal{D}$, with no answer key, tools or outside judge, how much of the improvement that ground-truth labels would buy can be recovered when every solution, judgment and preference label comes from $\mathcal{M}$ itself? What makes this hard is circularity: the judge is the model that made the mistakes, so on problems it cannot solve it is unlikely to recognize the right answer. A second question rides along: can a model trained on puzzles it mostly solves get better at harder ones it mostly fails? Claims of self-improvement beyond current ability assume exactly this easy-to-hard transfer.

The stakes are practical. If closed-loop SE recovers most of the oracle gain, any domain with a prompt set becomes trainable, and the labeling budget turns into an inference budget. If it recovers little, most label-free gains are the model concentrating on answers it already produces, and money is better spent on verifiers and labels. The paper's testbed makes the question measurable: on [Knights and Knaves](https://huggingface.co/datasets/K-and-K/knights-and-knaves) (KK) logic puzzles, [Gemma 3](https://arxiv.org/abs/2503.19786) 4B starts at 31.0% exact-match accuracy, and the question becomes how far its own labels can push that number compared with labels from the answer key.

## 2. Prior Attempts and Why They Fall Short

Four lines of work touch this question. None of them answers it as posed, mostly because nobody had run the controlled comparison.

**Self-training with answer checks (works, but needs labels).** [STaR](https://arxiv.org/abs/2203.14465) keeps the rationales that reach the correct final answer and fine-tunes on them. [ReST-EM](https://arxiv.org/abs/2312.06585) scales the same idea with binary correctness feedback, and [Iterative RPO](https://arxiv.org/abs/2404.19733) turns correct and incorrect chains into [DPO](https://arxiv.org/abs/2305.18290) pairs over several rounds. All three need the answer key or a checker. They are what the paper's oracle arm imitates, so they bound the question from above without answering it.

**Self-judging and self-consistency (tried, reported to work, never matched against an oracle twin).** [Self-Rewarding Language Models](https://arxiv.org/abs/2401.10020) has a 70B model grade its own responses as an LLM judge and trains it with three rounds of iterative DPO, improving instruction following. [Large Language Models Can Self-Improve](https://arxiv.org/abs/2210.11610) and [ScPO](https://arxiv.org/abs/2411.04109) label by agreement among sampled answers ([self-consistency](https://arxiv.org/abs/2203.11171)) instead of by judgment, and ScPO reports closing the gap with gold-label training on [GSM8K](https://arxiv.org/abs/2110.14168) and [MATH](https://arxiv.org/abs/2103.03874), with strong results on logic-grid puzzles. [ICM](https://arxiv.org/abs/2506.10139) searches for mutually consistent labels and reports matching golden supervision on GSM8K verification. These results come from different tasks, signals, models and compute budgets, and almost none trains an oracle through the identical pipeline, so they cannot be compared with each other or with a ceiling.

**Self-correction and refinement (tried at inference time, often failed).** [Self-Refine](https://arxiv.org/abs/2303.17651) loops generate, critique and revise at inference. [Huang et al. (2023)](https://arxiv.org/abs/2310.01798) showed that intrinsic self-correction without external feedback usually fails to improve reasoning and sometimes makes it worse. [SCoRe](https://arxiv.org/abs/2409.12917) trains the skill with multi-turn RL, and [ARIES](https://arxiv.org/abs/2502.05605) turns refinement into iterative preference data. Whether revision helps when it is used to build training data, with the same model judging, was open.

**Online RL with intrinsic rewards (works in reports, attribution unclear).** TTRL, INTUITOR, [EMPO](https://arxiv.org/abs/2504.05812), [R-Zero](https://arxiv.org/abs/2508.05004), [Language Self-Play](https://arxiv.org/abs/2509.07414) and [Absolute Zero](https://arxiv.org/abs/2505.03335) (AZR) replace the answer key with votes, confidence, entropy or self-play. Some quietly leave the closed loop: AZR checks its self-proposed tasks with a Python executor. Each reports results with its own base model, data and compute, so the share of the gain that comes from the internal signal is unknown, and [No Free Lunch](https://arxiv.org/abs/2506.17219) reports that internal-feedback RL helps base models early, then degrades, and gives instruction-tuned models little.

Theory frames the tension. [Mind the Gap](https://arxiv.org/abs/2412.02674) formalizes the generation-verification gap that self-improvement exploits and finds it grows with pretraining compute. [The sharpening view](https://arxiv.org/abs/2412.01951) models self-improvement as moving probability onto answers the model already rates highly. [Yue et al.](https://arxiv.org/abs/2504.13837) find that RLVR raises pass@1 while base models win at large $k$, and [model collapse](https://www.nature.com/articles/s41586-024-07566-y) shows what recursive training on unfiltered model output does to a distribution's tails. What was missing is a measurement in which the only change between a self-evolution run and its reference run is the source of the labels, on a task with exact answers and a difficulty knob.

## 3. How the Authors Could Have Arrived at the Idea

The introduction gives part of the origin story: the authors set the label-free successes against the evidence on model collapse and on the limits of internal feedback, and say that these results motivate a focused empirical question. The steps below reconstruct how someone holding that literature could arrive at the design.

1. **Verifiable rewards work, and the verifier is the bottleneck.** RLVR made reasoning models strong (DeepSeek-R1, [Tülu 3](https://arxiv.org/abs/2411.15124)), but only where a program can check the answer. Anyone who wants the same gains elsewhere needs a substitute for the checker.
2. **Label-free papers claim the substitute exists.** Self-judging (Self-Rewarding Language Models), self-verification ([Can Large Reasoning Models Self-Train?](https://arxiv.org/abs/2505.21444)), confidence (INTUITOR) and majority vote (TTRL) all report gains with no labels at all.
3. **The gains are hard to attribute.** Random rewards work for some models (Spurious Rewards), internal feedback stops helping instruction-tuned models (No Free Lunch), and intrinsic self-correction often hurts (Huang et al., 2023). The sharpening analysis predicts that self-training mostly concentrates mass on answers the model can already produce. Every positive result uses its own model, data, algorithm and budget, so none isolates what the self-generated signal contributed.
4. **The puzzle raises a question about reference points.** Comparing against the base model measures the whole pipeline; comparing against other published methods mixes in different models and compute. A natural next thought is a counterfactual run that keeps everything fixed and swaps only where the labels come from. Gold-labeled iterative DPO (Iterative RPO) already shows what such a run looks like.
5. **The counterfactual needs a task whose ground truth exists but can be hidden, with difficulty on a dial.** Math benchmarks carry contamination and answer-parsing noise, and code needs an executor, which would break the closed loop. [Knights and Knaves](https://arxiv.org/abs/2410.23123) puzzles are generated by a program with a unique solution and their difficulty is the number of people (the reasons the paper itself gives), and [Logic-RL](https://arxiv.org/abs/2502.14768) had shown they make a workable RL testbed. Training on small puzzles and testing on large ones measures easy-to-hard transfer for free.
6. **The paper's answer follows.** Take the SE recipes the literature already uses (judge and filter, critique and revise as in Self-Refine and ARIES, repeated rounds, an easy-first curriculum), run each offline through one DPO pipeline, give each an oracle twin labeled by the answer key, and repeat across model sizes, since Mind the Gap predicts that the verification signal depends on scale.

## 4. The Core Intuition

Self-evolution can only be as good as the model's ability to tell its own right answers from its wrong ones. So run the identical training pipeline twice, once with preference labels from the model's own judgment and once with labels from the answer key, and read the price of self-supervision off the accuracy difference. A student who grades a practice exam before studying from it is the right picture, and it predicts three things: grading helps only when the student recognizes correct answers more reliably than they produce them, it cannot teach material the student never gets right on any attempt, and it collapses when the grading is close to a coin flip. The paper's measurements line up with all three: gains track the critic's quality across model sizes, Pass@32 does not move, and the 1B model, whose critic is at chance, gains nothing.

## 5. The Method on a Real Example

Take a real three-person puzzle from the public KK training split (item 101). Michael says that Mason is not a knight. Mason says that Michael is a knight and Jacob is a knave. Jacob says that if Michael is a knight, then Jacob is a knight. Knights always tell the truth, knaves always lie; who is which? The unique solution is Michael knight, Mason knave, Jacob knight. The learner never sees it; only the oracle arm and the final evaluation do. Here is SimpleSE, the basic recipe, on this puzzle with Gemma 3 4B and the default settings of Appendix B.

![Figure 1 of the paper: the four self-evolution recipes. Top: single-round SimpleSE and RevisionSE. Bottom: iterative and curriculum rounds.](figures/figure_1.svg)

1. **Generate.** The model, prompted as a generator, samples $n_1 = 8$ solutions. It solves 62% of 2–3 person puzzles (Table 1), so a plausible draw is five answers of "Michael knight, Mason knave, Jacob knight" and three of "Michael knight, Mason knave, Jacob knave". The second is wrong: if Jacob were a knave, Mason's claim would be true, and a knave cannot say something true. (The five-three split is my illustration; the paper shows no worked example.)
2. **Judge sixteen times.** The same model, prompted as a critic, judges each solution $n_2 = 16$ times. The KK critic prompt in Appendix C (present in the PDF, lost in the HTML version) asks it to check the deductive logic and the case analysis, then end with `CRITIC RESULT: SOLUTION IS CORRECT` or `CRITIC RESULT: SOLUTION IS INCORRECT`. Each solution gets a score $\hat{p}$, the fraction of CORRECT verdicts.
3. **Threshold.** With $\tau = 0.6$ a solution is positive if at least 10 of 16 verdicts say correct, negative if at most 6 do, and discarded otherwise. The base 4B critic is weak: on a balanced sample of its own KK solutions it accepts 52% of the correct ones and 42% of the incorrect ones (Table 6). On this puzzle some right answers will therefore be labeled negative and some wrong ones positive.
4. **Pair.** Each positive is paired with a negative from the same puzzle as $(y_w, y_l)$. The definition in Section 2 admits every positive-negative combination; the paper does not say how many pairs a puzzle may contribute and never reports how many pairs a run produces.
5. **Train.** Pairs from all training puzzles go into one round of DPO with full fine-tuning: learning rate $5\times10^{-7}$, 3 epochs, batch size 256, sequence length 4096. The DPO $\beta$ is not reported.
6. **Evaluate.** The trained model answers the KK test split (100 puzzles for each size from 2 to 8 people) with one sample at temperature 0.7, scored by exact match of the full assignment and averaged over four seeds. The "All" column is the mean over the seven sizes, so the 6–8 person bucket carries 3/7 of the weight; this reproduces every row I checked. For this recipe the paper reports 31.0% before and 40.7% after.

The oracle twin replaces steps 2 and 3 with an exact-match check against the answer key: the five correct answers become positives, the three wrong ones negatives, and nothing is discarded. It reaches 46.6%.

The example skipped three recipes. RevisionSE replaces voting with a critique-and-revise chain of up to four rounds (the critic writes feedback, a reviser prompt rewrites the solution) and keeps a pair only when a solution the critic called incorrect turns into one it calls correct; most successful chains take 3 to 5 steps (Table 8). Iterative SE reruns the whole loop on the same prompts with the newly trained model. Curriculum SE runs one round on 2–3 person puzzles, then one on 4–5 person puzzles. The experiments on [OpenThoughts3](https://huggingface.co/datasets/open-thoughts/OpenThoughts3-1.2M) prompts use a generic critic prompt, since those prompts have no checkable answers.

## 6. The Math from Zero

The paper has no derivation. Its math is two definitions, the DPO loss and a voting filter, and both matter for judging the results. Below they are built from scratch, followed by one back-of-envelope calculation of my own.

**DPO.** A preference triple $(x, y_w, y_l)$ says that for prompt $x$, answer $y_w$ is better than answer $y_l$. DPO builds on the [Bradley-Terry model](https://en.wikipedia.org/wiki/Bradley%E2%80%93Terry_model), in which the probability that $y_w$ beats $y_l$ is $\sigma(r(x,y_w) - r(x,y_l))$ for some score $r$, with $\sigma(z) = 1/(1+e^{-z})$ turning a score difference into a probability. Its key move is to use the model itself as the score, $r_\theta(x,y) = \beta \log \frac{\pi_\theta(y\mid x)}{\pi_{\text{ref}}(y\mid x)}$: how much more likely the trained model $\pi_\theta$ makes answer $y$ than the frozen starting model $\pi_{\text{ref}}$ did, scaled by $\beta > 0$. Maximizing the Bradley-Terry likelihood of the labeled pairs gives the loss in the paper:

$$\mathcal{L}_{\text{DPO}}(\pi_{\theta};\pi_{\text{ref}})=-\mathbb{E}_{(x,y_{w},y_{l})\sim\mathcal{D}_{\text{pref}}}\Big[\log\sigma\Big(\beta\log\tfrac{\pi_{\theta}(y_{w}\mid x)}{\pi_{\text{ref}}(y_{w}\mid x)}-\beta\log\tfrac{\pi_{\theta}(y_{l}\mid x)}{\pi_{\text{ref}}(y_{l}\mid x)}\Big)\Big]$$

In words: raise the winner's probability, relative to where it started, by more than the loser's. When the margin inside $\sigma$ is already large, $\log\sigma \to 0$ and the pair stops contributing; when the margin is negative, the gradient is strongest. $\beta$ sets how far the model may drift from $\pi_{\text{ref}}$, with larger values holding it closer. The property that matters here is that DPO trusts the label's direction completely. A flipped pair, whose winner is the wrong answer, pushes toward the wrong answer as hard as a correct pair pushes toward the right one.

**Thresholded voting.** For a solution $\hat{y}$ to prompt $q$, the critic is queried $n$ times, each verdict $Z_j$ is 1 for CORRECT and 0 otherwise, and the score is the vote share

$$\hat{p}(q,\hat{y})=\tfrac{1}{n}\sum_{j=1}^{n}Z_{j}.$$

The label is positive if $\hat{p} \ge \tau$, negative if $1-\hat{p} \ge \tau$, and missing otherwise. Each verdict is a noisy coin whose bias depends on the solution; sixteen flips estimate the bias, and the threshold keeps only solutions the critic is consistently sure about. At $\tau = 0.5$ this is plain majority vote with nothing discarded. As $\tau \to 1$ only unanimous verdicts survive: precision rises and the number of usable pairs collapses, which is the data sparsity the paper sees at $\tau = 0.8$. Voting averages away the critic's randomness but leaves its bias untouched: if the critic consistently believes a particular wrong solution, sixteen votes agree with confidence. Figure 2(a) shows the precision side of the trade. Accuracy on the solutions that survive the filter rises with $\tau$ and jumps after one round of SimpleSE, but the figure does not show how many solutions survive.

![Figure 2(a) of the paper: verifier accuracy of Gemma 3 4B on KK training solutions as the threshold rises, before and after one round of SimpleSE.](figures/figure_2.svg)

**How noisy are self-made pairs?** Take a puzzle with one correct solution C and one incorrect solution I, and a critic that labels a correct solution positive with probability $r$ (its recall) and an incorrect one positive with probability $f$ (its false-positive rate). A right-way pair, C over I, forms with probability $r(1-f)$; a flipped pair forms with probability $(1-r)f$. If the two judgments are independent, the share of informative pairs that point the right way is

$$q_{\text{right}}=\frac{r\,(1-f)}{r\,(1-f)+(1-r)\,f}.$$

Table 6 gives $r = 0.52$ and $f = 0.42$ for the base 4B critic, so $q_{\text{right}} \approx 0.30/(0.30+0.20) = 0.60$. After one round of SimpleSE ($r = 0.62$, $f = 0.18$) it is 0.88, and for the base 1B critic ($r = 0.32$, $f = 0.30$) it is 0.52, a coin flip. This is the equation to remember: the value of a self-generated label is set by the critic's likelihood ratio $r/f$ (1.24 for the base 4B critic, 3.4 after one round), and because DPO trusts every direction, a ratio near 1 makes the pairs close to noise. It explains the paper's scale trend, and it raises a question the paper leaves open (section 9).

## 7. How the Experiments Test the Claims

- **Question:** How close does one round of closed-loop SE come to the same round with oracle labels? → **Experiment:** SimpleSE against oracle-labeled DPO on Gemma 3 4B, trained on 2–3 person KK puzzles and tested on 2–8 (Tables 1 and 3). → **Answer:** SE recovers about 60% of the oracle's gain over the base model.
- **Question:** Does richer self-feedback close the gap? → **Experiment:** RevisionSE against SimpleSE and the oracle at 1B, 4B and 12B (Table 3). → **Answer:** Revision helps at 4B and 12B and hurts at 1B; at 12B it lands within 0.8 points of the oracle.
- **Question:** Do repeated rounds keep paying? → **Experiment:** Up to three SimpleSE rounds on the same prompts, with and without a final oracle round (Table 1). → **Answer:** Returns shrink fast, and one oracle round on top of one SE round (53.2%) beats three SE rounds.
- **Question:** Does an easy-first curriculum help? → **Experiment:** 2–3 then 4–5 person puzzles, against mixing 2–5 person puzzles from the start, for both SE and oracle (Table 2). → **Answer:** The curriculum beats mixing for both arms, so it is not specific to SE, and the gap to the matched oracle stays at 8.5 points.
- **Question:** Does SE depend on scale? → **Experiment:** SimpleSE at 1B, 4B and 12B, with the 27B base model as a reference line (Figure 2b). → **Answer:** Nothing at 1B (most thresholds lower accuracy), the largest gain at 4B (+9.7 points), and 12B lands near the 27B line.
- **Question:** Is the critic the bottleneck? → **Experiment:** The critic's confusion matrix on 100 balanced KK solutions before and after SE (Table 6), and four critic prompts scored against [Gemini 2.5 Pro](https://arxiv.org/abs/2507.06261) given the answer key (Tables 10 to 13). → **Answer:** The base 4B critic is near chance on KK (55% accuracy) and improves after SE; the 1B critic barely moves.
- **Question:** Does SE expand what the model can solve or sharpen what it already solves? → **Experiment:** Pass@1 and Pass@32 over three SE rounds on KK and MATH500 (Table 7). → **Answer:** It sharpens: Pass@1 rises while Pass@32 on KK stays near 78%.
- **Question:** Does the picture hold on realistic reasoning data? → **Experiment:** SimpleSE on 20K OpenThoughts3 prompts, tested on GSM8K, MATH500, [MATHHard](https://arxiv.org/abs/2103.03874) (MATH level 5), [TabMWP](https://promptpg.github.io) and KK, beside released INTUITOR and AZR models, plus a 5K to 40K data-size sweep (Table 4, Figure 4). → **Answer:** Gains are small, at most 2.9 points (TabMWP for Gemma 3 4B), and taper at the largest data size.
- **Question:** How should a budget be split between generations and critic passes? → **Experiment:** A grid over 4, 8 and 16 generations and critic passes at four thresholds, plus a ground-truth panel (Figure 3). → **Answer:** The paper concludes that critic passes are the better buy; section 9 explains why the grid cannot carry that conclusion.
- **Claims the experiments do not test.** The fourth contribution says the oracle gap appears on both KK and OpenThoughts3, but Table 4 has no oracle arm ("no clear oracle option"). The Discussion blames the gap on critic noise, yet no experiment changes the critic's quality while holding the generator fixed. The statement that SimpleSE can outperform INTUITOR and AZR compares an instruction-tuned starting point with methods trained from base models, and mixes re-measured numbers with numbers copied from original reports (the asterisks in Table 4). The title's "generalization gap" suggests SE fails specifically on harder, out-of-distribution puzzles, but SimpleSE recovers 54% of the oracle's gain on the 2–3 person training distribution and 65 to 67% on the 4–8 person buckets (Table 1). Finally, the reported spreads come from four evaluation seeds; nothing indicates repeated training runs.

![Figure 2(b) of the paper: KK accuracy of Gemma 3 1B, 4B and 12B before and after one round of SimpleSE; the dashed line is the 27B base model. The 1B bar uses threshold 0.8 (its best), the 4B and 12B bars threshold 0.6.](figures/figure_3.svg)

## 8. Take-aways

- **Audit any self-improvement claim against a matched oracle twin.** Without one, a self-labeled gain says nothing about the labels. Here the twin shows that one round of self-judged DPO at 4B buys about 60% of what the same round buys with true labels.
- **Self-judgment on these puzzles is weak at small scale.** Gemma 3 4B agrees with an answer-key-informed judge on 53% to 60% of KK solutions depending on the prompt (Table 11), and 1B is at chance. Measure the critic's recall and false-positive rate on a small labeled sample before running SE; their ratio predicts how noisy the pairs will be.
- **Expect sharpening, not new skills.** Three SE rounds moved Pass@1 on KK from 31.0% to 44.1% while Pass@32 stayed between 77% and 79%. The headroom Pass@k minus Pass@1 bounds what SE can harvest; it is 47 points on KK and 18 on MATH500, which fits the small math gains.
- **Revision-based data needs a capable reviser.** In one revision step the 4B model fixed 27 of 41 wrong solutions and broke 12 of 59 correct ones (Table 9). At 1B the helpful and harmful flips are about equal, so revision mostly adds noise.
- **Spend scarce labels late.** In the curriculum runs, a self-labeled round followed by an oracle round (53.3%) matches two oracle rounds (53.3%), while an oracle round followed by a self-labeled round tops out at 48.0% (Table 2). SE is a cheap first pass that true labels can then finish.

## 9. The Most Fragile Assumption

The assumption: **the accuracy difference between a self-evolution run and its oracle run measures the quality of the self-generated labels.** Every headline number is such a difference: the "8–13%" gap in the abstract, introduction and discussion, the 98.5% of oracle performance for 12B RevisionSE, the claim that the gap persists through iteration and curriculum, and the Discussion's explanation that critic noise causes it. For the difference to mean that, the two arms must differ only in who labels the pairs, and the difference must exceed run-to-run noise. In this paper neither condition holds cleanly.

**The arms are not matched.** The "8–13%" range subtracts every SE result from 53.3%, which is the two-round curriculum oracle of Table 2:

| Recipe (Gemma 3 4B) | SE accuracy | Gap to 53.3 (headline) | Matched oracle | Gap to matched oracle |
|---|---|---|---|---|
| SimpleSE, 1 round | 40.7 | 12.6 | 46.6 (1 round) | 5.9 |
| RevisionSE, 1 round | 42.2 | 11.1 | 46.6 (1 round) | 4.4 |
| Iterative SE, 3 rounds | 44.1 | 9.2 | none reported | n/a |
| Curriculum SE, 2 rounds | 44.8 | 8.5 | 53.3 (2 rounds) | 8.5 |

Thresholding also discards the solutions the critic is unsure about, so SE trains on fewer pairs than the oracle and, with the epoch count fixed at three, takes fewer optimizer steps. The paper never reports pair counts. RevisionSE trains on revision pairs that the oracle arm never sees.

**The SE numbers are chosen on the test set.** There is no validation split. The three-round 44.1% is the best of four third-round thresholds, whose mean (42.4%) is below the second round's 43.3%; the curriculum's 44.8% is also the best of four, and RevisionSE is the best of several revision variants the paper does not report. The maximum of four draws with a standard deviation of 1.8 points sits about 1.9 points above their mean. The oracle arms get no such selection.

**The noise is as large as the effects.** Figure 3 gives a direct read of training noise. In its ground-truth panel the number of critic passes cannot matter, because oracle labels ignore the critic, yet accuracy ranges from 46.6% to 48.6% at 8 generations and from 42.1% to 47.8% at 16. Treating those cells as replicates gives a standard deviation of about 1.8 points per run and 2.6 points for the difference between two runs. The 12B near-match (0.8 points), RevisionSE's edge over SimpleSE at 4B (1.5 points) and the third SE round (0.8 points) all sit inside that band. The same grid undercuts the cost advice: averaged over its twelve SE cells, going from 4 to 16 critic passes adds 1.5 points and going from 4 to 16 generations adds 2.6 points, for similar growth in total model calls.

![Figure 3 of the paper: accuracy after one round of SimpleSE on Gemma 3 4B for 4, 8 or 16 generations (x-axis) and critic passes (y-axis) at four thresholds. The right panel uses ground-truth labels, where the critic axis should have no effect.](figures/figure_4.png)

**The label signal looks too weak to explain the gain.** By the calculation in section 6, the base 4B critic points about 60% of informative pairs the right way, a net directional signal per mixed pair of about a tenth of the oracle's, yet SimpleSE recovers about 62% of the oracle's gain. Three readings fit: DPO's benefit saturates after a few correct pairs, the critic is better on real training pairs than on Table 6's balanced sample (which also does not say how discarded solutions were counted), or much of the gain does not depend on label direction at all (sharpening, or learning the answer format that exact match rewards). The paper runs no shuffled-label control to tell these apart, although work it cites (Spurious Rewards) shows that label-independent gains are real for some models.

**The reference is also a low bar.** The oracle is one offline DPO round over eight of the model's own samples. For context, Logic-RL's rule-based online RL lifted [Qwen2.5-7B-Instruct-1M](https://arxiv.org/abs/2501.15383) from 0.19 to 0.89 average accuracy on KK puzzles with 2 to 8 people, trained on fewer than 5,000 puzzles with 3 to 7 people, while this paper's oracle moves [Qwen2.5-7B-Instruct](https://arxiv.org/abs/2412.15115) from 17.3% to 30.6% (Table 5). Data, algorithm and checkpoint differ, so this is no controlled comparison, but it means "close to the oracle" describes offline DPO on self-samples, and the conclusion that internal feedback is no substitute for verifiable rewards reaches beyond what was tested.

**If the assumption fails**, the defensible result shrinks to this: one round of self-judged DPO at 4B buys roughly 60% of what one oracle round buys, give or take 3 points. The 12B near-match, the ranking of RevisionSE above SimpleSE, the gains across recipes and the critic-noise explanation all become unresolved, and the paper measures the gap between two pipelines more than the price of self-supervision. The direction of the main conclusion, that self-labels trail true labels at 4B, would probably survive; its size and its cause would not.

## 10. A One-Week Minimal Reproduction

**Claim to test:** one round of SimpleSE on Gemma 3 4B lifts KK accuracy from about 31% to about 41%, short of a matched oracle round at about 47%, and the gain comes from the labels. It is the paper's central number, it is cheap, and two extra arms turn it into a test of the assumption in section 9. The authors have released no code, so this is a re-implementation.

**Setup.**

- Model: `gemma-3-4b-it`.
- Data: the 2–3 person puzzles of the public KK training split (200 with two people, 1,000 with three; the paper does not say how many it used), and the KK test split (100 puzzles for each size from 2 to 8).
- Tools: [vLLM](https://arxiv.org/abs/2309.06180) for sampling and the DPO trainer in [TRL](https://github.com/huggingface/trl) for training.
- Compute: one node with eight 80 GB GPUs for a week is ample. One round samples 9,600 solutions and makes 153,600 critic calls, which by my estimate takes a few GPU-hours with vLLM if critiques stay under about 1,000 tokens. Full fine-tuning of a 4B model with mixed-precision Adam needs roughly 64 GB for weights, gradients and optimizer states before activations and the frozen reference model, so shard it across several GPUs, or use [LoRA](https://arxiv.org/abs/2106.09685) on one GPU and report the deviation.

**Procedure.**

1. Evaluate the base model: one sample per puzzle at temperature 0.7, four seeds, exact match on the full assignment, "All" as the mean over the seven sizes. Expect about 31%.
2. Sample 8 solutions per training puzzle, judge each 16 times with the Appendix C KK critic prompt, label with $\tau = 0.6$, form pairs and record their number.
3. Label the same solutions by exact match to build the oracle pairs, then build a second oracle set subsampled to the SE pair count.
4. Build a shuffled set: the SE pairs with winner and loser swapped for a random half of them.
5. Train the four arms (SE, oracle, count-matched oracle, shuffled) with DPO at learning rate $5\times10^{-7}$, 3 epochs and batch size 256 (Appendix B). The paper gives no $\beta$; use 0.1 and report it. Run three training seeds per arm.
6. Evaluate every model as in step 1 and report the mean and standard deviation across training seeds.

**Metric and baseline.** "All" exact-match accuracy on the KK test split, against the untrained model.

**If the paper is right**, SE lands near 40%, the oracle near 46% to 48%, the count-matched oracle clearly above SE, the shuffled arm near the base model, and the spread across training seeds stays under 2 points. **If it is wrong**, the shuffled arm keeps most of the SE gain (the gain does not come from the labels), the count-matched oracle falls to SE's level (the gap is data quantity), or the seed spread exceeds the SE-oracle difference (the gap is noise).

## 11. Designing a Counterexample

All three counterexamples attack the assumption of section 9 or the causal story built on it.

### Counterexample 1: majority-vote labels on the same puzzles

**Why the mechanism should fail.** The paper's only closed-loop signal is an LLM critic, and at 4B that critic agrees with an answer-key-informed judge on 53% to 60% of KK solutions (Table 11). KK answers are discrete assignments, though, and the base model's Pass@32 on KK is 78% (Table 7) with 62% Pass@1 on the 2–3 person training puzzles, so the most common answer among 32 samples should usually be correct. Self-consistency stays inside the closed loop, since it uses only $\mathcal{M}$ and $\mathcal{D}$. ScPO reports that consistency-based preference pairs close the gap with gold labels on math benchmarks, and TTRL trains on vote-based rewards.

**Test.** Run the 4B pipeline unchanged except for the labels: a solution is positive if its final assignment equals the plurality answer among 32 samples (keep only puzzles where the plurality holds at least half the votes) and negative otherwise. Match pair counts to the oracle and use three training seeds.

**What refutes the paper.** If vote-labeled SE reaches about 45% against the one-round oracle's 46.6%, internally generated supervision is sufficient on this task, and the gap the paper measures belongs to its judge-based way of extracting labels. That contradicts the abstract's conclusion that internal supervision "remains insufficient".

### Counterexample 2: a strong critic inside the same loop

**Why the mechanism should fail.** The Discussion attributes the gap to critic noise and says that even Gemma 27B struggles to verify solutions. Table 13 disagrees: with the first generic prompt, the 27B critic matches the answer-key-informed judge on 90.0% of KK solutions, while the KK-specific prompt, the one Figure 2(a) tracks, reaches only 68.3%. If noise drives the gap, SE with a 90%-accurate critic should nearly match its oracle twin.

**Test.** Gemma 3 27B on 2–3 person KK puzzles, SimpleSE with the best generic prompt against the oracle, matched pair counts, three seeds. A cheaper variant runs 12B with the best of the four prompts.

**What refutes the paper.** A gap of 5 points or more with a 90%-accurate critic says critic noise is not the main cause. A gap that vanishes says the "persistent gap" is a property of small models and weak prompts, not of closed-loop SE.

### Counterexample 3: verifiable math with an oracle arm

**Why the mechanism should fail.** The paper explains its small OpenThoughts3 gains by open-ended prompts that the critic cannot judge. Yet the 4B critic matches the reference judge on 80.6% to 88.9% of MATH solutions (Table 10) against 53% to 60% on KK, and SE gained more on KK. A simpler explanation is headroom: Pass@32 minus Pass@1 is 47 points on KK and 18 on MATH500 (Table 7), and SE only converts sampling successes into first-try successes.

**Test.** Train 4B on MATH training prompts, whose answers can be checked, with SimpleSE and with an exact-match oracle, and evaluate on MATH500.

**What refutes the paper.** If SE roughly matches the oracle and both gain little, the small math gains come from limited headroom, refuting the verifiability explanation. If the oracle clearly beats SE, the explanation survives.

## 12. A Follow-up Idea

**Problem.** Closed-loop SE as studied here labels a fixed prompt set by judging it, and judging fails exactly where improvement is needed: the 4B critic is near chance on KK, Pass@32 does not move, and the curriculum cannot climb past puzzles the model can already judge. Every recipe in the paper keeps the same structure (solve, then grade the solution), so all of them inherit the grader's blind spots.

**Key insight.** Many reasoning tasks are inverse problems whose forward direction is easy. To make a KK puzzle you choose an assignment first (say Michael knight, Mason knave, Jacob knight) and then write statements that are true when a knight speaks and false when a knave does. Writing and checking one statement under a known assignment means evaluating a short Boolean formula, which a small model can do far more reliably than solving or judging a whole puzzle. The forward construction hands over the label for free: the assignment the model started from. This replaces the critic with the asymmetry between generating a problem from its answer and inferring the answer from the problem, a different property from the generation-verification gap that SE relies on.

**Approach sketch.**

1. The model samples an assignment for $n$ people, with $n$ allowed to exceed the training range (for example 4 to 8).
2. It writes one statement per person, conditioned on the assignment and in the style of the prompts in $\mathcal{D}$.
3. It re-evaluates each statement under the assignment, one statement at a time, and drops puzzles where any local check disagrees with the speaker's role.
4. It solves its own puzzles; solutions matching the constructed assignment become winners. A losing solution must violate a statement that a local check can point to, which handles puzzles with more than one valid assignment.
5. Train with DPO, then raise $n$ and repeat.

**Closest work and the difference.** [Synthetic Prompting](https://arxiv.org/abs/2302.00618) generates a reasoning chain first and a question from it, but for in-context demonstrations, not training labels. Absolute Zero builds tasks whose answers are known by running code, which requires the external executor this paper's setting forbids. [Self-Questioning Language Models](https://arxiv.org/abs/2508.03682) and R-Zero generate their own questions but label the answers by majority vote over the solver's samples (the former switches to self-written unit tests for code), so the labels inherit the solver's errors. [R-Quest](https://arxiv.org/abs/2610.04299) reports that invalid self-generated questions pile up over rounds of self-training, the main risk here. The proposal differs in where the label comes from: the construction itself, checked by local forward evaluation, with no judge, executor or vote.

**First experiment.** Gemma 3 4B builds 5,000 puzzles with 4 to 8 people. Using the KK reference solver for measurement only, record the share of puzzles whose constructed assignment is valid and the share with a unique solution. Then train on pairs from the valid puzzles and compare on the KK test split with SimpleSE (40.7%) and the one-round oracle (46.6%), looking hardest at the 6–8 person bucket, where SimpleSE reaches 17.5% and the oracle 21.4%.

**Most likely reason it fails.** The model misjudges the truth value of nested statements (biconditionals under negation are the obvious trap), so constructed labels end up as noisy as the critic's. A second risk is that self-made puzzles are too regular, so the model learns the quirks of its own generator instead of the test distribution.

## Related Papers

This paper sits between two literatures that rarely meet. One reports label-free gains: self-rewarding and self-verifying models (Self-Rewarding Language Models, Can Large Reasoning Models Self-Train?), consistency-based labels (ScPO, TTRL), confidence and entropy rewards (INTUITOR, EMPO) and self-play (Absolute Zero, R-Zero). The other explains or limits those gains: the generation-verification gap (Mind the Gap), sharpening, spurious rewards, the fading benefit of internal feedback (No Free Lunch) and the bounded reach of RLVR (Yue et al.).

Its contribution is methodological: a matched oracle twin for each SE recipe, on a task with exact answers and a difficulty dial. That pushes the field toward reporting self-improvement as a fraction of an oracle gain, and toward asking which internal signal (judgment, consistency or confidence) carries information, a comparison the paper sets up but does not run.

- [Mind the Gap: Examining the Self-Improvement Capabilities of Large Language Models](https://arxiv.org/abs/2412.02674) (2412.02674): formalizes the generation-verification gap that SimpleSE depends on and shows it grows with pretraining compute; the 1B, 4B and 12B results here are a KK instance of that scaling.
- [Self-Improvement in Language Models: The Sharpening Mechanism](https://arxiv.org/abs/2412.01951) (2412.01951): the theory behind this paper's rising Pass@1 and flat Pass@32, and it predicts that offline sharpening works only when the base model already covers good answers.
- [Self-Consistency Preference Optimization](https://arxiv.org/abs/2411.04109) (2411.04109): a closed-loop preference method that labels by vote agreement instead of self-judgment and reports closing the gap to gold labels; the most direct challenge to this paper's conclusion, and absent from its comparisons.
- [No Free Lunch: Rethinking Internal Feedback for LLM Reasoning](https://arxiv.org/abs/2506.17219) (2506.17219): the online-RL counterpart of this study, finding that internal-feedback rewards give instruction-tuned models little and degrade with longer training.
- [Spurious Rewards: Rethinking Training Signals in RLVR](https://arxiv.org/abs/2506.10947) (2506.10947): random rewards recover most of the true-reward gain for Qwen2.5-Math-7B, which is why a shuffled-label control matters for any self-labeling result.
- [Iterative Reasoning Preference Optimization](https://arxiv.org/abs/2404.19733) (2404.19733): gold-labeled iterative DPO on reasoning chains, the template the paper's oracle arm follows.
- [Logic-RL: Unleashing LLM Reasoning with Rule-Based Reinforcement Learning](https://arxiv.org/abs/2502.14768) (2502.14768): ground-truth online RL on Knights and Knaves, a much stronger use of the answer key than one offline DPO round.
- [On Memorization of Large Language Models in Logical Reasoning](https://arxiv.org/abs/2410.23123) (2410.23123): introduces the KK generator and dataset, including the person-count difficulty dial this paper uses for easy-to-hard tests.

---
*Generated by ppagent 2.0.0 (deep read) on 2026-11-05 03:42 with Claude Code (claude-opus-5-5).*
