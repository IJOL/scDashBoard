/* What the page says to the PC (helpers.web.server), and what it answers. */
import { note } from "./note.js";
import { HOME } from "./screen.js";

export const LOST = "Cannot reach the PC";
const send = (where, what) => fetch(where, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) });

/* Its answer, or null: it was not reached, or it would not hear of it. */
export async function ask(where, what) {
  try {
    const answer = await send(where, what);
    return answer.ok ? await answer.json() : null;
  } catch { return null; }
}

/* What the PC does, or says why not: whether it was done. Why not is told, or `otherwise` in its place. */
export async function tell(where, what, otherwise = "") {
  const answer = await ask(where, what);
  if (!answer) note(LOST);
  else if (answer.why) otherwise ? note(otherwise) : note(answer.why, 4000);
  return !!answer && !answer.why;
}

/* One press in the game: "OK", "OFF" when the buttons are off, the game's own word for why not, or "" when the PC was not
   reached. When this browser is not let in any more, it goes for the door and answers nothing. */
export async function press(action) {
  try {
    const answer = await send("press", { action });
    if (answer.status === 401) { location.replace(HOME); return null; }
    return answer.ok ? (await answer.json()).status : answer.status === 403 ? "OFF" : "FAILED";
  } catch { return ""; }
}
