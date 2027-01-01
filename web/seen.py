"""Which videos of each creator have been seen, shared by every device and kept in data/seen.json. server.py answers /seen with it.

A creator's record is the ids at the top of its list when somebody last opened it, newest first. Two records are not simply
put together: after a long gap the videos between them would count as new again. The one that saw the newer list wins.
"""

import json
import os
import re
import threading
import uuid
from pathlib import Path

SEEN = Path(os.environ.get("SEEN", str(Path(__file__).resolve().parent.parent / "data" / "seen.json")))
LIST = Path(__file__).resolve().parent / "public" / "videos.js"
MOST_CREATORS, MOST_IDS = 500, 40
lock = threading.Lock()


def clean(seen) -> dict:
    """The usable part of what a page sent: {creator's name: [video ids]}."""
    if not isinstance(seen, dict):
        raise ValueError("not an object")
    return {
        name: [i for i in ids if isinstance(i, str) and re.fullmatch(r"[\w.-]{1,60}", i, re.ASCII)][:MOST_IDS]
        for name, ids in seen.items()
        if 0 < len(name) <= 200 and isinstance(ids, list)
    }


def places() -> dict:
    """{creator's name: {video id: place in the newest list}}; empty when there is no list that can be read."""
    try:
        made = LIST.stat().st_mtime_ns
        if places.made != made:
            line = next(x for x in LIST.read_text().splitlines() if "CREATORS = " in x)
            creators = json.loads(line.split(" = ", 1)[1].rstrip(";"))
            places.kept, places.made = {c["name"]: {v["id"]: n for n, v in enumerate(c["videos"])} for c in creators}, made
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return {}
    return places.kept


places.made, places.kept = None, {}


def later(old: list, new: list, place: dict) -> list:
    """The record after `new` came in. What was sent last is not always the newer one: a device can have an older list, or send
    what was opened days ago. The places in the newest list tell; without them, what the two have in common."""
    if not old or not new:
        return new or old
    a, b = (min((place[i] for i in ids if i in place), default=None) for ids in (old, new))
    if a is None or b is None or a == b:
        keeps = new[0] in old and old[0] not in new
    else:
        keeps = a < b
    first, rest = (old, new) if keeps else (new, old)
    return [*first, *(i for i in rest if i not in first)][:MOST_IDS] if set(old) & set(new) else first


def read() -> dict:
    """A damaged file raises: it must never be taken for an empty one and written over."""
    if not SEEN.exists():
        return {"rev": "", "seen": {}}
    kept = json.loads(SEEN.read_text())
    if not isinstance(kept, dict) or not isinstance(kept.get("rev"), str) or clean(kept.get("seen")) != kept["seen"]:
        raise ValueError("seen.json is not a record of what was seen")
    return kept


def share(rev: str, sent: dict) -> dict:
    """{"rev", "seen"} after `sent` was added; without "seen" when it only asked and already has this rev."""
    with lock:
        kept = read()
        seen, where = dict(kept["seen"]), places() if sent else {}
        for name, ids in clean(sent).items():
            if name in seen or len(seen) < MOST_CREATORS:
                seen[name] = later(seen.get(name, []), ids, where.get(name, {}))
        if seen != kept["seen"]:
            kept = {"rev": uuid.uuid4().hex, "seen": seen}
            SEEN.parent.mkdir(parents=True, exist_ok=True)
            fresh = SEEN.with_suffix(".new")
            with fresh.open("w") as f:  # on the disk before it takes the old one's place
                json.dump(kept, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(fresh, SEEN)
        # After a mark always the whole: the mark may have been the older one, and that device must hear it.
        return {"rev": kept["rev"]} if not sent and rev and rev == kept["rev"] else kept
