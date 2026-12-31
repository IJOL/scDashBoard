/* What is said of the ship that one flies (`ship` of a state, helpers.web.state). Where two pages do not say the same today, the one that
   does otherwise asks for it by a name, and it is a line of docs/web-panel-differences.md. */
import { clock, distance, fact, thousands, under } from "./figures.js";

/* How near the ground is: by the height, and before by the time that is left to it when one comes down
   fast. Landing with the gear down is no alarm by its height alone. */
const NEAR_M = 300, VERY_NEAR_M = 100, FALLING = 10, NEAR_S = 10, VERY_NEAR_S = 4, FAR_M = 1e4;
function nearness(ship) {
  if (ship.altitude == null || ship.landed) return "";
  const left = ship.climb < -FALLING ? ship.altitude / -ship.climb : Infinity;
  if (left < VERY_NEAR_S || ship.altitude < VERY_NEAR_M && !ship.on.gear) return "critical";
  return left < NEAR_S || ship.altitude < NEAR_M ? "low" : "";
}

export const hull = ship => fact("Hull", ship.hull, "%", under(ship.hull, 50, 25));
export const isFar = ship => ship.altitude != null && ship.altitude >= FAR_M;
export function altitude(ship) {
  const title = ship.sea ? "Over the sea" : "Altitude";
  if (ship.altitude == null) return fact(title, null);
  return isFar(ship) ? fact(title, (ship.altitude / 1e3).toFixed(1), "km", nearness(ship)) : fact(title, thousands(Math.max(0, ship.altitude)), "m", nearness(ship));
}
export function climb(ship) {
  const speed = ship.climb || 0;
  return ship.landed ? "Landed" : Math.abs(speed) < 1 ? "" : `${speed < 0 ? "Down" : "Up"} ${thousands(Math.abs(speed))} m/s`;
}
const eta = jump => jump.eta == null ? null : clock(Math.max(0, jump.eta));
/* The altitude, or in a jump the time that is left; and under it, how one goes up or down. */
export const height = ship => ship.jump ? { ...fact("Arrives in", eta(ship.jump)), under: "" } : { ...altitude(ship), under: ship.altitude == null ? "" : climb(ship) };
/* The same on the first page, which says where to, and how the aligning goes. */
export function heading(ship) {
  const jump = ship.jump, to = jump && (jump.to || "the destination");
  if (!jump) return { ...altitude(ship), under: climb(ship) };
  return jump.state === "travelling" ? { ...fact(`Arriving at ${to} in`, eta(jump)), under: jump.left == null ? "" : distance(jump.left) + " left" }
    : { ...fact(`Aligning with ${to}`, jump.ready, "%"), under: "" };
}

/* `plain`: only amber, and never red. */
export const hydrogen = (ship, { plain } = {}) => fact("Hydrogen", ship.h2, "%", under(ship.h2, 20, plain ? undefined : 5));
export const quantum = (ship, { plain } = {}) => fact("Quantum", ship.quantum, "%", under(ship.quantum, 20, plain ? undefined : 5));
export const decoys = (ship, { plain } = {}) => fact("Decoys", ship.decoys, "", under(ship.decoys, 6, plain ? undefined : 1));
export const noise = ship => fact("Noise", ship.noise, "", under(ship.noise, 2));

/* What can be on, off or on its way: `look` is "", "on" or "moving". */
const on = value => value ? "on" : "";
export const scm = ship => ({ ...fact("SCM", "Combat"), look: on(ship.mode === "SCM") });
export const nav = ship => ({ ...fact("NAV", ship.mode === "NAV" && ship.spooling ? "Spooling" : "Travel"), look: ship.mode !== "NAV" ? "" : ship.spooling ? "moving" : "on" });
export const lights = ship => ({ ...fact("Lights", ship.on.lights == null ? null : ship.on.lights ? "On" : "Off"), look: on(ship.on.lights) });
export const gear = ship => ship.moving.includes("gear") ? { ...fact("Gear", "Moving"), look: "moving" }
  : { ...fact("Gear", ship.on.gear == null ? null : ship.on.gear ? "Down" : "Up"), look: on(ship.on.gear) };

/* One's own shields: the four faces, or one for all, or none. Off, as in NAV, there are none: nobody has shot them down. */
export const shieldsOff = next => next.more.systems.some(([system, lit]) => system === "shields" && !lit);
export const faces = next => shieldsOff(next) || !next.more.shields ? [] : next.more.shields.faces;
