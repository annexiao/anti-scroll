"""The page's web server: the files in public/, the "refresh the list" button, and the refreshes in between.

    GET  /refresh   -> {"running": bool, "updated": <when videos.js was last written, epoch seconds, 0 = never>,
                        "wait": <seconds until a refresh is allowed, 0 = now>, "failed": "<last problem or ''>"}
    POST /refresh   -> starts refresh.sh in the background (same answer as GET, plus "started")

    HOST=0.0.0.0 PORT=8736 python web/server.py     HOST: 127.0.0.1 = this computer only (the default)

The POST must carry the header `X-Channels: 1`, which a page on another site cannot send without a preflight this
server never answers, so only this page's own button can start a refresh.
When and how often a refresh may run is decided in one place, refresh.sh (`--check`); this file asks it.
Needs PyYAML (for creators.py): start.sh supplies it.
"""

import json
import os
import subprocess
import sys
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from creators import refreshes_per_day

HERE = Path(__file__).resolve().parent
PUBLIC = HERE / "public"
REFRESH = HERE / "refresh.sh"
STATE = HERE.parent / "data" / "refresh-state"
HOST, PORT = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8736"))
DAY = 86400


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
        super().end_headers()

    def answer(self, body: dict, status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if self.path.split("?")[0] == "/refresh":
            self.answer(state())
        else:
            super().do_GET()

    def do_POST(self) -> None:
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
