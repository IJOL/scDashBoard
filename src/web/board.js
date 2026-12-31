/* The group on a monitor or a large tablet (.desk). Everybody in a list, a line each; and of the squad that one chooses, a
   card each with all that is known. PVE tells what each one is at, and PVP how they are holding up, as on the overlay, and with
   the same switch; Technical is of this page alone: on which server each one is, what they are doing and when they were heard. Oneself is apart, with what the page of a phone says, and never among the others. Under the group, the map
   with what room is left; and what is said (user, 2026-12-29). */
import { kit } from "./group.js";
import { figuresIn, instruments, ringOf, several } from "./instruments.js";
import { $, LINKS, NONE, SCREEN, body, climbing, clock, dress, make, nearness, note, percent, said, say, state, svg, thousands, toggle } from "./panel.js";

const board = $("board"), acts = $("board-acts"), mine = $("mine"), talk = $("talk"), map = $("board-map");
const GAP = 8, HEAD = 34, LINE = [30, 50], CARD_W = 250, CARD_H = [150, 268], MAP_LEAST = 150;  // between two; a squad's title; a line's height; a card's least width, and its height; what a map needs
const COLOURS = ["#6b777f", "#5aa9ff", "#5ccf8a", "#b594ff", "#43d3c8", "#ff8fc7", "#d8c38a"];  // of no squad and of each one: here and on the map
const cards = new Map(), rows = new Map(), heads = new Map(), picked = new Set();
let last = null, laid = "", chosen = "all", mode = "pve", technical = false;
try { technical = sessionStorage.getItem("technical") === "yes"; } catch { /* a private window */ }

const post = (where, what) => fetch(where, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) })
  .then(answer => answer.json()).then(({ why }) => { if (why) note(why, 4000); return !why; }).catch(() => { note("Cannot reach the PC"); return false; });
const touch = (el, act) => { el.addEventListener("click", act); return el; };
const look = (value, low, critical) => value == null ? "" : value < critical ? "critical" : value < low ? "low" : "";
function dressed(el, name) { for (const one of ["low", "critical"]) toggle(el, one, one === name); }

/* Somebody's body, full up to their health: the drawings of the page of the pilot, when they have come. */
function standing() {
  const el = make("div", "", "standing"), dim = make("div", "", "pieces"), alive = make("div", "", "pieces alive");
  el.append(dim, alive);
  return { el, tell(health) {
    const drawn = $("alive");
    if (dim.children.length !== drawn.children.length) for (const one of [dim, alive]) one.replaceChildren(...[...drawn.children].map(piece => piece.cloneNode()));
    alive.style.clipPath = `inset(${100 - (health ?? 0)}% 0 0 0)`;
    dressed(alive, look(health, 50, 25));
  } };
}
const maskOf = art => art && state && state.art ? `url("art/ship/${encodeURIComponent(art)}?${encodeURIComponent(state.art.build)}") center / contain no-repeat` : "";

/* One pilot. It stays the same element while they are there: what changes is told to it. */
function card(name) {
  const el = make("div", "", "slot"), inside = make("div", "", "card"), top = make("div", "", "card-top"), who = make("b", name, "given"), doing = make("i"), middle = make("div", "", "card-mid"), drawing = make("div", "", "card-drawing");
  const ring = ringOf(), person = standing(), side = make("div", "", "card-side"), figure = make("div", "", "card-figure"), number = make("strong"), what = make("small"), bar = make("u", "", "card-bar"), full = make("i");
  const dials = make("div"), lights = make("div", "", "card-lights"), where = make("div", "", "card-where"), ship = make("span"), place = make("span", "", "given"), far = make("em"), work = make("div", "", "card-work"), title = make("b", "", "given"), goal = make("span", "", "given");
  figure.append(number, what);
  bar.append(full);
  side.append(figure, bar, dials, lights);
  drawing.append(ring.el, person.el);
  middle.append(drawing, side);
  top.append(who, doing);
  where.append(ship, place, far);
  work.append(title, goal);
  inside.append(top, middle, where, work);
  el.append(inside);
  touch(el, () => pick(name));
  const facts = figuresIn(dials);
  const warnings = several(lights, () => make("i"), (one, [word, bad]) => { say(one, word); toggle(one, "red", bad); });
  return { el, tell(pilot) {
    const value = pilot.hull ?? pilot.health, inShip = pilot.hull != null, away = value == null || !kit.here(pilot), state_ = pilot.aimed && pilot.state === "flying" ? "Targeted" : kit.what(pilot);
    inside.className = `card ${pilot.trouble} ${mode}`;
    for (const [name, on] of [["away", away && mode !== "tech"], ["aimed", pilot.aimed], ["picked", picked.has(pilot.name)], ["on-foot", !inShip], ["nobody", value == null]]) toggle(inside, name, on);
    el.style.setProperty("--squad", COLOURS[pilot.wing] || COLOURS[0]);
    say(doing, !kit.here(pilot) ? "Another server" : kit.breath(pilot) || (pilot.state === "flying" && !pilot.aimed && pilot.mode ? pilot.mode : state_));
    toggle(doing, "bad", pilot.state === "missile" || pilot.state === "down" || pilot.state === "disabled" || kit.breathing(pilot) === "bad");
    toggle(doing, "careful", pilot.aimed && pilot.state === "flying" || kit.breathing(pilot) === "careful");
    say(number, value == null ? "" : String(value));
    say(what, value == null ? "" : inShip ? "% Hull" : "% Health");
    dressed(figure, look(value, 50, 25));
    dressed(bar, look(value, 50, 25));
    full.style.width = (value ?? 0) + "%";
    if (inShip) ring.tell(faces(pilot), maskOf(pilot.art), pilot.hull, mode === "pvp" ? pilot.hit ?? null : null);
    else person.tell(pilot.health);
    facts(mode === "tech" ? [["Server", pilot.shard || NONE, elsewhere(pilot) ? "low" : ""], ["Heard", ago(pilot), late(pilot)], ["Game", pilot.game || NONE], ["Mode", pilot.mode || NONE], ["Health", percent(pilot.health), look(pilot.health, 50, 25)]]
      : !inShip ? kit.body(pilot) : [["Speed", pilot.speed == null ? NONE : String(pilot.speed)], ["Boost", percent(pilot.boost), pilot.boost != null && pilot.boost < 35 ? "low" : ""], ["Decoys", pilot.decoys == null ? NONE : String(pilot.decoys), look(pilot.decoys, 9, 1)],
        ["Noise", pilot.noise == null ? NONE : String(pilot.noise), look(pilot.noise, 2, 0)], ["Shields", !faces(pilot).length ? "Off" : percent(Math.round(pilot.shields.reduce((sum, face) => sum + face, 0) / pilot.shields.length))], ["Health", percent(pilot.health), look(pilot.health, 50, 25)]]);
    warnings([...pilot.crimes ? [[`Wanted, ${pilot.crimes}`, false]] : [], ...pilot.lights.map(([light, bad]) => [kit.LIGHTS[light] || light, bad])]);
    say(ship, value == null ? "" : pilot.ship);
    say(place, pilot.place);
    say(far, pilot.far || "");
    say(title, pilot.mission ? pilot.mission[0] : "");
    say(goal, pilot.mission ? pilot.mission[1] : "");
    toggle(work, "none", mode !== "pve" || !pilot.mission);
    toggle(dials, "none", mode === "pve" && inShip);
    toggle(lights, "none", mode === "tech" || mode === "pve" && pilot.trouble !== "critical");
  } };
}

/* One pilot in the list: who, what they are in or doing, and how much they have left. PVE: their contract, and where they are.
   PVP: where, their shields, how they fly, what they have to throw and what is failing. Technical: the server, the mode of the
   game, where, and how long ago they were heard. */
const FIGURES = [["m/s", pilot => pilot.speed], ["Boost", pilot => pilot.boost, value => value < 35 ? "low" : ""], ["Decoys", pilot => pilot.decoys, value => look(value, 9, 1)]];
const ICON = { pwr: "power", thr: "engines", shld: "shields", wpn: "weapons", qdrv: "quantum" };  // of the warning lights that have one; the coolers go with their name
const SHORT = { missile: "Missile" };  // where there is little room
const LATE_S = 25;  // an app that has nothing new says so each 20 s
const elsewhere = pilot => !!pilot.shard && !!last.shard && pilot.shard !== last.shard, ago = pilot => pilot.heard == null ? NONE : `${pilot.heard} s`, late = pilot => pilot.heard > LATE_S ? "low" : "";
function row(name) {
  const el = make("div", "", "row"), who = make("b", name, "given"), doing = make("i"), work = make("span", "", "row-work given"), shard = make("span", "", "row-shard given"), game = make("span", "", "given"), where = make("span", "", "row-where given"), far = make("em"), shield = shieldOf(), alarms = make("span", "", "row-alarms"), heard = make("em"), number = make("strong");
  const figures = FIGURES.map(([title]) => { const one = make("span", "", "row-figure"); one.append(make("small", title), make("b")); return one; });
  const cells = { pve: [work, where, far], pvp: [where, shield.el, ...figures, alarms], tech: [shard, game, where, heard] };
  el.append(who, doing, work, shard, game, where, far, shield.el, ...figures, alarms, heard, number);
  touch(el, () => pick(name));
  const warnings = several(alarms, () => make("i"), (one, [light, bad]) => {
    if (one.dataset.light !== light) { one.dataset.light = light; if (ICON[light]) one.innerHTML = svg(ICON[light], 18); else one.textContent = kit.LIGHTS[light] || light; dress(one); }
    toggle(one, "red", bad);
  });
  return { el, tell(pilot) {
    const value = pilot.hull ?? pilot.health, inShip = pilot.hull != null, breath = kit.breath(pilot), quiet = pilot.state === "flying" && !breath && kit.here(pilot), pvp = mode === "pvp", tech = mode === "tech";
    el.className = `row ${pilot.trouble} ${mode}`;
    for (const one of new Set(Object.values(cells).flat())) toggle(one, "none", !cells[mode].includes(one) || pvp && !inShip && one !== where);
    toggle(el, "away", !tech && (value == null || !kit.here(pilot)));
    toggle(el, "picked", picked.has(pilot.name));
    el.style.setProperty("--squad", COLOURS[pilot.wing] || COLOURS[0]);
    const named = quiet && !tech && !(pvp && pilot.aimed);
    say(doing, tech ? kit.what(pilot) : !kit.here(pilot) ? "Another server" : breath ? breath.replace("Oxygen", "O2") : named ? (pvp && pilot.mode === "NAV" ? "NAV " : "") + pilot.ship : quiet ? "Targeted" : SHORT[pilot.state] || kit.brief(pilot));
    doing.className = named ? "given" : quiet && pvp ? "careful" : ["missile", "down", "disabled"].includes(pilot.state) ? "bad" : kit.breathing(pilot);
    say(number, value == null ? "" : String(value));
    dressed(number, look(value, 50, 25));
    say(where, pilot.place);
    if (mode === "pve") {
      say(work, pilot.mission ? pilot.mission[1] || pilot.mission[0] : "");
      say(far, pilot.far || "");
    } else if (tech) {
      say(shard, pilot.shard || NONE);
      toggle(shard, "careful", elsewhere(pilot));
      say(game, pilot.game || NONE);
      say(heard, ago(pilot));
      dressed(heard, late(pilot));
    } else if (inShip) {
      shield.tell(faces(pilot));
      figures.forEach((one, index) => {
        const [, get, how] = FIGURES[index], figure = get(pilot);
        say(one.lastChild, figure == null ? NONE : String(figure));
        dressed(one, figure != null && how ? how(figure) : "");
      });
      warnings(pilot.lights);
    }
  } };
}
/* The four sides of a shield, small. */
const SIDES = ["M9 4h18", "M9 32h18", "M4 9v18", "M32 9v18"];
function shieldOf() {
  const space = document.querySelector("svg").namespaceURI, el = document.createElementNS(space, "svg"), sides = SIDES.map(path => { const one = document.createElementNS(space, "path"); one.setAttribute("d", path); el.append(one); return one; });
  el.setAttribute("viewBox", "0 0 36 36");
  el.classList.add("row-shield");
  return { el, tell(those) {
    el.style.visibility = those ? "" : "hidden";
    if (those) sides.forEach((side, index) => { const face = those.length === 1 ? those[0] : those[index]; side.setAttribute("class", face == null ? "off" : face < 5 ? "gone" : face < 50 ? "low" : ""); side.style.opacity = face == null || face < 5 ? 1 : .4 + face / 166; });
  } };
}
/* A ship's shields; none in NAV and in a jump, where the game takes their power: nobody has shot them down. */
const faces = pilot => ["NAV", "QT"].includes(pilot.mode) && !pilot.shields.some(Boolean) ? [] : pilot.shields;
function pick(name) { if (!picked.delete(name)) picked.add(name); show(last, chosen); }

/* A squad's title: its name, which opens it, how many they are, and how their ships are doing. */
function head(wing) {
  const el = make("div", "", "squad"), name = make("b"), count = make("small"), yours = make("em", "Your squad"), how = make("span"), pencil = make("button", "Rename");
  el.style.setProperty("--squad", COLOURS[wing]);
  el.append(name, count, yours, how, pencil);
  touch(name, () => kit.choose(chosen === wing ? "all" : wing));
  touch(pencil, () => kit.write(kit.nameOf(wing), last.wings[wing - 1] || "", 14, false, text => kit.send({ wing, name: text })));
  return { el, tell(those) {
    say(name, kit.nameOf(wing));
    name.className = kit.given(wing);
    say(count, String(those.length));
    toggle(yours, "none", !wing || wing !== last.wing);
    const flying = those.filter(one => one.hull != null && kit.here(one)), hull = flying.length ? Math.round(flying.reduce((sum, one) => sum + one.hull, 0) / flying.length) : null;
    const together = those.filter(one => one.shard && one.shard === last.shard).length;
    say(how, mode === "tech" ? last.shard ? `${together} of ${those.length} on your server` : "" : hull == null ? "" : `Hull ${hull} %`);
    dressed(how, mode === "tech" ? together < those.length ? "low" : "" : look(hull, 50, 25));
    toggle(pencil, "none", !wing || !last.leads);
  } };
}

/* Where each thing goes. The list has a column, or two when they are many, with whole squads in each; a squad's cards, as
   many columns as leave them wide enough. What is left under them is the map's. */
const place = (el, x, y, width, height) => { el.style.transform = `translate(${x}px,${y}px)`; el.style.width = width + "px"; el.style.height = height + "px"; };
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
function lay(squads) {
  const w = board.parentElement.clientWidth - 378, h = $("group").clientHeight - 68 - (picked.size ? 60 : 0), titled = squads.some(([wing]) => wing) || chosen !== "all";
  const key = JSON.stringify([w, h, chosen, titled, squads.map(([wing, those]) => [wing, those.map(one => one.name)])]);
  if (key === laid || w <= 0) return;
  laid = key;
  const over = titled ? HEAD : 0, pilots = squads.reduce((sum, [, those]) => sum + those.length, 0);
  let used = 0;
  if (chosen === "all") {
    const many = pilots > 7 ? pilots > 44 ? 3 : 2 : 1, columns = columnsOf(squads, many), wide = (w - 18 * (many - 1)) / many;
    const tallest = Math.max(...columns.map(those => those.reduce((sum, [, one]) => sum + one.length, 0))), titles = Math.max(...columns.map(those => those.length)), high = Math.max(LINE[0], Math.min(LINE[1], (h * .62 - titles * (over + GAP)) / Math.max(1, tallest)));
    columns.forEach((those, column) => {
      let y = 0;
      for (const [wing, pilots_] of those) {
        place(heads.get(wing).el, column * (wide + 18), y, wide, over);
        y += over;
        for (const one of pilots_) { place(rows.get(one.name).el, column * (wide + 18), y, wide, high - 3); y += high; }
        y += GAP;
      }
      used = Math.max(used, y);
    });
  } else {
    const columns = Math.max(1, Math.min(pilots <= 4 ? pilots : pilots <= 6 ? 3 : pilots <= 8 ? 4 : 9, Math.floor((w + GAP) / (CARD_W + GAP)))), lines = Math.ceil(pilots / columns), wide = Math.min(460, (w - GAP * (columns - 1)) / columns);
    const high = Math.max(CARD_H[0], Math.min(CARD_H[1], (h - over - GAP * (lines - 1)) / lines));
    for (const [wing, those] of squads) {
      place(heads.get(wing).el, 0, 0, w, over);
      those.forEach((one, n) => place(cards.get(one.name).el, n % columns * (wide + GAP), over + Math.floor(n / columns) * (high + GAP), wide, high));
    }
    used = over + lines * (high + GAP);
  }
  for (const made of heads.values()) toggle(made.el, "none", !titled);
  const left = h - used, room = left >= MAP_LEAST;
  board.style.height = (room ? used : h) + "px";
  map.style.top = 58 + used + GAP / 2 + "px";
  toggle(map, "none", !room);
}

/* What can be done with whoever is picked. */
function tellActs(all) {
  for (const name of picked) if (!all.some(one => one.name === name)) picked.delete(name);
  const one = picked.size === 1 ? all.find(other => picked.has(other.name)) : null, there = one && one.there, key = JSON.stringify([[...picked], last.leads, last.wings, there, state && state.meet]);
  toggle($("group"), "acting", picked.size);
  if (said.get(acts) === key) return;
  said.set(acts, key);
  const put = (text, act, cls = "") => touch(make("button", text, cls), act), done = () => { picked.clear(); show(last, chosen); };
  const to = wing => { const button = put(kit.nameOf(wing), () => { kit.send({ who: [...picked], wing }); done(); }, kit.given(wing)); button.style.setProperty("--squad", COLOURS[wing]); button.classList.add("to"); return button; };
  acts.replaceChildren(make("b", one ? one.name : `${picked.size} pilots`, one ? "given" : ""), ...last.leads ? [make("span", "To"), ...[1, 2, 3, 4, 5, 6, 0].map(to)] : [],
    ...there ? [put("Meet there", () => { post("meet", { who: one.name }); done(); })] : [], ...one ? [put("Write", () => { const name = one.name; done(); write(`@${name} `); })] : [], put("Close", done, "quiet"));
}

/* PVE or PVP, the overlay's own switch, so it changes there too; or the technical one, which the overlay has not. */
const modes = [["pve", "PVE"], ["pvp", "PVP"], ["tech", "Technical"]].map(([which, name]) => {
  const button = make("button", name);
  $("board-mode").append(button);
  touch(button, () => {
    technical = which === "tech";
    try { sessionStorage.setItem("technical", technical ? "yes" : "no"); } catch { /* a private window */ }
    if (!technical && state && state.mode !== which) post("mode", { mode: which });
    show(last, chosen);
  });
  return [which, button];
});

/* Oneself, apart from the others: what the first page of a phone says, with the hull before all. */
const own = { ring: ringOf(), person: standing(), title: make("div", "", "mine-title"), figure: make("div", "", "mine-figure"), bar: make("u", "", "card-bar"), full: make("i"), second: make("div", "", "mine-second"), name: make("div", "", "mine-name"), note: make("div", "", "mine-note"), me: make("div", "", "mine-me"), lit: make("div", "", "mine-lit"), dials: make("div", "", "mine-dials") };
own.bar.append(own.full);
own.second.append(make("small"), make("b"), make("i"));
own.me.append(make("b", "", "given"), make("span", "", "given"));
mine.append(own.me, own.title, own.figure, own.bar, own.ring.el, own.person.el, own.second, own.lit, own.dials, own.name, own.note);
const tellLit = several(own.lit, () => { const one = make("span"); one.append(make("u"), make("b")); return one; }, (one, [word, how]) => { say(one.lastChild, word); one.className = how; }), tellDials = figuresIn(own.dials);
function tellMine(next) {
  const { ship, foot } = next, value = ship ? ship.hull : foot ? foot.health : null, words = next.where ? null : next.link === "live" ? ["Nobody in the game", "A menu, or it is loading"] : LINKS[next.link] || LINKS.no_game, on = value => value ? "on" : "";
  toggle(mine, "nobody", !next.where);
  say(own.me.firstChild, last.me);
  say(own.me.lastChild, last.shard);  // the server where one is, by one's name (user, 2026-12-29)
  toggle(mine, "on-foot", !ship);
  say(own.title, words ? words[0] : ship ? "Hull" : "Health");
  say(own.figure, words ? "" : value == null ? NONE : String(value), value == null ? "" : "%");
  for (const el of [own.figure, own.bar]) dressed(el, look(value, 50, 25));
  own.full.style.width = (value ?? 0) + "%";
  say(own.note, words ? words[1] : "");
  if (words) return;
  const [title, second, under] = own.second.children;
  if (ship) {
    const off = next.more.systems.some(([system, lit]) => system === "shields" && !lit), jump = ship.jump, far = ship.altitude != null && ship.altitude >= 1e4;
    own.ring.tell(off || !next.more.shields ? [] : next.more.shields.faces, body.classList.contains("has-ship") ? $("flown").style.mask : "", ship.hull, null);
    say(title, jump ? "Arrives in" : ship.sea ? "Over the sea" : "Altitude");
    if (jump) say(second, jump.eta == null ? NONE : clock(Math.max(0, jump.eta)));
    else say(second, ship.altitude == null ? NONE : far ? (ship.altitude / 1e3).toFixed(1) : thousands(Math.max(0, ship.altitude)), ship.altitude == null ? "" : far ? "km" : "m");
    dressed(second, jump ? "" : nearness(ship));
    say(under, jump ? jump.to || "" : ship.altitude == null ? "" : climbing(ship));
    under.className = jump ? "given" : "";
    tellLit([["SCM", on(ship.mode === "SCM")], ["NAV", ship.mode === "NAV" ? ship.spooling ? "minor" : "on" : ""], ["Lights", on(ship.on.lights)], ["Gear", ship.moving.includes("gear") ? "minor" : on(ship.on.gear)]]);
    tellDials([["Hydrogen", percent(ship.h2), look(ship.h2, 20, 5)], ["Quantum", percent(ship.quantum), look(ship.quantum, 20, 5)], ["Decoys", ship.decoys == null ? NONE : String(ship.decoys), look(ship.decoys, 6, 1)], ["Noise", ship.noise == null ? NONE : String(ship.noise), look(ship.noise, 2, 0)]]);
  } else {
    own.person.tell(foot.health);
    say(title, "Oxygen");
    say(second, foot.oxygen == null ? NONE : String(foot.oxygen), foot.oxygen == null ? "" : "%");
    dressed(second, look(foot.oxygen, 50, 25));
    say(under, foot.ceiling != null && foot.ceiling < 100 ? `Max ${foot.ceiling} %` : "");
    tellLit([[foot.breathable === false ? "No air" : "Breathable", foot.breathable === false ? "minor" : on(foot.breathable)], [foot.armistice ? "Armistice" : "Not safe", on(foot.armistice)], [foot.crimes ? `Wanted, ${foot.crimes}` : "No crimes", foot.crimes ? "major" : ""], ["Helmet", on(foot.helmet && foot.helmet.on)]]);
    tellDials([["Food", percent(foot.food), look(foot.food, 16, 6)], ["Drink", percent(foot.drink), look(foot.drink, 16, 6)], ["Heart", foot.heart == null ? NONE : String(foot.heart)], ["Outside", foot.outside == null ? NONE : foot.outside + " \u00b0C"]]);
  }
  const server = next.more.server;
  toggle(mine, "tech", mode === "tech");
  if (mode === "tech") tellDials([["Ping", server && server.ping != null ? `${server.ping} ms` : NONE, server && server.ping > 160 ? "low" : ""], ["Server FPS", server && server.server_fps != null ? String(server.server_fps) : NONE, server ? look(server.server_fps, 20, 10) : ""], ["FPS", server && server.fps != null ? String(server.fps) : NONE, server ? look(server.fps, 40, 25) : ""], ["Frame", server && server.frame != null ? `${server.frame} ms` : NONE]]);
  own.name.replaceChildren(make("b", ship ? ship.name || "Ship" : foot.eva ? "EVA" : foot.seated ? "Seated" : "On foot"), make("span", next.place || "", "given"));
}

/* What is said in the group, and a line to answer. */
const lines = make("div", "", "talk-lines"), field = make("input"), form = make("div", "", "talk-form"), sayIt = make("button", "Send");
field.maxLength = 200;
field.placeholder = "Write to the group";
form.append(field, sayIt);
talk.append(lines, form);
function write(text = "") {
  if (SCREEN) return kit.write("Write to the group", text, 200, false, words => { if (words) post("say", { text: words, group: last.name }); }, "Send");
  field.value = text;
  field.focus();
}
async function send() {
  const text = field.value.trim();
  if (text && await post("say", { text, group: last.name })) field.value = "";
}
touch(sayIt, () => SCREEN ? write() : send());
field.addEventListener("keydown", event => { if (event.key === "Enter") send(); event.stopPropagation(); });
if (SCREEN) touch(field, () => write()).readOnly = true;  // the keyboard is the game's
const hour = at => new Date(at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
function tellTalk(next) {
  const those = next.talk || [], key = JSON.stringify([those.length, those.at(-1), those[0]]);
  toggle(talk, "off", last.state !== "connected");
  if (said.get(lines) === key) return;
  said.set(lines, key);
  const end = lines.scrollTop + lines.clientHeight >= lines.scrollHeight - 30;
  lines.replaceChildren(...those.length ? those.map(one => {
    if ("group" in one) return make("div", one.group || "Out of the group", "talk-group");
    const row = make("div", "", one.lost ? "lost" : one.own ? "own" : ""), who = make("b", one.who || "You", "given");
    const wing = one.own ? last.wing : (last.pilots.find(pilot => pilot.name === one.who) || {}).wing;
    if (wing) who.style.color = COLOURS[wing];
    row.append(make("i", hour(one.at)), who, ...one.lost ? [make("em", "Not sent:")] : [], make("span", one.text, "given"));
    return row;
  }) : [make("div", "Nobody has said anything yet", "hint")]);
  if (end) lines.scrollTop = lines.scrollHeight;
}

const tellMap = instruments.map[4](map), locate = make("button", "Locate me");
/* The player's press: `/showlocation` in the game's chat, which says the exact spot (helpers.services.locate). */
touch(locate, async () => {
  if (locate.classList.contains("busy")) return;
  locate.classList.add("busy");
  if (await post("locate", {})) note("There you are");
  locate.classList.remove("busy");
});
map.append(locate);
export const squadColour = name => { const wing = last && (name === last.me ? last.wing : (last.pilots.find(pilot => pilot.name === name) || {}).wing); return wing ? COLOURS[wing] : ""; };

/* `which`: "all", or the number of the squad that is chosen. */
export function show(group, which) {
  last = group;
  chosen = which;
  mode = technical ? "tech" : state && state.mode === "pvp" ? "pvp" : "pve";
  for (const [which, button] of modes) toggle(button, "chosen", which === mode);
  const all = group.pilots, listed = which === "all", order = (a, b) => a.name.localeCompare(b.name), made = listed ? rows : cards;
  const squads = [1, 2, 3, 4, 5, 6, 0].map(wing => [wing, all.filter(one => one.wing === wing).sort(order)]).filter(([wing, those]) => listed ? those.length : wing === which), shown = squads.flatMap(([, those]) => those);
  for (const one of shown) { if (!made.has(one.name)) { const fresh = (listed ? row : card)(one.name); made.set(one.name, fresh); board.append(fresh.el); } made.get(one.name).tell(one); }
  for (const kind of [rows, cards]) for (const [name, one] of kind) if (kind !== made || !shown.some(other => other.name === name)) { one.el.remove(); kind.delete(name); }
  for (const [wing, those] of squads) { if (!heads.has(wing)) { const fresh = head(wing); heads.set(wing, fresh); board.append(fresh.el); } heads.get(wing).tell(those); }
  for (const [wing, one] of heads) if (!squads.some(([other]) => other === wing)) { one.el.remove(); heads.delete(wing); }
  const why = $("board-none"), [title, says] = shown.length ? ["", ""] : listed ? kit.ALONE[group.state] || kit.ALONE.off : ["Nobody else here", ""];
  say(why.firstChild, title);
  say(why.lastChild, says);
  toggle(why, "none", shown.length);
  tellActs(all);
  lay(squads);
  if (state) { tellMine(state); tellMap(state); tellTalk(state); }
}
