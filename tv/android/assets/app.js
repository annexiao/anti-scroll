import { makePlayer } from './player.js';
import { parse, visible, knownNow, firstKnown, news, badge, when, length, monthDay } from './model.js';
import { COLUMNS, move, back, restore } from './focus.js';
import { FIRST, step, share, due, clock } from './sleep.js';
import { spoken } from './captions.js';
import { aim } from './seek.js';
import './playlist.js';
import './seen.js';
import { nextUp } from './nextup.js';
import { ask } from './ask.js';
import { get as stored, put as store } from './store.js';

const $ = id => document.getElementById(id);
const log = m => console.log('ANTISCROLL ' + m);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const cat = () => $('cat').content.cloneNode(true);

// creators[0] is the playlist, drawn like a creator; the cat is row -1.
const PLAYLIST = 0;
let creators = [{ list: true, name: 'Playlist', videos: [] }], at = { zone: 'creators', creator: 1, video: 0 };
let screen = 'list'; // list | sleep | menu | watch | empty | dark
let minutes = FIRST, stopAt = stored('stopAt', 0);
if (due(stopAt, Date.now())) stopAt = 0; // it ran out while the app was closed
const player = makePlayer($('stage'));

/* ---- drawing ---- */
const ROW = 44, CAT = 64, TOP = 27, CARD_W = 204, GAP = 17, CARD_H = 200, LEFT = 14;
const HEIGHT = () => $('main').clientHeight;

function drawRows() {
  const row = (i, cls, ...kids) => el('div', { className: 'row' + cls + (at.creator === i ? ' at' : '') + (at.creator === i && at.zone === 'creators' && screen === 'list' ? ' focus' : '') }, ...kids);
  const known = stored('known', {});
  $('rows').replaceChildren(
    row(-1, ' cat', cat(), el('span', { textContent: stopAt ? 'until ' + clock(new Date(stopAt)) : '' })),
    ...creators.map((c, i) => {
      if (c.list) return row(i, '', el('span', { textContent: c.name }), el('span', { className: 'count', textContent: c.videos.length || '' }));
      const n = badge(news(c, known[c.name] ?? []));
      return row(i, '', el('span', { textContent: c.name }), ...(n ? [el('span', { className: 'new', textContent: n })] : []));
    }));
  // Keep the focused row away from the edges, and the ends of the list at the safe margin.
  const y = at.creator < 0 ? 0 : CAT + at.creator * ROW, all = CAT + creators.length * ROW;
  const shift = Math.max(0, Math.min(y - HEIGHT() / 2 + ROW, all + 2 * TOP - HEIGHT()));
  $('rows').style.transform = `translateY(${TOP - shift}px)`;
}

// Only the rows of covers near the focus exist: one creator has several hundred videos.
let drawn = new Map(), drawnFor = null;
function drawGrid() {
  const c = creators[at.creator];
  if (c !== drawnFor) { drawn = new Map(); drawnFor = c; $('grid').replaceChildren(); $('grid').style.transition = 'none'; }
  if (!c) return;
  const lined = new Set(creators[PLAYLIST].videos.map(v => v.id));
  if (c.list && !c.videos.length) { $('grid').replaceChildren(); return; }
  const row = Math.floor(at.video / COLUMNS), now = new Date(), want = new Set();
  for (let i = Math.max(0, (row - 2) * COLUMNS); i < Math.min(c.videos.length, (row + 4) * COLUMNS); i++) {
    want.add(i);
    if (drawn.has(i)) continue;
    const v = c.videos[i];
    const card = el('div', { className: 'card' },
      el('img', { alt: '', src: `https://i.ytimg.com/vi/${v.id}/mqdefault.jpg` }),
      el('b', { textContent: v.title }),
      el('i', { textContent: [length(v.seconds), c.list ? v.who : when(v, now)].filter(Boolean).join(' · ') }));
    card.style.left = LEFT + (i % COLUMNS) * (CARD_W + GAP) + 'px';
    card.style.top = Math.floor(i / COLUMNS) * CARD_H + 'px';
    drawn.set(i, card); $('grid').append(card);
  }
  for (const [i, card] of drawn) {
    if (!want.has(i)) { card.remove(); drawn.delete(i); } else {
      card.classList.toggle('focus', at.zone === 'videos' && i === at.video);
      card.classList.toggle('in', !c.list && lined.has(c.videos[i].id));
    }
  }
  const rows = Math.ceil(c.videos.length / COLUMNS), shift = Math.max(0, Math.min((row - 0.6) * CARD_H, rows * CARD_H + 2 * TOP - HEIGHT()));
  $('grid').style.transform = `translateY(${TOP - shift}px)`;
  requestAnimationFrame(() => { $('grid').style.transition = ''; });
}

function drawSleep() {
  const p = $('sleep');
  if (stopAt) {
    p.replaceChildren(cat(), el('p', { className: 'stop', textContent: 'Stops at ' + clock(new Date(stopAt)) + ', ' + Math.max(1, Math.ceil((stopAt - Date.now()) / 6e4)) + ' min left' }), el('p', { className: 'button', textContent: 'Cancel the timer' }));
    return;
  }
  const fill = el('u'); fill.style.width = share(minutes) * 100 + '%';
  p.replaceChildren(cat(), el('p', { className: 'big', textContent: minutes + ' min' }), el('div', { className: 'track' }, fill), el('p', { className: 'stop', textContent: 'Stops at ' + clock(new Date(Date.now() + minutes * 6e4)) }));
}

const MENU = ['Move to the top', 'Move up', 'Move down', 'Remove'];
let menu = null; // {key, at}: what a long press on a video in the playlist opened
function drawMenu() {
  const v = creators[PLAYLIST].videos.find(x => x.key === menu.key);
  $('menu').replaceChildren(el('b', { textContent: v.title }), ...MENU.map((t, i) => el('p', { textContent: t, className: i === menu.at ? 'focus' : '' })));
}
let late = false, old = ''; // what stands above the list: changes the other devices have not got yet; an old list of videos
function drawHint() {
  $('stale').textContent = [old, late ? 'Playlist changes are not on your other devices yet' : ''].filter(Boolean).join('. ');
  $('stale').hidden = !$('stale').textContent;
  const inside = screen === 'list' && at.creator === PLAYLIST, none = !creators[PLAYLIST].videos.length;
  $('hint').hidden = !inside || !none;
  $('hint').textContent = 'Hold OK on a cover, or tap + on your phone, to add a video here';
}

function draw() {
  $('list').hidden = !['list', 'sleep', 'menu'].includes(screen);
  $('watch').hidden = screen !== 'watch';
  $('empty').hidden = screen !== 'empty';
  $('dark').hidden = screen !== 'dark';
  $('grid').hidden = screen !== 'list' || at.creator < 0;
  $('menu').hidden = screen !== 'menu';
  drawHint();
  if (screen === 'menu') drawMenu();
  $('sleep').hidden = screen !== 'sleep';
  if (screen === 'sleep') drawSleep();
  if (!$('list').hidden) { drawRows(); drawGrid(); }
}
function show(s) { letGo(); screen = s; draw(); }
const home = () => (creators.length > 1 ? 'list' : 'empty');

/* ---- the list ---- */
let waiting = null, loading = false; // `waiting`: a list that came in during a video
// What was opened on any device, for the red numbers. Made before use() fills in this TV's guesses.
const marks = Seen.device({
  get: () => stored('marks', null), put: s => store('marks', s), known: () => stored('known', {}), keep: k => store('known', k), changed: () => draw(),
  send: async (rev, changes) => (await ask('/seen?sent=' + encodeURIComponent(JSON.stringify({ rev, changes })))).json(),
});
function use(list) {
  const known = stored('known', {}), now = Date.now();
  for (const c of list) known[c.name] ??= firstKnown(c, now);
  store('known', known);
  const next = [creators[PLAYLIST], ...list];
  at = restore(at, creators, next);
  creators = next; drawnFor = null;
  if (screen === 'empty') screen = 'list';
}
function take(list) { if (screen === 'watch') waiting = list; else { use(list); draw(); } }
const read = async r => { const list = visible(parse(await r.text())); if (!list.length) throw new Error('empty list'); return list; };

async function load() {
  if (loading) return;
  loading = true;
  try { await loadBoth(); } catch (e) { log('list: ' + e.message); } finally { loading = false; }
}
async function loadBoth() {
  try {
    if (creators.length < 2) {
      const r = await ask('/list/saved');
      if (r.ok) { take(await read(r)); }
    }
  } catch (e) { log('saved list: ' + e.message); }
  try {
    const r = await ask('/list/fresh');
    if (!r.ok) throw new Error('no connection');
    const list = await read(r);
    if (!(await ask('/list/keep?id=' + r.headers.get('X-Pending'))).ok) log('the list was not saved');
    old = '';
    take(list);
    log(`list ${list.length} creators`);
  } catch (e) {
    log('fresh list: ' + e.message);
    if (creators.length > 1) {
      const savedAt = Number((await ask('/list/saved')).headers.get('X-Saved-At'));
      old = 'Cannot reach your computer' + (savedAt ? `. This list is from ${monthDay(new Date(savedAt))}` : '');
      draw();
    } else {
      $('empty').textContent = 'No list yet. Is your computer on, and is Anti Scroll running? Its first refresh takes a few minutes. Then press OK';
      if (screen !== 'dark') show('empty');
    }
  }
}

/* ---- the playlist, shared with the other devices ---- */
let onList = null; // {key, id, was}: the entry that plays, and the list when it was last in it
const broken = new Set();
// Entries played to the end. When nothing can be stored they come back with the next answer, and would take turns all night.
const finished = new Set();
let paused = false; // since HOME, until OK
function arrived(next) {
  store('queue', next);
  if (onList && next.some(x => x.key === onList.key)) onList.was = next;
  const now = [{ ...creators[PLAYLIST], videos: next }, ...creators.slice(1)];
  at = restore(at, creators, now);
  if (at.creator === PLAYLIST) drawnFor = null;
  creators = now;
  if (screen === 'menu' && !next.some(x => x.key === menu.key)) screen = 'list';
  draw();
}
const shared = Playlist.device({
  get: () => stored('shared', null), put: s => store('shared', s), old: () => stored('queue', []), bring: true, most: 10, changed: arrived,
  late: yes => { if (late !== yes) { late = yes; draw(); } },
  send: async changes => (await ask('/queue' + (changes.length ? '?changes=' + encodeURIComponent(JSON.stringify(changes)) : ''))).json(),
});
function playEntry(e) {
  const list = creators[PLAYLIST].videos;
  at = { zone: 'videos', creator: PLAYLIST, video: Math.max(0, list.findIndex(x => x.key === e.key)) };
  watch(e);
  onList = { key: e.key, id: e.id, was: list };
}
/** The next one starts at once; the server hears of it afterwards. */
function advance(done) {
  const { key, id, was } = onList;
  if (done) finished.add(key);
  const next = nextUp(creators[PLAYLIST].videos.filter(x => !finished.has(x.key)), was, id, broken);
  if (done) shared.remove(key);
  if (due(stopAt, Date.now())) return timeUp();
  if (next && !away && !paused) playEntry(next); else if (done) leaveVideo(); else return false;
  return true;
}
function longPress() {
  const c = creators[at.creator], v = c?.videos[at.video];
  if (!v || screen !== 'list') return; // the list changed meanwhile
  if (c.list) { menu = { key: v.key, at: 0 }; return show('menu'); }
  const there = creators[PLAYLIST].videos.find(x => x.id === v.id);
  if (there) shared.remove(there.key); else shared.add({ id: v.id, title: v.title, seconds: v.seconds, who: v.who || c.name, short: v.short });
}
function choose() {
  const list = creators[PLAYLIST].videos, i = list.findIndex(x => x.key === menu.key), { key, at: what } = menu;
  screen = 'list';
  if (what === 0 && i > 0) shared.move(key, list[0].key);
  else if (what === 1 && i > 0) shared.move(key, list[i - 1].key);
  else if (what === 2 && i < list.length - 1) shared.move(key, list[i + 2]?.key ?? null);
  else if (what === 3) shared.remove(key);
  draw();
}

/* ---- watching ---- */
function leaveVideo() {
  stay();
  onList = null;
  player.stop();
  screen = home();
  if (waiting) { use(waiting); waiting = null; }
  draw();
}
let language = 'en';
const captions = () => (stored('captions', false) ? language : '');
function watch(v, keep = true) {
  $('say').textContent = v.title;
  language = spoken(v.who || (creators[at.creator]?.name ?? ''), v.title);
  onList = null;
  stay();
  paused = still = false;
  note('');
  show('watch');
  player.play(v, { keep, captions: keep ? captions() : '', leaving: () => going && going.to < player.length - 1, onPause: yes => { still = yes; if (!going && !choosing()) note(''); }, onEnd: () => (onList ? advance(true) : leaveVideo()), onFail: () => {
    if (onList) { broken.add(onList.id); if (advance(false)) return; }
    $('say').textContent = 'This video cannot be played here';
  } });
}

// A line under the video for a moment. The video gets smaller meanwhile: nothing may lie over YouTube's player.
let noteTimer = null;
let still = false; // the video is paused: the time stays under it, and what Up and Down do
const resting = () => el('div', {}, progress(player.time ?? 0, player.length), el('p', { className: 'keys', textContent: 'Up: speed    Down: captions' }));
function note(what, ms = 3000) {
  const rest = !what && still;
  if (rest) what = resting();
  $('note').replaceChildren(what);
  $('note').hidden = !what;
  $('watch').classList.toggle('noted', !!what);
  if (what && !rest) noteFor(ms); else clearTimeout(noteTimer);
}
function noteFor(ms) { clearTimeout(noteTimer); noteTimer = setTimeout(note, ms, ''); }
function progress(to, length) {
  if (!length) return el('div', { className: 'seek', textContent: spot(to) });
  const track = el('div', { className: 'track' }, el('u'));
  track.firstChild.style.width = to / length * 100 + '%';
  return el('div', { className: 'seek' }, el('span', { textContent: spot(to) }), track, el('span', { textContent: spot(length) }));
}
// Down shows the time without moving the video, as in YouTube's own app; Down again, while it is there, is for the captions.
// A paused video shows its time already.
const peek = () => el('div', { className: 'peek' }, progress(player.time ?? 0, player.length), el('p', { className: 'keys', textContent: 'Down again: captions' }));
const peeking = () => !!$('note').querySelector('.peek');
function look() {
  if (going || player.time === null) return;
  if (still || peeking()) captionRow(); else note(peek(), 5000);
}
// The languages of the captions; while they are there, left and right choose. A language is for this video only; off, and on again, is kept.
const OFF = { code: '', name: 'Off' }, ROOM = 5; // how many fit on the line
const choices = () => [OFF, ...(player.languages || [])];
const chosen = all => Math.max(0, all.findIndex(l => l.code === captions()));
function captionRow() {
  const all = choices(), i = chosen(all);
  if (all.length === 1) return note(el('span', { textContent: player.languages ? 'This video has no captions' : 'The captions are still loading' }));
  const from = Math.max(0, Math.min(i - 2, all.length - ROOM)), end = from + ROOM;
  note(el('div', { className: 'choices languages' }, ...(from ? ['‹'] : []), ...all.slice(from, end).map(l => el('span', { className: l === all[i] ? 'on' : '', textContent: l.name })), ...(end < all.length ? ['›'] : [])), 4000);
}
function caption(dir) {
  const all = choices();
  if (all.length === 1) return captionRow(); // the frame is being changed: nothing to choose, so nothing is stored
  const to = all[Math.max(0, Math.min(all.length - 1, chosen(all) + dir))];
  if (to.code) language = to.code;
  store('captions', !!to.code);
  player.captions(captions());
  captionRow();
}

// Up shows the speeds; while they are there, left and right choose. At 2 a projector's CPU dropped a third of the frames.
const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5];
const choosing = () => $('note').querySelector('.choices');
const speeds = () => note(el('div', { className: 'choices speeds' }, ...SPEEDS.map(r => el('span', { className: r === player.rate ? 'on' : '', textContent: r + '×' }))), 4000);
function speed(dir) {
  player.rate = SPEEDS[Math.max(0, Math.min(SPEEDS.length - 1, SPEEDS.indexOf(player.rate) + dir))];
  speeds();
}

// Left and right only move a time on the screen; the video jumps once, after the key is let go. Every jump makes YouTube load again.
const LET_GO = 350, LOST = 1500; // ms: after the key is up, so that several taps make one jump; when no "up" comes
let going = null, goTimer = null;
const spot = s => length(s) || '0:00';
function go(dir, repeat) {
  const from = player.time;
  if (from === null || (repeat && !going)) return;
  going = aim(going, { from, dir, repeat, now: performance.now(), length: player.length });
  note(progress(going.to, player.length), LOST + 800);
  arrive(LOST);
}
function arrive(ms) {
  clearTimeout(goTimer);
  goTimer = setTimeout(() => { player.seek(going.to); going = null; noteFor(800); }, ms);
}
function stay() { clearTimeout(goTimer); going = null; }

/* ---- sleep timer ---- */
function setStop(t) { stopAt = t; store('stopAt', t); }
function timeUp() {
  log('sleep timer');
  setStop(0);
  stay();
  player.stop();
  if (waiting) { use(waiting); waiting = null; }
  onList = null;
  minutes = FIRST;
  show('dark');
  return true;
}
setInterval(() => {
  if (screen === 'sleep') drawSleep();
  const bar = $('note').querySelector('.peek .seek');
  if (bar && player.time !== null) bar.replaceWith(progress(player.time, player.length)); // the time goes on
  if (due(stopAt, Date.now())) timeUp();
}, 1000);

/* ---- keys ---- */
// OK on a cover: a short press plays, a long one is for the playlist. A TV repeats a key that is held, so a press
// without repeats was a short one even when its "up" got lost.
const LONG = 650;
let press = null, away = false;
function letGo() { if (press) { clearTimeout(press.timer); press = null; } }
function pressed() {
  letGo();
  press = { repeats: 0, timer: setTimeout(() => { const long = press.repeats > 0; press = null; if (long) longPress(); else shortPress(); }, LONG) };
}
function shortPress() {
  const c = creators[at.creator], v = c?.videos[at.video];
  if (screen !== 'list' || at.zone !== 'videos' || !v) return;
  broken.clear();
  if (c.list) playEntry(v); else watch(v);
}
const keys = {
  list(k) {
    if (k === 'back') { const to = back(at); if (!to) return void ask('/app/exit'); at = to; return draw(); }
    if (k === 'ok' && at.zone === 'videos') return pressed();
    letGo();
    if (k === 'ok' && at.creator < 0) return show('sleep');
    const to = move(at, k === 'ok' ? 'right' : k, creators.map(c => c.videos.length));
    if (to.zone === 'videos' && at.zone === 'creators' && to.creator !== PLAYLIST) marks.mark({ [creators[to.creator].name]: knownNow(creators[to.creator]) });
    at = to; draw();
  },
  sleep(k) {
    if (k === 'back') return show('list');
    if (k === 'ok') { setStop(stopAt ? 0 : Date.now() + minutes * 6e4); return show('list'); }
    if (!stopAt) { minutes = step(minutes, k); drawSleep(); }
  },
  menu(k) {
    if (k === 'back') return show('list');
    if (k === 'ok') return choose();
    menu.at = Math.max(0, Math.min(MENU.length - 1, menu.at + (k === 'down' ? 1 : k === 'up' ? -1 : 0))); drawMenu();
  },
  watch(k, repeat) {
    const row = choosing(), ofLanguages = row?.classList.contains('languages');
    if (row && k !== 'playpause' && (ofLanguages || k !== 'down')) {
      if (repeat) return;
      if (k === 'left' || k === 'right') (ofLanguages ? caption : speed)(k === 'left' ? -1 : 1); else note('');
      return;
    }
    if (k === 'up' && !repeat) { if (going) { player.seek(going.to); stay(); } return speeds(); }
    if (k === 'back') return leaveVideo();
    if (k === 'ok' || k === 'playpause') { paused = false; player.toggle(); }
    if (k === 'down' && !repeat) look();
    if (k === 'left' || k === 'right') go(k === 'left' ? -1 : 1, repeat);
  },
  empty(k) { if (k === 'back') ask('/app/exit'); if (k === 'ok') load(); },
  dark(k, repeat) { if (!repeat) show(home()); }, // a key still held when the timer ran out is not a hand
};
window.onKey = (k, repeat = 0) => {
  if (k === 'ok' && repeat) { if (press) press.repeats++; return; }
  keys[screen](k, repeat > 0);
};
window.onKeyUp = k => {
  if (k === 'ok' && press) { letGo(); shortPress(); }
  if (going && (k === 'left' || k === 'right')) arrive(LET_GO);
};
window.onHide = () => { away = paused = true; letGo(); stay(); player.hold(); };
window.onShow = () => {
  away = false;
  shared.sync();
  if (due(stopAt, Date.now())) { setStop(0); leaveVideo(); } // it ran out while something else was on the screen
  if (screen === 'dark') show(home());
  marks.sync();
  load();
};
// From Main.java: YouTube did not send the captions. It limits how often it translates (429); other captions were never refused.
window.onCaptionsRefused = () => { if (screen === 'watch' && player.translated) note(el('span', { textContent: 'YouTube is not translating right now. Try again later' }), 6000); };
// For scripts/measure.mjs: the real watch screen, without touching where the video was left.
window.app = { measure: id => watch({ id, title: '', seconds: 0 }, false), smaller: player.smaller, back: leaveVideo, get playing() { return player.id; } };

draw();
load();
shared.start();
marks.sync();
setInterval(() => { if (!away && screen !== 'dark') { shared.sync(); marks.sync(); } }, 15000);
