// What has been seen of each creator, the same on every device: this device's side of it. The TV app has the same file.
// The server (web/seen.py) decides between two devices; here only what it has not got yet is kept apart.
globalThis.Seen = (() => {
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const without = (all, names) => Object.fromEntries(Object.entries(all).filter(([name]) => !(name in names)));
  /**
   *   get(), put(state)   kept on the device: {rev, pending}
   *   known(), keep(all)  {creator's name: [ids]}, what this device counts from
   *   send(rev, changes)  asks the server; resolves to {status, body}, status 0 = no answer
   *   changed()           another device has seen something
   * Make it before `known` gets its defaults: what stands there the first time is brought to the server, defaults are not.
   */
  function device({ get, put, known, keep, send, changed, most = 10 }) {
    const good = s => s && typeof s.rev === 'string' && s.pending && typeof s.pending === 'object';
    let here = good(get()) ? null : { rev: '', pending: { ...known() } }; // also the state when the device cannot store it
    const read = () => { const s = get(); return here || (good(s) ? s : { rev: '', pending: {} }); };
    function write(s) { put(s); here = same(get(), s) ? null : s; }
    if (here) write(here);
    let busy = false, again = false;
    async function sync() {
      if (busy) { again = true; return; }
      busy = true;
      try {
        do {
          again = false;
          const before = read(), sent = Object.fromEntries(Object.entries(before.pending).slice(0, most));
          let r; try { r = await send(before.rev, sent); } catch { return; }
          const refused = r.status === 400 || r.status === 413; // it will never take them
          if (!refused && !(r.status === 200 && r.body && typeof r.body.rev === 'string')) return;
          const now = read(), pending = Object.fromEntries(Object.entries(now.pending).filter(([name, ids]) => !same(ids, sent[name])));
          if (refused) { write({ rev: now.rev, pending }); return; }
          if (r.body.seen) { const old = known(), all = { ...old, ...without(r.body.seen, pending) }; if (!same(old, all)) { keep(all); changed(); } }
          write({ rev: r.body.rev, pending });
          again = again || Object.keys(pending).length > 0;
        } while (again);
      } finally { busy = false; }
    }
    return {
      sync,
      /** Opened here: {creator's name: [ids]}. */
      mark(changes) {
        keep({ ...known(), ...changes });
        const s = read();
        write({ rev: s.rev, pending: { ...s.pending, ...changes } });
        sync();
      },
    };
  }
  return { device };
})();
