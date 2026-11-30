# Research Proposal — Agent Reliability in Biomedical Data Workflows

**Characterizing failure modes of long-horizon LLM agents in biological and pharmaceutical data workflows**

Yang Zengjun · School of Biological and Pharmaceutical Engineering, Shandong Aviation University
`yang@stu.sdua.edu.cn` · November 2026

---

## 1. Summary

Scientific data workflows — literature triage, omics processing, statistical script generation, lab record normalization — are increasingly delegated to LLM agents. These workflows share a property that generic agent benchmarks do not capture: **the causal chain is long and the cost of a silent error is high**. A mis-joined table in step 12 surfaces as an implausible p-value in step 90; a dropped constraint from step 3 produces a plausible but wrong figure in step 200.

Over 63 days I logged 87,253 model requests (13.2 B input tokens) from a self-hosted gateway serving exactly these workflows, and captured 850 complete agent sessions. The largest single session is **17.0 million tokens** — 129.6× a 128k window, and only 6.2% of it fits in a 1M window.

This proposal turns that observational corpus into a measurement study: **where in a long scientific workflow do agents first go wrong, and what does context compression cost in attribution accuracy?**

---

## 2. Background: why this question comes from this department

I am an undergraduate in biological and pharmaceutical engineering, not computer science. The question did not come from reading about agents — it came from using them.

My daily work involves literature triage across hundreds of papers, processing instrument output into analysis-ready tables, generating and iterating R/Python scripts for statistical tests, and keeping lab records consistent across sessions. Agents handle a large share of this. They also fail in ways that are expensive to catch:

- A script that runs cleanly but silently drops rows with missing values, changing a conclusion.
- A literature summary that cites a paper correctly but attributes the finding to the wrong experiment.
- A pipeline that reproduces yesterday's output exactly — because a stale intermediate file was reused instead of regenerated.

None of these failures announce themselves. They surface days later, when a figure does not match a replication attempt. **Debugging them requires reconstructing a causal chain that can span hundreds of steps and millions of tokens** — which is precisely what current context windows cannot hold and current benchmarks do not test.

That gap is the research question.

---

## 3. Research questions

**RQ1 — Where do failures start?**
In long scientific workflows, are failures concentrated at a small number of decision points, or distributed across the trajectory? Can whole-trajectory analysis identify the *first divergence step* — the earliest point after which the workflow could no longer produce a correct result?

**RQ2 — What does compression cost?**
At what compression ratio does task success degrade significantly? Is the degradation gradual or cliff-like? Does the threshold differ by workflow type (literature synthesis, tabular processing, script iteration, multi-step planning)?

**RQ3 — Does the threshold transfer?**
Can a compression threshold calibrated on one model predict another model's threshold? If not, every deployment needs its own calibration — a practical constraint worth knowing before compressing a scientific pipeline.

---

## 4. Why a long window is a methodological requirement

RQ1 requires the model to hold, simultaneously:

- the **intent** — a constraint stated at step *i* ("exclude samples with fewer than 3 replicates")
- the **decision** — taken at step *j*, hundreds of steps later
- the **consequence** — observed at step *k*, after the analysis has run

In a real trajectory these can be separated by hundreds of thousands of tokens. Under chunking, no chunk contains all three, and summary-of-summaries recovers *topics*, not *causal links*. "Which step first diverged" stops being answerable and becomes a guess.

This is the specific reason the work needs a 1M-token window rather than a bigger budget on a 128k model. **It is a capability constraint, not a convenience.**

The chunked-vs-whole comparison is therefore not a control condition bolted on — it is the experiment that quantifies the cost of the constraint.

---

## 5. Data

### Already collected (63 days, 2026-09-28 → 2026-11-30)

| Item | Value |
|---|---|
| Model requests | 87,253 |
| Input tokens | 13.25 B |
| Output tokens | 79.4 M |
| Input/output ratio | 167 : 1 |
| Agent sessions captured | 850 |
| Session corpus (decompressed) | 619.5 MB |
| Largest single session | 55.0 MB ≈ 17.0 M tokens |
| Sessions fitting whole in 128k | 767 / 850 (90.2%) |
| Sessions fitting whole in 1M | 819 / 850 (96.4%) |

Each session records the task description, the full tool-call sequence, file snapshots before and after edits, error stacks, and the outcome flag. Aggregate statistics are published in [`../data/summary.json`](../data/summary.json); raw contents stay private (they contain third-party data).

### To be collected

- 150 additional scientific-workflow trajectories to reach 1,000, balanced across four classes
- Human adjudication of 200 trajectories: first-divergence step, failure type, one-sentence causal explanation

---

## 6. Method

### Workflow classes

| Class | Example | Causal-chain stress |
|---|---|---|
| **LS** — Literature synthesis | Cross-paper claim attribution over 50+ papers | A claim's provenance sits far from where it is used |
| **TB** — Tabular processing | Multi-file instrument data → analysis table | Silent row loss; join-key drift |
| **SC** — Script iteration | Generate, run, debug an analysis script | Constraint drift across edit-run cycles |
| **MP** — Multi-step planning | Design an analysis plan with dependencies | Early assumptions later steps rely on |

### Conditions

| Condition | Input | Purpose |
|---|---|---|
| **W** | Whole trajectory, single call | Upper bound |
| **C-r** | Chunked at ratio r ∈ {0.1, 0.25, 0.5, 0.75, 0.9} | Compression cost curve |
| **S** | Sliding window with overlap | Common engineering workaround |

### Scale

| Phase | Runs | Tokens/run | Input total |
|---|---|---|---|
| Attribution (W) | 1,000 × 3 angles | ~730 k | 2.2 B |
| Compression (C-r) | 5 × 4 × 200 = 4,000 | ~300 k | 1.2 B |
| Transfer | 3 models × 500 | ~730 k | 1.1 B |
| **Protocol total** | | | **~4.5 B** |

With 30% headroom for retries and corpus expansion: **~5.8 B input tokens**.

**Why per-run input is ~730 k, not a fixed 200 k.** Whole-trajectory attribution feeds the trajectory itself, so the per-run input equals the trajectory length. The existing 850 trajectories total 620 M tokens; expanding to 1,000 gives ~730 M, i.e. **~730 k per trajectory on average** — a mean that already absorbs the single 17.0 M-token outlier.

---

## 7. Evaluation

**Primary**

- First-divergence accuracy — exact and within-3-steps, against the 200-trajectory gold standard
- Causal-chain completeness — does the explanation name the decision, the prior intent, and the downstream consequence?
- Compression threshold — ratio at which success drops >10 pp, per workflow class
- Cross-model transfer — Spearman ρ between per-model thresholds

**Secondary**

- Failure-type distribution: silent data loss, provenance error, constraint drift, stale-state reuse, premature termination
- Cost per correctly attributed trajectory
- Cache warm vs. cold at identical settings

---

## 8. Deliverables

1. **Dataset** — 1,000 scientific-workflow trajectories, 200 with adjudicated divergence labels. CC-BY-4.0, de-identified.
2. **Benchmark** — 500 held-out trajectories plus evaluation scripts. Apache-2.0.
3. **Paper** — targeting ACL / EMNLP / NeurIPS Datasets & Benchmarks, or a bioinformatics venue if the framing lands better there.
4. **Toolchain** — trajectory capture, normalization, and divergence annotation. Open source.

---

## 9. Timeline

| Month | Milestone |
|---|---|
| 1–2 | Corpus to 1,000; gold standard (200) |
| 3–5 | Attribution + chunked control |
| 6–8 | Compression experiments |
| 9–10 | Cross-model validation; benchmark freeze |
| 11–12 | Paper; dataset and toolchain release |

---

## 10. Fit with Kimi for Science

The program asks for research in the natural sciences, engineering, and related interdisciplinary fields. This work sits at that intersection:

- **The domain is a natural-science workflow** — biological and pharmaceutical data processing, where agents are already deployed and where silent failures are costly.
- **The method is engineering** — measurement, controlled ablation, reproducible artifacts.
- **The output is infrastructure** — an open benchmark that any lab running agents on scientific data can use to decide how much context compression it can afford.

The resource requirement is not open-ended: ~5.8 B input tokens over twelve months is **~27 days of my current gateway load** (2.1 B/day, measured over 63 days), and the binding constraint is per-request window size, not total volume.

---

## 11. What this work cannot claim

Stated because a proposal that claims too much is not credible:

- **No failure-rate data yet.** Gateway logs record requests, not outcomes. Failure-mode analysis requires trajectory annotation — that is the work, not a result.
- **Single-user corpus.** 850 sessions reflect one person's usage. The size distribution is real; its generality is not established.
- **Undergraduate, no prior publications.** The engineering and data are real; the publication record is not there yet. This proposal is the first step, not a summary of past work.

---

## Contact

Yang Zengjun
School of Biological and Pharmaceutical Engineering, Shandong Aviation University
`yang@stu.sdua.edu.cn` · https://github.com/Yang10f
