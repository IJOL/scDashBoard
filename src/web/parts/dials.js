/* Small things that a glance takes in: figures under their names, and words that are lit. */
import { html } from "../lib/dom.js";

/* Facts (facts/figures.js), each one under its title. */
export const dials = facts => html`<div class="dials">${facts.map(one => html`<div class=${one.look}><i>${one.title}</i><b>${one.text}</b></div>`)}</div>`;
/* How a fact lights a word. */
export const sign = ({ look }) => ({ low: "minor", critical: "major" })[look] || look;
/* [word, "" (dark), "on", "ok", "minor" or "major", whether it blinks] */
export const lit = words => words.map(([word, look, blinks]) => html`<span class=${look + (blinks ? " blinks" : "")}><u></u><b>${word}</b></span>`);
/* A line each: [what, how much, its class]. */
export const rows = lines => html`<div class="rows">${lines.map(([what, much, look = ""]) => html`<div class=${look}><span class="given">${what}</span><b>${much}</b></div>`)}</div>`;
