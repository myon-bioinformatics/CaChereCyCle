"""Print a reproducible sample of files materialized by temporary_cache()."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cacherecycle import temporary_cache


def main():
    items = [
        "CaChereCyCle.icon",
        "home.png=CaChereCyCle.icon@180:opaque",
        "favicon.ico=CaChereCyCle.favicon@16,32,48",
    ]
    with temporary_cache(items) as cache:
        manifest = {}
        for path in sorted(cache.iterdir()):
            if path.name == ".cacherecycle.json":
                continue
            manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
