// Asks the app itself. The pass is new at each start; YouTube's frame cannot read our page, so it cannot use these addresses.
const pass = document.querySelector('meta[name=app]').content;
export const ask = path => fetch(path, { headers: { 'X-App': pass } });
