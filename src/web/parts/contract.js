/* The contract that is tracked, what it asks for, and the others that were accepted. */
import { amount, isNow, secondsLeft } from "../facts/contract.js";
import { clock } from "../facts/figures.js";
import { html, nothing } from "../lib/dom.js";

export const title = mission => html`<div class="title"><span>${mission.title}</span><b>${amount(mission)}</b></div>`;
export const goal = mission => html`<div class="text">${mission.objective || "No objective in sight"}</div>`;
export const timeLeft = mission => mission.ends == null ? nothing : html`<div class="left">Time left <b>${clock(secondsLeft(mission))}</b></div>`;
export const objectives = mission => !mission.objectives.length ? nothing : html`<div class="list">${mission.objectives.map(one =>
  html`<div class=${one.state + (isNow(mission, one) ? " now" : "")}><i></i><span>${one.text}${one.optional ? html`<em> (optional)</em>` : nothing}</span></div>`)}</div>`;

const row = (name, right, under) => html`<div><b>${name}</b><u>${right}</u>${under ? html`<span>${under}</span>` : nothing}</div>`;
/* The one that has just ended, and the ones that are not tracked. */
export const others = ({ others, ended }) => !others.length && !ended ? nothing
  : html`<div class="others">${ended ? row(ended.title, ended.how === "completed" ? "Completed" : "Failed") : nothing}${others.map(one => row(one.title, amount(one), one.objective))}</div>`;
export const TRACK = "Track a contract in the mobiGlas and it shows here.";
