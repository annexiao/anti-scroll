"""Record when YouTube videos were published, in data/channels/dates.json: {video id: epoch seconds}.

    uv run --python 3.12 --no-project --with pyyaml python web/fetch_dates.py

The channel listing fetch.sh reads gives long videos only a rounded age ("2 years ago") and Shorts none.
YouTube's RSS feed gives the exact time, but only for the newest 15 of a channel. So a run adds
those 15 to the file and nothing is ever taken out: a video keeps its exact date after it leaves the feed.

Request budget: one request per YouTube creator who has a recent video without an exact date, 3 s apart, and one more try for each that failed.
A 429 stops the run.

Exit: 0 = every feed that was asked was read
      1 = at least one was not; harmless, build.py falls back to the rounded age
      2 = YouTube answered 429 (too many requests): refresh.sh leaves YouTube alone for 3 days
"""

import http.client
import json
import signal
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

from creators import listed

LEDGER = Path(__file__).resolve().parent.parent / "data" / "channels" / "dates.json"
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
# A channel's long videos and its Shorts are two playlists, named after the channel id (UC...).
PLAYLIST = {"long": "UULF", "shorts": "UUSH"}
GAP = 3
DEADLINE = 40  # seconds for one feed in all; urlopen's own timeout only limits each wait for data


def load(path: Path) -> dict[str, int] | None:
    """The recorded dates. {} = no file yet, None = the file is there but damaged."""
    try:
        found = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) and all(type(t) is int for t in found.values()) else None


def read(xml: bytes) -> dict[str, int]:
    return {
        e.findtext("yt:videoId", namespaces=NS): int(datetime.fromisoformat(e.findtext("a:published", namespaces=NS)).timestamp())
        for e in ET.fromstring(xml).findall("a:entry", NS)
    }


def undated(c: dict, ledger: dict[str, int], folder: Path = LEDGER.parent) -> bool:
    """Is one of the creator's newest 15 videos not in the ledger yet? Only then can the feed tell anything new.
    A video without a length is a premiere or a live stream that is not on the page yet (build.py); a Short has none either."""
    try:
        newest = [e for e in json.loads((folder / f"{c['key']}.json").read_text())["entries"] if e][:15]
        return any(e["id"] not in ledger for e in newest if e.get("duration") or "/shorts/" in (e.get("url") or ""))
    except (OSError, ValueError, TypeError, KeyError):
        return True


def late(*_) -> None:
    raise TimeoutError


def ask(creators: list[dict]) -> tuple[dict[str, int], list[dict], bool]:
    """One pass over the feeds: the dates found, the creators that failed, and whether YouTube said 429."""
    found, failed = {}, []
    for c in creators:
        time.sleep(GAP)
        url = "https://www.youtube.com/feeds/videos.xml?playlist_id=" + PLAYLIST[c["watch"]] + c["id"][2:]
        signal.alarm(DEADLINE)
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                dates = read(r.read())
            found.update(dates)
            print(f"{c['key']} ok {len(dates)}")
        except (OSError, http.client.HTTPException, ET.ParseError, TypeError, ValueError) as e:
            failed.append(c)
            code = getattr(e, "code", "")
            print(f"{c['key']} FAILED: {type(e).__name__} {code}")
            if code == 429:
                return found, failed, True
        finally:
            signal.alarm(0)
    return found, failed, False


def main() -> int:
    signal.signal(signal.SIGALRM, late)
    ledger = load(LEDGER)
    if ledger is None:
        LEDGER.replace(LEDGER.with_suffix(".bad"))
        print("dates.json was damaged: moved to dates.bad, starting a new one")
        ledger = {}
    found, failed, refused = ask([c for c in listed() if c["source"] == "youtube" and undated(c, ledger)])
    if failed and not refused:
        more, failed, refused = ask(failed)
        found.update(more)
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    new = LEDGER.with_suffix(".new")
    new.write_text(json.dumps({**ledger, **found}))
    new.replace(LEDGER)
    return 2 if refused else 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
