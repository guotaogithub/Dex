#!/usr/bin/env python3
"""
Token Monitor — Query Codex logs for context usage, token consumption, and cache stats.
"""

import sqlite3
import re
import sys
import json as _json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional, Dict, Any

DB_PATH = Path.home() / ".codex" / "logs_2.sqlite"
LOCAL_TZ = timezone(timedelta(hours=8))


def get_db() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Log database not found: {DB_PATH}")
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def parse_kv(log_body: str) -> Dict[str, str]:
    result: Dict[str, str] = {}
    pattern = re.compile(r'(\S+?)=("(?:[^"\\]|\\.)*"|\S+)')
    for m in pattern.finditer(log_body):
        key = m.group(1)
        val = m.group(2)
        if val.startswith('"') and val.endswith('"'):
            val = val[1:-1]
        some_match = re.match(r'^Some\((.+)\)$', val)
        if some_match:
            val = some_match.group(1)
        result[key] = val
    return result


def get_today_start() -> int:
    now = datetime.now(LOCAL_TZ)
    return int(datetime(now.year, now.month, now.day, tzinfo=LOCAL_TZ).timestamp())


def get_context_usage(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    rows = conn.execute("""
        SELECT feedback_log_body, ts FROM logs
        WHERE target = 'codex_core::session::turn'
          AND feedback_log_body LIKE '%estimated_token_count=%'
        ORDER BY ts DESC, id DESC LIMIT 1
    """).fetchall()
    if not rows:
        return None
    log_body = rows[0]["feedback_log_body"]
    data = parse_kv(log_body)
    thread_match = re.search(r'thread\.id=([a-f0-9-]+)', log_body)
    model_match = re.search(r'model=(\S+)', log_body)
    estimated = data.get("estimated_token_count")
    limit = data.get("auto_compact_scope_limit")
    total_usage = data.get("total_usage_tokens")
    result: Dict[str, Any] = {
        "thread_id": thread_match.group(1) if thread_match else "unknown",
        "model": model_match.group(1) if model_match else "unknown",
        "estimated_tokens": int(estimated) if estimated and estimated.isdigit() else None,
        "context_limit": int(limit) if limit and limit.isdigit() else None,
        "total_usage_tokens": int(total_usage) if total_usage and total_usage.isdigit() else None,
        "full_limit_reached": data.get("full_context_window_limit_reached") == "true",
        "token_limit_reached": data.get("token_limit_reached") == "true",
    }
    if result["estimated_tokens"] and result["context_limit"]:
        result["usage_pct"] = round(result["estimated_tokens"] / result["context_limit"] * 100, 2)
    else:
        result["usage_pct"] = None
    return result


def get_today_tokens(conn: sqlite3.Connection) -> Dict[str, Any]:
    today_start = get_today_start()
    rows = conn.execute("""
        SELECT feedback_log_body, ts FROM logs
        WHERE target = 'codex_core::session::turn'
          AND feedback_log_body LIKE '%total_usage_tokens=%'
          AND ts >= ?
        ORDER BY ts DESC, id DESC
    """, (today_start,)).fetchall()
    if not rows:
        return {"total_tokens": 0, "threads": [], "by_model": {}}
    thread_max: Dict[str, Dict] = {}
    for row in rows:
        log_body = row["feedback_log_body"]
        m = re.search(r'thread\.id=([a-f0-9-]+)', log_body)
        if not m:
            continue
        tid = m.group(1)
        if tid in thread_max:
            continue
        data = parse_kv(log_body)
        model_m = re.search(r'model=(\S+)', log_body)
        try:
            tok = int(data.get("total_usage_tokens", "0"))
        except (ValueError, TypeError):
            tok = 0
        thread_max[tid] = {"model": model_m.group(1) if model_m else "unknown", "tokens": tok}
    total = sum(t["tokens"] for t in thread_max.values())
    by_model: Dict[str, int] = {}
    for t in thread_max.values():
        by_model[t["model"]] = by_model.get(t["model"], 0) + t["tokens"]
    return {
        "total_tokens": total,
        "thread_count": len(thread_max),
        "threads": sorted(thread_max.values(), key=lambda x: x["tokens"], reverse=True),
        "by_model": by_model,
    }


def get_cache_stats(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Sum cached/non-cached input tokens across today's turns from codex_core::goals."""
    today_start = get_today_start()
    rows = conn.execute("""
        SELECT feedback_log_body FROM logs
        WHERE target = 'codex_core::goals'
          AND feedback_log_body LIKE '%cached_input_tokens=%'
          AND ts >= ?
        ORDER BY ts DESC, id DESC
    """, (today_start,)).fetchall()

    total_cached = 0
    total_non_cached = 0
    total_output = 0
    seen_turns = set()

    for row in rows:
        log_body = row["feedback_log_body"]
        turn_match = re.search(r'turn\.id=([a-f0-9-]+)', log_body)
        if turn_match:
            tid = turn_match.group(1)
            if tid in seen_turns:
                continue  # Only count each turn once
            seen_turns.add(tid)

        data = parse_kv(log_body)
        try:
            total_cached += int(data.get("codex.turn.token_usage.cached_input_tokens", "0"))
        except (ValueError, TypeError):
            pass
        try:
            total_non_cached += int(data.get("codex.turn.token_usage.non_cached_input_tokens", "0"))
        except (ValueError, TypeError):
            pass
        try:
            total_output += int(data.get("codex.turn.token_usage.output_tokens", "0"))
        except (ValueError, TypeError):
            pass

    total_input = total_cached + total_non_cached
    hit_rate = round(total_cached / total_input * 100, 1) if total_input > 0 else 0

    return {
        "cached_input_tokens": total_cached,
        "non_cached_input_tokens": total_non_cached,
        "output_tokens": total_output,
        "total_input_tokens": total_input,
        "hit_rate_pct": hit_rate,
    }


def format_number(n: int) -> str:
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    elif n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)


def output_text(conn: sqlite3.Connection):
    today_str = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    print("=" * 56)
    print("  🔍 Codex Token Monitor")
    print(f"  📅 {today_str}")
    print("=" * 56)
    print()
    print("  📊 Context Usage (Latest Active Thread)")
    print("  " + "-" * 52)
    ctx = get_context_usage(conn)
    if ctx and ctx["estimated_tokens"]:
        pct = ctx["usage_pct"]
        print(f"  Model:         {ctx['model']}")
        print(f"  Context Fill:  {format_number(ctx['estimated_tokens'])} / {format_number(ctx['context_limit'])} tokens")
        print(f"  Usage:         {pct:.2f}%")
        if ctx["token_limit_reached"]:
            print("  ⚠️  Token limit reached!")
    else:
        print("  No active context data found.")
    print()
    print("  💰 Today's Token Consumption")
    print("  " + "-" * 52)
    today = get_today_tokens(conn)
    if today["total_tokens"] > 0:
        print(f"  Total Tokens:  {format_number(today['total_tokens'])}")
        print(f"  Active Threads:{today['thread_count']}")
        for model, tokens in sorted(today["by_model"].items(), key=lambda x: x[1], reverse=True):
            print(f"    {model}: {format_number(tokens)}")
    else:
        print("  No token usage recorded today yet.")
    print()
    print("  ⚡ Cache Stats (Today)")
    print("  " + "-" * 52)
    cache = get_cache_stats(conn)
    if cache["total_input_tokens"] > 0:
        print(f"  Cache Hit Rate: {cache['hit_rate_pct']}%")
        print(f"  Cached:         {format_number(cache['cached_input_tokens'])}")
        print(f"  Non-cached:     {format_number(cache['non_cached_input_tokens'])}")
        print(f"  Output:         {format_number(cache['output_tokens'])}")
    else:
        print("  No cache data yet.")
    print()
    print("=" * 56)


def output_json(conn: sqlite3.Connection):
    ctx = get_context_usage(conn)
    today = get_today_tokens(conn)
    cache = get_cache_stats(conn)
    result = {
        "context": {
            "model": ctx["model"] if ctx else None,
            "thread_id": ctx["thread_id"] if ctx else None,
            "estimated_tokens": ctx["estimated_tokens"] if ctx else None,
            "context_limit": ctx["context_limit"] if ctx else None,
            "usage_pct": ctx["usage_pct"] if ctx else None,
            "full_limit_reached": ctx["full_limit_reached"] if ctx else False,
        } if ctx else None,
        "today": {
            "total_tokens": today["total_tokens"],
            "thread_count": today["thread_count"],
            "by_model": today["by_model"],
        },
        "cache": {
            "cached_input_tokens": cache["cached_input_tokens"],
            "non_cached_input_tokens": cache["non_cached_input_tokens"],
            "output_tokens": cache["output_tokens"],
            "total_input_tokens": cache["total_input_tokens"],
            "hit_rate_pct": cache["hit_rate_pct"],
        },
        "ts": int(datetime.now(LOCAL_TZ).timestamp()),
    }
    print(_json.dumps(result, ensure_ascii=False))


def main():
    conn = get_db()
    if "--json" in sys.argv or "-j" in sys.argv:
        output_json(conn)
    else:
        output_text(conn)
    conn.close()


if __name__ == "__main__":
    main()
