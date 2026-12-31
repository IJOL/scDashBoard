/* The way back to a saved place: an arrow that turns with the ship, and how far it is. */
import { html, nothing } from "../lib/dom.js";

const OURS = ["Base", "Mine", "Cave", "Loot", "Ambush", "Enemy base", "Ship", "Meeting point"];
export const READY = OURS;  // names that can be taken as they are
/* "given" for a name that somebody wrote, which is not translated. */
export const given = name => /^Spot \d+$|^(near|about) |^\d[\d.,]* k?m from /.test(name) || OURS.includes(name) ? "" : "given";

function says({ way, ask, list }) {
  if (!way) return list.length ? "Touch one of the list and the arrow takes you there." : "Save where you are, and the arrow brings you back whenever you want.";
  const { tone, turn } = way, unknown = ask && !ask.known;
  if (way.elsewhere) return `It is on ${way.planet}`;
  if (tone === "wait") return unknown ? "Get the arrow on this planet first" : "Touch Update position to know how far it is";
  if (tone === "here") return "You have arrived";
  if (way.lost) return "Old figure: touch Update position";
  if (way.old) return "Touch Update position: it has been a long way";
  if (turn != null) return turn === 0 ? "Straight on" : `${Math.abs(turn)}\u00b0 to the ${turn > 0 ? "right" : "left"}`;
  return unknown ? "No arrow on this planet yet" : way.heading ? `Heading ${way.heading}` : way.since ? `Read ${way.since}` : "";
}

let turned = 0;
export function wayTo(spots, id, look = "") {
  const way = spots.way, turn = way && way.turn, here = way && way.tone === "here", [figure, unit] = here ? ["HERE", ""] : way && way.far ? way.far.split(" ") : ["", ""];
  if (turn != null) turned += ((turn - turned) % 360 + 540) % 360 - 180;  // the short way round
  const looks = [look, !way && "none", here && "arrives", way && way.tone === "wait" && "waits", way && way.lost && "lost"].filter(Boolean).join(" ");
  return html`<div id=${id || nothing} class=${looks}><div class=${`dial${turn == null ? " blind" : ""}${turn === 0 ? " straight" : ""}`}>
      <svg viewBox="-50 -50 100 100"><circle r="47" class="rim"></circle><path d="M0-49v9" class="ahead"></path><path d="M0-37 23 27 0 14-23 27z" class="arrow" style=${`transform:rotate(${turned}deg)`}></path></svg>
      <b class="inside">${!way || turn != null ? "" : here ? "\u2713" : way.heading || "?"}</b></div>
    <div class="way-words"><b class=${`way-name ${way ? given(way.name) : ""}`}>${way ? way.name : spots.list.length ? "Where to?" : "No location saved"}</b><div class="way-far num">${figure}${unit ? html`<small>${unit}</small>` : nothing}</div><span class="way-says">${says(spots)}</span></div></div>`;
}
