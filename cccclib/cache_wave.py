"""Cache-hit/miss/retry observations for CaChereCyCle (stdlib only).

Counts confirmed misses and retries separately in event-count windows.
Consecutive per-key misses are candidates for investigation, not a diagnosis.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List

CACHE_OUTCOMES = ("hit", "miss", "retry")


def cache_access_wave(
    events: Iterable[Dict[str, Any]],
    *,
    window: int = 8,
    consecutive_miss_threshold: int = 3,
) -> Dict[str, Any]:
    """Summarize windows and report keys with uninterrupted confirmed misses.

    A hit or retry on that key ends its run. Events on other keys do not.
    A retry does not tell us the outcome of a cache lookup."""
    if type(window) is not int or window < 1:
        raise ValueError("window must be a positive integer")
    if type(consecutive_miss_threshold) is not int or consecutive_miss_threshold < 2:
        raise ValueError("consecutive_miss_threshold must be an integer >= 2")

    items = list(events)
    if not items:
        raise ValueError("events must not be empty")

    miss_flags: List[int] = []
    retry_flags: List[int] = []
    miss_runs: Counter[str] = Counter()
    repeated_miss_keys: set[str] = set()

    for idx, ev in enumerate(items):
        if not isinstance(ev, dict):
            raise ValueError(f"events[{idx}] must be a dict")
        outcome = ev.get("outcome")
        key = ev.get("key")
        if outcome not in CACHE_OUTCOMES:
            raise ValueError(f"events[{idx}].outcome must be one of {CACHE_OUTCOMES}")
        if not isinstance(key, str) or not key:
            raise ValueError(f"events[{idx}].key must be a non-empty string")
        miss_flags.append(int(outcome == "miss"))
        retry_flags.append(1 if outcome == "retry" else 0)
        if outcome == "miss":
            miss_runs[key] += 1
            if miss_runs[key] >= consecutive_miss_threshold:
                repeated_miss_keys.add(key)
        else:
            miss_runs.pop(key, None)

    miss_wave: List[float] = []
    retry_wave: List[float] = []
    for start in range(0, len(items), window):
        chunk_m = miss_flags[start:start + window]
        chunk_r = retry_flags[start:start + window]
        miss_wave.append(round(sum(chunk_m) / len(chunk_m), 9))
        retry_wave.append(round(sum(chunk_r) / len(chunk_r), 9))

    return {
        "total_events": len(items),
        "miss_wave": miss_wave,
        "retry_wave": retry_wave,
        "repeated_miss_keys": sorted(repeated_miss_keys),
        "triggered": bool(repeated_miss_keys or any(retry_flags)),
    }
