/* The four sides of a shield: how each one looks, and how bright it is. */
import { mean } from "../facts/group.js";
import { NONE } from "../facts/figures.js";
import { html, svg } from "../lib/dom.js";

export const look = face => face == null ? "off" : face < 5 ? "gone" : face < 50 ? "low" : "";
export const light = face => face == null || face < 5 ? 1 : .4 + face / 166;
const sides = (paths, faces) => paths.map((path, side) => {
  const face = faces.length === 1 ? faces[0] : faces[side];
  return svg`<path d=${path} class=${look(face)} style=${`opacity:${light(face)}`}></path>`;
});
/* On a pilot's card, with how much is left of all of it. */
export const shield = faces => html`<div class="shield"><svg viewBox="0 0 50 50">${sides(["M14 5h22", "M14 45h22", "M5 14v22", "M45 14v22"].slice(0, faces.length === 1 ? 4 : faces.length), faces)}</svg><span>${mean(faces) ?? NONE}</span></div>`;
/* In a line of the monitor's list. */
export const smallShield = faces => html`<svg class="row-shield" viewBox="0 0 36 36">${sides(["M9 4h18", "M9 32h18", "M4 9v18", "M32 9v18"], faces)}</svg>`;
