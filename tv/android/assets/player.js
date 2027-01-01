import { SIZES, FIRST, begin, guard, resumeAt } from './guard.js';
import { track, languages } from './captions.js';
import { ask } from './ask.js';
import { put, drop as forget, get } from './store.js';

const log = m => console.log('ANTISCROLL ' + m);
const SCRIPT = 15, STUCK = 30; // seconds: YouTube's script does not come; nothing moves although it should play
const STALL = 1; // seconds of buffering that count as a stall
const CAPTIONLESS = 5; // seconds after it began to play: a video whose caption part has not loaded by then has no captions
const WIDTH = 960;
const now = () => performance.now() / 1000;

// YouTube's script calls a global when it is ready. After a failure the next video asks for it again.
let api = null, tries = 0;
function youtube() {
  return api ??= new Promise((yes, no) => {
    const s = document.createElement('script');
    const fail = why => { clearTimeout(limit); if (window.onYouTubeIframeAPIReady === ready) delete window.onYouTubeIframeAPIReady; api = null; s.remove(); no(new Error(why)); };
    const ready = () => { clearTimeout(limit); yes(); };
    const limit = setTimeout(() => fail('YouTube script timed out'), SCRIPT * 1000);
    window.onYouTubeIframeAPIReady = ready;
    // A new address each time: the engine makes a second request for the same address wait for the first, which may be the one that hangs.
    s.src = 'https://www.youtube.com/iframe_api' + (tries++ ? '?try=' + tries : '');
    s.onerror = () => fail('no YouTube script');
    document.head.append(s);
  });
}

const key = id => 'pos:' + id;

/** One video at a time inside `stage`. Every play, stop, and change of frame takes a new turn; whatever arrives for an older turn is ignored. */
export function makePlayer(stage) {
  let turn = 0, yt = null, cur = null, timer = null;

  const at = () => (yt && yt.getCurrentTime ? yt.getCurrentTime() || 0 : 0);
  const state = () => (yt && yt.getPlayerState ? yt.getPlayerState() : -1);
  // Until this frame has played, the place it should start from is the truth, not what the new player says.
  const place = () => (cur.playing ? at() : cur.start);
  function save() {
    if (cur && cur.keep && cur.played && place() > 0) put(key(cur.id), Math.floor(place()));
  }
  function drop() {
    clearInterval(timer);
    const old = yt;
    yt = null;
    try { if (old && old.destroy) old.destroy(); } catch (e) { log('destroy: ' + e.message); }
    stage.replaceChildren();
    ask('/app/screen-off');
  }

  // The frame is small so that YouTube sends 480p or 720p; only its scale fills the screen.
  function build(start) {
    const mine = turn;
    const [w, h] = SIZES[cur.guard.size];
    const box = document.createElement('div'), frame = document.createElement('div');
    frame.style.cssText = `position:absolute;left:0;top:0;width:${w}px;height:${h}px;transform-origin:0 0;transform:scale(${WIDTH / w})`;
    frame.append(box);
    stage.replaceChildren(frame);
    Object.assign(cur, { start, ready: false, playing: false, moved: now(), last: '', buffering: 0, loaded: false, asked: '', captioned: false, seconds: 0, since: 0 });
    const ifMine = f => e => { if (mine === turn) f(e); };
    yt = new YT.Player(box, {
      width: w, height: h, videoId: cur.id,
      // Without YouTube's own buttons: the small frame is scaled up, so they are huge, and the remote cannot reach them.
      // cc_load_policy: YouTube then always chooses captions by itself, and that choice tells which ones there are. Cleared at once below.
      playerVars: { autoplay: 0, controls: 0, cc_load_policy: 1, playsinline: 1, rel: 0, start: Math.floor(start), origin: location.origin },
      events: {
        onReady: ifMine(() => { cur.ready = true; if (cur.rate !== 1) yt.setPlaybackRate(cur.rate); if (!cur.held) yt.playVideo(); }),
        // YouTube turns English captions on by itself here, also over Chinese videos. This event says the caption part has loaded.
        // An empty track also clears the "captions on" setting that YouTube keeps on the TV; unloading the part here did not hold.
        onApiChange: ifMine(() => { if ((yt.getOptions() || []).includes('captions')) { cur.loaded = true; caption(); } }),
        onError: ifMine(e => fail(e.data)),
        onStateChange: ifMine(e => changed(e.data)),
      },
    });
  }
  function caption() {
    if (!cur.own) { // before it is cleared; when YouTube has not chosen yet, tick() comes back to it
      const t = yt.getOption('captions', 'track');
      if (t && t.languageCode) cur.own = t; else if (cur.seconds < 2) return;
    }
    cur.captioned = true;
    const list = yt.getOption('captions', 'tracklist'), to = cur.captions ? track(list, cur.captions, cur.own) : {};
    // YouTube limits how often it translates, so the same translation is not asked for twice.
    if (to.translationLanguage && cur.asked === JSON.stringify(to)) return;
    cur.asked = JSON.stringify(to);
    // Cleared first: otherwise YouTube keeps its own choice, automatic English, when a video has none in its own language.
    yt.setOption('captions', 'track', {});
    // YouTube remembers a translation and would ask for it again at the start of every later video. Any plain track ends that.
    if (!cur.captions && cur.own && cur.own.translationLanguage) {
      yt.setOption('captions', 'track', { languageCode: cur.own.languageCode });
      yt.setOption('captions', 'track', {});
    }
    if (cur.captions) yt.setOption('captions', 'track', to);
    if (cur.own) cur.own = { ...cur.own, translationLanguage: to.translationLanguage };
    log(`captions ${cur.asked}, own ${cur.own && cur.own.languageCode}`);
  }
  function fail(code) {
    log(`fail ${cur.id} ${code}`);
    save();
    const { onFail } = cur;
    turn++; cur = null; drop();
    onFail(code);
  }
  function changed(s) {
    cur.buffering = s === 3 ? now() : 0;
    if (s === 1) {
      if (cur.held) { yt.pauseVideo(); return; } // HOME was pressed while it was still loading
      cur.played = cur.playing = true;
      cur.since ||= now();
      if (cur.jump !== null) { const to = cur.jump; cur.jump = null; yt.seekTo(to, true); }
      ask('/app/screen-on');
      cur.onPause(false);
    }
    if (s === 2) {
      save(); ask('/app/screen-off');
      const all = yt.getDuration();
      if (!all || at() < all - 1) cur.onPause(true); // YouTube also pauses for a moment at the very end
    }
    if (s === 0 && !cur.leaving()) {
      const { id, keep, onEnd } = cur;
      log(`end ${id}`);
      turn++; cur = null; drop();
      if (keep) forget(key(id));
      onEnd();
    }
  }
  // Now and then YouTube starts a Short over by itself and never says that it ended: from the last seconds straight back to the first ones.
  function startedOver(s) {
    if (s === 3) return false;
    const place = at(), all = yt.getDuration ? yt.getDuration() : 0, was = cur.near;
    cur.near = s === 1 && all > 10 && place > all - 3;
    return was && s === 1 && place < 3;
  }
  function tick() {
    if (!cur || !yt) return;
    if (startedOver(state())) { changed(0); return; }
    const t = now(), s = state(), quality = yt.getPlaybackQuality ? yt.getPlaybackQuality() : '';
    cur.ticks++;
    if (cur.ticks % 10 === 0) log(`at ${at().toFixed(0)} state ${s} ${quality} size ${cur.guard.size}`);
    if (cur.ticks % 5 === 0 && s === 1) save();
    // Once more when it plays: YouTube's list of captions sometimes comes after the event, and a request before it is lost.
    if (s === 1 && ++cur.seconds === 2 && cur.loaded) caption();
    else if (cur.captioned && !cur.own && (yt.getOption('captions', 'track') || {}).languageCode) caption(); // YouTube chose late

    // Something moves when the time or the loaded part changes. A pause and HOME may last as long as they like.
    const seen = at() + ' ' + (yt.getVideoLoadedFraction ? yt.getVideoLoadedFraction() : 0);
    if (seen !== cur.last || s === 1 || s === 2 || cur.held) { cur.last = seen; cur.moved = t; }
    if (t - cur.moved > STUCK) {
      if (cur.played && !cur.again) { cur.again = true; smaller(); } else fail('nothing moves'); // one more try in a new frame
      return;
    }
    const r = guard(cur.guard, { t, playing: s === 1, buffering: s === 3 && cur.buffering > 0 && t - cur.buffering >= STALL, quality });
    cur.guard = r.state;
    if (r.action === 'smaller') change();
  }
  function change() {
    const start = place();
    log(`smaller at ${start.toFixed(0)}`);
    save();
    turn++;
    const old = yt; yt = null;
    if (old && old.destroy) old.destroy();
    build(start);
  }
  function smaller() {
    if (!cur || !yt) return;
    cur.guard = { ...begin(now()), size: Math.min(cur.guard.size + 1, SIZES.length - 1) };
    change();
  }

  return {
    /** callbacks: onEnd(), onFail(code), onPause(yes): paused, or playing again. keep: read and write where the video was left. captions: a language, or '' for none. leaving: true when a jump back is about to come, so the end does not count. */
    async play(video, { onEnd, onFail, onPause = () => {}, keep = true, captions = '', leaving = () => false }) {
      save();
      const mine = ++turn;
      drop();
      cur = { id: video.id, keep, captions, leaving, onEnd, onFail, onPause, rate: 1, guard: { ...begin(now()), size: FIRST }, again: false, played: false, playing: false, held: false, ready: false, ticks: 0, start: 0, jump: null, own: null };
      timer = setInterval(tick, 1000);
      log(`play ${video.id}`);
      try { await youtube(); } catch (e) { if (mine === turn) fail(e.message); return; }
      if (mine === turn) build(keep ? resumeAt(get(key(video.id), 0), video.seconds, video.short) : 0);
    },
    toggle() {
      if (!cur) return;
      const waiting = cur.held;
      cur.held = false;
      cur.moved = now();
      if (!cur.ready) return; // it starts when it is ready
      if (!waiting && (state() === 1 || state() === 3)) yt.pauseVideo(); else yt.playVideo();
    },
    get rate() { return cur ? cur.rate : 1; },
    set rate(r) {
      if (!cur) return;
      cur.rate = r;
      if (cur.ready) yt.setPlaybackRate(r); // otherwise it is set when the frame is ready
    },
    captions(language) {
      if (!cur) return;
      cur.captions = language;
      if (cur.captioned) caption(); // otherwise they are set when the caption part has loaded
    },
    /** Are the captions on the screen a translation? */
    get translated() { return !!cur && cur.asked.includes('translationLanguage'); },
    /** What the captions can be in: [] when the video has none, null while that is not known yet. */
    get languages() {
      if (!cur) return null;
      if (cur.captioned) return languages(yt.getOption('captions', 'tracklist'), cur.own);
      return cur.since && now() - cur.since >= CAPTIONLESS && !cur.loaded ? [] : null;
    },
    seek(to) {
      if (!cur) return;
      if (!cur.playing) { cur.jump = to; return; } // the frame is being changed: once it plays
      cur.near = false;
      yt.seekTo(to, true);
      cur.guard = { ...begin(now()), size: cur.guard.size, stalls: cur.guard.stalls };
    },
    /** HOME: silent now, and a video that is still loading does not start. */
    hold() {
      if (!cur) return;
      cur.held = true;
      if (yt && yt.pauseVideo) yt.pauseVideo();
      save();
      ask('/app/screen-off');
    },
    stop() { if (cur) { save(); turn++; cur = null; drop(); } },
    get id() { return cur && cur.id; },
    /** Where the video is, or null when it is not playing or paused yet. */
    get time() { return cur && cur.playing ? at() : null; },
    get length() { return (yt && yt.getDuration && yt.getDuration()) || 0; },
    smaller,
  };
}
