/* Something to write: a name, a password, what one looks for. On the touch screen of the PC the keyboard is the game's, so there are keys to touch. */
import { html, nothing } from "../lib/dom.js";
import { SCREEN } from "../lib/screen.js";

const KEYS = ["1234567890", "QWERTYUIOP", "ASDFGHJKL\u00d1", "ZXCVBNM-"], SIGNS = "_.!?@#$%&*";
/* What is being written: under which title, up to how many letters, whether nobody has to see it, and what the button that ends it says. */
export const asking = (title, most, { value = "", secret = false, does = "Save" } = {}) => ({ title, most, value, secret, does, small: secret, seen: !secret, met: false });

/* `done(text)` when it is written, `leave()` when it is not, `changed()` each time that something has to be drawn again. `ready` are words that
   can be taken as they are, and `found` what is shown under it. */
export function keyboard(entry, { done, leave, changed, ready = [], found = nothing }) {
  const ends = () => done(entry.secret ? entry.value : entry.value.trim());
  const set = what => { Object.assign(entry, what); changed(); };
  const type = letter => { if (entry.value.length < entry.most) set({ value: entry.value + letter }); };
  const buttons = html`<button class="quiet" @click=${leave}>Back</button><button @click=${ends}>${entry.does}</button>`;
  const words = !ready.length ? nothing : html`<div class="ready-names">${ready.map(name => html`<button @click=${event => done(event.currentTarget.textContent)}>${name}</button>`)}</div>`;  // as it reads, so in Spanish too
  if (!SCREEN) {
    if (!entry.met) setTimeout(() => [...document.querySelectorAll(".namer input")].find(el => el.offsetParent)?.focus(), 0);  // there may be another in a page that is shut
    entry.met = true;
    return html`<div class="namer"><p>${entry.title}</p><div class="typed"><input type=${entry.secret ? "password" : "text"} maxlength=${entry.most} .value=${entry.value}
      @input=${event => set({ value: event.currentTarget.value })} @keydown=${event => { if (event.key === "Enter") ends(); }}>${buttons}</div>${found}${words}</div>`;
  }
  const cased = letter => entry.small ? letter.toLowerCase() : letter;
  return html`<div class="namer"><div class="typed"><b class=${entry.value ? "given" : "empty-name"} @click=${() => entry.met && set({ met: false })}>${!entry.value ? entry.title : entry.seen ? entry.value : "\u2022".repeat(entry.value.length)}</b>${
    entry.secret ? html`<button class="quiet" @click=${() => set({ seen: !entry.seen })}>Look</button>` : nothing}${buttons}</div>${found}${
    entry.met ? nothing : html`<div class="keys">${(entry.secret ? [...KEYS, SIGNS] : KEYS).map((row, at) => html`<div>${
      at === 3 ? html`<button @click=${() => set({ small: !entry.small })}>\u21e7</button>` : nothing}${
      [...row].map(letter => html`<button class="given" @click=${() => type(cased(letter))}>${cased(letter)}</button>`)}${
      at === 3 ? html`<button class="wide-key" @click=${() => type(" ")}>Space</button><button @click=${() => set({ value: entry.value.slice(0, -1) })}>\u232b</button>` : nothing}</div>`)}</div>`}${words}</div>`;
}
