"""Finding any YouTube video (web/find.py), and /find on the server. Nothing is asked of YouTube."""

import importlib.util
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "web"
SERVER = WEB / "server.py"
ID = "J4NchHNPDTI"


@pytest.fixture
def finder(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(WEB))
    sys.modules.pop("find", None)
    import find

    monkeypatch.setattr(find, "STATE", tmp_path / "state")
    monkeypatch.setattr(find, "GAP", 0)
    return find


def fake(finder, monkeypatch, tmp_path, out="", err="", code=0):
    """A yt-dlp that prints this and notes how it was called."""
    (tmp_path / "out").write_text(out)
    (tmp_path / "err").write_text(err)
    script = tmp_path / "ytdlp.py"
    script.write_text(
        f"import sys,json\nopen({str(tmp_path / 'calls')!r},'a').write(json.dumps(sys.argv[1:])+'\\n')\n"
        f"sys.stdout.write(open({str(tmp_path / 'out')!r}).read());sys.stderr.write(open({str(tmp_path / 'err')!r}).read());sys.exit({code})\n"
    )
    monkeypatch.setattr(finder, "YTDLP", [sys.executable, str(script)])
    return lambda: [json.loads(x) for x in (tmp_path / "calls").read_text().splitlines()] if (tmp_path / "calls").exists() else []


def video(n, **more):
    return {"id": f"{n:011}", "title": f"T{n}", "channel": "C", "duration": 60.0, "url": f"https://www.youtube.com/watch?v={n:011}", **more}


@pytest.mark.parametrize("text", [
    f"https://www.youtube.com/watch?v={ID}", f"https://youtu.be/{ID}?si=abc", f"youtu.be/{ID}", f"https://m.youtube.com/watch?app=x&v={ID}&t=3s",
    f"https://www.youtube.com/live/{ID}", f"https://YouTube.com/embed/{ID}", f"youtube.com/watch?v={ID}&x=//a",
])
def test_links(finder, text):
    assert finder.link(text) == (ID, False)


def test_a_short_is_known_by_its_link(finder):
    assert finder.link(f"https://www.youtube.com/shorts/{ID}?feature=share") == (ID, True)


@pytest.mark.parametrize("text", [
    "rain sounds", ID, f"https://evil.example/watch?v={ID}", f"https://youtube.com.evil.example/watch?v={ID}", "https://[bad", "a//b",
])
def test_not_links(finder, text):
    assert finder.link(text) is None


@pytest.mark.parametrize("text", ["https://www.youtube.com/@someone", "https://www.youtube.com/playlist?list=PL1", "youtu.be/J4Nch", "https://www.youtube.com/watch?v=short", "youtu.be/"])
def test_a_link_to_no_video_is_never_searched_for(finder, monkeypatch, tmp_path, text):
    calls = fake(finder, monkeypatch, tmp_path, "{}")
    assert finder.find(text) == {"problem": "other"}
    assert calls() == []


@pytest.mark.parametrize("text", ["a\0b", "a\ud800"])
def test_a_character_no_command_can_carry(finder, text):
    assert finder.find(text) == {"problem": "failed"}


def test_searching_for_the_words_of_a_bot_check_is_no_bot_check(finder, monkeypatch, tmp_path):
    for words in ("not a bot", "HTTP Error 429"):
        fake(finder, monkeypatch, tmp_path, "", f"ERROR: [youtube:search] {words}: no network")
        assert finder.find(words) == {"problem": "failed"}


def test_an_error_with_an_empty_list_is_a_failure(finder, monkeypatch, tmp_path):
    fake(finder, monkeypatch, tmp_path, '{"entries": []}', "ERROR: no network", 1)
    assert finder.find("rain") == {"problem": "failed"}


def test_a_bot_check_counts_also_when_the_search_then_hangs(finder, monkeypatch):
    monkeypatch.setattr(finder, "LIMIT", 1)
    monkeypatch.setattr(finder, "YTDLP", ["/bin/sh", "-c", "echo 'HTTP Error 429: Too Many Requests' >&2; sleep 60"])
    assert finder.find("rain") == {"problem": "paused"}


def test_a_pause_that_begins_while_waiting_counts(finder, monkeypatch, tmp_path):
    calls = fake(finder, monkeypatch, tmp_path, '{"entries": []}')
    monkeypatch.setattr(finder, "GAP", 9)
    monkeypatch.setattr(finder, "last", time.time())
    finder.STATE.mkdir()
    monkeypatch.setattr(finder.time, "sleep", lambda s: (finder.STATE / "blocked-until").write_text(str(int(time.time()) + 99)))
    assert finder.find("rain") == {"problem": "paused"}
    assert calls() == []


def test_words_give_ten_videos_without_live_streams(finder, monkeypatch, tmp_path):
    entries = [video(0, duration=None), None, video(90, live_status="is_live"), video(1, duration=None, url="https://www.youtube.com/shorts/x"), *[video(n) for n in range(2, 15)]]
    calls = fake(finder, monkeypatch, tmp_path, json.dumps({"entries": entries}))
    found = finder.find("  rain   --exec x ")["videos"]
    assert len(found) == 10
    assert found[0] == {"id": f"{1:011}", "title": "T1", "who": "C", "seconds": 0, "short": True}
    assert calls()[0][-1] == "ytsearch15:rain --exec x"  # one argument, never an option


def test_the_same_words_ask_once(finder, monkeypatch, tmp_path):
    calls = fake(finder, monkeypatch, tmp_path, json.dumps({"entries": [video(1)]}))
    finder.find("rain"), finder.find("rain ")
    assert len(calls()) == 1


def test_a_bot_check_pauses_everything(finder, monkeypatch, tmp_path):
    calls = fake(finder, monkeypatch, tmp_path, "", "ERROR: Sign in to confirm you're not a bot")
    assert finder.find("rain") == {"problem": "paused"}
    until = int((finder.STATE / "blocked-until").read_text())  # a whole number: refresh.sh reads it
    assert 259000 < until - time.time() <= 259200
    assert (finder.STATE / "failed").read_text()  # the page says why the list stands still
    assert finder.find("snow") == {"problem": "paused"}
    assert len(calls()) == 1


def test_a_search_that_takes_too_long_leaves_nothing_running(finder, monkeypatch, tmp_path):
    child = tmp_path / "child"
    monkeypatch.setattr(finder, "LIMIT", 1)
    monkeypatch.setattr(finder, "YTDLP", ["/bin/sh", "-c", f"sleep 60 & echo $! > {child}; wait"])
    assert finder.find("rain") == {"problem": "failed"}
    time.sleep(0.2)
    with pytest.raises(ProcessLookupError):
        os.kill(int(child.read_text()), 0)


def test_a_failure_is_said_and_not_kept(finder, monkeypatch, tmp_path):
    calls = fake(finder, monkeypatch, tmp_path, "", "ERROR: no network")
    assert finder.find("rain") == finder.find("rain") == {"problem": "failed"}
    assert len(calls()) == 2
    assert not (finder.STATE / "blocked-until").exists()


@pytest.mark.parametrize(("code", "problem"), [(401, "closed"), (403, "closed"), (404, "gone"), (400, "gone"), (500, "failed")])
def test_a_link_that_cannot_be_had(finder, monkeypatch, code, problem):
    def refuse(url, timeout):
        raise urllib.error.HTTPError(url, code, "", {}, None)

    monkeypatch.setattr(finder.urllib.request, "urlopen", refuse)
    assert finder.find(f"https://youtu.be/{ID}") == {"problem": problem}


def test_a_very_long_link(finder, monkeypatch):
    monkeypatch.setattr(finder, "look_up", lambda video, short: video)
    assert finder.find(f"https://www.youtube.com/watch?si={'x' * 300}&v={ID}") == ID


def test_a_link_works_during_a_pause(finder, monkeypatch):
    finder.STATE.mkdir()
    (finder.STATE / "blocked-until").write_text(str(int(time.time()) + 99))
    monkeypatch.setattr(finder.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b'{"title": "Rain", "author_name": "F"}'))
    assert finder.find(f"https://youtu.be/{ID}")["videos"] == [{"id": ID, "title": "Rain", "who": "F", "seconds": 0}]


@pytest.fixture
def post(finder, monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("site_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "find", lambda text: {"videos": [], "asked": text})
    http = ThreadingHTTPServer(("127.0.0.1", 0), partial(module.Handler, directory=str(tmp_path)))
    threading.Thread(target=http.serve_forever, daemon=True).start()

    def post(data, headers=None):
        r = urllib.request.Request(f"http://127.0.0.1:{http.server_port}/find", data=data, headers={"X-Channels": "1"} if headers is None else headers)
        try:
            with urllib.request.urlopen(r, timeout=5) as a:
                return a.status, json.load(a)
        except urllib.error.HTTPError as e:
            return e.code, None

    yield post
    http.shutdown()


def test_the_server_answers(post):
    assert post('{"q": "雨声"}'.encode()) == (200, {"videos": [], "asked": "雨声"})


def test_only_this_page_may_search(post):
    assert post(b'{"q": "x"}', {})[0] == 404
    assert post(b'{"q": "x"}', {"X-Channels": "1", "Host": "evil.example"})[0] == 403


@pytest.mark.parametrize(("data", "code"), [(b"{}", 400), (b'{"q": 3}', 400), (b"[]", 400), (b"no", 400), (b"x" * 5000, 413)])
def test_what_is_not_a_question(post, data, code):
    assert post(data)[0] == code
