import test from 'node:test';
import assert from 'node:assert/strict';
import { parse, visible, firstKnown, news, badge, when, length } from '../android/assets/model.js';

const NOW = new Date(2026, 11, 30, 12), at = (days, h = 0) => Math.floor(NOW / 1000) - days * 86400 - h * 3600;
const many = (p, n) => Array.from({ length: n }, (_, i) => ({ id: p + i, title: p + ' ' + i, seconds: 60, at: at(i + 2) }));
const LIST = [
  { name: 'One', videos: many('a', 25) },
  { name: 'Two', whole: true, videos: many('b', 25) },
  { name: 'Pictures', videos: [{ ig: 'https://www.instagram.com/reel/x/', id: 'x', title: 'x' }] },
  { name: 'Short', videos: [{ id: 's0', title: 's', short: true, seconds: 0 }] },
];
const FILE = 'const CREATORS = ' + JSON.stringify(LIST) + ';\n';

test('parse reads the list', () => assert.deepEqual(parse(FILE), LIST));
test('parse takes a title with a line separator', () => assert.equal(parse('window.CREATORS = [{"name":"a","videos":[{"id":"x","title":"a\u2028b"}]}];\nwindow.PINNED = [];\n')[0].videos[0].title, 'a\u2028b'));
test('parse leaves the pinned videos after it alone', () => assert.deepEqual(parse(FILE.trimEnd() + '\nwindow.PINNED = [{"id":"x","title":"CREATORS = 1;"}];\n'), LIST));
test('parse refuses a page, a cut file, and a list of the wrong shape', () => {
  assert.throws(() => parse('<html>'));
  assert.throws(() => parse(FILE.slice(0, 900)));
  assert.throws(() => parse('const CREATORS = [{"name":"a"}];'));
  assert.throws(() => parse('const CREATORS = [{"name":"a","videos":[{"id":true,"title":"t"}]}];'));
  assert.throws(() => parse('const CREATORS = [{"name":"a","videos":[{"id":"ok"}]}];'));
  assert.throws(() => parse('const CREATORS = [{"name":"a","videos":[null]}];'));
  assert.deepEqual(parse('const CREATORS = [];'), []);
});
test('visible: no Instagram, 20 unless whole, order kept', () => {
  assert.deepEqual(visible(LIST).map(c => [c.name, c.videos.length]), [['One', 20], ['Two', 25], ['Short', 1]]);
});
test('first use: only the last day counts as new', () => {
  const c = { name: 'c', videos: [{ id: 'n1', at: at(0, 3) }, { id: 'n2', at: at(0, 20) }, ...many('o', 5)] };
  assert.equal(news(c, firstKnown(c, NOW)), 2);
  assert.equal(news(LIST[3], firstKnown(LIST[3], NOW)), 0); // no dates at all
});
test('news counts unknown videos above the last known one', () => {
  const c = { videos: ['n', 'k1', 'moved', 'k2', 'old'].map(id => ({ id })) };
  assert.equal(news(c, ['k1', 'k2']), 2);
  assert.equal(news(c, ['k1']), 1);
  assert.equal(news(c, ['gone']), 5);
  assert.equal(news(c, ['n', 'k1', 'moved', 'k2', 'old']), 0);
});
test('badge', () => assert.deepEqual([0, 3, 19, 20, 300].map(badge), ['', '3', '19', '20+', '20+']));
test('when', () => {
  const w = (y, m, d, about) => when({ at: new Date(y, m - 1, d, 9) / 1000, about }, NOW);
  assert.equal(w(2026, 12, 30), 'today');
  assert.equal(w(2026, 12, 29), 'yesterday');
  assert.equal(w(2026, 12, 17), 'Dec 17');
  assert.equal(w(2024, 5, 3), 'May 3, 2024');
  assert.equal(w(2024, 12, 30, true), 'about 2 years ago');
  assert.equal(w(2026, 12, 27, true), 'about 3 days ago');
  assert.equal(when({}, NOW), '');
});
test('length', () => assert.deepEqual([1875, 3723, 59, 0, undefined].map(length), ['31:15', '1:02:03', '0:59', '', '']));
