"""Tests for cccc.py (standard library only: python -S -m unittest discover -s tests)."""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT))
from vendor.cli_args import Command, run_cli, run_command_bytes
from vendor.ironmate.ironlib.json_structure import parse_toon  # 📜 the guide original is TOON (pinned in vendor.lock.json)

import cccc as ccr  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(64))


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        self.store = self.dir / "store.jsonl"
        self.cache = self.dir / "cache"

    def tearDown(self) -> None:
        for path in sorted(self.dir.rglob("*"), reverse=True):
            path.rmdir() if path.is_dir() else path.unlink()
        self.dir.rmdir()

    def file(self, name: str, data: bytes = PNG) -> Path:
        path = self.dir / name
        path.write_bytes(data)
        return path

    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ccr.main(["--store", str(self.store), *argv])
        return code, out.getvalue(), err.getvalue()


class StoreTests(Base):
    def test_put_then_get_returns_the_same_bytes_and_the_original_can_go(self):
        source = self.file("icon.png")
        meta = ccr.put(source, "portfolio.icon", store=self.store)
        source.unlink()
        self.assertEqual(ccr.get("portfolio.icon", store=self.store), PNG)
        self.assertEqual((meta["mime"], meta["bytes"], meta["changed"]), ("image/png", len(PNG), True))

    def test_get_and_derive_reuse_verified_bytes(self):
        ccr.put(self.file("note.txt", b"payload"), "note", store=self.store)
        with patch.object(ccr.base64, "b64decode", wraps=base64.b64decode) as decode:
            self.assertEqual(ccr.get("note", store=self.store), b"payload")
            self.assertEqual(decode.call_count, 1)
            decode.reset_mock()
            self.assertEqual(ccr.derive("note", store=self.store), b"payload")
            self.assertEqual(decode.call_count, 1)

    def test_putting_the_same_bytes_again_leaves_the_store_untouched(self):
        source = self.file("icon.png")
        ccr.put(source, "a.icon", store=self.store)
        before = self.store.read_bytes()
        self.assertFalse(ccr.put(source, "a.icon", store=self.store)["changed"])
        self.assertEqual(self.store.read_bytes(), before)

    def test_store_is_one_compact_lf_line_per_asset_sorted_by_id(self):
        ccr.put(self.file("b.png"), "b.icon", store=self.store)
        ccr.put(self.file("a.svg", b"<svg/>"), "a.diagram", store=self.store)
        raw = self.store.read_bytes()
        self.assertNotIn(b"\r", raw)
        rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
        self.assertEqual([row["id"] for row in rows], ["a.diagram", "b.icon"])
        self.assertEqual(list(rows[0]), ["id", "sha256", "mime", "b64"])
        self.assertEqual(rows[0]["mime"], "image/svg+xml")

    def test_replacing_an_id_updates_its_hash(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        old = ccr.entry("a.icon", store=self.store)["sha256"]
        meta = ccr.put(self.file("a.png", PNG + b"!"), "a.icon", store=self.store)
        self.assertTrue(meta["changed"])
        self.assertNotEqual(meta["sha256"], old)
        self.assertEqual(len(ccr.ls(store=self.store)), 1)

    def test_ids_must_be_meaningful_and_safe_as_file_names(self):
        source = self.file("a.png")
        for bad in ("", "../x", "a/b", "a\\b", ".a", "a..b", "a.", "a b", "-a", None, 5):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ccr.put(source, bad, store=self.store)

    def test_max_bytes_keeps_big_media_out_unless_lifted(self):
        source = self.file("demo.gif", b"GIF89a" + b"\0" * 64)
        with self.assertRaises(ValueError):
            ccr.put(source, "demo.gif", store=self.store, max_bytes=8)
        self.assertEqual(ccr.put(source, "demo.gif", store=self.store, max_bytes=None)["mime"], "image/gif")

    def test_a_damaged_line_is_detected_by_its_hash(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        row = json.loads(self.store.read_text(encoding="utf-8"))
        row["b64"] = base64.b64encode(PNG + b"x").decode("ascii")
        self.store.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            ccr.get("a.icon", store=self.store)

    def test_duplicate_ids_in_the_store_are_rejected(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        line = self.store.read_text(encoding="utf-8")
        self.store.write_text(line + line, encoding="utf-8")
        with self.assertRaises(ValueError):
            ccr.ls(store=self.store)

    def test_ids_keep_the_repository_name_as_written_and_differ_by_more_than_case(self):
        ccr.put(self.file("a.png"), "Err-o-RoadRunner.icon", store=self.store)
        ccr.put(self.file("b.png"), "myon-bioinformatics.github.io.favicon", store=self.store)
        ccr.put(self.file("a.png"), "aoi.icon", store=self.store)
        self.assertEqual([m["id"] for m in ccr.ls(store=self.store)],           # 🔤 sorted ignoring case
                         ["aoi.icon", "Err-o-RoadRunner.icon", "myon-bioinformatics.github.io.favicon"])
        with self.assertRaises(ValueError):
            ccr.put(self.file("b.png"), "err-o-roadrunner.icon", store=self.store)
        line = self.store.read_text(encoding="utf-8").splitlines()[1]
        self.store.write_text(self.store.read_text(encoding="utf-8") + line.replace("Err-o-RoadRunner", "ERR-O-ROADRUNNER") + "\n",
                              encoding="utf-8")
        with self.assertRaises(ValueError):
            ccr.ls(store=self.store)

    def test_the_fleet_store_names_each_repository_as_written(self):
        repos = {m["id"].rsplit(".", 1)[0].split(".")[0] for m in ccr.ls()} - {"myon-bioinformatics"}
        self.assertIn("Err-o-RoadRunner", repos)
        self.assertFalse({"err-o-roadrunner", "ontautology", "browsertestkit", "myon-bioinformatics-github-io"} & repos)

    def test_an_unknown_id_suggests_the_nearest_one(self):
        ccr.put(self.file("a.png"), "portfolio.favicon", store=self.store)
        with self.assertRaises(KeyError) as caught:
            ccr.get("portfolio.favicom", store=self.store)
        self.assertIn("portfolio.favicon", caught.exception.args[0])

    def test_drop_removes_only_that_id(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        ccr.put(self.file("b.png"), "b.icon", store=self.store)
        self.assertEqual(ccr.drop("a.icon", store=self.store)["id"], "a.icon")
        self.assertEqual([meta["id"] for meta in ccr.ls(store=self.store)], ["b.icon"])

    def test_a_missing_store_is_empty(self):
        self.assertEqual(ccr.ls(store=self.store), [])
        self.assertFalse(self.store.exists())

    def test_markdown_round_trip_and_ls_filters(self):
        md = "# ♻️ メモ\n\nLow-frequency archive note.\n".encode("utf-8")
        meta = ccr.put(self.file("note.md", md), "Aoi.archive.note", store=self.store)
        ccr.put(self.file("a.png"), "Aoi.icon", store=self.store)
        ccr.put(self.file("other.md", b"# Other\n"), "xprobe.notes.other", store=self.store)
        self.assertEqual(meta["mime"], "text/markdown")
        self.assertEqual(ccr.get("Aoi.archive.note", store=self.store), md)
        self.assertEqual([m["id"] for m in ccr.ls(prefix="aoi.", store=self.store)],
                         ["Aoi.archive.note", "Aoi.icon"])
        self.assertEqual([m["id"] for m in ccr.ls(mime="text/markdown", store=self.store)],
                         ["Aoi.archive.note", "xprobe.notes.other"])
        self.assertEqual([m["id"] for m in ccr.ls(prefix="aoi.", mime="text/markdown", store=self.store)],
                         ["Aoi.archive.note"])
        report = ccr.sync(["Aoi.archive.note", "README.md=xprobe.notes.other"], store=self.store, cache=self.cache)
        self.assertEqual(sorted(Path(p).name for p in report["written"]), ["Aoi.archive.note.md", "README.md"])
        self.assertEqual((self.cache / "Aoi.archive.note.md").read_bytes(), md)


class SyncTests(Base):
    def test_sync_reuses_verified_bytes_and_checks_source_even_on_cache_hit(self):
        ccr.put(self.file("note.txt", b"payload"), "note", store=self.store)
        items = ["first.txt=note", "second.txt=note"]
        with patch.object(ccr.base64, "b64decode", wraps=base64.b64decode) as decode:
            self.assertEqual(len(ccr.sync(items, store=self.store, cache=self.cache)["written"]), 2)
            self.assertEqual(decode.call_count, 2)
            decode.reset_mock()
            self.assertEqual(len(ccr.sync(items, store=self.store, cache=self.cache)["kept"]), 2)
            self.assertEqual(decode.call_count, 2)
        self.assertEqual((self.cache / "first.txt").read_bytes(), b"payload")
        self.assertEqual((self.cache / "second.txt").read_bytes(), b"payload")
        row = json.loads(self.store.read_text(encoding="utf-8"))
        row["b64"] = base64.b64encode(b"damaged").decode("ascii")
        self.store.write_text(json.dumps(row) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "sha256 does not match"):
            ccr.sync(items, store=self.store, cache=self.cache)
        self.assertEqual((self.cache / "first.txt").read_bytes(), b"payload")

    def test_sync_writes_keeps_and_removes_only_its_own_files(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        ccr.put(self.file("b.svg", b"<svg/>"), "b.diagram", store=self.store)
        self.cache.mkdir()
        (self.cache / "mine.txt").write_text("not written by sync", encoding="utf-8")
        first = ccr.sync(["a.icon", "b.diagram", "a.icon"], store=self.store, cache=self.cache)
        self.assertEqual(sorted(Path(p).name for p in first["written"]), ["a.icon.png", "b.diagram.svg"])
        self.assertEqual((self.cache / "a.icon.png").read_bytes(), PNG)
        second = ccr.sync(["a.icon"], store=self.store, cache=self.cache)
        self.assertEqual([Path(p).name for p in second["kept"]], ["a.icon.png"])
        self.assertEqual([Path(p).name for p in second["removed"]], ["b.diagram.svg"])
        self.assertTrue((self.cache / "mine.txt").exists())

    def test_a_stale_cache_file_is_rewritten(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        ccr.sync(["a.icon"], store=self.store, cache=self.cache)
        (self.cache / "a.icon.png").write_bytes(b"old")
        report = ccr.sync(["a.icon"], store=self.store, cache=self.cache)
        self.assertEqual(len(report["written"]), 1)
        self.assertEqual((self.cache / "a.icon.png").read_bytes(), PNG)

    def test_a_tampered_index_cannot_reach_outside_the_cache(self):
        outside = self.file("keep.png")
        self.cache.mkdir()
        (self.cache / ".cacherecycle.json").write_text(json.dumps({"../keep.png": {}, "..": {}}), encoding="utf-8")
        ccr.sync([], store=self.store, cache=self.cache)
        self.assertTrue(outside.exists())


def png_chunks(header, *chunks):
    return b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        for kind, body in ((b"IHDR", header), *chunks, (b"IEND", b"")))


def png(width: int, height: int, pixels: list[tuple[int, int, int, int]], filters: tuple[int, ...] = (0,)) -> bytes:
    """A test PNG (RGBA, 8 bit) whose rows cycle through the given filter types, so the decoder meets all five."""
    raw, previous = b"", bytes(width * 4)
    for y in range(height):
        line = bytes(v for p in pixels[y * width:(y + 1) * width] for v in p)
        kind, out = filters[y % len(filters)], bytearray()
        for i, v in enumerate(line):
            a, b, c = (line[i - 4] if i >= 4 else 0), previous[i], (previous[i - 4] if i >= 4 else 0)
            p = a + b - c
            paeth = a if abs(p - a) <= abs(p - b) and abs(p - a) <= abs(p - c) else b if abs(p - b) <= abs(p - c) else c
            out.append((v - (0, a, b, (a + b) >> 1, paeth)[kind]) & 255)
        raw += bytes((kind,)) + bytes(out)
        previous = line
    return png_chunks(struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0), (b"IDAT", zlib.compress(raw)))


RED, BLUE, CLEAR = (255, 0, 0, 255), (0, 0, 255, 255), (0, 0, 0, 0)


class SizeTests(Base):
    def test_png_compression_and_lower_pixel_budget(self):
        rgba = bytes(RED + BLUE)
        header = struct.pack(">IIBBBBB", 2, 1, 8, 6, 0, 0, 0)
        for level in (-1, 0, 9):
            encoded = ccr.png_encode(2, 1, rgba, compression=level)
            self.assertEqual(encoded, png_chunks(header, (b"IDAT", zlib.compress(b"\0" + rgba, level))))
            self.assertEqual(ccr.png_decode(encoded, max_pixels=2), (2, 1, rgba))
            with self.assertRaises(ccr.UnsupportedPNG):
                ccr.png_decode(encoded, max_pixels=1)
        for limit in (True, 0, 1.0, (1 << 24) + 1):
            with self.assertRaises(ValueError):
                ccr.png_decode(encoded, max_pixels=limit)
        for width, data, level in ((0, b"", 9), (1, rgba, 9), (2, rgba, 10)):
            with self.assertRaises(ValueError):
                ccr.png_encode(width, 1, data, compression=level)
        for w, h, depth, interlace in ((4096, 4097, 8, 0), (2, 1, 16, 0), (2, 1, 8, 1)):
            with self.assertRaises(ccr.UnsupportedPNG):
                ccr.png_decode(png_chunks(struct.pack(">IIBBBBB", w, h, depth, 6, 0, 0, interlace), (b"IDAT", b"")))

    def test_png_integrity_and_palette(self):
        header = struct.pack(">IIBBBBB", 1, 1, 8, 3, 0, 0, 0)
        palette = (b"PLTE", bytes(RED[:3]))
        data = zlib.compress(b"\0\0")
        encoded = png_chunks(header, palette, (b"tRNS", b"\x7f"), (b"IDAT", data[:3]), (b"IDAT", data[3:]))
        self.assertEqual(ccr.png_decode(encoded), (1, 1, b"\xff\0\0\x7f"))
        self.assertEqual(ccr.png_decode(encoded[:-12]), ccr.png_decode(encoded))
        damaged = [
            encoded[:-1], encoded[:-11], png_chunks(header[:-1], palette, (b"IDAT", data)),
            png_chunks(header, (b"IDAT", data)), png_chunks(header, (b"PLTE", b"x"), (b"IDAT", data)),
            png_chunks(header, palette, (b"tRNS", b"\0\0"), (b"IDAT", data)),
        ]
        for invalid in (b"bad", data[:-1], data + data, zlib.compress(b"\0\1"), zlib.compress(bytes(65536))):
            damaged.append(png_chunks(header, palette, (b"IDAT", invalid)))
        for i, image in enumerate(damaged):
            with self.subTest(index=i), self.assertRaisesRegex(ValueError, "PNG is damaged"):
                ccr.png_decode(image)

    def test_the_decoder_reads_every_filter_type(self):
        pixels = [(x * 40, y * 50, (x * y) % 256, 255 - x) for y in range(5) for x in range(6)]
        width, height, rgba = ccr.png_decode(png(6, 5, pixels, filters=(0, 1, 2, 3, 4)))
        self.assertEqual((width, height, rgba), (6, 5, bytes(v for p in pixels for v in p)))

    def test_growing_pixel_art_stays_crisp(self):
        out = ccr.png_decode(ccr.resize(png(2, 1, [RED, BLUE]), 4))
        self.assertEqual(out[2][:16], bytes(RED * 2 + BLUE * 2))
        self.assertEqual(out[2][4 * 4 * 3:], bytes(CLEAR * 4))  # the 2:1 image is centred on a square

    def test_shrinking_averages_and_keeps_transparency(self):
        _, _, rgba = ccr.png_decode(ccr.resize(png(2, 2, [RED, CLEAR, CLEAR, CLEAR]), 1))
        self.assertEqual(rgba, bytes((255, 0, 0, 64)))

    def test_decoded_pixels_can_pick_nearest_without_averaging(self):
        pixels = (2, 2, bytes(RED + BLUE + BLUE + BLUE))
        self.assertEqual(ccr.resize_pixels(*pixels, 1), ccr.resize(ccr.png_encode(*pixels), 1))
        self.assertEqual(ccr.png_decode(ccr.resize_pixels(*pixels, 1, nearest=True))[2], bytes(RED))
        padded = ccr.resize_pixels(3, 1, bytes(CLEAR + RED + BLUE), 3, opaque=True, nearest=True)
        self.assertEqual(ccr.png_decode(padded)[2], b"\xff" * 16 + bytes(RED + BLUE) + b"\xff" * 12)
        for size in (0, 4097, True):
            with self.assertRaises(ValueError):
                ccr.resize_pixels(*pixels, size)
        for options in ({"nearest": "false"}, {"opaque": 1}):
            with self.assertRaises(ValueError):
                ccr.resize_pixels(*pixels, 1, **options)
        with self.assertRaises(ValueError):
            ccr.resize_pixels(2, 2, b"\0", 1)

    def test_opaque_flattens_onto_the_top_left_colour_or_white(self):
        _, _, rgba = ccr.png_decode(ccr.resize(png(2, 1, [BLUE, CLEAR]), 2, opaque=True))
        self.assertEqual(set(rgba[3::4]), {255})
        self.assertEqual(rgba[:4], bytes(BLUE))
        _, _, white = ccr.png_decode(ccr.resize(png(1, 1, [CLEAR]), 1, opaque=True))
        self.assertEqual(white, b"\xff\xff\xff\xff")

    def test_ico_holds_each_size_as_png(self):
        data = ccr.ico([ccr.resize(png(1, 1, [RED]), s) for s in (16, 32, 256)])
        self.assertEqual(struct.unpack("<HHH", data[:6]), (0, 1, 3))
        sizes = [struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i])[0] for i in range(3)]
        self.assertEqual(sizes, [16, 32, 0])
        with self.assertRaises(ValueError):
            ccr.ico([b"not a png"])

    def test_multi_size_derivation_decodes_once_and_matches_independent_resizes(self):
        source = png(2, 2, [RED, CLEAR, BLUE, RED])
        ccr.put(self.file("a.png", source), "a.icon", store=self.store)
        sizes = (16, 32, 48)
        for opaque in (False, True):
            with self.subTest(opaque=opaque):
                expected = ccr.ico([ccr.resize(source, size, opaque=opaque) for size in sizes])
                spec = "a.icon@16,32,48" + (":opaque" if opaque else "")
                with patch.object(ccr, "png_decode", wraps=ccr.png_decode) as decode:
                    self.assertEqual(ccr.derive(spec, store=self.store), expected)
                    decode.assert_called_once_with(source)
        with self.assertRaisesRegex(ValueError, "size must be"):
            ccr.derive("a.icon@16,4097", store=self.store)
        damaged = bytearray(source)
        damaged[29] ^= 1  # Corrupt the IHDR CRC, not the verified store hash.
        ccr.put(self.file("bad.png", bytes(damaged)), "bad.icon", store=self.store)
        with self.assertRaisesRegex(ValueError, "PNG is damaged"):
            ccr.derive("bad.icon@16,32", store=self.store)

    def test_specs(self):
        ccr.put(self.file("a.png", png(2, 2, [RED] * 4)), "a.icon", store=self.store)
        self.assertEqual(ccr.derive("a.icon", store=self.store), ccr.get("a.icon", store=self.store))
        self.assertEqual(ccr.png_decode(ccr.derive("a.icon@8", store=self.store))[:2], (8, 8))
        self.assertEqual(ccr.derive("a.icon@16,32", store=self.store)[:4], b"\0\0\1\0")
        for bad in ("a.icon@", "a.icon@0", "a.icon@8:dark", "a.icon:opaque", "a.icon@8,", "a.icon@99999"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                ccr.derive(bad, store=self.store)

    def test_sizes_need_a_png_source(self):
        ccr.put(self.file("a.svg", b"<svg/>"), "a.diagram", store=self.store)
        with self.assertRaises(ValueError):
            ccr.derive("a.diagram@16", store=self.store)

    def test_sync_names_variants_and_keeps_them_while_nothing_changes(self):
        ccr.put(self.file("a.png", png(2, 2, [RED] * 4)), "a.icon", store=self.store)
        items = ["a.icon@16,32", "a.icon@180:opaque", "icon-192.png=a.icon@192"]
        first = ccr.sync(items, store=self.store, cache=self.cache)
        self.assertEqual(sorted(Path(p).name for p in first["written"]),
                         ["a.icon.16-32.ico", "a.icon.180-opaque.png", "icon-192.png"])
        self.assertEqual(len(ccr.sync(items, store=self.store, cache=self.cache)["kept"]), 3)
        ccr.put(self.file("a.png", png(2, 2, [BLUE] * 4)), "a.icon", store=self.store)
        self.assertEqual(len(ccr.sync(items, store=self.store, cache=self.cache)["written"]), 3)

    def test_sync_names_must_be_plain_and_unique(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        for items in (["../x.png=a.icon"], ["sub/x.png=a.icon"], [".hidden=a.icon"], ["x.png=a.icon", "x.png=a.icon@8"]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                ccr.sync(items, store=self.store, cache=self.cache)


class CommittedStoreTests(unittest.TestCase):
    def test_reviewed_tone_studio_files_restore_with_their_license_and_receipt(self):
        # Exact bytes from MAKIMONO cd7a076's successful main CI, run 47756120191.
        files = {
            "tone-studio.min.js": ("Tone.js.studio", "d6eea9d4b052d1cdb3117ba1e92f7d8887d0c871a4e38420d261b2365e25c215"),
            "tone-studio.LICENSE.txt": ("Tone.js.studio-license", "34aba1f6aeb70eeadb1b16eaaa6c43d3bc0bf298394af66378c63bcbc2af949d"),
            "tone-studio.build.json": ("Tone.js.studio-build", "06ed60713eeaeaae770f3e6cff34d0d06f1cbc42b7c468481d9cf11213d56af4"),
        }
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder)
            result = ccr.sync([f"{name}={item[0]}" for name, item in files.items()], cache=cache)
            self.assertEqual(len(result["written"]), 3)
            for name, (_, digest) in files.items():
                with self.subTest(file=name):
                    self.assertEqual(hashlib.sha256((cache / name).read_bytes()).hexdigest(), digest)
            receipt = json.loads((cache / "tone-studio.build.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["subset"]["sha256"], files["tone-studio.min.js"][1])
            self.assertEqual(receipt["subset"]["bytes"], (cache / "tone-studio.min.js").stat().st_size)
            licenses = (cache / "tone-studio.LICENSE.txt").read_text(encoding="utf-8")
            for package in receipt["packages"]:
                self.assertIn(package + "@", licenses)

    def test_route_judgments_live_under_the_makimono_id_only(self):
        raw = ccr.get("MAKIMONO.route-judgments")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), "a7ec8771d7b0b8031bfbbf3ece1e4b7c3ec2a005fc1bdf9e394ef8d146cff178")
        spec = json.loads(raw)
        self.assertEqual(spec["schema"], "tool-route-judgments/1")
        self.assertEqual(len(spec["questions"]), 40)
        self.assertNotIn("mcp-toolcall-lab.route-judgments", ccr._load(ccr.STORE))

    def test_synthetic_predictive_fixture_is_a_pinned_input_recipe(self):
        ident = "TalkCompress.test-predictive-rows-v1"
        raw = ccr.get(ident)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "82da9ecda4fb4f13d8737c9941e9abb56b94e5d95607869313a4ab78db299485")
        recipe = json.loads(raw)
        self.assertEqual(recipe["schema"], "synthetic-fixture-recipe/1")
        self.assertEqual(recipe["purpose"], "test-input-only; never a test verdict")
        self.assertEqual(recipe["expected"]["format"], "TNI1")
        self.assertLess(len(raw), recipe["expected"]["near"]["bytes"])
        self.assertEqual(ccr.entry(ident)["mime"], "application/json")
        with ccr.temporary_cache([ident]) as cache:
            self.assertEqual((cache / (ident + ".json")).read_bytes(), raw)

    def test_synthetic_non_speaking_fixture_is_a_pinned_input_recipe(self):
        ident = "MAKIMONO.test-tone-speech-v1"
        raw = ccr.get(ident)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "8ac5fb987957432d7b09d4ad9022f92ff50401a07ad57af4bbf886f014618765")
        recipe = json.loads(raw)
        self.assertEqual(recipe["schema"], "synthetic-fixture-recipe/1")
        self.assertEqual(recipe["purpose"], "test-input-only; never a test verdict")
        self.assertIs(recipe["input"]["synthetic_non_speaking"], True)
        self.assertLess(len(raw), recipe["expected"]["bytes"])
        self.assertEqual(ccr.entry(ident)["mime"], "application/json")
        with ccr.temporary_cache([ident]) as cache:
            self.assertEqual((cache / (ident + ".json")).read_bytes(), raw)

    def test_every_committed_entry_matches_its_hash_and_every_png_can_be_sized(self):
        lines = ccr.STORE.read_text(encoding="utf-8").splitlines() if ccr.STORE.exists() else []
        self.assertTrue(all(line.strip() for line in lines), "committed store contains a blank line")
        rows = ccr._load(ccr.STORE)
        self.assertEqual(list(rows), sorted(rows, key=str.casefold))
        for id in rows:
            with self.subTest(id=id):
                row, raw = ccr._row(rows, id)
                if row["mime"] == "image/png":
                    ccr.png_decode(raw)


class GuideRunTests(unittest.TestCase):
    """📘 The ▶️ 実行 outputs in docs/guide.page.toon are real: each ``$ python -S cccc.py …`` runs, in order, in an
    empty folder holding only cccc.py, icon.png and favicon.png (this repository's own), and prints what the guide shows."""

    def test_guide_outputs_are_what_the_cli_prints(self):
        page = parse_toon((ROOT / "docs/guide.page.toon").read_text(encoding="utf-8"))
        tabs = next(block for block in page["blocks"] if block.get("type") == "tabs")["tabs"]
        run = next(block for tab in tabs for block in tab["blocks"] if block.get("title") == "▶️ 実行")
        steps, prompt = [], "$ python -S cccc.py "
        for card in next(block for block in run["blocks"] if block["type"] == "accordion")["items"]:
            for block in card["blocks"]:
                for line in block["text"].splitlines() if block["type"] == "output" else ():
                    if line.startswith(prompt):
                        steps.append((line[len(prompt):].split(), []))
                    else:
                        steps[-1][1].append(line)
        self.assertGreaterEqual(len(steps), 9)
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        with tempfile.TemporaryDirectory() as folder:
            here = Path(folder)
            (here / "cccc.py").write_bytes((ROOT / "cccc.py").read_bytes())
            (here / "icon.png").write_bytes(ccr.get("CaChereCyCle.icon"))
            (here / "favicon.png").write_bytes(ccr.get("CaChereCyCle.favicon"))
            for argv, expected in steps:
                with self.subTest(command=" ".join(argv)):
                    allowed = (1,) if expected and expected[0].startswith("❌") else (0,)
                    done = run_command_bytes(
                        Command((sys.executable, "-S", "cccc.py", *argv)),
                        cwd=here, env=env, allowed_codes=allowed,
                    )
                    printed = (done.stdout + done.stderr).decode("utf-8").replace("\\", "/").strip().splitlines()
                    self.assertEqual(printed, expected)


class TemporaryCacheTests(Base):
    def setUp(self):
        super().setUp()
        self.parent = self.dir / "experiments"
        self.parent.mkdir()
        for name in ("first", "second"):
            ccr.put(self.file(name, name.encode()), name, store=self.store)

    def test_parallel_experiments_can_use_the_same_output_name(self):
        ready = Barrier(2)

        def read_asset(name):
            with ccr.temporary_cache([f"input.bin={name}"], store=self.store, parent=self.parent) as cache:
                ready.wait(timeout=10)
                self.assertEqual(cache.parent, self.parent.resolve())
                self.assertEqual((cache / "input.bin").read_bytes(), name.encode())
                return cache

        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.map(read_asset, ("first", "second"))
        self.assertNotEqual(first, second)
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_partial_sync_failure_removes_directory(self):
        with self.assertRaises(KeyError):
            with ccr.temporary_cache(["first", "unknown"], store=self.store, parent=self.parent):
                self.fail("partial cache was exposed")
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_caller_exception_removes_directory(self):
        with self.assertRaisesRegex(RuntimeError, "consumer failed"):
            with ccr.temporary_cache(["first"], store=self.store, parent=self.parent) as cache:
                self.assertTrue(cache.is_dir())
                raise RuntimeError("consumer failed")
        self.assertFalse(cache.exists())

    @unittest.skipUnless(os.name == "posix", "requires POSIX file permissions")
    def test_removes_inaccessible_child_directory(self):
        if os.geteuid() == 0:
            self.skipTest("root can read directories with no permissions")
        restricted = None
        try:
            with ccr.temporary_cache(["first"], store=self.store, parent=self.parent) as cache:
                restricted = cache / "private"
                restricted.mkdir()
                (restricted / "nested.txt").write_bytes(b"temporary")
                restricted.chmod(0)
                with self.assertRaises(PermissionError):
                    list(restricted.iterdir())
        finally:
            if restricted is not None and restricted.exists():
                restricted.chmod(0o700)
        self.assertEqual(list(self.parent.iterdir()), [])


class InterfaceTests(Base):
    def test_every_result_is_json_ready_for_node_callers(self):
        ccr.put(self.file("a.png"), "a.icon", store=self.store)
        for result in (ccr.put(self.file("a.png"), "a.icon", store=str(self.store)), ccr.entry("a.icon", store=str(self.store)),
                       ccr.ls(store=str(self.store)), ccr.sync(["a.icon"], store=str(self.store), cache=str(self.cache)),
                       ccr.drop("a.icon", store=str(self.store))):
            json.dumps(result)

    def test_cli_round_trip(self):
        source = self.file("a.png")
        self.assertEqual(self.cli("put", str(source), "--id", "a.icon")[0], 0)
        self.assertIn("♻️", self.cli("put", str(source), "--id", "a.icon")[1])
        self.assertIn("🧊 a.icon", self.cli("ls")[1])
        self.assertIn("🧊 a.icon", self.cli("ls", "a.", "--mime", "image/png")[1])
        self.assertIn("🫙", self.cli("ls", "--mime", "text/markdown")[1])
        out = self.dir / "out.png"
        self.assertEqual(self.cli("get", "a.icon", "--out", str(out))[0], 0)
        self.assertEqual(out.read_bytes(), PNG)
        self.assertIn("✍️", self.cli("sync", "a.icon", "--cache", str(self.cache))[1])
        self.assertIn("🗑 a.icon", self.cli("drop", "a.icon")[1])
        self.assertIn("🫙", self.cli("ls")[1])

    def test_cli_errors_are_one_line_and_exit_1(self):
        code, _, err = self.cli("get", "nope", "--out", str(self.dir / "x"))
        self.assertEqual((code, err.count("\n")), (1, 1))
        self.assertTrue(err.startswith("❌"))

    def test_python_entry_is_cccc_without_an_alias(self):
        import tomllib

        with (ROOT / "pyproject.toml").open("rb") as handle:
            config = tomllib.load(handle)
        self.assertEqual(ccr.__name__, "cccc")
        self.assertEqual(Path(ccr.__file__).resolve(), ROOT / "cccc.py")
        self.assertFalse((ROOT / "cacherecycle.py").exists())
        self.assertEqual(config["project"]["name"], "cacherecycle")
        self.assertEqual(config["project"]["scripts"], {"cacherecycle": "cccc:main"})
        self.assertEqual(config["tool"]["setuptools"]["py-modules"], ["cccc"])

    def test_cli_runs_without_site_packages(self):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        done = run_cli(ROOT / "cccc.py", "--store", str(self.store), "ls",
                       python_options=("-S",), env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("🫙", done.stdout)


class SpellTests(Base):
    # 📜 PySaiyanWeBoo's spell_text gives these (its page saves): the same bytes and kinds must give the same spell here
    PSWB = {(b"", 64): "ぼぼび", (b"", 128): "ZZK", (b"", 4096): "昊拆", (b"\0", 64): "づみああ", (b"\0", 128): "あづべけ",
            (b"\0", 4096): "そ蒲追", (b"Hello, spell!", 64): "ぶげせけは ぬざがふじごむ へぢいよふ\nきごめ",
            (b"Hello, spell!", 128): "ゆはぎクレ びヒむでミすノ レごイQT\nヨ", (b"Hello, spell!", 4096): "笹叔践愴完 検枢偬竿爽追",
            (bytes(range(0, 256, 7)), 4096): "あ荘俺亊去 央糠酔周慾蹟R 脹順蝿殆冒\n摧憐獅哈瓶 嶽恟擂休追"}

    def test_the_three_kinds_write_what_pysaiyanweboo_writes_and_read_back(self):
        for (data, kinds), text in self.PSWB.items():
            self.assertEqual(ccr.spell(data, kinds), text)
            self.assertEqual(ccr.unspell(text, kinds), data)
        hiragana, kana, kanji = (ccr.spell_alphabet(k) for k in (64, 128, 4096))
        self.assertTrue(kanji.startswith(kana) and kana.startswith(hiragana) and len(set(kanji)) == 4096)
        self.assertTrue(all("ぁ" <= c <= "ゖ" for c in hiragana) and kana.endswith("ABCDEFGHIJKLMNOPQRSTUVWXYZ"))

    def test_any_alphabet_of_a_power_of_two_round_trips_any_bytes(self):
        kanji = ccr.spell_alphabet(4096)
        alphabets = ["01", "ACGT", "🐉🍠🧬💎🌊🔥⭐🍀", kanji[:256], "".join(map(chr, range(0x4E00, 0x4E00 + 8192)))]   # 8192: 13 bits
        for alphabet in alphabets:
            for data in (b"", b"\0", b"\0\0\0", os.urandom(1), os.urandom(97), os.urandom(4099)):
                text = ccr.spell(data, alphabet)
                self.assertTrue(set(text) <= set(alphabet) | {" ", "\n"}, alphabet[:4])
                self.assertEqual(ccr.unspell(text, alphabet), data)
                self.assertEqual(ccr.unspell(ccr.spell(data, alphabet, wrap=False), alphabet), data)
        self.assertEqual(len(ccr.spell(bytes(12), 4096, wrap=False)), 10)      # 🔤 12 bytes: 10 kanji, base64 needs 16

    def test_explicit_symbol_widths_and_binary_cache_are_independent(self):
        import unicodedata
        # Select distinct, NFC-stable assigned CJK code points; no new
        # implicit alphabet or assumption that every Unicode code point works.
        large = []
        for cp in (*range(0x3400, 0xA000), *range(0x20000, 0x2EBF0)):
            c = chr(cp)
            if unicodedata.category(c) == "Lo" and unicodedata.normalize("NFC", c) == c:
                large.append(c)
                if len(large) == 65536:
                    break
        self.assertEqual(len(large), 65536)
        large = "".join(large)
        raw = bytes(range(256))
        alphabets = {width: large[:1 << width] for width in range(1, 17)}
        alphabets[4] = "0123456789ABCDEF"
        alphabets[6] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
        cache = ccr.BinaryCache(self.dir / "width-cache")
        import hashlib
        for width, alphabet in alphabets.items():
            with self.subTest(width=width):
                for data in (b"", b"\x00", raw):
                    encoded = ccr.spell(data, alphabet, wrap=False)
                    # Six-bit spells retain the existing CRC-first format.
                    bit_count = 8 * (len(data) + 2) + (0 if width == 6 else 1)
                    self.assertEqual(len(encoded), (bit_count + width - 1) // width)
                    self.assertEqual(ccr.unspell(encoded, alphabet), data)
                encoded_bytes = ccr.spell(raw, alphabet, wrap=False).encode("utf-8")
                key = hashlib.sha256(encoded_bytes).hexdigest()
                cache[key] = encoded_bytes
                self.assertEqual(cache[key], encoded_bytes)
                self.assertEqual(ccr.unspell(cache[key].decode("utf-8"), alphabet), raw)
        key = hashlib.sha256(raw).hexdigest()
        cache[key] = raw
        self.assertEqual(cache[key], raw)

    def test_a_wrong_character_a_swap_a_cut_or_another_alphabet_is_caught(self):
        for kinds in (64, 128):
            text = ccr.spell(b"one ring", kinds, wrap=False)
            chars = ccr.spell_alphabet(kinds)
            for i in range(len(text)):
                wrong = text[:i] + chars[(chars.index(text[i]) + 1) % kinds] + text[i + 1:]
                with self.assertRaisesRegex(ValueError, "じゅもんが ちがいます"):
                    ccr.unspell(wrong, kinds)
                if i + 1 < len(text) and text[i] != text[i + 1]:
                    with self.assertRaises(ValueError):
                        ccr.unspell(text[:i] + text[i + 1] + text[i] + text[i + 2:], kinds)
            with self.assertRaises(ValueError):
                ccr.unspell(text[:-1], kinds)
        with self.assertRaises(ValueError):
            ccr.unspell(ccr.spell(b"one ring", 128), ccr.spell_alphabet(128)[::-1])   # 🔀 another order: another alphabet
        with self.assertRaises(ValueError):
            ccr.unspell("ぼぼ💎", 64)

    def test_digits_for_a_qr_code_round_trip_and_refuse_every_wrong_digit(self):
        # 🔳 7 bytes are 17 digits: a QR code's digit mode takes 10 bits for three, so 98.8% of its room is bytes
        self.assertEqual((ccr.spell(b"", 10), ccr.spell(b"\0" * 5, 10)), ("65535", "00000000000004364"))
        for size in (*range(16), 97, 2872):
            data = os.urandom(size)
            text = ccr.spell(data, 10)
            self.assertRegex(text, r"\A[0-9]+\Z")
            self.assertEqual(len(text), (size + 2) // 7 * 17 + (0, 3, 5, 8, 10, 13, 15)[(size + 2) % 7])
            self.assertEqual(ccr.unspell(text[:9] + " \n" + text[9:], 10), data)
        text = ccr.spell(b"one ring", 10)
        for i, digit in enumerate(text):
            with self.assertRaisesRegex(ValueError, "じゅもんが ちがいます"):
                ccr.unspell(text[:i] + str((int(digit) + 1) % 10) + text[i + 1:], 10)
        for wrong in ("", "0", text[:-1], text + "1", "9" * 17, "１２３", "-1", "6553x", ccr.spell(b"one ring", 64)):
            with self.assertRaisesRegex(ValueError, "じゅもんが ちがいます"):
                ccr.unspell(wrong, 10)

    def test_explicit_decimal_v2_checks_every_single_digit_without_changing_legacy(self):
        # The legacy decimal representation has real CRC-16 collisions, not
        # merely a hypothetical one. Existing explicit legacy reads are kept.
        original = bytes.fromhex("932c2bc0973e0fe95afff55e6b58803e7ba907b2")
        changed = bytes.fromhex("932c2bc0973e0fe8a519d469eb58803e7ba907b2")
        legacy = "414253880028195996568372495334895236097497856717431102"
        corrupt = "414253880028195996548372495334895236097497856717431102"
        self.assertEqual(ccr.spell(original, 10), legacy)
        self.assertEqual(ccr.unspell(legacy, 10), original)
        self.assertEqual(ccr.unspell(corrupt, 10), changed)
        self.assertNotEqual(original, changed)
        mode = "decimal-v2"
        self.assertEqual(ccr.spell(b"", mode), "v2:6:655354")
        # Each row and column is bijective, and a state is its own check
        # digit. Consequently one changed digit cannot return to state zero,
        # even for an arbitrarily long payload. Count separately detects
        # insertions and deletions, including removal of just the check digit.
        table = ccr._DAMM
        self.assertEqual(len(table), 10)
        for i, row in enumerate(table):
            self.assertEqual(set(row), set("0123456789"))
            self.assertEqual(int(row[i]), 0)
        for col in zip(*table):
            self.assertEqual(set(col), set("0123456789"))
        for state in range(10):
            for a in range(10):
                for b in range(10):
                    if a != b:
                        self.assertNotEqual(table[int(table[state][a])][b], table[int(table[state][b])][a])
        raws = [bytes((j * 47 + size * 13) % 256 for j in range(size)) for size in range(34)]
        raws += [original, changed, bytes(255), bytes(500), bytes(2900)]
        for raw in raws:
            old = ccr.spell(raw, 10)
            text = ccr.spell(raw, mode)
            prefix, digits = text.rsplit(":", 1)
            self.assertEqual(prefix, f"v2:{len(digits)}")
            self.assertEqual(digits[:-1], old)
            self.assertEqual(ccr.unspell(text, mode), raw)
            self.assertEqual(ccr.unspell(" \t" + text + "\r\n\u3000", mode), raw)
            self.assertEqual(ccr.unspell(old, 10), raw)
            # Exhaust every digit and every possible one-digit replacement
            # for the small payloads; select boundary/midpoint for large ones.
            positions = range(len(text)) if len(raw) <= 34 else (0, 1, 2, 3, 4, 5, len(text)//2, len(text)-1)
            for i in positions:
                if text[i] in "0123456789":
                    for digit in "0123456789":
                        if digit != text[i]:
                            with self.assertRaisesRegex(ValueError, "^じゅもんが ちがいます$"):
                                ccr.unspell(text[:i] + digit + text[i+1:], mode)
                with self.assertRaisesRegex(ValueError, "^じゅもんが ちがいます$"):
                    ccr.unspell(text[:i] + text[i+1:], mode)
                for digit in "0123456789":
                    with self.assertRaisesRegex(ValueError, "^じゅもんが ちがいます$"):
                        ccr.unspell(text[:i] + digit + text[i:], mode)
            for wrong in (old, text[:-1], text + "0", text.replace("v2:", "v3:", 1)):
                with self.assertRaisesRegex(ValueError, "^じゅもんが ちがいます$"):
                    ccr.unspell(wrong, mode)
            with self.assertRaisesRegex(ValueError, "^じゅもんが ちがいます$"):
                ccr.unspell(text, 10)
        for wrong in ("v2:0:0", "v2:01:0", "v2:1:0", "v2:5:123４５", "v2:6:123456\u2028",
                      "v2:999999999999999999:123", "v2:6:123 456", None, ""):
            with self.assertRaisesRegex(ValueError, "^じゅもんが ちがいます$"):
                ccr.unspell(wrong, mode)
        code, out, _ = self.cli("spell", "--file", str(self.file("v2.bin", original)), "--alphabet", mode)
        self.assertEqual((code, out), (0, ccr.spell(original, mode) + "\n"))
        file = self.file("v2.spell", out.encode())
        code, _, _ = self.cli("unspell", str(file), "--alphabet", mode, "--out", str(self.dir / "v2-back.bin"))
        self.assertEqual((code, (self.dir / "v2-back.bin").read_bytes()), (0, original))

    def test_spaces_never_count_and_the_spell_of_64_reads_katakana_as_hiragana(self):
        text = ccr.spell(b"Hello, spell!", 64)
        self.assertEqual([len(part) for part in text.splitlines()[0].split(" ")], [5, 7, 5])
        typed = "".join(chr(ord(c) + 96) if "ぁ" <= c <= "ゖ" else c for c in text).replace("\n", "\u3000 \t")
        self.assertEqual(ccr.unspell(typed, 64), b"Hello, spell!")

    def test_an_alphabet_is_a_power_of_two_of_distinct_plain_characters(self):
        for alphabet, says in [("abc", "power of two"), ("a" * 4, "twice"), ("ab c", "a space"),
                               ("ab\u0301c", "a mark"), ("ab\ufe0fc", "a mark"), ("ab\u212bc", "NFC"), ("ab\x07c", "a control"),
                               (ccr.spell_alphabet(4096) * 32, "power of two"), (7, "64, 128 or 4096")]:
            with self.assertRaisesRegex(ValueError, says):
                ccr.spell(b"x", alphabet)

    def test_the_cli_spells_a_file_or_an_asset_and_unspells_it(self):
        ccr.put(self.file("icon.png"), "Demo.icon", store=self.store)
        code, out, _ = self.cli("spell", "--spec", "Demo.icon", "--kinds", "4096")
        self.assertEqual((code, out), (0, ccr.spell(PNG, 4096) + "\n"))
        spelled = self.file("icon.spell", out.encode())
        code, out, _ = self.cli("unspell", str(spelled), "--kinds", "4096", "--out", str(self.dir / "back.png"))
        self.assertEqual((code, (self.dir / "back.png").read_bytes()), (0, PNG))
        code, out, _ = self.cli("spell", "--file", str(self.file("a.json", b'{"a":1}')), "--alphabet", "ACGT", "--one-line")
        self.assertEqual((code, ccr.unspell(out, "ACGT")), (0, b'{"a":1}'))
        self.assertNotIn(" ", out.strip())
        code, _, err = self.cli("unspell", str(self.file("bad.spell", "ぼぼ".encode())), "--out", "-")
        self.assertEqual(code, 1)
        self.assertIn("じゅもんが ちがいます", err)




class SharedJUnitHandoffTests(unittest.TestCase):
    def test_native_junit_runs_each_suite_once_and_forwards_all_failures(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        linux = workflow.split("\n  python-result-parity:\n", 1)[1].split("\n  actionlint:\n", 1)[0]
        test = workflow.split("\n  test:\n", 1)[1].split("\n  failure-identity:\n", 1)[0]
        nano = "uv run --no-project --managed-python --python 3.12 --with pytest==9.1.1 -- python -m pytest -q ci/tests/test_nano_apt.py --junitxml=reports/nano-apt-py3.12.xml"
        suite = "uv run --no-project --python \"${{ matrix.python == '3.x' && '3' || matrix.python }}\" --with pytest==9.1.1 python -m pytest -q tests --junitxml=reports/junit.xml"
        for body, stdlib, cmd, artifact, paths in (
            (linux, "uv run --no-project --managed-python --python 3.12 -- python -I -S ci/nano_apt.py --help", nano, "junit-linux-lanes",
             ("reports/nano-apt-py3.12.xml", "reports/nano-apt-py3.15.xml", "reports/node-junit.xml")),
            (test, "python -I -S cccc.py --help", suite, "junit-${{ matrix.os }}-py${{ matrix.python }}", ("reports/junit.xml",)),
        ):
            with self.subTest(artifact=artifact):
                for expected in (stdlib, cmd, "if: ${{ !cancelled() }}", f"name: {artifact}",
                                 "if-no-files-found: error", "retention-days: 14", *paths):
                    self.assertIn(expected, body)
                self.assertNotIn("continue-on-error: true", body)
                self.assertNotIn("unittest discover", body)
                self.assertEqual(body.count(cmd), 1)
        for python in ("3.12", "3.15"):  # each nano_apt lane runs even when another failed
            self.assertIn(f"run: uv run --no-project --managed-python --python {python} -- python -I -S ci/nano_apt.py --help", linux)
            self.assertIn(f"--junitxml=reports/nano-apt-py{python}.xml", linux)
        self.assertNotIn("UV_PYTHON_PREFERENCE", linux)  # the comparison composite passes --managed-python itself
        collector = workflow.split("\n  failure-identity:\n", 1)[1].split("\n  follow-main:\n", 1)[0]
        for expected in ("needs: [python-result-parity, actionlint, test]",
                         "if: ${{ !cancelled() && (github.event.schedule != '49 0-19,21-23 * * *' || contains(needs.*.result, 'failure')) }}",
                         "producer-failed: ${{ contains(needs.*.result, 'failure') }}", "commit-sha: ${{ github.sha }}",
                         "reusable-junit-identity.yml@main", "contents: read", "actions: read"):
            self.assertIn(expected, collector)
        for report in ("nano-apt-py3.12.xml", "nano-apt-py3.15.xml", "node-junit.xml"):
            self.assertEqual(collector.count(f"junit-linux-lanes/{report}"), 2)  # daily and push/PR lists
        for os_name in ("ubuntu-latest", "windows-latest", "macos-latest"):
            self.assertIn(f"junit-{os_name}-py3.x/junit.xml", collector)
        self.assertNotIn(": write", collector)

    def _assert_sentinel_gate(self, job):
        # 🐺 Err-o-RoadRunner watches the Linux suite run; 🎭 NagoyAction gates the declared propositions on its observation.
        deps, facts = ".test-deps/sentinel", "reports/sentinel/sentinel-facts.json"
        suite = "uv run --no-project --python \"${{ matrix.python == '3.x' && '3' || matrix.python }}\" --with pytest==9.1.1 python -m pytest -q tests --junitxml=reports/junit.xml"
        linux = "        if: matrix.os == 'ubuntu-latest'"
        observed = "        if: ${{ !cancelled() && hashFiles('reports/sentinel/sentinel-facts.json') != '' }}"
        steps = job.split("\n      - ")
        run = next(i for i, step in enumerate(steps) if "          " + suite in step.splitlines())
        folded = lambda step: " ".join(line.strip() for line in step.split("        run: >-\n", 1)[1].splitlines() if line.startswith("          "))
        self.assertEqual(folded(steps[run]), (  # default --exit-mode child: the step's exit code is pytest's; other systems run it bare
            "${{ matrix.os == 'ubuntu-latest' && '"
            f"python -S {deps}/erroroadrunner/erroroadrunner.py run --timeout 180 --summary"
            f" --junit reports/junit.xml --report-json reports/sentinel/sentinel.json --facts-json {facts}"
            ' --require "finishes=timed_out == false" --require "not_hung=hung == false"'
            ' --expect "keeps_talking=longest_silence_seconds < 60" --'
            f"' || '' }}}} {suite}"))
        # 🧩 The parent's shared action fetches the five providers from main, runs role-report and keeps the observation
        # (its contents are pinned by the parent's tests); here: where it is called, with which inputs, under which condition.
        shared = "        uses: myon-bioinformatics/myon-bioinformatics/.github/actions/sentinel@main"
        declared = lambda step: [line for line in step.splitlines() if not line.startswith("      #")]
        self.assertEqual(declared(steps[run - 1]), [  # before the wrapped suite, Linux only
            "name: Fetch the sentinel and its gate providers", linux, shared,
            "        with:", "          stage: fetch", f"          path: {deps}"])
        self.assertEqual(declared(steps[run + 1]), [  # no continue-on-error: a failed proposition fails the job
            "name: Gate and preserve the suite observation", observed, shared,
            "        with:", "          stage: gate", f"          path: {deps}", "          observation: reports/sentinel",
            "          scope: ${{ github.run_id }}/attempt-${{ github.run_attempt }}/${{ matrix.os }}-py${{ matrix.python }}",
            # Not junit-*: the collector's expected reports and artifact pattern stay exact.
            "          artifact: sentinel-${{ matrix.os }}-py${{ matrix.python }}"])
        self.assertEqual(job.count(shared), 2)
        self.assertNotIn(f"path: {deps}/", job)  # no provider is fetched beside the shared action

    def test_linux_suite_runs_under_the_sentinel_and_its_propositions_gate_the_job(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        job = workflow.split("\n  test:\n", 1)[1].split("\n  failure-identity:\n", 1)[0]
        self._assert_sentinel_gate(job)
        self.assertIn("    timeout-minutes: 5\n", job)
        self.assertIn('artifact-pattern: "junit-*"', workflow)
        gate_if = ("      - name: Gate and preserve the suite observation\n"
                   "        if: ${{ !cancelled() && hashFiles('reports/sentinel/sentinel-facts.json') != '' }}")
        fetch = "          stage: fetch\n          path: .test-deps/sentinel\n"
        for old, new in (
                (' --require "not_hung=hung == false"', ""),
                ("run --timeout 180 --summary", "run --timeout 180 --summary --exit-mode signal"),
                (gate_if, gate_if + "\n        continue-on-error: true"),
                (gate_if, gate_if.replace("!cancelled() && ", "")),
                ("observation: reports/sentinel\n", "observation: reports/other\n"),
                ("artifact: sentinel-${{ matrix.os }}", "artifact: junit-sentinel-${{ matrix.os }}"),
                ("/${{ matrix.os }}-py${{ matrix.python }}\n          artifact:", "\n          artifact:"),
                (fetch, "          stage: fetch\n          path: .test-deps/other\n"),
                (fetch + "      - name: Run product tests with native JUnit", fetch + "      - name: Other\n        run: true\n      - name: Run product tests with native JUnit"),
                ("        if: matrix.os == 'ubuntu-latest'\n        uses: myon-bioinformatics/myon-bioinformatics/.github/actions/sentinel@main",
                 "        uses: myon-bioinformatics/myon-bioinformatics/.github/actions/sentinel@main"),
                ("-q tests --junitxml=reports/junit.xml\n", "-q tests --junitxml=reports/junit.xml || true\n"),
                ("matrix.os == 'ubuntu-latest' && 'python -S", "matrix.os != 'macos-latest' && 'python -S"),
                ("actions/sentinel@main\n        with:\n          stage: gate", "actions/sentinel@v1\n        with:\n          stage: gate"),
                ("actions/sentinel@main\n        with:\n          stage: fetch", "actions/sentinel@v1\n        with:\n          stage: fetch")):
            with self.subTest(broken=new or old):
                mutated = job.replace(old, new)
                self.assertNotEqual(job, mutated)
                with self.assertRaises((AssertionError, StopIteration)):
                    self._assert_sentinel_gate(mutated)

    def test_parity_has_only_the_automatic_ci_entry(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        parity = workflow.split("\n  python-result-parity:\n", 1)[1].split("\n  actionlint:\n", 1)[0]
        self.assertIn("if: github.event.schedule != '49 0-19,21-23 * * *'", parity)
        self.assertNotIn("workflow_dispatch", workflow)
        self.assertIn('candidate-versions: "3.12"', parity)
        self.assertIn("compare-python-results@main", parity)

    def test_push_skips_only_the_ledger_that_no_job_reads(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        triggers = workflow.split("\non:\n", 1)[1].split("\npermissions:\n", 1)[0]
        push = triggers.split("\n  push:\n", 1)[1].split("\n  pull_request:\n", 1)[0]
        ignored = [line.split('"')[1] for line in push.split("    paths-ignore:\n", 1)[1].splitlines()]
        self.assertEqual(ignored, ["docs/ci-refactor-ledger.md"])  # a wider filter would hide real changes from CI
        self.assertTrue((ROOT / ignored[0]).is_file())
        self.assertEqual(triggers.count("paths"), 1)  # pull requests and schedules stay unfiltered
        for source in [ROOT / "cccc.py", ROOT / "pyproject.toml", ROOT / ".github/workflows/pages.yml",
                       *sorted((ROOT / "ci").rglob("*.py")), *sorted((ROOT / "cccclib").rglob("*.py")),
                       *(p for p in sorted((ROOT / "tests").iterdir()) if p.is_file() and p != Path(__file__).resolve())]:
            self.assertNotIn("ci-refactor-ledger", source.read_text(encoding="utf-8"), source.name)

    def test_node_smoke_is_a_real_test_and_strict_rfp_is_enabled(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("enforce-rfp: true", workflow)
        self.assertNotIn("node -e", workflow)
        node = workflow.split("\n  python-result-parity:\n", 1)[1].split("\n  actionlint:\n", 1)[0]
        self.assertIn('run: node --test --test-reporter=spec --test-reporter-destination=stdout --test-reporter=junit --test-reporter-destination=reports/node-junit.xml tests/test_py_launch.cjs', node)
        self.assertIn("sparse-checkout: tools/py_launch.cjs", node)
        self.assertNotIn("\n  node:\n", workflow)
        self.assertTrue((ROOT / "tests/test_py_launch.cjs").is_file())


if __name__ == "__main__":
    unittest.main()
