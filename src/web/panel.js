"use strict";
/* The web panel, by gutiforall. It draws the states that the app sends (helpers/web/state.py says
   what is in one; null is "not known") and sends one press for each touch. It works nothing out. */

const $ = id => document.getElementById(id), body = document.body;
const toggle = (el, name, on) => el.classList.toggle(name, !!on);
const make = (tag, text = "", name = "") => { const el = document.createElement(tag); el.textContent = text; if (name) el.className = name; return el; };
// The game's texts only ever go in as text. An element is touched only when what it says changes.
const said = new Map();
function say(el, text, unit = "") {
  const key = text + "\n" + unit;
  if (said.get(el) === key) return;
  said.set(el, key);
  el.replaceChildren(text, ...(unit ? [make("small", unit)] : []));
}

/* ---- the stage: 390 x 750, 844 x 390 or 1280 x 360, scaled to the window ---- */
const SIZES = { tall: [390, 750], wide: [844, 390], bar: [1280, 360] };
function fit() {
  const sign = body.classList.contains("mouse-out") ? Math.round(innerHeight * .034) : 0;  // the strip that says so
  body.style.setProperty("--sign", sign + "px");
  const w = innerWidth, h = innerHeight - sign, shape = w / h >= 2.9 && w >= 1000 ? "bar" : w > h ? "wide" : "tall";
  const scale = Math.min(w / SIZES[shape][0], h / SIZES[shape][1]), stage = $("stage");
  for (const name in SIZES) toggle(body, name, name === shape);
  stage.style.width = w / scale + "px";
  stage.style.height = h / scale + "px";
  stage.style.transform = `scale(${scale})`;
  choose(body.dataset.page);
}
const tabs = [...document.querySelectorAll("#menu [data-page]")];
function choose(page) {
  body.dataset.page = page;
  const shown = page === "main" && body.classList.contains("bar") ? "actions" : page;  // a touch bar has both at once
  for (const tab of tabs) toggle(tab, "chosen", tab.dataset.page === shown);
  try { localStorage.setItem("page", page); } catch { /* a private window keeps nothing */ }
}
for (const tab of tabs) tab.addEventListener("click", () => choose(tab.dataset.page));

let noteEnds = 0;
function note(text, ms = 2500) {
  $("note").textContent = text;
  $("note").style.display = "block";
  clearTimeout(noteEnds);
  noteEnds = setTimeout(() => { $("note").style.display = "none"; }, ms);
}

/* ---- figures ---- */
const NONE = "\u2014";
const percent = value => value == null ? NONE : value + " %";
const thousands = value => Math.round(value).toString().replace(/\B(?=(\d{3})+$)/g, ",");
const clock = s => s >= 3600 ? `${Math.floor(s / 3600)}:${String(Math.floor(s % 3600 / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`
  : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const distance = m => m >= 1e9 ? (m / 1e9).toFixed(1) + " Gm" : thousands(m / 1e3) + " km";
function level(el, value, low, critical) {
  toggle(el, "low", value != null && value < low && value >= critical);
  toggle(el, "critical", value != null && value < critical);
}
const svg = (name, size) => `<i class="icon" data-icon="${name}" style="width:${size}px;height:${size}px"><svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="square">${ICONS[name]}</svg></i>`;

/* ---- the game's own drawings, from the player's own game (helpers/atlas/drawings.py) ----
   Each one is a mask that the page fills with its colours, so nothing in it can run. Until it has
   come, and when there is none, gutiforall's stays. */
const PIECES = ["head", "torso", "left_arm", "right_arm", "left_leg", "right_leg"];
let game = null, come = new Map(), flying = "";
function fetchDrawing(kind, name, done) {
  const address = `art/${kind}/${name}?${encodeURIComponent(game)}`, asked = game, image = new Image();
  image.onload = () => { if (asked === game) done(`url("${address}")`); };  // one of another game comes too late
  image.src = address;
}
function wear(el, mask) {
  el.style.webkitMask = el.style.mask = `${mask} center / contain no-repeat`;
  el.classList.add("worn");
}
function dress(root = document) {
  for (const el of root.querySelectorAll(".icon:not(.worn)")) if (come.has(el.dataset.icon)) wear(el, come.get(el.dataset.icon));
}
function undress() {
  for (const el of document.querySelectorAll(".worn")) { el.classList.remove("worn"); el.style.webkitMask = el.style.mask = ""; }
  for (const box of document.querySelectorAll(".pieces")) box.replaceChildren();
  body.classList.remove("has-body");
}
function draw(art) {
  const wanted = art ? art.build : null;
  if (wanted !== game) {
    game = wanted;
    come = new Map();
    flying = "";
    body.classList.remove("has-ship");
    undress();
    if (game !== null) {
      for (const name in ICONS) if (name !== "visor") fetchDrawing("icon", name, mask => { come.set(name, mask); dress(); });
      let left = PIECES.length;
      for (const piece of PIECES) fetchDrawing("icon", "body/" + piece, mask => {
        for (const box of document.querySelectorAll(".pieces")) { const el = make("i"); box.append(el); wear(el, mask); }
        if (--left === 0) body.classList.add("has-body");  // a body without an arm would say something
      });
    }
  }
  const ship = art && art.ship || "";
  if (ship === flying) return;
  flying = ship;
  body.classList.remove("has-ship");  // the one before never stays under another name
  if (ship) fetchDrawing("ship", ship, mask => { if (flying === ship) { wear($("flown"), mask); body.classList.add("has-ship"); } });
}

/* ---- the buttons ----
   icon, name, class, the key of `ship.on` that tells how it is, its words [on, off], the action [when on, when not], held to switch off */
const SHIP_KEYS = [
  ["", "SCM", "mode", "scm", ["Combat", "Combat"], ["", "v_master_mode_set_scm"]],
  ["", "NAV", "mode", "nav", ["Travel", "Travel"], ["", "v_master_mode_set_nav"]],
  ["power", "Power", "system", "power", ["On", "Off"], ["v_power_set_off", "v_power_set_on"], true],
  ["engines", "Engines", "system", "engines", ["On", "Off"], ["v_power_set_thrusters_off", "v_power_set_thrusters_on"], true],
  ["shields", "Shields", "system", "shields", ["On", "Off"], ["v_power_set_shields_off", "v_power_set_shields_on"], true],
  ["weapons", "Weapons", "system", "weapons", ["On", "Off"], ["v_power_set_weapons_off", "v_power_set_weapons_on"], true],
  ["gear", "Gear", "", "gear", ["Down", "Up"], ["v_toggle_landing_system", "v_toggle_landing_system"]],
  ["lights", "Lights", "", "lights", ["On", "Off"], ["v_lights_off", "v_lights_on"]],
  ["vtol", "VTOL", "", "vtol", ["On", "Off"], ["v_vtol_toggle", "v_vtol_toggle"]],
  ["quantum", "Quantum", "", "quantum", ["Under way", "Engage"], ["v_toggle_qdrive_engagement", "v_toggle_qdrive_engagement"]],
  ["atc", "ATC", "", "", ["", "Ask to land"], ["", "v_atc_request"]],
  ["docking", "Docking", "", "", ["", "Request"], ["", "v_toggle_docking_request"]],
  ["decoupled", "Decoupled", "", "decoupled", ["On", "Off"], ["v_ifcs_vector_decoupling_toggle", "v_ifcs_vector_decoupling_toggle"]],
  ["gsafe", "G-safe", "", "gsafe", ["On", "Off"], ["v_ifcs_toggle_gforce_safety", "v_ifcs_toggle_gforce_safety"]],
  ["limiter", "Limiter", "", "limiter", ["On", "Off"], ["v_ifcs_speed_limiter_toggle", "v_ifcs_speed_limiter_toggle"]],
  ["doors", "Doors", "", "doors", ["Open", "Closed"], ["v_toggle_all_doors", "v_toggle_all_doors"]],
  ["locks", "Locks", "", "locks", ["Locked", "Unlocked"], ["v_toggle_all_doorlocks", "v_toggle_all_doorlocks"]],
  ["ping", "Ping", "", "", ["", "Send"], ["", "v_invoke_ping"]],
];
const gesture = (action, name) => ["", name, "", "", ["", ""], ["", action]];
const FOOT_KEYS = [
  ["helmet", "Helmet", "large", "helmet", ["On", "Off"], ["toggleEquipHelmet", "toggleEquipHelmet"]],
  ["flashlight", "Flashlight", "large", "", ["", "On or off"], ["", "toggle_flashlight"]],
  ["visor", "Visor", "large", "", ["", "Wipe it"], ["", "visor_wipe"]],
  ["inventory", "Inventory", "large", "", ["", "Open"], ["", "pc_pit_inventory"]],
  gesture("emote_wave", "Wave"), gesture("emote_salute", "Salute"), gesture("emote_agree", "Yes"), gesture("emote_disagree", "No"),
  gesture("emote_come", "Come"), gesture("emote_wait", "Wait"), gesture("emote_point", "Point"), gesture("emote_attention", "Attention"),
  gesture("emote_clap", "Clap"), gesture("emote_cheer", "Cheer"), gesture("emote_dance", "Dance"), gesture("emote_laugh", "Laugh"),
  gesture("emote_flex", "Flex"), gesture("emote_taunt", "Taunt"), gesture("emote_bow", "Bow"), gesture("emote_sit", "Sit"),
];
const HOLD_MS = 620;
const REFUSED = {
  FILTERED: "Blocked by the game", RATE_LIMITED: "Too soon", MAP_INACTIVE: "Not available now", UNKNOWN_ACTION: "Not allowed",
  HOLD_NOT_ALLOWED: "Cannot be held", FAILED: "Failed", PERMISSION_DENIED: "Off in the game", FAILED_PRECONDITION: "Off in the game",
  UNIMPLEMENTED: "Off in the game", NOT_CONNECTED: "Not connected", UNAVAILABLE: "Not connected", UNAUTHENTICATED: "Not connected",
  DEADLINE_EXCEEDED: "No answer", BUSY: "Still waiting for the game",
};

let state = null;
function isOn(key) {
  const ship = state && state.ship, foot = state && state.foot;
  if (key[3] === "helmet") return foot && foot.helmet ? foot.helmet.on : null;
  if (!key[3] || !ship) return null;
  if (key[3] === "scm" || key[3] === "nav") return ship.mode == null ? null : ship.mode.toLowerCase() === key[3];
  return ship.on[key[3]];
}

async function press(el, key) {
  const action = key[5][isOn(key) ? 0 : 1];
  if (!action || el.classList.contains("busy")) return;
  el.classList.add("busy");
  navigator.vibrate?.(25);
  let refused = "";
  try {
    const answer = await fetch("press", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action }) });
    if (answer.status === 401) { location.replace(HOME); return; }
    const status = answer.ok ? (await answer.json()).status : answer.status === 403 ? "OFF" : "FAILED";
    if (status !== "OK") refused = status === "OFF" ? "Buttons are off in SETTINGS" : `${key[1]}: ${REFUSED[status] || "Failed"}`;
  } catch { refused = "Cannot reach the PC"; }
  el.classList.remove("busy");
  if (refused) note(refused);
}

function build(box, keys, size) {
  box.replaceChildren();
  return keys.map(key => {
    const el = make("button", "", "key " + key[2]), words = make("div"), name = make("b", key[1]);
    name.append(make("span"));
    if (key[0]) words.innerHTML = svg(key[0], size);  // our own drawings, never the game's text
    words.append(name);
    el.append(make("i"), make("u"), words);
    let holding = 0;
    const release = () => { clearTimeout(holding); holding = 0; el.classList.remove("holding"); };
    el.addEventListener("pointerdown", event => {
      event.preventDefault();
      if (event.button) return;
      if (!state || !state.where) return note("Waiting for the game");
      if (!state.buttons) return note(state.replay ? "A capture is playing" : "Buttons are off in SETTINGS");
      if (key[6] && isOn(key)) {
        el.classList.add("holding");
        holding = setTimeout(() => { release(); press(el, key); }, HOLD_MS);
      } else press(el, key);
    });
    el.addEventListener("pointerup", () => { if (holding) note("Hold it to switch off"); release(); });
    for (const name of ["pointercancel", "pointerleave"]) el.addEventListener(name, release);
    el.addEventListener("contextmenu", event => event.preventDefault());
    box.append(el);
    dress(el);
    return el;
  });
}
let keys = [], keyElements = [];
function lay(wanted) {
  if (keys === wanted) return;
  keys = wanted;
  toggle($("keys"), "gestures", wanted === FOOT_KEYS);
  keyElements = build($("keys"), wanted, wanted === FOOT_KEYS ? 34 : 31);
}
const quickHelmet = build($("quick"), FOOT_KEYS.slice(0, 4), 32)[0];
const HELMET_AT = { hand: "In the hand", belt: "On the belt", stored: "Stored" };
const helmetSays = helmet => !helmet ? "On or off" : helmet.on ? "On" : HELMET_AT[helmet.where] || "Off";

const plates = [0, 1, 2, 3].map(() => {
  const el = make("div", "", "plate"), words = make("div");
  words.append(make("b"), make("span"));
  el.append(make("i"), words);
  $("plates").append(el);
  return el;
});
function plate(index, name, text, look, icon = "") {
  const el = plates[index], title = el.querySelector("b");
  el.style.display = "";
  for (const one of ["on", "moving", "alert"]) toggle(el, one, one === look);
  toggle(el, "strong", name === "SCM" || name === "NAV");
  if (title.dataset.name !== name) {
    title.dataset.name = name;
    title.innerHTML = icon ? svg(icon, 19) : "";
    title.prepend(name);
    dress(title);
  }
  say(el.querySelector("span"), text);
}
function figures(list) {
  const key = JSON.stringify(list);
  if (said.get("figures") === key) return;
  said.set("figures", key);
  $("figures").replaceChildren(...list.map(([name, value, look = "", extra = ""]) => {
    const el = make("div", name, extra);
    el.append(make("b", value, look));
    return el;
  }));
}

/* ---- a state ---- */
const WARNINGS = { targeted: ["TARGETED", "somebody has selected you"], locked: ["LOCKED", "a missile is locking on you"], missile: ["MISSILE", "incoming"] };
let blinking = 0, warned = "";
function warn(warning) {
  const { name, full } = warning;
  for (const one in WARNINGS) toggle(body, one, full && one === name);
  toggle(body, "alarm", full);
  toggle(body, "framed", name && !full);
  if (full) { say($("warning"), WARNINGS[name][0]); say($("warning-says"), WARNINGS[name][1]); }
  if (name === "missile" && warned !== name && navigator.userActivation?.hasBeenActive) navigator.vibrate?.([200, 100, 200, 100, 200]);
  warned = name;
  if (name === "missile" && !blinking) blinking = setInterval(() => body.classList.toggle("blink"), 250);
  if (name !== "missile" && blinking) { clearInterval(blinking); blinking = 0; body.classList.remove("blink"); }
}

function waiting(what, why = "") {
  toggle(body, "nothing", true);
  say($("waiting-for"), what);
  say($("waiting-says"), why);
}

function showShip(ship) {
  const bar = body.classList.contains("bar"), jump = ship.jump, travelling = jump && jump.state === "travelling";
  say(tabs[0], "Ship");
  say($("first-name"), "Hull");
  say($("first-figure"), ship.hull == null ? NONE : String(ship.hull), ship.hull == null ? "" : "%");
  toggle($("first-figure"), "three", ship.hull === 100);
  level($("first-figure"), ship.hull, 50, 25);
  say($("ceiling"), "");
  say($("who"), ship.name || "Ship");
  const second = $("second-figure"), far = ship.altitude != null && ship.altitude >= 1e4;
  toggle(second, "low", false);
  toggle(second, "critical", false);
  toggle(second, "long", !jump && far);
  toggle(body, "jump", jump);
  toggle(body, "alone", !jump && ship.altitude == null);
  if (jump) {
    say($("second-name"), travelling ? `Arriving at ${jump.to || "the destination"} in` : `Aligning with ${jump.to || "the destination"}`);
    if (travelling) say(second, jump.eta == null ? NONE : clock(Math.max(0, jump.eta)));
    else say(second, jump.ready == null ? NONE : String(jump.ready), jump.ready == null ? "" : "%");
    say($("climb"), travelling && jump.left != null ? distance(jump.left) + " left" : "");
  } else {
    say($("second-name"), "Altitude");
    if (ship.altitude == null) say(second, NONE);
    else if (far) say(second, (ship.altitude / 1e3).toFixed(1), "km");
    else say(second, thousands(Math.max(0, ship.altitude)), "m");
    const climb = ship.climb || 0;
    say($("climb"), ship.landed ? "Landed" : Math.abs(climb) < 1 ? "" : `${climb < 0 ? "Down" : "Up"} ${thousands(Math.abs(climb))} m/s`);
  }
  const moving = name => ship.moving.includes(name), state3 = value => value ? "on" : "";
  plate(0, "SCM", "Combat", state3(ship.mode === "SCM"));
  plate(1, "NAV", ship.mode === "NAV" && ship.spooling ? "Spooling" : "Travel", ship.mode !== "NAV" ? "" : ship.spooling ? "moving" : "on");
  plate(2, "Lights", ship.on.lights == null ? NONE : ship.on.lights ? "On" : "Off", state3(ship.on.lights), "lights");
  plate(3, "Gear", moving("gear") ? "Moving" : ship.on.gear == null ? NONE : ship.on.gear ? "Down" : "Up", moving("gear") ? "moving" : state3(ship.on.gear), "gear");
  const low = (value, limit) => value != null && value < limit ? "low" : "", count = value => value == null ? NONE : String(value);
  figures([[bar ? "H2" : "Hydrogen", percent(ship.h2), low(ship.h2, 20)], [bar ? "QT" : "Quantum", percent(ship.quantum), low(ship.quantum, 20)],
    [bar ? "Decoy" : "Decoys", count(ship.decoys), low(ship.decoys, 6), "decoys-figure"], ["Noise", count(ship.noise), low(ship.noise, 2)]]);
  say($("decoys-left"), count(ship.decoys));
  say($("actions-figure"), `Hull ${percent(ship.hull)}`);
  say($("actions-who"), ship.name || "Ship");
}

function showFoot(foot) {
  say(tabs[0], "Pilot");
  say($("first-name"), "Health");
  say($("first-figure"), foot.health == null ? NONE : String(foot.health), foot.health == null ? "" : "%");
  toggle($("first-figure"), "three", foot.health === 100);
  level($("first-figure"), foot.health, 50, 25);
  say($("ceiling"), foot.ceiling != null && foot.ceiling < 100 ? `Max ${foot.ceiling} %` : "");
  const alive = foot.health == null ? 0 : foot.health;
  $("alive").style.clipPath = `inset(${100 - alive}% 0 0 0)`;
  level($("alive"), foot.health, 50, 25);
  const where = foot.eva ? "EVA" : foot.seated ? "Seated" : "On foot";
  say($("who"), where);
  say($("actions-who"), where);
  say($("actions-figure"), `Health ${percent(foot.health)}`);
  toggle(body, "alone", false);
  toggle(body, "jump", false);
  say($("second-name"), "Oxygen");
  say($("second-figure"), foot.oxygen == null ? NONE : String(foot.oxygen), foot.oxygen == null ? "" : "%");
  toggle($("second-figure"), "long", false);
  level($("second-figure"), foot.oxygen, 50, 25);
  say($("climb"), "");
  const breathing = foot.oxygen != null && foot.oxygen < 95, helmet = foot.helmet, bare = helmet && !helmet.on;
  toggle(body, "helmeted", helmet && helmet.on);
  toggle(quickHelmet, "on", helmet && helmet.on);
  say(quickHelmet.querySelector("span"), helmet ? helmetSays(helmet) : "");
  plate(0, "Air", foot.breathable == null ? NONE : foot.breathable ? "Breathable" : bare ? "No helmet" : "No air", foot.breathable !== false ? "" : breathing || bare ? "alert" : "on");
  plate(1, "Zone", foot.armistice == null ? NONE : foot.armistice ? "Armistice" : "Not safe", foot.armistice ? "on" : "");
  plate(2, "Crimes", foot.crimes == null ? NONE : foot.crimes ? `Wanted, ${foot.crimes}` : "None", foot.crimes ? "alert" : "");
  plates[3].style.display = "none";
  const need = value => value == null ? "" : value <= 5 ? "critical" : value <= 15 ? "low" : "";
  figures([["Food", percent(foot.food), need(foot.food)], ["Drink", percent(foot.drink), need(foot.drink)],
    ["Heart", foot.heart == null ? NONE : String(foot.heart)], ["Outside", foot.outside == null ? NONE : foot.outside + " \u00b0C"]]);
}

// "Neutralize 0/3" and "Neutralize 1/3" are the same objective.
const bare = text => text.toLowerCase().replace(/\d+\s*\/\s*\d+/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const amount = (done, total) => total ? `${done} of ${total}` : "";
let timeLeft = null;
function showMission(next) {
  const { mission, others, ended } = next, box = $("contract");
  say($("giver"), mission && mission.giver || (others.length ? `${others.length} accepted` : ""));
  const seconds = !mission || mission.ends == null ? null : Math.max(0, Math.round(mission.ends - Date.now() / 1000));
  if (seconds != null && timeLeft) say(timeLeft, clock(seconds));  // in its place: made anew, the list would go back to its top
  const key = JSON.stringify([mission, others, ended]);
  if (said.get("contract") === key) return;
  said.set("contract", key);
  timeLeft = null;
  const from = box.querySelector(".right")?.scrollTop || 0, parts = [], beside = make("div", "", "right");
  if (mission) {
    const card = make("div", "", "objective"), title = make("div", "", "title");
    title.append(make("span", mission.title), make("b", amount(mission.done, mission.total)));
    card.append(title, make("div", mission.objective || "No objective in sight", "text"));
    if (seconds != null) {
      const left = make("div", "Time left ", "left");
      timeLeft = make("b");
      say(timeLeft, clock(seconds));
      left.append(timeLeft);
      card.append(left);
    }
    parts.push(card, beside);
    if (mission.objectives.length) {
      const list = make("div", "", "list"), now = bare(mission.objective);
      for (const one of mission.objectives) {
        const row = make("div", "", one.state + (one.state === "pending" && bare(one.text) === now ? " now" : "")), words = make("span", one.text);
        if (one.optional) words.append(make("em", " (optional)"));
        row.append(make("i"), words);
        list.append(row);
      }
      beside.append(list);
    }
  } else if (!others.length) {
    const empty = make("div", "", "empty");
    empty.append(make("b", "No mission"), "Track a contract in the mobiGlas and it shows here.");
    parts.push(empty);
  }
  if (others.length || ended) {
    const rest = make("div", "", "others");
    const add = (title, right, under) => {
      const row = make("div");
      row.append(make("b", title), make("u", right));
      if (under) row.append(make("span", under));
      rest.append(row);
    };
    if (ended) add(ended.title, ended.how === "completed" ? "Completed" : "Failed");
    for (const one of others) add(one.title, amount(one.done, one.total), one.objective);
    (mission ? beside : { append: el => parts.push(el) }).append(rest);
  }
  box.replaceChildren(...parts);
  beside.scrollTop = from;
}

/* ---- the group (helpers.web.group) ---- */
const DOING = { flying: "Flying", missile: "Missile incoming", disabled: "Disabled", down: "Down", landed: "Landed", quantum: "In a jump", tunnel: "In a jump gate",
  seated: "Seated", foot: "On foot", menu: "At the menu", loading: "Loading" };
const ALONE = {
  off: ["No group", "Join one in the GROUPS tab of scDashBoard."], connecting: ["Connecting", "The group's server has not answered yet."],
  error: ["No connection", "The group's server cannot be reached. It is tried again by itself."], connected: ["Nobody else", "Whoever joins this group shows here."],
};
function pilotCard(pilot, mine) {
  const card = make("div", "", "pilot " + pilot.trouble), words = make("div"), figure = pilot.hull ?? pilot.health;
  toggle(card, "away", pilot.here === false || figure == null);
  const name = make("b");
  if (pilot.wing) name.append(make("em", String(pilot.wing), pilot.wing === mine ? "mine" : ""));
  name.append(make("span", pilot.name));
  words.append(name);
  const doing = pilot.state === "seated" && pilot.role ? pilot.role : pilot.state === "foot" && pilot.eva ? "EVA" : DOING[pilot.state];
  const line = make("span", "", "doing");
  line.append(make("i", doing));
  if (pilot.state === "flying" && pilot.mode) line.append(make("i", pilot.mode));
  if (!pilot.air) line.append(make("i", "No air"));
  if (pilot.hull != null && pilot.health != null && pilot.health < 100) line.append(make("i", `Health ${pilot.health} %`));
  if (pilot.here === false) line.append(make("i", "Another server"));
  words.append(line);
  const where = make("span", "", "where");
  if (pilot.ship && figure != null) where.append(make("i", pilot.ship, "ship"));
  if (pilot.place) where.append(make("i", pilot.place));
  if (where.childNodes.length) words.append(where);
  card.append(words);
  if (figure != null) {
    const number = make("div", "", "figure");
    number.append(make("strong", String(figure)), make("small", pilot.hull != null ? "Hull" : "Health"));
    card.append(number);
  }
  return card;
}
/* Who created the group puts its pilots in wings: one touches the pilots, and then the wing. */
const WINGS = [1, 2, 3, 4, 0], picked = new Set();
let sorting = false, last = null;
function wingsPage(group) {
  const all = [{ name: group.me, wing: group.wing, me: true }, ...group.pilots.map(({ name, wing }) => ({ name, wing, me: false })).sort((a, b) => a.name.localeCompare(b.name))];
  for (const name of picked) if (!all.some(one => one.name === name)) picked.delete(name);
  const key = JSON.stringify([group.name, all, [...picked]]), box = $("pilots");
  if (said.get("group") === key) return;
  said.set("group", key);
  const from = box.scrollTop;
  box.replaceChildren(...all.map(one => {
    const button = make("button", "", "person" + (picked.has(one.name) ? " picked" : ""));
    if (one.wing) button.append(make("em", String(one.wing), one.wing === group.wing ? "mine" : ""));
    button.append(make("span", one.name));
    if (one.me) button.append(make("small", "You"));
    button.addEventListener("click", () => { if (!picked.delete(one.name)) picked.add(one.name); wingsPage(last); });
    return button;
  }));
  box.scrollTop = from;
  toggle($("wings"), "ready", picked.size > 0);
}
function move(wing) {
  if (!picked.size) return note("Touch the pilots first, and then the wing");
  const who = [...picked];
  picked.clear();
  wingsPage(last);
  fetch("wing", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ who, wing }) })
    .then(answer => answer.json()).then(({ why }) => { if (why) note("Only who created the group moves people"); }).catch(() => note("Cannot reach the PC"));
}
for (const wing of WINGS) {
  const button = make("button", wing ? `Wing ${wing}` : "No wing");
  button.addEventListener("click", () => move(wing));
  $("wings").append(button);
}
$("sort-out").addEventListener("click", () => { sorting = !sorting; picked.clear(); said.delete("group"); $("pilots").scrollTop = 0; showGroup(last); });
function showGroup(group) {
  last = group;
  sorting = sorting && group.leads;
  toggle($("group"), "leads", group.leads);
  toggle($("group"), "sorting", sorting);
  say($("sort-out"), sorting ? "Done" : "Wings");
  say($("group-wing"), group.wing && !sorting ? `Your wing: ${group.wing}` : "");
  toggle(tabs[3], "calls", group.pilots.some(pilot => pilot.trouble === "missile" && pilot.here !== false));
  if (sorting) return wingsPage(group);
  const key = JSON.stringify(group), box = $("pilots");
  if (said.get("group") === key) return;
  said.set("group", key);
  say($("group-name"), group.name || "Group");
  say($("group-count"), group.pilots.length ? `${group.pilots.length + 1} pilots` : "");
  const from = box.scrollTop;
  if (group.pilots.length) box.replaceChildren(...group.pilots.map(pilot => pilotCard(pilot, group.wing)));
  else {
    const empty = make("div", "", "empty"), [title, why] = ALONE[group.state] || ALONE.off;
    empty.append(make("b", title), make("span", why));
    box.replaceChildren(empty);
  }
  box.scrollTop = from;
}

const LINKS = {
  no_game: ["Waiting for the game", "Its telemetry is not there yet"], waiting: ["Waiting for the game", "Connected, and nothing comes yet"],
  passphrase: ["The game asks for its passphrase", "scDashBoard has another one: open its STATUS tab"],
};
/* Draws one state. The tests and the pictures call it too. */
function show(next) {
  state = next;
  toggle(body, "replay", next.replay);
  toggle(body, "buttons-off", next.where && !next.buttons);
  warn(next.warning);
  draw(next.art);
  if (next.group) showGroup(next.group);
  if (!next.where) {
    if (next.link === "live") waiting("Waiting for the game", "Nobody is flying nor walking: a menu, or it is loading");
    else waiting(...LINKS[next.link] || LINKS.no_game);
    return;
  }
  toggle(body, "nothing", false);
  toggle(body, "foot", next.where === "foot");
  say($("place"), next.place || "");
  lay(next.where === "foot" ? FOOT_KEYS : SHIP_KEYS);
  if (next.ship) showShip(next.ship);
  if (next.foot) showFoot(next.foot);
  keyElements.forEach((el, index) => {
    const key = keys[index], on = isOn(key), going = next.ship && (next.ship.moving.includes(key[3]) || key[3] === "nav" && on && next.ship.spooling);
    toggle(el, "on", on);
    toggle(el, "moving", going);
    say(el.querySelector("span"), key[3] === "helmet" ? helmetSays(next.foot && next.foot.helmet) : going ? key[3] === "nav" ? "Spooling" : "Moving" : key[3] && on == null ? "" : key[4][on ? 0 : 1]);
  });
  showMission(next);
}
window.show = show;
setInterval(() => { if (state && state.where && state.mission && state.mission.ends != null) showMission(state); }, 1000);

/* ---- on a touch screen of the PC where one plays (helpers/web/touch_screen.py) ----
   A window of the app is over this page and takes the touches, for if the browser had them the game
   would lose the keyboard. They come in the stream, and here they are what a finger would have done. */
const SCREEN = new URLSearchParams(location.search).get("screen") || "";
const HOME = SCREEN ? "/screen/" + encodeURIComponent(SCREEN) : "/";
const fingers = new Map();
let mouseOut = null;
const act = (el, type, id, x, y) => el.dispatchEvent(new PointerEvent(type, { bubbles: type !== "pointerleave", cancelable: true, clientX: x, clientY: y, pointerId: id + 10, pointerType: "touch", isPrimary: true }));
const buttonAt = (x, y) => document.elementFromPoint(x, y)?.closest("button");
function scroller(el) {
  for (; el && el !== body; el = el.parentElement) if (el.scrollHeight > el.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(el).overflowY)) return el;
  return null;
}
function showMouse(out) {
  if (mouseOut === out) return;
  if (mouseOut !== null && !out) note("The mouse can come in");
  mouseOut = out;
  toggle($("mouse"), "chosen", out);
  $("mouse").textContent = out ? "Unlock mouse" : "Lock mouse";
  toggle(body, "mouse-out", out);  // and it stays said, with how to undo it
  fit();
}
function touched(what) {
  if (what.t === "mouse") return showMouse(what.out);
  if (what.t === "wheel") { const box = body.dataset.page === "group" ? $("pilots") : scroller($("contract").querySelector(".right")) || $("contract"); box.scrollTop += what.by; return; }
  const x = what.x * innerWidth, y = what.y * innerHeight;
  if (what.t === "down") {
    const el = document.elementFromPoint(x, y);
    if (!el) return;
    fingers.set(what.id, { el, button: el.closest("button"), box: scroller(el), from: y, y, moved: false });
    act(el, "pointerdown", what.id, x, y);
    return;
  }
  const finger = fingers.get(what.id);
  if (!finger) return;
  if (what.t === "move") {
    if (finger.button && buttonAt(x, y) !== finger.button) { act(finger.button, "pointerleave", what.id, x, y); finger.button = null; }
    if (finger.box && (finger.moved || Math.abs(y - finger.from) > 12)) { finger.moved = true; finger.box.scrollTop -= y - finger.y; }
    finger.y = y;
    return;
  }
  fingers.delete(what.id);
  if (what.t === "cancel") { if (finger.button) act(finger.button, "pointerleave", what.id, x || 0, y || 0); return; }
  act(finger.el, "pointerup", what.id, x, y);
  if (finger.button && !finger.moved && buttonAt(x, y) === finger.button) finger.button.click();
}
window.touched = touched;
if (SCREEN) {
  body.classList.add("screen");
  showMouse(false);
  for (const id of ["mouse", "mouse-sign"]) $(id).addEventListener("click", () => fetch("mouse", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ screen: SCREEN }) }).catch(() => note("Cannot reach the PC")));
}

/* ---- the stream ---- */
const SILENCE_MS = 3000, AGAIN_MS = 2000;
let stream = null, heard = 0, again = 0;
function lost() {
  if (stream) stream.close();
  stream = null;
  state = null;
  fingers.clear();
  warn({ name: "", full: false });
  toggle(body, "replay", false);
  waiting("Cannot reach the PC", "It comes back by itself: see that scDashBoard is open");
  clearTimeout(again);
  again = setTimeout(connect, AGAIN_MS);
}
function connect() {
  clearTimeout(again);
  if (stream) stream.close();
  heard = Date.now();
  stream = new EventSource("stream" + (SCREEN ? "?screen=" + encodeURIComponent(SCREEN) : ""));
  stream.addEventListener("touch", event => { heard = Date.now(); touched(JSON.parse(event.data)); });
  stream.onmessage = event => { heard = Date.now(); show(JSON.parse(event.data)); };
  stream.addEventListener("beat", () => { heard = Date.now(); });
  stream.onerror = () => {
    if (stream && stream.readyState === EventSource.CLOSED) location.replace(HOME);  // it answered, and said no: the code is another
    else lost();
  };
}
setInterval(() => { if (stream && Date.now() - heard > SILENCE_MS) lost(); }, 500);  // a line that died says nothing
document.addEventListener("visibilitychange", () => { if (!document.hidden && !window.STILL) connect(); });

// The screen of the phone stays on, where the browser lets a page of the home network ask for it.
const awake = async () => { try { await navigator.wakeLock?.request("screen"); } catch { /* it does not */ } };
document.addEventListener("visibilitychange", () => { if (!document.hidden) awake(); });
addEventListener("pointerdown", awake, { once: true });

let first = "main";
try { first = localStorage.getItem("page") || first; } catch { /* a private window keeps nothing */ }
body.dataset.page = ["main", "actions", "mission", "group"].includes(first) ? first : "main";
addEventListener("resize", () => { fit(); if (state) show(state); });
fit();
lay(SHIP_KEYS);
waiting("Waiting for the game");
if (!window.STILL) connect();
