"""Unit tests for cccclib.cache_wave."""

from __future__ import annotations

import unittest

from cccclib.cache_wave import cache_access_wave


class CacheWaveTests(unittest.TestCase):
    def test_healthy_cache_vs_confirmed_misses_and_retry(self) -> None:
        healthy = [{"key": f"asset-{i % 4}", "outcome": "hit"} for i in range(16)]
        res_ok = cache_access_wave(healthy, window=4, consecutive_miss_threshold=3)
        self.assertFalse(res_ok["triggered"])
        self.assertEqual(res_ok["miss_wave"], [0.0, 0.0, 0.0, 0.0])
        self.assertEqual(res_ok["repeated_miss_keys"], [])

        observed = (
            [{"key": "a", "outcome": "hit"}] * 4
            + [{"key": "hot.wasm", "outcome": "miss"}] * 3
            + [{"key": "hot.wasm", "outcome": "retry"}]
        )
        res_bad = cache_access_wave(observed, window=4, consecutive_miss_threshold=3)
        self.assertTrue(res_bad["triggered"])
        self.assertEqual(res_bad["miss_wave"], [0.0, 0.75])
        self.assertEqual(res_bad["retry_wave"], [0.0, 0.25])
        self.assertEqual(res_bad["repeated_miss_keys"], ["hot.wasm"])

    def test_hits_break_runs_independently_of_other_keys(self) -> None:
        # Refill or eviction can produce ordinary misses separated by hits.
        events = [{"key": "a", "outcome": outcome}
                  for outcome in ("miss", "hit", "miss", "hit", "miss", "hit")]
        result = cache_access_wave(events)
        self.assertEqual(result["repeated_miss_keys"], [])
        self.assertFalse(result["triggered"])
        interleaved = [{"key": key, "outcome": outcome}
                       for key, outcome in (("a", "miss"), ("b", "hit"), ("a", "miss"),
                                            ("b", "hit"), ("a", "miss"))]
        self.assertEqual(cache_access_wave(interleaved)["repeated_miss_keys"], ["a"])

    def test_retry_is_not_a_confirmed_miss_and_breaks_a_run(self) -> None:
        events = [{"key": "asset", "outcome": outcome}
                  for outcome in ("miss", "retry", "miss", "retry", "miss")]
        result = cache_access_wave(events)
        self.assertEqual(result["miss_wave"], [0.6])
        self.assertEqual(result["retry_wave"], [0.4])
        self.assertEqual(result["repeated_miss_keys"], [])
        self.assertTrue(result["triggered"])

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            cache_access_wave([])
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "a", "outcome": "hit"}], window=0)
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "", "outcome": "hit"}])
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "a", "outcome": "unknown"}])
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "a"}])


if __name__ == "__main__":
    unittest.main()
