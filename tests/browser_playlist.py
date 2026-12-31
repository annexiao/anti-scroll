"""The playlist on two devices: the real page and the real server.py, a stand-in for YouTube's player, a list of its own.

    uv run --python 3.12 --no-project --with pyyaml --with playwright python tests/browser_playlist.py webkit      or: chromium
    (once before: uv run --no-project --with playwright playwright install webkit chromium)
"""
import json, sys, tempfile, threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / 'web'))
import server as SV, playlist as S
S.QUEUE = Path(tempfile.mkdtemp()) / "queue.json"
srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(SV.Handler, directory=str(R / "web/public"))); threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{srv.server_port}/#queue"
IDS = {k: f"video{k}{k}{k}{k}{k}{k}" for k in "ABCDEFX"}
VIDEO = lambda k: {"id": IDS[k], "title": "Title " + k, "seconds": 600, "who": "W"}
LIST = "window.CREATORS = " + json.dumps([{"name": "W", "videos": [VIDEO(k) for k in "ABCDEFX"]}]) + ";"
YT = """window.log=[];window.YT={Player:class{constructor(b,o){this.o=o;this.id=o.videoId;window.P=this;log.push('build '+this.id);setTimeout(()=>o.events.onReady(),0)}
playVideo(){this.s=1;log.push('play '+this.id);this.o.events.onStateChange({data:1})}pauseVideo(){this.s=2}destroy(){log.push('destroy')}getPlayerState(){return this.s||5}getCurrentTime(){return 3}getVideoData(){return{video_id:this.id}}
loadVideoById(x){this.id=x.videoId;this.playVideo()}cueVideoById(x){this.id=x.videoId;this.s=5;log.push('cue '+this.id)}end(){this.s=0;this.o.events.onStateChange({data:0})}}};onYouTubeIframeAPIReady()"""
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Mobile/15E148 Safari/604.1"
bad = 0
def ok(name, cond, info=""):
    global bad; bad += not cond; print("ok  " if cond else "FAIL", name, "" if cond else info)
name = lambda ids: "".join(k for i in ids for k, v in IDS.items() if v == i)
server = lambda: name(x["id"] for x in S.read_queue()["entries"])

class Device:
    def __init__(self, browser, phone, old=""):
        self.x = browser.new_context(viewport={"width": 390, "height": 740}, has_touch=phone, **({"user_agent": PHONE} if phone else {}))
        self.g = self.x.new_page(); self.errs = []; self.g.on("pageerror", lambda e: self.errs.append(str(e)))
        self.g.route("**/videos.js", lambda r: r.fulfill(body=LIST, content_type="text/javascript"))
        self.g.route("**/iframe_api", lambda r: r.fulfill(body=YT, content_type="text/javascript"))
        self.g.route("**/refresh", lambda r: r.fulfill(json={"running": False, "updated": 1798500000, "wait": 0, "ready": True, "failed": ""}))
        if old: self.g.add_init_script(f"if(!localStorage.queue)localStorage.queue=JSON.stringify({json.dumps([VIDEO(k) for k in old])})")
        self.open()
    def open(self): self.g.goto(U); self.g.reload(); self.g.wait_for_timeout(350)
    def js(self, code): return self.g.evaluate(code)
    def sync(self): self.js("shared.sync()"); self.g.wait_for_timeout(200)
    def rows(self): return name(self.js("[...document.querySelectorAll('#rows img')].map(i=>i.src.split('/').at(-2))"))
    def do(self, code): self.js(code); self.g.wait_for_timeout(200)
    add = lambda self, k: self.do(f"shared.add(find('{IDS[k]}'))")
    out = lambda self, k: self.do(f"shared.remove(keyOf('{IDS[k]}'))")
    playing = lambda self: name([self.js("P.id")])

with sync_playwright() as p:
    b = getattr(p, sys.argv[1]).launch()
    phone = Device(b, True, "ABC")
    ok("the phone's list goes to the server, in order", server() == "ABC" and phone.rows() == "ABC", (server(), phone.rows()))
    phone.open(); ok("the second visit adds nothing", server() == "ABC", server())
    other = Device(b, False, "XB"); ok("another browser adds its own list below, without doubles", server() == "ABCX" and other.rows() == "ABCX", (server(), other.rows())); other.out("X"); phone.sync()
    other.add("D"); phone.sync(); ok("added there, here too", phone.rows() == "DABC" and server() == "DABC", phone.rows())
    ok("something added on top does not change what is ready to play", phone.playing() == "A")

    # something plays on the phone
    phone.js("P.playVideo();log.length=0")
    other.out("A"); phone.sync()
    ok("taken out there while it plays here: it plays on", phone.playing() == "A" and phone.js("P.s") == 1 and phone.js("log") == [] and phone.rows() == "DBC", (phone.rows(), phone.js("log")))
    other.out("B"); phone.sync(); phone.do("P.end()")
    ok("then the one that came after it", phone.playing() == "C" and phone.js("P.s") == 1 and server() == "DC", (phone.playing(), server()))
    other.out("C"); other.add("C"); phone.sync(); phone.do("P.end()")
    ok("an old entry at its end leaves the one added again", server() == "CD" and phone.playing() == "D", (server(), phone.playing()))
    other.out("C"); other.out("D"); phone.sync()
    ok("emptied there: it plays on, the sleep button stays", phone.js("P.s") == 1 and phone.g.locator("#sleep").is_visible() and not phone.g.locator("#empty").is_visible() and phone.rows() == "")
    phone.do("P.end()"); ok("and stops after it", phone.g.locator("#done").is_visible() and not phone.g.locator("#sleep").is_visible())
    other.add("A"); phone.sync(); ok("the first one of an empty list is ready to play, silently", phone.rows() == "A" and phone.playing() == "A" and phone.js("P.s") != 1)
    other.out("A"); other.add("B"); phone.sync(); ok("a cued one that was taken out is replaced, silently", phone.playing() == "B" and phone.js("P.s") != 1, phone.playing())

    # a drag here while the list changes there
    for k in "CDE": other.add(k)
    phone.sync(); ok("four", phone.rows() == "EDCB", phone.rows())
    r = phone.g.locator(".grip").nth(3).bounding_box(); m = phone.g.mouse
    m.move(r["x"] + 9, r["y"] + 9); m.down(); m.move(r["x"] + 9, r["y"] - 60, steps=4)
    other.add("A"); phone.sync(); ok("the row stays in the hand", phone.g.locator(".held").count() == 1 and phone.rows() == "EDCB", phone.rows())
    m.move(r["x"] + 9, r["y"] - 400, steps=4); m.up(); phone.g.wait_for_timeout(500)
    ok("the dragged video moved, not its neighbor", server() == "ABEDC" and phone.rows() == "ABEDC", (server(), phone.rows()))
    phone.g.locator(".grip").nth(0).focus(); phone.g.keyboard.press("ArrowDown"); phone.g.wait_for_timeout(200); other.sync()
    ok("moved with a key, seen there", other.rows() == "BAEDC", other.rows())

    # a second tab of the same browser: its answer is older and comes later
    tab = other.x.new_page()
    for pattern, body in (("**/videos.js", LIST), ("**/iframe_api", YT)): tab.route(pattern, lambda r, _, body=body: r.fulfill(body=body, content_type="text/javascript"))
    tab.route("**/refresh", lambda r: r.fulfill(status=404)); tab.goto(U); tab.wait_for_timeout(300)
    slow = []; tab.route("**/queue", lambda r: slow.append((r, r.fetch()))); tab.evaluate("void shared.sync()"); tab.wait_for_timeout(200)
    other.out("B"); [r.fulfill(response=a) for r, a in slow]; tab.wait_for_timeout(200)
    ok("an older answer does not bring back what was removed", "B" not in name(tab.evaluate("queue.map(x=>x.id)")) and "B" not in name(other.js("shared.list().map(x=>x.id)")), other.js("shared.list().map(x=>x.id)"))
    tab.close(); other.add("B"); other.do("shared.move(keyOf('" + IDS["B"] + "'),null)"); other.do("shared.move(keyOf('" + IDS["B"] + "'),keyOf('" + IDS["A"] + "'))"); phone.sync()

    # connections
    def swallow(r):  # the server gets it, the answer never arrives
        r.fetch(); r.abort()
    phone.g.route("**/queue", swallow); phone.add("F"); ok("shown at once", phone.rows()[:1] == "F" or name(phone.js("queue.map(x=>x.id)"))[:1] == "F")
    ok("the server has it", server()[0] == "F"); other.sync(); other.out("F"); phone.g.unroute("**/queue"); phone.sync()
    ok("sent again after a lost answer: it does not come back", "F" not in server() and "F" not in phone.rows() and phone.js("JSON.parse(localStorage.shared).pending") == [], (server(), phone.rows()))
    phone.g.route("**/queue", lambda r: r.abort()); phone.add("F"); phone.out("C"); other.add("X")
    phone.js("{const n=Date.now;Date.now=()=>n()+61000}"); phone.sync(); ok("it says that it waits", phone.g.locator("#late").is_visible())
    phone.open(); ok("changes without a connection survive a reload", name(phone.js("queue.map(x=>x.id)")) == "FBAED", phone.rows())
    phone.g.unroute("**/queue"); phone.sync(); other.sync()
    ok("and arrive later, next to the other device's", sorted(server()) == sorted("FXBAED") and phone.rows() == other.rows() == server() and not phone.g.locator("#late").is_visible(), (server(), phone.rows(), other.rows()))
    held = S.QUEUE.read_text(); S.QUEUE.write_text("{"); phone.sync(); ok("a damaged file changes nothing here", phone.rows() == server_rows if (server_rows := name(x["id"] for x in json.loads(held)["entries"])) else False)
    phone.add("C"); S.QUEUE.write_text(held); phone.sync(); ok("and is healed later", "C" in server())
    second = Device(b, True, "AC"); before = server()
    ok("another iPhone browser brings nothing twice", server() == before and len(set(server())) == len(server()), server())
    other.out("A"); third = Device(b, True, "A"); ok("nor what was removed", "A" not in server(), server())
    # sound only after a hand
    S.QUEUE.unlink(); quiet = Device(b, True); other.add("A"); other.add("B"); quiet.sync(); quiet.js("log.length=0;P.o.events.onError({data:150})"); quiet.g.wait_for_timeout(150)
    ok("one that cannot play, never started: the next one waits in silence", quiet.playing() == "A" and quiet.js("P.s") != 1, (quiet.playing(), quiet.js("log")))
    # first visit of a phone whose video the shared list already has: at its end it must leave
    S.QUEUE.unlink(); other.add("C"); other.add("D"); late = Device(b, True, "X"); S.QUEUE.unlink(); other.add("C"); other.add("D")
    late.js("localStorage.removeItem('shared');localStorage.queue=JSON.stringify(" + json.dumps([VIDEO(k) for k in "DE"]) + ")"); late.g.reload(); late.g.wait_for_timeout(350); late.js("P.playVideo()"); late.do("P.end()")
    ok("a video both had before the first visit leaves at its end", "D" not in server() and sorted(server()) == ["C", "E"], server())
    # its first answer was an empty list; later its video is taken out and added again elsewhere
    S.QUEUE.unlink(missing_ok=True); early = Device(b, False); early.js("localStorage.clear()"); early.g.reload(); early.g.wait_for_timeout(350); early.add("A"); early.do("build(queue[0].id)"); early.js("P.playVideo()"); other.sync(); other.out("A"); other.add("A"); early.sync(); early.do("P.end()")
    ok("after an empty first answer too, only the entry that played leaves", server() == "A", server())
    # YouTube starts a Short over without saying that it ended
    S.QUEUE.unlink(); other.js("localStorage.clear()"); loop = Device(b, True); [loop.add(k) for k in "CBA"]; loop.do("build(queue[0].id)")
    at = lambda t: loop.do(f"P.getDuration=()=>60;P.getCurrentTime=()=>{t};postMessage('x','*')")
    loop.js("P.playVideo()"); at(30); at(1); ok("back to the start from the middle is a hand", loop.playing() == "A" and server() == "ABC", (loop.playing(), server()))
    at(59); at(0.4); ok("from the end to the start: the next one", loop.playing() == "B" and server() == "BC", (loop.playing(), server()))
    at(59); loop.js("P.pauseVideo()"); at(59); loop.js("P.s=1"); at(1); ok("after a pause it is a hand", loop.playing() == "B" and server() == "BC", (loop.playing(), server()))
    loop.do("location.hash='#'+queue[0].id"); loop.js("P.playVideo()"); at(59); at(1); ok("outside the playlist it stops", loop.js("P.s") == 2 and server() == "BC", (loop.js("P.s"), server()))
    quiet.js("P.playVideo();log.length=0;stopAt=Date.now()-1;Storage.prototype.setItem=()=>{throw new DOMException('full','QuotaExceededError')};try{tick()}catch{}")
    ok("the sleep timer stops also when the phone's storage is full", quiet.js("P.s") == 2, quiet.js("P.s"))
    ok("no script errors", not (phone.errs + other.errs + second.errs + third.errs), phone.errs + other.errs)
    b.close()
print("FAILED" if bad else "ALL OK", "shared", sys.argv[1], bad); sys.exit(bool(bad))
