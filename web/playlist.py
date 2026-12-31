"""The playlist that every device shares, kept in data/queue.json. server.py serves it at /queue.

A change is {"n": <its own number>, "op": "add" | "remove" | "move", ...}. The same rules are in public/playlist.js;
tests/playlist-cases.json holds the cases that both must pass. Change them together.
"""

import json
import os
import re
import threading
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUEUE = Path(os.environ.get("QUEUE", str(HERE.parent / "data" / "queue.json")))
MOST_ENTRIES, MOST_BYTES, REMEMBERED = 2000, 512 * 1024, 1000
BORN = uuid.uuid4().hex  # the name of a list that has no file yet
lock = threading.Lock()


def clean(entry) -> "dict | None":
    """What is kept of a video sent by a page: known fields, short texts, and only files of this site."""
    if not isinstance(entry, dict) or not all(isinstance(entry.get(k), str) and 0 < len(entry[k]) <= 60 for k in ("key", "id")):
        return None
    if not re.fullmatch(r"[\w-]+", entry["id"], re.ASCII):
        return None
    kept = {k: entry[k][:300] for k in ("key", "id", "title", "who", "label") if isinstance(entry.get(k), str)}
    seconds = entry.get("seconds")
    if type(seconds) in (int, float) and 0 <= seconds <= 1_000_000:  # not true, NaN or Infinity
        kept["seconds"] = seconds
    if entry.get("short") is True:
        kept["short"] = True
    kept.update({k: entry[k] for k in ("file", "cover") if isinstance(entry.get(k), str) and re.fullmatch(r"[\w.-]{1,60}", entry[k])})
    return kept


def apply(entries: list, change: dict, removed: list) -> list:
    """The list after one change; the same list when the change cannot be used."""
    op = change.get("op")
    if op == "add":
        entry = clean(change.get("entry"))
        if entry is None:
            return entries
        known = any(x["id"] == entry["id"] or x["key"] == entry["key"] for x in entries)
        if known or len(entries) >= MOST_ENTRIES or (change.get("first") and entry["id"] in removed):
            return entries
        return [*entries, entry] if change.get("last") else [entry, *entries]
    if op == "remove":
        return [x for x in entries if x["key"] != change.get("key")]
    if op == "move":
        moved = [x for x in entries if x["key"] == change.get("key")]
        rest = [x for x in entries if x["key"] != change.get("key")]
        keys = [x["key"] for x in rest]
        before = change.get("before")
        if not moved or (before is not None and before not in keys):
            return entries
        at = len(rest) if before is None else keys.index(before)
        return rest[:at] + moved + rest[at:]
    return entries


def read_queue() -> dict:
    """A damaged file raises: it must never be taken for an empty list and written over."""
    if not QUEUE.exists():
        return {"born": BORN, "rev": 0, "entries": [], "done": [], "removed": []}
    kept = json.loads(QUEUE.read_text())
    lists = isinstance(kept, dict) and all(isinstance(kept.get(k), list) for k in ("entries", "done", "removed"))
    if not lists or not all(isinstance(x, dict) and isinstance(x.get("key"), str) and isinstance(x.get("id"), str) for x in kept["entries"]):
        raise ValueError("queue.json is not a playlist")
    return kept


def change_queue(changes: list) -> dict:
    """Applies each change once: one sent again because its answer got lost is known by its `n`.
    `rev` goes up with every change, so that a page can tell an older answer; `born` tells one file from the next."""
    global BORN
    with lock:
        kept = read_queue()
        entries, done, removed = kept["entries"], kept["done"], kept["removed"]
        for change in changes:
            n = change.get("n") if isinstance(change, dict) else None
            if not isinstance(n, str) or not 0 < len(n) <= 60 or n in done:
                continue
            after = apply(entries, change, removed)
            left = {x["id"] for x in after}
            removed = removed + [x["id"] for x in entries if x["id"] not in left]
            entries, done = after, [*done, n]
        rev = kept["rev"]
        if done != kept["done"]:
            rev += 1
            QUEUE.parent.mkdir(parents=True, exist_ok=True)
            fresh = QUEUE.with_suffix(".new")
            text = json.dumps(
                {"born": kept["born"], "rev": rev, "entries": entries, "done": done[-REMEMBERED:], "removed": removed[-REMEMBERED:]},
                ensure_ascii=False,
            )
            with fresh.open("w") as f:  # on the disk before it takes the old one's place: a power cut must not leave half
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(fresh, QUEUE)
            if kept["born"] == BORN:  # taken; should this file ever be deleted, the next list is another one
                BORN = uuid.uuid4().hex
        return {"born": kept["born"], "rev": rev, "entries": entries}
