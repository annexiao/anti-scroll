// Where the focus goes. at = {zone: 'creators' | 'videos', creator, video}; creator -1 is the sleeping cat above the creators.
export const COLUMNS = 3;

export function move(at, key, counts) {
  const { zone, creator, video } = at;
  if (zone === 'creators') {
    if (key === 'right') return counts[creator] ? { zone: 'videos', creator, video: 0 } : at;
    const to = creator + (key === 'down' ? 1 : key === 'up' ? -1 : 0);
    return to === creator || to < -1 || to >= counts.length ? at : { zone, creator: to, video: 0 };
  }
  const n = counts[creator], col = video % COLUMNS, row = Math.floor(video / COLUMNS), last = Math.floor((n - 1) / COLUMNS);
  if (key === 'left') return col ? { ...at, video: video - 1 } : { ...at, zone: 'creators' };
  if (key === 'right') return col < COLUMNS - 1 && video + 1 < n ? { ...at, video: video + 1 } : at;
  if (key === 'up') return row ? { ...at, video: video - COLUMNS } : at;
  if (key === 'down') return row < last ? { ...at, video: Math.min(n - 1, video + COLUMNS) } : at;
  return at;
}

export const back = at => (at.zone === 'videos' ? { ...at, zone: 'creators' } : null);

/** The same creator and video in a list that has changed. */
export function restore(at, before, after) {
  if (at.creator < 0) return at;
  const top = after[0]?.list ? 1 : 0; // the playlist is the first row; the first creator is where one starts
  const c = before[at.creator], creator = c ? after.findIndex(x => x.name === c.name) : -1;
  if (creator < 0) return { zone: 'creators', creator: top, video: 0 };
  const videos = after[creator].videos, i = videos.findIndex(v => v.id === c.videos[at.video]?.id);
  return { zone: videos.length ? at.zone : 'creators', creator, video: Math.max(0, i >= 0 ? i : Math.min(at.video, videos.length - 1)) };
}
