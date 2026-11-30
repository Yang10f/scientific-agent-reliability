# Methodology

How the load profile was collected, what was measured, and what was deliberately excluded.

---

## 1. Collection

### Gateway

All traffic passes through a self-hosted OpenAI-compatible gateway. It:

- routes requests across multiple upstream providers
- normalizes usage fields (prompt_tokens, completion_tokens, cached_tokens)
- records per-request latency and time-to-first-token when the upstream reports it
- stores one row per request in SQLite

The gateway is the only egress path for model calls; no traffic bypasses it in the measured window.

### Agent system

The agent on top executes a loop of: model call → tool call → observation → model call. Sessions are persisted as compressed JSONL, one file per session, containing:

- task description
- full message history (user, assistant, tool)
- file snapshots before/after edits
- error stacks
- final outcome flag

### Window

2026-09-28 → 2026-11-30 (63 days). This is the full lifetime of the current gateway deployment; no sampling was applied.

---

## 2. Measures

### Request-level

| Field | Source | Notes |
|---|---|---|
| `prompt_tokens` | provider usage | Includes cache-hit portion when reported |
| `completion_tokens` | provider usage | |
| `cached_tokens` | provider usage | Not all providers report; treated as 0 when absent |
| `latency_ms` | gateway | Wall clock, request start to last byte |
| `first_token_ms` | gateway | Absent when streaming was not used |
| `model` | gateway | Provider-prefixed identifier |

### Session-level

| Field | Derivation |
|---|---|
| raw bytes | `zstd -d` size of the session file |
| token estimate | decompressed bytes ÷ 3.4 (see §4) |
| tool calls | count of assistant messages with tool payload |
| outcome | final message classification |

---

## 3. Aggregation

- **Totals** are direct sums over `request_logs`, deduplicated by request id.
- **Monthly** uses the request timestamp in Asia/Shanghai.
- **Model distribution** groups by the provider-prefixed model string; the same base model served by different upstreams is reported separately, because latency and cache semantics differ.
- **Latency** uses only requests with a non-null `first_token_ms`, over the last 7 days of the window.

---

## 4. Token estimation for trajectories

Session files store JSONL. Measured ratio on this corpus: **~3.4 bytes per token** (English-dominant with code). This is an estimate, not a count — no tokenizer was run over the full corpus because the largest file is 55 MB and tokenizing it is not informative beyond the order of magnitude.

Compressed sizes are **not** used for any distribution: 850 sessions occupy 200.9 MB on disk but 619.5 MB decompressed, and the two distributions differ substantially (compressed sizes cluster in 100 KB–1 MB; decompressed sizes spread across 100 KB–1 MB and beyond). All histogram figures in this repository are decompressed.

**Consequence:** trajectory token figures are ±15%. The conclusions in the README depend only on orders of magnitude (10⁶ vs 10⁷), not on precision.

---

## 5. What is excluded

Deliberately not published:

- **Prompt and completion text.** Contains personal data, third-party content, and credentials that appeared in file contents.
- **File paths and project names.** Identifying.
- **Timestamps at request granularity.** Enables behavioral reconstruction.
- **Model provider keys and endpoints.**

Published:

- Aggregate counts, sums, and distributions
- Size histograms
- Latency statistics

The published `summary.json` is sufficient to reproduce every number in the README.

---

## 6. Known biases

| Bias | Direction | Mitigation |
|---|---|---|
| Single user | Distribution may be idiosyncratic | Stated as a limitation; no claim of generality |
| Model-task confound | Fast models take light tasks, long-window models take heavy tasks | Latency comparison flagged as selection-biased; not used for model ranking |
| Cache reporting inconsistent | Under-counts cache hits | Cache figure treated as a lower bound |
| Session capture gaps | A crashed session may be missing | Counts are of *captured* sessions, not *attempted* ones |
| Token estimate | ±15% | Only order-of-magnitude claims made |

---

## 7. Reproduction

```bash
# Request-level statistics
python3 scripts/analyze_usage.py --db path/to/manager.db --json

# Session-level statistics
python3 scripts/analyze_trajectories.py --dir path/to/sessions/ --json
```

Both are read-only. `analyze_usage.py` opens the database with `mode=ro` and makes no writes.

---

## 8. Ethics

The corpus is the author's own usage. No third-party users are included. Session contents that reference other people (collaborators, correspondents, file authors) are excluded from publication; only aggregate statistics are released.

The 200-trajectory gold standard to be released with the benchmark will be manually reviewed for personal data before publication.
