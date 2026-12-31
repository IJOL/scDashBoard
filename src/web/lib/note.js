/* A few words over the page, for a moment. */
import { $ } from "./dom.js";

let ends = 0;
export function note(text, ms = 2500) {
  $("note").textContent = text;
  $("note").style.display = "block";
  clearTimeout(ends);
  ends = setTimeout(hush, ms);
}
export function hush() { $("note").style.display = "none"; }
