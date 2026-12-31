/* MY PANEL: the page that everyone arranges (helpers.web.layouts). A grid of pieces, for each device,
   each shape of window, and for the ship and on foot. One touches a piece and then where it goes; there
   is no dragging, for a finger on the touch screen of the PC comes through the app. */
import { groupPiece } from "./group.js";
import { instruments } from "./instruments.js";
import { wayOf } from "./locations.js";
import { $, FOOT_KEYS, NONE, SCREEN, SHIP_KEYS, WARNINGS, body, build, climbing, clock, make, nearness, note, say, tellKey, thousands, toggle, underneath } from "./panel.js";

const GRID = { desk: [16, 10], bar: [12, 4], wide: [8, 4], tall: [4, 8] };
const DEFAULTS = {
  "desk-ship": "shields,0,0,4,4;hull,4,0,2,2;speed,6,0,3,2;height,9,0,3,2;flight,4,2,8,2;contract,12,0,4,4;signals,0,4,6,2;systems,6,4,3,2;aids,9,4,3,2;everybody,12,4,4,3;map,12,7,4,3;key0,0,6,1,1;key2,1,6,1,1;key3,2,6,1,1;key4,3,6,1,1;key5,4,6,1,1;key6,5,6,1,1;key7,6,6,1,1;key8,7,6,1,1;key9,8,6,1,1;key1,0,7,1,1;key10,1,7,1,1;key11,2,7,1,1;key12,3,7,1,1;key13,4,7,1,1;key14,5,7,1,1;key15,6,7,1,1;key16,7,7,1,1;key17,8,7,1,1;guns,9,6,3,2;drive,0,8,4,2;where,4,8,4,2;server,8,8,4,2",
  "desk-foot": "figure,0,0,4,6;health,4,0,3,2;oxygen,7,0,3,2;heart,10,0,2,2;vitals,4,2,8,2;foot0,4,4,2,1;foot1,6,4,2,1;foot2,8,4,2,1;foot3,10,4,2,1;foot4,4,5,1,1;foot5,5,5,1,1;foot6,6,5,1,1;foot7,7,5,1,1;foot8,8,5,1,1;foot9,9,5,1,1;foot10,10,5,1,1;foot11,11,5,1,1;foot12,4,6,1,1;foot13,5,6,1,1;foot14,6,6,1,1;foot15,7,6,1,1;foot16,8,6,1,1;foot17,9,6,1,1;foot18,10,6,1,1;foot19,11,6,1,1;squadmore,4,7,8,3;where,0,6,4,2;server,0,8,4,2;contract,12,0,4,4;everybody,12,4,4,3;map,12,7,4,3",
  "desk-ship-alone": "shields,0,0,4,4;hull,4,0,2,2;speed,6,0,3,2;height,9,0,3,2;flight,4,2,8,2;contract,12,0,4,4;signals,0,4,6,2;systems,6,4,3,2;aids,9,4,3,2;map,12,4,4,3;vitals,12,7,4,3;key0,0,6,1,1;key2,1,6,1,1;key3,2,6,1,1;key4,3,6,1,1;key5,4,6,1,1;key6,5,6,1,1;key7,6,6,1,1;key8,7,6,1,1;key9,8,6,1,1;key1,0,7,1,1;key10,1,7,1,1;key11,2,7,1,1;key12,3,7,1,1;key13,4,7,1,1;key14,5,7,1,1;key15,6,7,1,1;key16,7,7,1,1;key17,8,7,1,1;guns,9,6,3,2;drive,0,8,4,2;where,4,8,4,2;server,8,8,4,2",
  "desk-foot-alone": "figure,0,0,4,6;health,4,0,3,2;oxygen,7,0,3,2;heart,10,0,2,2;vitals,4,2,8,2;foot0,4,4,2,1;foot1,6,4,2,1;foot2,8,4,2,1;foot3,10,4,2,1;foot4,4,5,1,1;foot5,5,5,1,1;foot6,6,5,1,1;foot7,7,5,1,1;foot8,8,5,1,1;foot9,9,5,1,1;foot10,10,5,1,1;foot11,11,5,1,1;foot12,4,6,1,1;foot13,5,6,1,1;foot14,6,6,1,1;foot15,7,6,1,1;foot16,8,6,1,1;foot17,9,6,1,1;foot18,10,6,1,1;foot19,11,6,1,1;map,4,7,8,3;where,0,6,4,2;server,0,8,4,2;contract,12,0,4,10",
  "bar-ship": "hull,0,0,2,2;shields,2,0,2,3;height,0,2,2,2;decoys,2,3,1,1;noise,3,3,1,1;key0,4,0,1,1;key1,5,0,1,1;key9,6,0,1,1;key7,7,0,1,1;key2,4,1,1,1;key3,5,1,1,1;key4,6,1,1,1;key5,7,1,1,1;key6,4,2,1,1;key8,5,2,1,1;key12,6,2,1,1;key14,7,2,1,1;key10,4,3,1,1;key11,5,3,1,1;key15,6,3,1,1;key17,7,3,1,1;everybody,8,0,4,4",
  "bar-foot": "health,0,0,2,2;oxygen,0,2,2,2;air,2,0,1,1;zone,3,0,1,1;crimes,2,1,1,1;outside,3,1,1,1;food,2,2,1,1;drink,3,2,1,1;heart,2,3,2,1;foot0,4,0,1,1;foot1,5,0,1,1;foot2,6,0,1,1;foot3,7,0,1,1;foot4,4,1,1,1;foot5,5,1,1,1;foot6,6,1,1,1;foot7,7,1,1,1;foot8,4,2,1,1;foot9,5,2,1,1;foot10,6,2,1,1;foot11,7,2,1,1;foot12,4,3,1,1;foot13,5,3,1,1;foot14,6,3,1,1;foot19,7,3,1,1;everybody,8,0,4,4",
  "wide-ship": "hull,0,0,2,2;height,0,2,2,2;key0,2,0,1,1;key1,3,0,1,1;key7,4,0,1,1;key2,2,1,1,1;key3,3,1,1,1;key4,4,1,1,1;key5,2,2,1,1;key6,3,2,1,1;key9,4,2,1,1;decoys,2,3,1,1;noise,3,3,1,1;key15,4,3,1,1;everybody,5,0,3,4",
  "wide-foot": "health,0,0,2,2;oxygen,0,2,2,2;foot0,2,0,1,1;foot1,3,0,1,1;foot2,4,0,1,1;foot3,2,1,1,1;air,3,1,1,1;zone,4,1,1,1;foot4,2,2,1,1;foot5,3,2,1,1;foot10,4,2,1,1;food,2,3,1,1;drink,3,3,1,1;heart,4,3,1,1;everybody,5,0,3,4",
  "tall-ship": "hull,0,0,2,2;height,2,0,2,2;key0,0,2,1,1;key1,1,2,1,1;key6,2,2,1,1;key7,3,2,1,1;key2,0,3,1,1;key3,1,3,1,1;key4,2,3,1,1;key5,3,3,1,1;everybody,0,4,4,4",
  "tall-foot": "health,0,0,2,2;oxygen,2,0,2,2;foot0,0,2,1,1;foot1,1,2,1,1;foot2,2,2,1,1;foot3,3,2,1,1;air,0,3,1,1;food,1,3,1,1;drink,2,3,1,1;heart,3,3,1,1;everybody,0,4,4,4",
};
const own = $("own"), grid = $("own-grid"), tools = $("own-tools");
let layouts = {}, asked = false, editing = false, side = "ship", pieces = [], shown = "", picked = -1, adding = null, last = null, bits = [];

/* ---- the pieces: name, where they are for, their size at first, how they are made ----
   `made(box)` gives what tells them a state. */
function number(title, value, unit = "", look = () => "", under = null) {
  return box => {
    const label = make("div", "", "bit-label"), figure = make("div", "", "bit-figure");
    box.append(label, figure);
    const beneath = under && underneath(box, under);
    return next => {
      if (beneath) beneath(next);
      const now = value(next), text = now == null ? NONE : String(now), mark = now == null ? "" : typeof unit === "function" ? unit(next) : unit, how = now == null ? "" : look(next);
      say(label, typeof title === "function" ? title(next) : title);
      toggle(label, "alarmed", next.warning.full && typeof title === "function" && title(next) === WARNINGS[next.warning.name]?.[0]);
      say(figure, text, mark);
      figure.style.setProperty("--n", Math.max(2, text.length + (mark ? .45 * mark.length : 0)));
      toggle(figure, "low", how === "low");
      toggle(figure, "critical", how === "critical");
    };
  };
}
const under = (value, low, critical) => value == null ? "" : value < critical ? "critical" : value < low ? "low" : "";
const ship = get => next => next.ship ? get(next.ship) : null, foot = get => next => next.foot ? get(next.foot) : null;
const alarmed = name => next => next.warning.full && WARNINGS[next.warning.name] ? WARNINGS[next.warning.name][0] : name;  // the word of a warning takes the place of the title
const far = one => one.altitude != null && one.altitude >= 1e4;
function words(title, get) {
  return box => {
    const label = make("div", "", "bit-label"), text = make("div", "", "bit-words");
    box.append(label, text);
    return next => { say(label, title); const [now, how] = get(next); say(text, now); toggle(text, "low", how === "low"); };
  };
}
function button(keys, index) {
  return box => {
    const key = keys[index], [el] = build(box, [key], 30);
    return next => tellKey(el, key, next);
  };
}
function list(which, detail) {
  return box => {
    const inside = make("div", "", "bit-list" + (detail ? " detail" : ""));
    box.append(inside);
    let was = "";
    return next => {
      const now = JSON.stringify([next.group, next.ship && next.ship.hull, next.foot && next.foot.health, body.classList.contains("nothing")]);
      if (now === was) return;
      was = now;
      const from = inside.scrollTop;
      inside.replaceChildren(...groupPiece(which, detail));
      inside.scrollTop = from;
    };
  };
}
const PIECES = {
  hull: ["Hull", "ship", 2, 2, number(alarmed("Hull"), ship(one => one.hull), "%", next => under(next.ship.hull, 50, 25), next => ["", next.ship && next.ship.hull])],
  height: ["Altitude", "ship", 2, 2, number(next => next.ship && next.ship.jump ? "Arrives in" : next.ship && next.ship.sea ? "Over the sea" : "Altitude",
    ship(one => one.jump ? one.jump.eta == null ? null : clock(Math.max(0, one.jump.eta)) : one.altitude == null ? null : far(one) ? (one.altitude / 1e3).toFixed(1) : thousands(Math.max(0, one.altitude))),
    next => next.ship.jump ? "" : far(next.ship) ? "km" : "m", next => next.ship.jump ? "" : nearness(next.ship), next => [next.ship && !next.ship.jump && next.ship.altitude != null ? climbing(next.ship) : "", null])],
  decoys: ["Decoys", "ship", 1, 1, number("Decoys", ship(one => one.decoys), "", next => under(next.ship.decoys, 6, 1))],
  noise: ["Noise", "ship", 1, 1, number("Noise", ship(one => one.noise), "", next => under(next.ship.noise, 2, 0))],
  hydrogen: ["Hydrogen", "ship", 1, 1, number("Hydrogen", ship(one => one.h2), "%", next => under(next.ship.h2, 20, 5))],
  quantum: ["Quantum fuel", "ship", 1, 1, number("Quantum", ship(one => one.quantum), "%", next => under(next.ship.quantum, 20, 5))],
  health: ["Health", "foot", 2, 2, number(alarmed("Health"), foot(one => one.health), "%", next => under(next.foot.health, 50, 25), next => [next.foot && next.foot.ceiling != null && next.foot.ceiling < 100 ? `Max ${next.foot.ceiling} %` : "", next.foot && next.foot.health])],
  oxygen: ["Oxygen", "foot", 2, 2, number("Oxygen", foot(one => one.oxygen), "%", next => under(next.foot.oxygen, 50, 25), next => ["", next.foot && next.foot.oxygen])],
  food: ["Food", "foot", 1, 1, number("Food", foot(one => one.food), "%", next => under(next.foot.food, 16, 6))],
  drink: ["Drink", "foot", 1, 1, number("Drink", foot(one => one.drink), "%", next => under(next.foot.drink, 16, 6))],
  heart: ["Heart", "foot", 1, 1, number("Heart", foot(one => one.heart))],
  outside: ["Outside", "foot", 1, 1, number("Outside", foot(one => one.outside), "\u00b0")],
  air: ["Air", "foot", 1, 1, words("Air", next => { const one = next.foot; return !one || one.breathable == null ? [NONE] : one.breathable ? ["Breathable"] : ["No air", "low"]; })],
  zone: ["Zone", "foot", 1, 1, words("Zone", next => { const one = next.foot; return !one || one.armistice == null ? [NONE] : [one.armistice ? "Armistice" : "Not safe"]; })],
  crimes: ["Crimes", "foot", 1, 1, words("Crimes", next => { const one = next.foot; return !one || one.crimes == null ? [NONE] : one.crimes ? [`Wanted, ${one.crimes}`, "low"] : ["None"]; })],
  place: ["Place", "", 2, 1, words("Place", next => [next.place || NONE])],
  everybody: ["The whole group", "", 4, 4, list("all", false)],
  squad: ["My squad", "", 4, 2, list("mine", false)],
  squadmore: ["My squad, all of it", "", 4, 4, list("mine", true)],
  way: ["The way back", "", 3, 2, box => { const inside = make("div", "", "way-bit"), tell = wayOf(inside); box.append(inside); return next => { if (next.spots) tell(next.spots); }; }],
  mission: ["Mission", "", 3, 2, box => {
    const label = make("div", "", "bit-label"), text = make("div", "", "bit-text"), count = make("div", "", "bit-label");
    box.append(label, text, count);
    return next => {
      const one = next.mission;
      say(label, one ? one.title : "Mission");
      say(text, one ? one.objective || "No objective in sight" : "No mission");
      say(count, one && one.total ? `${one.done} of ${one.total}` : "");
    };
  }],
};
Object.assign(PIECES, instruments);
SHIP_KEYS.forEach((key, index) => { PIECES["key" + index] = [key[1], "ship", 1, 1, button(SHIP_KEYS, index)]; });
FOOT_KEYS.forEach((key, index) => { PIECES["foot" + index] = [key[1], "foot", 1, 1, button(FOOT_KEYS, index)]; });

/* ---- the layouts ---- */
const shape = () => Object.keys(GRID).find(one => body.classList.contains(one));
const place = () => `${shape()}-${side}`;
/* The layout to begin with: on a big screen there is another for who is in no group, where the group's room is
   the map's. Every button is where it was. One that somebody has arranged is the same with company or without. */
const begins = next => layouts[place()] == null && next && next.group && !next.group.pilots.length && DEFAULTS[place() + "-alone"] ? place() + "-alone" : place();
const read = text => text ? text.split(";").map(one => { const [kind, ...at] = one.split(","); return [kind === "ship" ? "shields" : kind, ...at.map(Number)]; }) : [];  // the drawing alone, of before: it has the shields round it now
const written = () => pieces.map(one => one.join(",")).join(";");
const device = (() => {
  if (SCREEN) return "touch";
  try {
    let one = localStorage.getItem("device");
    if (!one) localStorage.setItem("device", one = "d" + Math.random().toString(36).slice(2, 12));
    return one;
  } catch { return "other"; }  // a private window
})();
async function ask(what) {
  try {
    const answer = await fetch("layout", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ device, ...what }) });
    if (!answer.ok) throw 0;
    layouts = (await answer.json()).layouts || {};
    return true;
  } catch { return false; }
}
async function keep() { if (!await ask({ place: place(), pieces: written() })) note("It could not be kept: cannot reach the PC"); }
function fits(index, [, x, y, w, h]) {
  const [columns, rows] = GRID[shape()];
  return x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= columns && y + h <= rows
    && pieces.every(([, a, b, c, d], other) => other === index || x >= a + c || a >= x + w || y >= b + d || b >= y + h);
}
function put(index, wanted) {
  if (!fits(index, wanted)) return false;
  pieces[index] = wanted;
  keep();
  return true;
}

/* ---- drawing them ---- */
function redraw() {
  const [columns, rows] = GRID[shape()];
  grid.style.gridTemplate = `repeat(${rows}, minmax(0, 1fr)) / repeat(${columns}, minmax(0, 1fr))`;
  grid.replaceChildren();
  bits = [];
  if (editing) for (let y = 0; y < rows; y++) for (let x = 0; x < columns; x++) {
    const cell = make("button", picked < 0 ? "+" : "", "cell");
    cell.style.gridArea = `${y + 1} / ${x + 1}`;
    cell.addEventListener("click", () => cellTouched(x, y));
    grid.append(cell);
  }
  pieces.forEach(([kind, x, y, w, h], index) => {
    const piece = PIECES[kind];
    if (!piece) return;  // of another version
    const box = make("div", "", `bit ${kind.replace(/\d+$/, "")}`);
    box.style.gridArea = `${y + 1} / ${x + 1} / span ${h} / span ${w}`;
    bits.push(piece[4](box));
    if (editing) {
      const grip = make("button", "", "grip" + (index === picked ? " picked" : ""));
      grip.addEventListener("click", () => { picked = picked === index ? -1 : index; redraw(); });
      box.append(grip);
    }
    grid.append(box);
  });
  if (editing) toolbar();
  toggle(own, "editing", editing);
  if (last) for (const tell of bits) tell(last);
}
function cellTouched(x, y) {
  if (picked < 0) { adding = [x, y]; catalogue(); return; }
  const [kind, , , w, h] = pieces[picked], [columns, rows] = GRID[shape()];
  if (!put(picked, [kind, Math.min(x, columns - w), Math.min(y, rows - h), w, h]) && !put(picked, [kind, x, y, w, h])) return note("It does not fit there: make it smaller, or move another one");
  redraw();
}
function resize(wide, high) {
  const [kind, x, y, w, h] = pieces[picked], wanted = [kind, x, y, w + wide, h + high];
  if (wanted[3] < 1 || wanted[4] < 1) return;
  if (!put(picked, wanted) && !put(picked, [kind, x - Math.max(0, wide), y - Math.max(0, high), wanted[3], wanted[4]])) return note("There is no room: move or take away what is beside it");
  redraw();
}
const tool = (text, act, look = "") => { const el = make("button", text, look); el.addEventListener("click", act); return el; };
function toolbar() {
  if (picked >= 0 && pieces[picked]) {
    const [kind, , , w, h] = pieces[picked];
    tools.replaceChildren(make("b", PIECES[kind] ? PIECES[kind][0] : kind),
      make("span", "Width"), tool("\u2212", () => resize(-1, 0), "step"), make("i", String(w)), tool("+", () => resize(1, 0), "step"),
      make("span", "Height"), tool("\u2212", () => resize(0, -1), "step"), make("i", String(h)), tool("+", () => resize(0, 1), "step"),
      tool("Take away", () => { pieces.splice(picked, 1); picked = -1; keep(); redraw(); }), tool("Done", () => { picked = -1; redraw(); }, "main-one"));
    return;
  }
  tools.replaceChildren(make("em", "Touch a piece to change it, or a + to add one"), tool("In a ship", () => turn("ship"), side === "ship" ? "main-one" : ""), tool("On foot", () => turn("foot"), side === "foot" ? "main-one" : ""),
    tool("As at first", async () => { if (await ask({ place: place(), pieces: null })) { shown = ""; showOwn(last); } }), tool("Done", () => edit(false), "main-one"));
}
function turn(to) { side = to; picked = -1; adding = null; shown = ""; showOwn(last); }
function catalogue() {
  const box = make("div", "", "catalogue"), there = new Set(pieces.map(one => one[0])), names = Object.keys(PIECES).filter(kind => !PIECES[kind][1] || PIECES[kind][1] === side);
  const head = make("div", "", "catalogue-head");
  head.append(make("b", "What goes here"), tool("Back", () => { adding = null; redraw(); }, "main-one"));
  const choices = make("div", "", "choices");
  for (const kind of names) choices.append(tool(PIECES[kind][0], () => add(kind), there.has(kind) ? "there" : ""));
  box.append(head, choices);
  grid.style.gridTemplate = "none";
  grid.replaceChildren(box);
  tools.replaceChildren(make("em", "The dim ones are on it already"));
}
function add(kind) {
  const [x, y] = adding, [, , w, h] = PIECES[kind];
  const sizes = [];
  for (let a = w; a > 0; a--) for (let b = h; b > 0; b--) sizes.push([a, b]);
  sizes.sort((a, b) => b[0] * b[1] - a[0] * a[1]);  // the largest that has room
  const size = sizes.find(([a, b]) => fits(-1, [kind, x, y, a, b]));
  adding = null;
  if (size && pieces.length < 60) { pieces.push([kind, x, y, ...size]); picked = pieces.length - 1; keep(); }
  redraw();
}
function edit(on) {
  editing = on;
  picked = -1;
  adding = null;
  shown = "";
  toggle($("edit-own"), "chosen", on);
  showOwn(last);
}
$("edit-own").addEventListener("click", () => edit(!editing));

export function showOwn(next) {
  last = next;
  if (body.dataset.page !== "own") { if (editing) edit(false); return; }
  if (!next) return;
  if (!asked) { asked = true; ask({}).then(ok => { asked = ok; shown = ""; showOwn(last); }); }
  if (!editing && next.where) side = next.where;
  const wanted = editing && shown ? shown : begins(next);  // nothing changes its place while it is being arranged
  if (shown !== wanted || editing && !shown.startsWith(place())) {
    shown = begins(next);
    pieces = read(layouts[place()] ?? DEFAULTS[shown]);
    redraw();
    return;
  }
  if (!adding) for (const tell of bits) tell(next);
}
