import hashlib
from pathlib import Path
import tempfile
import unittest

from cacherecycle import BinaryCache, IntegrityError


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
