# Data

## What is here

`summary.json` — aggregated load statistics from a self-hosted model gateway serving an agent system over 63 days (2026-09-28 → 2026-11-30).

Every number quoted in the top-level README is reproducible from this file.

## What is *not* here

- **Prompt and completion text.** Contains personal data and third-party content.
- **Raw session files.** 200.9 MB compressed (619.5 MB decompressed); also contains personal data.
- **Per-request rows.** Enable behavioral reconstruction of a single individual.
- **Provider keys, endpoints, account identifiers.**

## Schema

```
meta                     provenance, period, license
totals                   request/token sums, ratio, daily mean, peak day
monthly[]                requests and tokens by calendar month
models[]                 requests and tokens by provider-prefixed model id
latency_7d[]             TTFT mean/best, total mean, throughput (last 7 days)
trajectories             session corpus: counts, sizes, histogram, window fit
notes[]                  caveats that apply to the numbers above
```

## Field notes

| Field | Meaning |
|---|---|
| `input_tokens` | Sum of provider-reported prompt tokens, cache-hit portion included |
| `cache_hit_tokens` | Subset of `input_tokens` served from provider cache; a **lower bound** because not all providers report it |
| `input_output_ratio` | `input_tokens / output_tokens`; ~167 for agent workloads |
| `ttft_mean_ms` | Mean time to first token over requests where streaming latency was recorded |
| `throughput_tok_s` | Derived: `completion_tokens * 1000 / latency_ms`, averaged |
| `largest_tokens_estimate` | Raw bytes ÷ 3.4; ±15%, order-of-magnitude only |
| `coverage_pct` | Share of the largest trajectory that fits in a given window |

## Model naming

Models are reported with their upstream prefix (`global:`, `cn:`) because the same base model served through different providers has different latency and cache semantics. Aggregating them would hide that.

## Regenerating

```bash
python3 ../scripts/analyze_usage.py --db /path/to/manager.db --json > summary.json
python3 ../scripts/analyze_trajectories.py --dir /path/to/sessions --json
```

The gateway database schema is described in [`../docs/methodology.md`](../docs/methodology.md).

## License

CC BY 4.0. Attribution: Yang Zengjun, *Long-Context Agent Load Profile* (2026).
