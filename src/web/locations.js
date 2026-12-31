"use strict";
/* LOCATIONS: the spots that one saves, and the way back to one of them (helpers.web.locations). On one side the arrow
   and how far it is, on the other the list, and two buttons. And the places of the game's files, to go to one of them:
   by system, planet and moon, or by writing its name. Loaded after the group, whose keys it writes with. */
(() => {
const READY = ["Base", "Mine", "Cave", "Loot", "Ambush", "Enemy base", "Ship", "Meeting point"];
const touch = (el, act) => { el.addEventListener("click", act); return el; };
const post = what => fetch("spots", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) })
  .then(answer => answer.json()).then(({ why }) => { if (why) note(why, 4000); return !why; }).catch(() => { note("Cannot reach the PC"); return false; });
const AT = document.querySelector("svg").namespaceURI;
const drawn = (name, what) => { const one = document.createElementNS(AT, name); for (const key in what) one.setAttribute(key, what[key]); return one; };
const own = name => /^Spot \d+$|^(near|about) |^\d[\d.,]* k?m from /.test(name) || READY.includes(name) ? "" : "given";  // a name that somebody wrote is not translated

/* ---- the way: an arrow that turns with the ship, and how far ---- */
function wayOf(box) {
  const dial = make("div", "", "dial"), face = drawn("svg", { viewBox: "-50 -50 100 100" }), arrow = drawn("path", { d: "M0-37 23 27 0 14-23 27z", class: "arrow" });
  face.append(drawn("circle", { r: 47, class: "rim" }), drawn("path", { d: "M0-49v9", class: "ahead" }), arrow);
  const inside = make("b", "", "inside");
  dial.append(face, inside);
  const words = make("div", "", "way-words"), name = make("b", "", "way-name"), far = make("div", "", "way-far num"), says = make("span", "", "way-says");
  words.append(name, far, says);
  box.append(dial, words);
  let turned = 0;
  return spots => {
    const way = spots.way, turn = way && way.turn;
    toggle(box, "none", !way);
    toggle(box, "arrives", way && way.tone === "here");
    toggle(box, "waits", way && way.tone === "wait");
    toggle(box, "lost", way && way.lost);
    toggle(dial, "blind", turn == null);
    toggle(dial, "straight", turn === 0);
    if (turn != null) {
      turned += ((turn - turned) % 360 + 540) % 360 - 180;  // the short way round
      arrow.style.transform = `rotate(${turned}deg)`;
    }
    say(inside, !way || turn != null ? "" : way.tone === "here" ? "\u2713" : way.heading || "?");
    say(name, way ? way.name : spots.list.length ? "Where to?" : "No location saved");
    name.className = "way-name " + (way ? own(way.name) : "");
    const [figure, unit] = way && way.far ? way.far.split(" ") : ["", ""];
    say(far, !way ? "" : way.tone === "here" ? "HERE" : figure, way && way.tone === "here" ? "" : unit);
    say(says, !way ? spots.list.length ? "Touch one of the list and the arrow takes you there." : "Save where you are, and the arrow brings you back whenever you want."
      : way.elsewhere ? `It is on ${way.planet}` : way.tone === "wait" && spots.ask && !spots.ask.known ? "Get the arrow on this planet first" : way.tone === "wait" ? "Touch Update position to know how far it is" : way.tone === "here" ? "You have arrived"
      : way.lost ? "Old figure: touch Update position" : way.old ? "Touch Update position: it has been a long way" : turn === 0 ? "Straight on" : turn != null ? `${Math.abs(turn)}\u00b0 to the ${turn > 0 ? "right" : "left"}`
      : spots.ask && !spots.ask.known ? "No arrow on this planet yet" : way.heading ? `Heading ${way.heading}` : way.since ? `Read ${way.since}` : "");
  };
}

/* ---- the page ---- */
const list = $("spot-list"), acts = $("spot-acts"), tellWay = wayOf($("way"));
const save = touch(make("button", "Save this location", "main-one"), () => { doing = null; post({ do: "save" }); again(); });
const ask = touch(make("button", "Update position"), () => post({ do: "ask" }));
const says = make("div", "", "spot-says");
acts.append(save, ask);
$("spots").append(says);
let last = null, doing = null, was = "", sure = null, fars = {};  // doing: null, or {what: "one" | "write" | "where" | "explore" | "search", id}
const again = () => { was = ""; if (last) showSpots(last); };
const back = () => { doing = null; sure = null; again(); };

/* Whose it is, and whether the others have it: the name of a pilot is not translated. */
const whose = one => one.by ? [make("i", "Shared by"), " ", make("i", one.by, "given")] : [make("i", one.group != null ? one.group ? "Shared with your group" : "Shared with everybody" : one.game ? "At hand" : "Saved by you")];

function row(one) {
  const line = make("div", "", "spot" + (one.chosen ? " chosen" : "")), words = make("button", "", "spot-words"), under = make("span");
  under.append(make("i", one.planet, "given"), " \u00b7 ", ...whose(one));
  words.append(make("b", one.name, own(one.name)), under);
  touch(words, () => post(one.chosen ? { do: "stop" } : { do: "go", id: one.id }));
  line.append(words, fars[one.id] = make("em", one.far, "spot-far"), touch(make("button", "\u22ef", "spot-more"), () => { doing = { what: "one", id: one.id }; sure = null; again(); }));
  return line;
}
function details(one) {
  const box = make("div", "", "spot-one"), buttons = make("div", "", "spot-buttons");
  buttons.append(
    touch(make("button", one.chosen ? "Stop following" : "Take me there", "main-one"), () => { post(one.chosen ? { do: "stop" } : { do: "go", id: one.id }); back(); }),
    ...one.by ? [] : [touch(make("button", one.group == null ? "Share" : "Stop sharing"), () => { post({ do: "share", id: one.id }); back(); })],
    ...one.game || one.by ? [] : [touch(make("button", "Rename"), () => { doing = { what: "write", id: one.id, entry: { title: "Name", value: "", most: 40, secret: false, does: "Save", small: false, seen: true } }; again(); })],
    touch(make("button", sure === one.id ? "Sure?" : one.by ? "Hide" : one.game ? "Off my list" : "Delete", sure === one.id ? "sure" : ""), () => { if (sure === one.id) { post({ do: "forget", id: one.id }); back(); } else { sure = one.id; again(); } }),
    touch(make("button", "Back"), back));
  box.append(make("b", one.name, own(one.name)), make("span", one.planet, "given"), buttons);
  return box;
}
function where(asked) {
  const box = make("div", "", "spot-ask");
  box.append(make("p", asked.known === "taught" ? "It was made exact by itself, with the place that the game says. If you had landed at another, touch it." : asked.known ? "On this planet the arrow may be up to 3 km off. If you had landed at one of these when you updated, touch it and it will be exact." : asked.places.length ? "Where were you when you saved or updated? Touch it, and there will be an arrow on this planet." : "Land at a place with a name, touch Update position, and look here again."));
  for (const [number, name] of asked.places) box.append(touch(make("button", name, "given"), async () => { if (await post({ do: "here", id: number })) back(); }));
  box.append(touch(make("button", "Back", "quiet"), back));
  return box;
}
/* ---- the places of the game: a system, a planet with its moons, one of them, and the place ---- */
const MOST = 150;
let places = null, asked = false, aways = {}, awaysOf = "", at = {};  // at: {system, planet, body}, as far as one has gone in
const fetched = what => fetch("places", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) }).then(answer => answer.ok ? answer.json() : null).catch(() => null);
async function explore(what) {
  doing = { what, entry: { title: "Name of the place", value: "", most: 40, secret: false, does: "Search", small: false, seen: true } };
  again();
  if (asked) return;
  asked = true;
  const found = await fetched({});
  asked = false;
  if (!found) return note("Cannot reach the PC");
  places = found.systems;
  again();
  if (what === "search" && last.spots.on) measure(last.spots.on);
}
async function measure(body) {
  if (awaysOf !== body) aways = {};
  awaysOf = body;
  const found = await fetched({ body });
  if (found && awaysOf === body) { aways = found.far || {}; again(); }
}
const bodies = () => (places || []).flatMap(system => system.planets.flatMap(planet => planet.bodies.map(body => ({ system, planet, body }))));
const plain = text => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
const inWords = text => window.translated ? window.translated(text) : text;  // as the page shows it
const metres = far => far ? parseFloat(far.replace(/,/g, "")) * (/ km$/.test(far) ? 1000 : 1) : Infinity;
const saved = body => last.spots.list.filter(spot => spot.body === body.id && !spot.game).map(spot => ({ spot: spot.id, name: spot.name, kind: spot.by ? "Shared" : "Saved by you", area: spot.by, body, far: spot.far }));
const known = body => body.places.map(([number, name, kind, area, english]) => ({ number, name, kind, area, english, body, far: awaysOf === body.id ? aways[number] || "" : "" }));
const inOrder = (a, b) => (b.spot != null) - (a.spot != null) || (metres(a.far) - metres(b.far) || 0) || a.name.localeCompare(b.name, undefined, { numeric: true });
function placeRow(one, whole) {
  const line = make("div", "", "spot"), words = make("button", "", "spot-words"), under = make("span");
  if (whole) under.append(make("i", one.body.name, "given"), " \u00b7 ");
  under.append(make("i", one.kind));
  if (one.area) under.append(" \u00b7 ", make("i", one.area, "given"));
  words.append(make("b", one.name, one.spot != null ? own(one.name) : "given"), under);
  touch(words, async () => {
    const went = await post(one.spot != null ? { do: "go", id: one.spot } : { do: "to", id: one.number, name: one.name });
    if (went) back(); else if (one.spot == null) explore(doing.what);
  });
  line.append(words, make("em", one.far, "spot-far"));
  return line;
}
function find(text) {
  const words = plain(text).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const here = last.spots.on, out = [];
  for (const { body } of bodies()) for (const one of [...saved(body), ...known(body)]) {
    const name = plain(`${one.name} ${one.english || ""}`), all = `${name} ${plain(body.name)} ${plain(one.area)} ${plain(one.kind)} ${plain(inWords(one.kind))}`;
    if (!words.every(word => all.includes(word))) continue;
    out.push([(name.startsWith(words[0]) ? 0 : name.includes(" " + words[0]) ? 1 : name.includes(words[0]) ? 2 : 3) + (body.id === here ? 0 : .5), one]);
  }
  return out.sort((a, b) => a[0] - b[0] || inOrder(a[1], b[1])).map(([, one]) => one);
}
const more = (rows, all) => all > rows.length ? [...rows, make("p", `${all - rows.length} more: write a part of the name`, "spot-none")] : rows;
function searching() {
  const entry = doing.entry, found = entry.found = make("div", "", "finds" + (entry.done || !SCREEN ? "" : " short"));
  let shown = null;
  entry.typing = text => {
    if (text === shown) return;
    shown = text;
    const those = find(text);
    found.replaceChildren(...those.length ? (entry.done || !SCREEN ? more : rows => rows)(those.slice(0, entry.done || !SCREEN ? MOST : 4).map(one => placeRow(one, true)), those.length)
      : [make("p", !places ? "Reading the places\u2026" : text.trim() ? "No place with that name" : "Jumptown, Shubin, 056\u2026", "spot-none")]);
  };
  const box = groupKit.writer([], entry, () => { entry.done = true; again(); }, back);
  entry.typing(entry.value);
  if (entry.done && SCREEN) {  // the keys leave their room to what was found, until the name is touched
    box.querySelector(".keys").remove();
    touch(box.querySelector(".typed b"), () => { entry.done = false; again(); });
  }
  return box;
}
function tile(name, under, act, given = true) {
  const button = make("button", "", "place-tile");
  button.append(make("b", name, given ? "given" : ""), make("span", under));
  return touch(button, act);
}
function exploring() {
  const into = to => { at = to; if (at.body) measure(at.body); again(); };
  const all = bodies(), here = all.find(one => one.body.id === last.spots.on), now = at.body && all.find(one => one.body.id === at.body);
  const system = (places || []).find(one => one.id === at.system), planet = system && system.planets.find(one => one.id === at.planet);
  const head = make("div", "", "place-head"), path = make("div", "", "place-path");
  const up = () => at.body && planet.bodies.length > 1 ? into({ system: at.system, planet: at.planet }) : at.planet && system.planets.length > 1 ? into({ system: at.system }) : at.system ? into({}) : back();
  path.append(make("b", now ? now.body.name : planet ? planet.name : system ? system.name : "", "given"));
  if (now || planet) path.append(make("span", [system.name, ...now && now.body !== planet.bodies[0] ? [planet.name] : []].join(" \u203a "), "given"));
  if (!system) path.replaceChildren(make("b", "Which system?", "asks"));
  head.append(touch(make("button", "Back"), up), path, touch(make("button", "Search", "main-one"), () => explore("search")));
  if (!places || !places.length) return [head, make("p", places ? "The game's places are not read yet: open the game once with the program on" : "Reading the places\u2026", "spot-none")];
  const count = many => many === 1 ? "1 place" : `${many} places`, sum = some => some.reduce((n, body) => n + body.places.length + saved(body).length, 0);
  if (now) {
    const those = [...saved(now.body), ...known(now.body)].sort(inOrder);
    return [head, ...those.length ? more(those.slice(0, MOST).map(one => placeRow(one)), those.length) : [make("p", "Nothing here yet: save the first one", "spot-none")]];
  }
  const tiles = make("div", "", "place-tiles");
  const enter = (system, planet) => planet.bodies.length > 1 ? into({ system: system.id, planet: planet.id }) : into({ system: system.id, planet: planet.id, body: planet.bodies[0].id });
  if (planet) tiles.append(...planet.bodies.map(body => tile(body.name, body.id === last.spots.on ? "You are here" : count(sum([body])), () => into({ ...at, body: body.id }))));
  else if (system) tiles.append(...system.planets.map(one => tile(one.name, one.bodies.length > 1 ? one.bodies.length === 2 ? "and 1 moon" : `and ${one.bodies.length - 1} moons` : count(sum(one.bodies)), () => enter(system, one))));
  else {
    if (here) tiles.append(tile(here.body.name, "You are here", () => into({ system: here.system.id, planet: here.planet.id, body: here.body.id })));
    tiles.append(...places.map(one => tile(one.name, count(sum(one.planets.flatMap(planet => planet.bodies))), () => one.planets.length > 1 ? into({ system: one.id }) : enter(one, one.planets[0]))));
  }
  return [head, tiles];
}
function opening() {
  const box = make("div", "", "place-open");
  box.append(touch(make("button", "Explore places"), () => { at = {}; explore("explore"); }), touch(make("button", "Search"), () => explore("search")));
  return box;
}
function showSpots(next) {
  last = next;
  const spots = next.spots;
  tellWay(spots);
  say(says, spots.note);
  toggle($("spots"), "speaks", spots.note && !doing);
  toggle(save, "busy", spots.busy);
  toggle(ask, "busy", spots.busy);
  const one = doing && spots.list.find(spot => spot.id === doing.id);
  const looks = doing && ["explore", "search"].includes(doing.what);
  if (doing && !looks && (doing.what === "where" ? !spots.ask : !one)) doing = null;
  const key = JSON.stringify([doing && [doing.what, doing.id], sure, looks || doing && doing.what === "write" ? 0 : [spots.list.map(({ far, ...rest }) => rest), spots.ask, spots.way && spots.way.id === 0 && [spots.way.name, spots.way.tone === "here"], spots.way && spots.way.route]]);
  for (const { id, far } of spots.list) if (fars[id]) say(fars[id], far);  // in its place: a finger may be on the row
  if (key === was) return;
  was = key;
  fars = {};
  toggle($("spots"), "writing", doing && (doing.what === "write" || doing.what === "search"));
  toggle($("spots"), "looking", doing && doing.what === "explore");
  if (looks) list.replaceChildren(...doing.what === "search" ? [searching()] : exploring());
  else if (doing && doing.what === "write") {
    const written = name => { if (name.trim()) post({ do: "rename", id: doing.id, name }); back(); };
    list.replaceChildren(groupKit.writer(READY, doing.entry, written, back));
  } else if (doing && doing.what === "one") list.replaceChildren(details(one));
  else if (doing) list.replaceChildren(where(spots.ask));
  else {
    const top = list.scrollTop;
    const aim = spots.way && spots.way.id === 0 ? spots.way : null, goes = [];
    if (aim) {
      const line = make("div", "", "spot chosen"), words = make("button", "", "spot-words"), under = make("span");
      under.append(make("i", aim.planet, "given"), " \u00b7 ", make("i", aim.tone === "here" ? "You have arrived" : "You are going there"));
      words.append(make("b", aim.name, "given"), under);
      line.append(touch(words, () => post({ do: "stop" })), touch(make("button", "\u2715", "spot-more"), () => post({ do: "stop" })));
      goes.push(line);
    }
    const route = spots.way && spots.way.route;
    if (route) {
      const box = make("div", "", "route"), jump = make("p"), fly = make("p");
      jump.append(make("b", "1"), make("span", route.direct ? "It has a jump point: jump to" : "Jump to"), " ", make("strong", route.name, "given"));
      fly.append(make("b", "2"), make("span", "Touch Update position near the ground, and fly"), " ", make("strong", route.far, "spot-far"), ...route.heading ? [" ", make("span", `heading ${route.heading}`)] : []);
      box.append(jump, ...route.direct ? [] : [fly]);
      goes.push(box);
    }
    list.replaceChildren(opening(), ...goes, ...spots.list.length ? [make("p", "Saved locations", "spot-title")] : [], ...spots.ask ? [touch(make("button", spots.ask.known === "taught" ? "Not made exact at the right place?" : spots.ask.known ? "Make the arrow exact here" : "Get the arrow on this planet", "spot-hint"), () => { doing = { what: "where" }; again(); })] : [], ...spots.list.map(row));
    list.scrollTop = top;
  }
}
window.showSpots = showSpots;
window.wayOf = wayOf;  // for My panel
})();
