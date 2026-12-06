import hashlib
from pathlib import Path
import tempfile
import unittest

from cacherecycle import BinaryCache, IntegrityError, measure_binary_cache


def key(name):
    return hashlib.sha256(name.encode()).hexdigest()


class BinaryCacheTests(unittest.TestCase):
    def test_roundtrip_and_unchanged_write(self):
        with tempfile.TemporaryDirectory() as root:
            cache = BinaryCache(root, max_bytes=4096)
            k = key('source')
            self.assertNotIn(k, cache)
            with self.assertRaises(KeyError):
                cache[k]
            payload = b'ATOM  ' * 400
            cache[k] = payload
            path = Path(root) / (k + '.ccz')
            self.assertLess(path.stat().st_size, len(payload))
            stamp = path.stat().st_mtime_ns
            cache[k] = payload
            self.assertEqual(stamp, path.stat().st_mtime_ns)
            self.assertEqual(BinaryCache(root)[k], payload)
            cache[k] = b''
            self.assertEqual(cache[k], b'')
            del cache[k]
            self.assertNotIn(k, cache)

    def test_reject_corrupt_swapped_and_excess(self):
        with tempfile.TemporaryDirectory() as root:
            cache = BinaryCache(root, max_bytes=64)
            a, b = key('a'), key('b')
            cache[a] = b'abc'
            path = Path(root) / (a + '.ccz')
            raw = path.read_bytes()
            (Path(root) / (b + '.ccz')).write_bytes(raw)
            with self.assertRaises(IntegrityError):
                cache[b]
            for damaged in (raw[:-1], raw + b'junk', b'CCZ1'):
                path.write_bytes(damaged)
                with self.assertRaises(IntegrityError):
                    cache[a]
            with self.assertRaises(ValueError):
                cache[a] = b'x' * 65
            with self.assertRaises(ValueError):
                cache['../evil'] = b'x'
            path.write_bytes(raw)
            with self.assertRaises(IntegrityError):
                BinaryCache(root, max_bytes=2)[a]

    def test_checkpoint_restoration_requires_independent_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            cache = BinaryCache(root, max_bytes=64)
            k = key("checkpoint")
            data = b"expected output"
            digest = hashlib.sha256(data).hexdigest()
            def restore():
                return cache.restore_verified(k, sha256=digest, size=len(data))

            with self.assertRaises(KeyError):
                restore()
            cache[k] = data
            self.assertEqual(restore(), data)
            path = Path(root) / (k + ".ccz")
            original = path.read_bytes()
            # A valid self-consistent frame for the same key is not sufficient.
            cache[k] = b"altered! output"
            replacement = path.read_bytes()
            with self.assertRaisesRegex(IntegrityError, "checkpoint sha256"):
                restore()
            self.assertEqual(path.read_bytes(), replacement)
            cache[k] = b"x"
            with self.assertRaisesRegex(IntegrityError, "checkpoint size"):
                restore()
            path.write_bytes(original[:-1])
            with self.assertRaises(IntegrityError):
                restore()
            self.assertEqual(path.read_bytes(), original[:-1])
            path.write_bytes(original)
            self.assertEqual(restore(), data)
            del cache[k]
            with self.assertRaises(KeyError):
                restore()
            for options in ({"sha256": None, "size": len(data)},
                            {"sha256": digest, "size": None},
                            {"sha256": "bad", "size": 1},
                            {"sha256": digest, "size": -1}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    cache.restore_verified(k, **options)
            cache[k] = b""
            self.assertEqual(cache.restore_verified(
                k, sha256=hashlib.sha256(b"").hexdigest(), size=0), b"")

    def test_measure_candidate_complete_storage_and_deduplication(self):
        a, b = b"repeat" * 128, b"\x00\x01"
        receipt = b'{"roles":["first","again","last"]}\n'
        parts = {"first": a, "again": a, "last": b}
        measured = measure_binary_cache(parts, receipt=receipt)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = BinaryCache(root)
            for data in (a, b):
                digest = hashlib.sha256(data).hexdigest()
                cache[digest] = data
            (root / "receipt").write_bytes(receipt)
            self.assertEqual(measured["total_bytes"],
                             sum(path.stat().st_size for path in root.iterdir()))
            self.assertEqual(measured["ccz_bytes"],
                             sum(path.stat().st_size for path in root.glob("*.ccz")))
            self.assertEqual(measured["parts"]["first"]["ccz_bytes"],
                             (root / (hashlib.sha256(a).hexdigest() + ".ccz")).stat().st_size)
        self.assertEqual(measured["unique_files"], 2)
        self.assertEqual(measured["parts"]["first"], measured["parts"]["again"])
        self.assertEqual(measured["logical_bytes"], 2 * len(a) + len(b) + len(receipt))
        self.assertEqual(measured["receipt_bytes"], len(receipt))
        self.assertEqual(measured["parts"]["last"]["sha256"], hashlib.sha256(b).hexdigest())

    def test_measure_candidate_limits_and_receipt_boundary(self):
        from vendor.cli_args import load_vendored
        probe = load_vendored("cccc_test_candidate_xprobe",
                              Path(__file__).resolve().parents[1] / "vendor/xprobe.py")
        parts = {"a": b"x", "b": b"x"}
        exact = measure_binary_cache(parts, receipt=b"r", max_bytes=3)
        self.assertEqual(exact["logical_bytes"], 3)
        self.assertEqual(exact["unique_files"], 1)
        # A caller comparing the same persisted payload with different
        # receipt lengths must see a tie and exact one-byte differences.
        zero = measure_binary_cache(parts)
        one = measure_binary_cache(parts, receipt=b"r")
        two = measure_binary_cache(parts, receipt=b"rr")
        self.assertEqual(one["total_bytes"], exact["total_bytes"])
        self.assertEqual(one["total_bytes"] - zero["total_bytes"], 1)
        self.assertEqual(two["total_bytes"] - one["total_bytes"], 1)
        malformed = [
            ("empty", {}, b"", 1),
            ("bad-role", {"": b"x"}, b"", 1),
            ("nonbytes", {"a": bytearray(b"x")}, b"", 1),
            ("nonbytes-receipt", {"a": b""}, "x", 1),
            ("bad-limit", {"a": b""}, b"", True),
            ("overflow", {"a": b"x"}, b"x", 1),
            ("duplicates-overflow", parts, b"", 1),
            ("too-many", {str(i): b"" for i in range(4097)}, b"", 1),
            ("receipt-only-overflow", {"a": b""}, b"xx", 1),
        ]
        cases = [dict(name=name, value=(p, r, limit), raises=ValueError)
                 for name, p, r, limit in malformed]
        cases.append(dict(name="exact-limit", value=(parts, b"r", 3),
                          expected=exact["total_bytes"]))
        report = probe.run_cases(
            lambda case: measure_binary_cache(case[0], receipt=case[1],
                                              max_bytes=case[2])["total_bytes"], cases)
        self.assertTrue(report["passed"], report)
