// The list: what the website's build.py writes, and the rules of its page (web/public/index.html).
const PER_CREATOR = 20, DAY = 864e5;

export function parse(text) {
  // The file has one variable on each line, and other ones after the creators.
  const line = /\bCREATORS\s*=\s*([^\n]*)/.exec(text);
  if (!line) throw new Error('not a list');
  const list = JSON.parse(line[1].replace(/;\s*$/, ''));
  if (!Array.isArray(list) || !list.every(c => typeof c.name === 'string' && Array.isArray(c.videos))) throw new Error('not a list of creators');
  for (const v of list.flatMap(c => c.videos)) {
    if (typeof v?.title !== 'string' || !(v.ig || (typeof v.id === 'string' && /^[\w-]+$/.test(v.id)))) throw new Error('a video without an id or a title');
  }
  return list;
}

/** What the TV shows: YouTube only, the newest 20 unless the creator is marked whole. The file's order is kept. */
export const visible = list => list
  .map(c => { const v = c.videos.filter(v => v.id && !v.ig); return { ...c, videos: c.whole ? v : v.slice(0, PER_CREATOR) }; })
  .filter(c => c.videos.length);

const ids = videos => videos.slice(0, PER_CREATOR).map(v => v.id);
export const knownNow = c => ids(c.videos);
/** For a creator this TV has no record of: everything but the last day's videos. */
export const firstKnown = (c, now) => ids(c.videos.filter(v => !(v.at * 1000 > now - DAY)));

/** Unknown videos above the last known one. An unknown one below it is an old video that moved up. */
export function news(c, known) {
  const last = Math.max(-1, ...known.map(id => c.videos.findIndex(v => v.id === id)));
  return (last < 0 ? c.videos : c.videos.slice(0, last)).filter(v => !known.includes(v.id)).length;
}
export const badge = n => (n ? (n < PER_CREATOR ? String(n) : PER_CREATOR + '+') : '');

export const monthDay = d => d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
/** A date when it is known exactly, an age when YouTube only gave a rounded one. */
export function when(v, now) {
  if (!v.at) return '';
  const d = new Date(v.at * 1000);
  if (v.about) {
    const days = Math.max(1, Math.round((now - d) / DAY));
    const [n, unit] = days < 7 ? [days, 'day'] : days < 30 ? [Math.round(days / 7), 'week'] : days < 360 ? [Math.round(days / 30.4), 'month'] : [Math.round(days / 365), 'year'];
    return `about ${n} ${unit}${n > 1 ? 's' : ''} ago`;
  }
  const ago = k => new Date(now.getFullYear(), now.getMonth(), now.getDate() - k).toDateString() === d.toDateString();
  return ago(0) ? 'today' : ago(1) ? 'yesterday' : monthDay(d) + (d.getFullYear() === now.getFullYear() ? '' : ', ' + d.getFullYear());
}

export function length(s) {
  if (!s) return '';
  const two = n => String(n).padStart(2, '0'), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? h + ':' + two(m) : m) + ':' + two(Math.floor(s % 60));
}
