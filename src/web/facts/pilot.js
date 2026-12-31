/* What is said of oneself: on foot (`foot` of a state) and, on a big screen, always (`more.body`). The two have the same names. */
import { fact, under } from "./figures.js";

export const health = one => fact("Health", one.health, "%", under(one.health, 50, 25));
export const oxygen = one => fact("Oxygen", one.oxygen, "%", under(one.oxygen, 50, 25));
export const food = one => fact("Food", one.food, "%", under(one.food, 16, 6));
export const drink = one => fact("Drink", one.drink, "%", under(one.drink, 16, 6));
export const heart = one => fact("Heart", one.heart);
export const outside = one => fact("Outside", one.outside, "\u00b0C");
export const air = one => fact("Air", one.breathable == null ? null : one.breathable ? "Breathable" : "No air", "", one.breathable === false ? "low" : "");
export const zone = one => fact("Zone", one.armistice == null ? null : one.armistice ? "Armistice" : "Not safe");
export const crimes = one => fact("Crimes", one.crimes == null ? null : one.crimes ? `Wanted, ${one.crimes}` : "None", "", one.crimes ? "low" : "");

/* The most health that one can have, once hurt. */
export const ceiling = foot => foot.ceiling != null && foot.ceiling < 100 ? `Max ${foot.ceiling} %` : "";
export const stance = foot => foot.eva ? "EVA" : foot.seated ? "Seated" : "On foot";
const HELMET_AT = { hand: "In the hand", belt: "On the belt", stored: "Stored" };
export const helmet = one => !one ? "On or off" : one.on ? "On" : HELMET_AT[one.where] || "Off";
