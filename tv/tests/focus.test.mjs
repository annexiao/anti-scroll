import test from 'node:test';
import assert from 'node:assert/strict';
import { move, back, restore } from '../android/assets/focus.js';

const N = [8, 0, 3], c = (creator, video = 0) => ({ zone: 'creators', creator, video }), v = (creator, video) => ({ zone: 'videos', creator, video });
const go = (from, key, to) => assert.deepEqual(move(from, key, N), to);

test('creators: up and down, the cat is row -1, edges stay', () => {
  go(c(0, 5), 'down', c(1)); go(c(1), 'up', c(0)); go(c(0), 'up', c(-1)); go(c(-1), 'up', c(-1)); go(c(2), 'down', c(2)); go(c(-1), 'down', c(0));
});
test('creators: right enters videos when there are any', () => { go(c(0), 'right', v(0, 0)); go(c(1), 'right', c(1)); go(c(-1), 'right', c(-1)); go(c(0), 'left', c(0)); });
test('videos: columns', () => { go(v(0, 0), 'right', v(0, 1)); go(v(0, 2), 'right', v(0, 2)); go(v(0, 7), 'right', v(0, 7)); go(v(0, 4), 'left', v(0, 3)); go(v(0, 3), 'left', c(0, 3)); });
test('videos: rows, with a short last row', () => { go(v(0, 1), 'down', v(0, 4)); go(v(0, 5), 'down', v(0, 7)); go(v(0, 7), 'down', v(0, 7)); go(v(0, 1), 'up', v(0, 1)); go(v(0, 7), 'up', v(0, 4)); go(v(2, 1), 'down', v(2, 1)); });
test('back', () => { assert.deepEqual(back(v(0, 4)), c(0, 4)); assert.equal(back(c(2)), null); });

const L = (...cs) => cs.map(([name, ...ids]) => ({ name, videos: ids.map(id => ({ id })) }));
test('restore finds the same creator and video after the list changed', () => {
  const old = L(['a', 'a1', 'a2'], ['b', 'b1', 'b2']);
  assert.deepEqual(restore(v(1, 1), old, L(['b', 'new', 'b1', 'b2'], ['a', 'a1'])), v(0, 2));
  assert.deepEqual(restore(v(1, 1), old, L(['a', 'a1'], ['b', 'b9'])), v(1, 0)); // the video is gone
  assert.deepEqual(restore(v(1, 1), old, L(['a', 'a1'])), c(0)); // the creator is gone
  assert.deepEqual(restore(c(-1), old, L(['a', 'a1'])), c(-1));
  assert.deepEqual(restore(c(0), [], old), c(0));
  assert.deepEqual(restore(v(0, 0), L(['p', 'p1']), L(['p'])), c(0)); // the playlist got empty
  assert.deepEqual(restore(c(1), [], [{ name: 'p', list: true, videos: [] }, ...old]), c(1));
});
