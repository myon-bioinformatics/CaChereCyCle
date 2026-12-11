"""Unit tests for cccclib.cache_wave."""

from __future__ import annotations

import unittest

from cccclib.cache_wave import cache_access_wave


class CacheWaveTests(unittest.TestCase):
    def test_healthy_cache_vs_miss_leak_and_retry_storm(self) -> None:
        healthy = [{"key": f"asset-{i % 4}", "outcome": "hit"} for i in range(16)]
        res_ok = cache_access_wave(healthy, window=4, leak_miss_threshold=3)
        self.assertFalse(res_ok["triggered"])
        self.assertEqual(res_ok["miss_wave"], [0.0, 0.0, 0.0, 0.0])
        self.assertEqual(res_ok["leak_keys"], [])

        leaky = (
            [{"key": "a", "outcome": "hit"}] * 4
            + [{"key": "hot.wasm", "outcome": "miss"}] * 3
            + [{"key": "hot.wasm", "outcome": "retry"}]
        )
        res_bad = cache_access_wave(leaky, window=4, leak_miss_threshold=3)
        self.assertTrue(res_bad["triggered"])
        self.assertEqual(res_bad["miss_wave"], [0.0, 1.0])
        self.assertEqual(res_bad["retry_wave"], [0.0, 0.25])
        self.assertEqual(res_bad["leak_keys"], ["hot.wasm"])

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            cache_access_wave([])
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "a", "outcome": "hit"}], window=0)
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "", "outcome": "hit"}])
        with self.assertRaises(ValueError):
            cache_access_wave([{"key": "a", "outcome": "unknown"}])


if __name__ == "__main__":
    unittest.main()
