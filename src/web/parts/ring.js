/* A ship from above with its four shields round it, or the one that goes all round. It is full of its hull, as of a liquid: steel, then
   amber, then red, little by little, as the figure beside it turns at 50 and at 25. Its drawing stays whole: what has gone is of the same
   colour, dark, so that with little left the ship is red and not black. */
import { html, render, svg } from "../lib/dom.js";
import { worn } from "./drawings.js";
import { look, light } from "./shield.js";

const ARCS = [[-128, -52], [52, 128], [142, 218], [-38, 38]].map(turns => {  // front, rear, left, right
  const [from, to] = turns.map(turn => [50 + 46 * Math.cos(turn * Math.PI / 180), 50 + 46 * Math.sin(turn * Math.PI / 180)].map(one => one.toFixed(2)).join(" "));
  return `M${from}A46 46 0 0 1 ${to}`;
});
const SIDES = ["front", "rear", "left", "right"];
/* What stands for a ship that the game has no drawing of: a plain mark, which looks like none of its ships. */
const PLAIN = `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="2 -1 124 124" width="124" height="124" stroke="#fff" stroke-width="1.6" stroke-linejoin="round" fill="#fff" fill-opacity=".3"><path d="M64 10 76 38 80 70 112 94v10l-34-6-6 14H56l-6-14-34 6V94L48 70l4-32z"/><path d="M64 30l6 16v16H58V46z" fill-opacity=".45"/><path d="M52 78h24M64 78v26M40 88l-14 9M88 88l14 9" fill="none"/></svg>')}")`;
const STEEL = [203, 217, 226], AMBER = [245, 171, 30], RED = [255, 47, 54];
function colourOf(hull, bright = 1) {
  const [from, to, part] = hull >= 50 ? [AMBER, STEEL, Math.min(1, (hull - 50) / 25)] : [RED, AMBER, Math.max(0, (hull - 25) / 25)];
  return `rgb(${from.map((one, at) => Math.round((one + (to[at] - one) * part) * bright)).join(" ")})`;
}
/* How much of its square a drawing takes from top to bottom: a wide ship leaves room over it and under, and would look empty before it is. */
const heights = new Map([[PLAIN, 102 / 124]]);
function heightOf(mask, known) {
  if (!heights.has(mask)) {
    heights.set(mask, 1);
    const image = new Image();
    image.onload = () => { heights.set(mask, Math.min(1, image.naturalHeight / image.naturalWidth || 1)); known(); };
    image.src = mask.slice(5, -2);
  }
  return heights.get(mask);
}
const WAVE = "M0 3C12 0 13 0 25 3S38 6 50 3 63 0 75 3 88 6 100 3 113 0 125 3 138 6 150 3 163 0 175 3 188 6 200 3V110H0Z";

export function ring(id = "") {
  const el = document.createElement("div");
  if (id) el.id = id;
  let told = null, before = {};
  /* `faces`: four, or one for all, or none that is known; `drawn` is the ship's drawing, "" when it has none; `hit` is the side where it is being hit. */
  function tell(faces, drawn, hull, hit = null) {
    told = [faces, drawn, hull, hit];
    const mask = drawn || PLAIN, left = hull ?? 100, high = heightOf(mask, () => tell(...told));
    const down = left >= 100 ? -4 : (50 - 50 * high + high * (100 - left)) / 1.1 - 2.7;
    el.className = drawn ? "ring" : "ring plain";
    render(html`<svg viewBox="0 0 100 100">${ARCS.map((path, side) => {
      const face = faces.length === 1 ? faces[0] : faces[side];
      return svg`<path d=${path} class=${look(face) + (side === hit ? " hit" : "")} style=${`opacity:${side === hit ? 1 : light(face, .4, 166)}`}></path>`;
    })}</svg><div class="hulk" style=${`${worn(mask)};background:${colourOf(left, .4)}`}></div><div class="hulk full" style=${worn(mask)}><svg viewBox="0 0 200 110" preserveAspectRatio="none" style=${`color:${colourOf(left)};transform:translateY(${down}%)`}><path d=${WAVE}></path></svg></div>${SIDES.map((side, at) => html`<b class=${side}>${faces[at] == null ? "" : String(faces[at])}</b>`)}`, el);
    if (left < before.left && mask === before.mask) {  // it moves for a moment, and only then
      const liquid = el.querySelector(".full svg");
      liquid.classList.remove("stirred");
      void liquid.getBoundingClientRect();
      liquid.classList.add("stirred");
    }
    before = { left, mask };
  }
  return { el, tell };
}
