/* The fingers on a touch screen of the PC where one plays. A window of the app is over this page and takes the touches, for if the
   browser had them the game would lose the keyboard. They come in the stream, and here they are what a finger would have done. */
const fingers = new Map();
const act = (el, type, id, x, y) => el.dispatchEvent(new PointerEvent(type, { bubbles: type !== "pointerleave", cancelable: true, clientX: x, clientY: y, pointerId: id + 10, pointerType: "touch", isPrimary: true }));
const buttonAt = (x, y) => document.elementFromPoint(x, y)?.closest("button");
/* The list that one is in, if it has more than what is seen. */
export function scroller(el) {
  for (; el && el !== document.body; el = el.parentElement) if (el.scrollHeight > el.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(el).overflowY)) return el;
  return null;
}
export const letGo = () => fingers.clear();
/* `list()` is the page's own, for the wheel when the mouse is over none. */
export function touched(what, list) {
  const x = what.x * innerWidth, y = what.y * innerHeight;
  if (what.t === "wheel") {
    (scroller(document.elementFromPoint(x, y)) || list()).scrollTop += what.by;
    return;
  }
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
