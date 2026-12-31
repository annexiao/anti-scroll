import test from 'node:test';
import assert from 'node:assert/strict';
import { spoken, track } from '../android/assets/captions.js';

test('spoken language: Chinese characters in the channel or the title', () => {
  assert.equal(spoken('示例频道', 'How bridges are built'), 'zh');
  assert.equal(spoken('Example Channel', '桥是怎么建的'), 'zh');
  assert.equal(spoken('Y Combinator', 'How to start'), 'en');
});

test('track: the same language, the simplest code first', () => {
  const list = ['ar', 'en', 'zh-Hant', 'zh-Hans'].map(languageCode => ({ languageCode, displayName: 'x' }));
  assert.deepEqual(track(list, 'zh'), { languageCode: 'zh-Hans' });
  assert.deepEqual(track(list, 'en'), { languageCode: 'en' });
  assert.deepEqual(track([{ languageCode: 'en-US' }], 'en'), { languageCode: 'en-US' });
});

test('track: automatic captions are not listed, so ask for them by language', () => {
  assert.deepEqual(track([], 'en'), { languageCode: 'en' });
  assert.deepEqual(track(null, 'zh'), { languageCode: 'zh' });
  assert.deepEqual(track([{ languageCode: 'fr' }], 'en'), { languageCode: 'en' });
});
