/* What is said of oneself: on foot (`foot` of a state) and, on a big screen, always (`more.body`). The two have the same names. */
import { fact, over, under } from "./figures.js";

export const health = one => fact("Health", one.health, "%", under(one.health, 50, 25));
export const oxygen = one => fact("Oxygen", one.oxygen, "%", under(one.oxygen, 50, 25));
export const food = one => fact("Food", one.food, "%", under(one.food, 16, 6));
export const drink = one => fact("Drink", one.drink, "%", under(one.drink, 16, 6));
export const heart = one => fact("Heart", one.heart);
export const outside = one => fact("Outside", one.outside, "\u00b0C");
/* As on the overlay: amber where there is none, and red with the helmet off. `helmet` is what is known of it, or nothing. */
export function air(one, helmet) {
  if (one.breathable !== false) return fact("Air", one.breathable == null ? null : "Breathable");
  return helmet && !helmet.on ? fact("Air", "No helmet", "", "critical") : fact("Air", "No air", "", "low");
}
export const zone = one => fact("Zone", one.armistice == null ? null : one.armistice ? "Armistice" : "Not safe");
/* `alone` is what is said where there is no title beside it. */
export const crimes = ({ crimes: many }) => ({ ...fact("Crimes", many == null ? null : many ? `Wanted, ${many}` : "None", "", over(many, 0, 2)), alone: many ? `Wanted, ${many}` : "No crimes" });

/* The most health that one can have, once hurt. */
export const ceiling = foot => foot.ceiling != null && foot.ceiling < 100 ? `Max health ${foot.ceiling} %` : "";
export const stance = foot => foot.eva ? "EVA" : foot.seated ? "Seated" : "On foot";
const HELMET_AT = { hand: "In the hand", belt: "On the belt", stored: "Stored" };
export const helmet = one => !one ? "On or off" : one.on ? "On" : HELMET_AT[one.where] || "Off";
