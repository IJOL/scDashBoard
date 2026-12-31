/* The groups themselves (services/group_admin), inside the group's page: the list, and to join, create, leave and delete. */
import { html, nothing, repeat } from "../lib/dom.js";
import { hush, note } from "../lib/note.js";
import { LOST, ask } from "../lib/pc.js";
import { SCREEN } from "../lib/screen.js";

const NAME = 32, PASSWORD = 64, LOOK_MS = 30000, dots = text => "\u2022".repeat(text.length);
const EMPTY = { name: "", private: true, password: "" };
/* `draw()` draws the page again, `write(title, most, more, done)` asks for a text, and `inside()` goes back to the pilots, when one is in another group. */
export function rooms({ draw, write, inside }) {
  let known = null, asking = false, looked = 0, sure = false, fresh = { ...EMPTY };

  async function room(what, after) {
    if (asking) return;
    asking = true;
    hush();  // what was wrong before
    draw();
    const answer = await ask("groups", what) ?? { why: LOST };
    asking = false;
    if (answer.groups) known = { groups: answer.groups, why: "" };
    else if (answer.why && what.do === "list") known = { groups: known ? known.groups : [], why: answer.why };
    else if (answer.why) note(answer.why, 4000);
    else after?.();
    draw();
  }
  function look() { looked = Date.now(); room({ do: "list" }); }
  const enter = () => { known = null; inside(); }, anew = () => { known = null; setTimeout(look, 0); };
  function join(one) {
    if (one.orders && !one.owned) return note("It is a group for orders: join it in the window of scDashBoard", 4000);
    if (!one.private) return room({ do: "join", id: one.id }, enter);
    write("Password", PASSWORD, { secret: true, does: "Join" }, password => { if (password) room({ do: "join", id: one.id, password }, enter); });
  }
  function remove() {
    if (sure) { sure = false; room({ do: "delete" }, anew); return; }
    sure = true;
    draw();
    setTimeout(() => { sure = false; draw(); }, 4000);
  }

  const row = one => html`<div class=${one.mine ? "room yours" : "room"}><div><b class=${one.everyone ? "" : "given"}>${one.name}</b><span><i>${one.everyone ? "For everybody" : one.private ? "Private" : "Public"}</i><i>${one.pilots === 1 ? "1 pilot" : `${one.pilots} pilots`}</i>${
      one.owned ? html`<i>Yours</i>` : nothing}${one.orders ? html`<i>Orders</i>` : nothing}</span></div>${
    !one.mine ? html`<button @click=${() => join(one)}>Join</button>` : one.everyone ? html`<em>You are here</em>`
      : html`${one.owned ? html`<button class=${sure ? "sure" : "quiet"} @click=${remove}>${sure ? "Delete it for all?" : "Delete"}</button>` : nothing}<button @click=${() => room({ do: "leave" }, anew)}>Leave</button>`}</div>`;
  /* One of what a new group is asked for. On the touch screen of the PC it is written with the keys of the page. */
  const field = (title, key, most, secret) => html`<div class="field"><span>${title}</span>${SCREEN
    ? html`<button class=${fresh[key] ? "given" : "empty-name"} @click=${() => write(title, most, { value: fresh[key], secret }, text => { fresh[key] = text; })}>${!fresh[key] ? "Touch to write" : secret ? dots(fresh[key]) : fresh[key]}</button>`
    : html`<input type=${secret ? "password" : "text"} maxlength=${most} .value=${fresh[key]} @input=${event => { fresh[key] = event.currentTarget.value; }}>`}</div>`;
  const kind = secret => html`<button class=${fresh.private === secret ? "chosen" : ""} @click=${() => { fresh.private = secret; draw(); }}>${secret ? "Private" : "Public"}</button>`;
  function create() {
    if (!fresh.name.trim()) return note("It needs a name");
    room({ do: "create", name: fresh.name, private: fresh.private, password: fresh.private ? fresh.password : "" }, () => { fresh = { ...EMPTY }; enter(); });
  }

  return {
    look, calm() { sure = false; }, forget() { known = null; looked = Date.now(); }, busy: () => asking,
    /* Only while somebody is looking at it: each time is one of the server's calls of the day, which are everybody's. */
    keepUp() { if (!document.hidden && Date.now() - looked > LOOK_MS) { looked = Date.now(); setTimeout(look, 0); } },
    list: () => !known ? html`<div class="hint">Looking for the groups</div>` : html`${known.why ? html`<div class="hint">${known.why}</div>` : nothing}${repeat(known.groups, one => one.id, row)}`,
    create: () => html`<div class="new-room">${field("Name", "name", NAME, false)}<div class="field"><span>Who gets in</span><div class="pair">${kind(true)}${kind(false)}</div></div>${fresh.private ? field("Password", "password", PASSWORD, true) : nothing}<p>${
      fresh.private ? "Give the name and the password to your people: they join from their own Groups. Six characters at least." : "Anybody with the connection sees it and gets in."}</p><button class="big-one" @click=${create}>Create the group</button></div>`,
  };
}
