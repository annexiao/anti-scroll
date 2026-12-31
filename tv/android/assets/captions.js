// Which captions to ask YouTube for: Chinese or English. Watching in another language? Add it here.
export const spoken = (channel, title) => (/[\u4e00-\u9fff]/.test(channel + title) ? 'zh' : 'en');

/** The captions in the video's own language. YouTube does not list its automatic ones, but gives them when asked by language. */
export function track(list, language) {
  const codes = (list || []).map(t => t.languageCode).filter(c => c.split('-')[0] === language);
  const best = codes.find(c => c === language) ?? codes.find(c => c === 'zh-Hans' || c === 'zh-CN') ?? codes[0];
  return { languageCode: best ?? language };
}
