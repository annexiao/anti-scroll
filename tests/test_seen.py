"""What was seen, shared by the devices: web/seen.py, /seen on the server, and public/seen.js."""

import importlib.util
import json
import os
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
WEB = ROOT / "web"
SERVER = WEB / "server.py"


@pytest.fixture
def seen(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(WEB))
    import seen

    monkeypatch.setattr(seen, "SEEN", tmp_path / "data" / "seen.json")
    return seen


@pytest.mark.parametrize(("old", "new", "then"), [
    ("", "cba", "cba"),
    ("cba", "", "cba"),
    ("cba", "edcb", "edcba"),  # opened later
    ("edcb", "cba", "edcba"),  # an older list, sent later: nothing comes back as new
    ("cba", "zyx", "zyx"),  # a long gap: what lies between them must not count as new
    ("cba", "cba", "cba"),
])
def test_which_record_wins(seen, old, new, then):
    assert "".join(seen.later(list(old), list(new), {})) == then


@pytest.mark.parametrize(("old", "new", "then"), [
    ("dba", "cba", "dbac"),  # c has been deleted: the device that still shows it has the older list
    ("zyx", "cba", "zyx"),  # opened long ago, sent only now
    ("cba", "zyx", "zyx"),
    ("zyx", "qqq", "qqq"),  # nothing of it is on the list: as without one
])
def test_the_newest_list_tells_which_is_newer(seen, old, new, then):
    assert "".join(seen.later(list(old), list(new), {i: n for n, i in enumerate("zyxwvutsdba")})) == then


@pytest.mark.parametrize("text", ["const CREATORS = %s;\n", "window.CREATORS = %s;\nwindow.PINNED = [];\n"])
def test_the_list_is_read_as_the_page_gets_it(seen, monkeypatch, tmp_path, text):
    monkeypatch.setattr(seen, "LIST", tmp_path / "videos.js")
    assert seen.places() == {}
    seen.LIST.write_text(text % json.dumps([{"name": "甲", "videos": [{"id": "b"}, {"id": "a"}]}]))
    assert seen.places() == {"甲": {"b": 0, "a": 1}}
    seen.LIST.write_text("broken")
    os.utime(seen.LIST, (1, 1))
    assert seen.places() == {}


def test_it_is_kept_and_only_sent_when_it_changed(seen):
    first = seen.share("", {"A": ["a1"], "甲": ["b1"]})
    assert first["seen"] == {"A": ["a1"], "甲": ["b1"]}
    assert seen.share(first["rev"], {}) == {"rev": first["rev"]}
    assert seen.share("", {}) == first
    assert seen.share(first["rev"], {"A": ["a1"]}) == first  # nothing new, but it is told what counts
    second = seen.share(first["rev"], {"A": ["a2", "a1"]})
    assert second["rev"] != first["rev"] and second["seen"]["A"] == ["a2", "a1"]


def test_odd_input_is_left_out(seen):
    assert seen.share("", {"A": ["ok", 3, "<x>", None], "B": "no", "": ["x"]})["seen"] == {"A": ["ok"]}
    assert len(seen.share("", {"C": [f"v{n}" for n in range(99)]})["seen"]["C"]) == 40


def test_a_damaged_file_is_not_written_over(seen):
    seen.SEEN.parent.mkdir()
    seen.SEEN.write_text("[1")
    with pytest.raises(ValueError):
        seen.share("", {"A": ["a"]})
    assert seen.SEEN.read_text() == "[1"


@pytest.fixture
def post(seen, tmp_path):
    spec = importlib.util.spec_from_file_location("site_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    http = ThreadingHTTPServer(("127.0.0.1", 0), partial(module.Handler, directory=str(tmp_path)))
    threading.Thread(target=http.serve_forever, daemon=True).start()

    def post(data, headers=None):
        r = urllib.request.Request(f"http://127.0.0.1:{http.server_port}/seen", data=data, headers={"X-Channels": "1"} if headers is None else headers)
        try:
            with urllib.request.urlopen(r, timeout=5) as a:
                return a.status, json.load(a)
        except urllib.error.HTTPError as e:
            return e.code, None

    yield post
    http.shutdown()


def test_the_server(post, seen):
    code, body = post(b'{"rev": "", "changes": {"A": ["a1"]}}')
    assert code == 200 and body["seen"] == {"A": ["a1"]}
    assert post(json.dumps({"rev": body["rev"], "changes": {}}).encode()) == (200, {"rev": body["rev"]})
    assert post(b'{"rev": "", "changes": {}}', {})[0] == 404
    for bad in (b"{}", b"[]", b"x", b'{"rev": 1, "changes": {}}', b'{"rev": "", "changes": []}'):
        assert post(bad)[0] == 400
    seen.SEEN.write_text("broken")
    assert post(b'{"rev": "", "changes": {}}')[0] == 500


DEVICES = r"""
require(process.argv[1]);
let server = {}, rev = 0, down = false, sends = 0;
const wait = () => new Promise(r => setTimeout(r, 5));
function device(known, state) {
  const d = { known, state, changes: 0 };
  d.s = Seen.device({ get: () => d.state ?? null, put: s => { if (!d.full) d.state = JSON.parse(JSON.stringify(s)); }, known: () => d.known, keep: k => { d.known = k; }, changed: () => d.changes++,
    send: async (r, c) => { sends++; if (down) return { status: 0 }; await wait(); for (const k in c) { server[k] = c[k]; rev++; } return { status: 200, body: r === 'r' + rev ? { rev: r } : { rev: 'r' + rev, seen: { ...server } } }; } });
  return d;
}
const is = (a, b, what) => { if (JSON.stringify(a) !== JSON.stringify(b)) { console.log('FAIL', what, JSON.stringify(a)); process.exitCode = 1; } };
(async () => {
  const tv = device({ A: ['a2'], B: ['b1'] }); await tv.s.sync(); is(server, { A: ['a2'], B: ['b1'] }, 'what a device already knew is brought');
  const mac = device({}); mac.known = { A: ['a1'], C: ['default'] }; await mac.s.sync();
  is(server.C, undefined, 'defaults are not brought'); is(mac.known.A, ['a2'], 'and give way'); is(mac.known.C, ['default'], 'a default stays when nobody knows better'); is(mac.changes, 1, 'told once');
  await mac.s.sync(); is(mac.changes, 1, 'not told again');
  tv.s.mark({ B: ['b2'] }); await wait(); await wait(); await mac.s.sync(); is(mac.known.B, ['b2'], 'opened on the other one');
  down = true; mac.s.mark({ A: ['a3'] }); await wait(); is(mac.known.A, ['a3'], 'seen here at once'); is(mac.state.pending, { A: ['a3'] }, 'and waits');
  down = false; await mac.s.sync(); is(server.A, ['a3'], 'and is sent later'); is(mac.state.pending, {}, 'nothing waits');
  const many = device(Object.fromEntries([...Array(25)].map((_, n) => ['N' + n, ['x']]))); sends = 0; await many.s.sync(); is([sends, Object.keys(many.state.pending).length], [3, 0], 'many go in parts');
  const full = device({}); full.full = true; full.state = null; full.s.mark({ Z: ['z'] }); for (let i = 0; i < 9; i++) await wait(); is(server.Z, ['z'], 'a full storage still sends');
  const p = tv.s.sync(); tv.s.mark({ B: ['b3'] }); await p; for (let i = 0; i < 5; i++) await wait(); is([tv.known.B, server.B], [['b3'], ['b3']], 'opened while an answer was on its way');
})();
"""


def test_the_devices_side():
    done = subprocess.run(["node", "-e", DEVICES, str(WEB / "public" / "seen.js")], capture_output=True, text=True, timeout=20)
    assert (done.returncode, done.stdout + done.stderr) == (0, "")
