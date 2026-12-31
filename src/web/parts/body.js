/* A pilot's body, full up to their health, in the pieces of the game's own drawing. */
import { under } from "../facts/figures.js";
import { html, nothing } from "../lib/dom.js";
import { bodyMasks, worn } from "./drawings.js";

const pieces = () => bodyMasks().map(mask => html`<i class="worn" style=${worn(mask)}></i>`);
export const fullBody = (health, id = nothing) => html`<div class="pieces">${pieces()}</div><div id=${id} class=${`pieces alive ${under(health, 50, 25)}`} style=${`clip-path:inset(${100 - (health ?? 0)}% 0 0 0)`}>${pieces()}</div>`;
export const standing = health => html`<div class="standing">${fullBody(health)}</div>`;
