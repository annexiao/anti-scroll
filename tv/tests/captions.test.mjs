import test from 'node:test';
import assert from 'node:assert/strict';
import { spoken, track, languages } from '../android/assets/captions.js';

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
  assert.deepEqual(track([{ languageCode: 'fr' }], 'en'), { languageCode: 'fr', translationLanguage: { languageCode: 'en', languageName: 'English' } });
});

const own = { languageCode: 'en', languageName: 'English (auto-generated)', is_translateable: true };
test('track: translated from what YouTube chose by itself, when the language is missing', () => {
  assert.deepEqual(track([], 'en', own), { languageCode: 'en' });
  assert.deepEqual(track([], 'zh', own), { languageCode: 'en', translationLanguage: { languageCode: 'zh-Hans', languageName: 'Chinese (Simplified)' } });
  assert.deepEqual(track([{ languageCode: 'zh-Hant' }], 'zh', own), { languageCode: 'zh-Hant' });
  assert.deepEqual(track([], 'zh', { ...own, languageCode: 'zh-TW' }), { languageCode: 'zh-TW' });
});

test('languages: Chinese and English always, then what the video brings, each once', () => {
  assert.deepEqual(languages([], own).map(l => l.name), ['Chinese', 'English']);
  assert.deepEqual(languages([{ languageCode: 'es-419', languageName: 'Spanish (Latin America)' }, { languageCode: 'es-ES', languageName: 'Spanish (Spain)' }], own).map(l => l.code), ['zh', 'en', 'es']);
  assert.deepEqual(languages([], null), []);
  assert.deepEqual(languages(null, { ...own, is_translateable: false }).map(l => l.code), ['en']);
});
