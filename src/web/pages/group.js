/* The group's page (helpers.web.group): everybody in short lines, or one squad with all that is known of each pilot. Whoever created
   the group moves people and names the squads here. On a monitor what one looks at is the board (board.js). */
import * as group from "../facts/group.js";
import { $, html, nothing, render, repeat } from "../lib/dom.js";
import { keep, kept } from "../lib/keep.js";
import { hush, note } from "../lib/note.js";
import { now } from "../lib/now.js";
import { tell } from "../lib/pc.js";
import { shape } from "../parts/frame.js";
import { asking, keyboard } from "../parts/keyboard.js";
import { NOBODY, card, lines } from "../parts/pilots.js";
import * as board from "./board.js";
import { rooms } from "./rooms.js";

const ALL = "all", NAME_MAX = 14, ORGANIZING = ["move", "name"], picked = new Set();
let doing = "look", entry = null;  // "look", "move", "name", "rooms" or "new"; and what is being written, if anything
let chosen = kept("wing", ALL, { session: true });  // "all", or the number of a squad (0: who is in none)
if (chosen !== ALL) chosen = Number(chosen) || 0;
let said = null;  // the group, as the last state has it

const redraw = () => { if (now.state) draw(now.state); };
const again = () => { redraw(); $("pilots").scrollTop = 0; };
const send = what => tell("wing", what, "Only who created the group can do it");
export function choose(which) { chosen = which; keep("wing", which, { session: true }); again(); }
export function write(title, most, more, done) { entry = { ...asking(title, most, more), done }; hush(); again(); }
const stop = () => { entry = null; again(); };
const written = text => { const { done } = entry; entry = null; done(text); again(); };
export const rename = wing => write(group.squad(said, wing), NAME_MAX, { value: said.wings[wing - 1] || "" }, name => send({ wing, name }));
export const move = (who, wing) => send({ who, wing });
const theirs = rooms({ draw: redraw, write, inside() { doing = "look"; chosen = ALL; } });
function go(where) { doing = where; entry = null; theirs.calm(); picked.clear(); again(); }

/* Moving people: one touches the pilots, and then the squad. */
const touch = name => { if (!picked.delete(name)) picked.add(name); redraw(); };
const people = all => repeat([...all].sort((a, b) => (b.name === said.me) - (a.name === said.me) || a.name.localeCompare(b.name)), one => one.name, one =>
  html`<button class=${picked.has(one.name) ? "person picked" : "person"} @click=${() => touch(one.name)}><span>${one.name}</span><small class=${group.given(said, one.wing)}>${one.wing ? group.squad(said, one.wing) : ""}</small></button>`);
function squadTouched(wing) {
  if (doing === "name") return rename(wing);
  if (!picked.size) return note("Touch the pilots first, and then the squad");
  move([...picked], wing);
  picked.clear();
  redraw();
}

/* The row at the top: everybody, and each squad that has somebody. With `others`, without oneself, and with how many of them are in a bad way. */
function chips(all, others) {
  const some = all.some(one => one.wing), called = one => one.trouble === "missile" && group.isHere(one);
  const chip = (which, name, those, given) => {
    const bad = others ? those.filter(one => called(one) || one.trouble === "critical" && group.isHere(one)).length : 0;
    return html`<button class=${`chip${chosen === which ? " chosen" : ""}${those.some(called) ? " calls" : ""}${some && which === said.wing ? " mine" : ""}`} @click=${() => choose(which)}><span class=${given}>${name}</span><small>${those.length}</small>${bad ? html`<em>${bad}</em>` : nothing}</button>`;
  };
  return html`${chip(ALL, "All", all, "")}${repeat(group.SQUADS.map(wing => [wing, all.filter(one => one.wing === wing)]).filter(([wing, those]) => those.length || chosen === wing),
    ([wing]) => wing, ([wing, those]) => chip(wing, others && !some ? "In detail" : group.squad(said, wing), those, group.given(said, wing)))}`;  // with no squads, all of them are in none
}

function inside(all, left, alone) {
  if (entry) return keyboard(entry, { done: written, leave: stop, changed: redraw, ready: doing === "name" ? group.READY : [] });
  if (alone) { const [what, why] = group.alone(said); return html`<div class="empty"><b>${what}</b><span>${why}</span></div>`; }
  if (doing === "move") return people(all);
  if (doing === "name") return html`<div class="hint">Touch the one that you want to name</div>`;
  if (doing === "rooms") return theirs.list();
  if (doing === "new") return theirs.create();
  if (chosen === ALL) return lines(said, left);
  const those = said.pilots.filter(one => one.wing === chosen);
  return those.length ? repeat(those, one => one.name, card) : NOBODY;
}
export const list = () => $("pilots");  // the one that the wheel moves
export function draw(next) {
  if (!next.group) return;
  said = next.group;
  const left = (next.ship ? next.ship.hull : next.foot && next.foot.health) ?? null, all = group.everybody(said, left);
  if (ORGANIZING.includes(doing) && (!said.leads || !said.wings.length)) { doing = "look"; entry = null; }
  for (const name of picked) if (!all.some(one => one.name === name)) picked.delete(name);
  if (doing === "rooms" && !entry) theirs.keepUp();
  const looks = doing === "look" && !entry, onBoard = shape() === "desk" && looks, alone = doing === "look" && !said.pilots.length && !said.leads;
  const counted = said.pilots.length > 0 && !["rooms", "new"].includes(doing), organizes = ORGANIZING.includes(doing) && !entry, desk = onBoard ? board.draw(next, chosen) : null;
  const page = $("group");
  Object.assign(page.dataset, { doing, view: alone ? "alone" : doing !== "look" ? doing : chosen === ALL ? "all" : "wing" });
  for (const [look, on] of Object.entries({ boarded: onBoard, acting: desk && desk.acting, leads: said.leads, demo: said.demo, busy: theirs.busy(), writing: entry, ready: doing === "name" || picked.size, counted })) page.classList.toggle(look, !!on);
  render(html`<div class="wedge"></div>
    <div class="head"><span id="group-name">${doing === "rooms" ? "Groups" : doing === "new" ? "New group" : said.demo ? "\u00a0" : said.name || "Group"}</span><div id="chips">${alone || doing !== "look" ? nothing : chips(shape() === "desk" ? said.pilots : all, shape() === "desk")}</div>
      <button id="new-group" @click=${() => go("new")}>Create</button><button id="simulate" @click=${() => { send({ demo: !said.demo }); chosen = ALL; go("look"); }}>Simulate</button><button id="rooms" @click=${() => { theirs.forget(); go("rooms"); theirs.look(); }}>Groups</button>
      <button id="name-them" @click=${() => go(doing === "name" ? "move" : "name")}>Names</button><button id="sort-out" @click=${() => go(doing === "look" ? "move" : doing === "new" ? "rooms" : "look")}>${doing === "look" ? "Organize" : doing === "new" ? "Back" : "Done"}</button>
      <span id="group-count">${counted ? `${said.pilots.length + 1} pilots` : ""}</span>${desk ? desk.modes : nothing}</div>
    <div id="pilots">${onBoard ? nothing : inside(all, left, alone)}</div>
    <div id="wings">${organizes ? [1, 2, 3, 4, 5, 6, ...doing === "move" ? [0] : []].map(wing => html`<button class=${group.given(said, wing)} @click=${() => squadTouched(wing)}>${group.squad(said, wing)}</button>`) : nothing}</div>${desk ? desk.parts : nothing}${shape() === "desk" ? board.beside(next) : nothing}`, page);
  if (shape() === "desk") board.drawn();
}
