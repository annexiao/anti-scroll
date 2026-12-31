import test from 'node:test';
import assert from 'node:assert/strict';
import { aim, TAP } from '../android/assets/seek.js';

const hold = (from, dir, seconds, length = 7200) => {
  let s = aim(null, { from, dir, repeat: false, now: 0, length });
  for (let now = 400; now <= seconds * 1000; now += 50) s = aim(s, { from, dir, repeat: true, now, length });
  return s.to - from;
};

test('a tap is ten seconds, and taps add up', () => {
  let s = aim(null, { from: 100, dir: 1, repeat: false, now: 0, length: 600 });
  assert.equal(s.to, 100 + TAP);
  s = aim(s, { from: 100, dir: 1, repeat: false, now: 200, length: 600 });
  assert.equal(s.to, 120);
  assert.equal(aim(s, { from: 100, dir: -1, repeat: false, now: 400, length: 600 }).to, 110);
});

test('the longer it is held, the faster it goes, in both directions', () => {
  const first = hold(3000, 1, 2), second = hold(3000, 1, 4) - first, third = hold(3000, 1, 6) - first - second;
  assert.ok(first > 20 && second > first && third > second, `${first} ${second} ${third}`);
  assert.ok(Math.abs(hold(3000, -1, 4) + hold(3000, 1, 4)) < 0.001);
});

test('it also gets clearly faster in a video of nine minutes and in one of a minute', () => {
  for (const length of [529, 60]) {
    const second = n => hold(0, 1, n, length) - hold(0, 1, n - 1, length);
    assert.ok(second(3) > 1.4 * second(2) || length < 100, `${length}: ${second(2)} ${second(3)}`);
    assert.ok(second(3) > second(1.5), `${length}`);
  }
  assert.ok(hold(0, 1, 4, 529) - hold(0, 1, 3, 529) > 3 * (hold(0, 1, 2, 529) - hold(0, 1, 1, 529)));
});

test('the first second stays slow enough to stop where one wants', () => {
  for (const length of [60, 529, 7200]) assert.ok(hold(0, 1, 1, length) < 25, `${length}: ${hold(0, 1, 1, length)}`);
});

test('from end to end takes some seconds in a short video, and not half a minute in two hours', () => {
  assert.ok(hold(0, 1, 4, 529) < 529 - 5 && hold(0, 1, 8, 529) === 529 - 5);
  assert.ok(hold(0, 1, 8, 7200) < 7200 - 5 && hold(0, 1, 20, 7200) === 7200 - 5);
});

test('it stays inside the video, and an unknown length is no limit', () => {
  assert.equal(hold(30, -1, 5), -30);
  assert.equal(hold(500, 1, 9, 600), 600 - 5 - 500);
  assert.ok(hold(500, 1, 9, 0) > 600);
});
