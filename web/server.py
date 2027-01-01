"""The page's web server: the files in public/, the "refresh the list" button, and the refreshes in between.

    GET  /refresh   -> {"running": bool, "updated": <when videos.js was last written, epoch seconds, 0 = never>,
                        "wait": <seconds until a refresh is allowed, 0 = now>, "failed": "<last problem or ''>"}
    POST /refresh   -> starts refresh.sh in the background (same answer as GET, plus "started")

    GET  /queue     -> {"born", "rev", "entries": [...]}: the playlist that every device shares (playlist.py)
    POST /queue     {"changes": [...]} -> the same answer, after the changes

    POST /seen      {"rev", "changes": {creator: [ids]}} -> {"rev", "seen"}: what was seen, for the red numbers: seen.py
    POST /find      {"q": "words, or a YouTube link"} -> {"videos": [...]} or {"problem": "..."}: find.py

    HOST=0.0.0.0 PORT=8736 python web/server.py     HOST: 127.0.0.1 = this computer only (the default)

A POST must carry the header `X-Channels: 1`, which a page on another site cannot send without a preflight this
server never answers, so only this page and the TV app can change anything.
When and how often a refresh may run is decided in one place, refresh.sh (`--check`); this file asks it.
Needs PyYAML (for creators.py): start.sh supplies it.
"""

import ipaddress
import json
import os
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from creators import refreshes_per_day
from find import find
from playlist import MOST_BYTES, change_queue
from seen import share

HERE = Path(__file__).resolve().parent
PUBLIC = HERE / "public"
REFRESH = HERE / "refresh.sh"
STATE = HERE.parent / "data" / "refresh-state"
HOST, PORT = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8736"))
# Endings that no site on the internet has, and Tailscale's.
HOME = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain", ".ts.net")
# Any other name you use for this computer, separated by commas: ALLOWED_HOSTS=name.example ./start.sh
NAMES = {x.strip().lower() for x in os.environ.get("ALLOWED_HOSTS", "").split(",") if x.strip()}
DAY = 86400


def at_home(host: str) -> bool:
    """Is this how a device at home calls this computer? A site elsewhere can point its own name here (DNS rebinding) and
    would then count as this page. Its name has a dot in it and is none of these."""
    name = (urlsplit("//" + host).hostname or "").rstrip(".")
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return bool(name) and ("." not in name or name.endswith(HOME) or name in NAMES)


def state() -> dict:
    """Ask refresh.sh whether a refresh may start. It prints one line: `ok`, `running`, or `wait <seconds>`."""
    try:
        words = subprocess.run(
            ["/bin/bash", str(REFRESH), "--check"], capture_output=True, text=True, timeout=20
        ).stdout.split()
    except (OSError, subprocess.SubprocessError):
        words = []
    kind = words[0] if words else "unknown"
    wait = int(words[1]) if kind == "wait" and len(words) > 1 and words[1].isdigit() else 0
    try:
        updated = int((PUBLIC / "videos.js").stat().st_mtime)
    except OSError:
        updated = 0
    try:
        failed = (STATE / "failed").read_text().strip()[:200]
    except OSError:
        failed = ""
    # Anything refresh.sh did not clearly allow counts as "not now": the button must not start a run on a guess.
    return {"running": kind == "running", "updated": updated, "wait": wait, "failed": failed, "ready": kind == "ok"}


def start() -> None:
    subprocess.Popen(
        ["/bin/bash", str(REFRESH)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
    )


def gap() -> float:
    """Seconds between two refreshes. Read every time, so a change in creators.yaml needs no restart. While the file has
    a mistake no refresh gets through anyway: refresh.sh stops and the page says why."""
    try:
        return DAY / refreshes_per_day()
    except Exception:  # whatever is wrong with the file, the server must go on
        return DAY


def keep_fresh() -> None:
    """Start a refresh when the last one began long enough ago, or never. A computer that slept catches up."""
    while True:
        try:
            last = int((STATE / "last-run").read_text())
        except (OSError, ValueError):
            last = 0
        if time.time() - last >= gap() and state()["ready"]:
            start()
        time.sleep(60)


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:  # refresh.sh keeps the log that matters
        pass

    def end_headers(self) -> None:
        # The list changes every day and the page is tiny: always ask the server.
        self.send_header("Cache-Control", "no-cache")
        # A page on another site must not read the list of creators by loading it as a script.
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    def answer(self, body: dict, status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def stranger(self) -> bool:
        try:
            if at_home(self.headers.get("Host", "")):
                return False
        except ValueError:  # not a host at all
            pass
        self.close_connection = True
        self.answer({"error": "This name is not allowed. If it is yours, start with ALLOWED_HOSTS=<the name> ./start.sh"}, 403)
        return True

    def do_HEAD(self) -> None:
        if not self.stranger():
            super().do_HEAD()

    def do_GET(self) -> None:
        if self.stranger():
            return
        if self.path.split("?")[0] == "/refresh":
            self.answer(state())
        elif self.path.split("?")[0] == "/queue":
            self.queue([])
        else:
            super().do_GET()

    def queue(self, changes: list) -> None:
        try:
            self.answer(change_queue(changes))
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"queue: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            self.answer({"error": "the playlist file cannot be read or written"}, 500)

    def fields(self, most: int, **kinds: type):
        """These fields of the JSON that was sent; None when they are not there as they should be, and then that is answered."""
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > most:
            self.close_connection = True
            self.answer({"error": "too large"}, 413)
            return None
        try:
            sent = json.loads(self.rfile.read(int(size)))
            values = [sent[name] for name in kinds]
            if not all(isinstance(v, kind) for v, kind in zip(values, kinds.values())):
                raise ValueError("another kind")
        except (ValueError, KeyError, TypeError):
            self.answer({"error": "needs " + ", ".join(kinds)}, 400)
            return None
        return values

    def post_queue(self) -> None:
        sent = self.fields(MOST_BYTES, changes=list)
        if sent:
            self.queue(*sent)

    def post_find(self) -> None:
        sent = self.fields(4096, q=str)
        if sent:
            self.answer(find(*sent))

    def post_seen(self) -> None:
        sent = self.fields(MOST_BYTES, rev=str, changes=dict)
        if not sent:
            return
        try:
            self.answer(share(*sent))
        except (OSError, ValueError, TypeError) as e:
            print(f"seen: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            self.answer({"error": "the record of what was seen cannot be read or written"}, 500)

    def do_POST(self) -> None:
        if self.stranger():
            return
        if self.path == "/queue" and self.headers.get("X-Channels") == "1":
            self.post_queue()
            return
        if self.path == "/find" and self.headers.get("X-Channels") == "1":
            self.post_find()
            return
        if self.path == "/seen" and self.headers.get("X-Channels") == "1":
            self.post_seen()
            return
        if self.path != "/refresh" or self.headers.get("X-Channels") != "1":
            self.answer({"error": "not found"}, 404)
            return
        now = state()
        started = now["ready"]
        if started:
            start()
            now["running"] = True
        self.answer({**now, "started": started})


if __name__ == "__main__":
    if not PUBLIC.is_dir() or not REFRESH.is_file():
        sys.exit(f"server.py: expected {PUBLIC} and {REFRESH} next to this file")
    try:
        server = ThreadingHTTPServer((HOST, PORT), partial(Handler, directory=str(PUBLIC)))
    except OSError as e:
        sys.exit(f"Port {PORT} on {HOST} cannot be used ({e.strerror}). Try another one: PORT=8800 ./start.sh")
    threading.Thread(target=keep_fresh, daemon=True).start()
    print(f"Open http://{'localhost' if HOST in ('127.0.0.1', '0.0.0.0') else HOST}:{PORT}   (Ctrl-C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
