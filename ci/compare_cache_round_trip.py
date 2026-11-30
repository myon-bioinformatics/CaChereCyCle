"""Check the public listing and restore a Markdown asset into a fresh cache."""

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cacherecycle import main as cache_cli, put, sync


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

    return cache_cli(["ls", "Aoi.", "--mime", "image/png"])


if __name__ == "__main__":
    raise SystemExit(main())
