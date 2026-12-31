import test from 'node:test';
import assert from 'node:assert/strict';
import { FIRST, step, due, clock } from '../android/assets/sleep.js';
test('minutes move by 5 between 5 and 90', () => {
  assert.equal(FIRST, 30);
  assert.deepEqual([step(30, 'right'), step(30, 'left'), step(90, 'right'), step(5, 'left'), step(30, 'up')], [35, 25, 90, 5, 30]);
});
test('due', () => assert.deepEqual([due(0, 9), due(10, 9), due(10, 10), due(10, 11)], [false, false, true, true]));
test('clock', () => assert.deepEqual([clock(new Date(2026, 0, 1, 23, 5)), clock(new Date(2026, 0, 1, 0, 30))], ['11:05 PM', '12:30 AM']));
