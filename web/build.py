"""Turn the fetched channel files into public/videos.js.

    uv run --python 3.12 --no-project --with pyyaml python web/build.py data/channels
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from creators import listed, pinned
from fetch_dates import load


def is_short(entry: dict) -> bool:
    return "/shorts/" in (entry.get("url") or "")


def dated(entries: list[dict], ledger: dict[str, int]) -> list[dict]:
    """When each video came out, as fields for the page. `at` = epoch seconds; `about` = only roughly known.

    Exact when fetch_dates.py has recorded it; else the listing's rounded age ("2 years ago"); else (a Short
    outside the feed's newest 15) the time of the video just above it: the listing is newest first, and only 20
    Shorts are kept. A long video never borrows a time: its neighbor can be years away.
    """
    found, above = [], None
    for e in entries:
        exact = ledger.get(e["id"])
        at = exact or e.get("timestamp") or (above if is_short(e) else None)
        found.append({"at": at, **({} if exact else {"about": True})} if at else {})
        above = at or above
    return found


def newest(creator: dict) -> int:
    """The time of the first dated video. Not the largest time: a rounded age errs toward the present,
    so an older video's rough time can be later than the exact time of the newest one."""
    return next((v["at"] for v in creator["videos"] if "at" in v), 0)


def reel_time(text: str) -> dict:
    try:
        return {"at": int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z").timestamp())}
    except ValueError:
        return {}  # the Reel stays on the page without a date


def videos(path: Path, ledger: dict[str, int]) -> list[dict]:
    entries = json.loads(path.read_text())["entries"]
    # Long videos: an entry without a length is a premiere or a live stream that cannot be played yet.
    # Shorts never carry a length or a view count in this listing; they are kept with zeros.
    timed = [e for e in entries if e and (e.get("duration") or is_short(e))]
    # Every video of the channel, in YouTube's own order (newest first). `views` is YouTube's
    # rounded count at fetch time; the page sorts by it.
    return [
        {
            "id": e["id"],
            "title": e["title"],
            "seconds": int(e.get("duration") or 0),
            "views": e.get("view_count") or 0,
            # A Short is upright: the page gives it an upright player.
            **({"short": True} if is_short(e) else {}),
            **when,
        }
        for e, when in zip(timed, dated(timed, ledger))
    ]


def reels(path: Path, opens: str) -> list[dict]:
    """An Instagram creator's Reels, as fetch_instagram.py stored them. `ig` is what the page plays or opens."""
    found = []
    for e in json.loads(path.read_text())["entries"]:
        if not e["permalink"].startswith("https://www.instagram.com/"):
            raise ValueError("not an Instagram link")
        words = " ".join(e["caption"].split())
        day = e["timestamp"][:10]
        found.append({
            "id": "ig-" + e["code"],
            # A Reel has no title: the start of its caption stands in, or its date.
            "title": (words[:80] + "…" if len(words) > 80 else words) or day,
            "seconds": 0,
            "views": 0,
            **reel_time(e["timestamp"]),
            "ig": e["permalink"],
            **({"out": True} if opens == "instagram" else {}),
            **({"thumb": f"ig/{e['code']}.jpg"} if e.get("cover") else {}),
        })
    return found


def main(source: Path) -> int:
    creators = []
    ledger = load(source / "dates.json") or {}  # none, or damaged: every video falls back to its rounded age
    for c in listed():
        path = source / f"{c['key']}.json"
        try:
            if c["source"] == "instagram":
                found = reels(path, c["play"])
            else:
                found = videos(path, ledger)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            found = []  # never fetched yet, or unreadable: the others are still shown
        if found:
            creators.append({"name": c["name"], **({"whole": True} if c["show"] == "all" else {}), "videos": found})
        print(c["name"], len(found) or "LEFT OUT: no list")
    if not creators:
        print("Nothing written: no creator has a list yet", file=sys.stderr)
        return 1
    creators.sort(key=newest, reverse=True)  # the creator with the newest video comes first
    lines = [f"window.{name} = {json.dumps(data, ensure_ascii=False, separators=(',', ':'))};\n"
             for name, data in (("CREATORS", creators), ("PINNED", pinned()))]
    target = Path(__file__).resolve().parent / "public" / "videos.js"
    target.with_suffix(".new").write_text("".join(lines).replace("<", "\\u003c"))
    target.with_suffix(".new").replace(target)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
