"""The shared playlist: the rules in Python and in playlist.js, and the server around them."""

import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))

import playlist  # noqa: E402
import server  # noqa: E402

CASES = json.loads((ROOT / "tests" / "playlist-cases.json").read_text())


def entry(letter: str) -> dict:
    return {"key": letter, "id": "video-" + letter, "title": letter}


def full(change: dict) -> dict:
    video = change.get("video")
    return {**{k: v for k, v in change.items() if k != "video"}, **({"entry": entry(video)} if video else {})}


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(playlist, "QUEUE", tmp_path / "data" / "queue.json")
    return playlist


@pytest.fixture
def ask(files, tmp_path):
    http = ThreadingHTTPServer(("127.0.0.1", 0), partial(server.Handler, directory=str(tmp_path)))
    threading.Thread(target=http.serve_forever, daemon=True).start()

    def ask(changes=None, headers=None, raw=None):
        data = raw if raw is not None else None if changes is None else json.dumps({"changes": changes}).encode()
        request = urllib.request.Request(f"http://127.0.0.1:{http.server_port}/queue", data=data, headers={"X-Channels": "1"} if headers is None else headers)
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, None

    yield ask
    http.shutdown()


def letters(answer) -> str:
    return "".join(x["key"] for x in answer[1]["entries"])


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_rules_in_python(case):
    removed = ["video-" + x for x in case.get("removed", "")]
    after = playlist.apply([entry(x) for x in case["list"]], full(case["change"]), removed)
    assert "".join(x["key"] for x in after) == case["then"]


def test_rules_in_playlist_js():
    script = """
    require(process.argv[1]); const cases = require(process.argv[2]), entry = k => ({ key: k, id: 'video-' + k, title: k });
    for (const c of cases) { const { video, ...rest } = c.change; if (video) rest.entry = entry(video);
      const got = Playlist.apply([...c.list].map(entry), rest, [...(c.removed || '')].map(x => 'video-' + x)).map(x => x.key).join('');
      if (got !== c.then) { console.log(c.name, got, 'not', c.then); process.exitCode = 1; } }
    """
    r = subprocess.run(["node", "-e", script, str(ROOT / "web/public/playlist.js"), str(ROOT / "tests/playlist-cases.json")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_empty_at_first_then_kept(ask, files):
    assert ask()[0] == 200 and ask()[1]["entries"] == []
    assert letters(ask([{"n": "1", "op": "add", "entry": entry("A")}, {"n": "2", "op": "add", "entry": entry("B")}])) == "BA"
    assert letters(ask()) == "BA" and [x["key"] for x in json.loads(files.QUEUE.read_text())["entries"]] == ["B", "A"]


def test_a_change_sent_again_after_a_lost_answer_counts_once(ask):
    add = {"n": "1", "op": "add", "entry": entry("A")}
    ask([add]); ask([{"n": "2", "op": "remove", "key": "A"}])
    assert letters(ask([add])) == ""


def test_finishing_an_old_entry_leaves_the_video_added_again(ask):
    ask([{"n": "1", "op": "add", "entry": entry("A")}, {"n": "2", "op": "remove", "key": "A"}, {"n": "3", "op": "add", "entry": {**entry("A"), "key": "new"}}])
    assert [x["key"] for x in ask([{"n": "4", "op": "remove", "key": "A"}])[1]["entries"]] == ["new"]


def test_the_first_time_does_not_bring_back_what_was_removed(ask):
    ask([{"n": "1", "op": "add", "entry": entry("A")}, {"n": "2", "op": "remove", "key": "A"}])
    old = [{"n": "x" + k, "op": "add", "first": True, "last": True, "entry": {**entry(k), "key": "old" + k}} for k in "AB"]
    assert [x["id"] for x in ask(old)[1]["entries"]] == ["video-B"]


def test_a_useless_change_does_not_stop_the_others(ask):
    bad = [None, 5, {"n": "1", "op": "add"}, {"n": "2", "op": "add", "entry": {"id": 3}}, {"op": "add", "entry": entry("X")}]
    assert letters(ask([*bad, {"n": "3", "op": "add", "entry": entry("A")}])) == "A"


def test_refused_requests(ask):
    assert ask([{"n": "1", "op": "add", "entry": entry("A")}], headers={})[0] == 404
    assert ask(raw=b"not json")[0] == 400 and ask(raw=b'{"changes": 3}')[0] == 400
    assert ask(headers={"X-Channels": "1", "Content-Length": str(512 * 1024 + 1)}, raw=b"x")[0] == 413
    assert letters(ask()) == ""


def test_a_damaged_file_is_never_written_over(ask, files):
    files.QUEUE.parent.mkdir(); files.QUEUE.write_text('{"entries": [')
    assert ask()[0] == 500 and ask([{"n": "1", "op": "add", "entry": entry("A")}])[0] == 500
    assert files.QUEUE.read_text() == '{"entries": ['


@pytest.mark.parametrize("text", ['{"entries": [5], "done": [], "removed": []}', '{"entries": [{"id": "x"}], "done": [], "removed": []}', "[]"])
def test_a_file_with_odd_entries_is_damaged_too(ask, files, text):
    files.QUEUE.parent.mkdir(); files.QUEUE.write_text(text)
    assert ask([{"n": "1", "op": "add", "entry": entry("A")}])[0] == 500 and files.QUEUE.read_text() == text


def test_each_change_raises_the_number_and_a_new_file_has_a_new_name(ask, files):
    first = ask([{"n": "1", "op": "add", "entry": entry("A")}])[1]; second = ask([{"n": "2", "op": "remove", "key": "A"}])[1]
    assert second["rev"] > first["rev"] and second["born"] == first["born"] and ask()[1] == second
    files.QUEUE.unlink(); assert ask([{"n": "3", "op": "add", "entry": entry("A")}])[1]["born"] != first["born"]


def test_only_known_fields_of_sensible_size_are_kept(ask):
    odd = {**entry("A"), "seconds": 60, "short": True, "file": "https://elsewhere.example/a.m4a", "cover": "stretch.jpg", "who": "w" * 900, "more": "x"}
    got = ask([{"n": "1", "op": "add", "entry": odd}])[1]["entries"][0]
    assert got == {"key": "A", "id": "video-A", "title": "A", "seconds": 60, "short": True, "cover": "stretch.jpg", "who": "w" * 300}


@pytest.mark.parametrize("seconds", ["NaN", "Infinity", "-5", "1e99", "true"])
def test_a_length_that_is_no_length_is_left_out(ask, seconds):
    raw = '{"changes": [{"n": "1", "op": "add", "entry": {"key": "A", "id": "video-A", "title": "A", "seconds": %s}}]}' % seconds
    assert ask(raw=raw.encode())[1]["entries"] == [entry("A")]


@pytest.mark.parametrize("bad", ["a?b", "../x", "a#b", "a b", ""])
def test_an_id_that_youtube_never_has_is_ignored(ask, bad):
    assert letters(ask([{"n": "1", "op": "add", "entry": {**entry("A"), "id": bad}}])) == ""


def test_a_change_with_an_endless_number_is_ignored(ask, files):
    assert letters(ask([{"n": "x" * 5000, "op": "add", "entry": entry("A")}, {"n": "", "op": "add", "entry": entry("B")}])) == ""


@pytest.mark.parametrize("host, fine", [("localhost:8736", True), ("192.168.1.20:8736", True), ("[::1]:8736", True), ("my-mac:8736", True), ("my-mac.local", True), ("my-mac.lan", True), ("nas.home.arpa:8736", True), ("lan", True),
                                        ("my-mac.tail1234.ts.net:8736", True), ("evil.example:8736", False), ("192.168.1.20.evil.example", False), ("", False)])
def test_only_names_of_a_home_network(ask, host, fine):
    """A page on another site can point its own name at this computer (DNS rebinding). Then the browser sends that name."""
    status = ask([{"n": "1", "op": "add", "entry": entry("A")}], headers={"X-Channels": "1", "Host": host})[0]
    assert status == (200 if fine else 403)


def test_two_devices_at_once_lose_nothing(ask):
    jobs = [threading.Thread(target=ask, args=([{"n": f"{d}{i}", "op": "add", "entry": entry(f"{d}{i}")}],)) for d in "ab" for i in range(10)]
    [j.start() for j in jobs]; [j.join() for j in jobs]
    assert len(ask()[1]["entries"]) == 20


def test_before_the_first_change_every_answer_names_the_same_list(ask):
    assert ask()[1]["born"] == ask()[1]["born"] == ask([{"n": "1", "op": "add", "entry": entry("A")}])[1]["born"]


def test_no_more_than_2000(ask):
    ask([{"n": str(i), "op": "add", "entry": entry(str(i))} for i in range(2005)])
    assert len(ask()[1]["entries"]) == 2000
