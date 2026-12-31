/* The group's page (helpers.web.group): everybody in short lines, or one wing with all that is known
   of each pilot. Whoever created the group moves people and names the wings here. */
import { $, NONE, SCREEN, body, make, note, pages, percent, said, say, tabs, toggle } from "./panel.js";

const DOING = { flying: "Flying", missile: "Missile incoming", disabled: "Disabled", down: "Down", landed: "Landed", quantum: "In a jump", tunnel: "In a jump gate",
  seated: "Seated", foot: "On foot", menu: "At the menu", loading: "Loading" };
const ALONE = {
  off: ["No group", "Touch Groups to join one or make yours."], connecting: ["Connecting", "The group's server has not answered yet."],
  error: ["No connection", "The group's server cannot be reached. It is tried again by itself."], connected: ["Nobody else", "Whoever joins this group shows here."],
};
const LIGHTS = { pwr: "Power", wpn: "Weapons", thr: "Thrusters", shld: "Shields", cool: "Coolers", qdrv: "Quantum drive" };
const READY = ["Fighters", "FPS", "Capitals", "Bombers", "Support", "Medics", "Cargo", "Reserve"];
const KEYS = ["1234567890", "QWERTYUIOP", "ASDFGHJKL\u00d1", "ZXCVBNM-"];
const NAME_MAX = 14, ALL = "all";
const picked = new Set();
let last = null, own = null;     // the last state, and one's own hull or health
let doing = "look", entry = null;  // "look", "move", "name", "rooms" or "new"; and what is being written, if anything
let chosen = ALL;                // "all", or the number of a wing (0: who is in none)
try { const kept = sessionStorage.getItem("wing"); if (kept !== null && kept !== ALL) chosen = Number(kept) || 0; } catch { /* a private window */ }

const send = what => fetch("wing", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) })
  .then(answer => answer.json()).then(({ why }) => { if (why) note("Only who created the group can do it"); }).catch(() => note("Cannot reach the PC"));
const nameOf = wing => wing ? last.wings[wing - 1] || `Squad ${wing}` : "No squad";
const given = wing => wing && last.wings[wing - 1] && !(last.demo && READY.includes(last.wings[wing - 1])) ? "given" : "";  // a name that somebody wrote is not translated
const mine = pilot => pilot.name === last.me;
const here = pilot => pilot.here !== false;
const what = pilot => pilot.state === "seated" && pilot.role ? pilot.role : pilot.state === "foot" && pilot.eva ? "EVA" : DOING[pilot.state];
/* On foot, whether they can breathe. With a helmet on the blood's oxygen is whole where there is no air, and that is no trouble; an older
   app sends no oxygen, and then all that is known is that there is no air. */
const breath = pilot => pilot.oxygen == null ? pilot.air ? "" : "No air" : pilot.oxygen < 95 ? `Oxygen ${pilot.oxygen} %` : "";
const breathing = pilot => !breath(pilot) ? "" : pilot.oxygen != null && pilot.oxygen < 50 ? "bad" : "careful";
const afoot = pilot => pilot.hull == null && pilot.health != null && pilot.state !== "down";
const hurt = pilot => pilot.ceiling != null && pilot.ceiling < 100 ? `Max ${pilot.ceiling} %` : "";
/* The body's figures, [name, words, "low" or ""]. */
const figuresOf = pilot => !afoot(pilot) ? [] : [...pilot.oxygen == null ? [] : [["Oxygen", percent(pilot.oxygen), pilot.oxygen < 95 ? "low" : ""]], ...hurt(pilot) ? [["Max health", percent(pilot.ceiling), "low"]] : [], ...pilot.air ? [] : [["Outside", "No air", ""]]];
const brief = pilot => pilot.state === "foot" && !pilot.eva && hurt(pilot) || what(pilot);  // in a line: that somebody is hurt, rather than that they walk
const everybody = () => [{ name: last.me, wing: last.wing, trouble: "", state: "flying", ship: "", hull: own, health: null }, ...last.pilots];
function touch(el, act) { el.addEventListener("click", act); return el; }
function choose(which) { chosen = which; try { sessionStorage.setItem("wing", String(which)); } catch { /* a private window */ } again(); }
function again() { said.delete("group"); $("pilots").scrollTop = 0; showGroup(last, own); }

/* Beside one's own name: that it is oneself, and on which server. */
function you() {
  const el = make("i", "", "you");
  el.append(make("span", "You"), make("span", last.shard, "given"));
  return el;
}

/* Everybody: a line each, under the name of their wing. */
function line(pilot) {
  const figure = pilot.hull ?? pilot.health, row = make("div", "", "line " + pilot.trouble);
  toggle(row, "away", !mine(pilot) && (!here(pilot) || figure == null));
  const quiet = pilot.state === "flying" && pilot.ship;
  row.append(make("b", pilot.name), mine(pilot) ? you() : quiet ? make("i", pilot.ship, "ship") : breath(pilot) ? make("i", breath(pilot), breathing(pilot)) : make("i", brief(pilot)));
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
  if (breath(pilot)) state.append(make("i", breath(pilot), breathing(pilot)));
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
  if (afoot(pilot)) {
    const facts = make("div", "", "facts afoot");
    facts.append(...figuresOf(pilot).map(([name, value, low]) => fact(name, value, low)));
    box.append(facts);
  }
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
  if (doing === "name") return write(nameOf(wing), last.wings[wing - 1] || "", NAME_MAX, false, name => send({ wing, name }));
  if (!picked.size) return note("Touch the pilots first, and then the squad");
  send({ who: [...picked], wing });
  picked.clear();
  showGroup(last, own);
}

/* Something to write: a name, a password. On the touch screen of the PC the keyboard is the game's, so there are keys to touch. */
function write(title, value, most, secret, done, does = "Save") { entry = { title, value, most, secret, done, does, small: secret, seen: !secret }; $("note").style.display = "none"; again(); }
function written(value) { const { done } = entry; entry = null; done(value); again(); }
function writer(ready, entry, written, leave) {
  const box = make("div", "", "namer"), typed = make("div", "", "typed"), save = touch(make("button", entry.does), () => written(entry.secret ? entry.value : entry.value.trim()));
  if (!SCREEN) {
    const input = make("input");
    input.type = entry.secret ? "password" : "text";
    input.maxLength = entry.most;
    input.value = entry.value;
    input.addEventListener("input", () => { entry.value = input.value; if (entry.typing) entry.typing(entry.value); });
    input.addEventListener("keydown", event => { if (event.key === "Enter") save.click(); });
    typed.append(input, touch(make("button", "Back", "quiet"), leave), save);
    box.append(make("p", entry.title), typed);
    setTimeout(() => input.focus(), 0);
  } else {
    const word = make("b"), keys = make("div", "", "keys"), letters = [];
    const shown = () => {  // the keys stay: a finger may be on one
      word.className = entry.value ? "given" : "empty-name";
      word.textContent = entry.value ? entry.seen ? entry.value : "\u2022".repeat(entry.value.length) : entry.title;
      for (const [button, letter] of letters) button.textContent = entry.small ? letter.toLowerCase() : letter;
      if (entry.typing) entry.typing(entry.value);
    };
    const type = letter => { if (entry.value.length < entry.most) entry.value += letter; shown(); };
    (entry.secret ? [...KEYS, "_.!?@#$%&*"] : KEYS).forEach((row, index) => {
      const one = make("div");
      if (index === 3) one.append(touch(make("button", "\u21e7"), () => { entry.small = !entry.small; shown(); }));
      one.append(...[...row].map(letter => { const button = make("button", letter, "given"); letters.push([button, letter]); return touch(button, () => type(entry.small ? letter.toLowerCase() : letter)); }));
      if (index === 3) one.append(touch(make("button", "Space", "wide-key"), () => type(" ")), touch(make("button", "\u232b"), () => { entry.value = entry.value.slice(0, -1); shown(); }));
      keys.append(one);
    });
    typed.append(word);
    if (entry.secret) typed.append(touch(make("button", "Look", "quiet"), () => { entry.seen = !entry.seen; shown(); }));
    typed.append(touch(make("button", "Back", "quiet"), leave), save);
    shown();
    box.append(typed, ...entry.found ? [entry.found] : [], keys);
  }
  if (entry.found && !SCREEN) box.append(entry.found);
  if (ready.length) {
    const names = make("div", "", "ready-names");
    names.append(...ready.map(name => { const button = make("button", name); return touch(button, () => written(button.textContent)); }));
    box.append(names);
  }
  return box;
}

/* The groups themselves (services/group_admin): the list, and to join, create, leave and delete. */
const ROOM_NAME = 32, WORD = 64;
let rooms = null, asked = 0, sure = false, fresh = { name: "", private: true, password: "" };
async function room(what, after) {
  if (asked) return;
  asked = Date.now();
  $("note").style.display = "none";  // what was wrong before
  showGroup(last, own);
  let answer = { why: "Cannot reach the PC" };
  try { answer = await (await fetch("groups", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) })).json(); } catch { /* said below */ }
  asked = 0;
  if (answer.groups) rooms = { groups: answer.groups, why: "" };
  else if (answer.why && what.do === "list") rooms = { groups: rooms ? rooms.groups : [], why: answer.why };
  else if (answer.why) note(answer.why, 4000);
  else if (after) after();
  said.delete("group");
  showGroup(last, own);
}
const listRooms = () => room({ do: "list" });
function inside() { doing = "look"; chosen = ALL; rooms = null; }
function join(one) {
  if (one.orders && !one.owned) return note("It is a group for orders: join it in the window of scDashBoard", 4000);
  if (!one.private) return room({ do: "join", id: one.id }, inside);
  write("Password", "", WORD, true, password => { if (password) room({ do: "join", id: one.id, password }, inside); }, "Join");
}
function roomList() {
  if (!rooms) return [make("div", "Looking for the groups", "hint")];
  const parts = rooms.why ? [make("div", rooms.why, "hint")] : [];
  for (const one of rooms.groups) {
    const row = make("div", "", "room" + (one.mine ? " yours" : "")), words = make("div");
    const kind = make("span");
    kind.append(make("i", one.everyone ? "For everybody" : one.private ? "Private" : "Public"), make("i", one.pilots === 1 ? "1 pilot" : `${one.pilots} pilots`));
    if (one.owned) kind.append(make("i", "Yours"));
    if (one.orders) kind.append(make("i", "Orders"));
    words.append(make("b", one.name, one.everyone ? "" : "given"), kind);
    row.append(words);
    if (!one.mine) row.append(touch(make("button", "Join"), () => join(one)));
    else if (one.everyone) row.append(make("em", "You are here"));
    else {
      if (one.owned) row.append(touch(make("button", sure ? "Delete it for all?" : "Delete", sure ? "sure" : "quiet"), () => { if (sure) { sure = false; room({ do: "delete" }, () => { rooms = null; setTimeout(listRooms, 0); }); } else { sure = true; showGroup(last, own); setTimeout(() => { sure = false; showGroup(last, own); }, 4000); } }));
      row.append(touch(make("button", "Leave"), () => room({ do: "leave" }, () => { rooms = null; setTimeout(listRooms, 0); })));
    }
    parts.push(row);
  }
  return parts;
}
function newRoom() {
  const field = (title, value, most, secret, set) => {
    const row = make("div", "", "field");
    row.append(make("span", title));
    if (SCREEN) return row.append(touch(make("button", value ? secret ? "\u2022".repeat(value.length) : value : "Touch to write", value ? "given" : "empty-name"), () => write(title, value, most, secret, set))), row;
    const input = make("input");
    input.type = secret ? "password" : "text";
    input.maxLength = most;
    input.value = value;
    input.addEventListener("input", () => set(input.value));
    return row.append(input), row;
  };
  const box = make("div", "", "new-room"), kinds = make("div", "", "field"), pair = make("div", "", "pair");
  for (const secret of [true, false]) pair.append(touch(make("button", secret ? "Private" : "Public", fresh.private === secret ? "chosen" : ""), () => { fresh.private = secret; again(); }));
  kinds.append(make("span", "Who gets in"), pair);
  box.append(field("Name", fresh.name, ROOM_NAME, false, value => { fresh.name = value; }), kinds);
  if (fresh.private) box.append(field("Password", fresh.password, WORD, true, value => { fresh.password = value; }));
  box.append(make("p", fresh.private ? "Give the name and the password to your people: they join from their own Groups. Six characters at least." : "Anybody with the connection sees it and gets in."),
    touch(make("button", "Create the group", "big-one"), () => {
      if (!fresh.name.trim()) return note("It needs a name");
      room({ do: "create", name: fresh.name, private: fresh.private, password: fresh.private ? fresh.password : "" }, () => { fresh = { name: "", private: true, password: "" }; inside(); });
    }));
  return box;
}

/* The row at the top: everybody and each wing that has somebody; or, for who leads, what is being done. With `others`,
   without oneself, and with how many of them are in a bad way. */
function chips(others) {
  const all = others ? last.pilots : everybody(), some = all.some(one => one.wing), row = [];
  const chip = (which, name, those, cls) => {
    const button = make("button", "", "chip" + (chosen === which ? " chosen" : "") + (those.some(one => one.trouble === "missile" && here(one)) ? " calls" : ""));
    const bad = others ? those.filter(one => here(one) && (one.trouble === "critical" || one.trouble === "missile")).length : 0;
    button.append(make("span", name, cls), make("small", String(those.length)), ...bad ? [make("em", String(bad))] : []);
    if (some && which !== ALL && which === last.wing) button.classList.add("mine");
    return touch(button, () => choose(which));
  };
  row.push(chip(ALL, "All", all, ""));
  for (const wing of [1, 2, 3, 4, 5, 6, 0]) {
    const those = all.filter(one => one.wing === wing);
    if (those.length || chosen === wing) row.push(chip(wing, others && !some ? "In detail" : nameOf(wing), those, given(wing)));  // with no squads, all of them are in none
  }
  return row;
}

const ORGANIZING = ["move", "name"];
export const kit = { writer, brief, breath, breathing, body: figuresOf, nameOf, given, here, what, send, write, LIGHTS, ALONE, choose };  // for board.js
export function showGroup(group, figure) {
  last = group;
  own = figure ?? null;
  if (ORGANIZING.includes(doing) && (!group.leads || !group.wings.length)) { doing = "look"; entry = null; }
  // only while somebody is looking at it: each time is one of the server's calls of the day, which are everybody's
  if (doing === "rooms" && !entry && body.dataset.page === "group" && !document.hidden && Date.now() - lastLook > 30000) { lastLook = Date.now(); setTimeout(listRooms, 0); }
  toggle(tabs[3], "calls", group.pilots.some(pilot => pilot.trouble === "missile" && here(pilot)));
  const alone = doing === "look" && !group.pilots.length && !group.leads;
  const big = body.classList.contains("desk"), onBoard = big && doing === "look" && !entry;
  toggle($("group"), "boarded", onBoard);
  if (onBoard && body.dataset.page === "group") pages.showBoard(group, chosen);
  const seen = entry ? [entry.title] : onBoard ? [chosen, group.leads, group.demo, group.wing, group.wings, group.pilots.map(one => [one.name, one.wing, one.trouble, one.here])] : doing === "look" ? [group, own, chosen] : doing === "move" ? [everybody().map(one => [one.name, one.wing]), group.wings, [...picked]]
    : doing === "name" ? [group.wings] : doing === "rooms" ? [rooms, asked > 0, sure, group.name] : [fresh.private];
  const key = JSON.stringify([doing, ...seen]), box = $("pilots");
  if (said.get("group") === key) return;
  said.set("group", key);
  $("group").dataset.doing = doing;
  $("group").dataset.view = alone ? "alone" : doing !== "look" ? doing : chosen === ALL ? "all" : "wing";
  toggle($("group"), "leads", group.leads);
  toggle($("group"), "demo", group.demo);
  toggle($("group"), "busy", asked > 0);
  toggle($("group"), "writing", entry !== null);
  toggle($("group"), "ready", doing === "name" || picked.size > 0);
  say($("group-name"), doing === "rooms" ? "Groups" : doing === "new" ? "New group" : group.demo ? "\u00a0" : group.name || "Group");
  const counted = group.pilots.length > 0 && !["rooms", "new"].includes(doing);
  say($("group-count"), counted ? `${group.pilots.length + 1} pilots` : "");
  toggle($("group"), "counted", counted);
  say($("sort-out"), doing === "look" ? "Organize" : doing === "new" ? "Back" : "Done");
  $("chips").replaceChildren(...alone || doing !== "look" ? [] : chips(big));  // on a monitor one is apart from the others
  const from = box.scrollTop;
  if (onBoard) box.replaceChildren();
  else if (entry) box.replaceChildren(writer(doing === "name" ? READY : [], entry, written, () => { entry = null; again(); }));
  else if (alone) {
    const empty = make("div", "", "empty"), [title, why] = ALONE[group.state] || ALONE.off;
    empty.append(make("b", title), make("span", why));
    box.replaceChildren(empty);
  } else if (doing === "move") box.replaceChildren(...people());
  else if (doing === "name") box.replaceChildren(make("div", "Touch the one that you want to name", "hint"));
  else if (doing === "rooms") box.replaceChildren(...roomList());
  else if (doing === "new") box.replaceChildren(newRoom());
  else if (chosen === ALL) box.replaceChildren(...overview());
  else {
    const those = group.pilots.filter(pilot => pilot.wing === chosen);
    box.replaceChildren(...those.length ? those.map(card) : [make("div", "Nobody else here", "hint")]);
  }
  if (ORGANIZING.includes(doing) && !entry) $("wings").replaceChildren(...[1, 2, 3, 4, 5, 6, ...doing === "move" ? [0] : []].map(wing => touch(make("button", nameOf(wing), given(wing)), () => wingTouched(wing))));
  box.scrollTop = from;
}
let lastLook = 0;
function go(where) { doing = where; entry = null; sure = false; picked.clear(); again(); }
touch($("simulate"), () => { send({ demo: !last.demo }); chosen = ALL; go("look"); });
touch($("rooms"), () => { rooms = null; lastLook = Date.now(); go("rooms"); listRooms(); });
touch($("new-group"), () => go("new"));
touch($("sort-out"), () => go(doing === "look" ? "move" : doing === "new" ? "rooms" : "look"));
touch($("name-them"), () => go(doing === "name" ? "move" : "name"));
/* For a piece of MY PANEL (own.js): everybody, or one's own squad; in lines, or with all of it. */
export const groupPiece = (which, detail) => {
  if (!last) return [];
  const mineOnly = which === "mine" && last.wing > 0, all = everybody().filter(one => !mineOnly || one.wing === last.wing);
  if (!last.pilots.length) return [make("div", (ALONE[last.state] || ALONE.off)[0], "hint")];
  const others = all.filter(one => !mine(one));
  if (detail) return others.length ? others.map(card) : [make("div", "Nobody else here", "hint")];
  if (mineOnly || !all.some(one => one.wing)) return [...mineOnly ? [make("h3", nameOf(last.wing), given(last.wing))] : [], ...all.map(line)];
  return overview();
};
