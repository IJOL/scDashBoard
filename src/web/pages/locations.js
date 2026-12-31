/* LOCATIONS: the spots that one saves, and the way back to one of them (helpers.web.locations). On one side the arrow
   and how far it is, on the other the list, and two buttons. And the places of the game's files, to go to one of them:
   by system, planet and moon, or by writing its name. */
import { $, html, noChange, nothing, render, repeat } from "../lib/dom.js";
import { note } from "../lib/note.js";
import { now } from "../lib/now.js";
import { LOST, ask, tell } from "../lib/pc.js";
import { SCREEN } from "../lib/screen.js";
import { inWords } from "../lib/words.js";
import { asking, keyboard } from "../parts/keyboard.js";
import { READY, given, wayTo } from "../parts/way.js";

const post = what => tell("spots", what);
/* What is being done in the list, null for nothing: {what: "one" | "write" | "where" | "explore" | "search", id, entry}. */
let doing = null, sure = null, spots = null, stamp = 0, drawn = -1;
const again = () => { stamp++; if (now.state) draw(now.state); };
const back = () => { doing = null; sure = null; again(); };
const start = what => { doing = what; sure = null; again(); };

/* ---- one's own list ---- */
/* Whose it is, and whether the others have it: the name of a pilot is not translated. */
const whose = one => one.by ? html`<i>Shared by</i> <i class="given">${one.by}</i>` : html`<i>${one.group != null ? one.group ? "Shared with your group" : "Shared with everybody" : one.game ? "At hand" : "Saved by you"}</i>`;
const follow = one => post(one.chosen ? { do: "stop" } : { do: "go", id: one.id });
const row = one => html`<div class=${one.chosen ? "spot chosen" : "spot"}><button class="spot-words" @click=${() => follow(one)}><b class=${given(one.name)}>${one.name}</b><span><i class="given">${one.planet}</i> \u00b7 ${whose(one)}</span></button><em class="spot-far">${one.far}</em><button class="spot-more" @click=${() => start({ what: "one", id: one.id })}>\u22ef</button></div>`;

function details(one) {
  const does = what => () => { post({ do: what, id: one.id }); back(); }, asks = sure === one.id;
  return html`<div class="spot-one"><b class=${given(one.name)}>${one.name}</b><span class="given">${one.planet}</span><div class="spot-buttons"><button class="main-one" @click=${() => { follow(one); back(); }}>${one.chosen ? "Stop following" : "Take me there"}</button>${
    one.by ? nothing : html`<button @click=${does("share")}>${one.group == null ? "Share" : "Stop sharing"}</button>`}${
    one.game || one.by ? nothing : html`<button @click=${() => start({ what: "write", id: one.id, entry: asking("Name", 40) })}>Rename</button>`}<button class=${asks ? "sure" : ""} @click=${asks ? does("forget") : () => { sure = one.id; again(); }}>${asks ? "Sure?" : one.by ? "Hide" : one.game ? "Off my list" : "Delete"}</button><button @click=${back}>Back</button></div></div>`;
}

/* Where one was when it was saved: so it is known how the planet is turned. */
const WHERE = { taught: "It was made exact by itself, with the place that the game says. If you had landed at another, touch it.", known: "On this planet the arrow may be up to 3 km off. If you had landed at one of these when you updated, touch it and it will be exact.",
  asks: "Where were you when you saved or updated? Touch it, and there will be an arrow on this planet.", none: "Land at a place with a name, touch Update position, and look here again." };
const where = asked => html`<div class="spot-ask"><p>${WHERE[asked.known === "taught" ? "taught" : asked.known ? "known" : asked.places.length ? "asks" : "none"]}</p>${
  repeat(asked.places, ([number]) => number, ([number, name]) => html`<button class="given" @click=${async () => { if (await post({ do: "here", id: number })) back(); }}>${name}</button>`)}<button class="quiet" @click=${back}>Back</button></div>`;

/* The place of the game where one goes, which is not in the list. */
function aim(way) {
  if (!way || way.id !== 0) return nothing;
  const stop = () => post({ do: "stop" });
  return html`<div class="spot chosen"><button class="spot-words" @click=${stop}><b class="given">${way.name}</b><span><i class="given">${way.planet}</i> \u00b7 <i>${way.tone === "here" ? "You have arrived" : "You are going there"}</i></span></button><button class="spot-more" @click=${stop}>\u2715</button></div>`;
}
const route = one => !one ? nothing : html`<div class="route"><p><b>1</b><span>${one.direct ? "It has a jump point: jump to" : "Jump to"}</span> <strong class="given">${one.name}</strong></p>${
  one.direct ? nothing : html`<p><b>2</b><span>Touch Update position near the ground, and fly</span> <strong class="spot-far">${one.far}</strong>${one.heading ? html` <span>${`heading ${one.heading}`}</span>` : nothing}</p>`}</div>`;
const list = ({ way, ask, list }) => html`<div class="place-open"><button @click=${() => { at = {}; explore("explore"); }}>Explore places</button><button @click=${() => explore("search")}>Search</button></div>${aim(way)}${route(way && way.route)}${
  list.length ? html`<p class="spot-title">Saved locations</p>` : nothing}${
  ask ? html`<button class="spot-hint" @click=${() => start({ what: "where" })}>${ask.known === "taught" ? "Not made exact at the right place?" : ask.known ? "Make the arrow exact here" : "Get the arrow on this planet"}</button>` : nothing}${
  repeat(list, one => one.id, row)}`;

/* ---- the places of the game: a system, a planet with its moons, one of them, and the place ---- */
const MOST = 150;
let places = null, asked = false, aways = {}, awaysOf = "", at = {};  // at: {system, planet, body}, as far as one has gone in
async function explore(what) {
  start({ what, entry: asking("Name of the place", 40, { does: "Search" }) });
  if (asked) return;
  asked = true;
  const found = await ask("places", {});
  asked = false;
  if (!found) return note(LOST);
  places = found.systems;
  again();
  if (what === "search" && spots.on) measure(spots.on);
}
async function measure(body) {
  if (awaysOf !== body) aways = {};
  awaysOf = body;
  const found = await ask("places", { body });
  if (found && awaysOf === body) { aways = found.far || {}; again(); }
}
const bodies = () => (places || []).flatMap(system => system.planets.flatMap(planet => planet.bodies.map(body => ({ system, planet, body }))));
const plain = text => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const metres = far => far ? parseFloat(far.replace(/,/g, "")) * (/ km$/.test(far) ? 1000 : 1) : Infinity;
const saved = body => spots.list.filter(spot => spot.body === body.id && !spot.game).map(spot => ({ spot: spot.id, name: spot.name, kind: spot.by ? "Shared" : "Saved by you", area: spot.by, body, far: spot.far }));
const known = body => body.places.map(([number, name, kind, area, english]) => ({ number, name, kind, area, english, body, far: awaysOf === body.id ? aways[number] || "" : "" }));
const inOrder = (a, b) => (b.spot != null) - (a.spot != null) || (metres(a.far) - metres(b.far) || 0) || a.name.localeCompare(b.name, undefined, { numeric: true });
async function goTo(one) {
  const went = await post(one.spot != null ? { do: "go", id: one.spot } : { do: "to", id: one.number, name: one.name });
  if (went) back(); else if (one.spot == null) explore(doing.what);
}
const placeRow = (one, whole) => html`<div class="spot"><button class="spot-words" @click=${() => goTo(one)}><b class=${one.spot != null ? given(one.name) : "given"}>${one.name}</b><span>${
  whole ? html`<i class="given">${one.body.name}</i> \u00b7 ` : nothing}<i>${one.kind}</i>${one.area ? html` \u00b7 <i class="given">${one.area}</i>` : nothing}</span></button><em class="spot-far">${one.far}</em></div>`;
function find(text) {
  const words = plain(text).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const here = spots.on, out = [];
  for (const { body } of bodies()) for (const one of [...saved(body), ...known(body)]) {
    const name = plain(`${one.name} ${one.english || ""}`), all = `${name} ${plain(body.name)} ${plain(one.area)} ${plain(one.kind)} ${plain(inWords(one.kind))}`;
    if (!words.every(word => all.includes(word))) continue;
    out.push([(name.startsWith(words[0]) ? 0 : name.includes(" " + words[0]) ? 1 : name.includes(words[0]) ? 2 : 3) + (body.id === here ? 0 : .5), one]);
  }
  return out.sort((a, b) => a[0] - b[0] || inOrder(a[1], b[1])).map(([, one]) => one);
}
const none = words => html`<p class="spot-none">${words}</p>`;
/* The first of them, and how many more there are. */
const some = (those, most, whole) => html`${repeat(those.slice(0, most), one => one.spot != null ? `spot ${one.spot}` : one.number, one => placeRow(one, whole))}${those.length > most && most === MOST ? none(`${those.length - most} more: write a part of the name`) : nothing}`;
function searching() {
  const { entry } = doing, text = entry.value, typing = SCREEN && !entry.met, those = find(text);  // the keys leave their room to what was found, until the name is touched
  const found = html`<div class=${typing ? "finds short" : "finds"}>${those.length ? some(those, typing ? 4 : MOST, true) : none(!places ? "Reading the places\u2026" : text.trim() ? "No place with that name" : "Jumptown, Shubin, 056\u2026")}</div>`;
  return keyboard(entry, { done() { entry.met = SCREEN !== ""; again(); }, leave: back, changed: again, found });
}
const tile = (name, under, act) => html`<button class="place-tile" @click=${act}><b class="given">${name}</b><span>${under}</span></button>`;
function exploring() {
  const into = to => { at = to; if (at.body) measure(at.body); again(); };
  const all = bodies(), here = all.find(one => one.body.id === spots.on), found = at.body && all.find(one => one.body.id === at.body);
  const system = (places || []).find(one => one.id === at.system), planet = system && system.planets.find(one => one.id === at.planet);
  const up = () => at.body && planet.bodies.length > 1 ? into({ system: at.system, planet: at.planet }) : at.planet && system.planets.length > 1 ? into({ system: at.system }) : at.system ? into({}) : back();
  const path = !system ? html`<b class="asks">Which system?</b>` : html`<b class="given">${found ? found.body.name : planet ? planet.name : system.name}</b>${
    found || planet ? html`<span class="given">${[system.name, ...found && found.body !== planet.bodies[0] ? [planet.name] : []].join(" \u203a ")}</span>` : nothing}`;
  const head = html`<div class="place-head"><button @click=${up}>Back</button><div class="place-path">${path}</div><button class="main-one" @click=${() => explore("search")}>Search</button></div>`;
  if (!places || !places.length) return html`${head}${none(places ? "The game's places are not read yet: open the game once with the program on" : "Reading the places\u2026")}`;
  if (found) {
    const those = [...saved(found.body), ...known(found.body)].sort(inOrder);
    return html`${head}${those.length ? some(those, MOST) : none("Nothing here yet: save the first one")}`;
  }
  const count = many => many === 1 ? "1 place" : `${many} places`, sum = some => some.reduce((n, body) => n + body.places.length + saved(body).length, 0);
  const enter = (system, planet) => planet.bodies.length > 1 ? into({ system: system.id, planet: planet.id }) : into({ system: system.id, planet: planet.id, body: planet.bodies[0].id });
  const moons = many => many === 1 ? "and 1 moon" : `and ${many} moons`;
  return html`${head}<div class="place-tiles">${planet ? planet.bodies.map(body => tile(body.name, body.id === spots.on ? "You are here" : count(sum([body])), () => into({ ...at, body: body.id })))
    : system ? system.planets.map(one => tile(one.name, one.bodies.length > 1 ? moons(one.bodies.length - 1) : count(sum(one.bodies)), () => enter(system, one)))
    : [here ? tile(here.body.name, "You are here", () => into({ system: here.system.id, planet: here.planet.id, body: here.body.id })) : nothing,
      ...places.map(one => tile(one.name, count(sum(one.planets.flatMap(planet => planet.bodies))), () => one.planets.length > 1 ? into({ system: one.id }) : enter(one, one.planets[0])))]}</div>`;
}

/* ---- the page ---- */
const NOTHING = { note: "", busy: false, way: null, list: [], ask: null, on: "" };
function inList(one) {
  const fresh = stamp !== drawn;
  drawn = stamp;
  if (!doing) return list(spots);
  if (doing.what === "one") return details(one);
  if (doing.what === "where") return where(spots.ask);
  if (doing.what === "write") return keyboard(doing.entry, { ready: READY, done(name) { if (name.trim()) post({ do: "rename", id: doing.id, name }); back(); }, leave: back, changed: again });
  return !fresh ? noChange : doing.what === "search" ? searching() : exploring();  // there may be very many, and no state changes them
}
export function draw(next) {
  spots = next.spots || NOTHING;
  const one = doing && spots.list.find(spot => spot.id === doing.id);
  if (doing && (doing.what === "where" && !spots.ask || ["one", "write"].includes(doing.what) && !one)) doing = null;
  const page = $("spots"), is = what => !!doing && what.includes(doing.what);
  for (const [look, on] of [["speaks", spots.note && !doing], ["writing", is(["write", "search"])], ["looking", is(["explore"])]]) page.classList.toggle(look, !!on);
  render(html`<div class="wedge"></div><div class="head">Locations</div>${wayTo(spots, "way")}<div id="spot-list">${inList(one)}</div>
    <div id="spot-acts"><button class=${spots.busy ? "main-one busy" : "main-one"} @click=${() => { post({ do: "save" }); back(); }}>Save this location</button><button class=${spots.busy ? "busy" : ""} @click=${() => post({ do: "ask" })}>Update position</button></div>
    <div class="spot-says">${spots.note}</div>`, page);
}
