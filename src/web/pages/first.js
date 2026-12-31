/* The first page: the ship that one flies or, on foot, oneself. It takes in a glance. */
import { NONE, under } from "../facts/figures.js";
import * as pilot from "../facts/pilot.js";
import * as ship from "../facts/ship.js";
import { WARNINGS } from "../facts/words.js";
import { $, html, nothing, render } from "../lib/dom.js";
import { fullBody } from "../parts/body.js";
import { shipMask, worn } from "../parts/drawings.js";
import { is, shape } from "../parts/frame.js";
import { icon } from "../parts/icon.js";
import { FOOT_KEYS, gameKey } from "../parts/key.js";
import { ring } from "../parts/ring.js";

const around = ring("around");
const HELMET = html`<svg id="worn-helmet" viewBox="0 0 128 128"><path class="shell" d="M64-1.500C55-1.500 52 4.500 52 10.500c0 5 2 8.500 5 10.500h14c3-2 5-5.500 5-10.500C76 4.500 73-1.500 64-1.500z"/><path class="glass" d="M55 8h18c.8 4-.8 7-3 8.500H58C55.800 15 54.200 12 55 8z"/></svg>`;

const large = (one, id, look = "") => html`<div class=${`big num ${look} ${one.look}`} id=${id}>${one.value}${one.unit ? html`<small>${one.unit}</small>` : nothing}</div>`;
const plate = (one, drawing = "") => html`<div class=${`plate ${one.look}${["SCM", "NAV"].includes(one.title) ? " strong" : ""}`}><i></i><div><b>${one.title}${drawing ? icon(drawing, 19) : nothing}</b><span>${one.text}</span></div></div>`;
const figure = (one, title = one.title, look = "") => html`<div class=${look}>${title}<b class=${one.look}>${one.text}</b></div>`;

/* What changes with who one is: a ship, or a pilot on foot. */
function ofShip(one) {
  const second = ship.heading(one), bar = shape() === "bar", decoys = ship.decoys(one, { plain: true });
  return { first: ship.hull(one), second, long: !one.jump && ship.isFar(one), who: one.name || "Ship",
    plates: [plate(ship.scm(one)), plate(ship.nav(one)), plate(ship.lights(one), "lights"), plate(ship.gear(one), "gear")],
    figures: [figure(ship.hydrogen(one, { plain: true }), bar ? "H2" : undefined), figure(ship.quantum(one, { plain: true }), bar ? "QT" : undefined), figure(decoys, bar ? "Decoy" : undefined, "decoys-figure"), figure(ship.noise(one))],
    decoys: decoys.text };
}
function ofPilot(one) {
  const air = pilot.air(one), breathing = one.oxygen != null && one.oxygen < 95, bare = one.helmet && !one.helmet.on;
  return { first: pilot.health(one), ceiling: pilot.ceiling(one), second: { ...pilot.oxygen(one), under: "" }, who: pilot.stance(one),
    plates: [plate({ ...air, text: one.breathable === false && bare ? "No helmet" : air.text, look: one.breathable !== false ? "" : breathing || bare ? "alert" : "on" }),
      plate({ ...pilot.zone(one), look: one.armistice ? "on" : "" }), plate({ ...pilot.crimes(one), look: one.crimes ? "alert" : "" })],
    figures: [pilot.food(one), pilot.drink(one), pilot.heart(one), pilot.outside(one)].map(one => figure(one)), decoys: "" };
}

export function draw(next) {
  if (!next.where) return;  // what there was stays, under the wait
  const one = next.ship ? ofShip(next.ship) : ofPilot(next.foot), foot = next.foot || {}, warning = next.warning.full ? WARNINGS[next.warning.name] : ["", ""];
  if (next.ship && !is("desk")) around.tell(ship.faces(next), shipMask(), next.ship.hull);
  render(html`<div class="floor"></div><div class="wedge"></div><div class="stripe"></div>
    <div id="flown" style=${shipMask() ? worn(shipMask()) : ""}></div>${around.el}
    <div id="body">${fullBody(foot.health, "alive")}${HELMET}</div>
    <div class="at word"><div class="big" id="warning">${warning[0]}</div><p id="warning-says">${warning[1]}</p></div>
    <div class="at" id="first"><div class="label" id="first-name">${one.first.title}</div>${large(one.first, "first-figure", one.first.value === "100" ? "three" : "")}<div id="ceiling">${one.ceiling}</div></div>
    <div id="quick">${FOOT_KEYS.slice(0, 4).map(key => gameKey(key, next, 32, key.of && foot.helmet ? pilot.helmet(foot.helmet) : ""))}</div>
    <div class="at" id="decoys"><div class="label">Decoys</div><div class="big num" id="decoys-left">${one.decoys}</div></div>
    <div class="who"><b id="who">${one.who}</b><span id="place">${next.place || ""}</span><span id="shard">${next.group && next.group.shard || ""}</span></div>
    <div class="at" id="second"><div class="label" id="second-name">${one.second.title}</div>${large(one.second, "second-figure", one.long ? "u long" : "u")}<div id="climb">${one.second.under}</div></div>
    <div id="plates">${one.plates}</div>
    <div id="figures">${one.figures}</div>`, $("main"));
}
