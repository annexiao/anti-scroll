// Where left and right are heading: a tap moves ten seconds; holding moves faster the longer it lasts.
export const TAP = 10;
const END = 5; // seconds left before the end, so that a long press does not finish the video
// Seconds of video per second: START, twice as fast after every second held, up to a quarter of the video (a short one
// must not fly past) and never above MOST.
const START = 8, MOST = 600, LEAST = 15;
const speed = (held, length) => Math.min(START * 2 ** (held / 1000), length ? Math.max(LEAST, length / 4) : MOST, MOST);

/** s: the last answer, or null for a new move starting at `from`. length 0: not known. */
export function aim(s, { from, dir, repeat, now, length }) {
  const was = s ?? { to: from, since: now, last: now };
  const by = repeat ? speed(now - was.since, length) * (now - was.last) / 1000 : TAP;
  const to = Math.max(0, was.to + dir * by);
  return { to: length ? Math.min(to, Math.max(from, length - END)) : to, since: repeat ? was.since : now, last: now };
}
