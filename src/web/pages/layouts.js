/* Where each piece of MY PANEL goes (helpers.web.layouts): a grid, for each device, each shape of window, and for the ship and on foot. A layout
   is kept as one line, "hull,0,0,2,2;key0,4,0,1,1": the piece, its column and its row, and how many of each it takes. */
import { keep, kept } from "../lib/keep.js";
import { note } from "../lib/note.js";
import { ask } from "../lib/pc.js";
import { SCREEN } from "../lib/screen.js";
import { shape } from "../parts/frame.js";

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
const MOST = 60;  // pieces in one
export const grid = () => GRID[shape()];

const fresh = "d" + Math.random().toString(36).slice(2, 12);
const device = SCREEN ? "touch" : kept("device") || (keep("device", fresh) ? fresh : "other");  // in a private window it is any other
let layouts = {}, sent = 0, answered = 0;
async function told(what) {
  const mine = ++sent, answer = await ask("layout", { device, ...what });
  if (answer && mine > answered) { answered = mine; layouts = answer.layouts || {}; }  // one that comes late, after a newer one, is old
  return !!answer;
}
/* Whether the PC has given the ones of this device; it is asked again after a while, when it has not. */
const AGAIN_MS = 2000;
let known = false, asking = false, asked = -AGAIN_MS;
export function learn(done) {
  if (known || asking || performance.now() - asked < AGAIN_MS) return;
  asking = true;
  told({}).then(ok => { known = ok; asking = false; asked = performance.now(); if (ok) done(); });
}

const placeOf = side => `${shape()}-${side}`;
/* The name of the one that is to be seen. On a big screen there is another to begin with for who is in no group, where the group's room is
   the map's. Every button is where it was. One that somebody has arranged is the same with company or without. */
export function nameOf(side, next) {
  const place = placeOf(side);
  return layouts[place] == null && next.group && !next.group.pilots.length && DEFAULTS[`${place}-alone`] ? `${place}-alone` : place;
}
export const isOf = (name, side) => name.startsWith(placeOf(side));
/* Its pieces: [kind, column, row, columns, rows]. */
export function read(side, name) {
  const text = layouts[placeOf(side)] ?? DEFAULTS[name];
  return text ? text.split(";").map(one => { const [kind, ...at] = one.split(","); return [kind === "ship" ? "shields" : kind, ...at.map(Number)]; }) : [];  // the drawing alone, of before: it has the shields round it now
}
export async function save(side, pieces) {
  if (!await told({ place: placeOf(side), pieces: pieces.map(one => one.join(",")).join(";") })) note("It could not be kept: cannot reach the PC");
}
export const asAtFirst = side => told({ place: placeOf(side), pieces: null });

/* Whether a piece has room there, with the others where they are; `at` is its number among them. */
export function fits(pieces, at, [, x, y, w, h]) {
  const [columns, rows] = grid();
  return x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= columns && y + h <= rows
    && pieces.every(([, a, b, c, d], other) => other === at || x >= a + c || a >= x + w || y >= b + d || b >= y + h);
}
/* The largest size up to `w` x `h` that has room at a place, or undefined. */
export function sizeAt(pieces, x, y, w, h) {
  const sizes = [];
  for (let a = w; a > 0; a--) for (let b = h; b > 0; b--) sizes.push([a, b]);
  sizes.sort((a, b) => b[0] * b[1] - a[0] * a[1]);
  return pieces.length < MOST ? sizes.find(([a, b]) => fits(pieces, -1, ["", x, y, a, b])) : undefined;
}
