/* The buttons' icons, by gutiforall: the insides of a drawing of 24 x 24. The game's own takes the place of one when it has come. */
import { html, svg } from "../lib/dom.js";
import { iconMask, worn } from "./drawings.js";

export const ICONS = {
  power: svg`<path d="M13.5 2 5 13.5h6L9.5 22 19 9.8h-6.4z" fill="currentColor" stroke="none"/>`,
  engines: svg`<path d="M7.5 3h9l2 8.5h-13zM8 15l-1 3M12 15v6M16 15l1 3"/>`,
  shields: svg`<path d="M12 2.5 20 5.5v6c0 5-3.4 8.2-8 10-4.6-1.8-8-5-8-10v-6z"/>`,
  weapons: svg`<circle cx="12" cy="12" r="6.5"/><path d="M12 2v6M12 16v6M2 12h6M16 12h6"/>`,
  gear: svg`<path d="M5 3h14M12 3v9M8 3l4 6 4-6"/><circle cx="12" cy="17" r="4.5"/>`,
  vtol: svg`<path d="M3 6h18M7 10v9M4.5 16.5 7 19l2.5-2.5M17 10v9M14.5 16.5 17 19l2.5-2.5"/>`,
  lights: svg`<path d="M9 5.5C5 5.5 3 8.5 3 12s2 6.5 6 6.5c1.5-4 1.5-9 0-13zM14 7l7-1.5M14.5 12H22M14 17l7 1.5"/>`,
  quantum: svg`<path d="M3 5l6 7-6 7M9.5 5l6 7-6 7M16 5l6 7-6 7"/>`,
  atc: svg`<path d="M7 9h10l-1.5-5h-7zM9.5 9v12M14.5 9v12M6 21h12M9.5 15h5"/>`,
  docking: svg`<path d="M2 7h5l3 5-3 5H2M22 7h-5l-3 5 3 5h5"/>`,
  decoupled: svg`<path d="M12 21v-7M12 14 5 7M12 14l7-7M5 12V7h5M14 7h5v5"/>`,
  gsafe: svg`<circle cx="12" cy="12" r="9.5"/><path d="M15.5 9.2A4.4 4.4 0 1 0 16.3 13H12.5"/>`,
  limiter: svg`<path d="M3.5 18a9.5 9.5 0 1 1 17 0M12 14l4-5"/><circle cx="12" cy="14.5" r="1.5"/>`,
  doors: svg`<path d="M4 3h16v18H4zM12 3v18M9 11v3M15 11v3"/>`,
  locks: svg`<path d="M5 11h14v10H5zM8 11V7.5a4 4 0 0 1 8 0V11M12 15v2.5"/>`,
  ping: svg`<circle cx="12" cy="12" r="1.8" fill="currentColor"/><path d="M7.5 16.5a6.4 6.4 0 0 1 0-9M16.5 7.5a6.4 6.4 0 0 1 0 9M4.6 19.4a10.5 10.5 0 0 1 0-14.8M19.4 4.6a10.5 10.5 0 0 1 0 14.8"/>`,
  helmet: svg`<path d="M4 13a8 8 0 0 1 16 0v6h-4l-2 2h-4l-2-2H4zM7 12h10v4H7z"/>`,
  flashlight: svg`<path d="M3 9h9l4-3v12l-4-3H3zM19 9l2-1M19.5 12H22M19 15l2 1"/>`,
  visor: svg`<path d="M3 8h18v6l-3 3h-4l-2-2-2 2H6l-3-3zM7 12l3-3"/>`,
  inventory: svg`<path d="M5 9a7 7 0 0 1 14 0v12H5zM9 5V3h6v2M8 14h8v4H8z"/>`,
};
export const icon = (name, size) => {
  const mask = iconMask(name);
  return html`<i class=${mask ? "icon worn" : "icon"} style=${`width:${size}px;height:${size}px;${mask ? worn(mask) : ""}`}><svg width=${size} height=${size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="square">${ICONS[name]}</svg></i>`;
};
