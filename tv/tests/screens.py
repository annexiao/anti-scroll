"""Pictures of every screen at a TV's size, with an invented list, no network, and a stand-in for YouTube.

    uv run --no-project --with playwright==1.63.0 python tests/screens.py [list file] [output folder]

Checks as it goes: keys land where they should, nothing is drawn over the player, no script errors.
"""

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "android" / "assets"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "tmp" / "shots"
NOW = int(time.time())
KINDS = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


def invented() -> str:
    def videos(p, n):
        return [
            {"id": f"{p}{i:010d}", "title": f"{p} A long video title that shows whether two lines are enough for it, number {i}", "seconds": 600 + i, "at": NOW - i * 40000}
            for i in range(n)
        ]

    names = ["A creator with a very long name indeed", "Second", "第三", "Fourth", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"]
    return "const CREATORS = " + json.dumps([{"name": n, "whole": i == 1, "videos": videos("abcdefghijkl"[i], 300 if i == 1 else 8)} for i, n in enumerate(names)]) + ";\n"


YOUTUBE = """window.YT={Player:function(box,o){const f=document.createElement('iframe');f.width=o.width;f.height=o.height;f.style.border=0;
f.srcdoc='<body style="margin:0;background:#246;color:#fff;font:20px sans-serif">player '+o.width+'x'+o.height;box.replaceWith(f);let s=-1,t=o.playerVars.start;
const set=x=>{s=x;o.events.onStateChange({data:x})};window.fake={o,set,time:x=>{t=x}};
Object.assign(this,{getPlayerState:()=>s,getCurrentTime:()=>t,getDuration:()=>600,getPlaybackQuality:()=>'hd720',playVideo:()=>set(1),pauseVideo:()=>set(2),seekTo:x=>{t=x},destroy:()=>f.remove(),getOptions:()=>[]});
setTimeout(()=>o.videoId.startsWith('a')&&o.videoId.endsWith('1')?o.events.onError({data:150}):o.events.onReady({}),50)}};onYouTubeIframeAPIReady();"""


def main() -> None:
    text = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else invented()
    OUT.mkdir(parents=True, exist_ok=True)
    net = {"fresh": True, "saved": None}
    errors, calls = [], []

    def answer(route):
        url = route.request.url
        path = url.split("io.github.annexiao.antiscroll", 1)[-1] if "io.github.annexiao.antiscroll" in url else None
        if path is None:
            if "iframe_api" in url:
                return route.fulfill(content_type="text/javascript", body=YOUTUBE)
            if "ytimg" in url and len(sys.argv) > 1:
                return route.continue_()
            return route.abort()
        calls.append(path)
        if path == "/list/saved":
            return route.fulfill(body=net["saved"], headers={"X-Saved-At": str((NOW - 86400) * 1000)}) if net["saved"] else route.fulfill(status=404)
        if path == "/list/fresh":
            return route.fulfill(body=text) if net["fresh"] else route.fulfill(status=502)
        if path.startswith(("/queue", "/seen?")):
            return route.fulfill(json={"status": 0})
        if path.startswith(("/list/", "/app/")):
            return route.fulfill(body="")
        f = ASSETS / path.lstrip("/")
        return route.fulfill(content_type=KINDS[f.suffix], body=f.read_text())

    with sync_playwright() as p:
        browser = p.chromium.launch()

        def open_app():
            page = browser.new_context(viewport={"width": 960, "height": 540}, device_scale_factor=2).new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("**/*", answer)
            page.goto("https://io.github.annexiao.antiscroll/index.html")
            page.wait_for_timeout(500)
            return page

        def keys(page, *names):
            for n in names:
                page.evaluate("k => { onKey(k); onKeyUp(k); }", n)
            page.wait_for_timeout(350)

        def hold(page):
            page.evaluate("onKey('ok',0);onKey('ok',1)")
            page.wait_for_timeout(750)
            page.evaluate("onKeyUp('ok')")

        def shot(page, name):
            page.wait_for_timeout(700 if len(sys.argv) > 1 else 50)
            page.screenshot(path=OUT / f"{name}.png")

        def focused(page):
            r = page.evaluate("(()=>{const e=document.querySelector('.focus');if(!e)return null;const r=e.getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,e.innerText]})()")
            assert r, "nothing has the focus"
            assert r[0] >= 0 and r[1] >= 0 and r[2] <= 960 and r[3] <= 540, f"focus is off the screen: {r}"
            return r[4]

        page = open_app()
        shot(page, "1-start"); focused(page)
        assert any(c.startswith("/list/keep") for c in calls)
        keys(page, "down", "right"); shot(page, "2-videos"); focused(page)
        assert page.locator(".row").nth(3).locator(".new").count() == 0, "the red number stays after entering"
        for i in range(120):
            page.evaluate("onKey('down')")
        page.wait_for_timeout(400); shot(page, "3-last-row"); focused(page)
        assert page.locator(".card").count() <= 18, "too many covers exist"
        where = focused(page)
        keys(page, "ok"); page.wait_for_timeout(300); shot(page, "4-player")
        over = page.evaluate("[...Array(20)].flatMap((_,x)=>[...Array(12)].map((_,y)=>document.elementFromPoint(x*48+20,y*45+20).tagName)).filter(t=>t!=='IFRAME').length")
        assert over == 0, "something covers the player"
        page.evaluate("fake.time(100);fake.set(2)")
        keys(page, "back"); assert focused(page) == where, "Back did not return to the same cover"
        assert page.evaluate("Object.entries(localStorage).some(([k,v])=>k.startsWith('pos:')&&v==='100')"), "position not kept"
        keys(page, "ok"); page.wait_for_timeout(300)
        page.evaluate("fake.set(0)"); page.wait_for_timeout(200)
        assert focused(page) == where and not page.evaluate("Object.keys(localStorage).some(k=>k.startsWith('pos:'))"), "the end did not return and clear"
        keys(page, "back"); keys(page, *["down"] * 20); shot(page, "5-last-creator"); focused(page)
        if len(sys.argv) == 1:
            keys(page, *["up"] * 11, "right", "right", "ok"); page.wait_for_timeout(300); shot(page, "6-cannot-play"); assert "cannot be played here" in page.inner_text("#say"); keys(page, "back"); focused(page); keys(page, "back")
        keys(page, *["up"] * 30, "down"); shot(page, "13-playlist-empty"); assert "Hold OK" in page.inner_text("#hint"); focused(page)
        for go in (["down", "right"], ["down"], ["right"]):
            keys(page, *go); hold(page)
        shot(page, "14-added"); keys(page, "back", "up", "right", "right"); shot(page, "15-playlist"); focused(page)
        hold(page); keys(page, "down"); shot(page, "16-menu"); focused(page); keys(page, "back", "back")
        keys(page, *["up"] * 30); focused(page); shot(page, "7-cat")
        keys(page, "ok", "right", "right"); shot(page, "8-sleep")
        keys(page, "ok"); assert "until" in focused(page); shot(page, "9-sleep-set")
        keys(page, "ok"); shot(page, "10-sleep-cancel"); keys(page, "ok"); assert "until" not in focused(page)
        keys(page, "ok", "ok"); page.evaluate("Date.now=(n=>()=>n()+41*60000)(Date.now)"); page.wait_for_timeout(1300)
        assert page.locator("#dark").is_visible(), "the sleep timer did not end"
        keys(page, "left"); focused(page)
        keys(page, "back"); assert "/app/exit" in calls

        net["fresh"] = False
        page = open_app(); shot(page, "11-no-list"); assert "Then press OK" in page.inner_text("#empty")
        net["fresh"] = True; keys(page, "ok"); page.wait_for_timeout(300); focused(page)
        net.update(fresh=False, saved=text)
        page = open_app(); shot(page, "12-saved-list"); assert "Cannot reach" in page.inner_text("#stale"); focused(page)
        browser.close()
    assert not errors, errors
    print("ok:", len(list(OUT.glob("*.png"))), "pictures in", OUT)


if __name__ == "__main__":
    main()
