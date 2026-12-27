"""The fetchers stop when a site refuses, and never lose a list they already have. No test touches the network."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "web"))

import fetch_instagram as insta  # noqa: E402
import instagram_token as token  # noqa: E402


@pytest.fixture
def meta(tmp_path, monkeypatch):
    """A local stand-in for graph.facebook.com. `good` = the tokens Business Discovery accepts."""
    good = set()

    class Api(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            status, body = 200, {}
            if url.path == "/oauth/access_token":
                body = {"access_token": "long"} if q["fb_exchange_token"] == "short" else {}
            elif url.path == "/22":
                body = {"access_token": "PAGE-TOKEN", "instagram_business_account": {"id": "33"}}
            elif url.path == "/debug_token":
                body = {"data": {"expires_at": 0, "data_access_expires_at": 9999999999}}
            elif url.path == "/33" and q["access_token"] in good:
                post = {"permalink": "https://www.instagram.com/reel/abc/", "media_product_type": "REELS", "timestamp": "", "caption": "c"}
                body = {"business_discovery": {"media": {"data": [post, {**post, "media_product_type": "FEED"}]}}}
            else:
                status, body = 400, {"error": {"code": 190, "message": "SECRET " + self.path}}
            data = json.dumps(body).encode()
            self.send_response(status)
            self.end_headers()
            self.wfile.write(data)

    server = HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = tmp_path / "conf" / "instagram.env"
    for module in (insta, token):
        monkeypatch.setattr(module, "API", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setattr(module, "ENV", env)
    monkeypatch.setattr(insta, "ROOT", tmp_path)
    monkeypatch.setattr(insta, "listed", lambda: [{"key": "nasa", "id": "nasa", "source": "instagram"}])
    answers = iter(["11", "22"])
    hidden = iter(["app-secret", "short"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(token.getpass, "getpass", lambda _: next(hidden))
    yield good, env
    server.shutdown()


def test_the_page_token_is_stored_privately_and_works(meta, tmp_path, capsys):
    good, env = meta
    good.add("PAGE-TOKEN")
    assert token.main() == 0
    assert env.stat().st_mode & 0o777 == 0o600
    assert "IG_TOKEN='PAGE-TOKEN'" in env.read_text() and "app-secret" not in env.read_text()
    assert insta.main() == 0
    assert [e["code"] for e in json.loads((tmp_path / "data/channels/nasa.json").read_text())["entries"]] == ["abc"]
    assert "PAGE-TOKEN" not in capsys.readouterr().out


def test_a_token_that_does_not_work_is_not_stored(meta, capsys):
    _, env = meta
    assert token.main() == 1 and not env.exists()
    assert "SECRET" not in capsys.readouterr().out


def test_a_refused_token_is_reported_without_leaking_it(meta, capsys):
    _, env = meta
    assert insta.main() == 4
    env.parent.mkdir()
    env.write_text("IG_TOKEN='old-token'\nIG_USER_ID=33\n")
    assert insta.main() == 4
    out = capsys.readouterr().out
    assert "error 190" in out and "old-token" not in out and "SECRET" not in out
