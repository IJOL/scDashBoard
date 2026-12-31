/* The planet's flat map, with the places where the group is (helpers.web.planet). Longitude 0 is at the left of its
   picture, which goes round; `frame` is what is in the middle and how many times nearer than the whole planet. */
import { COLOURS, wingOf } from "../facts/group.js";
import { html, nothing } from "../lib/dom.js";
import { mapOf } from "./drawings.js";

/* Those that are at the same place, to the eye, share a mark: the first one's name and how many more there are. */
const shares = row => row.kind === "pilot" || row.kind === "saved" && !row.back;
const gathered = rows => rows.reduce((out, row) => {
  const near = shares(row) && out.find(one => one.kind === row.kind && shares(one) && Math.abs(one.at[0] - row.at[0]) < .09 && Math.abs(one.at[1] - row.at[1]) < .13);
  if (near) near.more++; else out.push({ ...row, more: 0 });
  return out;
}, []);
function mark(row, group) {
  const wing = row.kind === "pilot" && group && wingOf(group, row.name), name = row.kind === "me" ? "" : row.more ? `${row.name} +${row.more}` : row.name;
  return html`<div class=${`is-${row.kind}${row.back ? " is-back" : ""}${row.at[0] > .62 ? " leftwards" : ""}`} style=${`${wing ? `--squad:${COLOURS[wing]};` : ""}left:${row.at[0] * 100}%;top:${row.at[1] * 100}%`}><i></i><b class="given">${name}</b></div>`;
}
const SHARED = "shared by ";
function line(row) {
  const what = row.kind === "pilot" ? `${row.name}, ${row.note}` : row.kind === "saved" && row.note.startsWith(SHARED) ? `${row.name} \u00b7 ${row.note.slice(SHARED.length)}` : row.name;
  return html`<div class=${`is-${row.kind}`}><span class="given">${what}</span><b>${row.kind === "me" ? "You" : row.kind === "contract" ? `Contract ${row.far}`.trim() : row.far}</b></div>`;
}
const last = row => row.kind === "me" ? 1 : row.kind === "saved" && !row.back ? 2 : 0;  // the saved ones may be many

export function map({ map, art, group }) {
  const planet = map && map.body && art ? map.body : "", title = html`<div class="bit-label given">${map && map.title || "Map"}</div>`;
  if (!planet) return html`${title}<div class="hint">No planet to show yet</div><div class="chart-box"><div class="chart none"></div><div class="rows"></div></div>`;
  const [longitude, latitude, nearer] = map.frame;
  const ground = `background-image:${mapOf(planet)};background-size:${nearer * 100}cqw ${nearer * 100}cqh;background-position:${(.5 - longitude * nearer / 360) * 100}cqw ${(.5 - (.5 - latitude / 180) * nearer) * 100}cqh`;
  return html`${title}${nothing}<div class="chart-box"><div class="chart"><div class="ground" style=${ground}></div><div class="pins">${gathered(map.rows.filter(row => row.at)).map(row => mark(row, group))}</div></div>
    <div class="rows">${[...map.rows].sort((a, b) => last(a) - last(b)).map(line)}</div></div>`;
}
