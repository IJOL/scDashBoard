/* The game's own drawings, from the player's own game (helpers/atlas/drawings.py). Each one is a mask that the page fills with its
   colours, so nothing in it can run. Until an icon has come, and when there is none, gutiforall's stays; a ship that has no drawing
   has a plain mark (ring.js); and a body is not seen until it is whole, for one without an arm would say something. */
const BUTTONS = ["power", "engines", "shields", "weapons", "gear", "vtol", "lights", "quantum", "atc", "docking", "decoupled", "gsafe", "limiter", "doors", "locks", "ping", "helmet", "flashlight", "inventory"];
const PIECES = ["head", "torso", "left_arm", "right_arm", "left_leg", "right_leg"];
let game = null, icons = new Map(), body = new Map(), flying = "", ship = "", arrived = () => {};

const addressOf = (kind, name) => `art/${kind}/${name}?${encodeURIComponent(game)}`;
function fetchDrawing(kind, name, done) {
  const address = addressOf(kind, name), asked = game, image = new Image();
  image.onload = () => { if (asked === game) { done(`url("${address}")`); arrived(); } };  // one of another game comes too late
  image.src = address;
}
export const worn = mask => `mask:${mask} center / contain no-repeat;-webkit-mask:${mask} center / contain no-repeat`;
export const iconMask = name => icons.get(name) || "";
export const bodyMasks = () => body.size === PIECES.length ? [...body.values()] : [];
export const shipMask = () => ship;  // of the ship that one flies
export const maskOf = name => name && game !== null ? `url("${addressOf("ship", encodeURIComponent(name))}")` : "";  // of anybody's
export const mapOf = planet => game !== null ? `url("${addressOf("planet", encodeURIComponent(planet))}")` : "";

/* Asks for the ones that `art` says that there are; `again` is called when each one has come. */
export function follow(art, again) {
  arrived = again;
  const wanted = art ? art.build : null, name = art && art.ship || "";
  if (wanted !== game) {
    [game, icons, body, flying, ship] = [wanted, new Map(), new Map(), "", ""];
    if (game !== null) {
      for (const one of BUTTONS) fetchDrawing("icon", one, mask => icons.set(one, mask));
      for (const one of PIECES) fetchDrawing("icon", "body/" + one, mask => body.set(one, mask));
    }
  }
  if (name === flying) return;
  [flying, ship] = [name, ""];  // the one before never stays under another name
  if (name) fetchDrawing("ship", name, mask => { if (flying === name) ship = mask; });
}
