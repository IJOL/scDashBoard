/* What is round the pages and of none of them: the stage and the window's shape, the menu, the warnings, the wait, the clock, and the
   mouse of a touch screen. Much of it is said with classes of the body, which the styles look at. */
import { WARNINGS, nobody } from "../facts/words.js";
import { isHere } from "../facts/group.js";
import { $ } from "../lib/dom.js";
import { keep, kept } from "../lib/keep.js";
import { note } from "../lib/note.js";
import { LOST } from "../lib/pc.js";
import { bodyMasks, shipMask } from "./drawings.js";

const body = document.body;
const put = classes => { for (const name in classes) body.classList.toggle(name, !!classes[name]); };
export const is = name => body.classList.contains(name);
export const page = () => body.dataset.page;

/* ---- the stage: 390 x 750, 844 x 390 or 1280 x 360, scaled to the window ----
   And .desk, for a monitor or a tablet lying down: there the letters stay the size that they have in a hand, and
   what grows is how much there is. It is .wide too, with everything on one page. */
const SIZES = { tall: [390, 750], wide: [844, 390], bar: [1280, 360], desk: [1500, 844] };
const DESK_FROM = [1024, 640], DESK_ROOM = [1388, 820], DESK_SCALES = [.85, 1.45];  // from the smallest iPad that lies down; and the least room where everything is seen, which a smaller window has with smaller letters
const times = ([width, height], w, h) => Math.min(w / width, h / height);  // that a size goes into the window
let shaped = "tall";
export const shape = () => shaped;
export function fit() {
  const sign = is("mouse-out") ? Math.round(innerHeight * .034) : 0;  // the strip that says so
  body.style.setProperty("--sign", sign + "px");
  const w = innerWidth, h = innerHeight - sign;
  shaped = w / h >= 2.9 && w >= 1000 ? "bar" : times(DESK_FROM, w, h) >= 1 && w > h ? "desk" : w > h ? "wide" : "tall";
  const whole = times(SIZES[shaped], w, h), least = Math.min(DESK_SCALES[0], times(DESK_ROOM, w, h));
  const scale = shaped === "desk" ? Math.min(Math.max(whole, least), DESK_SCALES[1]) : whole;
  for (const name in SIZES) put({ [name]: name === shaped || name === "wide" && shaped === "desk" });
  Object.assign($("stage").style, { width: w / scale + "px", height: h / scale + "px", transform: `scale(${scale})` });
  open(page());
}

/* ---- the menu ---- */
const REMEMBERED = ["main", "actions", "mission", "group", "spots", "own"];
export const tabs = [...document.querySelectorAll("#menu [data-page]")];
export function open(which) {
  if (shaped === "desk" && !["own", "spots"].includes(which)) which = "group";  // the board: one's hull, everybody, the map and the talk
  body.dataset.page = which;
  const shown = which === "main" && shaped === "bar" ? "actions" : which;  // a touch bar has both at once
  for (const tab of tabs) tab.classList.toggle("chosen", tab.dataset.page === shown);
  keep("page", which);
}
export function openFirst() {
  const first = kept("page", "main");
  body.dataset.page = REMEMBERED.includes(first) ? first : "main";
  fit();
}

/* ---- the warnings, over everything ---- */
let blinking = 0, warned = "";
function warn({ name, full }) {
  for (const one in WARNINGS) put({ [one]: full && one === name });
  put({ alarm: full, framed: name && !full });
  if (name === "missile" && warned !== name && navigator.userActivation?.hasBeenActive) navigator.vibrate?.([200, 100, 200, 100, 200]);
  warned = name;
  if (name === "missile" && !blinking) blinking = setInterval(() => body.classList.toggle("blink"), 250);
  if (name !== "missile" && blinking) { clearInterval(blinking); blinking = 0; put({ blink: false }); }
}

/* ---- what there is to wait for ---- */
function wait([what, why]) {
  put({ nothing: true });
  $("waiting-for").textContent = what;
  $("waiting-says").textContent = why;
}
export const waitForTheGame = () => wait(["Waiting for the game", ""]);
export function lost() {
  warn({ name: "", full: false });
  put({ replay: false, lost: true });
  wait([LOST, "It comes back by itself: see that scDashBoard is open"]);
}

/* ---- a state ---- */
let first = "Ship";  // the name of the first page: of the ship, or of the pilot
export function tell(next) {
  const { ship, foot } = next;
  put({ replay: next.replay, lost: false, "buttons-off": next.where && !next.buttons, "has-ship": shipMask(), "has-body": bodyMasks().length });
  warn(next.warning);
  tabs.find(tab => tab.dataset.page === "group").classList.toggle("calls", !!next.group && next.group.pilots.some(pilot => pilot.trouble === "missile" && isHere(pilot)));
  const nobodyThere = nobody(next);
  if (nobodyThere) { wait(nobodyThere); return; }
  put({ nothing: false, foot: next.where === "foot" });
  if (ship) put({ jump: ship.jump, alone: !ship.jump && ship.altitude == null });
  if (foot) put({ jump: false, alone: false, helmeted: foot.helmet && foot.helmet.on });
  const name = foot ? "Pilot" : "Ship";
  if (name !== first) tabs[0].textContent = first = name;
}

/* ---- the clock, and the mouse ---- */
let told = "";
export function tellTime() {
  const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  if (time !== told) $("clock").textContent = told = time;
}
let mouseOut = null;
export function showMouse(out) {
  if (mouseOut === out) return;
  if (mouseOut !== null && !out) note("The mouse can come in");
  mouseOut = out;
  $("mouse").classList.toggle("chosen", out);
  $("mouse").textContent = out ? "Unlock mouse" : "Lock mouse";
  put({ "mouse-out": out });  // and it stays said, with how to undo it
  fit();
}
