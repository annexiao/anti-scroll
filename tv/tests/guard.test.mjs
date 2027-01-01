import test from 'node:test';
import assert from 'node:assert/strict';
import { guard, begin, SIZES, resumeAt } from '../android/assets/guard.js';

// Runs one tick a second and returns the seconds at which the guard asked for a smaller frame.
function run(n, at, state = begin(0)) {
  const asked = [];
  for (let t = 1; t <= n; t++) {
    const r = guard(state, { t, playing: true, buffering: false, quality: 'hd720', ...at(t) });
    state = r.state;
    if (r.action === 'smaller') asked.push(t);
  }
  return asked;
}

test('sizes: 720p frame first, and never under 200 px', () => {
  assert.ok(SIZES.every(([w, h]) => w >= 200 && h >= 200 && Math.abs(w / h - 16 / 9) < 0.01));
});
test('smooth 720p is left alone', () => assert.deepEqual(run(120, () => ({})), []));
test('1080p during the first 10 seconds does not count', () => assert.deepEqual(run(60, t => ({ quality: t <= 10 ? 'hd1080' : 'hd720' })), []));
test('1080p for 5 seconds after that asks once', () => assert.deepEqual(run(60, () => ({ quality: 'hd1080' })), [15]));
test('higher than 1080p counts too', () => assert.deepEqual(run(60, () => ({ quality: 'hd1440' })), [15]));
test('1080p while paused does not count', () => assert.deepEqual(run(60, () => ({ quality: 'hd1080', playing: false })), []));
test('the third stall within 60 seconds asks', () => {
  assert.deepEqual(run(60, t => ({ buffering: [15, 16, 25, 26, 35, 36].includes(t), playing: ![15, 16, 25, 26, 35, 36].includes(t) })), [35]);
});
test('two stalls, then a third after more than 60 seconds, do not', () => {
  assert.deepEqual(run(120, t => ({ buffering: [15, 25, 90].includes(t) })), []);
});
test('a stall within 10 seconds after a seek does not count', () => {
  const s = { ...begin(20), stalls: [15, 18] };
  assert.equal(guard(s, { t: 25, playing: false, buffering: true, quality: 'hd720' }).action, null);
});
test('at the smallest size it does nothing', () => assert.deepEqual(run(60, () => ({ quality: 'hd1080' }), { ...begin(0), size: 1 }), []));

test('resume', () => {
  assert.equal(resumeAt(9, 600), 0);
  assert.equal(resumeAt(10, 600), 10);
  assert.equal(resumeAt(569, 600), 569);
  assert.equal(resumeAt(570, 600), 0);
  assert.equal(resumeAt(40, 0, true), 0); // a Short
  assert.equal(resumeAt(40, 60, true), 0);
  assert.equal(resumeAt(40, 0), 40); // added by its link: length unknown
  assert.equal(resumeAt(undefined, 600), 0);
});
