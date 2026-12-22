"""Restore a Markdown asset, check relocated cache restoration, restore a tar batch, and list public PNG assets."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cccc import BinaryCache, IntegrityError, archive_pack, archive_read_many, main as cache_cli, put, sync


def checkpoint_relocation(root, output):
    """Exercise actual cache restoration against independent completion evidence.

    Placement changes are not changes to the persistent key or frame format.
    Negative cases are evidence failures, not a claim of source-code coupling.
    """
    payload = b"completed step result\x00\xff"
    expected = {"sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload)}
    key = hashlib.sha256(b"step:compile;input:fixture").hexdigest()
    wrong_key = hashlib.sha256(b"step:other;input:fixture").hexdigest()
    original_dir = root / "checkpoint-cache"
    moved_dir = root / "nested" / "移設 cache"
    original = BinaryCache(original_dir, max_bytes=1024)
    original[key] = payload
    frame_name = key + ".ccz"
    raw = (original_dir / frame_name).read_bytes()
    if original.restore_verified(key, **expected) != payload:
        raise RuntimeError("baseline checkpoint output differs")
    moved_dir.mkdir(parents=True)
    # Only the declared checkpoint frame is moved; no recursive directory copy.
    (original_dir / frame_name).rename(moved_dir / frame_name)
    moved = BinaryCache(moved_dir, max_bytes=1024)
    if moved.restore_verified(key, **expected) != payload:
        raise RuntimeError("relocated checkpoint output differs")
    if (moved_dir / frame_name).read_bytes() != raw or any(original_dir.iterdir()):
        raise RuntimeError("relocation changed bytes or retained the old checkpoint")

    outcomes = {"baseline": "restored", "relocated": "restored"}
    try:
        original.restore_verified(key, **expected)
    except KeyError:
        outcomes["stale_directory"] = "missing"
    else:
        raise RuntimeError("old directory unexpectedly restored a checkpoint")

    wrong_frame = moved_dir / (wrong_key + ".ccz")
    wrong_frame.write_bytes(raw)
    try:
        moved.restore_verified(wrong_key, **expected)
    except IntegrityError:
        outcomes["wrong_key"] = "rejected"
    else:
        raise RuntimeError("frame accepted under a different checkpoint key")
    if wrong_frame.read_bytes() != raw:
        raise RuntimeError("failed restoration modified the wrong-key frame")
    wrong_frame.unlink()

    # A different but internally valid frame under the original key must
    # not satisfy the independent evidence, even when the length is identical.
    moved[key] = b"!" + payload[1:]
    substituted = (moved_dir / frame_name).read_bytes()
    try:
        moved.restore_verified(key, **expected)
    except IntegrityError as error:
        if "checkpoint sha256" not in str(error):
            raise
        outcomes["substituted_content"] = "rejected"
    else:
        raise RuntimeError("self-consistent replacement passed independent evidence")
    if (moved_dir / frame_name).read_bytes() != substituted:
        raise RuntimeError("failed restoration modified the substituted frame")

    # A missing or rejected checkpoint is not an executed step. The caller
    # must rerun it; this probe only observes restoration, not orchestration.
    (output / "checkpoint-relocation.json").write_text(
        json.dumps({"cases": outcomes, "key": key, "expected": expected},
                   sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def archive_batch_round_trip(root, output):
    """Compare actual batch bytes and full inventory across supported Python versions."""
    source = root / "batch"
    source.mkdir()
    expected = {"日本語.json": '{"text":"日本語"}\n'.encode("utf-8"), "empty.json": b"", "other": b"\x00\xff"}
    for name, data in expected.items():
        (source / name).write_bytes(data)
    tar = root / "batch.tar"
    archive_pack(source, tar)
    selected = ("日本語.json", "empty.json")
    records, restored = archive_read_many(tar, selected, max_bytes=len(expected[selected[0]]))
    if restored != {name: expected[name] for name in selected}:
        raise RuntimeError("batch restore differs")
    if {row["name"]: (row["bytes"], row["sha256"]) for row in records} != {
        name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in expected.items()
    }:
        raise RuntimeError("batch inventory differs")
    for name, data in restored.items():
        (output / name).write_bytes(data)
    (output / "batch-inventory.json").write_text(
        json.dumps(records, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory for restored files")
    args = parser.parse_args()
    document = "# Cache round trip\n\n日本語の見出しと [リンク](./next.md)\n".encode("utf-8")
    name = "round-trip.md"
    item = f"{name}=Parity.markdown"

    with TemporaryDirectory() as temporary:
        source = Path(temporary) / name
        store = source.with_name("store.jsonl")
        source.write_bytes(document)
        put(source, "Parity.markdown", mime="text/markdown", store=store)

        restored = args.output / name
        first = sync([item], store=store, cache=args.output)
        second = sync([item], store=store, cache=args.output)
        if first["written"] != [restored.as_posix()] or second["kept"] != [restored.as_posix()]:
            raise RuntimeError("expected the restored file to be written once and reused")
        if restored.read_bytes() != document:
            raise RuntimeError("restored Markdown differs from the original bytes")
        checkpoint_relocation(Path(temporary), args.output)
        archive_batch_round_trip(Path(temporary), args.output)

    return cache_cli(["ls", "Aoi.", "--mime", "image/png"])


if __name__ == "__main__":
    raise SystemExit(main())
