/* What a big screen has room for (helpers.web.instruments gives the figures): pieces for MY PANEL that say many
   things in little space. Each is what those of own.js are: its name, where it is for, its columns and rows, and how it
   is made. `made(box)` gives what tells it a state. */
import { $, LINKS, NONE, WARNINGS, amount, clock, distance, helmetSays, make, objectives, pages, percent, rest, say, thousands, toggle, underneath } from "./panel.js";

const caption = (box, text) => box.append(make("div", text, "bit-label"));
const plain = value => value == null ? NONE : String(value), with_ = (value, unit) => value == null ? NONE : `${value} ${unit}`;
const under = (value, low, critical) => value == null ? "" : value < critical ? "critical" : value < low ? "low" : "";
const over = (value, low, critical) => value == null ? "" : value > critical ? "critical" : value > low ? "low" : "";

/* As many elements as there are things to say; `tell(element, thing)` says each. */
export function several(list, build, tell) {
  const made = [];
  return things => {
    while (made.length < things.length) { const one = build(); made.push(one); list.append(one); }
    made.forEach((one, index) => { toggle(one, "none", index >= things.length); if (index < things.length) tell(one, things[index]); });
  };
}
/* Small figures, each under its name: [name, value, "low" or "critical"]. */
export function figuresIn(box) {
  const list = make("div", "", "dials");
  box.append(list);
  return several(list, () => { const one = make("div"); one.append(make("i"), make("b")); return one; }, (one, [name, value, how = ""]) => {
    say(one.firstChild, name);
    say(one.lastChild, value);
    for (const look of ["low", "critical"]) toggle(one, look, look === how);
  });
}
const dials = (title, get) => box => { caption(box, title); const tell = figuresIn(box); return next => tell(get(next)); };
/* Words that are lit or not: [word, "" (dark), "on", "ok", "minor" or "major", whether it blinks]. */
const tags = (title, get) => box => {
  const list = make("div", "", "tags");
  caption(box, title);
  box.append(list);
  const tell = several(list, () => { const one = make("span"); one.append(make("u"), make("b")); return one; }, (one, [word, look, blinks]) => {
    say(one.lastChild, word);
    one.className = `${look}${blinks ? " blinks" : ""}`;
  });
  return next => tell(get(next));
};
/* One thing said large, with a line over it, and small figures under: {over, large, given, figures}. */
const headline = (title, get) => box => {
  const above = make("div", "", "told-over"), large = make("div", "", "told");
  caption(box, title);
  box.append(above, large);
  const tell = figuresIn(box);
  return next => {
    const now = get(next);
    say(above, now.over);
    say(large, now.large);
    toggle(large, "given", now.given);
    tell(now.figures);
  };
};

/* The ship from above with its four shields round it, or the one that goes all round. */
const ARCS = [[-128, -52], [52, 128], [142, 218], [-38, 38]].map(turns => {  // front, rear, left, right
  const [from, to] = turns.map(turn => [50 + 46 * Math.cos(turn * Math.PI / 180), 50 + 46 * Math.sin(turn * Math.PI / 180)].map(one => one.toFixed(2)).join(" "));
  return `M${from}A46 46 0 0 1 ${to}`;
});
/* What stands for a ship that the game has no drawing of: a plain mark, which looks like none of its ships. */
const SVG_AT = document.querySelector("svg").namespaceURI;
const PLAIN = `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="${SVG_AT}" viewBox="2 -1 124 124" width="124" height="124" stroke="#fff" stroke-width="1.6" stroke-linejoin="round" fill="#fff" fill-opacity=".3"><path d="M64 10 76 38 80 70 112 94v10l-34-6-6 14H56l-6-14-34 6V94L48 70l4-32z"/><path d="M64 30l6 16v16H58V46z" fill-opacity=".45"/><path d="M52 78h24M64 78v26M40 88l-14 9M88 88l14 9" fill="none"/></svg>`)}") center / contain no-repeat`;
/* A ship is full of its hull, as of a liquid: steel, then amber, then red, little by little, as the figure beside it turns at 50 and at 25.
   Its drawing stays whole: what has gone is of the same colour, dark, so that with little left the ship is red and not black. */
const STEEL = [203, 217, 226], AMBER = [245, 171, 30], RED = [255, 47, 54];
function colourOf(hull, light = 1) {
  const [from, to, part] = hull >= 50 ? [AMBER, STEEL, Math.min(1, (hull - 50) / 25)] : [RED, AMBER, Math.max(0, (hull - 25) / 25)];
  return `rgb(${from.map((one, at) => Math.round((one + (to[at] - one) * part) * light)).join(" ")})`;
}
/* How much of its square a drawing takes from top to bottom: a wide ship leaves room over it and under, and would look empty before it is. */
const ADDRESS = /url\("([^"]+)"\)/, heights = new Map([[ADDRESS.exec(PLAIN)[1], 102 / 124]]);
function heightOf(mask, known) {
  const address = ADDRESS.exec(mask)?.[1];
  if (!address) return 1;
  if (!heights.has(address)) {
    heights.set(address, 1);
    const image = new Image();
    image.onload = () => { heights.set(address, Math.min(1, image.naturalHeight / image.naturalWidth || 1)); known(); };
    image.src = address;
  }
  return heights.get(address);
}
const WAVE = "M0 3C12 0 13 0 25 3S38 6 50 3 63 0 75 3 88 6 100 3 113 0 125 3 138 6 150 3 163 0 175 3 188 6 200 3V110H0Z";
export const ringOf = () => {
  const el = make("div", "", "ring"), drawing = document.createElementNS(SVG_AT, "svg");
  drawing.setAttribute("viewBox", "0 0 100 100");
  const arcs = ARCS.map(path => { const one = document.createElementNS(SVG_AT, "path"); one.setAttribute("d", path); drawing.append(one); return one; });
  const dim = make("div", "", "hulk"), whole = make("div", "", "hulk full"), numbers = ["front", "rear", "left", "right"].map(side => make("b", "", side));
  const liquid = document.createElementNS(SVG_AT, "svg"), wave = document.createElementNS(SVG_AT, "path");
  liquid.setAttribute("viewBox", "0 0 200 110");
  liquid.setAttribute("preserveAspectRatio", "none");
  wave.setAttribute("d", WAVE);
  liquid.append(wave);
  whole.append(liquid);
  el.append(drawing, dim, whole, ...numbers);
  let left = null, worn = "";  // the hull, and the drawing, that it shows
  const fill = () => { const high = heightOf(worn, fill); liquid.style.transform = `translateY(${left >= 100 ? -4 : (50 - 50 * high + high * (100 - left)) / 1.1 - 2.7}%)`; };
  /* `faces`: four, or one for all, or none that is known; `mask` is the ship's drawing, "" when it has none; it is full up to its `hull`; `hit` is the side where it is being hit. */
  return { el, tell(faces, drawn, hull, hit) {
    const mask = drawn || PLAIN, now = hull ?? 100;
    arcs.forEach((arc, side) => {
      const face = faces.length === 1 ? faces[0] : faces[side];
      arc.setAttribute("class", (face == null ? "off" : face < 5 ? "gone" : face < 50 ? "low" : "") + (side === hit ? " hit" : ""));
      arc.style.opacity = face == null || face < 5 || side === hit ? 1 : .4 + face / 166;
    });
    numbers.forEach((number, side) => say(number, faces[side] == null ? "" : String(faces[side])));
    toggle(el, "plain", !drawn);
    for (const one of [dim, whole]) if (one.style.mask !== mask) one.style.mask = one.style.webkitMask = mask;
    if (now === left && mask === worn) return;
    if (now < left && mask === worn) { liquid.classList.remove("stirred"); void liquid.getBoundingClientRect(); liquid.classList.add("stirred"); }  // it moves for a moment, and only then
    [left, worn] = [now, mask];
    liquid.style.color = colourOf(now);
    dim.style.background = colourOf(now, .4);
    fill();
  } };
};
/* One's own shields in a ring; it answers whether they are off, as in NAV: nobody has shot them down. */
const tellRing = ring => next => {
  const off = next.more.systems.some(([system, on]) => system === "shields" && !on);
  ring.tell(off || !next.more.shields ? [] : next.more.shields.faces, document.body.classList.contains("has-ship") ? $("flown").style.mask : "", next.ship && next.ship.hull, null);
  return off;
};
function shields(box) {
  const ring = ringOf(), label = make("div", "", "bit-label"), name = make("div", "", "bit-name"), tell = tellRing(ring);
  box.append(label, ring.el, name);
  return next => {
    say(label, tell(next) ? "Shields, off" : "Shields");
    say(name, next.ship ? next.ship.name || "Ship" : "");
  };
}
/* On the first page of a phone and of a touch bar, round the drawing of the ship. */
const around = ringOf();
around.el.id = "around";
$("flown").after(around.el);
const tellAround = tellRing(around);
export const showAround = next => { if (!document.body.classList.contains("desk")) tellAround(next); };
/* The body, filled up to its health: that of the page of the pilot, copied when its drawings have come. */
function figure(box) {
  const standing = make("div", "", "standing"), dim = make("div", "", "pieces"), alive = make("div", "", "pieces alive");
  standing.append(dim, alive);
  caption(box, "Pilot");
  box.append(standing);
  return () => {
    const drawn = $("alive");
    if (dim.children.length !== drawn.children.length) for (const one of [dim, alive]) one.replaceChildren(...[...drawn.children].map(piece => piece.cloneNode()));
    alive.style.clipPath = drawn.style.clipPath;
    for (const look of ["low", "critical"]) toggle(alive, look, drawn.classList.contains(look));
  };
}
/* The contract that is tracked, whole, and the others that were accepted. */
function contract(box) {
  const inside = make("div", "", "bit-list contract");
  box.append(inside);
  let was = "", left = null;
  return next => {
    const { mission, others, ended } = next, seconds = !mission || mission.ends == null ? null : Math.max(0, Math.round(mission.ends - Date.now() / 1000));
    if (seconds != null && left) say(left, clock(seconds));
    const now = JSON.stringify([mission, others, ended]);
    if (now === was) return;
    was = now;
    left = null;
    const from = inside.scrollTop, parts = [];
    if (mission) {
      const top = make("div", "", "title"), text = make("div", mission.objective || "No objective in sight", "text");
      top.append(make("span", mission.title), make("b", amount(mission.done, mission.total)));
      parts.push(top, text);
      if (seconds != null) {
        const row = make("div", "Time left ", "left");
        left = make("b");
        say(left, clock(seconds));
        row.append(left);
        parts.push(row);
      }
      if (mission.objectives.length) parts.push(objectives(mission));
    } else if (!others.length) parts.push(make("div", "No mission", "text"), make("div", "Track a contract in the mobiGlas and it shows here.", "hint"));
    if (others.length || ended) parts.push(rest(others, ended));
    inside.replaceChildren(...parts);
    inside.scrollTop = from;
  };
}

/* The planet's flat map, with the places where the group is (helpers.web.planet). Longitude 0 is at the left of its
   picture, which goes round; `frame` is what is in the middle and how many times nearer than the whole planet. */
function chart(box) {
  const title = make("div", "", "bit-label given"), window_ = make("div", "", "chart"), ground = make("div", "", "ground"), pins = make("div", "", "pins"), list = make("div", "", "rows"), note = make("div", "", "hint");
  const both = make("div", "", "chart-box");
  window_.append(ground, pins);
  both.append(window_, list);
  box.append(title, note, both);
  /* Those that are at the same place, to the eye, share a mark: the first one's name and how many more there are. */
  const shares = row => row.kind === "pilot" || row.kind === "saved" && !row.back;
  const gathered = rows => rows.reduce((out, row) => {
    const near = shares(row) && out.find(one => one.kind === row.kind && shares(one) && Math.abs(one.at[0] - row.at[0]) < .09 && Math.abs(one.at[1] - row.at[1]) < .13);
    if (near) near.more++; else out.push({ ...row, more: 0 });
    return out;
  }, []);
  const mark = several(pins, () => { const one = make("div"); one.append(make("i"), make("b", "", "given")); return one; }, (one, row) => {
    one.className = `is-${row.kind}${row.back ? " is-back" : ""}`;
    one.style.setProperty("--squad", row.kind === "pilot" ? pages.squadColour(row.name) : "");
    toggle(one, "leftwards", row.at[0] > .62);
    one.style.left = row.at[0] * 100 + "%";
    one.style.top = row.at[1] * 100 + "%";
    say(one.lastChild, row.kind === "me" ? "" : row.more ? `${row.name} +${row.more}` : row.name);
  });
  const tell = several(list, () => { const one = make("div"); one.append(make("span", "", "given"), make("b")); return one; }, (one, row) => {
    one.className = `is-${row.kind}`;
    say(one.firstChild, row.kind === "me" ? row.name : row.kind === "pilot" ? `${row.name}, ${row.note}` : row.kind === "saved" && row.note.startsWith("shared by ") ? `${row.name} \u00b7 ${row.note.slice(10)}` : row.name);
    say(one.lastChild, row.kind === "me" ? "You" : row.kind === "contract" ? `Contract ${row.far}`.trim() : row.far);
  });
  let pictured = "";
  return next => {
    const map = next.map, planet = map && map.body && next.art ? map.body : "";
    say(title, map && map.title || "Map");
    toggle(window_, "none", !planet);
    toggle(note, "none", planet);
    say(note, planet ? "" : "No planet to show yet");
    if (!planet) { tell([]); return; }
    const address = `art/planet/${encodeURIComponent(planet)}?${encodeURIComponent(next.art.build)}`, [longitude, latitude, nearer] = map.frame;
    if (address !== pictured) { pictured = address; ground.style.backgroundImage = `url("${address}")`; }
    ground.style.backgroundSize = `${nearer * 100}cqw ${nearer * 100}cqh`;
    ground.style.backgroundPosition = `${(.5 - longitude * nearer / 360) * 100}cqw ${(.5 - (.5 - latitude / 180) * nearer) * 100}cqh`;
    mark(gathered(map.rows.filter(row => row.at)));
    const last = row => row.kind === "me" ? 1 : row.kind === "saved" && !row.back ? 2 : 0;  // the saved ones may be many
    tell(map.rows.slice().sort((a, b) => last(a) - last(b)));
  };
}

const SYSTEMS = { plant: "Power", engines: "Engines", weapons: "Weapons", shields: "Shields", coolers: "Coolers", sensors: "Sensors", life: "Life support" };
const LIGHTS = { pwr: "Power", wpn: "Weapons", thr: "Thrusters", shld: "Shields", cool: "Coolers", qdrv: "Quantum drive", radr: "Targeted", prox: "Proximity", hit: "Hit", misl: "Missile" };
const AIDS = { coupled: "Coupled", gsafe: "G-safe", esp: "ESP", gravity: "Gravity", wind: "Wind", stability: "Stability", proximity: "Proximity", landing: "Landing", limiter: "Limiter" };
const DRIVE = { idle: "Ready", aligning: "Aligning", traveling: "Under way", cooldown: "Cooling down" };

export const instruments = {
  speed: ["Speed", "ship", 3, 2, box => {
    const text = make("div", "", "bit-figure");
    caption(box, "Speed");
    box.append(text);
    const beneath = underneath(box, next => [next.more.flight && next.more.flight.boost != null ? `Boost ${next.more.flight.boost} %` : "", next.more.flight && next.more.flight.boost]);
    return next => {
      beneath(next);
      const flight = next.more.flight, now = flight && flight.speed != null ? thousands(flight.speed) : NONE;
      say(text, now, now === NONE ? "" : "m/s");
      text.style.setProperty("--n", Math.max(3, now.length + 1.2));
    };
  }],
  shields: ["Shields", "ship", 4, 4, shields],
  flight: ["Flight", "ship", 8, 2, box => {
    const word = make("div", "", "shout");
    word.append(make("b"), make("span"));
    caption(box, "Flight");
    const tell = figuresIn(box);
    box.append(word);
    return next => {
      const flight = next.more.flight || {}, ship = next.ship || {};
      // A warning takes the place of what can wait; and with nobody in the game, why there is nothing to say.
      const words = next.warning.full ? WARNINGS[next.warning.name] : next.where ? null : next.link === "live" ? ["Nobody in the game", "A menu, or it is loading"] : LINKS[next.link] || LINKS.no_game;
      toggle(box, "warned", words);
      toggle(word, "calm", !next.warning.full);
      if (words) { say(word.firstChild, words[0]); say(word.lastChild, words[1]); }
      const climb = ship.climb == null ? null : Math.round(ship.climb);
      tell([["Mode", ship.mode ? ship.spooling ? `${ship.mode}, spooling` : ship.mode : NONE], ["Operator", (flight.doing || NONE).replace(" navigation", "")], ["Heading", flight.heading == null ? NONE : flight.heading + "\u00b0"],
        ["Climb", with_(climb, "m/s"), climb != null && climb < -30 && ship.altitude != null && ship.altitude < 1000 ? "low" : ""], ["G", flight.g == null ? NONE : flight.g.toFixed(1), over(flight.g, 6, 9)],
        ["Hydrogen", percent(ship.h2), under(ship.h2, 20, 5)], ["Quantum", percent(ship.quantum), under(ship.quantum, 20, 5)],
        ["Decoys", plain(ship.decoys), under(ship.decoys, 6, 1)], ["Noise", plain(ship.noise), under(ship.noise, 2, 0)], ["Air density", flight.air == null ? NONE : flight.air.toFixed(2)], ["Shields", next.more.systems.some(([system, on]) => system === "shields" && !on) ? "Off" : percent(next.more.shields && next.more.shields.level)], ["Gear", ship.landed ? "Landed" : ship.on ? ship.on.gear == null ? "Moving" : ship.on.gear ? "Down" : "Up" : NONE]]);
    };
  }],
  signals: ["Warning lights", "ship", 6, 2, tags("Warning lights", next => next.more.lights.map(([name, level, blinks]) => [LIGHTS[name] || name, level === "off" ? "" : level, blinks]))],
  systems: ["Systems", "ship", 3, 2, tags("Systems", next => next.more.systems.map(([name, on]) => [SYSTEMS[name] || name, on ? "on" : ""]))],
  aids: ["Flight aids", "ship", 3, 2, tags("Flight aids", next => next.more.aids.map(([name, on]) => [AIDS[name] || name, on ? "on" : ""]))],
  guns: ["Guns", "ship", 3, 2, box => {
    const list = make("div", "", "rows");
    caption(box, "Guns");
    box.append(list);
    const tell = several(list, () => { const one = make("div"); one.append(make("span", "", "given"), make("b")); return one; }, (one, gun) => {
      say(one.firstChild, gun.count > 1 ? `${gun.count} \u00d7 ${gun.name}` : gun.name);
      say(one.lastChild, gun.ready === gun.count ? "Ready" : `${gun.ready} of ${gun.count}`);
      toggle(one, "low", gun.ready < gun.count);
    });
    return next => tell(next.more.guns);
  }],
  drive: ["Quantum drive", "ship", 4, 2, headline("Quantum drive", next => {
    const drive = next.more.drive;
    if (!drive) return { over: "", large: NONE, figures: [] };
    const going = drive.state === "traveling";
    return { over: drive.to ? DRIVE[drive.state] || drive.state : "", large: drive.to || DRIVE[drive.state] || drive.state, given: !!drive.to,
      figures: [...going ? [["Arrives in", drive.eta == null ? NONE : clock(Math.max(0, drive.eta))], ["Left", drive.left == null ? NONE : distance(drive.left)]] : [["Spool", percent(drive.spool)], ["Aligned", percent(drive.ready)]],
        ["Fuel", percent(next.ship && next.ship.quantum), under(next.ship && next.ship.quantum, 20, 5)]] };
  })],
  where: ["Place and law", "", 4, 2, headline("Place", next => {
    const place = next.more.whereabouts;
    if (!place) return { over: "", large: NONE, figures: [] };
    return { over: place.path.slice(0, -1).join(" \u203a "), large: place.path.at(-1) || NONE, given: true,
      figures: [["Law", place.law || "None"], ["Zone", place.armistice ? "Armistice" : "Not safe"], ["Crimes", place.crimes ? `Wanted, ${place.crimes}` : "None", place.crimes ? "low" : ""]] };
  })],
  server: ["Game and server", "", 4, 2, dials("Game and server", next => {
    const server = next.more.server;
    if (!server) return [];
    return [["Server", server.name || NONE], ["Ping", with_(server.ping, "ms"), over(server.ping, 160, 300)], ["Server FPS", plain(server.server_fps), under(server.server_fps, 20, 10)], ["FPS", plain(server.fps), under(server.fps, 40, 25)],
      ["GPU", with_(server.gpu, "ms")], ["CPU", with_(server.cpu, "ms")], ["Frame", with_(server.frame, "ms")],
      ["Video memory", with_(server.vram && server.vram[0], "GB"), server.vram ? over(server.vram[0] / server.vram[1], .92, .98) : ""]];
  })],
  vitals: ["Body and air", "", 9, 2, dials("Body and air", next => {
    const body = next.more.body;
    if (!body) return [];
    const on = !!next.foot;  // there health, oxygen and heart have pieces of their own
    return [...on ? [] : [["Health", percent(body.health), under(body.health, 50, 25)], ["Oxygen", percent(body.oxygen), under(body.oxygen, 50, 25)], ["Heart", plain(body.heart), over(body.heart, 130, 160)]], ["Food", percent(body.food), under(body.food, 16, 6)], ["Drink", percent(body.drink), under(body.drink, 16, 6)], ["Body", body.heat == null ? NONE : body.heat.toFixed(1) + " \u00b0C", body.heat == null ? "" : body.heat < 34 || body.heat > 40 ? "critical" : body.heat < 35.5 || body.heat > 38.5 ? "low" : ""],
      ["Outside", body.outside == null ? NONE : body.outside + " \u00b0C"], ["Air", body.breathable == null ? NONE : body.breathable ? "Breathable" : "No air", body.breathable === false ? "low" : ""], ["Pressure", body.pressure == null ? NONE : body.pressure.toFixed(2) + " atm"],
      ["Gravity", body.gravity == null ? NONE : body.gravity.toFixed(2) + " g"], ["Radiation", plain(body.radiation), over(body.radiation, 0, 50)], ...on ? [["Helmet", next.foot.helmet ? helmetSays(next.foot.helmet) : NONE]] : []];
  })],
  figure: ["Drawing of the pilot", "foot", 3, 6, figure],
  contract: ["Contracts", "", 4, 4, contract],
  map: ["Map", "", 4, 3, chart],
};
