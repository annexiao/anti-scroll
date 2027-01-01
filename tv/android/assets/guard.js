// When to change from the 720p frame to the 480p one. The web engine of the projector this was built on decodes video on the CPU: 1080p stalls.
// YouTube picks the resolution from the size of the frame, but not always, so what it really does is watched.
export const SIZES = [[427, 240], [356, 200]]; // CSS px, scaled up to the full screen; YouTube allows no less than 200
export const FIRST = 1; // 1 = 480p from the start: after a jump that CPU needs about half as long as at 720p. 0 = 720p, for a faster TV
const GRACE = 10, TOO_HIGH = 5, STALLS = 3, WINDOW = 60; // seconds, seconds, times, seconds
const HIGH = new Set(['hd1080', 'hd1440', 'hd2160', 'highres']);

// `t` = the second at which playing (again) started: after a start or a seek, call begin again and keep `size` and `stalls`.
export const begin = t => ({ since: t, high: 0, stalls: [], stalled: false, size: 0 });

export function guard(state, { t, playing, buffering, quality }) {
  if (state.size >= SIZES.length - 1) return { state, action: null };
  const s = { ...state, stalled: buffering };
  if (t - s.since <= GRACE) return { state: s, action: null };
  s.high = HIGH.has(quality) ? s.high + (playing ? 1 : 0) : 0;
  s.stalls = s.stalls.filter(x => t - x < WINDOW);
  if (buffering && !state.stalled) s.stalls = [...s.stalls, t];
  if (s.high < TOO_HIGH && s.stalls.length < STALLS) return { state: s, action: null };
  return { state: { ...begin(t), size: s.size + 1 }, action: 'smaller' };
}

// Where to start a video that was left at `saved`. A Short starts from the beginning. The length of another video can be unknown
// (0) when it was added by its link; its place is forgotten at its end, so what is kept can be used.
export function resumeAt(saved, duration, short = false) {
  return saved >= 10 && !short && (!duration || saved < duration - 30) ? saved : 0;
}
