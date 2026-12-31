/* The pilots of a group: a line each under the name of their squad, or a card with all that is known of them. */
import { fact } from "../facts/figures.js";
import * as group from "../facts/group.js";
import { LIGHTS } from "../facts/words.js";
import { html, nothing } from "../lib/dom.js";
import { shield } from "./shield.js";

const hint = words => html`<div class="hint">${words}</div>`;
export const NOBODY = hint("Nobody else here");

/* Beside one's own name: that it is oneself, and on which server. */
const you = shard => html`<i class="you"><span>You</span><span class="given">${shard}</span></i>`;
function line(said, pilot) {
  const left = group.left(pilot), mine = pilot.name === said.me, breath = group.breath(pilot);
  return html`<div class=${`line ${pilot.trouble}${!mine && (!group.isHere(pilot) || left == null) ? " away" : ""}`}><b>${pilot.name}</b>${
    mine ? you(said.shard) : pilot.state === "flying" && pilot.ship ? html`<i class="ship">${pilot.ship}</i>` : breath ? html`<i class=${group.breathing(pilot)}>${breath}</i>` : html`<i>${group.brief(pilot)}</i>`}<strong>${left ?? ""}</strong></div>`;
}
/* Everybody, oneself too; `left` is one's own hull or health. */
export function lines(said, left) {
  const all = group.everybody(said, left), some = all.some(one => one.wing);
  return group.SQUADS.map(wing => [wing, all.filter(one => one.wing === wing)]).filter(([, those]) => those.length).map(([wing, those]) =>
    html`<div class="block">${some ? html`<h3 class=${group.given(said, wing)}>${group.squad(said, wing)}</h3>` : nothing}${those.map(one => line(said, one))}</div>`);
}

const small = one => html`<span class=${one.look}><i>${one.title}</i><u>${one.text}</u></span>`;
export function card(pilot) {
  const left = group.left(pilot), breath = group.breath(pilot), flies = pilot.hull != null, away = !group.isHere(pilot);
  return html`<div class=${`pilot ${pilot.trouble}${away || left == null ? " away" : ""}`}><div class="top"><div class="words"><b>${pilot.name}</b><span class="doing"><i>${group.doing(pilot)}</i>${
      pilot.state === "flying" && pilot.mode ? html`<i>${pilot.mode}</i>` : nothing}${breath ? html`<i class=${group.breathing(pilot)}>${breath}</i>` : nothing}${away ? html`<i>Another server</i>` : nothing}</span></div>${
    left == null ? nothing : html`${pilot.shields.length ? shield(pilot.shields) : nothing}<div class="figure"><strong>${left}</strong><small>${flies ? "Hull" : "Health"}</small></div>`}</div>${
    pilot.place || pilot.ship && left != null ? html`<span class="where">${pilot.ship && left != null ? html`<i>${pilot.ship}</i>` : nothing}${pilot.place ? html`<i>${pilot.place}</i>` : nothing}</span>` : nothing}${
    group.isAfoot(pilot) ? html`<div class="facts afoot">${group.body(pilot).map(small)}</div>` : nothing}${
    flies ? html`<div class="facts">${[group.speed(pilot), group.boost(pilot), group.decoys(pilot, { plain: true }), fact("Noise", pilot.noise), group.health(pilot, { plain: true })].map(small)}</div>` : nothing}${
    flies && pilot.lights.length ? html`<div class="lights"><span>Warnings</span>${pilot.lights.map(([name, red]) => html`<i class=${red ? "red" : ""}>${LIGHTS[name] || name}</i>`)}</div>` : nothing}</div>`;
}
/* For a piece of MY PANEL: everybody, or one's own squad; in lines, or with all of it. */
export function pilots(said, left, { mine = false, detail = false } = {}) {
  if (!said.pilots.length) return hint(group.alone(said)[0]);
  const only = mine && said.wing > 0, all = group.everybody(said, left).filter(one => !only || one.wing === said.wing);
  if (detail) return all.length > 1 ? all.filter(one => one.name !== said.me).map(card) : NOBODY;
  if (only) return html`<h3 class=${group.given(said, said.wing)}>${group.squad(said, said.wing)}</h3>${all.map(one => line(said, one))}`;
  return all.some(one => one.wing) ? lines(said, left) : all.map(one => line(said, one));
}
