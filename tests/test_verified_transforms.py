"""📦 Generic CCCC tar archiving (transferred from QueRyu): no extraction by path, stdlib only."""
import hashlib
import io
import json
import random
import tarfile
import tracemalloc
import subprocess
import sys
from pathlib import Path

import pytest

import cacherecycle as CCCC
from cacherecycle import IntegrityError


def test_archive_binary_round_trip_is_streamed(tmp_path):
    root = tmp_path / "input"
    (root / "nested").mkdir(parents=True)
    data = random.Random(108).randbytes(8 * 1024 * 1024)
    (root / "nested" / "genome.fasta").write_bytes(data)
    (root / "日本語.txt").write_bytes("可逆です".encode("utf-8"))
    tar = tmp_path / "sample.tar"

    tracemalloc.start()
    try:
        result = CCCC.archive_pack(root, tar)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert result["files"] == 2 and result["bytes"] == len(data) + len("可逆です".encode())
    assert peak < 6 * 1024 * 1024, f"archive pack retained too much Python heap: {peak}"
    with tar.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == result["sha256"]
    with tarfile.open(tar, "r:") as archive:
        members = archive.getmembers()
        assert {x.name for x in members} == {"nested/genome.fasta", "日本語.txt"}
        assert all(x.isfile() and x.mtime == 0 and x.mode == 0o644 for x in members)

    index = CCCC.archive_list(tar)
    assert {e["name"] for e in index} == {"nested/genome.fasta", "日本語.txt"}
    assert next(e for e in index if e["name"] == "nested/genome.fasta")["sha256"] == hashlib.sha256(data).hexdigest()
    out = tmp_path / "restored.fasta"
    copied = CCCC.archive_get(tar, "nested/genome.fasta", out,
                                sha256=hashlib.sha256(data).hexdigest(),
                                archive_sha256=result["sha256"])
    assert copied["bytes"] == len(data)
    assert out.read_bytes() == data


def test_archive_single_file_and_cli(tmp_path, capsys):
    original = tmp_path / "sample.txt"
    original.write_bytes(b"hello\n")
    tar = tmp_path / "files.tar"
    restored = tmp_path / "restored.txt"
    assert CCCC.main(["archive", "pack", str(original), "--out", str(tar)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "cccc-archive/1" and result["files"] == 1
    assert CCCC.main(["archive", "list", str(tar)]) == 0
    index = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert index == [{"name": original.name, "bytes": 6,
                      "sha256": hashlib.sha256(b"hello\n").hexdigest()}]
    assert CCCC.main(["archive", "get", str(tar), original.name, "--out", str(restored),
                        "--archive-sha256", result["sha256"], "--max-bytes", "6"]) == 0
    assert json.loads(capsys.readouterr().out)["bytes"] == 6
    assert restored.read_bytes() == original.read_bytes()
    assert CCCC.main(["archive", "get", str(tar), original.name, "--out", str(restored)]) == 1
    assert "already exists" in capsys.readouterr().err


@pytest.mark.parametrize("unsafe", ["../escape", "/absolute", "sub/../../escape",
                                      "C:/windows", "sub\\windows", "a/./b", "a//b"])
def test_archive_rejects_unsafe_tar_members_even_after_requested_member(tmp_path, unsafe):
    tar = tmp_path / "bad.tar"
    with tarfile.open(tar, "x") as archive:
        for name in ("ok.txt", unsafe):
            info = tarfile.TarInfo(name)
            info.size = 2
            archive.addfile(info, io.BytesIO(b"ok"))
    with pytest.raises(IntegrityError):
        CCCC.archive_list(tar)
    out = tmp_path / "output.txt"
    with pytest.raises(IntegrityError):
        CCCC.archive_get(tar, "ok.txt", out)
    assert not out.exists() and not list(tmp_path.glob(".output.txt.*.partial"))


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE])
def test_archive_rejects_links_and_special_members(tmp_path, kind):
    tar = tmp_path / "special.tar"
    with tarfile.open(tar, "x") as archive:
        regular = tarfile.TarInfo("ok.txt")
        regular.size = 2
        archive.addfile(regular, io.BytesIO(b"ok"))
        unsafe = tarfile.TarInfo("special")
        unsafe.type, unsafe.linkname = kind, "../escape"
        archive.addfile(unsafe)
    out = tmp_path / "out"
    with pytest.raises(IntegrityError, match="non-regular"):
        CCCC.archive_get(tar, "ok.txt", out)
    assert not out.exists()


def test_archive_rejects_duplicate_truncated_and_corrupt_headers(tmp_path):
    duplicate = tmp_path / "duplicate.tar"
    with tarfile.open(duplicate, "x") as archive:
        for _ in range(2):
            info = tarfile.TarInfo("name.txt")
            info.size = 1
            archive.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(IntegrityError, match="duplicate"):
        CCCC.archive_list(duplicate)

    good = tmp_path / "good.tar"
    with tarfile.open(good, "x") as archive:
        info = tarfile.TarInfo("target")
        info.size = 5000
        archive.addfile(info, io.BytesIO(b"A" * 5000))
    with tarfile.open(good) as archive:
        offset = archive.getmember("target").offset_data

    truncated = tmp_path / "truncated.tar"
    truncated.write_bytes(good.read_bytes()[:offset + 10])
    with pytest.raises(IntegrityError):
        CCCC.archive_get(truncated, "target", tmp_path / "truncated-output")
    assert not (tmp_path / "truncated-output").exists()

    bad_header = bytearray(good.read_bytes())
    bad_header[0] ^= 1
    damaged = tmp_path / "header.tar"
    damaged.write_bytes(bad_header)
    with pytest.raises(IntegrityError):
        CCCC.archive_list(damaged)

    appended = tmp_path / "appended.tar"
    appended.write_bytes(good.read_bytes() + b"APPENDED")
    with pytest.raises(IntegrityError, match="nonzero"):
        CCCC.archive_list(appended)

    unterminated = tmp_path / "unterminated.tar"
    unterminated.write_bytes(good.read_bytes()[:offset + ((5000 + 511) // 512) * 512])
    with pytest.raises(IntegrityError, match="end markers"):
        CCCC.archive_list(unterminated)


def test_archive_trusted_hash_detects_same_length_tampering(tmp_path):
    original = tmp_path / "original"
    original.write_bytes(b"known contents")
    tar = tmp_path / "original.tar"
    result = CCCC.archive_pack(original, tar)
    with tarfile.open(tar, "r:") as archive:
        offset = archive.getmember("original").offset_data
    bad_data = bytearray(tar.read_bytes())
    bad_data[offset] ^= 1  # tar header remains intact; tar itself has no payload checksum
    modified = tmp_path / "modified.tar"
    modified.write_bytes(bad_data)
    for kwargs in ({"archive_sha256": result["sha256"]},
                   {"sha256": hashlib.sha256(original.read_bytes()).hexdigest()}):
        out = tmp_path / "not-extracted"
        with pytest.raises(IntegrityError, match="sha256"):
            CCCC.archive_get(modified, "original", out, **kwargs)
        assert not out.exists()


def test_archive_rejects_bad_inputs_and_cleans_partial(tmp_path, monkeypatch):
    root = tmp_path / "input"
    root.mkdir()
    (root / "good.txt").write_text("good")
    tar = tmp_path / "archive.tar"
    with pytest.raises(ValueError, match="inside source"):
        CCCC.archive_pack(root, root / "self.tar")

    link = root / "link.txt"
    try:
        link.symlink_to(root / "good.txt")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    with pytest.raises(IntegrityError, match="non-regular"):
        CCCC.archive_pack(root, tar)
    assert not tar.exists() and not (tmp_path / "archive.tar.partial").exists()
    link.unlink()

    def broken_link(source, dest):
        Path(dest).write_bytes(b"other writer")
        raise FileExistsError(dest)

    with monkeypatch.context() as patch:
        patch.setattr(CCCC.os, "link", broken_link)
        with pytest.raises(FileExistsError):
            CCCC.archive_pack(root, tar)
    assert tar.read_bytes() == b"other writer"
    assert not (tmp_path / "archive.tar.partial").exists()


def test_archive_output_limits_and_missing_names(tmp_path):
    src = tmp_path / "src"
    src.write_bytes(b"123456789")
    tar = tmp_path / "data.tar"
    CCCC.archive_pack(src, tar)
    for member, limit, error in (("src", 8, "max-bytes"),
                                  ("not-here", 100, "not found"),
                                  ("../src", 100, "unsafe")):
        with pytest.raises(IntegrityError, match=error):
            CCCC.archive_get(tar, member, tmp_path / "output", max_bytes=limit)
        assert not (tmp_path / "output").exists()
        assert not list(tmp_path.glob(".output.*.partial"))



def test_archive_standalone_single_file_is_really_self_contained(tmp_path):
    import shutil
    root = Path(__file__).resolve().parents[1]
    standalone = tmp_path / "cacherecycle.py"
    shutil.copyfile(root / "cacherecycle.py", standalone)
    source = tmp_path / "source.txt"
    source.write_bytes(b"one-file archive")
    output = tmp_path / "standalone.tar"
    for args in (
        ["archive", "pack", str(source), "--out", str(output)],
        ["archive", "list", str(output)],
        ["archive", "get", str(output), source.name, "--out", str(tmp_path / "copy.txt")],
    ):
        result = subprocess.run([sys.executable, "-I", "-S", str(standalone), *args],
                                cwd=tmp_path, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip()
    assert (tmp_path / "copy.txt").read_bytes() == source.read_bytes()


def test_archive_accepts_standard_tar_dot_prefix(tmp_path):
    """GNU tar -C DIR . commonly emits a root '.' and paths prefixed './'."""
    tar = tmp_path / "dot.tar"
    with tarfile.open(tar, "w") as archive:
        directory = tarfile.TarInfo(".")
        directory.type = tarfile.DIRTYPE
        archive.addfile(directory)
        member = tarfile.TarInfo("./genome.fasta")
        member.size = 4
        archive.addfile(member, io.BytesIO(b"ACGT"))
    assert CCCC.archive_list(tar) == [{"name": "genome.fasta", "bytes": 4,
                                          "sha256": hashlib.sha256(b"ACGT").hexdigest()}]
    out = tmp_path / "genome.fasta"
    assert CCCC.archive_get(tar, "genome.fasta", out)["bytes"] == 4
    assert out.read_bytes() == b"ACGT"


def test_deflate_writer_and_verified_inflate(tmp_path):
    import zlib
    raw = b"ACGT" * (2 << 20)
    with (tmp_path / "compressed").open("w+b") as compressed:
        writer = CCCC.DeflateWriter(compressed, max_bytes=len(raw))
        for i in range(0, len(raw), 65536):
            writer.write(memoryview(raw)[i:i+65536])
        receipt = writer.finish()
        assert writer.finish() == receipt
        assert receipt["bytes"] == len(raw)
        assert receipt["sha256"] == hashlib.sha256(raw).hexdigest()
        with pytest.raises(ValueError):
            writer.write(b"late")
        compressed.seek(0)
        data = compressed.read()
        for damaged in (data[:-1], data+b"x", data+zlib.compress(b""), zlib.compress(b"wrong")):
            with pytest.raises(IntegrityError):
                CCCC.inflate_verified(io.BytesIO(damaged), io.BytesIO(), size=len(raw),
                                      sha256=receipt["sha256"])
        compressed.seek(0)
        with (tmp_path / "restored").open("w+b") as restored:
            CCCC.inflate_verified(compressed, restored, size=len(raw), sha256=receipt["sha256"])
            restored.seek(0)
            assert restored.read() == raw


def test_verify_stream_limits_and_sha():
    data = b"abc"
    good = hashlib.sha256(data).hexdigest()
    out = io.BytesIO()
    assert CCCC.verify_stream(io.BytesIO(data), sha256=good, size=3, destination=out) == {
        "bytes": 3, "sha256": good}
    assert out.getvalue() == data
    for options in ({"sha256": "0"*64}, {"size": 2}, {"size": 4}, {"max_bytes": 2}):
        with pytest.raises(IntegrityError):
            CCCC.verify_stream(io.BytesIO(data), **options)
    with pytest.raises(IntegrityError):
        CCCC.DeflateWriter(io.BytesIO(), max_bytes=2).write(data)


def test_archive_write_and_deflate(tmp_path):
    src = tmp_path / "a"
    src.write_bytes(b"ACGT" * 1000)
    direct = tmp_path / "a.tar"
    expected = CCCC.archive_pack(src, direct)
    compressed = io.BytesIO()
    writer = CCCC.DeflateWriter(compressed)
    assert CCCC.archive_write(src, writer)["files"] == 1
    receipt = writer.finish()
    assert receipt["sha256"] == expected["sha256"]
    compressed.seek(0)
    restored = io.BytesIO()
    CCCC.inflate_verified(compressed, restored, size=receipt["bytes"], sha256=receipt["sha256"])
    assert restored.getvalue() == direct.read_bytes()
