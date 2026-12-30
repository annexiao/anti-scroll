"""Read creators.yaml, the one place a creator is defined.

    python creators.py     print the YouTube creators to fetch, one per line: <key> <channel id> <videos|shorts> <how many>

Needs PyYAML: `uv run --python 3.12 --no-project --with pyyaml python web/creators.py` (refresh.sh does this).
"""

import re
import sys
from pathlib import Path

import yaml

FILE = Path(__file__).resolve().parent / "creators.yaml"
WATCH = {"youtube": {"long", "shorts"}, "instagram": {"reels"}}
# How many videos fetch.sh asks YouTube for. A page holds about 30, so 300 is 10 requests: the page lists 20 of
# them, and "most viewed" and the search look through all. Only a creator shown whole is worth more.
FETCH = {"all": 1000, 20: 300}  # long videos, by `show`
SHORTS = 20  # a Shorts listing: only the newest, one request
FIELDS = {"key", "name", "source", "id", "watch", "show", "listed", "note", "play"}


class Strict(yaml.SafeLoader):
    """PyYAML keeps the last of two equal fields without a word; here that is an error."""


def _mapping(loader, node, deep=False):
    names = [loader.construct_object(k, deep=deep) for k, _ in node.value]
    twice = {n for n in names if names.count(n) > 1}
    if twice:
        raise ValueError(f"creators.yaml: a field is written twice: {sorted(map(str, twice))}")
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def document() -> dict:
    return yaml.load(FILE.read_text(), Loader=Strict)


def load() -> list[dict]:
    """Every record, checked: a typo in the file stops the run here instead of dropping a creator quietly."""
    records = document()["creators"]
    if not isinstance(records, list) or not all(isinstance(c, dict) for c in records):
        raise ValueError("creators.yaml: `creators` must be a list of records")
    keys = [c.get("key") for c in records]
    if len(set(map(str, keys))) != len(keys):
        raise ValueError(f"creators.yaml: a key is used twice: {keys}")
    for c in records:
        unknown = set(c) - FIELDS
        if unknown:
            raise ValueError(f"creators.yaml: {c.get('key')}: unknown field {sorted(map(str, unknown))}")
        # Every text field must really be text: unquoted `yes`, `no` or a number would arrive as another type.
        wrong = [f for f in ("key", "name", "source", "id", "watch") if not (isinstance(c.get(f), str) and c[f].strip())]
        if wrong:
            raise ValueError(f"creators.yaml: {c.get('key') or c}: missing or not text: {wrong}")
        # key becomes a file name, and key and id are passed to bash as words.
        if not re.fullmatch(r"[a-z0-9-]+", c["key"]) or not re.fullmatch(r"[A-Za-z0-9._-]+", c["id"]):
            raise ValueError(f"creators.yaml: {c['key']!r}: key or id has a character that is not allowed")
        if "listed" in c and not isinstance(c["listed"], bool):
            raise ValueError(f"creators.yaml: {c['key']}: listed must be true or false, not {c['listed']!r}")
        if c["source"] not in WATCH or c["watch"] not in WATCH[c["source"]]:
            raise ValueError(f"creators.yaml: {c['key']}: source {c['source']!r} cannot have watch {c['watch']!r}")
        # play says where an Instagram Reel opens; everything else always plays in the page.
        if (c["source"] == "instagram") != ("play" in c) or c.get("play", "here") not in ("here", "instagram"):
            raise ValueError(f"creators.yaml: {c['key']}: an instagram creator needs play: here or instagram; the others have no play")
        # The page knows two sizes: its own limit (20) and everything.
        if c.get("show") not in ("all", 20) or (c["show"] == "all" and c["source"] != "youtube"):
            raise ValueError(f"creators.yaml: {c['key']}: show must be 20, or all for a youtube creator, not {c.get('show')!r}")
    return records


def fetch_line(c: dict) -> str:
    """What fetch.sh reads for one YouTube creator: <key> <channel id> <videos|shorts> <how many>."""
    tab, most = ("shorts", SHORTS) if c["watch"] == "shorts" else ("videos", FETCH[c["show"]])
    return f"{c['key']} {c['id']} {tab} {most}"


def listed() -> list[dict]:
    """The creators that are on the page: everything not marked `listed: false`."""
    return [c for c in load() if c.get("listed", True)]


def refreshes_per_day() -> int:
    """How often server.py refreshes the list by itself."""
    n = document().get("refreshes_per_day", 1)
    if type(n) is not int or not 1 <= n <= 12:
        raise ValueError(f"creators.yaml: refreshes_per_day must be a whole number from 1 to 12, not {n!r}")
    return n


def pinned() -> list[dict]:
    """The YouTube videos at the top of the page, checked the same way."""
    videos = document().get("pinned") or []
    for v in videos:
        good = isinstance(v, dict) and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(v.get("id"))) and isinstance(v.get("title"), str)
        if not good or set(v) - {"id", "title", "who", "seconds"}:
            raise ValueError(f"creators.yaml: pinned: {v}: needs an id of 11 characters and a title; who and seconds are optional")
    return [{"who": "", "seconds": 0, **v} for v in videos]


if __name__ == "__main__":
    try:
        found = listed()
        pinned()
        refreshes_per_day()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as e:
        text = " ".join(str(e).split())
        sys.exit(text if text.startswith("creators.yaml") else f"creators.yaml cannot be read: {text}")
    for c in found:
        if c["source"] == "youtube":
            print(fetch_line(c))
