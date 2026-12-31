/* How a figure is said, and when it is alarming. Nothing here knows of the screen. */
export const NONE = "\u2014";  // not known
export const percent = value => value == null ? NONE : value + " %";
export const thousands = value => Math.round(value).toString().replace(/\B(?=(\d{3})+$)/g, ",");
export const distance = m => m >= 1e9 ? (m / 1e9).toFixed(1) + " Gm" : thousands(m / 1e3) + " km";
const two = value => String(Math.floor(value)).padStart(2, "0");
export const clock = s => s >= 3600 ? `${Math.floor(s / 3600)}:${two(s % 3600 / 60)}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;

/* How alarming a value is: "", "low" or "critical", under one limit and under the other; or over them. */
export const under = (value, low, critical = -Infinity) => value == null ? "" : value < critical ? "critical" : value < low ? "low" : "";
export const over = (value, low, critical = Infinity) => value == null ? "" : value > critical ? "critical" : value > low ? "low" : "";

/* What there is to throw, of anybody: amber from the overlay's own limit. */
export const decoys = value => fact("Decoys", value, "", under(value, 9, 1));
export const noise = value => fact("Noise", value, "", under(value, 2));
/* A fact: its title, its value and its unit apart, for the large ones; all of it in `text`; and how alarming it is, in `look`. */
export const fact = (title, value, unit = "", look = "") => value == null ? { title, value: NONE, unit: "", text: NONE, look: "" }
  : { title, value: String(value), unit, text: unit ? `${value} ${unit}` : String(value), look };
