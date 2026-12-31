/* The contract that is tracked, and the others that were accepted. */
import { $, html, nothing, render } from "../lib/dom.js";
import { scroller } from "../lib/touch.js";
import { TRACK, goal, objectives, others, timeLeft, title } from "../parts/contract.js";

export const list = () => scroller(document.querySelector("#contract .right")) || $("contract");  // the one that the wheel moves
export function draw(next) {
  if (!next.where) return;
  const { mission } = next, more = next.others.length;
  render(html`<div class="wedge"></div>
    <div class="head">Mission<span id="giver">${mission && mission.giver || (more ? `${more} accepted` : "")}</span></div>
    <div id="contract">${mission ? html`<div class="objective">${title(mission)}${goal(mission)}${timeLeft(mission)}</div><div class="right">${objectives(mission)}${others(next)}</div>`
      : html`${more ? nothing : html`<div class="empty"><b>No mission</b>${TRACK}</div>`}${others(next)}`}</div>`, $("mission"));
}
