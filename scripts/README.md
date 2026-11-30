# Scripts

Two read-only analysis scripts. Neither writes to its input.

## analyze_usage.py

Request-level statistics from a gateway log database (SQLite).

```bash
python3 analyze_usage.py --db manager.db
python3 analyze_usage.py --db manager.db --json
python3 analyze_usage.py --db manager.db --since 2026-10-01 --table request_logs
```

**Auto-detects column names** from a candidate list (`prompt_tokens` / `input_tokens` / `prompt`, etc.), so schema drift does not break it. Opens the database with `mode=ro`.

Output: totals, in/out ratio, per-model breakdown, daily series, latency table (models with ≥20 timed requests).

## analyze_trajectories.py

Session corpus size distribution and context-window coverage.

```bash
python3 analyze_trajectories.py --dir ~/.local/state/agent/sessions/
python3 analyze_trajectories.py --dir sessions/ --json
python3 analyze_trajectories.py --dir sessions/ --bytes-per-token 3.4
```

Handles `.jsonl`, `.jsonl.zstd`, `.zst`, `.log`. Compressed files are sized by decompressing to a stream (falls back to `compressed_size × 2.9` if `zstd` is unavailable).

Output: size histogram, largest trajectory, and how many sessions fit whole into 8k / 128k / 1M windows.

## Requirements

Python 3.9+. No third-party packages. `zstd` binary optional but recommended.

## Note on the bytes-per-token ratio

The default 3.4 is measured on this corpus (English-dominant with code). If your sessions are mostly CJK, use ~1.5. The conclusions in the README depend only on orders of magnitude, so a rough ratio is sufficient — but pass your own value if you are comparing numbers directly.
