import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import struct
import zlib
from unittest.mock import patch

import cccc as cccc
from cccc import (
    BinaryCache, IntegrityError, archive_read_many, archive_write,
    measure_binary_cache,
)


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

    def test_checkpoint_observation_survives_declared_source_relocation(self):
        import sys
        from vendor.cli_args import Command, load_vendored, run_command_bytes

        root = Path(__file__).resolve().parents[1]
        probe = load_vendored("cccc_checkpoint_relocation_xprobe", root / "vendor/xprobe.py")
        source = root / "cccc.py"
        original = source.read_bytes()
        # Keep the public API, independent receipt, and on-disk CCZ format fixed.
        # A single execution supplies all the checkpoint observations.
        script = """
import hashlib
import json
from pathlib import Path
import runpy
import sys

source = Path(sys.argv[1])
api = runpy.run_path(str(source), run_name=source.stem)
cache = api["BinaryCache"](Path("cache"), max_bytes=64)
error = api["IntegrityError"]
key = hashlib.sha256(b"declared checkpoint").hexdigest()
data = b"expected output"
digest = hashlib.sha256(data).hexdigest()
def restore():
    return cache.restore_verified(key, sha256=digest, size=len(data))
try:
    restore()
except KeyError:
    missing_rejected = True
else:
    raise AssertionError("missing checkpoint accepted")
cache[key] = data
assert restore() == data
path = Path("cache") / (key + ".ccz")
frame = path.read_bytes()
cache[key] = b"altered! output"
replacement = path.read_bytes()
try:
    restore()
except error:
    assert path.read_bytes() == replacement
else:
    raise AssertionError("same-key replacement accepted")
path.write_bytes(frame[:-1])
try:
    restore()
except error:
    assert path.read_bytes() == frame[:-1]
else:
    raise AssertionError("truncated frame accepted")
path.write_bytes(frame)
assert restore() == data
assert path.read_bytes() == frame
print(json.dumps({"missing_rejected": missing_rejected,
                  "replacement_rejected": True, "truncation_rejected": True,
                  "restored_sha256": digest,
                  "frame_sha256": hashlib.sha256(frame).hexdigest()},
                 sort_keys=True))
"""
        cases = (
            ("placement", {}),
            ("placement-and-private-name", {
                "python_renames": {"cccc.py": {"_write_cache": "_write_cache_probe"}}}),
        )
        observations = []

        def observe(workspace, placements):
            cwd = workspace / "isolated-cwd"
            cwd.mkdir()
            env = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR")
                   if name in os.environ}
            env.update({name: str(cwd) for name in ("TMP", "TEMP", "TMPDIR")})
            result = run_command_bytes(
                Command((sys.executable, "-I", "-S", "-B", "-c", script,
                         str(placements["cccc.py"]))),
                cwd=cwd, env=env, timeout=20, max_output_bytes=16384)
            observations.append(json.loads(result.stdout))
            return result.stdout

        reports = probe.relocation_probe_batch(
            root, [{"files": {"cccc.py": "moved/renamed_cache.py"}, **options}
                   for _, options in cases], observe=observe)
        self.assertEqual(len(reports), len(cases))
        self.assertEqual([report["baseline_reused"] for report in reports], [False, True])
        self.assertEqual(len(observations), 3)
        for observation in observations:
            self.assertEqual(observation, observations[0])
            self.assertEqual(observation["restored_sha256"],
                             hashlib.sha256(b"expected output").hexdigest())
            for field in ("missing_rejected", "replacement_rejected", "truncation_rejected"):
                self.assertIs(observation[field], True)
        for (label, options), report in zip(cases, reports, strict=True):
            with self.subTest(case=label):
                self.assertEqual(report["status"], "pass", report)
                self.assertTrue(report["candidate_attempted"], report)
                self.assertEqual(report["baseline_sha256"], report["relocated_sha256"])
                self.assertEqual(report["mutation_plan"]["relative_paths_changed"], 1)
                self.assertEqual(report["mutation_plan"]["contents_changed"], int(bool(options)))
        self.assertEqual(source.read_bytes(), original)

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

    def test_measure_candidate_restores_each_unique_payload_only_once(self):
        a = b"saved observation" * 1024
        b = b"other observation" * 512
        parts = {str(i): memoryview(a).tobytes() for i in range(32)}
        parts["other"] = b
        original = BinaryCache.restore_verified
        with patch.object(BinaryCache, "restore_verified", autospec=True,
                          side_effect=original) as restore:
            measured = measure_binary_cache(parts, receipt=b"trusted receipt")
        self.assertEqual(restore.call_count, 2)
        self.assertEqual({call.kwargs["sha256"] for call in restore.call_args_list},
                         {hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest()})
        self.assertEqual(measured["unique_files"], 2)
        self.assertEqual(measured["logical_bytes"],
                         32 * len(a) + len(b) + len(b"trusted receipt"))
        for role in map(str, range(32)):
            self.assertEqual(measured["parts"][role], measured["parts"]["0"])
        self.assertEqual(measured["ccz_bytes"],
                         measured["parts"]["0"]["ccz_bytes"] +
                         measured["parts"]["other"]["ccz_bytes"])

    def test_measure_candidate_rejects_same_digest_with_different_bytes(self):
        first, other = b"original", b"modified"
        real_sha256 = hashlib.sha256

        def collision(data=b""):
            return real_sha256(first if data == other else data)

        # Force a collision only in content-address lookup. The first actual
        # write and verified restore still use the real streaming SHA-256.
        with patch.object(cccc.hashlib, "sha256", side_effect=collision):
            with self.assertRaisesRegex(IntegrityError, "roundtrip mismatch"):
                measure_binary_cache({"first": first, "different": other})

    def test_measure_candidate_rejects_mismatched_first_restore(self):
        with patch.object(BinaryCache, "restore_verified", return_value=b"bad"):
            with self.assertRaisesRegex(IntegrityError, "roundtrip mismatch"):
                measure_binary_cache({"a": b"abc", "b": b"abc"})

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


# Real upstream JSON corpora at main (not synthetic compressibility examples or a
# production vendor dependency); the inventory is what the checkout holds.


class RepositoryJsonBundleTests(unittest.TestCase):
    def test_repository_json_bundle_exact_roundtrip(self):
        self._verify_corpus(
            repository="myon-bioinformatics/TopOntoLogy", source_directory="tests/expected",
            checkout_env="CCCC_JSON_CORPUS_ROOT",
            report_env="CCCC_JSON_CORPUS_REPORT_DIR", expect_savings=True,
        )

    def test_ontautology_json_bundle_exact_roundtrip(self):
        self._verify_corpus(
            repository="myon-bioinformatics/OnTautoLogy", source_directory="examples",
            checkout_env="CCCC_ONTAUTOLOGY_CORPUS_ROOT",
            report_env="CCCC_ONTAUTOLOGY_CORPUS_REPORT_DIR", expect_savings=False,
        )

    def test_eorr_181_bundle_exact_roundtrip(self):
        self._verify_corpus(
            repository="myon-bioinformatics/Err-o-RoadRunner",
            source_directory="tests/fixtures/junit_corpus",
            checkout_env="CCCC_EORR_CORPUS_ROOT",
            report_env="CCCC_EORR_CORPUS_REPORT_DIR", expect_savings=False,
            harvest_base="7afa27ec65ff26ff4420a7b91dcc56bd3cddbcf3",
            expected_commit="0eff64b2050c38221cbe391f04850c4f1c1b722d",
        )

    def test_eorr_full_bundle_exact_roundtrip(self):
        self._verify_corpus(
            repository="myon-bioinformatics/Err-o-RoadRunner",
            source_directory="tests/fixtures/junit_corpus",
            checkout_env="CCCC_EORR_CORPUS_ROOT",
            report_env="CCCC_EORR_FULL_REPORT_DIR", expect_savings=False,
            expected_commit="140f57e9cbf180183911c50951a09a456722a682", full_corpus=True,
        )

    def _verify_corpus(self, *, repository, source_directory, checkout_env, report_env,
                       expect_savings, harvest_base=None, expected_commit=None,
                       full_corpus=False):
        checkout = os.environ.get(checkout_env)
        if not checkout:
            self.skipTest(f"set {checkout_env} to a {repository} checkout (main)")
        commit = subprocess.run(["git", "-C", checkout, "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
        self.assertRegex(commit, r"^[0-9a-f]{40}$")
        source = Path(checkout) / source_directory
        inventory = sorted(p.name for p in source.glob("*.json"))
        source_metadata, expected_xml = {}, {}
        schema_prefix = "cccc-repository-json"
        if expected_commit is not None and full_corpus:
            self.assertEqual(commit, expected_commit)
        if harvest_base is not None:
            # The full snapshot checkout also contains the earlier import.
            commit = expected_commit
            source = Path(checkout) / source_directory
            self.assertEqual(
                subprocess.run(["git", "-C", checkout, "rev-parse",
                                f"{commit}:{source_directory}"],
                               capture_output=True, text=True, check=True).stdout.strip(),
                subprocess.run(["git", "-C", checkout, "rev-parse",
                                f"HEAD:{source_directory}"],
                               capture_output=True, text=True, check=True).stdout.strip())
            before_bytes = subprocess.run(
                ["git", "-C", checkout, "show",
                 f"{harvest_base}:{source_directory}/manifest.json"],
                capture_output=True, check=True).stdout
            after_bytes = (source / "manifest.json").read_bytes()
            before_rows, after_rows = json.loads(before_bytes), json.loads(after_bytes)
            before = {row["id"]: row for row in before_rows}
            after = {row["id"]: row for row in after_rows}
            self.assertEqual((len(before_rows), len(before)), (1375, 1375))
            self.assertEqual((len(after_rows), len(after)), (1463, 1463))
            self.assertEqual({ident: after[ident] for ident in before}, before)
            additions = [row for ident, row in after.items() if ident not in before]
            self.assertEqual(len(additions), 88)
            expected_changes = {f"{source_directory}/manifest.json": "M"}
            inventory = ["manifest.json"]
            for row in additions:
                ident = row["id"]
                self.assertNotIn("/", ident)
                self.assertNotIn("\\", ident)
                self.assertEqual(row["xml"], f"cases/{ident}.xml")
                self.assertEqual(row["golden"], f"golden/{ident}.out")
                expected_xml[row["xml"]] = row["sha256"]
                for name in (row["xml"], row["golden"]):
                    inventory.append(name)
                    expected_changes[f"{source_directory}/{name}"] = "A"
            self.assertEqual(len(set(inventory)), 177)
            self.assertEqual(len(set(expected_xml.values())), 88)
            changes = subprocess.run(
                ["git", "-C", checkout, "diff", "--no-renames", "--name-status",
                 "-z", harvest_base, commit, "--", source_directory],
                capture_output=True, check=True).stdout.decode("utf-8").rstrip("\0").split("\0")
            self.assertEqual(dict(zip(changes[1::2], changes[::2], strict=True)),
                             expected_changes)
            inventory.sort()
            schema_prefix = "cccc-repository-harvest"
            source_metadata = {
                "base_commit": harvest_base, "new_records": len(additions),
                "base_manifest_bytes": len(before_bytes),
                "source_manifest_bytes": len(after_bytes),
                "base_manifest_sha256": hashlib.sha256(before_bytes).hexdigest(),
                "source_manifest_sha256": hashlib.sha256(after_bytes).hexdigest(),
                "manifest_delta_bytes": len(after_bytes) - len(before_bytes),
            }
        self.assertTrue(inventory, source)
        tracked = {}
        listing = subprocess.run(
            ["git", "-C", checkout, "ls-tree", "-rz", commit, "--", source_directory],
            capture_output=True, check=True).stdout
        for item in listing.split(b"\0"):
            if item:
                meta, name = item.split(b"\t", 1)
                tracked[name.decode("utf-8")] = meta.decode("ascii").split()[2]
        if full_corpus:
            inventory = sorted(name.removeprefix(source_directory + "/")
                               for name in tracked)
            self.assertEqual(len(inventory), 2933)
            rows = json.loads((source / "manifest.json").read_bytes())
            self.assertEqual(len(rows), 1463)
            self.assertEqual(len({row["id"] for row in rows}), len(rows))
            for row in rows:
                self.assertIn(row["xml"], inventory)
                self.assertIn(row["golden"], inventory)
                if row.get("sha256"):
                    expected_xml[row["xml"]] = row["sha256"]
            self.assertIn("unavailable-evidence.json", inventory)
            schema_prefix = "cccc-repository-full-corpus"
            source_metadata = {"manifest_records": len(rows)}
        parts, entries = {}, []
        for name in inventory:
            path = source / name
            self.assertFalse(path.is_symlink())
            raw = path.read_bytes()
            size = len(raw)
            # Record the exact tracked blob, not a reserialized JSON value.
            blob = hashlib.sha1(
                b"blob " + str(size).encode("ascii") + b"\0" + raw,
                usedforsecurity=False).hexdigest()
            self.assertEqual(blob, tracked[f"{source_directory}/{name}"])
            if name.endswith(".json"):
                json.loads(raw)
            digest = hashlib.sha256(raw).hexdigest()
            if name in expected_xml:
                self.assertEqual(digest, expected_xml[name])
            parts[name] = raw
            entries.append({"name": name, "bytes": size,
                            "sha256": digest, "git_blob_sha": blob})
        expected_bytes = sum(map(len, parts.values()))
        if harvest_base is not None:
            source_metadata["added_fixture_bytes"] = expected_bytes - source_metadata["source_manifest_bytes"]
            source_metadata["repository_growth_bytes"] = expected_bytes - source_metadata["base_manifest_bytes"]

        def encode(receipt):
            return (json.dumps(receipt, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":")) + "\n").encode("utf-8")

        common = {"schema": f"{schema_prefix}-candidate/1",
                  "repository": repository, "commit": commit,
                  "source_directory": source_directory, "members": entries,
                  **source_metadata}
        raw_receipt = encode({**common, "storage": "raw"})
        per_file_receipt = encode({**common, "storage": "per-file-ccz"})
        per_file = measure_binary_cache(parts, receipt=per_file_receipt,
                                        max_bytes=128 * 1024 * 1024 if full_corpus else 16 * 1024 * 1024)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            inputs = root / "input"
            inputs.mkdir()
            for name, raw in parts.items():
                path = inputs / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            # Keep the deterministic TAR in memory; use the same canonical writer
            # as archive_pack without materializing an intermediate TAR file.
            with io.BytesIO() as output:
                archived = archive_write(inputs, output)
                tar_bytes = output.getvalue()
            self.assertEqual(archived["files"], len(parts))
            self.assertEqual(archived["bytes"], expected_bytes)
            tar_sha = hashlib.sha256(tar_bytes).hexdigest()
            cache = BinaryCache(root / "cache", max_bytes=128 * 1024 * 1024 if full_corpus else 16 * 1024 * 1024)
            cache[tar_sha] = tar_bytes
            candidate = root / "cache" / (tar_sha + ".ccz")
            compressed = candidate.read_bytes()
            file_receipt = {"name": candidate.name, "bytes": len(compressed),
                            "sha256": hashlib.sha256(compressed).hexdigest()}
            stored_receipt = {"stored_sha256": file_receipt["sha256"],
                              "stored_size": file_receipt["bytes"],
                              "max_stored_bytes": file_receipt["bytes"]}
            restored_tar = cache.restore_verified(
                tar_sha, sha256=tar_sha, size=len(tar_bytes), **stored_receipt)
            self.assertEqual(restored_tar, tar_bytes)
            records, restored = archive_read_many(restored_tar, parts, max_bytes=expected_bytes,
                                                  max_total_bytes=expected_bytes)
            self.assertEqual(sorted(records, key=lambda item: item["name"]),
                             sorted([{key: row[key] for key in ("name", "bytes", "sha256")}
                                     for row in entries], key=lambda item: item["name"]))
            self.assertEqual(restored, parts)
            for row in entries:
                self.assertEqual((source / row["name"]).read_bytes(), restored[row["name"]])

            # The same receipt is used for restoration and published evidence.
            # Reject wrong outer or inner identity and truncated streams; retain
            # the inner truncation regression even when outer evidence
            # has been deliberately updated to match the broken frame.
            with self.assertRaisesRegex(IntegrityError, "sha256 mismatch"):
                cache.restore_verified(tar_sha, sha256=tar_sha, size=len(tar_bytes),
                                       **{**stored_receipt, "stored_sha256": "0" * 64})
            with self.assertRaises(IntegrityError):
                cache.restore_verified(tar_sha, sha256="0" * 64, size=len(tar_bytes),
                                       **stored_receipt)
            with self.assertRaises(IntegrityError):
                cache.restore_verified(tar_sha, sha256=tar_sha, size=len(tar_bytes) + 1,
                                       **stored_receipt)
            # The logical total includes all unselected members.
            with self.assertRaisesRegex(IntegrityError, "max_total_bytes"):
                archive_read_many(restored_tar, (next(iter(parts)),), max_bytes=expected_bytes,
                                  max_total_bytes=expected_bytes - 1)
            truncated = compressed[:-1]
            candidate.write_bytes(truncated)
            with self.assertRaises(IntegrityError):
                cache.restore_verified(tar_sha, sha256=tar_sha, size=len(tar_bytes),
                                       **stored_receipt)
            with self.assertRaises(IntegrityError):
                cache.restore_verified(tar_sha, sha256=tar_sha, size=len(tar_bytes),
                                       stored_sha256=hashlib.sha256(truncated).hexdigest(),
                                       stored_size=len(truncated), max_stored_bytes=len(truncated))
            candidate.write_bytes(compressed)
            self.assertEqual(cache.restore_verified(tar_sha, sha256=tar_sha, size=len(tar_bytes),
                                                    **stored_receipt), tar_bytes)

            bundle_receipt = encode({**common, "storage": "single-tar-ccz",
                                     "archive": {"bytes": len(tar_bytes), "sha256": tar_sha},
                                     "file": file_receipt})
            raw_total = sum(map(len, parts.values())) + len(raw_receipt)
            bundle_total = len(compressed) + len(bundle_receipt)
            if expect_savings:
                self.assertLess(bundle_total, raw_total)
            report = {
                "schema": f"{schema_prefix}-measurement/1",
                "source_files": len(parts), "source_bytes": archived["bytes"],
                "repository": repository, "commit": commit, **source_metadata,
                "raw": {"files": len(parts) + 1, "payload_bytes": archived["bytes"],
                        "receipt_bytes": len(raw_receipt), "total_bytes": raw_total},
                "per_file_ccz": {"files": per_file["unique_files"] + 1,
                                 "payload_bytes": per_file["ccz_bytes"],
                                 "receipt_bytes": per_file["receipt_bytes"],
                                 "total_bytes": per_file["total_bytes"]},
                "single_tar_ccz": {"files": 2, "payload_bytes": len(compressed),
                                   "receipt_bytes": len(bundle_receipt),
                                   "total_bytes": bundle_total},
                "exact_roundtrip": True,
                "corruption_rejected": True,
                "research_report_excluded_from_storage_totals": True,
            }
            report["selected"] = min(("raw", "per_file_ccz", "single_tar_ccz"),
                                     key=lambda name: report[name]["total_bytes"])
            output = os.environ.get(report_env)
            if output:
                destination = Path(output)
                destination.mkdir(parents=True)
                shutil.copyfile(candidate, destination / candidate.name)
                (destination / "manifest.json").write_bytes(bundle_receipt)
                (destination / "measurement.json").write_bytes(encode(report))
            print(json.dumps(report, ensure_ascii=False, sort_keys=True))


class StoredReceiptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cache = BinaryCache(self.root, max_bytes=4096)
        self.data = b"expected checkpoint\n" * 100
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.key = hashlib.sha256(b"cache role").hexdigest()
        self.path = self.root / (self.key + ".ccz")
        header = struct.pack(">4s32sQ32s", b"CCZ1", bytes.fromhex(self.key),
                             len(self.data), bytes.fromhex(self.sha))
        self.frame = header + zlib.compress(self.data, level=6)
        self.alternate = header + zlib.compress(self.data, level=1)
        self.assertNotEqual(self.frame, self.alternate)
        self.path.write_bytes(self.frame)
        self.receipt = self.stored(self.frame)

    def stored(self, frame):
        return dict(stored_sha256=hashlib.sha256(frame).hexdigest(),
                    stored_size=len(frame), max_stored_bytes=len(frame))

    def restore(self, **receipt):
        return self.cache.restore_verified(self.key, sha256=self.sha,
                                           size=len(self.data), **receipt)

    def test_one_physical_read_and_existing_restore(self):
        original_open = Path.open
        reads = []
        def observe(path, mode="r", *args, **kwargs):
            if path == self.path and mode == "rb":
                reads.append(path)
            return original_open(path, mode, *args, **kwargs)
        with patch.object(Path, "open", observe), \
                patch.object(cccc, "verify_stream", wraps=cccc.verify_stream) as verify:
            self.assertEqual(self.restore(**self.receipt), self.data)
        self.assertEqual(reads, [self.path])
        self.assertEqual(verify.call_count, 1)
        self.assertEqual(self.restore(), self.data)
        self.assertEqual(self.cache[self.key], self.data)
        self.assertEqual(self.path.read_bytes(), self.frame)

    def test_different_valid_encoding_rejected(self):
        self.path.write_bytes(self.alternate)
        self.assertEqual(self.restore(), self.data)
        with self.assertRaises(IntegrityError):
            self.restore(**self.receipt)
        self.assertEqual(self.path.read_bytes(), self.alternate)
        self.assertEqual(self.restore(**self.stored(self.alternate)), self.data)

    def test_snapshot_survives_change_after_verification(self):
        verify, inflate = cccc.verify_stream, cccc.inflate_verified
        observed = []
        def mutate(source, **kwargs):
            result = verify(source, **kwargs)
            self.path.write_bytes(self.alternate)
            return result
        def observe(source, destination, **kwargs):
            position = source.tell()
            observed.append(hashlib.sha256(source.read()).hexdigest())
            source.seek(position)
            return inflate(source, destination, **kwargs)
        with patch.object(cccc, "verify_stream", side_effect=mutate), \
                patch.object(cccc, "inflate_verified", side_effect=observe):
            self.assertEqual(self.restore(**self.receipt), self.data)
        self.assertEqual(observed, [hashlib.sha256(self.frame[76:]).hexdigest()])
        self.assertEqual(self.path.read_bytes(), self.alternate)
        with self.assertRaises(IntegrityError):
            self.restore(**self.receipt)

    def test_partial_or_invalid_receipt(self):
        cases = ({"stored_sha256": self.receipt["stored_sha256"]},
                 {**self.receipt, "stored_sha256": None},
                 {**self.receipt, "stored_sha256": "bad"},
                 {**self.receipt, "stored_size": True},
                 {**self.receipt, "max_stored_bytes": -1})
        for receipt in cases:
            with self.subTest(receipt=receipt), self.assertRaises(ValueError):
                self.restore(**receipt)

    def test_limit_rejected_before_file_open(self):
        with patch.object(Path, "open", side_effect=AssertionError("file opened")):
            with self.assertRaisesRegex(IntegrityError, "max_stored_bytes"):
                self.restore(**{**self.receipt, "max_stored_bytes": len(self.frame)-1})
        with self.assertRaisesRegex(IntegrityError, "exceeds"):
            self.restore(**{**self.receipt, "stored_size": len(self.frame)-1})

    def test_outer_receipt_does_not_replace_inner_receipt(self):
        for kwargs in ({"sha256": "0"*64, "size": len(self.data)},
                       {"sha256": self.sha, "size": len(self.data)+1}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(IntegrityError, "checkpoint"):
                self.cache.restore_verified(self.key, **kwargs, **self.receipt)

    def test_valid_outer_receipt_cannot_authorize_broken_frame(self):
        for raw in (self.frame[:-1], self.frame+b"junk", b"CCZ1"):
            with self.subTest(length=len(raw)):
                self.path.write_bytes(raw)
                with self.assertRaises(IntegrityError):
                    self.restore(**self.stored(raw))
                self.assertEqual(self.path.read_bytes(), raw)

    def test_missing_entry_and_invalid_key(self):
        self.path.unlink()
        with self.assertRaises(KeyError):
            self.restore(**self.receipt)
        with self.assertRaises(ValueError):
            self.cache.restore_verified("../bad", sha256=self.sha, size=len(self.data), **self.receipt)


class CacheCLI(unittest.TestCase):
    def test_verified_roundtrip_no_overwrite_and_corruption(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.bin"
            payload = ("日本語" * 100).encode("utf-8")
            source.write_bytes(payload)
            cache = root / "cache"
            def cli(*args):
                return subprocess.run(
                    [sys.executable, "-I", "-S", str(Path(cccc.__file__).resolve()),
                     "cache", "--directory", str(cache), *map(str, args)],
                    capture_output=True, timeout=20)
            result = cli("put", source)
            self.assertEqual(result.returncode, 0, result.stderr)
            receipt = json.loads(result.stdout)
            digest = hashlib.sha256(payload).hexdigest()
            self.assertEqual(receipt, {"key": digest, "sha256": digest, "size": len(payload)})
            frame = cache / (digest + ".ccz")
            stamp = frame.stat().st_mtime_ns
            self.assertEqual(cli("put", source).returncode, 0)
            self.assertEqual(frame.stat().st_mtime_ns, stamp)
            args = ("get", digest, "--sha256", digest, "--size", len(payload))
            self.assertEqual(cli(*args, "--out", "-").stdout, payload)
            out = root / "restored.bin"
            self.assertEqual(cli(*args, "--out", out).returncode, 0)
            self.assertEqual(out.read_bytes(), payload)
            self.assertEqual(cli(*args, "--out", out).returncode, 1)
            self.assertEqual(out.read_bytes(), payload)
            bad = root / "bad.bin"
            self.assertEqual(cli("get", digest, "--sha256", "0" * 64,
                                 "--size", len(payload), "--out", bad).returncode, 1)
            self.assertFalse(bad.exists())
            frame.write_bytes(b"corrupt")
            self.assertEqual(cli(*args, "--out", bad).returncode, 1)
            self.assertFalse(bad.exists())
            self.assertEqual(cli("put", source).returncode, 1)
            self.assertEqual(frame.read_bytes(), b"corrupt")
            self.assertEqual(cli("--max-bytes", 1, "put", source).returncode, 1)
