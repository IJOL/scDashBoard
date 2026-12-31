/* What is said of a contract (`mission` of a state). */
// "Neutralize 0/3" and "Neutralize 1/3" are the same objective.
const bare = text => text.toLowerCase().replace(/\d+\s*\/\s*\d+/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
export const isNow = (mission, one) => one.state === "pending" && bare(one.text) === bare(mission.objective);
export const amount = ({ done, total }) => total ? `${done} of ${total}` : "";
export const secondsLeft = mission => !mission || mission.ends == null ? null : Math.max(0, Math.round(mission.ends - Date.now() / 1000));
