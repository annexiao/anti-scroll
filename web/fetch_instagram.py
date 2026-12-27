"""Fetch the newest Reels of the Instagram creators in creators.yaml into data/channels/<key>.json.

    uv run --python 3.12 --no-project --with pyyaml python web/fetch_instagram.py

Uses Meta's official Business Discovery API (setup: docs/instagram.md).
The token is read from a chmod-600 file that web/instagram_token.py writes.

Request budget: one creator costs 1 to PAGES requests a run (a page holds 50 posts; paging stops
as soon as WANT Reels are found), plus one download for each cover picture not yet on disk.

Exit: 0 = every creator fetched (or no Instagram creator is listed)
      1 = a creator failed; its old list is kept
      4 = no usable token: nothing fetched
A line starting `TOKEN:` says the token is missing, refused, or close to its end.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from creators import listed

ROOT = Path(__file__).resolve().parent.parent
ENV = Path(os.environ.get("IG_ENV", Path.home() / ".config/anti-scroll/instagram.env"))
API = "https://graph.facebook.com/v27.0"
WANT, PAGES, WARN_DAYS = 20, 4, 7
# The only links kept: a post on instagram.com. Its last part becomes a file name and a page address.
LINK = re.compile(r"https://www\.instagram\.com/(?:reels?|p)/[A-Za-z0-9_-]+/?")
FIELDS = "permalink,media_type,media_product_type,timestamp,thumbnail_url,caption"


def settings() -> dict:
    """KEY='value' lines of the token file. Missing file or empty token = {}."""
    try:
        lines = ENV.read_text().splitlines()
    except OSError:
        return {}
    found = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {k.strip(): v.strip().strip("'\"") for k, v in found.items()}


class Refused(Exception):
    """The API answered with an error. `code` is Meta's own error code (190 = the token is not valid)."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def ask(user_id: str, token: str, username: str, after: str = "") -> dict:
    page = f".after({after})" if after else ""
    fields = f"business_discovery.username({username}){{media{page}.limit(50){{{FIELDS}}}}}"
    url = f"{API}/{user_id}?" + urllib.parse.urlencode({"fields": fields, "access_token": token})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)["business_discovery"]["media"]
    except urllib.error.HTTPError as e:
        # Never print the URL (it carries the token) or Meta's own message (this output goes into the
        # log): only the numbers.
        try:
            err = json.load(e)["error"]
            code = err.get("code") if isinstance(err.get("code"), int) else None
        except (ValueError, KeyError, AttributeError, TypeError):
            code = None
        raise Refused(code, f"HTTP {e.code}, Meta error code {code}") from None
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Refused(None, f"{type(e).__name__}: no usable answer") from None


def reels(user_id: str, token: str, username: str) -> list[dict]:
    found, after = [], ""
    for _ in range(PAGES):
        media = ask(user_id, token, username, after)
        # Posts are pictures too: keep the Reels only.
        found += [m for m in media.get("data", []) if isinstance(m, dict) and m.get("media_product_type") == "REELS" and LINK.fullmatch(str(m.get("permalink")))]
        after = media.get("paging", {}).get("cursors", {}).get("after", "")
        if len(found) >= WANT or not after:
            break
    return found[:WANT]


def cover(code: str, url: str) -> bool:
    """Keep the cover picture on this machine: Instagram's link to it stops working after a while."""
    target = Path(__file__).resolve().parent / "public" / "ig" / f"{code}.jpg"
    if target.exists():
        return True
    if not url.startswith("https://"):
        return False
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            data = r.read(3_000_000)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return True
    except (OSError, ValueError):
        return False


def main() -> int:
    creators = [c for c in listed() if c["source"] == "instagram"]
    if not creators:
        return 0
    s = settings()
    token, user_id = s.get("IG_TOKEN", ""), s.get("IG_USER_ID", "")
    if not token or not user_id.isdigit():
        print(f"TOKEN: none in {ENV}, nothing fetched")
        return 4
    ends = int(s["IG_TOKEN_EXPIRES"]) if s.get("IG_TOKEN_EXPIRES", "").isdigit() else 0
    days = (ends - time.time()) / 86400 if ends else None
    if days is not None and days < WARN_DAYS:
        print(f"TOKEN: ends in {max(0, int(days))} days")
    (ROOT / "data" / "channels").mkdir(parents=True, exist_ok=True)
    failed = 0
    for c in creators:
        try:
            found = reels(user_id, token, c["id"])
            if not found:
                raise Refused(None, "the API returned no Reels")
        except Refused as e:
            failed = 1
            print(f"{c['key']} FAILED, kept the old list: {e}")
            if e.code == 190:
                print("TOKEN: refused by Instagram (error 190), nothing more fetched")
                return 4
            continue
        entries = []
        for m in found:
            code = m["permalink"].rstrip("/").rsplit("/", 1)[-1]
            entries.append({
                "code": code,
                "permalink": m["permalink"],
                "caption": str(m.get("caption") or ""),
                "timestamp": str(m.get("timestamp") or ""),
                "cover": cover(code, str(m.get("thumbnail_url") or "")),
            })
        target = ROOT / "data" / "channels" / f"{c['key']}.json"
        target.with_suffix(".new").write_text(json.dumps({"entries": entries}, ensure_ascii=False))
        target.with_suffix(".new").replace(target)
        print(f"{c['key']} ok {len(entries)}")
    return failed


if __name__ == "__main__":
    sys.exit(main())
