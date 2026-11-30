#!/usr/bin/env python3
"""
analyze_trajectories.py — Session size distribution and context-window coverage.

Scans a directory of agent session files (JSONL, optionally zstd-compressed),
reports the size histogram, and computes how much of each trajectory fits into
common context windows.

Usage:
    python3 analyze_trajectories.py --dir ~/.local/state/agent/sessions/
    python3 analyze_trajectories.py --dir sessions/ --json
    python3 analyze_trajectories.py --dir sessions/ --bytes-per-token 3.4

Compressed files are sized by decompressing to a temporary stream — nothing is
written to the source directory.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

# (lower_bound_inclusive, upper_bound_exclusive, label); None means unbounded
BUCKETS = [
    (10 * 1024 * 1024, None, ">10MB"),
    (1 * 1024 * 1024, 10 * 1024 * 1024, "1-10MB"),
    (100 * 1024, 1 * 1024 * 1024, "100KB-1MB"),
    (0, 100 * 1024, "<100KB"),
]

WINDOWS = [
    (8_192, "8k"),
    (131_072, "128k"),
    (1_048_576, "1M"),
]

DEFAULT_BYTES_PER_TOKEN = 3.4


def raw_size(path: Path) -> int:
    """Size in bytes after decompression (or on disk if not compressed)."""
    name = path.name.lower()
    if name.endswith((".zst", ".zstd")):
        try:
            out = subprocess.run(
                ["zstd", "-dc", str(path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            return len(out.stdout)
        except (FileNotFoundError, subprocess.CalledProcessError):
            # zstd unavailable or corrupt: fall back to compressed size * 2.9
            return int(path.stat().st_size * 2.9)
    return path.stat().st_size


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, help="directory containing session files")
    ap.add_argument("--pattern", default=None, help="glob pattern (default: *jsonl*)")
    ap.add_argument("--recursive", "-r", action="store_true",
                    help="walk subdirectories (for one-directory-per-session layouts)")
    ap.add_argument("--bytes-per-token", type=float, default=DEFAULT_BYTES_PER_TOKEN)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    root = Path(args.dir).expanduser()
    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")

    if args.pattern:
        files = sorted(root.rglob(args.pattern) if args.recursive else root.glob(args.pattern))
    else:
        walker = root.rglob("*") if args.recursive else root.iterdir()
        files = sorted(
            p for p in walker
            if p.is_file() and ("jsonl" in p.name.lower() or p.suffix in (".zst", ".log"))
        )

    if not files:
        raise SystemExit(f"no session files matched in {root}")

    sizes: list[tuple[Path, int]] = []
    for p in files:
        try:
            sizes.append((p, raw_size(p)))
        except OSError as e:
            print(f"skip {p.name}: {e}", file=sys.stderr)

    sizes.sort(key=lambda t: t[1], reverse=True)
    bpt = args.bytes_per_token

    total = sum(s for _, s in sizes)
    compressed_total = sum(p.stat().st_size for p, _ in sizes)

    hist = []
    for lo, hi, label in BUCKETS:
        count = sum(1 for _, s in sizes if s >= lo and (hi is None or s < hi))
        hist.append({"bucket": label, "sessions": count, "share": count / len(sizes)})
    assert sum(h["sessions"] for h in hist) == len(sizes), "bucket coverage mismatch"

    largest_path, largest_bytes = sizes[0]
    largest_tokens = largest_bytes / bpt

    coverage = []
    for tokens, label in WINDOWS:
        # share of sessions that fit entirely
        fit = sum(1 for _, s in sizes if s / bpt <= tokens)
        coverage.append({
            "window": label,
            "window_tokens": tokens,
            "sessions_that_fit": fit,
            "share_that_fit": fit / len(sizes),
            "largest_trajectory_fits": largest_tokens <= tokens,
            "largest_coverage_pct": min(100.0, tokens / largest_tokens * 100) if largest_tokens else 0.0,
        })

    result = {
        "directory": str(root),
        "sessions": len(sizes),
        "compressed_bytes": compressed_total,
        "raw_bytes": total,
        "bytes_per_token_assumed": bpt,
        "largest": {
            "file": largest_path.name,
            "raw_bytes": largest_bytes,
            "tokens_estimate": round(largest_tokens),
        },
        "histogram": hist,
        "window_coverage": coverage,
        "top10": [
            {"file": p.name, "raw_bytes": s, "tokens_estimate": round(s / bpt)}
            for p, s in sizes[:10]
        ],
    }

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"directory : {root}")
    print(f"sessions  : {len(sizes)}")
    print(f"on disk   : {human(compressed_total)}")
    print(f"raw       : {human(total)}")
    print(f"largest   : {largest_path.name}  {human(largest_bytes)}  ≈ {largest_tokens/1e6:.1f}M tokens\n")

    print("size distribution:")
    for h in hist:
        bar = "█" * max(1, round(h["share"] * 40))
        print(f"  {h['bucket']:<12} {h['sessions']:>5}  {h['share']*100:>5.1f}%  {bar}")

    print("\ncontext window coverage:")
    for c in coverage:
        mark = "fits" if c["largest_trajectory_fits"] else f"{c['largest_coverage_pct']:.1f}% of largest"
        print(f"  {c['window']:<6} sessions that fit whole: {c['sessions_that_fit']:>4}/{len(sizes)} "
              f"({c['share_that_fit']*100:.1f}%)   largest trajectory: {mark}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
