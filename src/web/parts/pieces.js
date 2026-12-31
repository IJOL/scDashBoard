/* The pieces of MY PANEL: each says one thing, or many in little space (helpers.web.instruments gives the figures of those). Each has its
   name, where it is for ("ship", "foot" or "" for both), its columns and rows to begin with, and `draw(state, nth)`: which of them it is, when it is there more than once. What a piece says is worked out in
   facts/, and what other pages have too is drawn by the same part. */
import { NONE, clock, distance, fact, over, thousands, under } from "../facts/figures.js";
import { amount } from "../facts/contract.js";
import * as pilot from "../facts/pilot.js";
import * as ship from "../facts/ship.js";
import { AIDS, DRIVE, LIGHTS, SYSTEMS, WARNINGS, nobody } from "../facts/words.js";
import { html, nothing } from "../lib/dom.js";
import { standing } from "./body.js";
import { TRACK, goal, objectives, others, timeLeft, title } from "./contract.js";
import { dials, lit, rows } from "./dials.js";
import { shipMask } from "./drawings.js";
import { FOOT_KEYS, SHIP_KEYS, gameKey } from "./key.js";
import { map } from "./map.js";
import { pilots } from "./pilots.js";
import { ring } from "./ring.js";
import { wayTo } from "./way.js";

const label = (text, look = "") => html`<div class=${`bit-label ${look}`}>${text}</div>`;
/* Under a large figure, where a big screen has room: a few words and a bar, from 0 to 100, or null for none. */
const beneath = (words, part) => html`<div class="bit-under"><span>${words}</span><u class=${part == null ? "none" : ""}><i style=${`width:${part || 0}%`}></i></u></div>`;
/* The letters are as large as their number lets them be. */
const large = (one, wide) => html`<div class=${`bit-figure ${one.look}`} style=${`--n:${wide}`}>${one.value}${one.unit ? html`<small>${one.unit}</small>` : nothing}</div>`;
/* One figure. `alarms`: the word of a warning takes the place of its title. */
const number = (one, next, { alarms = false, more = nothing } = {}) => {
  const alarmed = alarms && next.warning.full && WARNINGS[next.warning.name];
  return html`${label(alarmed ? alarmed[0] : one.title, alarmed ? "alarmed" : "")}${large(one, Math.max(2, one.value.length + .45 * one.unit.length))}${more}`;
};
const words = one => html`${label(one.title)}<div class=${`bit-words ${one.look}`}>${one.text}</div>`;
const none = title => fact(title, null);
const ofShip = (name, say, more) => next => number(next.ship ? say(next.ship) : none(name), next, more && more(next.ship));
const ofFoot = (name, say, more) => next => number(next.foot ? say(next.foot) : none(name), next, more && more(next.foot));
const wordsOf = (name, say) => next => words(next.foot ? say(next.foot) : none(name));
const list = more => next => html`<div class=${more.detail ? "bit-list detail" : "bit-list"}>${next.group ? pilots(next.group, (next.ship ? next.ship.hull : next.foot && next.foot.health) ?? null, more) : nothing}</div>`;
/* One thing said large, with a line over it, and small figures under. */
const told = (name, above, large, given, facts) => html`${label(name)}<div class="told-over">${above}</div><div class=${given ? "told given" : "told"}>${large}</div>${dials(facts)}`;
const tags = (name, those) => html`${label(name)}<div class="tags">${lit(those)}</div>`;
const decimal = (value, digits, unit = "") => value == null ? null : value.toFixed(digits) + unit;

function flight(next) {
  const said = next.more.flight || {}, one = next.ship || {}, warning = next.warning.full, climb = one.climb == null ? null : Math.round(one.climb);
  // A warning takes the place of what can wait; and with nobody in the game, why there is nothing to say.
  const shout = warning ? WARNINGS[next.warning.name] : nobody(next);
  return html`${label("Flight")}${dials([
    fact("Mode", one.mode ? one.spooling ? `${one.mode}, spooling` : one.mode : null), fact("Operator", said.doing ? said.doing.replace(" navigation", "") : null), fact("Heading", said.heading == null ? null : `${said.heading}\u00b0`),
    fact("Climb", climb, "m/s", climb != null && climb < -30 && one.altitude != null && one.altitude < 1000 ? "low" : ""), fact("G", decimal(said.g, 1), "", over(said.g, 6, 9)), ship.hydrogen(one), ship.quantum(one), ship.decoys(one), ship.noise(one),
    fact("Air density", decimal(said.air, 2)), ship.shieldsOff(next) ? fact("Shields", "Off") : fact("Shields", next.more.shields && next.more.shields.level, "%"),
    fact("Gear", one.landed ? "Landed" : !one.on ? null : one.on.gear == null ? "Moving" : one.on.gear ? "Down" : "Up"),
  ])}<div class=${warning ? "shout" : "shout calm"}><b>${shout ? shout[0] : ""}</b><span>${shout ? shout[1] : ""}</span></div>`;
}
function drive({ more: { drive: one }, ship: mine }) {
  if (!one) return told("Quantum drive", "", NONE, false, []);
  const how = DRIVE[one.state] || one.state;
  return told("Quantum drive", one.to ? how : "", one.to || how, one.to, [...one.state === "traveling" ? [fact("Arrives in", one.eta == null ? null : clock(Math.max(0, one.eta))), fact("Left", one.left == null ? null : distance(one.left))]
    : [fact("Spool", one.spool, "%"), fact("Aligned", one.ready, "%")], { ...ship.quantum(mine || {}), title: "Fuel" }]);
}
function where({ more: { whereabouts: one } }) {
  if (!one) return told("Place", "", NONE, false, []);
  return told("Place", one.path.slice(0, -1).join(" \u203a "), one.path.at(-1) || NONE, true, [fact("Law", one.law || "None"), pilot.zone({ armistice: !!one.armistice }), pilot.crimes({ crimes: one.crimes || 0 })]);
}
function server({ more: { server: one } }) {
  return html`${label("Game and server")}${dials(!one ? [] : [fact("Server", one.name || null), fact("Ping", one.ping, "ms", over(one.ping, 160, 300)), fact("Server FPS", one.server_fps, "", under(one.server_fps, 20, 10)), fact("FPS", one.fps, "", under(one.fps, 40, 25)),
    fact("GPU", one.gpu, "ms"), fact("CPU", one.cpu, "ms"), fact("Frame", one.frame, "ms"), fact("Video memory", one.vram && one.vram[0], "GB", one.vram ? over(one.vram[0] / one.vram[1], .92, .98) : "")])}`;
}
function vitals({ more: { body: one }, foot }) {
  const heat = one && one.heat, cold = heat == null ? "" : heat < 34 || heat > 40 ? "critical" : heat < 35.5 || heat > 38.5 ? "low" : "";
  return html`${label("Body and air")}${dials(!one ? [] : [...foot ? [] : [pilot.health(one), pilot.oxygen(one), { ...pilot.heart(one), look: over(one.heart, 130, 160) }],  // on foot those have pieces of their own
    pilot.food(one), pilot.drink(one), fact("Body", decimal(heat, 1), "\u00b0C", cold), pilot.outside(one), pilot.air(one), fact("Pressure", decimal(one.pressure, 2), "atm"), fact("Gravity", decimal(one.gravity, 2), "g"), fact("Radiation", one.radiation, "", over(one.radiation, 0, 50)),
    ...foot ? [fact("Helmet", foot.helmet ? pilot.helmet(foot.helmet) : null)] : []])}`;
}
function mission({ mission: one }) {
  return html`${label(one ? one.title : "Mission")}<div class="bit-text">${one ? one.objective || "No objective in sight" : "No mission"}</div>${label(one ? amount(one) : "")}`;
}
const contracts = next => html`<div class="bit-list contract">${next.mission ? html`${title(next.mission)}${goal(next.mission)}${timeLeft(next.mission)}${objectives(next.mission)}`
  : next.others.length ? nothing : html`<div class="text">No mission</div><div class="hint">${TRACK}</div>`}${others(next)}</div>`;
const rings = [];  // one for each time that somebody has put the piece
function around(next, nth) {
  const shields = rings[nth] ??= ring();
  shields.tell(ship.faces(next), shipMask(), next.ship && next.ship.hull);
  return html`${label(ship.shieldsOff(next) ? "Shields, off" : "Shields")}${shields.el}<div class="bit-name">${next.ship ? next.ship.name || "Ship" : ""}</div>`;
}
function speed({ more: { flight: one } }) {
  const value = one && one.speed != null ? thousands(one.speed) : null, boost = one && one.boost;
  return html`${label("Speed")}${large(fact("Speed", value, "m/s"), Math.max(3, (value ?? NONE).length + 1.2))}${beneath(boost == null ? "" : `Boost ${boost} %`, boost)}`;
}
const degrees = one => ({ ...one, unit: one.unit && "\u00b0" });

const piece = (name, of, columns, rows, draw) => ({ name, of, columns, rows, draw });
export const PIECES = {
  hull: piece("Hull", "ship", 2, 2, ofShip("Hull", ship.hull, one => ({ alarms: true, more: beneath("", one && one.hull) }))),
  height: piece("Altitude", "ship", 2, 2, ofShip("Altitude", ship.height, one => ({ more: beneath(one ? ship.height(one).under : "", null) }))),
  decoys: piece("Decoys", "ship", 1, 1, ofShip("Decoys", ship.decoys)),
  noise: piece("Noise", "ship", 1, 1, ofShip("Noise", ship.noise)),
  hydrogen: piece("Hydrogen", "ship", 1, 1, ofShip("Hydrogen", ship.hydrogen)),
  quantum: piece("Quantum fuel", "ship", 1, 1, ofShip("Quantum", ship.quantum)),
  health: piece("Health", "foot", 2, 2, ofFoot("Health", pilot.health, one => ({ alarms: true, more: beneath(one ? pilot.ceiling(one) : "", one && one.health) }))),
  oxygen: piece("Oxygen", "foot", 2, 2, ofFoot("Oxygen", pilot.oxygen, one => ({ more: beneath("", one && one.oxygen) }))),
  food: piece("Food", "foot", 1, 1, ofFoot("Food", pilot.food)),
  drink: piece("Drink", "foot", 1, 1, ofFoot("Drink", pilot.drink)),
  heart: piece("Heart", "foot", 1, 1, ofFoot("Heart", pilot.heart)),
  outside: piece("Outside", "foot", 1, 1, ofFoot("Outside", one => degrees(pilot.outside(one)))),
  air: piece("Air", "foot", 1, 1, wordsOf("Air", pilot.air)),
  zone: piece("Zone", "foot", 1, 1, wordsOf("Zone", pilot.zone)),
  crimes: piece("Crimes", "foot", 1, 1, wordsOf("Crimes", pilot.crimes)),
  place: piece("Place", "", 2, 1, next => words(fact("Place", next.place || null))),
  everybody: piece("The whole group", "", 4, 4, list({})),
  squad: piece("My squad", "", 4, 2, list({ mine: true })),
  squadmore: piece("My squad, all of it", "", 4, 4, list({ mine: true, detail: true })),
  way: piece("The way back", "", 3, 2, next => next.spots ? wayTo(next.spots, "", "way-bit") : nothing),
  mission: piece("Mission", "", 3, 2, mission),
  speed: piece("Speed", "ship", 3, 2, speed),
  shields: piece("Shields", "ship", 4, 4, around),
  flight: piece("Flight", "ship", 8, 2, flight),
  signals: piece("Warning lights", "ship", 6, 2, next => tags("Warning lights", next.more.lights.map(([name, level, blinks]) => [LIGHTS[name] || name, level === "off" ? "" : level, blinks]))),
  systems: piece("Systems", "ship", 3, 2, next => tags("Systems", next.more.systems.map(([name, on]) => [SYSTEMS[name] || name, on ? "on" : ""]))),
  aids: piece("Flight aids", "ship", 3, 2, next => tags("Flight aids", next.more.aids.map(([name, on]) => [AIDS[name] || name, on ? "on" : ""]))),
  guns: piece("Guns", "ship", 3, 2, next => html`${label("Guns")}${rows(next.more.guns.map(gun => [gun.count > 1 ? `${gun.count} \u00d7 ${gun.name}` : gun.name, gun.ready === gun.count ? "Ready" : `${gun.ready} of ${gun.count}`, gun.ready < gun.count ? "low" : ""]))}`),
  drive: piece("Quantum drive", "ship", 4, 2, drive),
  where: piece("Place and law", "", 4, 2, where),
  server: piece("Game and server", "", 4, 2, server),
  vitals: piece("Body and air", "", 9, 2, vitals),
  figure: piece("Drawing of the pilot", "foot", 3, 6, next => html`${label("Pilot")}${standing(next.foot ? next.foot.health : 100)}`),
  contract: piece("Contracts", "", 4, 4, contracts),
  map: piece("Map", "", 4, 3, map),
};
for (const [kind, of, keys] of [["key", "ship", SHIP_KEYS], ["foot", "foot", FOOT_KEYS]]) keys.forEach((key, at) => { PIECES[kind + at] = piece(key.name, of, 1, 1, next => gameKey(key, next, 30)); });
