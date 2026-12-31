/* The buttons of the game: the ship's, or those of who is on foot. */
import { health, stance } from "../facts/pilot.js";
import { hull } from "../facts/ship.js";
import { $, html, render, repeat } from "../lib/dom.js";
import { FOOT_KEYS, SHIP_KEYS, gameKey } from "../parts/key.js";

export function draw(next) {
  if (!next.where) return;
  const { ship, foot } = next, keys = ship ? SHIP_KEYS : FOOT_KEYS;
  render(html`<div class="wedge"></div>
    <div class="head"><span id="actions-figure">${ship ? `Hull ${hull(ship).text}` : `Health ${health(foot).text}`}</span><span class="ship-name" id="actions-who">${ship ? ship.name || "Ship" : stance(foot)}</span></div>
    <div id="keys" class=${ship ? "" : "gestures"}>${repeat(keys, key => key, key => gameKey(key, next, ship ? 31 : 34))}</div>`, $("actions"));
}
