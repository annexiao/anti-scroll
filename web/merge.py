"""Put a short, fresh listing on top of the long one already stored: python merge.py <stored.json> <fresh.json>

Between two full fetches fetch.sh asks only for a channel's newest videos (QUICK=1). The result replaces <fresh.json>.
"""

import json
import sys
from pathlib import Path


def merge(old: list, new: list) -> list:
    """The fresh videos, then every stored one that is not among them. Nothing is ever dropped here: a video that was
    taken down stays until the next full fetch, because one old video among the newest says nothing about the others."""
    fresh = {e["id"] for e in new}
    return new + [e for e in old if e["id"] not in fresh]


def combine(stored: dict, fresh: dict) -> dict:
    """The fresh file with the stored videos under its own, unless the stored file is another page: the creator's id
    or `watch` was changed in creators.yaml and the full fetch after that failed."""
    if stored.get("webpage_url") != fresh.get("webpage_url"):
        return fresh
    return {**fresh, "entries": merge(*([e for e in d["entries"] if e] for d in (stored, fresh)))}


if __name__ == "__main__":
    stored, fresh = Path(sys.argv[1]), Path(sys.argv[2])
    fresh.write_text(json.dumps(combine(json.loads(stored.read_text()), json.loads(fresh.read_text()))))
