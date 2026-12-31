/* The web panel starts here. It hears the states that the app sends (helpers/web/state.py says what is in one; null is "not known") and
   gives each to the page that is open; the others are drawn when they are opened. It works nothing out. By gutiforall. */
import { $ } from "./lib/dom.js";
import { note } from "./lib/note.js";
import { now } from "./lib/now.js";
import { ask, tell } from "./lib/pc.js";
import { SCREEN } from "./lib/screen.js";
import { listen } from "./lib/stream.js";
import { letGo, touched } from "./lib/touch.js";
import * as actions from "./pages/actions.js";
import * as main from "./pages/first.js";
import * as group from "./pages/group.js";
import * as spots from "./pages/locations.js";
import * as mission from "./pages/mission.js";
import * as own from "./pages/own.js";
import { follow } from "./parts/drawings.js";
import * as frame from "./parts/frame.js";

const PAGES = { main, actions, mission, group, spots, own };

/* What is seen: the page that is open; and the first one, that a touch bar has always at its left with the buttons beside it, and that a warning puts over a monitor. */
const seen = () => new Set(["main", frame.page() === "main" && frame.shape() === "bar" ? "actions" : frame.page()]);
function draw() {
  if (now.state) for (const name of seen()) try { PAGES[name].draw(now.state); } catch (error) { console.error(error); }  // it keeps what it had, and stops no other
}
function show(next) {
  now.state = next;
  follow(next.art, () => { if (now.state) { frame.tell(now.state); draw(); } });
  frame.tell(next);
  draw();
}
function open(page) {
  if (page !== "own") own.leave();
  frame.open(page);
  draw();
}

for (const tab of frame.tabs) tab.addEventListener("click", () => open(tab.dataset.page));
addEventListener("resize", () => { frame.fit(); draw(); });
// The time that is left of a contract goes by with no state; the other pages have nothing that does.
setInterval(() => { frame.tellTime(); if (now.state?.mission?.ends != null && ["mission", "own"].includes(frame.page())) draw(); }, 1000);

if (SCREEN) {
  document.body.classList.add("screen");
  // Its browser remembers nothing from one time to the next: the app keeps which page was open.
  const kept = page => ask("layout", { device: "touch", page });
  kept().then(answer => { if (answer?.layouts?.page) open(answer.layouts.page); });
  for (const tab of frame.tabs) tab.addEventListener("click", () => kept(tab.dataset.page));
  frame.showMouse(false);
  for (const id of ["mouse", "mouse-sign"]) $(id).addEventListener("click", () => tell("mouse", { screen: SCREEN }));
}

// The screen of the phone stays on, where the browser lets a page of the home network ask for it.
const awake = async () => { try { await navigator.wakeLock?.request("screen"); } catch { /* it does not */ } };
document.addEventListener("visibilitychange", () => { if (!document.hidden) awake(); });
addEventListener("pointerdown", awake, { once: true });

frame.tellTime();
frame.openFirst();
frame.waitForTheGame();
listen({
  state: show,
  touch: what => what.t === "mouse" ? frame.showMouse(what.out) : touched(what, () => PAGES[frame.page()].list?.() || document.body),
  lost() { now.state = null; letGo(); frame.lost(); },
});
