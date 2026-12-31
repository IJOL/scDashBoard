/* What is said of the group and of each pilot in it (helpers.web.group). */
import { fact, under } from "./figures.js";
import { ceiling } from "./pilot.js";

export const SQUADS = [1, 2, 3, 4, 5, 6, 0];  // 0: who is in none, the last
export const COLOURS = ["#6b777f", "#5aa9ff", "#5ccf8a", "#b594ff", "#43d3c8", "#ff8fc7", "#d8c38a"];  // of no squad and of each one: in the lists and on the map
export const READY = ["Fighters", "FPS", "Capitals", "Bombers", "Support", "Medics", "Cargo", "Reserve"];  // names for a squad
const DOING = { flying: "Flying", missile: "Missile incoming", disabled: "Disabled", down: "Down", landed: "Landed", quantum: "In a jump", tunnel: "In a jump gate",
  seated: "Seated", foot: "On foot", menu: "At the menu", loading: "Loading" };
const ALONE = {
  off: ["No group", "Touch Groups to join one or make yours."], connecting: ["Connecting", "The group's server has not answered yet."],
  error: ["No connection", "The group's server cannot be reached. It is tried again by itself."], connected: ["Nobody else", "Whoever joins this group shows here."],
};
export const alone = group => ALONE[group.state] || ALONE.off;  // why there is nobody else: [what, why]

export const squad = (group, wing) => wing ? group.wings[wing - 1] || `Squad ${wing}` : "No squad";
/* "given" for a name that somebody wrote, which is not translated. */
export const given = (group, wing) => wing && group.wings[wing - 1] && !(group.demo && READY.includes(group.wings[wing - 1])) ? "given" : "";
/* Everybody, and oneself the first; `left` is one's own hull or health. */
export const everybody = (group, left) => [{ name: group.me, wing: group.wing, trouble: "", state: "flying", ship: "", hull: left, health: null }, ...group.pilots];
export const wingOf = (group, name) => name === group.me ? group.wing : group.pilots.find(pilot => pilot.name === name)?.wing;

export const left = pilot => pilot.hull ?? pilot.health;  // what one has: the ship's hull or, with none, one's health
export const isHere = pilot => pilot.here !== false;      // on one's own server, or it is not known
export const doing = pilot => pilot.state === "seated" && pilot.role ? pilot.role : pilot.state === "foot" && pilot.eva ? "EVA" : DOING[pilot.state];
export const isAfoot = pilot => pilot.hull == null && pilot.health != null && pilot.state !== "down";
/* On foot, whether they can breathe. With a helmet on the blood's oxygen is whole where there is no air, and that is no trouble; an older
   app sends no oxygen, and then all that is known is that there is no air. */
export const breath = pilot => pilot.oxygen == null ? pilot.air ? "" : "No air" : pilot.oxygen < 95 ? `Oxygen ${pilot.oxygen} %` : "";
export const breathing = pilot => !breath(pilot) ? "" : pilot.oxygen != null && pilot.oxygen < 50 ? "bad" : "careful";
export const brief = pilot => pilot.state === "foot" && !pilot.eva && ceiling(pilot) || doing(pilot);  // in a line: that somebody is hurt, rather than that they walk
/* The figures of who is on foot. */
export const body = pilot => !isAfoot(pilot) ? [] : [...pilot.oxygen == null ? [] : [fact("Oxygen", pilot.oxygen, "%", under(pilot.oxygen, 95))],
  ...ceiling(pilot) ? [fact("Max health", pilot.ceiling, "%", "low")] : [], ...pilot.air ? [] : [fact("Outside", "No air")]];
/* A ship's shields; none in NAV and in a jump, where the game takes their power: nobody has shot them down. */
export const faces = pilot => ["NAV", "QT"].includes(pilot.mode) && !pilot.shields.some(Boolean) ? [] : pilot.shields;
export const mean = values => values.length ? Math.round(values.reduce((sum, one) => sum + one, 0) / values.length) : null;

/* The figures of a ship. `plain`: only amber, and never red. */
export const speed = pilot => fact("Speed", pilot.speed);
export const boost = pilot => fact("Boost", pilot.boost, "%", under(pilot.boost, 35));
export const decoys = (pilot, { plain } = {}) => fact("Decoys", pilot.decoys, "", under(pilot.decoys, 9, plain ? undefined : 1));
export const noise = pilot => fact("Noise", pilot.noise, "", under(pilot.noise, 2));
export const health = (pilot, { plain } = {}) => fact("Health", pilot.health, "%", under(pilot.health, 50, plain ? undefined : 25));
