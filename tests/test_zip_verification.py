"""Offline ZIP identity and bounded member inventory regressions."""
import hashlib
import stat
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from cacherecycle import IntegrityError, verify_zip_archive


class ZipVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "artifact.zip"

    def write(self, entries):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.path, "w", compression=zipfile.ZIP_STORED) as archive:
                for name, data in entries:
                    archive.writestr(name, data)

    def verify(self, **kwargs):
        raw = self.path.read_bytes()
        expected = {"sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw)}
        return verify_zip_archive(self.path, **(expected | kwargs))

    def test_inventory(self):
        self.write([("dir/", b""), ("dir/b", b"abc"), ("a", b"")])
        result = self.verify()
        self.assertEqual(result["member_count"], 2)
        self.assertEqual(result["uncompressed_bytes"], 3)
        self.assertEqual(result["members"], [
            {"name": "a", "bytes": 0, "sha256": hashlib.sha256(b"").hexdigest()},
            {"name": "dir/b", "bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()},
        ])

    def test_independent_identity_and_limits(self):
        self.write([("a", b"abc"), ("b", b"xyz")])
        for options in ({"sha256": "0"*64}, {"size": 1}, {"max_archive_bytes": 1},
                        {"max_members": 1}, {"max_member_bytes": 2},
                        {"max_total_bytes": 5}):
            with self.subTest(options=options), self.assertRaises(IntegrityError):
                self.verify(**options)
        with self.assertRaises(ValueError):
            self.verify(sha256=None)

    def test_unsafe_and_ambiguous_members(self):
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for entries in ([("../a", b"x")], [("./a", b"x")],
                        [("a", b"x"), ("a", b"y")],
                        [("a", b"x"), ("a/b", b"y")], [(link, b"target")]):
            with self.subTest(entries=entries):
                self.write(entries)
                with self.assertRaises(IntegrityError):
                    self.verify()

    def test_raw_backslash_name_rejected_on_all_hosts(self):
        # ZipInfo normalizes backslashes on Windows while writing. Mutate the
        # actual local and central filenames after writing, preserving length.
        self.write([("a/b", b"x")])
        raw = self.path.read_bytes()
        self.assertEqual(raw.count(b"a/b"), 2)
        self.path.write_bytes(raw.replace(b"a/b", b"a\\b"))
        with self.assertRaises(IntegrityError):
            self.verify()

    def test_crc_failure_even_with_new_archive_digest(self):
        self.write([("a", b"original-body")])
        raw = self.path.read_bytes().replace(b"original-body", b"mutated--body")
        self.path.write_bytes(raw)
        with self.assertRaises(IntegrityError):
            self.verify()


if __name__ == "__main__":
    unittest.main()
