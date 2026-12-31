// What this TV remembers. Forgetting something is a nuisance; an error here must never stop a key or the sleep timer.
export function get(key, empty) {
  try { return JSON.parse(localStorage.getItem(key)) ?? empty; } catch { return empty; }
}
export function put(key, v) {
  try { localStorage.setItem(key, JSON.stringify(v)); } catch (e) { console.log('ANTISCROLL not stored ' + key + ': ' + e.message); }
}
export function drop(key) {
  try { localStorage.removeItem(key); } catch { /* the same */ }
}
