"use strict";
/* The group's page (helpers.web.group): everybody in short lines, or one wing with all that is known
   of each pilot. Whoever created the group moves people and names the wings here. After panel.js. */
(() => {
const DOING = { flying: "Flying", missile: "Missile incoming", disabled: "Disabled", down: "Down", landed: "Landed", quantum: "In a jump", tunnel: "In a jump gate",
  seated: "Seated", foot: "On foot", menu: "At the menu", loading: "Loading" };
const ALONE = {
  off: ["No group", "Join one in the GROUPS tab of scDashBoard."], connecting: ["Connecting", "The group's server has not answered yet."],
  error: ["No connection", "The group's server cannot be reached. It is tried again by itself."], connected: ["Nobody else", "Whoever joins this group shows here."],
};
const LIGHTS = { pwr: "Power", wpn: "Weapons", thr: "Thrusters", shld: "Shields", cool: "Coolers", qdrv: "Quantum drive" };
const READY = ["Fighters", "FPS", "Capitals", "Bombers", "Support", "Medics", "Cargo", "Reserve"];
const KEYS = ["1234567890", "QWERTYUIOP", "ASDFGHJKL\u00d1", "ZXCVBNM-"];
const NAME_MAX = 14, ALL = "all";
const picked = new Set();
let last = null, own = null;     // the last state, and one's own hull or health
let doing = "look", naming = 0, draft = "";  // "look", "move" or "name"; which wing is being named, and what is typed
let chosen = ALL;                // "all", or the number of a wing (0: who is in none)
try { const kept = sessionStorage.getItem("wing"); if (kept !== null && kept !== ALL) chosen = Number(kept) || 0; } catch { /* a private window */ }

const send = what => fetch("wing", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) })
  .then(answer => answer.json()).then(({ why }) => { if (why) note("Only who created the group can do it"); }).catch(() => note("Cannot reach the PC"));
const nameOf = wing => wing ? last.wings[wing - 1] || `Squad ${wing}` : "No squad";
const given = wing => wing && last.wings[wing - 1] && !(last.demo && READY.includes(last.wings[wing - 1])) ? "given" : "";  // a name that somebody wrote is not translated
const mine = pilot => pilot.name === last.me;
const here = pilot => pilot.here !== false;
const what = pilot => pilot.state === "seated" && pilot.role ? pilot.role : pilot.state === "foot" && pilot.eva ? "EVA" : DOING[pilot.state];
const everybody = () => [{ name: last.me, wing: last.wing, trouble: "", state: "flying", ship: "", hull: own, health: null }, ...last.pilots];
function touch(el, act) { el.addEventListener("click", act); return el; }
function again() { said.delete("group"); $("pilots").scrollTop = 0; showGroup(last, own); }

/* Everybody: a line each, under the name of their wing. */
function line(pilot) {
  const figure = pilot.hull ?? pilot.health, row = make("div", "", "line " + pilot.trouble);
  toggle(row, "away", !mine(pilot) && (!here(pilot) || figure == null));
  const quiet = pilot.state === "flying" && pilot.ship;
  row.append(make("b", pilot.name), mine(pilot) ? make("i", "You") : quiet ? make("i", pilot.ship, "ship") : make("i", what(pilot)));
  row.append(make("strong", figure == null ? "" : String(figure)));
  return row;
}
function overview() {
  const parts = [], all = everybody(), some = all.some(one => one.wing);
  for (const wing of [1, 2, 3, 4, 5, 6, 0]) {
    const those = all.filter(one => one.wing === wing);
    if (!those.length) continue;
    const block = make("div", "", "block");
    if (some) block.append(make("h3", nameOf(wing), given(wing)));
    block.append(...those.map(line));
    parts.push(block);
  }
  return parts;
}

/* One wing: a card each, with all of it. */
const SVG = document.querySelector("svg").namespaceURI;  // of the buttons' drawings
function shield(faces) {
  const at = ["M14 5h22", "M14 45h22", "M5 14v22", "M45 14v22"], sides = faces.length === 1 ? Array(4).fill(faces[0]) : faces;
  const box = make("div", "", "shield");
  const drawing = document.createElementNS(SVG, "svg");
  drawing.setAttribute("viewBox", "0 0 50 50");
  sides.slice(0, 4).forEach((face, side) => {
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", at[side]);
    path.setAttribute("class", face < 5 ? "gone" : face < 50 ? "low" : "");
    path.setAttribute("opacity", face < 5 ? 1 : .35 + face / 154);
    drawing.append(path);
  });
  const whole = sides.length ? Math.round(sides.reduce((sum, face) => sum + face, 0) / sides.length) : null;
  box.append(drawing, make("span", whole == null ? NONE : String(whole)));
  return box;
}
function fact(name, value, low) {
  const one = make("span", "", low ? "low" : "");
  one.append(make("i", name), make("u", value));
  return one;
}
function card(pilot) {
  const box = make("div", "", "pilot " + pilot.trouble), figure = pilot.hull ?? pilot.health, top = make("div", "", "top"), words = make("div", "", "words");
  toggle(box, "away", !here(pilot) || figure == null);
  words.append(make("b", pilot.name));
  const state = make("span", "", "doing");
  state.append(make("i", what(pilot)));
  if (pilot.state === "flying" && pilot.mode) state.append(make("i", pilot.mode));
  if (!pilot.air) state.append(make("i", "No air", "bad"));
  if (!here(pilot)) state.append(make("i", "Another server"));
  words.append(state);
  const where = make("span", "", "where");
  if (pilot.ship && figure != null) where.append(make("i", pilot.ship));
  if (pilot.place) where.append(make("i", pilot.place));
  top.append(words);
  if (figure != null) {
    const number = make("div", "", "figure");
    number.append(make("strong", String(figure)), make("small", pilot.hull != null ? "Hull" : "Health"));
    top.append(...pilot.shields.length ? [shield(pilot.shields)] : [], number);
  }
  box.append(top);
  if (where.childNodes.length) box.append(where);
  if (pilot.hull != null) {
    const facts = make("div", "", "facts");
    facts.append(fact("Speed", pilot.speed == null ? NONE : String(pilot.speed)), fact("Boost", percent(pilot.boost), pilot.boost != null && pilot.boost < 35),
      fact("Decoys", pilot.decoys == null ? NONE : String(pilot.decoys), pilot.decoys != null && pilot.decoys <= 8), fact("Noise", pilot.noise == null ? NONE : String(pilot.noise)),
      fact("Health", percent(pilot.health), pilot.health < 50));
    box.append(facts);
    if (pilot.lights.length) {
      const lights = make("div", "", "lights");
      lights.append(make("span", "Warnings"), ...pilot.lights.map(([name, red]) => make("i", LIGHTS[name] || name, red ? "red" : "")));
      box.append(lights);
    }
  }
  return box;
}

/* Moving people: one touches the pilots, and then the wing. */
function people() {
  const all = everybody().sort((a, b) => mine(b) - mine(a) || a.name.localeCompare(b.name));
  for (const name of picked) if (!all.some(one => one.name === name)) picked.delete(name);
  return all.map(one => {
    const button = make("button", "", "person" + (picked.has(one.name) ? " picked" : ""));
    button.append(make("span", one.name), make("small", one.wing ? nameOf(one.wing) : "", given(one.wing)));
    return touch(button, () => { if (!picked.delete(one.name)) picked.add(one.name); showGroup(last, own); });
  });
}
function wingTouched(wing) {
  if (doing === "name") { naming = wing; draft = last.wings[wing - 1] || ""; again(); return; }
  if (!picked.size) return note("Touch the pilots first, and then the squad");
  send({ who: [...picked], wing });
  picked.clear();
  showGroup(last, own);
}

/* Naming a wing: a ready name, or letters. On the touch screen of the PC the keyboard is the game's, so there are keys to touch. */
function called(name) { send({ wing: naming, name }); naming = 0; again(); }
function namer() {
  const box = make("div", "", "namer"), typed = make("div", "", "typed");
  const ready = make("div", "", "ready-names");
  ready.append(...READY.map(name => { const button = make("button", name); return touch(button, () => called(button.textContent)); }));
  if (SCREEN) {
    const word = make("b");
    const written = () => { word.className = draft ? "given" : "empty-name"; word.textContent = draft || nameOf(naming); };  // the keys stay: a finger may be on one
    written();
    typed.append(word);
    const keys = make("div", "", "keys");
    const type = letter => { if (draft.length < NAME_MAX) draft += letter; written(); };
    KEYS.forEach((row, index) => {
      const one = make("div");
      one.append(...[...row].map(letter => touch(make("button", letter, "given"), () => type(letter))));
      if (index === 3) one.append(touch(make("button", "Space", "wide-key"), () => type(" ")), touch(make("button", "\u232b"), () => { draft = draft.slice(0, -1); written(); }));
      keys.append(one);
    });
    typed.append(touch(make("button", "Save"), () => called(draft.trim())));
    box.append(typed, keys, ready);
  } else {
    const input = make("input");
    input.maxLength = NAME_MAX;
    input.value = draft;
    input.addEventListener("input", () => { draft = input.value; });
    input.addEventListener("keydown", event => { if (event.key === "Enter") called(draft.trim()); });
    typed.append(input, touch(make("button", "Save"), () => called(draft.trim())));
    box.append(typed, ready);
  }
  return box;
}

/* The row at the top: everybody and each wing that has somebody; or, for who leads, what is being done. */
function chips() {
  const all = everybody(), some = all.some(one => one.wing), row = [];
  const chip = (which, name, those, cls) => {
    const button = make("button", "", "chip" + (chosen === which ? " chosen" : "") + (those.some(one => one.trouble === "missile" && here(one)) ? " calls" : ""));
    button.append(make("span", name, cls), make("small", String(those.length)));
    if (some && which !== ALL && which === last.wing) button.classList.add("mine");
    return touch(button, () => { chosen = which; try { sessionStorage.setItem("wing", String(which)); } catch { /* a private window */ } again(); });
  };
  row.push(chip(ALL, "All", all, ""));
  for (const wing of [1, 2, 3, 4, 5, 6, 0]) {
    const those = all.filter(one => one.wing === wing);
    if (those.length || chosen === wing) row.push(chip(wing, nameOf(wing), those, given(wing)));
  }
  return row;
}

function showGroup(group, figure) {
  last = group;
  own = figure ?? null;
  if (!group.leads || !group.wings.length) { doing = "look"; naming = 0; }
  toggle(tabs[3], "calls", group.pilots.some(pilot => pilot.trouble === "missile" && here(pilot)));
  const alone = !group.pilots.length && !group.leads;
  const seen = doing === "look" ? [group, own, chosen] : doing === "move" ? [everybody().map(one => [one.name, one.wing]), group.wings, [...picked]] : [group.wings, naming];
  const key = JSON.stringify([doing, ...seen]), box = $("pilots");
  if (said.get("group") === key) return;
  said.set("group", key);
  $("group").dataset.doing = doing;
  $("group").dataset.view = alone ? "alone" : doing !== "look" ? doing : chosen === ALL ? "all" : "wing";
  toggle($("group"), "leads", group.leads);
  toggle($("simulate"), "on", group.demo);
  toggle($("group"), "naming", naming > 0);
  toggle($("group"), "ready", doing === "name" || picked.size > 0);
  say($("group-name"), group.demo ? "\u00a0" : group.name || "Group");
  say($("group-count"), group.pilots.length ? `${group.pilots.length + 1} pilots` : "");
  say($("sort-out"), doing === "look" ? "Organize" : "Done");
  $("chips").replaceChildren(...alone || doing !== "look" ? [] : chips());
  const from = box.scrollTop;
  if (alone) {
    const empty = make("div", "", "empty"), [title, why] = ALONE[group.state] || ALONE.off;
    empty.append(make("b", title), make("span", why));
    box.replaceChildren(empty);
  } else if (doing === "move") box.replaceChildren(...people());
  else if (doing === "name") box.replaceChildren(naming ? namer() : make("div", "Touch the one that you want to name", "hint"));
  else if (chosen === ALL) box.replaceChildren(...overview());
  else {
    const those = group.pilots.filter(pilot => pilot.wing === chosen);
    box.replaceChildren(...those.length ? those.map(card) : [make("div", "Nobody else here", "hint")]);
  }
  if (doing !== "look" && !naming) $("wings").replaceChildren(...[1, 2, 3, 4, 5, 6, ...doing === "move" ? [0] : []].map(wing => touch(make("button", nameOf(wing), given(wing)), () => wingTouched(wing))));
  box.scrollTop = from;
}
touch($("simulate"), () => { send({ demo: !last.demo }); chosen = ALL; });
touch($("sort-out"), () => { doing = doing === "look" ? "move" : "look"; naming = 0; picked.clear(); again(); });
touch($("name-them"), () => { doing = doing === "name" ? "move" : "name"; naming = 0; picked.clear(); again(); });
window.showGroup = showGroup;
})();
