/** What plays after `id`. `was`: the list when `id` was last in it, since another device may have taken it out meanwhile. */
export function nextUp(entries, was, id, broken) {
  const at = was.findIndex(x => x.id === id);
  const after = was.slice(at + 1).map(x => entries.find(y => y.id === x.id)).filter(Boolean);
  return [...after, ...entries].find(x => x.id !== id && !broken.has(x.id));
}
