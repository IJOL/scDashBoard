/* MY PANEL: the page that everyone arranges. A grid of pieces (parts/pieces.js), each where its layout says (layouts.js). To change it, one
   touches a piece and then where it goes; there is no dragging, for a finger on the touch screen of the PC comes through the app. */
import { $, html, nothing, render, repeat } from "../lib/dom.js";
import { note } from "../lib/note.js";
import { now } from "../lib/now.js";
import { PIECES } from "../parts/pieces.js";
import { asAtFirst, fits, grid, isOf, learn, nameOf, read, save, sizeAt } from "./layouts.js";

let editing = false, side = "ship", pieces = [], shown = "", picked = -1, adding = null;  // adding: the [column, row] where a new one goes
const redraw = () => { if (now.state) draw(now.state); };
const again = () => { shown = ""; redraw(); };
function edit(on) {
  [editing, picked, adding] = [on, -1, null];
  $("edit-own").classList.toggle("chosen", on);
  again();
}
$("edit-own").addEventListener("click", () => edit(!editing));
/* Another page is opened: what was being arranged is as it was left. */
export function leave() { if (editing) edit(false); }

function put(wanted) {
  if (!fits(pieces, picked, wanted)) return false;
  pieces[picked] = wanted;
  save(side, pieces);
  return true;
}
function cellTouched(x, y) {
  if (picked < 0) { adding = [x, y]; redraw(); return; }
  const [kind, , , w, h] = pieces[picked], [columns, rows] = grid();
  if (!put([kind, Math.min(x, columns - w), Math.min(y, rows - h), w, h]) && !put([kind, x, y, w, h])) return note("It does not fit there: make it smaller, or move another one");
  redraw();
}
function resize(wide, high) {
  const [kind, x, y, w, h] = pieces[picked], wanted = [kind, x, y, w + wide, h + high];
  if (wanted[3] < 1 || wanted[4] < 1) return;
  if (!put(wanted) && !put([kind, x - Math.max(0, wide), y - Math.max(0, high), wanted[3], wanted[4]])) return note("There is no room: move or take away what is beside it");
  redraw();
}
function add(kind) {
  const [x, y] = adding, size = sizeAt(pieces, x, y, PIECES[kind].columns, PIECES[kind].rows);
  adding = null;
  if (size) { pieces.push([kind, x, y, ...size]); picked = pieces.length - 1; save(side, pieces); }
  redraw();
}
function remove() { pieces.splice(picked, 1); picked = -1; save(side, pieces); redraw(); }
function turn(to) { [side, picked, adding] = [to, -1, null]; again(); }

const tool = (text, act, look = "") => html`<button class=${look} @click=${act}>${text}</button>`;
const count = (name, value, less, more) => html`<span>${name}</span>${tool("\u2212", less, "step")}<i>${value}</i>${tool("+", more, "step")}`;
function tools() {
  if (adding) return html`<em>The dim ones are on it already</em>`;
  if (picked < 0 || !pieces[picked]) return html`<em>Touch a piece to change it, or a + to add one</em>${tool("In a ship", () => turn("ship"), side === "ship" ? "main-one" : "")}${tool("On foot", () => turn("foot"), side === "foot" ? "main-one" : "")}${
    tool("As at first", async () => { if (await asAtFirst(side)) again(); })}${tool("Done", () => edit(false), "main-one")}`;
  const [kind, , , w, h] = pieces[picked];
  return html`<b>${PIECES[kind] ? PIECES[kind].name : kind}</b>${count("Width", w, () => resize(-1, 0), () => resize(1, 0))}${count("Height", h, () => resize(0, -1), () => resize(0, 1))}${tool("Take away", remove)}${tool("Done", () => { picked = -1; redraw(); }, "main-one")}`;
}
function catalogue() {
  const there = new Set(pieces.map(([kind]) => kind)), kinds = Object.keys(PIECES).filter(kind => !PIECES[kind].of || PIECES[kind].of === side);
  return html`<div class="catalogue"><div class="catalogue-head"><b>What goes here</b>${tool("Back", () => { adding = null; redraw(); }, "main-one")}</div><div class="choices">${kinds.map(kind => tool(PIECES[kind].name, () => add(kind), there.has(kind) ? "there" : ""))}</div></div>`;
}
/* Somebody touches one of these to put a piece there. */
function cells([columns, rows]) {
  return Array.from({ length: columns * rows }, (_, at) => [at % columns, Math.floor(at / columns)]).map(([x, y]) => html`<button class="cell" style=${`grid-area:${y + 1} / ${x + 1}`} @click=${() => cellTouched(x, y)}>${picked < 0 ? "+" : ""}</button>`);
}
function bit([kind, x, y, w, h], at, nth, next) {
  const warned = kind === "flight" && (next.warning.full || !next.where);
  return html`<div class=${`bit ${kind.replace(/\d+$/, "")}${warned ? " warned" : ""}`} style=${`grid-area:${y + 1} / ${x + 1} / span ${h} / span ${w}`}>${PIECES[kind].draw(next, nth)}${
    editing ? html`<button class=${at === picked ? "grip picked" : "grip"} @click=${() => { picked = picked === at ? -1 : at; redraw(); }}></button>` : nothing}</div>`;
}

export function draw(next) {
  learn(again);
  if (!editing && next.where) side = next.where;
  const wanted = editing && shown ? shown : nameOf(side, next);  // nothing changes its place while it is being arranged
  if (shown !== wanted || editing && !isOf(shown, side)) {
    if (shown) [picked, adding] = [-1, null];  // the window has been turned: what was being touched is of the other shape
    shown = nameOf(side, next);
    pieces = read(side, shown);
  }
  const [columns, rows] = grid(), times = {};
  const there = pieces.map((one, at) => ({ one, at, nth: times[one[0]] = (times[one[0]] ?? -1) + 1 })).filter(({ one: [kind] }) => PIECES[kind]);  // one of another version has no piece
  $("own").classList.toggle("editing", editing);
  render(html`<div id="own-grid" style=${`grid-template:${adding ? "none" : `repeat(${rows}, minmax(0, 1fr)) / repeat(${columns}, minmax(0, 1fr))`}`}>${adding ? catalogue() : html`${editing ? cells([columns, rows]) : nothing}${repeat(there, ({ one: [kind], nth }) => `${kind} ${nth}`, ({ one, at, nth }) => bit(one, at, nth, next))}`}</div>
    <div id="own-tools">${editing ? tools() : nothing}</div>`, $("own"));
}
