# On the Generalization Gap in Self-Evolving Language Model Reasoning

**Authors:** Zhenting Qi, Susanna Maria Baby, Stefanie Anna Baby, Kan Yuan, Andrew Tomkins, Tu Vu, Da-Cheng Juan, Cyrus Rashtchian  
**ArXiv ID:** [arXiv:2606.01075](https://arxiv.org/abs/2606.01075) | **Date:** 2026-05-31 | **Category:** cs.CL  
**Paper Type:** Method / Algorithm  

> **TL;DR:** Under a strict closed-loop formulation where a model relies solely on an unlabeled prompt set and internally generated supervision (without external ground-truth rewards or external tools), self-evolution strategies systematically improve base model performance but hit an intrinsic performance plateau—leaving a persistent 8–13% generalization gap compared to oracle-supervised training.

---

## Overview Figure

![Figure 1](assets/figure1.png)  
*Figure 1: Taxonomy of self-evolution strategies analyzed in this paper (from simple to complex). The top row illustrates single-round self-evolution, where preference data are constructed from a single generator–verifier interaction, including (left) direct verification and (right) solution enhancement with revision and feedback. The bottom row illustrates multi-round self-evolution, where the generator–verifier procedure is applied repeatedly across training rounds.*

---

## 1. Background & Motivation

Post-training paradigms such as Supervised Fine-Tuning (SFT), Reinforcement Learning from Human Feedback (RLHF), and Reinforcement Learning from Verifiable Rewards (RLVR) have substantially advanced the reasoning capabilities of large language models (LLMs). However, these methods depend heavily on external human labels, verifiable sandbox environments, or ground-truth annotations.

Recently, **self-evolution (SE)** has emerged as a promising alternative, enabling LLMs to self-improve using internally generated supervision signals. Despite promising empirical findings, learning from synthetic or self-generated distributions risks model collapse, theoretical barriers, and diminishing returns without verifiable rewards. This paper investigates a minimal and controlled formulation: **How close can strict closed-loop self-evolution come to oracle-supervised training when given only an unlabeled prompt set $\mathcal{D}$ and a base model $\mathcal{M}$?**

---

## 2. Methodology & Key Formulations

The authors frame closed-loop self-evolution under a unified **Generator–Verifier ($\mathsf{GV}$) Game**, instantiating a single base model $\mathcal{M}$ into two roles via prompting:
1. **Generator ($\mathcal{G}$):** Proposes $k$ candidate reasoning solutions $\hat{y}_i \sim \mathcal{G}(\cdot \mid q)$ for query $q \in \mathcal{D}$.
2. **Verifier ($\mathcal{V}$):** Assigns binary judgments $\mathcal{V}(q, \hat{y}_i) \in \{\texttt{Correct}, \texttt{Incorrect}\}$.

### Thresholded Verification & Preference Extraction
To mitigate verifier noise, empirical correctness rate $\hat{p}(q, \hat{y})$ is computed over $n$ verifier calls:
$$\hat{p}(q, \hat{y}) = \frac{1}{n} \sum_{j=1}^{n} \mathbf{1}\{\mathcal{V}^{(j)}(q, \hat{y}) = \texttt{Correct}\}$$

A candidate is labeled positive if $\hat{p}(q, \hat{y}) \ge \tau$, negative if $1 - \hat{p}(q, \hat{y}) \ge \tau$, and discarded otherwise. Extracted preference pairs $(y_w, y_l)$ form dataset $\mathcal{D}_{\text{pref}}$.

### Offline Preference Optimization (DPO)
The model policy $\pi_\theta$ is fine-tuned against reference policy $\pi_{\text{ref}}$ via Direct Preference Optimization (DPO):

$$
\mathcal{L}_{\text{DPO}}(\theta) = -\mathbb{E}_{(x, y_w, y_l) \sim \mathcal{D}_{\text{pref}}} \left[ \log \sigma \left( \beta \log \frac{\pi_\theta(y_w \mid x)}{\pi_{\text{ref}}(y_w \mid x)} - \beta \log \frac{\pi_\theta(y_l \mid x)}{\pi_{\text{ref}}(y_l \mid x)} \right) \right]
$$

### Spectrum of SE Strategies
The paper categorizes self-evolution into four distinct strategies:
- **SimpleSE (Single-Turn Verification):** Static single-turn preference pair extraction.
- **RevisionSE (Multi-Turn Feedback):** The verifier provides natural language feedback, enabling the generator to revise incorrect answers into correct solutions.
- **Iterative SE:** Repeatedly applying $\mathsf{GV}$ and preference learning across sequential rounds ($\mathcal{M}_0 \to \mathcal{M}_1 \to \dots \to \mathcal{M}_T$).
- **Curriculum SE:** Structuring prompts by problem difficulty ($\mathcal{D}_{\text{easy}} \to \mathcal{D}_{\text{hard}}$) before preference fine-tuning.

---

## 3. Experimental Results & Benchmarks

Experiments are primarily evaluated on **Knights and Knaves (KK)** logical reasoning tasks (providing deterministic solutions and controllable 2–8 people difficulty levels) and extended to **OpenThoughts3** reasoning datasets (GSM8K, MATH500, TabMWP).

### Knights & Knaves (Gemma 3 4B Benchmark)
- **Base Model (`gemma-3-4b-it`):** 31.0% overall accuracy.
- **SimpleSE ($\tau = 0.6$):** 40.7% (+9.7% gain over baseline).
- **RevisionSE (Multi-turn):** 42.2% overall accuracy.
- **Iterative SE (3 Rounds):** 44.1% overall accuracy.
- **Curriculum SE (Easy $\to$ Hard):** 44.8% overall accuracy.
- **Oracle Verifier Supervision:** 53.3% overall accuracy (leaving a persistent ~8.5% gap to closed-loop SE).

### Model Scale Dynamics & RevisionSE
- **Scale Threshold:** 1B models show negligible gain (+0.6%), indicating a minimum base capacity (~30% initial accuracy) is required for internal verification to outperform noise.
- **12B Near-Oracle Performance:** On Gemma 3 12B, multi-turn RevisionSE reaches **52.8% accuracy**, approaching the oracle-supervised score of **53.6%** (98.5% of oracle capability).

---

## 4. Critical Analysis (Audit)

- **[HIGH]** **Persistent Generalization Gap under Closed-Loop Constraint:** In closed-loop setups without external ground truth or verifiable execution environments, self-evolution hits an accuracy plateau (leaving an 8–13% gap on Knights-and-Knaves compared to oracle training), proving internal model verification cannot replace external reward signals for out-of-distribution transfer.
- **[MEDIUM]** **High Compute Overhead & Small-Model Degradation:** Multi-turn feedback (RevisionSE) and thresholded verifier voting require substantial compute budgets ($n_1$ generator candidates $\times$ $n_2$ verifier passes). Furthermore, smaller models (1B) suffer from noisy critique, causing RevisionSE to degrade performance (dropping from 23.8% to 22.4%).
- **[LOW]** **Diminishing Returns on Open-Ended Domain Prompts:** On free-form datasets like OpenThoughts3, self-evolution gains taper rapidly (yielding only +1.6% on MATH500 and +2.9% on TabMWP) because internal verifiers struggle to distinguish plausible yet incorrect reasoning paths without verifiable test execution.

---

## 5. Related Papers

- [Direct Preference Optimization: Your Language Model is Secretly a Reward Model](https://arxiv.org/abs/2305.18290) - Formulates the foundational DPO loss used for offline preference optimization in self-evolution.
- [Absolute Zero: Self-Evolving LLM Agents via Environment Interaction](https://arxiv.org/abs/2502.03387) - Demonstrates online RL self-evolution using code-executor sandbox verification rather than pure text critique.
- [INTUITOR: Self-Evolution via Internal Confidence Rewards](https://arxiv.org/abs/2502.12110) - Explores online reinforcement learning using model self-certainty rewards without external labels.
