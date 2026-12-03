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
