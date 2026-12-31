// One playlist for every device: how a change is applied, and how it gets to the server and back.
// The TV app has the same file (tv/android/assets/playlist.js). The rules are also in web/playlist.py;
// tests/playlist-cases.json holds the cases that both must pass. Change them together.
globalThis.Playlist = (() => {
  const mark = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);

  /** Entries from before there was a shared list have no key yet. */
  const keyed = list => list.filter(x => x && x.id).map(x => (x.key ? x : { ...x, key: mark() }));

  /** The list after one change. An entry is one time a video was put in: {key, id, title, seconds, who, ...}. */
  function apply(entries, c, removed = []) {
    if (c.op === 'add') {
      const e = c.entry;
      if (entries.some(x => x.id === e.id || x.key === e.key) || (c.first && removed.includes(e.id))) return entries;
      return c.last ? [...entries, e] : [e, ...entries];
    }
    if (c.op === 'remove') return entries.filter(x => x.key !== c.key);
    if (c.op === 'move') {
      const e = entries.find(x => x.key === c.key), rest = entries.filter(x => x !== e);
      const at = c.before === null ? rest.length : rest.findIndex(x => x.key === c.before);
      return !e || at < 0 ? entries : [...rest.slice(0, at), e, ...rest.slice(at)];
    }
    return entries;
  }

  /**
   * One device's side of it.
   *   get(), put(state)   kept on the device once the server has answered: {on, born, rev, entries, pending}
   *   old()               before that: the list on this device, as `changed` last stored it
   *   bring               true: that list is added to the shared one the first time
   *   step                raise it to do the first time again, after the page before this one was back in use for a while
   *   send(changes)       asks the server; resolves to {status, body}, status 0 = no answer
   *   changed(entries, mine)   the list is different now; mine = through this device. It must store it at once.
   *   late(yes)           changes have been waiting for more than a minute, or no longer
   *   most                changes in one request
   */
  function device({ get, put, old = () => [], bring, step = 1, send, changed, late = () => {}, most = 100 }) {
    // Read from the device each time: a second open tab writes there too.
    let unstored = null; // the state when this device could not store it: full, or not allowed to
    const read = () => { const s = unstored ?? get(); return s && s.on === step && Array.isArray(s.entries) && Array.isArray(s.pending) ? s : { on: 0, entries: keyed(old()), pending: [] }; };
    const list = (s = read()) => s.pending.reduce((all, c) => apply(all, c), s.entries);
    let shown = '', busy = false, again = false, since = 0;
    function keep(s, mine) {
      if (s.on) {
        try { put(s); } catch { /* seen in the next line */ }
        unstored = JSON.stringify(get()) === JSON.stringify(s) ? null : s;
      }
      const now = list(s), text = JSON.stringify(now);
      if (text !== shown) { shown = text; changed(now, mine); }
    }
    function change(c) {
      const s = read();
      if (s.on) s.pending.push({ n: mark(), ...c }); else s.entries = apply(s.entries, c);
      keep(s, true); sync();
    }
    async function sync() {
      if (busy) { again = true; return; }
      busy = true;
      try {
        do {
          again = false;
          const sent = read().pending.slice(0, most);
          let r; try { r = await send(sent); } catch { r = { status: 0 }; }
          const s = read(), done = new Set(sent.map(c => c.n));
          if (r.status === 200 && r.body && Array.isArray(r.body.entries)) {
            if (!s.on) { s.pending = bring ? s.entries.map(entry => ({ n: mark(), op: 'add', entry, first: true, last: true })) : []; s.on = step; }
            else s.pending = s.pending.filter(c => !done.has(c.n));
            // Another tab may have had a newer answer meanwhile. A new file on the server (`born`) starts counting again.
            if (s.born !== r.body.born || !(r.body.rev < s.rev)) Object.assign(s, { born: r.body.born, rev: r.body.rev, entries: r.body.entries });
          } else if (r.status === 400 || r.status === 413) s.pending = s.pending.filter(c => !done.has(c.n)); // it will never take them
          else { // no answer: the changes stay for the next time
            if (s.pending.length) { since = since || Date.now(); late(Date.now() - since > 60000); }
            return;
          }
          since = 0; late(false);
          keep(s, false);
          again = again || s.pending.length > 0;
        } while (again);
      } finally { busy = false; }
    }
    return {
      list, sync,
      start() { keep(read(), true); return sync(); },
      add: video => change({ op: 'add', entry: { ...video, key: mark() } }),
      remove: key => change({ op: 'remove', key }),
      move: (key, before) => change({ op: 'move', key, before }),
    };
  }
  return { apply, device, keyed };
})();
