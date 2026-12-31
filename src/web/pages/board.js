/* The group on a monitor or a tablet lying down (.desk), inside the group's page. Everybody in a list, a line each; and of the squad that one
   chooses, a card each with all that is known. PVE tells what each one is at, and PVP how they are holding up, as on the overlay, and with
   the same switch; Technical is of this page alone: on which server each one is, what they are doing and when they were heard. Oneself is
   apart, with what the page of a phone says, and never among the others. Under the group, the map with what room is left; and what is said
   (user, 2026-12-29). */
import { NONE, fact, over, under } from "../facts/figures.js";
import * as group from "../facts/group.js";
import * as pilot from "../facts/pilot.js";
import * as ship from "../facts/ship.js";
import { LIGHTS, nobody } from "../facts/words.js";
import { $, html, nothing, repeat } from "../lib/dom.js";
import { keep, kept } from "../lib/keep.js";
import { note } from "../lib/note.js";
import { now } from "../lib/now.js";
import { tell } from "../lib/pc.js";
import { SCREEN } from "../lib/screen.js";
import { inWords } from "../lib/words.js";
import { standing } from "../parts/body.js";
import { dials, lit, sign } from "../parts/dials.js";
import { maskOf, shipMask } from "../parts/drawings.js";
import { icon } from "../parts/icon.js";
import { map } from "../parts/map.js";
import { ring } from "../parts/ring.js";
import { smallShield } from "../parts/shield.js";
import { choose, draw as redraw, move, rename, write } from "./group.js";

const picked = new Set();
let said = null, mode = "pve", technical = kept("technical", "", { session: true }) === "yes";
const again = () => redraw(now.state);
const colour = wing => `--squad:${group.COLOURS[wing] || group.COLOURS[0]}`;
const elsewhere = one => !!one.shard && !!said.shard && one.shard !== said.shard;
const LATE_S = 25;  // an app that has nothing new says so each 20 s
const heard = one => fact("Heard", one.heard, "s", over(one.heard, LATE_S)), left = one => under(group.left(one), 50, 25);
const alarming = one => ["missile", "down", "disabled"].includes(one.state);
function pick(name) { if (!picked.delete(name)) picked.add(name); again(); }

/* ---- where each thing goes ----
   The list has a column, or two when they are many, with whole squads in each; a squad's cards, as many columns as leave them wide
   enough. What is left under them is the map's. */
const GAP = 8, HEAD = 34, LINE = [30, 50], CARD_W = 250, CARD_H = [150, 268], MAP_LEAST = 150;  // between two; a squad's title; a line's height; a card's least width, and its height; what a map needs
const place = (x, y, width, height) => `transform:translate(${x}px,${y}px);width:${width}px;height:${height}px`;
function columnsOf(squads, many) {
  const weight = ([, those]) => those.length + 1, whole = squads.reduce((sum, one) => sum + weight(one), 0), out = Array.from({ length: many }, () => []);
  let at = 0, filled = 0;
  for (const one of squads) {
    if (at < many - 1 && out[at].length && filled + weight(one) / 2 > whole / many) { at++; filled = 0; }
    out[at].push(one);
    filled += weight(one);
  }
  return out;
}
/* {names: {name: its style}, heads: {squad: its style}, used: how much of `h` they take}. */
function laid(squads, listed, titled, w, h) {
  const names = {}, heads = {}, title = titled ? HEAD : 0, many = squads.reduce((sum, [, those]) => sum + those.length, 0);
  let used = 0;
  if (listed) {
    const columns = columnsOf(squads, many > 44 ? 3 : many > 7 ? 2 : 1), wide = (w - 18 * (columns.length - 1)) / columns.length;
    const tallest = Math.max(...columns.map(those => those.reduce((sum, [, one]) => sum + one.length, 0))), titles = Math.max(...columns.map(those => those.length));
    const high = Math.max(LINE[0], Math.min(LINE[1], (h * .62 - titles * (title + GAP)) / Math.max(1, tallest)));
    columns.forEach((those, column) => {
      let y = 0;
      for (const [wing, some] of those) {
        heads[wing] = place(column * (wide + 18), y, wide, title);
        y += title;
        for (const one of some) { names[one.name] = place(column * (wide + 18), y, wide, high - 3); y += high; }
        y += GAP;
      }
      used = Math.max(used, y);
    });
    return { names, heads, used };
  }
  const columns = Math.max(1, Math.min(many <= 4 ? many : many <= 6 ? 3 : many <= 8 ? 4 : 9, Math.floor((w + GAP) / (CARD_W + GAP)))), rows = Math.ceil(many / columns), wide = Math.min(460, (w - GAP * (columns - 1)) / columns);
  const high = Math.max(CARD_H[0], Math.min(CARD_H[1], (h - title - GAP * (rows - 1)) / rows));
  for (const [wing, those] of squads) {
    heads[wing] = place(0, 0, w, title);
    those.forEach((one, n) => { names[one.name] = place(n % columns * (wide + GAP), title + Math.floor(n / columns) * (high + GAP), wide, high); });
  }
  return { names, heads, used: title + rows * (high + GAP) };
}

/* ---- one pilot in the list: who, what they are in or doing, and how much they have left ----
   PVE: their contract, and where they are. PVP: where, their shields, how they fly, what they have to throw and what is failing.
   Technical: the server, the mode of the game, where, and how long ago they were heard. */
const ICON = { pwr: "power", thr: "engines", shld: "shields", wpn: "weapons", qdrv: "quantum" };  // of the warning lights that have one; the coolers go with their name
function doing(one) {
  const breath = group.breath(one), quiet = one.state === "flying" && !breath && group.isHere(one), pvp = mode === "pvp", named = quiet && mode !== "tech" && !(pvp && one.aimed);
  const words = mode === "tech" ? group.doing(one) : !group.isHere(one) ? "Another server" : breath ? breath.replace("Oxygen", "O2") : named ? (pvp && one.mode === "NAV" ? "NAV " : "") + one.ship
    : quiet ? "Targeted" : one.state === "missile" ? "Missile" : group.brief(one);  // there is little room
  return html`<i class=${named ? "given" : quiet && pvp ? "careful" : alarming(one) ? "bad" : group.breathing(one)}>${words}</i>`;
}
const figure = (title, one) => html`<span class=${`row-figure ${one.look}`}><small>${title}</small><b>${one.value}</b></span>`;
const where = one => html`<span class="row-where given">${one.place}</span>`;
const CELLS = {
  pve: one => html`<span class="row-work given">${one.mission ? one.mission[1] || one.mission[0] : ""}</span>${where(one)}<em>${one.far || ""}</em>`,
  pvp: one => html`${where(one)}${one.hull == null ? nothing : html`${smallShield(group.faces(one))}${figure("m/s", group.speed(one))}${figure("Boost", group.boost(one))}${figure("Decoys", group.decoys(one))}<span class="row-alarms">${
    one.lights.map(([light, red]) => html`<i class=${red ? "red" : ""}>${ICON[light] ? icon(ICON[light], 18) : LIGHTS[light] || light}</i>`)}</span>`}`,
  tech: one => html`<span class=${`row-shard given${elsewhere(one) ? " careful" : ""}`}>${one.shard || NONE}</span><span class="given">${one.game || NONE}</span>${where(one)}<em class=${heard(one).look}>${heard(one).text}</em>`,
};
function row(one, at) {
  const value = group.left(one), away = mode !== "tech" && (value == null || !group.isHere(one));
  return html`<div class=${`row ${one.trouble} ${mode}${away ? " away" : ""}${picked.has(one.name) ? " picked" : ""}`} style=${`${colour(one.wing)};${at}`} @click=${() => pick(one.name)}><b class="given">${one.name}</b>${doing(one)}${CELLS[mode](one)}<strong class=${left(one)}>${value ?? ""}</strong></div>`;
}

/* ---- and a card, with all of them ---- */
const rings = new Map();  // of each one that is seen: it remembers how full it was
function figuresOf(one) {
  if (mode === "tech") return [fact("Server", one.shard || null, "", elsewhere(one) ? "low" : ""), heard(one), fact("Game", one.game || null), fact("Mode", one.mode || null), group.health(one)];
  if (one.hull == null) return group.body(one);
  return [group.speed(one), group.boost(one), group.decoys(one), group.noise(one), group.faces(one).length ? fact("Shields", group.mean(one.shields), "%") : fact("Shields", "Off"), group.health(one)];
}
function card(one, at) {
  const value = group.left(one), flies = one.hull != null, here = group.isHere(one), breath = group.breath(one), flying = one.state === "flying", aimed = one.aimed && flying;
  if (flies) {
    if (!rings.has(one.name)) rings.set(one.name, ring());
    rings.get(one.name).tell(group.faces(one), maskOf(one.art), one.hull, mode === "pvp" ? one.hit : null);
  }
  const looks = [one.trouble, mode, (value == null || !here) && mode !== "tech" && "away", one.aimed && "aimed", picked.has(one.name) && "picked", !flies && "on-foot", value == null && "nobody"];
  const words = !here ? "Another server" : breath || (aimed ? "Targeted" : flying && one.mode ? one.mode : group.doing(one));
  const bad = alarming(one) || group.breathing(one) === "bad", careful = aimed || group.breathing(one) === "careful";
  const crimes = pilot.crimes(one), lights = [...one.crimes ? [[crimes.text, crimes.look === "critical"]] : [], ...one.lights.map(([light, red]) => [LIGHTS[light] || light, red])];
  return html`<div class="slot" style=${`${colour(one.wing)};${at}`} @click=${() => pick(one.name)}><div class=${`card ${looks.filter(Boolean).join(" ")}`}>
    <div class="card-top"><b class="given">${one.name}</b><i class=${`${bad ? "bad" : ""}${careful ? " careful" : ""}`}>${words}</i></div>
    <div class="card-mid"><div class="card-drawing">${flies ? rings.get(one.name).el : standing(one.health)}</div><div class="card-side"><div class=${`card-figure ${left(one)}`}><strong>${value ?? ""}</strong><small>${value == null ? "" : flies ? "% Hull" : "% Health"}</small></div>
      <u class=${`card-bar ${left(one)}`}><i style=${`width:${value ?? 0}%`}></i></u>${mode === "pve" && flies ? nothing : html`<div>${dials(figuresOf(one))}</div>`}${
      mode === "tech" || mode === "pve" && one.trouble !== "critical" ? nothing : html`<div class="card-lights">${lights.map(([word, red]) => html`<i class=${red ? "red" : ""}>${word}</i>`)}</div>`}</div></div>
    <div class="card-where"><span>${value == null ? "" : one.ship}</span><span class="given">${one.place}</span><em>${one.far || ""}</em></div>${
    mode === "pve" && one.mission ? html`<div class="card-work"><b class="given">${one.mission[0]}</b><span class="given">${one.mission[1]}</span></div>` : nothing}</div></div>`;
}

/* A squad's title: its name, which opens it, how many they are, and how their ships are doing. */
function head([wing, those], at, titled, listed) {
  const hull = group.mean(those.filter(one => one.hull != null && group.isHere(one)).map(one => one.hull)), together = those.filter(one => one.shard && one.shard === said.shard).length;
  const [how, look] = mode === "tech" ? [said.shard ? `${together} of ${those.length} on your server` : "", together < those.length ? "low" : ""] : [hull == null ? "" : `Hull ${hull} %`, under(hull, 50, 25)];
  return html`<div class=${titled ? "squad" : "squad none"} style=${`--squad:${group.COLOURS[wing]};${at}`}><b class=${group.given(said, wing)} @click=${() => choose(listed ? wing : "all")}>${group.squad(said, wing)}</b><small>${those.length}</small>${
    wing && wing === said.wing ? html`<em>Your squad</em>` : nothing}<span class=${look}>${how}</span>${wing && said.leads ? html`<button @click=${() => rename(wing)}>Rename</button>` : nothing}</div>`;
}

/* What can be done with whoever is picked. */
function acts() {
  const names = [...picked], one = names.length === 1 ? said.pilots.find(other => other.name === names[0]) : null, done = () => { picked.clear(); again(); };
  const to = wing => html`<button class=${`${group.given(said, wing)} to`} style=${`--squad:${group.COLOURS[wing]}`} @click=${() => { move(names, wing); done(); }}>${group.squad(said, wing)}</button>`;
  return html`<b class=${one ? "given" : ""}>${one ? one.name : `${names.length} pilots`}</b>${said.leads ? html`<span>To</span>${group.SQUADS.map(to)}` : nothing}${
    one && one.there ? html`<button @click=${() => { tell("meet", { who: one.name }); done(); }}>Meet there</button>` : nothing}${
    one ? html`<button @click=${() => { done(); answer(`@${one.name} `); }}>Write</button>` : nothing}<button class="quiet" @click=${done}>Close</button>`;
}

/* PVE or PVP, the overlay's own switch, so it changes there too; or the technical one, which the overlay has not. */
const MODES = [["pve", "PVE"], ["pvp", "PVP"], ["tech", "Technical"]];
function turnTo(which) {
  technical = which === "tech";
  keep("technical", technical ? "yes" : "no", { session: true });
  if (!technical && now.state.mode !== which) tell("mode", { mode: which });
  again();
}

/* The player's press: `/showlocation` in the game's chat, which says the exact spot (helpers.services.locate). */
let locating = false;
async function locate() {
  if (locating) return;
  locating = true;
  again();
  if (await tell("locate", {})) note("There you are");
  locating = false;
  if (now.state) again();
}

function hear(next) {
  said = next.group;
  mode = technical ? "tech" : next.mode === "pvp" ? "pvp" : "pve";
}
/* They stay where they are among the page's elements while they are there: one that is moved does not slide to its new place. */
let order = [], headed = [];
const stays = (before, there) => [...before.filter(one => there.includes(one)), ...there.filter(one => !before.includes(one))];
/* `which`: "all", or the number of the squad that is chosen. Parts of the group's page, and whether somebody is picked. */
export function draw(next, which) {
  hear(next);
  for (const name of picked) if (!said.pilots.some(one => one.name === name)) picked.delete(name);
  const listed = which === "all", squads = group.SQUADS.map(wing => [wing, said.pilots.filter(one => one.wing === wing).sort((a, b) => a.name.localeCompare(b.name))]).filter(([wing, those]) => listed ? those.length : wing === which);
  const shown = new Map(squads.flatMap(([, those]) => those).map(one => [one.name, one])), titled = squads.some(([wing]) => wing) || !listed, page = $("group");
  const w = page.clientWidth - 378, h = page.clientHeight - 68 - (picked.size ? 60 : 0), at = laid(squads, listed, titled, w, h), room = h - at.used >= MAP_LEAST;
  for (const name of rings.keys()) if (listed || !shown.has(name)) rings.delete(name);
  order = stays(order, [...shown.keys()]);
  headed = stays(headed, squads.map(([wing]) => wing));
  const [why, says] = shown.size ? ["", ""] : listed ? group.alone(said) : ["Nobody else here", ""];
  return { acting: picked.size > 0,
    modes: html`<div id="board-mode">${MODES.map(([one, name]) => html`<button class=${one === mode ? "chosen" : ""} @click=${() => turnTo(one)}>${name}</button>`)}</div>`,
    parts: html`<div id="board" style=${`height:${room ? at.used : h}px`}><div id="board-none" class=${shown.size ? "none" : ""}><b>${why}</b><span>${says}</span></div>${
        repeat(order, name => `${listed} ${name}`, name => (listed ? row : card)(shown.get(name), at.names[name]))}${repeat(headed, wing => wing, wing => head(squads.find(([one]) => one === wing), at.heads[wing], titled, listed))}</div>
      <div id="board-map" class=${room ? "bit map" : "bit map none"} style=${`top:${58 + at.used + GAP / 2}px`}>${map(next)}<button class=${locating ? "busy" : ""} @click=${locate}>Locate me</button></div>
      <div id="board-acts">${acts()}</div>` };
}

/* ---- oneself, apart from the others: what the first page of a phone says, with the hull before all ---- */
const myRing = ring(), on = value => value ? "on" : "";
function ofShip(next) {
  const one = next.ship, second = ship.height(one), jump = one.jump, going = { on: "on", moving: "minor" };
  myRing.tell(ship.faces(next), shipMask(), one.hull);
  return { left: ship.hull(one), drawing: myRing.el, second, under: jump ? jump.to || "" : second.under, given: jump, name: one.name || "Ship",
    lit: [["SCM", ship.scm(one).look], ["NAV", going[ship.nav(one).look] || ""], ["Lights", ship.lights(one).look], ["Gear", going[ship.gear(one).look] || ""]], dials: [ship.hydrogen(one), ship.quantum(one), ship.decoys(one), ship.noise(one)] };
}
function ofPilot({ foot }) {
  const air = pilot.air(foot, foot.helmet), crimes = pilot.crimes(foot);
  return { left: pilot.health(foot), drawing: standing(foot.health), second: pilot.oxygen(foot), under: pilot.ceiling(foot), name: pilot.stance(foot),
    lit: [[foot.breathable == null ? "Breathable" : air.text, sign(air) || on(foot.breathable)], [foot.armistice ? "Armistice" : "Not safe", on(foot.armistice)], [crimes.alone, sign(crimes)], ["Helmet", on(foot.helmet && foot.helmet.on)]],
    dials: [pilot.food(foot), pilot.drink(foot), pilot.heart(foot), pilot.outside(foot)] };
}
const ofServer = one => [fact("Ping", one && one.ping, "ms", over(one && one.ping, 160)), fact("Server FPS", one && one.server_fps, "", under(one && one.server_fps, 20, 10)), fact("FPS", one && one.fps, "", under(one && one.fps, 40, 25)), fact("Frame", one && one.frame, "ms")];
function mine(next) {
  const me = html`<div class="mine-me"><b class="given">${said.me}</b><span class="given">${said.shard}</span></div>`, words = nobody(next);  // the server where one is, by one's name (user, 2026-12-29)
  if (words) return html`<div id="mine" class="nobody">${me}<div class="mine-title">${words[0]}</div><div class="mine-note">${words[1]}</div></div>`;
  const one = next.ship ? ofShip(next) : ofPilot(next);
  return html`<div id="mine" class=${next.ship ? "" : "on-foot"}>${me}<div class="mine-title">${one.left.title}</div><div class=${`mine-figure ${one.left.look}`}>${one.left.value}${one.left.unit ? html`<small>${one.left.unit}</small>` : nothing}</div>
    <u class=${`card-bar ${one.left.look}`}><i style=${`width:${one.left.unit ? one.left.value : 0}%`}></i></u>${one.drawing}
    <div class="mine-second"><small>${one.second.title}</small><b class=${one.second.look}>${one.second.value}${one.second.unit ? html`<small>${one.second.unit}</small>` : nothing}</b><i class=${one.given ? "given" : ""}>${one.under}</i></div>
    <div class="mine-lit">${lit(one.lit)}</div><div class="mine-dials">${dials(mode === "tech" ? ofServer(next.more.server) : one.dials)}</div><div class="mine-name"><b>${one.name}</b><span class="given">${next.place || ""}</span></div></div>`;
}

/* ---- what is said in the group, and a line to answer ---- */
const HOUR = new Intl.DateTimeFormat([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });  // one for all: making it is what takes time
function spoken(one) {
  if ("group" in one) return html`<div class="talk-group">${one.group || "Out of the group"}</div>`;
  const wing = one.own ? said.wing : group.wingOf(said, one.who);
  return html`<div class=${one.lost ? "lost" : one.own ? "own" : ""}><i>${HOUR.format(one.at * 1000)}</i><b class="given" style=${wing ? `color:${group.COLOURS[wing]}` : ""}>${one.who || "You"}</b>${one.lost ? html`<em>Not sent:</em>` : nothing}<span class="given">${one.text}</span></div>`;
}
let draft = "";  // what is written and not sent: the field goes when the window is turned, and has it again when it comes back
const field = () => document.querySelector(".talk-form input"), fill = text => { field().value = draft = text; }, speak = text => tell("say", { text, group: said.name });
function answer(text = "") {
  if (SCREEN) return write("Write to the group", 200, { value: text, does: "Send" }, words => { if (words) speak(words); });  // the keyboard is the game's
  fill(text);
  field().focus();
}
async function sendIt() {
  const text = field().value.trim();
  if (text && await speak(text)) fill("");
}
const typed = event => { if (event.key === "Enter") sendIt(); event.stopPropagation(); };
let spokenLast = "", follows = false;
export function beside(next) {
  hear(next);
  const lines = document.querySelector(".talk-lines"), talk = next.talk || [], last = JSON.stringify([talk.length, talk.at(-1), talk[0]]);
  follows = !lines || last !== spokenLast && lines.scrollTop + lines.clientHeight >= lines.scrollHeight - 30;
  spokenLast = last;
  return html`<aside id="beside">${mine(next)}<div id="talk" class=${said.state === "connected" ? "" : "off"}><div class="talk-lines">${talk.length ? talk.map(spoken) : html`<div class="hint">Nobody has said anything yet</div>`}</div><div class="talk-form"><input maxlength="200" placeholder=${inWords("Write to the group")} .value=${draft} ?readonly=${!!SCREEN} @input=${event => { draft = event.currentTarget.value; }} @click=${() => { if (SCREEN) answer(); }} @keydown=${typed}><button @click=${() => SCREEN ? answer() : sendIt()}>Send</button></div></div></aside>`;
}
/* Once it is drawn: something new that was said is seen, by whoever was at the end. */
export function drawn() {
  const lines = document.querySelector(".talk-lines");
  if (follows && lines) lines.scrollTop = lines.scrollHeight;
}
