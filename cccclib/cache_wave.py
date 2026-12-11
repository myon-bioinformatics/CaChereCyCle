"""Cache-hit/miss/retry wave & leak detector for CaChereCyCle (stdlib only).

Turns cache access event sequences into windowed miss/retry waves and flags
keys that suffer repeated misses (cache leaks / retry storms).
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List

CACHE_OUTCOMES = ("hit", "miss", "retry")


def cache_access_wave(
    events: Iterable[Dict[str, Any]],
    *,
    window: int = 8,
    leak_miss_threshold: int = 3,
) -> Dict[str, Any]:
    """Summarize cache access events as windowed miss/retry waves and leak keys."""
    if type(window) is not int or window < 1:
        raise ValueError("window must be a positive integer")
    if type(leak_miss_threshold) is not int or leak_miss_threshold < 2:
        raise ValueError("leak_miss_threshold must be an integer >= 2")

    items = list(events)
    if not items:
        raise ValueError("events must not be empty")

    miss_flags: List[int] = []
    retry_flags: List[int] = []
    miss_counts: Counter[str] = Counter()

    for idx, ev in enumerate(items):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be a dict")
        outcome = ev.get("outcome")
        key = ev.get("key")
        if outcome not in CACHE_OUTCOMES:
            raise ValueError(f"events[{idx}].outcome must be one of {CACHE_OUTCOMES}")
        if not isinstance(key, str) or not key:
            raise ValueError(f"events[{idx}].key must be a non-empty string")
        miss_flags.append(1 if outcome in ("miss", "retry") else 0)
        retry_flags.append(1 if outcome == "retry" else 0)
        if outcome in ("miss", "retry"):
            miss_counts[key] += 1

    miss_wave: List[float] = []
    retry_wave: List[float] = []
    for start in range(0, len(items), window):
        chunk_m = miss_flags[start:start + window]
        chunk_r = retry_flags[start:start + window]
        miss_wave.append(round(sum(chunk_m) / len(chunk_m), 9))
        retry_wave.append(round(sum(chunk_r) / len(chunk_r), 9))

    leak_keys = sorted(k for k, count in miss_counts.items() if count >= leak_miss_threshold)
    return {
        "total_events": len(items),
        "miss_wave": miss_wave,
        "retry_wave": retry_wave,
        "leak_keys": leak_keys,
        "triggered": bool(leak_keys or any(r > 0.0 for r in retry_wave)),
    }
