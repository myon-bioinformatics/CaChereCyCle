"""Strict archive and byte-transform regressions, runnable with python -S."""
import contextlib
import hashlib
import io
import json
import random
import shutil
import tarfile
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import cacherecycle as CCCC
from cacherecycle import IntegrityError
from vendor.cli_args import load_vendored, run_cli

resource_probe = load_vendored(
    "cccc_test_xprobe", Path(__file__).resolve().parents[1] / "vendor/xprobe.py"
).resource_probe


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def tar(self, path, members):
        with tarfile.open(path, "x") as archive:
            for name, data in members:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))

    def test_batch_single_scan_and_full_inventory(self):
        tar = self.root / "batch.tar"
        self.tar(tar, [("a.json", b"{}\n"), ("b.json", b"[1]\n"), ("empty", b""), ("other", b"x")])
        expected = CCCC.archive_list(tar)
        with patch.object(CCCC, "_scan", wraps=CCCC._scan) as scan:
            records, values = CCCC.archive_read_many(tar, ("a.json", "b.json", "empty"), max_bytes=7)
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(records, expected)
        self.assertEqual(values, {"a.json": b"{}\n", "b.json": b"[1]\n", "empty": b""})
        self.assertEqual(records[-1]["sha256"], hashlib.sha256(b"x").hexdigest())
        with self.assertRaises(IntegrityError):
            CCCC.archive_read_many(tar, ("a.json", "b.json"), max_bytes=6)
        self.assertEqual(CCCC.archive_read_many(tar, ("empty",), max_bytes=0)[1], {"empty": b""})
        # Independent receipts, not just valid TAR headers, establish identity.
        with tarfile.open(tar, "r:") as archive:
            offset = archive.getmember("other").offset_data
        modified = bytearray(tar.read_bytes())
        modified[offset] ^= 1
        tar.write_bytes(modified)
        after, unchanged = CCCC.archive_read_many(tar, ("a.json", "b.json", "empty"), max_bytes=7)
        self.assertEqual(unchanged, values)
        self.assertNotEqual(after, records)
        self.assertEqual(after[:-1], records[:-1])

    def test_batch_selection_rejects_invalid_requests(self):
        tar = self.root / "batch.tar"
        self.tar(tar, [("a.json", b"{}\n")])
        for members in (("absent",), ("a.json", "./a.json"), ("../a.json",)):
            with self.subTest(members=members), self.assertRaises(IntegrityError):
                CCCC.archive_read_many(tar, members, max_bytes=100)
        for limit in (-1, True, None):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                CCCC.archive_read_many(tar, ("a.json",), max_bytes=limit)
        with self.assertRaises(ValueError):
            CCCC.archive_read_many(tar, (), max_bytes=100)
        with self.assertRaises(TypeError):
            CCCC.archive_read_many(tar, "a.json", max_bytes=100)

    def test_batch_immutable_tar_and_total_limit(self):
        tar = self.root / "batch-memory.tar"
        rows = [("a.json", b"{}\n"), ("nested/日本語.json", b"[1, 2]\n"), ("empty", b"")]
        self.tar(tar, rows)
        raw = tar.read_bytes()
        expected = CCCC.archive_list(tar)
        total = sum(len(data) for _, data in rows)
        with patch.object(Path, "open", side_effect=AssertionError("unexpected file open")), \
                patch.object(CCCC, "_scan", wraps=CCCC._scan) as scan, \
                patch.object(CCCC.tarfile, "open", wraps=CCCC.tarfile.open) as open_tar:
            index, values = CCCC.archive_read_many(raw, ("empty", "a.json"),
                                                  max_bytes=3, max_total_bytes=total)
        self.assertEqual(scan.call_count, 1)
        self.assertEqual(open_tar.call_count, 1)
        self.assertEqual(index, expected)
        self.assertEqual(values, {"empty": b"", "a.json": b"{}\n"})
        for source in (raw, tar):
            with self.subTest(source=type(source).__name__):
                self.assertEqual(CCCC.archive_read_many(source, ("a.json",), max_bytes=3,
                                                        max_total_bytes=total)[1], {"a.json": b"{}\n"})
                with self.assertRaisesRegex(IntegrityError, "max_total_bytes"):
                    CCCC.archive_read_many(source, ("a.json",), max_bytes=3,
                                           max_total_bytes=total-1)
                with self.assertRaisesRegex(IntegrityError, "selected tar members"):
                    CCCC.archive_read_many(source, ("a.json",), max_bytes=2,
                                           max_total_bytes=total)
        for limit in (-1, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                CCCC.archive_read_many(raw, ("empty",), max_bytes=0, max_total_bytes=limit)
        out = self.root / "one.json"
        CCCC.archive_get(tar, "a.json", out)
        self.assertEqual(out.read_bytes(), b"{}\n")
        with self.assertRaises(FileExistsError):
            CCCC.archive_get(tar, "a.json", out)

    def test_batch_immutable_tar_rejects_incomplete_and_trailing_data(self):
        tar = self.root / "terminator.tar"
        self.tar(tar, [("a.json", b"{}\n")])
        raw = tar.read_bytes()
        for bad in (raw[:515], raw[:1024], raw[:1536], raw + b"bad"):
            with self.subTest(length=len(bad)), self.assertRaises(IntegrityError):
                CCCC.archive_read_many(bad, ("a.json",), max_bytes=3, max_total_bytes=100)
        with self.assertRaisesRegex(IntegrityError, "not found"):
            CCCC.archive_read_many(raw, ("a.json", "missing"), max_bytes=100)

    def test_batch_immutable_tar_rejects_unsafe_unselected_members(self):
        for i, (name, error) in enumerate((("../escape", "unsafe"), ("a.json", "duplicate"))):
            tar = self.root / f"invalid-{i}.tar"
            self.tar(tar, [("a.json", b"{}\n"), (name, b"x")])
            with self.subTest(name=name), self.assertRaisesRegex(IntegrityError, error):
                CCCC.archive_read_many(tar.read_bytes(), ("a.json",), max_bytes=3,
                                       max_total_bytes=100)
        raw = io.BytesIO()
        with tarfile.open(fileobj=raw, mode="w") as archive:
            regular = tarfile.TarInfo("a.json")
            regular.size = 3
            archive.addfile(regular, io.BytesIO(b"{}\n"))
            link = tarfile.TarInfo("link")
            link.type = tarfile.SYMTYPE
            link.linkname = "../outside"
            archive.addfile(link)
        with self.assertRaisesRegex(IntegrityError, "non-regular"):
            CCCC.archive_read_many(raw.getvalue(), ("a.json",), max_bytes=3,
                                   max_total_bytes=100)

    def test_binary_round_trip_is_streamed(self):
        root = self.root / "input"
        (root / "nested").mkdir(parents=True)
        data = random.Random(108).randbytes(8 << 20)
        text = "可逆です".encode("utf-8")
        (root / "nested" / "genome.fasta").write_bytes(data)
        (root / "日本語.txt").write_bytes(text)
        tar = self.root / "sample.tar"
        def check(result):
            self.assertEqual((result["files"], result["bytes"]), (2, len(data)+len(text)))
            with tar.open("rb") as stream:
                self.assertEqual(hashlib.file_digest(stream, "sha256").hexdigest(), result["sha256"])
            with tarfile.open(tar, "r:") as archive:
                members = archive.getmembers()
                self.assertEqual({m.name for m in members}, {"nested/genome.fasta", "日本語.txt"})
                self.assertTrue(all(m.isfile() and m.mtime == 0 and m.mode == 0o644 for m in members))
            index = CCCC.archive_list(tar)
            self.assertEqual({e["name"] for e in index}, {"nested/genome.fasta", "日本語.txt"})
            digest = hashlib.sha256(data).hexdigest()
            self.assertEqual(next(e for e in index if e["name"] == "nested/genome.fasta")["sha256"], digest)
            out = self.root / "restored.fasta"
            self.assertEqual(CCCC.archive_get(tar, "nested/genome.fasta", out, sha256=digest,
                                              archive_sha256=result["sha256"])["bytes"], len(data))
            self.assertEqual(out.read_bytes(), data)
            return True

        receipt = resource_probe(
            lambda: CCCC.archive_pack(root, tar),
            check=check, input_bytes=len(data) + len(text),
            max_peak_bytes=(6 << 20) - 1,
        )
        self.assertTrue(receipt["passed"], receipt)

    def invoke(self, args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = CCCC.main(args)
        return code, stdout.getvalue(), stderr.getvalue()

    def test_single_file_and_cli(self):
        source = self.root / "sample.txt"
        source.write_bytes(b"hello\n")
        tar, restored = self.root / "files.tar", self.root / "restored.txt"
        code, out, err = self.invoke(["archive", "pack", str(source), "--out", str(tar)])
        self.assertEqual(code, 0, err)
        result = json.loads(out)
        self.assertEqual((result["schema"], result["files"]), ("cccc-archive/1", 1))
        code, out, err = self.invoke(["archive", "list", str(tar)])
        self.assertEqual(code, 0, err)
        self.assertEqual([json.loads(line) for line in out.splitlines()],
                         [{"name": source.name, "bytes": 6, "sha256": hashlib.sha256(b"hello\n").hexdigest()}])
        args = ["archive", "get", str(tar), source.name, "--out", str(restored),
                "--archive-sha256", result["sha256"], "--max-bytes", "6"]
        code, out, err = self.invoke(args)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["bytes"], 6)
        self.assertEqual(restored.read_bytes(), source.read_bytes())
        code, _, err = self.invoke(args)
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)

    def test_unsafe_members_even_after_target(self):
        for i, name in enumerate(("../escape", "/absolute", "sub/../../escape",
                                  "C:/windows", "sub\\windows", "a/./b", "a//b")):
            with self.subTest(name=name):
                tar = self.root / f"bad{i}.tar"
                self.tar(tar, [("ok.txt", b"ok"), (name, b"ok")])
                with self.assertRaises(IntegrityError):
                    CCCC.archive_list(tar)
                with self.assertRaises(IntegrityError):
                    CCCC.archive_read_many(tar, ("ok.txt",), max_bytes=2)
                out = self.root / "output.txt"
                with self.assertRaises(IntegrityError):
                    CCCC.archive_get(tar, "ok.txt", out)
                self.assertFalse(out.exists())
                self.assertFalse(list(self.root.glob(".output.txt.*.partial")))

    def test_links_and_special_members(self):
        for i, kind in enumerate((tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE)):
            with self.subTest(kind=kind):
                tar = self.root / f"special{i}.tar"
                with tarfile.open(tar, "x") as archive:
                    regular = tarfile.TarInfo("ok.txt")
                    regular.size = 2
                    archive.addfile(regular, io.BytesIO(b"ok"))
                    unsafe = tarfile.TarInfo("special")
                    unsafe.type, unsafe.linkname = kind, "../escape"
                    archive.addfile(unsafe)
                out = self.root / "out"
                with self.assertRaisesRegex(IntegrityError, "non-regular"):
                    CCCC.archive_read_many(tar, ("ok.txt",), max_bytes=2)
                with self.assertRaisesRegex(IntegrityError, "non-regular"):
                    CCCC.archive_get(tar, "ok.txt", out)
                self.assertFalse(out.exists())

    def test_duplicate_truncated_corrupt_and_appended(self):
        duplicate = self.root / "duplicate.tar"
        self.tar(duplicate, [("name.txt", b"x"), ("name.txt", b"x")])
        with self.assertRaisesRegex(IntegrityError, "duplicate"):
            CCCC.archive_list(duplicate)
        good = self.root / "good.tar"
        self.tar(good, [("target", b"A" * 5000)])
        with tarfile.open(good) as archive:
            offset = archive.getmember("target").offset_data
        raw = good.read_bytes()
        truncated = self.root / "truncated.tar"
        truncated.write_bytes(raw[:offset+10])
        with self.assertRaises(IntegrityError):
            CCCC.archive_get(truncated, "target", self.root / "truncated-output")
        self.assertFalse((self.root / "truncated-output").exists())
        damaged = self.root / "header.tar"
        damaged.write_bytes(bytes([raw[0]^1])+raw[1:])
        with self.assertRaises(IntegrityError):
            CCCC.archive_list(damaged)
        appended = self.root / "appended.tar"
        appended.write_bytes(raw+b"APPENDED")
        with self.assertRaisesRegex(IntegrityError, "nonzero"):
            CCCC.archive_list(appended)
        unterminated = self.root / "unterminated.tar"
        unterminated.write_bytes(raw[:offset+((5000+511)//512)*512])
        with self.assertRaisesRegex(IntegrityError, "end markers"):
            CCCC.archive_list(unterminated)
        for path, name in ((duplicate, "name.txt"), (truncated, "target"),
                           (damaged, "target"), (appended, "target"), (unterminated, "target")):
            with self.subTest(path=path.name), self.assertRaises(IntegrityError):
                CCCC.archive_read_many(path, (name,), max_bytes=5000)

    def test_trusted_hash_detects_same_length_tampering(self):
        source = self.root / "original"
        source.write_bytes(b"known contents")
        tar = self.root / "original.tar"
        result = CCCC.archive_pack(source, tar)
        with tarfile.open(tar, "r:") as archive:
            offset = archive.getmember("original").offset_data
        data = bytearray(tar.read_bytes())
        data[offset] ^= 1
        modified = self.root / "modified.tar"
        modified.write_bytes(data)
        for kwargs in ({"archive_sha256": result["sha256"]},
                       {"sha256": hashlib.sha256(source.read_bytes()).hexdigest()}):
            with self.subTest(kwargs=kwargs):
                out = self.root / "not-extracted"
                with self.assertRaisesRegex(IntegrityError, "sha256"):
                    CCCC.archive_get(modified, "original", out, **kwargs)
                self.assertFalse(out.exists())

    def test_rejects_output_inside_source_and_links(self):
        root = self.root / "input"
        root.mkdir()
        (root / "good.txt").write_text("good")
        with self.assertRaisesRegex(ValueError, "inside source"):
            CCCC.archive_pack(root, root / "self.tar")
        link = root / "link.txt"
        try:
            link.symlink_to(root / "good.txt")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        tar = self.root / "archive.tar"
        with self.assertRaisesRegex(IntegrityError, "non-regular"):
            CCCC.archive_pack(root, tar)
        self.assertFalse(tar.exists())
        self.assertFalse((self.root / "archive.tar.partial").exists())

    def test_concurrent_publication(self):
        root = self.root / "input"
        root.mkdir()
        (root / "good.txt").write_text("good")
        tar = self.root / "archive.tar"
        def broken_link(source, dest):
            Path(dest).write_bytes(b"other writer")
            raise FileExistsError(dest)
        with patch.object(CCCC.os, "link", side_effect=broken_link):
            with self.assertRaises(FileExistsError):
                CCCC.archive_pack(root, tar)
        self.assertEqual(tar.read_bytes(), b"other writer")
        self.assertFalse((self.root / "archive.tar.partial").exists())

    def test_output_limits_and_missing_names(self):
        src = self.root / "src"
        src.write_bytes(b"123456789")
        tar = self.root / "data.tar"
        CCCC.archive_pack(src, tar)
        for member, limit, error in (("src", 8, "max-bytes"),
                                     ("not-here", 100, "not found"),
                                     ("../src", 100, "unsafe")):
            with self.subTest(member=member):
                with self.assertRaisesRegex(IntegrityError, error):
                    CCCC.archive_get(tar, member, self.root / "output", max_bytes=limit)
                self.assertFalse((self.root / "output").exists())
                self.assertFalse(list(self.root.glob(".output.*.partial")))

    def test_standalone_single_file(self):
        standalone = self.root / "cacherecycle.py"
        shutil.copyfile(Path(__file__).resolve().parents[1] / "cacherecycle.py", standalone)
        src = self.root / "source.txt"
        src.write_bytes(b"one-file archive")
        tar = self.root / "standalone.tar"
        for args in (["archive", "pack", str(src), "--out", str(tar)],
                     ["archive", "list", str(tar)],
                     ["archive", "get", str(tar), src.name, "--out", str(self.root / "copy.txt")]):
            result = run_cli(standalone, *args, cwd=self.root, python_options=("-I", "-S"))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(result.stdout.strip())
        self.assertEqual((self.root / "copy.txt").read_bytes(), src.read_bytes())

    def test_standard_dot_prefix(self):
        tar = self.root / "dot.tar"
        with tarfile.open(tar, "w") as archive:
            directory = tarfile.TarInfo(".")
            directory.type = tarfile.DIRTYPE
            archive.addfile(directory)
            member = tarfile.TarInfo("./genome.fasta")
            member.size = 4
            archive.addfile(member, io.BytesIO(b"ACGT"))
        self.assertEqual(CCCC.archive_list(tar),
                         [{"name": "genome.fasta", "bytes": 4, "sha256": hashlib.sha256(b"ACGT").hexdigest()}])
        out = self.root / "genome.fasta"
        self.assertEqual(CCCC.archive_get(tar, "genome.fasta", out)["bytes"], 4)
        self.assertEqual(out.read_bytes(), b"ACGT")

    def test_deflate_and_verified_inflate(self):
        raw = b"ACGT" * (2 << 20)
        with (self.root / "compressed").open("w+b") as compressed:
            writer = CCCC.DeflateWriter(compressed, max_bytes=len(raw))
            for i in range(0, len(raw), 65536):
                writer.write(memoryview(raw)[i:i+65536])
            receipt = writer.finish()
            self.assertEqual(writer.finish(), receipt)
            self.assertEqual(receipt["bytes"], len(raw))
            self.assertEqual(receipt["sha256"], hashlib.sha256(raw).hexdigest())
            with self.assertRaises(ValueError):
                writer.write(b"late")
            compressed.seek(0)
            data = compressed.read()
            for damaged in (data[:-1], data+b"x", data+zlib.compress(b""), zlib.compress(b"wrong")):
                with self.assertRaises(IntegrityError):
                    CCCC.inflate_verified(io.BytesIO(damaged), io.BytesIO(), size=len(raw),
                                          sha256=receipt["sha256"])
            compressed.seek(0)
            with (self.root / "restored").open("w+b") as restored:
                CCCC.inflate_verified(compressed, restored, size=len(raw), sha256=receipt["sha256"])
                restored.seek(0)
                self.assertEqual(restored.read(), raw)

    def test_verify_stream(self):
        data = b"abc"
        good = hashlib.sha256(data).hexdigest()
        out = io.BytesIO()
        self.assertEqual(CCCC.verify_stream(io.BytesIO(data), sha256=good, size=3, destination=out),
                         {"bytes": 3, "sha256": good})
        self.assertEqual(out.getvalue(), data)
        for options in ({"sha256": "0"*64}, {"size": 2}, {"size": 4}, {"max_bytes": 2}):
            with self.assertRaises(IntegrityError):
                CCCC.verify_stream(io.BytesIO(data), **options)
        with self.assertRaises(IntegrityError):
            CCCC.DeflateWriter(io.BytesIO(), max_bytes=2).write(data)

    def test_digest_reader_observes_gzip_bytes_without_a_second_read(self):
        import gzip
        payload = gzip.compress(b"a\n", mtime=0) + gzip.compress(b"b\n", mtime=0) + b"\0" * 3
        expected = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        class Sequential:
            def __init__(self, data):
                self.stream = io.BytesIO(data)
                self.observed = 0
            def read(self, size=-1):
                assert size >= 0
                data = self.stream.read(size)
                self.observed += len(data)
                return data
        source = Sequential(payload)
        reader = CCCC.DigestReader(source, size=len(payload), sha256=expected["sha256"])
        self.assertEqual(reader.read(0), b"")
        with self.assertRaises(IntegrityError):
            reader.receipt()
        with gzip.GzipFile(fileobj=reader, mode="rb") as stream:
            self.assertEqual(list(stream), [b"a\n", b"b\n"])
        self.assertEqual(reader.receipt(), expected)
        self.assertEqual(source.observed, len(payload))

    def test_digest_reader_rejects_partial_and_failed_receipts(self):
        for options in ({"sha256": "0"*64}, {"size": 4}, {"max_bytes": 2}):
            reader = CCCC.DigestReader(io.BytesIO(b"abc"), **options)
            with self.assertRaises(IntegrityError):
                while reader.read(1):
                    pass
            with self.assertRaises(IntegrityError):
                reader.receipt()
            with self.assertRaises(ValueError):
                reader.read(1)
        reader = CCCC.DigestReader(io.BytesIO(b"abc"))
        self.assertEqual(reader.read(1), b"a")
        with self.assertRaises(IntegrityError):
            reader.receipt()
        self.assertEqual(reader.read(2), b"bc")
        with self.assertRaises(IntegrityError):
            reader.receipt()
        self.assertEqual(reader.read(1), b"")
        self.assertEqual(reader.receipt()["sha256"], hashlib.sha256(b"abc").hexdigest())

    def test_archive_write_and_deflate(self):
        src = self.root / "a"
        src.write_bytes(b"ACGT" * 1000)
        direct = self.root / "a.tar"
        expected = CCCC.archive_pack(src, direct)
        compressed = io.BytesIO()
        writer = CCCC.DeflateWriter(compressed)
        self.assertEqual(CCCC.archive_write(src, writer)["files"], 1)
        receipt = writer.finish()
        self.assertEqual(receipt["sha256"], expected["sha256"])
        compressed.seek(0)
        restored = io.BytesIO()
        CCCC.inflate_verified(compressed, restored, size=receipt["bytes"], sha256=receipt["sha256"])
        self.assertEqual(restored.getvalue(), direct.read_bytes())


class TemporaryTests(unittest.TestCase):
    def test_round_trip_rollover_and_repeat(self):
        with tempfile.TemporaryDirectory() as directory:
            rng = random.Random(108)
            with CCCC.temporary_compressed(spool_limit=1024, directory=directory) as cache:
                digest = hashlib.sha256()
                for _ in range(128):
                    block = rng.randbytes(65536)
                    cache.write(block)
                    digest.update(block)
                self.assertEqual(cache.size, 8 << 20)
                self.assertEqual(cache.sha256, digest.hexdigest())
                self.assertTrue(cache._stream._rolled)
                for _ in range(2):
                    with cache.restore() as raw:
                        self.assertEqual(hashlib.file_digest(raw, "sha256").hexdigest(), cache.sha256)
                    self.assertTrue(raw.closed)
                with self.assertRaises(ValueError):
                    cache.write(b"late")
            self.assertTrue(cache._stream.closed)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_empty_ram_and_disk(self):
        for limit in (1024, 0):
            with CCCC.temporary_compressed(spool_limit=limit, max_bytes=0) as cache:
                self.assertEqual(cache.size, 0)
                if limit:
                    self.assertFalse(cache._stream._rolled)
                with cache.restore() as raw:
                    self.assertEqual(raw.read(), b"")

    def test_tamper(self):
        for corrupt in (lambda b: b[:-1], lambda b: b + b"x",
                        lambda b: zlib.compress(b"z" * 100), lambda b: zlib.compress(b"z" * 101),
                        lambda b: b + zlib.compress(b"")):
            with CCCC.temporary_compressed() as cache:
                cache.write(b"a" * 100)
                _ = cache.size
                stream = cache._stream
                stream.seek(0)
                damaged = corrupt(stream.read())
                stream.seek(0)
                stream.write(damaged)
                stream.truncate()
                with self.assertRaises(IntegrityError):
                    with cache.restore():
                        self.fail("corrupt bytes exposed")

    def test_limit_and_exception_cleanup(self):
        with self.assertRaisesRegex(ValueError, "max_bytes"):
            with CCCC.temporary_compressed(max_bytes=2) as cache:
                cache.write(b"abc")
        self.assertTrue(cache._stream.closed)
        with self.assertRaises(RuntimeError):
            with CCCC.temporary_compressed(spool_limit=0) as cache:
                cache.write(b"abc")
                with cache.restore() as raw:
                    raise RuntimeError("consumer error")
        self.assertTrue(raw.closed)
        self.assertTrue(cache._stream.closed)

    def test_streaming_tar(self):
        with CCCC.temporary_compressed(spool_limit=1024) as cache:
            with tarfile.open(fileobj=cache, mode="w|") as tar:
                for name, data in [("x", b"abc"), ("y", b"\x00\xff")]:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
            with cache.restore() as raw, tarfile.open(fileobj=raw, mode="r:") as tar:
                self.assertEqual(tar.extractfile("x").read(), b"abc")
                self.assertEqual(tar.extractfile("y").read(), b"\x00\xff")

    def test_archive_temporary_matches_ordinary_tar(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "x").write_bytes(b"\x00\xff" * 5000)
            (source / "y").write_bytes(b"another member")
            ordinary = root / "out.tar"
            report = CCCC.archive_pack(source, ordinary)
            with CCCC.temporary_tar(source, spool_limit=128, directory=root) as payload:
                self.assertEqual(payload.sha256, report["sha256"])
                with payload.restore() as raw:
                    self.assertEqual(raw.read(), ordinary.read_bytes())
            self.assertFalse((source / "out.tar").exists())
            with self.assertRaisesRegex(ValueError, "inside"):
                with CCCC.temporary_tar(source, directory=source):
                    self.fail("self-inclusion allowed")

    def test_cccc_existing_api(self):
        content = b"ACGT\n" * 1000
        with CCCC.temporary_compressed() as payload:
            payload.write(content)
            for kinds in (64, 128, 4096):
                self.assertEqual(zlib.decompress(CCCC.unspell(payload.spell(kinds), kinds)), content)


if __name__ == "__main__":
    unittest.main()
