// Which captions to ask YouTube for: Chinese or English. Watching in another language? Add it here.
export const spoken = (channel, title) => (/[\u4e00-\u9fff]/.test(channel + title) ? 'zh' : 'en');

// Offered for every video that has captions at all: YouTube translates them when the video has none in that language.
const ALWAYS = [{ code: 'zh', name: 'Chinese', to: { languageCode: 'zh-Hans', languageName: 'Chinese (Simplified)' } },
  { code: 'en', name: 'English', to: { languageCode: 'en', languageName: 'English' } }];
// Not YouTube's own names: those are in the TV's language.
const english = new Intl.DisplayNames(['en'], { type: 'language' });
const short = code => code.split('-')[0];
const source = (list, own) => [own, ...(list || [])].find(t => t && t.languageCode && t.is_translateable !== false);

/**
 * The captions to show in a language: the video's own, or a translation. `own` is the track YouTube chose by itself: its list
 * leaves out the automatic captions, but this names them. Without it: ask by language, YouTube gives them when they exist.
 */
export function track(list, language, own = null) {
  const codes = [...(list || []), ...(own && own.languageCode ? [own] : [])].map(t => t.languageCode).filter(c => short(c) === language);
  const best = codes.find(c => c === language) ?? codes.find(c => c === 'zh-Hans' || c === 'zh-CN') ?? codes[0];
  if (best) return { languageCode: best };
  const from = source(list, own), to = ALWAYS.find(l => l.code === language)?.to;
  return from && to ? { languageCode: from.languageCode, translationLanguage: to } : { languageCode: language };
}

/** The languages to choose from, {code, name}; none when the video has no captions. */
export function languages(list, own) {
  const all = [...(list || []), ...(own && own.languageCode ? [own] : [])], out = new Map();
  for (const l of ALWAYS) if (source(list, own) || all.some(t => short(t.languageCode) === l.code)) out.set(l.code, l.name);
  for (const t of all) if (!out.has(short(t.languageCode))) out.set(short(t.languageCode), english.of(short(t.languageCode)));
  return [...out].map(([code, name]) => ({ code, name }));
}
