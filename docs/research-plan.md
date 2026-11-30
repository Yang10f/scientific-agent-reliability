# LongHorizon-AgentBench

**A reproducible benchmark for failure modes in long-horizon LLM agents, and for the cost of context compression.**

Status: design + pilot data collection. Target release: 2027 Q1.

---

## Motivation

Existing agent benchmarks measure success rate on tasks whose trajectories are short — typically a few thousand to a few tens of thousands of tokens. The load profile in this repository ([summary.json](../data/summary.json)) shows that in real agent use **90.2% of sessions fit whole in a 128k window, but 9.8% do not, and the largest reaches 17.0 M tokens**. The tail is not an edge case; it is where the expensive failures live.

Two gaps follow:

1. **No benchmark covers the tail.** Tasks long enough to require whole-trajectory reasoning (10⁶–10⁷ tokens) are absent from current suites.
2. **Compression is unmeasured.** Systems compress silently and report success rates that cannot be attributed — if compression caused the failure, the number is uninterpretable.

This benchmark addresses both by making trajectory length and compression ratio **explicit experimental variables**, in the specific setting where the corpus was collected: scientific data workflows.

---

## Research questions

**RQ1 — Failure localization.**
Are failures in long-horizon agent tasks concentrated at a small number of decision points, or distributed across the trajectory? Can whole-trajectory analysis automatically identify the *first divergence step* — the earliest point after which the trajectory could no longer reach the goal?

**RQ2 — Compression threshold.**
At what compression ratio does success rate degrade significantly? Does the threshold differ by task class (code editing, multi-file refactoring, retrieval, multi-step reasoning)? Is degradation gradual or cliff-like?

**RQ3 — Cross-model transfer.**
Can a compression threshold measured on one model predict another model's threshold? If thresholds transfer, compression policy can be model-agnostic; if not, every deployment needs its own calibration.

---

## Why a 1M window is a methodological requirement, not a convenience

The core task in RQ1 is: given a trajectory of N steps, identify the first step at which the trajectory diverged from a successful path.

This requires the model to simultaneously hold:
- the **intent** (stated at step *i*)
- the **decision** (taken at step *j*, j ≫ i)
- the **consequence** (observed at step *k*, k ≫ j)

In a real trajectory these three can be separated by hundreds of thousands of tokens. Under chunking, no chunk contains all three, and summary-of-summaries recovers *topics*, not *causal links*.

The 1M-token window is the smallest window that holds **96.4% of real trajectories whole** (vs. 90.2% at 128k and 1.9% at 8k). It still holds only 6.2% of the single largest trajectory, which is why the experiment includes a "does almost-whole suffice?" condition rather than assuming it does. For the portion that does not fit, the chunked-vs-whole control group measures what chunking costs.

**The chunked-vs-whole control group is not an afterthought — it is the experiment.**

---

## Design

### Task classes

Four classes, chosen to span different causal-chain structures:

| Class | Description | Why it stresses long context |
|---|---|---|
| **LS** | Literature synthesis: cross-paper claim attribution over 50+ papers | A claim's provenance sits far from where it is used |
| **TB** | Tabular processing: multi-file instrument data → analysis table | Silent row loss; join-key drift across files |
| **SC** | Script iteration: generate, run, debug an analysis script | Constraint drift across many edit-run cycles |
| **MP** | Multi-step planning: analysis plan with dependencies | Early assumptions that later steps depend on |

These four classes come from the workflows in which the corpus was actually collected (biological and pharmaceutical data processing), not from a generic agent-task taxonomy. See [`proposal.md`](proposal.md) §6.

### Corpus

- **1,000 trajectories total**, balanced across the four classes (250 each)
- Sourced from real agent sessions (850 already collected, 619.5 MB decompressed) plus targeted collection to fill gaps
- Length stratification: each class must cover short (<100k), medium (100k–1M), and long (>1M) buckets
- **200 trajectories human-adjudicated** as gold standard: first-divergence step, failure type, and a one-sentence causal explanation

### Conditions

| Condition | Input format | Purpose |
|---|---|---|
| **W** | Whole trajectory, single call | Upper bound; requires long window |
| **C-{r}** | Chunked at compression ratio r ∈ {0.1, 0.25, 0.5, 0.75, 0.9} | Measures compression cost |
| **S** | Sliding window with overlap | Common engineering workaround |

For trajectories exceeding the available window, condition **W** is run on the largest available window and the overflow is noted — this is itself a measurement (how much does "almost whole" cost?).

### Scale

| Phase | Runs | Tokens/run | Total input |
|---|---|---|---|
| Pilot (done) | 850 sessions logged | — | 13.2 B (observational) |
| Phase 2: attribution | 1,000 × 3 angles | ~730 k | 2.2 B |
| Phase 3: compression | 5 ratios × 4 classes × 200 = 4,000 | ~300 k | 1.2 B |
| Phase 4: transfer | 3 models × 500 | ~730 k | 1.1 B |
| **Total protocol** | | | **~4.5 B** |

With 30% retry/expansion headroom: **~5.8 B input tokens**.

Per-run input for attribution is ~730 k, not a fixed 200 k: whole-trajectory attribution feeds the trajectory itself, so input equals trajectory length. 850 existing trajectories total 620 M tokens; 1,000 gives ~730 M, i.e. ~730 k each on average.

---

## Metrics

**Primary**

- **First-divergence accuracy** — exact match and within-3-steps, against the 200-trajectory gold standard
- **Causal-chain completeness** — does the explanation name the decision, the prior intent, and the downstream consequence? (binary rubric, double-annotated)
- **Compression threshold** — the ratio at which success rate drops >10 percentage points, per class
- **Cross-model threshold correlation** — Spearman ρ between per-model thresholds

**Secondary**

- Failure-type distribution (constraint drift, tool misuse, error propagation, premature termination, hallucinated state)
- Cost per correctly-attributed trajectory
- Cache-hit sensitivity: warm vs. cold runs at identical settings

**Ablations**

- Whole vs. chunked at matched token budget
- Single-pass vs. two-pass (attribution then verification)
- With/without the gold-standard explanation in context (leakage check)

---

## Deliverables

1. **Open dataset** — 1,000 trajectories, 200 with adjudicated divergence labels. CC-BY-4.0, de-identified.
2. **Benchmark** — 500 held-out trajectories + evaluation scripts. Apache-2.0.
3. **Paper** — targeting ACL / EMNLP / NeurIPS Datasets & Benchmarks.
4. **Toolchain** — trajectory capture, normalization, and divergence annotation. Open source.

---

## Timeline

| Month | Milestone |
|---|---|
| 1–2 | Trajectory collection to 1,000; human gold standard (200) |
| 3–5 | Phase 2: whole-trajectory attribution + chunked control |
| 6–8 | Phase 3: compression experiments (4,000 runs) |
| 9–10 | Phase 4: cross-model validation; benchmark freeze |
| 11–12 | Paper writing; dataset and toolchain release |

---

## Resource requirements

The protocol requires ~5.8 B input tokens over 12 months.

For context: my current gateway load is ~210 M input tokens/day, measured over 63 days (13.25 B total). **5.8 B is roughly 27 days of that load** — it continues existing traffic at a scale I already run, rather than projecting a new one.

The binding constraint is not total volume but **per-request window size**: the attribution task needs a single call over 10⁶–10⁷ tokens, which is unavailable in most models regardless of budget.

---

## Open questions

- Does compression degradation have a sharp threshold or a smooth curve? (Pilot suggests sharp, n=3.)
- Do failure types cluster by task class, or by model?
- Is first-divergence step even well-defined for tasks with backtracking? (Annotation protocol currently disallows backtracking; this is a limitation.)
- How much of the chunking penalty is recoverable with a better summarization prompt?

---

## Contact

Yang Zengjun — `yang@stu.sdua.edu.cn`
School of Biological and Pharmaceutical Engineering, Shandong Aviation University
