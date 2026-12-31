/* What the templates are written with: lit-html, which is in vendor/lit as it was published. A phrase goes whole in one ${}, for
   the Spanish (es.js) is put over whole texts; what comes from the game or from others is only ever text; and a list that may change while a finger is on
   it goes with `repeat` and a key, so that a button is always of the same thing. */
export { html, noChange, nothing, render, svg } from "../vendor/lit/lit-html.js";
export { classMap } from "../vendor/lit/directives/class-map.js";
export { repeat } from "../vendor/lit/directives/repeat.js";
export { styleMap } from "../vendor/lit/directives/style-map.js";

export const $ = id => document.getElementById(id);
