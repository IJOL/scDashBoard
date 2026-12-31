/* What the browser remembers. A private window may keep nothing, and nothing breaks. `session`: only until it is closed. */
const box = session => session ? sessionStorage : localStorage;
export function kept(name, otherwise = null, { session = false } = {}) {
  try { return box(session).getItem(name) ?? otherwise; } catch { return otherwise; }
}
/* Whether it was kept. */
export function keep(name, value, { session = false } = {}) {
  try { box(session).setItem(name, value); return true; } catch { return false; }
}
