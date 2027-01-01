"""What happens when things go wrong: each case plays the real page against a stand-in for YouTube and a clock that can jump.

    uv run --no-project --with playwright==1.63.0 python tests/behavior.py [case]...
"""

import json
import sys
import time
from urllib.parse import parse_qs, urlparse
from concurrent.futures import ProcessPoolExecutor

from playwright.sync_api import sync_playwright
from screens import ASSETS, KINDS

LIST = "const CREATORS = " + json.dumps([{"name": "One", "videos": [{"id": f"vid{i}", "title": f"Video {i}", "seconds": 600} for i in range(6)]}]) + ";\n"
# window.yt[i]: every player made. mode: how the next ones behave.
YOUTUBE = """window.yt=[];window.mode??='play';window.YT={Player:function(box,o){const f=document.createElement('iframe');f.width=o.width;f.height=o.height;box.replaceWith(f);
let s=-1,t=o.playerVars.start,load=0;const me=this;const set=x=>{s=x;o.events.onStateChange({data:x})};
Object.assign(me,{o,set,late:o.events,calls:[],time:x=>{t=x},load:x=>{load=x},state:()=>s,getPlayerState:()=>s,getCurrentTime:()=>t,getVideoLoadedFraction:()=>load,getPlaybackQuality:()=>me.q||'hd720',
playVideo:()=>{me.calls.push('play');if(mode==='play')set(1);else if(mode==='buffer')set(3)},pauseVideo:()=>{me.calls.push('pause');set(2)},seekTo:x=>{t=x;me.calls.push('seek '+Math.round(x))},getDuration:()=>600,setPlaybackRate:x=>{me.rate=x;me.calls.push('rate '+x)},destroy:()=>{me.calls.push('destroy');f.remove()},getOptions:()=>me.parts||[],getOption:(p,n)=>n==='tracklist'?me.list||[]:n==='track'?me.own||{}:{},setOption:(...a)=>{me.calls.push(a[0]+'/'+a[1]+'/'+JSON.stringify(a[2]))},unloadModule:x=>{me.calls.push('unload '+x)}});
yt.push(me);setTimeout(()=>o.events.onReady({}),50)}};window.onYouTubeIframeAPIReady();"""

# Started first, so that they do not run alone at the end.
SLOW = {"full_storage_does_not_block_back_home_or_the_timer", "sleep_timer_holds_through_home_and_wakes_on_a_list", "home_while_loading_then_back_much_later"}


class App:
    def __init__(self, browser, script="ok", fresh=LIST, saved=None, keep=200):
        self.server, self.queue_down, self.asked = [], False, 0
        self.seen, self.sent = {}, []
        self.script, self.fresh, self.saved, self.keep, self.calls, self.held = script, fresh, saved, keep, [], []
        self.page = browser.new_context(viewport={"width": 960, "height": 540}).new_page()
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.clock.install()
        self.page.route("**/*", self.answer)
        self.page.goto("https://io.github.annexiao.antiscroll/index.html")
        self.page.wait_for_timeout(150)

    def answer(self, route):
        url = route.request.url
        if "iframe_api" in url:
            self.calls.append("script")
            return self.held.append(route) if self.script == "hang" else route.fulfill(content_type="text/javascript", body=YOUTUBE)
        if "io.github.annexiao.antiscroll" not in url:
            return route.abort()
        path = url.split("io.github.annexiao.antiscroll", 1)[1]
        self.calls.append(path)
        assert route.request.headers.get("x-app") == "{{pass}}" or not path.startswith(("/list/", "/app/", "/queue", "/seen?")), path + " without the pass"
        if path == "/list/saved":
            return route.fulfill(body=self.saved, headers={"X-Saved-At": "1798600000000"}) if self.saved else route.fulfill(status=404)
        if path == "/list/fresh":
            if self.fresh == "hang":
                return self.held.append(route)
            return route.fulfill(body=self.fresh, headers={"X-Pending": "7"}) if self.fresh else route.fulfill(status=502)
        if path.startswith("/list/keep"):
            return route.fulfill(status=self.keep)
        if path.startswith("/queue"):
            return self.queue(route, url)
        if path.startswith("/seen?"):
            sent = json.loads(parse_qs(urlparse(url).query)["sent"][0])
            self.sent.append(sent["changes"]); self.seen.update(sent["changes"])
            return route.fulfill(json={"status": 200, "body": {"rev": str(len(json.dumps(self.seen))), "seen": self.seen}})
        if path.startswith("/app/"):
            return route.fulfill(body="")
        f = ASSETS / path.lstrip("/")
        return route.fulfill(content_type=KINDS[f.suffix], body=f.read_text())

    def queue(self, route, url):
        self.asked += 1
        if self.queue_down:
            return route.fulfill(json={"status": 0})
        for c in json.loads(parse_qs(urlparse(url).query).get("changes", ["[]"])[0]):
            q, ids = self.server, [x["key"] for x in self.server]
            if c["op"] == "add" and c["entry"]["id"] not in [x["id"] for x in q]:
                q.insert(len(q) if c.get("last") else 0, c["entry"])
            if c["op"] in ("remove", "move") and c["key"] in ids:
                e = q.pop(ids.index(c["key"]))
                if c["op"] == "move":
                    q.insert(next((i for i, x in enumerate(q) if x["key"] == c["before"]), len(q)), e)
        return route.fulfill(json={"status": 200, "body": {"entries": self.server}})

    def hold_ok(self):
        self.js("onKey('ok',0);onKey('ok',1)"); self.run(0.7); self.js("onKeyUp('ok')"); self.page.wait_for_timeout(60)

    def sync(self):
        self.run(15.1); self.page.wait_for_timeout(80)

    def line(self):
        return "".join(x["id"][-1] for x in self.server)

    def js(self, code):
        return self.page.evaluate(code)

    def keys(self, *names):
        for n in names:
            self.js(f"onKey('{n}');onKeyUp('{n}')")
        self.page.wait_for_timeout(60)

    def run(self, seconds):
        self.page.clock.run_for(int(seconds * 1000))
        self.page.wait_for_timeout(60)

    def play(self):
        self.keys("right", "ok")
        self.run(1)

    def text(self, sel):
        return self.page.inner_text(sel)

    def pos(self, i=0):
        return self.js(f"localStorage.getItem('pos:vid{i}')")


FAILED = "This video cannot be played here"
CASES = []
case = CASES.append


@case
def down_shows_the_time_and_the_video_goes_on(b):
    a = App(b); a.play(); a.js("yt[0].time(75)"); before = a.js("yt[0].calls.length")
    a.keys("down"); assert "1:15" in a.text("#note") and "10:00" in a.text("#note") and "captions" in a.text("#note")
    assert a.js("yt[0].calls.length") == before and a.js("yt[0].state()") == 1, "nothing is asked of the player"
    a.js("yt[0].time(77)"); a.run(1.1); assert "1:17" in a.text("#note"), "the time goes on"
    a.run(5); assert not a.page.locator("#note").is_visible()
    a.keys("down"); assert "1:17" in a.text("#note") and a.js("localStorage.getItem('captions')") is None, "later it is the time again"
    a.js("yt[0].time(600)"); a.keys("up"); assert a.page.locator(".speeds").is_visible(); a.keys("down"); assert a.page.locator(".seek").is_visible()


@case
def down_before_it_plays_or_during_a_jump_does_nothing(b):
    a = App(b); a.js("window.mode='none'"); a.keys("right", "ok"); a.run(1); a.keys("down"); assert not a.page.locator("#note").is_visible()
    a.keys("back"); a.js("window.mode='play'"); a.keys("ok"); a.run(1); a.js("onKey('right',0)"); a.keys("down")
    assert not a.page.locator(".peek").is_visible() and a.js("localStorage.getItem('captions')") is None


@case
def red_numbers_are_shared(b):
    fresh = LIST.replace('"seconds": 600}', '"seconds": 600, "at": 9000000000}')
    a = App(b, fresh=fresh); a.page.wait_for_timeout(80)
    name = a.js("document.querySelectorAll('#rows .row')[2].querySelector('span').textContent")
    assert a.text("#rows .new") == "6" and not any(name in c for c in a.sent)  # its own guess is not told
    a.seen[name] = [f"vid{i}" for i in range(6)]; a.sync()
    assert a.page.locator("#rows .new").count() == 0
    a.seen.clear(); a.keys("right"); a.page.wait_for_timeout(80)
    assert a.seen.get(name) == [f"vid{i}" for i in range(6)]


@case
def broken_download_keeps_the_good_list(b):
    a = App(b, fresh='const CREATORS = [{"name":"x","videos":[{"id":true}]}];', saved=LIST)
    assert "One" in a.text("#rows") and not any(c.startswith("/list/keep") for c in a.calls)


@case
def saved_list_shows_while_the_fresh_one_is_on_its_way(b):
    a = App(b, fresh="hang", saved=LIST)
    assert "One" in a.text("#rows") and not a.page.locator("#stale").is_visible()


@case
def the_page_keeps_exactly_the_download_it_read(b):
    assert "/list/keep?id=7" in App(b).calls


@case
def no_wrong_date_when_nothing_was_saved(b):
    a = App(b, keep=502)
    a.fresh = None
    a.js("onShow()")
    a.page.wait_for_timeout(100)
    assert "Cannot reach" in a.text("#stale") and "from" not in a.text("#stale")


@case
def a_hanging_script_can_be_tried_again(b):
    a = App(b, script="hang")
    a.play(); a.run(40)
    assert FAILED in a.text("#say")
    a.keys("back"); a.script = "ok"; a.keys("ok"); a.run(1); a.run(1)
    assert a.calls.count("script") == 2 and a.js("yt.at(-1).state()") == 1


@case
def failed_video_says_so_and_back_returns(b):
    a = App(b); a.play()
    a.js("yt[0].late.onError({data:150})"); a.run(1)
    assert FAILED in a.text("#say") and a.page.locator("iframe").count() == 0
    a.keys("back"); assert a.page.locator(".card.focus").count() == 1


@case
def resumes_where_it_was(b):
    a = App(b); a.play(); a.js("yt[0].time(182)"); a.keys("back"); a.keys("ok"); a.run(1)
    assert a.js("[yt.at(-1).o.videoId,yt.at(-1).o.playerVars.start]") == ["vid0", 182]


@case
def every_video_starts_at_480p(b):
    a = App(b); a.play(); assert a.js("[yt[0].o.width,yt[0].o.height]") == [356, 200]
    a.keys("back"); a.play(); assert a.js("[yt[1].o.width,yt[1].o.height]") == [356, 200]


@case
def a_second_frame_that_never_plays_fails_and_keeps_the_position(b):
    a = App(b); a.play(); a.js("yt[0].time(182)"); a.run(6); a.js("mode='buffer';yt[0].set(3)"); a.run(35)
    assert a.js("yt.length") == 2 and a.js("[yt[1].o.width,yt[1].o.height,yt[1].o.playerVars.start]") == [356, 200, 182]
    a.js("yt[1].time(2)"); a.run(70)
    assert FAILED in a.text("#say") and a.pos() == "182", (a.text("#say"), a.pos())


@case
def endless_buffering_ends_with_a_message(b):
    a = App(b); a.play(); a.js("yt[0].time(100)"); a.run(6); a.js("mode='buffer';yt[0].set(3)"); a.run(120)
    assert FAILED in a.text("#say") and a.pos() == "100"


@case
def slow_loading_that_moves_on_is_left_alone(b):
    a = App(b); a.js("mode='buffer'"); a.js("window.mode='buffer'"); a.play()
    for i in range(1, 20):
        a.js(f"yt[0].load({i / 100})"); a.run(5)
    assert FAILED not in a.text("#say")


@case
def a_pause_may_last(b):
    a = App(b); a.play(); a.keys("ok"); a.run(300)
    assert a.js("yt[0].state()") == 2 and FAILED not in a.text("#say")


@case
def short_hiccups_do_not_change_the_picture(b):
    a = App(b); a.play(); a.run(12)
    for _ in range(4):
        a.js("yt[0].set(3)"); a.run(0.5); a.js("yt[0].set(1)"); a.run(5.5)
    assert a.js("yt.length") == 1


@case
def home_while_loading_then_back_much_later(b):
    a = App(b); a.js("window.mode='wait'"); a.play(); a.js("onHide()"); a.run(600); a.js("onShow();mode='play'"); a.run(2)
    assert a.js("yt[0].state()") != 1, "started by itself"
    a.js("mode='buffer'"); a.keys("ok"); a.run(3)
    assert FAILED not in a.text("#say"), "gave up at once"
    a.js("yt[0].set(1)"); a.run(1)
    assert a.js("yt[0].state()") == 1 and FAILED not in a.text("#say")


@case
def full_storage_does_not_block_back_home_or_the_timer(b):
    full = "Storage.prototype.setItem=()=>{throw new DOMException('full','QuotaExceededError')};0"
    a = App(b); a.play(); a.js("yt[0].time(50)"); a.js(full); a.js("onHide()"); assert "pause" in a.js("yt[0].calls")
    a.js("onShow()"); a.keys("ok"); a.keys("back"); assert "destroy" in a.js("yt[0].calls") and a.page.locator(".card.focus").count() == 1
    a = App(b); a.keys("up", "up", "ok", "ok"); a.keys("down", "down"); a.play(); a.js(full); a.run(31 * 60)
    assert a.page.locator("#dark").is_visible() and "destroy" in a.js("yt[0].calls")


@case
def late_news_from_the_first_video_does_not_touch_the_second(b):
    a = App(b); a.play(); a.keys("back"); a.keys("right", "ok"); a.run(1)
    a.js("yt[0].late.onError({data:5});yt[0].late.onStateChange({data:0});yt[0].late.onReady({})"); a.run(1)
    assert a.js("yt[1].o.videoId") == "vid1" and a.js("yt[1].state()") == 1 and FAILED not in a.text("#say")


@case
def sleep_timer_holds_through_home_and_wakes_on_a_list(b):
    a = App(b); a.keys("up", "up", "ok", "ok"); a.keys("down", "down"); a.play(); a.js("onHide()"); a.run(31 * 60); a.js("onShow()"); a.run(1)
    assert a.page.locator("#list").is_visible() and not a.page.locator("iframe").count()


@case
def captions_are_switched_off_when_they_load(b):
    a = App(b); a.play(); a.js("yt[0].late.onApiChange({})"); assert not [c for c in a.js("yt[0].calls") if "captions" in c]
    a.js("yt[0].own={languageCode:'en'};yt[0].parts=['captions'];yt[0].late.onApiChange({})"); assert "captions/track/{}" in a.js("yt[0].calls")


SHOWN = "document.querySelector('#note .on')?.textContent"
LAST = "yt.at(-1).calls.filter(c=>c.startsWith('captions/')).at(-1)"
ROW = "[...document.querySelectorAll('#note .choices span')].map(x=>x.textContent).join()"
AUTO = "{languageCode:'en',languageName:'English (auto-generated)',kind:'asr',is_translateable:true}"


def captioned(a, own=AUTO, listed="[]"):
    a.js(f"yt.at(-1).own={own};yt.at(-1).list={listed};yt.at(-1).parts=['captions'];yt.at(-1).late.onApiChange({{}})")


@case
def down_twice_shows_the_languages_and_left_and_right_choose(b):
    a = App(b); a.play(); captioned(a, listed="[{languageCode:'zh-Hant',languageName:'Chinese (Traditional)'},{languageCode:'zh',languageName:'Chinese'},{languageCode:'de-DE',languageName:'German (Germany)'}]")
    a.keys("down", "down"); assert a.js(ROW) == "Off,Chinese,English,German" and a.js(SHOWN) == "Off" and a.js(LAST) == "captions/track/{}"
    box, note = a.page.locator("#stage iframe").bounding_box(), a.page.locator("#note").bounding_box()
    assert box["y"] + box["height"] <= note["y"] + 1, "nothing may lie over the player"
    a.keys("left"); assert a.js(SHOWN) == "Off"
    a.keys("right"); assert a.js(SHOWN) == "Chinese" and a.js(LAST) == 'captions/track/{"languageCode":"zh"}'
    a.keys("right"); assert a.js(SHOWN) == "English" and a.js(LAST) == 'captions/track/{"languageCode":"en"}'
    a.keys("right", "right"); assert a.js(SHOWN) == "German" and a.js(LAST) == 'captions/track/{"languageCode":"de-DE"}'
    assert not [c for c in a.js("yt[0].calls") if c.startswith("seek")], "it does not jump meanwhile"
    a.keys("down"); assert a.js(SHOWN) is None, "Down closes the line"
    a.js("app.smaller()"); a.run(1); captioned(a, listed="[{languageCode:'de-DE'}]"); assert a.js(LAST) == 'captions/track/{"languageCode":"de-DE"}', "a new frame keeps the language"
    a.keys("down", "down"); a.run(5); assert not a.page.locator("#note").is_visible()


@case
def a_language_the_video_does_not_have_is_translated(b):
    a = App(b); a.play(); captioned(a); a.keys("down", "down"); assert a.js(ROW) == "Off,Chinese,English"
    a.keys("right"); assert a.js(LAST) == 'captions/track/{"languageCode":"en","translationLanguage":{"languageCode":"zh-Hans","languageName":"Chinese (Simplified)"}}'
    a.keys("right"); assert a.js(LAST) == 'captions/track/{"languageCode":"en"}'


@case
def a_language_is_for_one_video_and_off_is_kept(b):
    zh = "[{languageCode:'zh-Hans'}]"
    a = App(b, fresh=LIST.replace("One", "\u4e2d\u6587")); a.play(); captioned(a, listed=zh); a.keys("down", "down", "right", "right"); assert a.js(SHOWN) == "English"
    a.keys("back"); assert a.page.locator("#watch").is_visible() and a.js(SHOWN) is None, "Back closes the line, not the video"
    a.keys("back"); a.play(); captioned(a, listed="[]"); a.js(f"yt.at(-1).list={zh}")  # the list of captions comes later than the first event
    a.js("yt[1].calls.length=0"); a.run(5)
    assert [c for c in a.js("yt[1].calls") if "captions/" in c] == ['captions/track/{}', 'captions/track/{"languageCode":"zh-Hans"}'], "on again, in the language of this video; cleared first"
    a.keys("down", "down"); assert a.js(SHOWN) == "Chinese"; a.keys("left"); assert a.js(SHOWN) == "Off"
    a.keys("back", "back"); a.play(); captioned(a, listed=zh); a.run(3); assert a.js(LAST) == "captions/track/{}", "off stays off"


@case
def a_video_without_captions_says_so(b):
    a = App(b); a.play(); a.keys("down", "down"); assert "still loading" in a.text("#note")
    a.run(9); a.keys("down", "down"); assert "no captions" in a.text("#note") and a.js(ROW) == ""
    a.keys("right"); a.run(1); assert [c for c in a.js("yt[0].calls") if c.startswith("seek")], "the arrows jump as always"


@case
def youtube_chooses_later_than_it_loads(b):
    a = App(b); a.play(); captioned(a, own="null"); assert a.js(LAST) is None, "not cleared before the choice is known"
    a.js(f"yt[0].own={AUTO}"); a.run(3); assert a.js(LAST) == "captions/track/{}"
    a.keys("down", "down"); assert a.js(ROW) == "Off,Chinese,English"


@case
def a_refused_translation_is_said_and_asked_for_once(b):
    a = App(b); a.play(); captioned(a); a.keys("down", "down", "right"); a.js("onCaptionsRefused()"); assert "not translating" in a.text("#note")
    asked = lambda: len([c for c in a.js("yt[0].calls") if "translationLanguage" in c])
    a.js("yt[0].late.onApiChange({})"); a.run(4); assert asked() == 1
    a.keys("down", "down", "right"); a.js("onCaptionsRefused()"); assert "not translating" not in a.text("#note"), "English is not a translation here"


@case
def a_remembered_translation_is_forgotten(b):
    a = App(b); a.play(); captioned(a, own="{languageCode:'en',translationLanguage:{languageCode:'zh-Hans'}}")
    assert [c for c in a.js("yt[0].calls") if "captions/" in c] == ["captions/track/{}", 'captions/track/{"languageCode":"en"}', "captions/track/{}"]
    a.keys("down", "down", "right"); a.js("yt[0].calls.length=0"); a.keys("left"); assert a.js("yt[0].calls") == ["captions/track/{}", 'captions/track/{"languageCode":"en"}', "captions/track/{}"]


@case
def youtube_chooses_very_late(b):
    a = App(b); a.play(); captioned(a, own="null"); a.run(6); a.js(f"yt[0].own={AUTO}"); a.run(2)
    a.keys("down", "down"); assert a.js(ROW) == "Off,Chinese,English"; a.keys("right"); assert "zh-Hans" in a.js(LAST)


@case
def no_captions_is_said_on_an_early_pause_too(b):
    a = App(b); a.play(); a.keys("ok"); a.run(8); a.keys("down"); assert "no captions" in a.text("#note")


@case
def a_change_of_frame_while_choosing_stores_nothing(b):
    a = App(b); a.play(); captioned(a); a.keys("down", "down", "right"); a.js("app.smaller()"); a.keys("right"); a.run(1)
    assert a.js("localStorage.getItem('captions')") == "true"
    captioned(a); assert "zh-Hans" in a.js(LAST)


@case
def many_languages_stay_on_the_line(b):
    a = App(b); a.play(); captioned(a, listed="'ar bg cs da nl fi fr de el he'.split(' ').map(c=>({languageCode:c,languageName:'x'}))")
    a.keys("down", "down"); right = lambda: a.js("Math.max(...[...document.querySelectorAll('#note .choices span')].map(x=>x.getBoundingClientRect().right))")
    for _ in range(14):
        assert right() <= 933 and a.js(SHOWN); a.keys("right")
    assert a.js(SHOWN) == "Hebrew"


@case
def holding_an_arrow_moves_the_time_and_loads_only_once(b):
    seeks = lambda: [c for c in a.js("yt[0].calls") if c.startswith("seek")]
    a = App(b); a.play(); a.js("yt[0].time(100)")
    a.js("onKey('right',0)")
    for _ in range(40): a.page.clock.run_for(50); a.js("onKey('right',1)")
    assert not seeks() and a.text("#note").split()[-1] == "10:00", "no loading while it is held"
    bar = lambda: a.js("document.querySelector('#note u').getBoundingClientRect().width / document.querySelector('#note .track').getBoundingClientRect().width")
    was = bar(); assert 0.2 < was < 0.4, was
    for _ in range(10): a.page.clock.run_for(50); a.js("onKey('right',1)")
    assert bar() > was + 0.03, "the bar moves with the time"
    assert a.js("document.getElementById('stage').getBoundingClientRect().bottom <= document.querySelector('#note .track u').getBoundingClientRect().top - 5"), "nothing over the player"
    a.js("onKeyUp('right')"); a.run(1); assert len(seeks()) == 1 and int(seeks()[0][5:]) > 120
    a.js("yt[0].time(100);yt[0].calls.length=0"); a.js("onKey('right',0);onKeyUp('right');onKey('right',0);onKeyUp('right')"); a.run(1); assert seeks() == ["seek 120"]
    a.js("yt[0].calls.length=0"); a.js("onKey('left',0)"); a.run(3); assert seeks() == ["seek 110"], "the end of the key press got lost"
    a.js("onKey('right',0)"); a.keys("back"); a.run(2); assert seeks() == ["seek 110"] and a.page.locator("#list").is_visible()


@case
def a_jump_during_a_change_of_frame_is_kept(b):
    a = App(b); a.play(); a.js("yt[0].time(100);onKey('right',0);onKeyUp('right');mode='wait';app.smaller()"); a.run(1)
    a.js("mode='play';yt[1].set(1)"); a.run(1); assert "seek 110" in a.js("yt[1].calls")


@case
def a_held_key_does_not_wake_the_dark_screen(b):
    a = App(b); a.keys("up", "up", "ok", "ok"); a.keys("down", "down"); a.play(); a.js("onKey('right',0)"); a.run(31 * 60)
    a.js("onKey('right',7)"); assert a.page.locator("#dark").is_visible()
    a.js("onKey('right',0)"); assert a.page.locator("#list").is_visible()


@case
def going_back_at_the_very_end_does_not_leave_the_video(b):
    a = App(b); a.play(); a.js("yt[0].time(598);onKey('left',0);yt[0].set(0)"); assert a.page.locator("#watch").is_visible()
    a.js("onKeyUp('left')"); a.run(1); assert "seek 588" in a.js("yt[0].calls")
    a.js("yt[0].set(1);yt[0].set(0)"); assert a.page.locator("#list").is_visible()


@case
def up_shows_the_speeds_and_left_and_right_choose(b):
    a = App(b); a.play(); a.js("yt[0].calls.length=0"); a.keys("up")
    now = lambda: a.js("document.querySelector('#note .on')?.textContent")
    assert now() == "1×" and a.js("yt[0].calls") == []
    a.keys("right"); assert now() == "1.25×" and a.js("yt[0].rate") == 1.25
    a.keys("right", "right", "right"); assert now() == "1.5×" and a.js("yt[0].rate") == 1.5
    a.keys("left", "left", "left"); assert a.js("yt[0].rate") == 0.75; a.keys("left", "left"); assert now() == "0.5×" and a.js("yt[0].rate") == 0.5
    assert not [c for c in a.js("yt[0].calls") if c.startswith("seek")], "it does not jump meanwhile"
    a.js("onKey('right',0);for(let i=1;i<9;i++)onKey('right',i)"); assert a.js("yt[0].rate") == 0.75, "a held key is one step"
    a.keys("back"); assert now() is None and a.page.locator("#watch").is_visible(), "Back closes the line, not the video"
    a.keys("up"); a.run(6); assert now() is None; a.js("yt[0].time(100)"); a.keys("right"); a.run(1); assert "seek 110" in a.js("yt[0].calls"), "then the arrows jump again"
    a.js("app.smaller()"); a.run(1); assert a.js("yt[1].rate") == 0.75, "a new frame keeps the speed"
    a.keys("back"); a.play(); assert a.js("yt.at(-1).rate ?? 1") == 1; a.keys("up"); assert now() == "1×", "the next video is at normal speed"


@case
def a_pause_shows_the_time_and_the_keys(b):
    a = App(b); a.play(); assert a.js("yt[0].o.playerVars.controls") == 0
    shown = lambda: a.text("#note") if a.js("!document.getElementById('note').hidden") else ""
    assert shown() == ""
    a.js("yt[0].time(75)"); a.keys("ok"); a.run(20); assert "1:15" in shown() and "10:00" in shown() and "captions" in shown(), "it stays"
    a.keys("up"); assert "1×" in shown(); a.run(5); assert "1:15" in shown(), "back after the speeds"
    a.keys("down"); assert "captions" in shown() and "1:15" not in shown(); a.run(4); assert "1:15" in shown(), "back after the captions"
    a.keys("right"); a.run(2); assert "1:25" in shown() and "speed" in shown(), "back after a jump, at the new place"
    a.keys("ok"); a.run(1); assert shown() == "", "gone when it plays"
    a.js("yt[0].time(600);yt[0].set(2)"); assert shown() == "", "not at the very end"
    a.js("yt[0].time(75);yt[0].set(2)"); assert shown(); a.keys("back"); a.keys("ok"); a.run(1); assert shown() == "", "not on the next video"


@case
def a_video_that_starts_over_by_itself_has_ended(b):
    a = App(b); a.play()
    a.js("yt[0].time(300)"); a.run(2); a.js("yt[0].time(1)"); a.run(2); assert a.js("app.playing") == "vid0", "from the middle: nothing"
    a.js("yt[0].time(599)"); a.run(2); a.js("yt[0].time(0.5)"); a.run(2); assert a.js("app.playing") is None, "from the end: back to the list"


@case
def holding_down_is_one_press(b):
    a = App(b); a.play(); captioned(a); a.js("onKey('down',0);onKey('down',1);onKey('down',1)"); assert a.js(SHOWN) is None and "10:00" in a.text("#note")
    a.js("onKey('down',0);onKey('down',1)"); assert a.js(SHOWN) == "Off"


def lined(b, *ids):
    """The app with a playlist that came from the phone, and the focus on its first video."""
    a = App(b); a.server[:] = [{"key": f"k{i}", "id": f"vid{i}", "title": f"Video {i}", "seconds": 600, "who": "One"} for i in ids]
    a.sync(); a.keys("up", "right"); return a


@case
def a_long_press_puts_a_video_in_the_playlist_and_takes_it_out(b):
    a = App(b); a.keys("right"); a.hold_ok()
    assert a.line() == "0" and a.page.locator(".card.in").count() == 1 and a.page.locator("#list").is_visible() and "script" not in a.calls
    a.keys("right"); a.hold_ok(); assert a.line() == "10" and a.server[0]["who"] == "One"
    a.hold_ok(); assert a.line() == "0" and a.page.locator(".card.in").count() == 1


@case
def a_short_press_plays_also_when_its_up_gets_lost(b):
    a = App(b); a.keys("right"); a.js("onKey('ok',0)"); assert a.page.locator("#list").is_visible()
    a.run(0.7); assert a.page.locator("#watch").is_visible() and a.line() == ""
    a = App(b); a.keys("right"); a.js("onKey('ok',0);onKey('back')"); a.run(1); assert a.page.locator("#list").is_visible(), "Back calls the press off"


@case
def ok_that_closed_another_screen_does_not_play_on_the_list(b):
    a = App(b); a.play(); a.keys("back"); a.keys("back"); a.keys("up", "up"); a.js("onKey('ok',0)"); a.js("onKeyUp('ok')"); a.js("onKey('ok',0)"); a.js("onKeyUp('ok')"); a.run(1)
    assert a.page.locator("#list").is_visible() and not a.page.locator("iframe").count()


@case
def the_playlist_plays_on_and_tells_the_phone(b):
    a = lined(b, 1, 2, 3); assert a.text(".row.at").split() == ["Playlist", "3"]
    a.keys("ok"); a.run(1); assert a.js("yt[0].o.videoId") == "vid1"
    a.js("yt[0].set(0)"); a.run(1); assert a.js("yt[1].o.videoId") == "vid2" and a.js("yt[1].state()") == 1 and a.line() == "23"
    a.queue_down = True; a.js("yt[1].set(0)"); a.run(1); assert a.js("yt[2].o.videoId") == "vid3", "it does not wait for the server"
    a.js("yt[2].set(0)"); a.run(1); assert a.page.locator("#list").is_visible() and a.page.locator("#hint").is_visible() and a.line() == "23"
    a.queue_down = False; a.sync(); assert a.line() == ""


@case
def changes_on_the_phone_do_not_disturb_what_plays(b):
    a = lined(b, 1, 2, 3); a.keys("ok"); a.run(1); a.server.pop(0); a.server.insert(0, {"key": "k5", "id": "vid5", "title": "5", "seconds": 9, "who": "x"}); a.sync()
    assert a.js("yt.length") == 1 and a.js("yt[0].state()") == 1
    a.js("yt[0].set(0)"); a.run(1); assert a.js("yt[1].o.videoId") == "vid2"
    a.server.clear(); a.sync(); assert a.js("yt[1].state()") == 1; a.js("yt[1].set(0)"); a.run(1); assert a.page.locator("#list").is_visible()


@case
def the_timer_and_home_stop_the_playlist(b):
    a = lined(b, 1, 2); a.keys("back"); a.keys("up", "ok", "ok"); a.keys("down", "right", "ok"); a.run(1); a.run(31 * 60)
    assert a.page.locator("#dark").is_visible() and a.js("yt.length") == 1; a.sync(); assert a.line() == "12" and a.page.locator("#dark").is_visible()
    a = lined(b, 1, 2); a.keys("ok"); a.run(1); a.js("onHide();yt[0].set(0)"); a.run(1); assert a.js("yt.length") == 1; a.js("onShow()"); assert a.page.locator("#list").is_visible()


@case
def after_home_nothing_starts_until_ok(b):
    a = lined(b, 1, 2); a.keys("ok"); a.run(1); a.js("onHide();onShow()"); a.js("yt[0].late.onError({data:5})"); a.run(1)
    assert a.js("yt.length") == 1 and a.page.locator("#watch").is_visible()
    a = lined(b, 1, 2); a.keys("ok"); a.run(1); a.js("onHide();onShow()"); a.keys("ok"); a.js("yt[0].set(0)"); a.run(1); assert a.js("yt[1].o.videoId") == "vid2"


@case
def full_storage_does_not_play_the_same_two_for_ever(b):
    a = lined(b, 1, 2); a.js("Storage.prototype.setItem=()=>{throw new DOMException('full','QuotaExceededError')};0"); a.keys("ok"); a.run(1)
    a.js("yt[0].set(0)"); a.server[:] = [{"key": f"k{i}", "id": f"vid{i}", "title": "", "seconds": 9, "who": ""} for i in (1, 2)]; a.sync()
    a.js("yt[1].set(0)"); a.run(1); assert a.js("yt.length") == 2 and a.page.locator("#list").is_visible()


@case
def the_list_gets_shorter_during_a_long_press(b):
    a = lined(b, 1); a.js("onKey('ok',0);onKey('ok',1)"); a.server.clear(); a.js("onHide();onShow()"); a.run(1); assert not a.errors, a.errors


@case
def it_says_when_the_phone_does_not_know_yet(b):
    a = lined(b, 1, 2); a.queue_down = True; a.hold_ok(); a.keys("down", "down", "down", "ok"); a.sync(); assert not a.page.locator("#stale").is_visible()
    for _ in range(5): a.sync()
    assert a.page.locator("#stale").is_visible() and "other devices" in a.text("#stale") and a.page.locator(".card").count() == 1
    a.queue_down = False; a.sync(); assert not a.page.locator("#stale").is_visible() and a.line() == "2"


@case
def videos_that_cannot_play_are_passed_over_once(b):
    a = lined(b, 1, 2, 3); a.keys("ok"); a.run(1); a.js("yt[0].late.onError({data:150})"); a.run(1); assert a.js("yt[1].o.videoId") == "vid2"
    a.js("yt[1].late.onError({data:150})"); a.run(1); a.js("yt[2].late.onError({data:150})"); a.run(3)
    assert a.js("yt.length") == 3 and FAILED in a.text("#say") and a.line() == "123"; a.keys("back"); assert a.page.locator("#list").is_visible()


@case
def the_menu_moves_and_removes(b):
    a = lined(b, 1, 2, 3); a.keys("right"); a.hold_ok(); assert a.text("#menu").split("\n")[0] == "Video 2" and a.page.locator("#menu").is_visible()
    a.keys("ok"); assert a.line() == "213" and a.page.locator("#menu").is_hidden() and "Video 2" in a.text(".card.focus")
    a.hold_ok(); a.keys("down", "down", "ok"); assert a.line() == "123" and "Video 2" in a.text(".card.focus")
    a.hold_ok(); a.keys("down", "ok"); assert a.line() == "213"
    a.hold_ok(); a.keys("down", "down", "down", "down", "ok"); assert a.line() == "13"
    a.hold_ok(); a.keys("back"); assert a.line() == "13" and a.page.locator("#list").is_visible()
    a.hold_ok(); a.server.clear(); a.sync(); assert a.page.locator("#menu").is_hidden() and a.page.locator(".row.focus").count() == 1


@case
def the_playlist_survives_without_the_server_and_a_restart(b):
    a = App(b); a.queue_down = True; a.keys("right"); a.hold_ok(); a.page.reload(); a.page.wait_for_timeout(200)
    a.keys("up", "right"); assert "Video 0" in a.text(".card.focus")
    a.queue_down = False; a.server[:] = [{"key": "p", "id": "vid4", "title": "4", "seconds": 9, "who": "x"}]; a.sync(); assert a.line() == "04"


@case
def measuring_does_not_touch_positions(b):
    a = App(b); a.js("localStorage.setItem('pos:vid0','321')"); a.js("app.measure('vid0')"); a.run(2); a.js("yt[0].time(15)"); a.run(6)
    assert a.page.locator("#watch").is_visible() and a.js("yt[0].o.playerVars.start") == 0
    a.keys("back"); assert a.pos() == "321"


def run_case(name):
    f = next(f for f in CASES if f.__name__ == name)
    with sync_playwright() as p:
        b = p.chromium.launch()
        t = time.time()
        try:
            f(b)
            return True, f"ok   {name} {time.time() - t:.1f}s"
        except Exception as e:  # report every case
            return False, f"FAIL {name} | {str(e).splitlines()[0][:150] if str(e) else type(e).__name__}"
        finally:
            b.close()


def main():
    names = [f.__name__ for f in CASES]
    if unknown := set(sys.argv[1:]) - set(names):
        sys.exit(f"No such case: {', '.join(sorted(unknown))}")
    names = [n for n in names if len(sys.argv) < 2 or n in sys.argv[1:]]
    names.sort(key=lambda n: n not in SLOW)
    good = 0
    with ProcessPoolExecutor(8) as pool:  # every case has its own browser, so they do not depend on each other
        for ok, line in pool.map(run_case, names):
            good += ok
            print(line)
    print(f"{good} of {len(names)} pass")
    sys.exit(good < len(names))

if __name__ == "__main__":
    main()
