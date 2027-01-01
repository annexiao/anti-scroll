"""Find any YouTube video for the playlist: search by words, or look one up by its link. server.py answers /find with it.

Words: one yt-dlp search without signing in. It shares the pause after a bot check with refresh.sh
(data/refresh-state/blocked-until): YouTube sees one computer, whichever part of this site is asking.
A link: YouTube's own oEmbed address, which gives the title and the channel but no length.
Runs on Python 3.9: standard library only.
"""

import json
import os
import re
import signal
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

STATE = Path(os.environ.get("STATE", str(Path(__file__).resolve().parent.parent / "data" / "refresh-state")))
# Where uvx may be: launchd starts the server with almost no PATH.
PATHS = os.pathsep.join([os.environ.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin"), str(Path.home() / ".cargo/bin")])
YTDLP = os.environ.get("YTDLP", "uvx --quiet --python 3.12 yt-dlp@latest").split()
MOST, ASKED = 10, 15  # shown, and asked for: live streams are left out
LONGEST, GAP, PAUSE, KEPT, LIMIT = 200, 3, 259200, 3600, 45  # characters; seconds between two searches; after a bot check; an answer is kept; one search
WHY = "YouTube asked for a bot check during a search. Trying again in 3 days."  # shown where the page says when the list was refreshed
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}
lock = threading.Lock()
answers: dict = {}
last = 0.0


def link(text: str) -> "tuple[str, bool] | None":
    """The video a YouTube link points to ('' when it points to something else), and whether it is a Short; None for other text."""
    try:
        u = urllib.parse.urlsplit(text if re.match(r"https?://", text, re.I) else "https://" + text)
        host = (u.hostname or "").lower()
    except ValueError:
        return None
    if host not in HOSTS:
        return None
    parts = [p for p in u.path.split("/") if p]
    if host == "youtu.be":
        found = parts[0] if parts else ""
    elif parts[:1] == ["watch"]:
        found = urllib.parse.parse_qs(u.query).get("v", [""])[0]
    else:
        found = parts[1] if len(parts) > 1 and parts[0] in ("shorts", "live", "embed") else ""
    return (found, parts[0] == "shorts") if re.fullmatch(r"[A-Za-z0-9_-]{11}", found) else ("", False)


def look_up(video: str, short: bool) -> dict:
    """{"videos": [one]} or {"problem": "closed" | "gone" | "other" | "failed"}. closed = not public, or its owner lets no other site play it."""
    if not video:  # a channel, a playlist, half a link: never searched for as words
        return {"problem": "other"}
    page = "https://www.youtube.com/watch?v=" + video
    try:
        with urllib.request.urlopen("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(page, safe=""), timeout=10) as r:
            about = json.load(r)
    except urllib.error.HTTPError as e:
        return {"problem": "closed" if e.code in (401, 403) else "gone" if e.code in (400, 404) else "failed"}
    except (OSError, ValueError):
        return {"problem": "failed"}
    return {"videos": [{"id": video, "title": str(about.get("title", "")), "who": str(about.get("author_name", "")), "seconds": 0, **({"short": True} if short else {})}]}


def paused() -> bool:
    try:
        return time.time() < int((STATE / "blocked-until").read_text())
    except (OSError, ValueError):
        return False


def ask(words: str) -> dict:
    """{"videos": [...]} or {"problem": "paused" | "failed"}."""
    try:
        p = subprocess.Popen(
            [*YTDLP, "--flat-playlist", "--socket-timeout", "20", "-J", f"ytsearch{ASKED}:{words}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, "PATH": PATHS}, start_new_session=True,
        )
    except (OSError, ValueError):  # ValueError: a character that no command can carry
        return {"problem": "failed"}
    late = False
    try:
        out, err = p.communicate(timeout=LIMIT)
    except subprocess.TimeoutExpired:
        late = True
        os.killpg(p.pid, signal.SIGKILL)  # uvx starts yt-dlp as a process of its own: both must stop
        out, err = p.communicate()
    # The question itself may be repeated in an error: it is taken out before looking for these words (fetch.sh has the same).
    if re.search(r"not a bot|HTTP Error 429", err.replace(words, ""), re.I):
        STATE.mkdir(parents=True, exist_ok=True)
        (STATE / "blocked-until").write_text(str(int(time.time()) + PAUSE))
        (STATE / "failed").write_text(WHY)
        return {"problem": "paused"}
    if late or p.returncode:
        return {"problem": "failed"}
    try:
        entries = json.loads(out)["entries"]
        # Without a length it is a live stream or has not started: in a playlist it would never end. A Short may lack one too.
        videos = [
            {"id": e["id"], "title": e["title"], "who": e.get("channel") or e.get("uploader") or "", "seconds": int(e.get("duration") or 0),
             **({"short": True} if "/shorts/" in (e.get("url") or "") else {})}
            for e in entries if e and (e.get("duration") or "/shorts/" in (e.get("url") or "")) and e.get("live_status") not in ("is_live", "is_upcoming") and re.fullmatch(r"[A-Za-z0-9_-]{11}", e["id"])
        ]
    except (ValueError, KeyError, TypeError):
        return {"problem": "failed"}
    return {"videos": videos[:MOST]}


def find(text: str) -> dict:
    global last
    text = " ".join(text.split())
    if not text:
        return {"videos": []}
    one = link(text)
    if one:
        return look_up(*one)
    text = text[:LONGEST]
    with lock:  # one search at a time
        kept = answers.get(text)
        if kept and time.time() - kept[0] < KEPT:
            return kept[1]
        time.sleep(max(0.0, min(GAP, last + GAP - time.time())))
        if paused():  # after the wait: a refresh may have been stopped meanwhile
            return {"problem": "paused"}
        found = ask(text)
        last = time.time()
        if "videos" in found:
            while len(answers) >= 100:
                del answers[next(iter(answers))]
            answers[text] = (last, found)
        return found
