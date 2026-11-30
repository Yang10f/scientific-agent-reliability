# Long-Context Agent Load Profile in Biomedical Data Workflows

**What 13.2 billion tokens of real agent traffic taught me about context length, chunking, and failure attribution in biomedical research pipelines.**

[![Data](https://img.shields.io/badge/requests-87%2C253-blue)]()
[![Tokens](https://img.shields.io/badge/input_tokens-13.2B-blue)]()
[![Period](https://img.shields.io/badge/period-63_days-blue)]()
[![License](https://img.shields.io/badge/license-CC--BY--4.0-green)]()

---

## TL;DR

I logged every model request from a self-hosted agent system for 63 days. Three findings matter:

1. **The context-length tail is far more extreme than benchmark suites assume.** 90.2% of agent sessions fit whole inside a 128k window. The remaining 9.8% do not — and the largest single trajectory is **17.0 million tokens, 129.6× a 128k window and 16.2× a 1M window**. A benchmark that stops at "long context = 100k" measures the 90% and skips the decile where failures are most expensive to debug.

2. **Chunking does not degrade attribution — it destroys it.** Agent trajectories are causal chains: the motive for step 300 sits at step 120, its consequence appears at step 800. No 128k chunk contains both ends. "Locate the first divergence" becomes guessing under chunking, not a precision loss.

3. **Input/output ratio is ~167:1.** Agent workloads are not conversations. Cost is almost entirely input-side, which makes *context compression* — not output optimization — the dominant engineering variable.

This repository contains the measured load profile, the analysis scripts, and the research plan that follows from it.

> **Research direction.** This is an empirical study of **agent reliability in scientific workflows** — biological and pharmaceutical data processing, where agents are already in daily use and where a silent error in step 12 surfaces as an implausible result in step 90. The load profile below is the measurement baseline; the benchmark it motivates is [LongHorizon-AgentBench](docs/research-plan.md), and the full proposal is in [`docs/proposal.md`](docs/proposal.md).

---

## Why this exists

I run a self-hosted OpenAI-compatible gateway that routes agent traffic across multiple model providers, logging per-request tokens, latency, cache behavior, and time-to-first-token. The agent system on top of it executes tools, edits files, and iterates until a task completes or fails.

After two months the logs contained enough data to answer a question that is usually answered by assumption rather than measurement:

**How long is "long context" actually?**

The answer was an order of magnitude off from my intuition — and, I suspect, from most benchmark designs.

---

## The data

| Metric | Value |
|---|---|
| Period | 63 days (2026-09-28 → 2026-11-30) |
| Requests | **87,253** |
| Input tokens | **13,249,905,238** (13.2 B) |
| Output tokens | **79,361,084** (79.4 M) |
| Input/output ratio | **167 : 1** |
| Cache-hit tokens | 3,325,021,843 (25.1%) |
| Daily mean input | ~210 M tokens |
| Peak day | 211.6 M tokens (2026-11-20) |

### Session corpus

850 complete agent sessions, captured as compressed JSONL (**200.9 MB on disk → 619.5 MB decompressed**). Each session contains the task description, the full tool-call sequence, file snapshots, error stacks, and the final outcome. All sizes below are **decompressed**.

| Trajectory size (decompressed) | Sessions | Share | ≈ tokens @ 3.4 B/tok |
|---|---|---|---|
| > 10 MB | 14 | 1.6% | > 3.0 M |
| 1 – 10 MB | 57 | 6.7% | 0.30 – 3.0 M |
| 100 KB – 1 MB | 715 | **84.1%** | 29 k – 0.30 M |
| < 100 KB | 64 | 7.5% | < 29 k |

![Session size distribution](assets/size-distribution.svg)

**Largest single trajectory: 55.0 MB decompressed ≈ 17.0 M tokens.** The next two are 32.7 MB (10.1 M tokens) and 26.2 MB (8.1 M tokens).

For scale:

| Window | Sessions that fit whole | Largest trajectory coverage |
|---|---|---|
| 8k (2023 baseline) | 16 / 850 (1.9%) | 0.05% |
| 128k (2024 standard) | 767 / 850 (90.2%) | 0.77% |
| 1M (2025 frontier) | 819 / 850 (96.4%) | **6.2%** |

![Context window coverage](assets/window-coverage.svg)

Even the largest publicly available window holds only 6.2% of a single real trajectory — and 3.6% of sessions exceed 1M tokens entirely.

---

## Observations

### 1. The tail is the problem, not the average

Mean input per request is ~152k tokens. The largest trajectory is 17.0 M. That is a **112× spread**.

Practical consequence: capacity planning must target P99, not the mean. A budget built on averages gets destroyed by the tail.

### 2. Chunking loses information, not just accuracy

The standard workaround for over-long input is chunk-and-summarize. On retrieval tasks it works. On trajectory analysis it has a structural defect:

```
Chunk 1  (steps 1-300):    "user requires X"
Chunk 5  (steps 700-1000): "step 800 fails with Y"
```

No chunk sees both. "Which step first diverged" cannot be answered by any single chunk, and summary-of-summaries does not recover the causal link — it recovers the *topics*.

I treat this as an open hypothesis rather than a settled result: **chunking may fail catastrophically rather than gracefully on long-horizon attribution.** Testing it is the core of the research plan below.

### 3. Model speed varies 4× — and the fast model is not the right model

Measured over 7 days, same gateway, same network path:

| Model | Requests | TTFT mean | TTFT best | Throughput |
|---|---|---|---|---|
| deepseek-v4.1-flash (global) | 1,719 | 2,593 ms | 675 ms | **116.8 tok/s** |
| deepseek-v4.1-flash (domestic) | 201 | 4,017 ms | 1,021 ms | 98.9 tok/s |
| deepseek-v4.1-flash (cn) | 409 | 3,689 ms | 1,493 ms | 82.7 tok/s |
| GLM-5.3-Flash | 111 | 4,021 ms | 1,384 ms | 44.0 tok/s |
| kimi-k3.1-pro | 144 | 5,366 ms | 2,425 ms | **28.9 tok/s** |

Two things stand out:

- **TTFT best-vs-mean differs by ~4×.** Latency is dominated by queueing and load, not model architecture. Reporting a mean TTFT misrepresents model speed; the distribution is what matters.
- **The 4×-faster model cannot do the job that matters.** 95% of my traffic routes to the fast model because most tasks are short. The 5% that need whole-trajectory analysis require the long window. This is not "pick a better model" — it is **task tiering**, and it is why a single-window benchmark cannot characterize an agent system.

### 4. Cost is input-side, and the tail sets the budget

At public pricing, 13.2 B input tokens is a four-figure dollar amount; a 25% cache hit rate cuts it by roughly an order of magnitude on the cached portion. But the average is misleading: mean 152k tokens/request vs. max 16.5M means the P99 task costs ~110× the average.

---

## Implications for benchmark design

Three constraints fall out of this data:

1. **Task length must cover the tail, not just the mode.** Mainstream agent benchmarks cluster in the few-thousand-to-few-tens-of-thousands token range — exactly the band where 90% of real sessions already fit. The tail is unmeasured, and the tail is where failure concentrates.

2. **Evaluation must locate failure onset, not just verdict.** "An 800-step task failed" carries no information. "Divergence began at step 437 because a constraint from step 120 was dropped" is the useful signal — and it requires whole-trajectory visibility.

3. **Compression must be a variable, not a premise.** Most systems silently compress context and then report a success rate. If compression *is* the cause of failure, that success rate is uninterpretable. Compression ratio belongs in the experiment design.

These three constraints define [LongHorizon-AgentBench](docs/research-plan.md), the benchmark I am building on top of this load profile.

---

## Repository layout

```
.
├── README.md                  # this file
├── docs/
│   ├── proposal.md            # research proposal (scientific-workflow framing)
│   ├── methodology.md         # how the data was collected and analyzed
│   └── research-plan.md       # LongHorizon-AgentBench design
├── data/
│   ├── README.md              # data dictionary and availability
│   └── summary.json           # aggregated load statistics (no raw prompts)
├── scripts/
│   ├── analyze_usage.py       # reproduce the load statistics
│   └── analyze_trajectories.py# trajectory size distribution
└── LICENSE
```

## Reproducing

```bash
# Load statistics from a gateway log database (SQLite)
python3 scripts/analyze_usage.py --db path/to/manager.db

# Trajectory size distribution from a session directory
python3 scripts/analyze_trajectories.py --dir path/to/sessions/
```

Both scripts are read-only and take a `--json` flag for machine-readable output.

## Data availability

Aggregate statistics are published in [`data/summary.json`](data/summary.json). Raw prompts and session contents are **not** published — they contain personal and third-party data. A de-identified subset of 200 annotated trajectories will be released with the benchmark under CC-BY-4.0.

## Limitations

Stated plainly, because they bound what this work can claim:

- **No failure-rate data.** Gateway logs record requests, not task outcomes. Failure-mode analysis requires trajectory-level annotation — that is the next phase, not a result.
- **Single-user corpus.** 850 trajectories reflect one person's usage patterns. The size distribution is real; its generality is not established.
- **Model comparison is confounded.** Different models serve different task mixes (fast models take light tasks, long-window models take heavy ones). Latency comparisons carry selection bias.
- **Cost figures are approximate.** Cache discount tiers are not modeled exactly.

The "extreme tail" and "chunking has a structural problem" observations survive these limitations. The precise numbers do not generalize without replication.

## Roadmap

- [x] Load profile over 63 days / 87k requests
- [x] Trajectory size distribution (850 sessions)
- [ ] Expand to 1,000 trajectories, balanced across 4 task classes
- [ ] Human-adjudicated gold standard (200 trajectories): first-divergence step + failure type
- [ ] Compression experiment: 5 ratios × 4 task types × 200 trajectories
- [ ] Chunked-vs-whole control group
- [ ] Cross-model threshold transfer study

## Citation

```bibtex
@misc{yang2026longcontext,
  title  = {Long-Context Agent Load Profile: 63 Days of Real Agent Traffic},
  author = {Yang, Zengjun},
  year   = {2026},
  note   = {Empirical load characterization, 87,253 requests / 13.2B input tokens},
  url    = {https://github.com/Yang10f/scientific-agent-reliability}
}
```

## Contact

Yang Zengjun — School of Biological and Pharmaceutical Engineering, Shandong Aviation University
`yang@stu.sdua.edu.cn`

> Background note: I came to this problem from scientific computing workflows — literature triage, omics data processing, statistical script generation, lab record normalization — where agents are already in daily use and fail in ways that are expensive to debug. The load profile above is a by-product of running those workflows, not a synthetic experiment.

## License

Data and text: [CC BY 4.0](LICENSE). Scripts: MIT.
