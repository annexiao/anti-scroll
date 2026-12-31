// Drives the installed app through the WebView inspector and measures real playback.
//   ADB=<sdk>/platform-tools/adb node scripts/measure.mjs <adb device> <seconds per video> <video id>... [--smaller]
// --smaller: switch to the smaller frame 15 s after the start, then measure.
import { execFileSync } from 'node:child_process';
const args = process.argv.slice(2), force = args.includes('--smaller');
const [device, secs, ...ids] = args.filter(a => a !== '--smaller');
const adb = (...a) => execFileSync(process.env.ADB || 'adb', ['-s', device, ...a], { encoding: 'utf8' }).trim();
const pid = adb('shell', 'pidof', 'io.github.annexiao.antiscroll');
adb('forward', 'tcp:9334', `localabstract:webview_devtools_remote_${pid}`);
const page = (await (await fetch('http://127.0.0.1:9334/json')).json()).find(x => x.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl), waiting = {}; let n = 0, ctx = [];
const send = (method, params = {}) => new Promise(r => { waiting[++n] = r; ws.send(JSON.stringify({ id: n, method, params })); });
ws.onmessage = e => {
  const d = JSON.parse(e.data);
  if (d.id) return waiting[d.id]?.(d);
  if (d.method === 'Runtime.executionContextCreated') ctx.push(d.params.context);
  if (d.method === 'Runtime.executionContextDestroyed') ctx = ctx.filter(c => c.id !== d.params.executionContextId);
  if (d.method === 'Runtime.executionContextsCleared') ctx = [];
};
await new Promise(r => { ws.onopen = r; });
await send('Runtime.enable');
const wait = s => new Promise(r => setTimeout(r, s * 1000));
const main = expression => send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
const probe = `(()=>{const v=document.querySelector('video'),m=document.querySelector('#movie_player');if(!v||!m)return null;const q=v.getVideoPlaybackQuality();let codec='',track='';try{codec=m.getStatsForNerds().codecs}catch{}try{const t=m.getAudioTrack();track=t&&t.getLanguageInfo?t.getLanguageInfo().name+' of '+m.getAvailableAudioTracks().length:''}catch{}
return JSON.stringify({t:v.currentTime,size:v.videoWidth+'x'+v.videoHeight,dropped:q.droppedVideoFrames,total:q.totalVideoFrames,codec,track,ad:m.classList.contains('ad-showing'),captions:!!document.querySelector('.caption-window')})})()`;
async function read() {
  for (const c of ctx.filter(c => /youtube/.test(c.origin) && c.auxData?.isDefault).reverse()) {
    const r = await send('Runtime.evaluate', { expression: probe, contextId: c.id, returnByValue: true });
    if (r.result?.result?.value) return JSON.parse(r.result.result.value);
  }
  return null;
}
for (const id of ids) {
  await main(`app.measure('${id}');0`);
  await wait(12);
  if (force) { await wait(3); await main('app.smaller();0'); await wait(14); }
  let a = await read(), last = a, ads = 0, sizes = new Set(), played = 0, watched = 0, dropped = 0, total = 0; const step = 2;
  if (!a) { console.log(id, 'no video:', 'the app says: ' + (await main("document.getElementById('say').innerText")).result.result.value); continue; }
  // 356x200 is not exactly 16:9, so it may be shown one pixel lower.
  const frame = (await main(`(()=>{const f=document.querySelector('#stage iframe'),r=f.getBoundingClientRect();return f.offsetWidth+'x'+f.offsetHeight+' shown at '+Math.round(r.width)+'x'+Math.round(r.height)})()`)).result.result.value;
  if (!/ shown at 960x5(39|40)$/.test(frame) || (force && !frame.startsWith('356x200'))) { console.log(id, 'wrong frame:', frame); continue; }
  const t0 = Date.now();
  while (Date.now() - t0 < secs * 1000) {
    await wait(step);
    const p = await read(); if (!p) { if (!(await main('app.playing')).result.result.value) break; continue; } // no video for a moment: the app is changing the frame size
    if (p.total < last.total) { dropped += last.dropped - a.dropped; total += last.total - a.total; a = { ...p, dropped: 0, total: 0 }; }
    if (p.ad) ads++; else { sizes.add(p.size); if (p.t > last.t && p.t - last.t < step * 3) played += p.t - last.t; }
    last = p;
  }
  watched = (Date.now() - t0) / 1000;
  console.log(id, frame, `played ${played.toFixed(1)} of ${watched.toFixed(1)}s`, [...sizes].join(' '), last.codec, `dropped ${dropped + last.dropped - a.dropped}/${total + last.total - a.total}`, `ad samples ${ads}`, `audio "${last.track}"`, `captions ${last.captions}`);
}
await main('app.back();0');
process.exit(0);
