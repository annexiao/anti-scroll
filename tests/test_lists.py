"""creators.yaml is checked, dates are honest, and each source ends up on the page the way it should.

    uv run --python 3.12 --no-project --with pytest --with pyyaml pytest
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "web"))

import build  # noqa: E402
import creators  # noqa: E402
import server  # noqa: E402
from fetch_dates import load, read, undated  # noqa: E402
from merge import combine, merge  # noqa: E402

GOOD = "{key: a, name: A, source: youtube, id: UCx, watch: long, show: 20}"


@pytest.fixture
def listing(tmp_path, monkeypatch):
    def write(text: str) -> None:
        file = tmp_path / "creators.yaml"
        file.write_text(text)
        monkeypatch.setattr(creators, "FILE", file)
    return write


def test_the_examples_in_the_repo_are_valid():
    assert {c["source"] for c in creators.load()} == {"youtube", "instagram"}
    assert {c["source"] for c in creators.listed()} == {"youtube"}, "only what works for everyone at once is on by default"
    assert len(creators.pinned()) == 3


@pytest.mark.parametrize("record", [
    GOOD.replace("youtube", "vimeo"),
    GOOD.replace("show: 20", "show: 21"),
    GOOD.replace("show: 20", "shw: 20"),
    GOOD.replace("id: UCx", "id: UCx/../y"),
    GOOD.replace("key: a", "key: a, key: b"),
    "{key: i, name: I, source: instagram, id: i, watch: reels, show: all, play: here}",
    GOOD.replace("id: UCx", "id: 1"),
    "{key: i, name: I, source: instagram, id: i, watch: reels, show: 20}",
])
def test_a_mistake_in_a_record_is_an_error(listing, record):
    listing(f"creators:\n  - {GOOD}\n")
    assert len(creators.load()) == 1
    listing(f"creators:\n  - {record}\n")
    with pytest.raises(ValueError):
        creators.load()


def test_a_pinned_video_needs_a_real_id(listing):
    listing(f"creators:\n  - {GOOD}\n")
    assert creators.pinned() == []
    listing(f"creators:\n  - {GOOD}\npinned:\n  - {{id: short, title: x}}\n")
    with pytest.raises(ValueError):
        creators.pinned()


def test_exact_date_beats_rounded_beats_neighbor():
    entries = [{"id": "a", "timestamp": 50}, {"id": "b", "timestamp": 40}, {"id": "c", "url": "https://www.youtube.com/shorts/c"}]
    assert build.dated(entries, {"a": 55}) == [{"at": 55}, {"at": 40, "about": True}, {"at": 40, "about": True}]


def test_a_long_video_never_borrows_a_date():
    assert build.dated([{"id": "a"}, {"id": "b", "url": "https://www.youtube.com/watch?v=b"}], {"a": 5}) == [{"at": 5}, {}]


def test_an_empty_entry_in_the_listing_is_skipped(tmp_path):
    f = tmp_path / "y.json"
    f.write_text(json.dumps({"entries": [None, {"id": "v", "title": "t", "duration": 5, "url": "u"}]}))
    assert [v["id"] for v in build.videos(f, {})] == ["v"]


def test_newest_is_the_first_dated_video_even_when_a_rough_time_is_later():
    assert build.newest({"videos": [{}, {"at": 7}, {"at": 9, "about": True}]}) == 7


def test_feed_reads_the_videos_time_not_the_channels():
    xml = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015">
    <published>2020-01-01T00:00:00+00:00</published>
    <entry><yt:videoId>x</yt:videoId><published>1970-01-01T00:01:00+00:00</published></entry></feed>"""
    assert read(xml) == {"x": 60}


@pytest.mark.parametrize("text", ["[]", "null", "{", '{"a": "x"}'])
def test_a_damaged_date_file_is_told_apart_from_a_missing_one(tmp_path, text):
    f = tmp_path / "dates.json"
    assert load(f) == {}
    f.write_text(text)
    assert load(f) is None


def test_a_creator_without_a_list_does_not_hide_the_others(tmp_path, listing, monkeypatch):
    listing(f"creators:\n  - {GOOD}\n  - {GOOD.replace('key: a, name: A', 'key: b, name: B')}\n")
    page = tmp_path / "web" / "public"
    page.mkdir(parents=True)
    monkeypatch.setattr(build, "__file__", str(tmp_path / "web" / "build.py"))
    assert build.main(tmp_path) == 1 and not (page / "videos.js").exists()
    entry = {"id": "v", "title": "</script>", "duration": 5, "url": "u"}
    (tmp_path / "a.json").write_text(json.dumps({"entries": [entry]}))
    assert build.main(tmp_path) == 0
    text = (page / "videos.js").read_text()
    assert '"name":"A"' in text and '"name":"B"' not in text and "</script>" not in text


def test_how_many_videos_are_fetched():
    line = lambda **c: creators.fetch_line({"key": "a", "id": "UCx", "watch": "long", "show": 20, **c})  # noqa: E731
    assert line() == "a UCx videos 300"
    assert line(show="all") == "a UCx videos 1000"
    assert line(watch="shorts") == line(watch="shorts", show="all") == "a UCx shorts 20"


def test_a_short_listing_goes_on_top_of_the_stored_one():
    old, new = ([{"id": i} for i in x] for x in ("cbxa", "dcb"))
    ids = lambda es: "".join(e["id"] for e in es)  # noqa: E731
    assert ids(merge(old, new)) == "dcbxa"
    assert ids(merge([{"id": i} for i in "cgbad"], new)) == "dcbga", "an old video that comes back on top costs no other"
    assert ids(merge([{"id": "z"}], new)) == "dcbz"
    assert ids(merge([], new)) == "dcb"


def test_videos_of_two_channels_are_never_mixed():
    page = lambda url, *ids: {"webpage_url": url, "entries": [*({"id": i} for i in ids), None]}  # noqa: E731
    assert [e["id"] for e in combine(page("/UCa/videos", "b", "a"), page("/UCa/videos", "c", "b"))["entries"]] == ["c", "b", "a"]
    assert combine(page("/UCold/videos", "x"), page("/UCa/videos", "c")) == page("/UCa/videos", "c")


def test_exact_dates_are_asked_only_for_a_creator_with_an_undated_video(tmp_path):
    def stored(*entries):
        (tmp_path / "a.json").write_text(json.dumps({"entries": list(entries)}))
        return undated({"key": "a"}, {"x": 1}, tmp_path)
    assert undated({"key": "a"}, {}, tmp_path), "no list yet"
    assert not stored({"id": "x", "duration": 5}, {"id": "premiere"})
    assert stored({"id": "y", "duration": 5}, {"id": "x", "duration": 5})
    assert stored({"id": "s", "url": "https://www.youtube.com/shorts/s"})
    assert not stored(*[{"id": "x", "duration": 5}] * 15, {"id": "old", "duration": 5}), "the feed only has 15"


@pytest.mark.parametrize("text, times", [("", 1), ("refreshes_per_day: 6", 6), ("refreshes_per_day : 6", 6), ("refreshes_per_day: 12  # often", 12)])
def test_refreshes_per_day(listing, text, times):
    listing(f"{text}\ncreators:\n  - {GOOD}\n")
    assert creators.refreshes_per_day() == times and server.gap() == 86400 / times


@pytest.mark.parametrize("value", ["0", "13", "often", "true", "2.5"])
def test_a_wrong_refreshes_per_day_is_reported_and_the_server_goes_on(listing, value):
    listing(f"refreshes_per_day: {value}\ncreators:\n  - {GOOD}\n")
    assert server.gap() == 86400
    with pytest.raises(ValueError):
        creators.refreshes_per_day()
