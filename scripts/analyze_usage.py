#!/usr/bin/env python3
"""
analyze_usage.py — Reproduce request-level load statistics from a gateway log database.

The expected schema is a SQLite database with a request log table (default: `request_logs`)
and optionally a daily rollup (default: `usage_daily`). Column names are auto-detected
from a candidate list, so minor schema drift does not break the script.

Usage:
    python3 analyze_usage.py --db manager.db
    python3 analyze_usage.py --db manager.db --json
    python3 analyze_usage.py --db manager.db --table requests --since 2026-10-01

The database is opened read-only (mode=ro) — this script never writes.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

# Candidate column names, in priority order. First match wins.
COL_CANDIDATES = {
    "ts": ["ts", "timestamp", "created_at", "time", "created"],
    "model": ["model", "model_name", "model_id"],
    "prompt": ["prompt_tokens", "input_tokens", "prompt", "tokens_in"],
    "completion": ["completion_tokens", "output_tokens", "completion", "tokens_out"],
    "cached": ["cached_tokens", "cache_read_tokens", "cache_hit_tokens"],
    "latency": ["latency_ms", "total_ms", "duration_ms", "elapsed_ms"],
    "ttft": ["first_token_ms", "ttft_ms", "first_token_latency_ms"],
}


def table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    rows = conn.execute(f"PRAGMA table_info({quote_ident(table)})").fetchall()
    if not rows:
        raise SystemExit(f"table not found: {table}")
    return [r[1] for r in rows]


def quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def resolve(columns: list[str]) -> dict[str, str | None]:
    lower = {c.lower(): c for c in columns}
    out: dict[str, str | None] = {}
    for key, cands in COL_CANDIDATES.items():
        out[key] = next((lower[c] for c in cands if c in lower), None)
    return out


def pick_table(conn: sqlite3.Connection, preferred: str) -> str:
    names = {
        r[0].lower()
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if preferred.lower() in names:
        return preferred
    for fallback in ("request_logs", "requests", "usage", "logs"):
        if fallback in names:
            return fallback
    raise SystemExit(
        "no request log table found; available tables: " + ", ".join(sorted(names))
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", required=True, help="path to the SQLite database")
    ap.add_argument("--table", default="request_logs", help="request log table name")
    ap.add_argument("--since", help="ISO date lower bound, e.g. 2026-09-28")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of a table")
    args = ap.parse_args()

    db = Path(args.db).expanduser()
    if not db.is_file():
        raise SystemExit(f"database not found: {db}")

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    table = pick_table(conn, args.table)
    cols = table_columns(conn, table)
    m = resolve(cols)

    missing = [k for k in ("ts", "prompt") if not m[k]]
    if missing:
        raise SystemExit(f"required columns not found: {missing}; table columns: {cols}")

    where, params = "", []
    if args.since:
        where = f"WHERE date({quote_ident(m['ts'])}) >= ?"
        params.append(args.since)

    def col(key: str, alias: str = "0") -> str:
        c = m.get(key)
        return f"COALESCE(SUM({quote_ident(c)}), 0)" if c else alias

    totals_sql = f"""
        SELECT
            COUNT(*)                              AS requests,
            {col('prompt')}                       AS input_tokens,
            {col('completion')}                   AS output_tokens,
            {col('cached')}                       AS cached_tokens,
            MIN(date({quote_ident(m['ts'])}))     AS first_day,
            MAX(date({quote_ident(m['ts'])}))     AS last_day
        FROM {quote_ident(table)}
        {where}
    """
    totals = dict(conn.execute(totals_sql, params).fetchone())

    model_sql = f"""
        SELECT
            {quote_ident(m['model']) if m['model'] else "'(unknown)'"} AS model,
            COUNT(*)              AS requests,
            {col('prompt')}       AS input_tokens,
            {col('completion')}   AS output_tokens
        FROM {quote_ident(table)}
        {where}
        GROUP BY model
        ORDER BY input_tokens DESC
    """
    models = [dict(r) for r in conn.execute(model_sql, params).fetchall()]

    daily_sql = f"""
        SELECT
            date({quote_ident(m['ts'])}) AS day,
            COUNT(*)                     AS requests,
            {col('prompt')}              AS input_tokens,
            {col('completion')}          AS output_tokens
        FROM {quote_ident(table)}
        {where}
        GROUP BY day
        ORDER BY day
    """
    daily = [dict(r) for r in conn.execute(daily_sql, params).fetchall()]

    latency = []
    if m["ttft"]:
        lat_sql = f"""
            SELECT
                {quote_ident(m['model']) if m['model'] else "'(unknown)'"} AS model,
                COUNT(*)                                        AS requests,
                AVG({quote_ident(m['ttft'])})                   AS ttft_mean_ms,
                MIN({quote_ident(m['ttft'])})                   AS ttft_best_ms,
                {f"AVG({quote_ident(m['latency'])})" if m['latency'] else 'NULL'} AS total_mean_ms,
                AVG(1.0 * {quote_ident(m['completion'])} * 1000 / NULLIF({quote_ident(m['latency'])}, 0)) AS throughput_tok_s
            FROM {quote_ident(table)}
            {where + (' AND ' if where else 'WHERE ')} {quote_ident(m['ttft'])} IS NOT NULL
            GROUP BY model
            HAVING requests >= 20
            ORDER BY ttft_mean_ms
        """
        latency = [dict(r) for r in conn.execute(lat_sql, params).fetchall()]

    result = {
        "table": table,
        "columns_resolved": m,
        "totals": totals,
        "models": models,
        "daily": daily,
        "latency": latency,
    }

    if args.json:
        print(json.dumps(result, indent=2, default=str))
        return 0

    print(f"table: {table}")
    print(f"window: {totals['first_day']} → {totals['last_day']}\n")
    print(f"{'requests':>12} {totals['requests']:>12,}")
    print(f"{'input tokens':>12} {totals['input_tokens']:>12,}")
    print(f"{'output tokens':>12} {totals['output_tokens']:>12,}")
    print(f"{'cached tokens':>12} {totals['cached_tokens']:>12,}")
    if totals["input_tokens"] and totals["output_tokens"]:
        print(f"{'in/out ratio':>12} {totals['input_tokens'] / totals['output_tokens']:>12.1f}")

    print("\nmodels (by input tokens):")
    print(f"  {'model':<32} {'requests':>10} {'input':>16} {'output':>12}")
    for r in models[:15]:
        print(f"  {str(r['model'])[:32]:<32} {r['requests']:>10,} {r['input_tokens']:>16,} {r['output_tokens']:>12,}")

    if latency:
        print("\nlatency (models with >=20 timed requests):")
        print(f"  {'model':<32} {'n':>6} {'ttft_mean':>10} {'ttft_best':>10} {'tok/s':>8}")
        for r in latency:
            tps = f"{r['throughput_tok_s']:.1f}" if r["throughput_tok_s"] else "-"
            print(f"  {str(r['model'])[:32]:<32} {r['requests']:>6,} {r['ttft_mean_ms']:>10,.0f} {r['ttft_best_ms']:>10,.0f} {tps:>8}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
