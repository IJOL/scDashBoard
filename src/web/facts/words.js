/* The words of what the app says with a name (helpers.web.state and helpers.web.instruments). */
export const WARNINGS = { targeted: ["TARGETED", "somebody has selected you"], locked: ["LOCKED", "a missile is locking on you"], missile: ["MISSILE", "incoming"] };
export const LIGHTS = { pwr: "Power", wpn: "Weapons", thr: "Thrusters", shld: "Shields", cool: "Coolers", qdrv: "Quantum drive", radr: "Targeted", prox: "Proximity", hit: "Hit", misl: "Missile" };
export const SYSTEMS = { plant: "Power", engines: "Engines", weapons: "Weapons", shields: "Shields", coolers: "Coolers", sensors: "Sensors", life: "Life support" };
export const AIDS = { coupled: "Coupled", gsafe: "G-safe", esp: "ESP", gravity: "Gravity", wind: "Wind", stability: "Stability", proximity: "Proximity", landing: "Landing", limiter: "Limiter" };
export const DRIVE = { idle: "Ready", aligning: "Aligning", traveling: "Under way", cooldown: "Cooling down" };

const LINKS = {
  no_game: ["Waiting for the game", "Its telemetry is not there yet"], waiting: ["Waiting for the game", "Connected, and nothing comes yet"],
  passphrase: ["The game asks for its passphrase", "scDashBoard has another one: open its STATUS tab"],
};
/* Why there is nobody to tell of, [what, why]; null when there is somebody. The first page says it at more `length`. */
export const nobody = (next, { length } = {}) => next.where ? null : next.link !== "live" ? LINKS[next.link] || LINKS.no_game
  : length ? ["Waiting for the game", "Nobody is flying nor walking: a menu, or it is loading"] : ["Nobody in the game", "A menu, or it is loading"];
