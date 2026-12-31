// Sleep timer: the same range and steps as on the website.
const LOW = 5, HIGH = 90, STEP = 5;
export const FIRST = 30;
export const step = (minutes, key) => Math.min(HIGH, Math.max(LOW, minutes + (key === 'right' ? STEP : key === 'left' ? -STEP : 0)));
export const share = minutes => (minutes - LOW) / (HIGH - LOW);
export const due = (stopAt, now) => stopAt > 0 && now >= stopAt;
export const clock = d => `${d.getHours() % 12 || 12}:${String(d.getMinutes()).padStart(2, '0')} ${d.getHours() < 12 ? 'AM' : 'PM'}`;
