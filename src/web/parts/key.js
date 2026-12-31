/* The buttons that press something in the game: one press for each touch. */
import { helmet } from "../facts/pilot.js";
import { classMap, html, nothing } from "../lib/dom.js";
import { note } from "../lib/note.js";
import { now } from "../lib/now.js";
import { LOST, press } from "../lib/pc.js";
import { icon } from "./icon.js";

/* icon, name, class, the key of `ship.on` that tells how it is, its words [on, off], the action [when on, when not], held to switch off */
const key = ([drawing, name, look, of, words, does, held = false]) => ({ drawing, name, look, of, words, does, held });
export const SHIP_KEYS = [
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
].map(key);
const gesture = (action, name) => ["", name, "", "", ["", ""], ["", action]];
export const FOOT_KEYS = [
  ["helmet", "Helmet", "large", "helmet", ["On", "Off"], ["toggleEquipHelmet", "toggleEquipHelmet"]],
  ["flashlight", "Flashlight", "large", "", ["", "On or off"], ["", "toggle_flashlight"]],
  ["visor", "Visor", "large", "", ["", "Wipe it"], ["", "visor_wipe"]],
  ["inventory", "Inventory", "large", "", ["", "Open"], ["", "pc_pit_inventory"]],
  gesture("emote_wave", "Wave"), gesture("emote_salute", "Salute"), gesture("emote_agree", "Yes"), gesture("emote_disagree", "No"),
  gesture("emote_come", "Come"), gesture("emote_wait", "Wait"), gesture("emote_point", "Point"), gesture("emote_attention", "Attention"),
  gesture("emote_clap", "Clap"), gesture("emote_cheer", "Cheer"), gesture("emote_dance", "Dance"), gesture("emote_laugh", "Laugh"),
  gesture("emote_flex", "Flex"), gesture("emote_taunt", "Taunt"), gesture("emote_bow", "Bow"), gesture("emote_sit", "Sit"),
].map(key);
const REFUSED = {
  FILTERED: "Blocked by the game", RATE_LIMITED: "Too soon", MAP_INACTIVE: "Not available now", UNKNOWN_ACTION: "Not allowed",
  HOLD_NOT_ALLOWED: "Cannot be held", FAILED: "Failed", PERMISSION_DENIED: "Off in the game", FAILED_PRECONDITION: "Off in the game",
  UNIMPLEMENTED: "Off in the game", NOT_CONNECTED: "Not connected", UNAVAILABLE: "Not connected", UNAUTHENTICATED: "Not connected",
  DEADLINE_EXCEEDED: "No answer", BUSY: "Still waiting for the game",
};

/* Whether what it switches is on; null when that is not known, or it switches nothing. */
function isOn({ of }, { ship, foot }) {
  if (of === "helmet") return foot?.helmet ? foot.helmet.on : null;
  if (!of || !ship) return null;
  return of !== "scm" && of !== "nav" ? ship.on[of] : ship.mode == null ? null : ship.mode.toLowerCase() === of;
}

async function send(el, one) {
  const action = now.state && one.does[isOn(one, now.state) ? 0 : 1];  // none: the PC was lost while it was held
  if (!action || el.classList.contains("busy")) return;
  el.classList.add("busy");
  navigator.vibrate?.(25);
  const status = await press(action);
  if (status === null) return;  // to the door
  el.classList.remove("busy");
  if (status !== "OK") note(!status ? LOST : status === "OFF" ? "Buttons are off in SETTINGS" : `${one.name}: ${REFUSED[status] || "Failed"}`);
}

const HOLD_MS = 620, holding = new WeakMap();  // the ones that a finger holds down, and when each is switched off
function release(el) {
  clearTimeout(holding.get(el));
  holding.delete(el);
  el.classList.remove("holding");
}
function down(event, one) {
  const el = event.currentTarget, state = now.state;
  event.preventDefault();
  if (event.button) return;
  if (!state || !state.where) return note("Waiting for the game");
  if (!state.buttons) return note(state.replay ? "A capture is playing" : "Buttons are off in SETTINGS");
  if (!one.held || !isOn(one, state)) return send(el, one);
  el.classList.add("holding");
  holding.set(el, setTimeout(() => { release(el); send(el, one); }, HOLD_MS));
}
function up({ currentTarget: el }) {
  if (holding.has(el)) note("Hold it to switch off");
  release(el);
}
const leaves = ({ currentTarget: el }) => release(el);

/* `size` is its icon's; `words` go in the place of its own. */
export function gameKey(one, state, size, words = null) {
  const on = isOn(one, state), going = !!state.ship && (state.ship.moving.includes(one.of) || one.of === "nav" && on && state.ship.spooling);
  words ??= one.of === "helmet" ? helmet(state.foot && state.foot.helmet) : going ? one.of === "nav" ? "Spooling" : "Moving" : one.of && on == null ? "" : one.words[on ? 0 : 1];
  return html`<button class="key ${classMap({ on, moving: going, ...one.look && { [one.look]: true } })}" @pointerdown=${event => down(event, one)} @pointerup=${up} @pointercancel=${leaves} @pointerleave=${leaves} @contextmenu=${event => event.preventDefault()}
    ><i></i><u></u><div>${one.drawing ? icon(one.drawing, size) : nothing}<b>${one.name}<span>${words}</span></b></div></button>`;
}
