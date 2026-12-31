import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import '../android/assets/playlist.js';
import { nextUp } from '../android/assets/nextup.js';

const read = p => readFileSync(new URL(p, import.meta.url), 'utf8'), SITE = '../../';
const entry = k => ({ key: k, id: 'video-' + k, title: k }), list = s => [...s].map(entry), names = l => l.map(x => x.key).join('');

for (const c of JSON.parse(read(SITE + 'tests/playlist-cases.json'))) test('rule: ' + c.name, () => {
  const { video, ...change } = c.change;
  if (video) change.entry = entry(video);
  assert.equal(names(Playlist.apply(list(c.list), change, [...(c.removed || '')].map(x => 'video-' + x))), c.then);
});

test('the page has the same file', () => {
  assert.equal(read('../android/assets/playlist.js'), read(SITE + 'web/public/playlist.js'));
});

test('next: down the list, then from the top, passing over what cannot play', () => {
  const next = (now, was, id, bad = '') => nextUp(list(now), list(was), 'video-' + id, new Set([...bad].map(x => 'video-' + x)))?.key;
  assert.equal(next('ABC', 'ABC', 'A'), 'B');
  assert.equal(next('ABC', 'ABC', 'C'), 'A');
  assert.equal(next('A', 'A', 'A'), undefined);
  assert.equal(next('ABC', 'ABC', 'A', 'B'), 'C');
  assert.equal(next('ABC', 'ABC', 'A', 'ABC'), undefined);
  assert.equal(next('XAC', 'ABC', 'B'), 'C'); // taken out on another device while it played
  assert.equal(next('XA', 'ABC', 'B'), 'X');
});

test('a device that can store nothing still asks only as often as needed, and its changes arrive', async () => {
  let asked = 0; const server = [];
  const d = Playlist.device({ get: () => null, put: () => { throw new Error('full'); }, old: () => list('AB'), bring: true, changed: () => {},
    send: async cs => { if (++asked > 20) throw new Error('endless'); for (const c of cs) if (c.op === 'add') server.push(c.entry.id); return { status: 200, body: { born: 'x', rev: asked, entries: server.map(id => ({ key: id, id, title: id })) } }; } });
  await d.start(); await d.sync();
  assert.ok(asked <= 4, asked + ' requests'); assert.deepEqual(server, ['video-A', 'video-B']); assert.equal(d.list().length, 2);
});
