/* What web_shots.py puts in the web panel before the page's own scripts, so that two pictures of the same are the same:
   a clock that goes only when it is told to, a stream through which the tool speaks, nothing kept from before, and nothing
   that moves. It writes down what would move, and what the page sends. The page knows nothing of it. */
(() => {
  const real = { Date, Image, fetch: window.fetch.bind(window), later: window.setTimeout.bind(window) };
  const T0 = Date.UTC(2026, 11, 31, 19, 15, 30);
  let now = 0, last = 0, waiting = 0, moved = 0, leaving = false, stream = null, sent = [];
  navigation.addEventListener("navigate", event => { leaving ||= !event.destination.sameDocument; });

  /* ---- the clock ---- */
  const timers = new Map();
  const later = (act, ms, every) => { timers.set(++last, { at: now + Math.max(0, ms || 0), every, act }); return last; };
  window.setTimeout = (act, ms) => later(act, ms, 0);
  window.setInterval = (act, ms) => later(act, ms, Math.max(1, ms || 0));
  window.clearTimeout = window.clearInterval = id => { timers.delete(id); };
  window.Date = class extends real.Date {
    constructor(...what) { super(...what.length ? what : [T0 + now]); }
    static now() { return T0 + now; }
  };
  Math.random = () => .4321;
  const line = new MessageChannel(), next = [];  // the browser makes a timer of 0 ms wait for 4, once there have been a few
  line.port1.onmessage = () => next.shift()();
  const turn = () => new Promise(done => { next.push(done); line.port2.postMessage(0); });
  /* Lets so many ms go by, each timer at its time, with what comes after it. */
  async function pass(ms, beats = true) {
    const until = now + ms;
    for (;;) {
      const due = [...timers].filter(([, one]) => one.at <= until).sort((a, b) => a[1].at - b[1].at || a[0] - b[0])[0];
      if (!due) break;
      const [id, one] = due;
      now = Math.max(now, one.at);
      if (one.every) one.at += one.every; else timers.delete(id);
      if (beats) say("beat", "1");
      moved++;
      one.act();
      await turn();
    }
    now = until;
  }

  /* ---- what comes and what goes ---- */
  const hold = promise => { waiting++; const free = () => { waiting--; moved++; }; promise.then(free, free); return promise; };
  window.fetch = (where, what = {}) => {
    const kind = new Headers(what.headers).get("Content-Type");
    sent.push([String(where), what.body === undefined ? null : JSON.parse(what.body), ...what.method === "POST" && kind === "application/json" ? [] : [`${what.method} ${kind}`]]);
    return hold(real.fetch(where, what).then(async answer => {  // with all of it here already: what is read of it takes no time
      const text = await answer.text();
      return { ok: answer.ok, status: answer.status, headers: answer.headers, text: async () => text, json: async () => JSON.parse(text) };
    }));
  };
  window.EventSource = class {
    static CONNECTING = 0;
    static OPEN = 1;
    static CLOSED = 2;
    constructor(address) { this.readyState = 1; this.acts = {}; stream = this; sent.push(["stream", String(address)]); }
    addEventListener(kind, act) { (this.acts[kind] ??= []).push(act); }
    close() { this.readyState = 2; if (stream === this) stream = null; }
  };
  function say(kind, data) {
    if (!stream) return;
    const event = { type: kind, data }, from = stream;
    for (const act of from.acts[kind] || []) act.call(from, event);
    from["on" + kind]?.(event);
  }
  window.Image = function (...size) {
    const image = new real.Image(...size);
    hold(new Promise(done => { for (const how of ["load", "error"]) image.addEventListener(how, () => real.later(done, 0)); }));
    return image;
  };
  Object.defineProperty(navigator, "vibrate", { value: how => { sent.push(["vibrate", how]); return true; } });
  Object.defineProperty(navigator, "userActivation", { value: { hasBeenActive: true, isActive: true } });

  /* ---- nothing from before, and nothing that moves ---- */
  for (const name of ["localStorage", "sessionStorage"]) {
    const box = new Map();
    Object.defineProperty(window, name, { value: { getItem: key => box.get(key) ?? null, setItem(key, value) { box.set(key, String(value)); }, removeItem(key) { box.delete(key); }, clear() { box.clear(); } } });
  }
  const quiet = new CSSStyleSheet();
  quiet.replaceSync("*,*::before,*::after { animation:none!important; transition:none!important; caret-color:transparent!important; scroll-behavior:auto!important }");
  document.adoptedStyleSheets = [quiet];

  /* ---- what is seen ---- */
  const seen = el => { const box = el.getBoundingClientRect(); return box.width > 0 && box.height > 0 && getComputedStyle(el).visibility === "visible" ? box : null; };
  /* The buttons that a finger can reach, from top to bottom and from left to right: [text, x, y, width, height]. */
  function buttons() {
    const those = [];
    for (const el of document.querySelectorAll("button")) {
      const box = seen(el);
      if (!box) continue;
      const x = box.x + box.width / 2, y = box.y + box.height / 2, under = document.elementFromPoint(x, y);
      if (under && el.contains(under)) those.push([el.innerText.replace(/\s+/g, " ").trim(), Math.round(box.x), Math.round(box.y), Math.round(box.width), Math.round(box.height)]);
    }
    return those.sort((a, b) => a[2] - b[2] || a[1] - b[1]);
  }
  /* What would be moving by the styles, had it not been stopped: [how, x, y, width, height]. */
  function moving() {
    quiet.disabled = true;
    const those = document.getAnimations().map(one => [one.animationName, seen(one.effect.target)]).filter(([, box]) => box).map(([how, box]) => [how, ...[box.x, box.y, box.width, box.height].map(Math.round)]);
    quiet.disabled = false;
    return those.sort((a, b) => a[2] - b[2] || a[1] - b[1] || (a[0] < b[0] ? -1 : 1));
  }
  window.still = {
    pass, buttons,
    state(next) { say("message", JSON.stringify(next)); },
    touch(event) { say("touch", JSON.stringify(event)); },
    cut() { stream?.onerror?.(); },
    /* The list in the middle goes so many pixels down, as with the wheel, and at once. */
    wheel(by) {
      let el = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
      while (el && !(el.scrollHeight > el.clientHeight && /auto|scroll/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
      if (el) el.scrollTop += by;
    },
    /* Until there is nothing left to come: what was asked, the drawings and the letters. A page that is leaving never rests: it is cut short when the other comes. */
    async settle() {
      const from = performance.now();
      for (let calm = 0; calm < 3;) {
        if (performance.now() - from > 8000) throw new Error("the page never rests: " + JSON.stringify(sent.slice(-3)));
        const before = moved;
        await (waiting ? new Promise(done => real.later(done, 2)) : turn());
        await pass(0);
        calm = waiting === 0 && moved === before ? calm + 1 : 0;
      }
      if (document.fonts.status !== "loaded") await document.fonts.ready;
      if (leaving) await new Promise(() => {});
    },
    /* The middle of what says one of `words`: a button, or with `any` whatever it is, the one number `which` of them. Its list goes to it when it is out of sight. */
    find(words, which, any) {
      const text = el => (any ? [...el.childNodes].map(one => one.nodeType === 3 ? one.data : "").join("") : el.innerText).replace(/\s+/g, " ").trim();
      const all = [...document.querySelectorAll(any ? "body *" : "button")].filter(el => seen(el) && text(el)).sort((a, b) => a.compareDocumentPosition(b) & 2 ? 1 : -1);
      const same = all.filter(el => words.includes(text(el))), el = (same.length ? same : all.filter(el => words.some(word => text(el).startsWith(word + " ") || text(el).endsWith(" " + word))))[which - 1];
      if (!el) return { all: all.map(text).slice(0, 80) };
      const middle = () => { const box = el.getBoundingClientRect(); return [box.x + box.width / 2, box.y + box.height / 2]; };
      let [x, y] = middle(), under = document.elementFromPoint(x, y);
      if (!under || !el.contains(under)) for (let box = el.parentElement; box; box = box.parentElement) {
        if (box.scrollHeight <= box.clientHeight && box.scrollWidth <= box.clientWidth || !/auto|scroll/.test(getComputedStyle(box).overflow)) continue;
        const those = box.getBoundingClientRect(), scale = those.width / box.offsetWidth;
        box.scrollTop += (y - those.y - those.height / 2) / scale;
        box.scrollLeft += (x - those.x - those.width / 2) / scale;
        [x, y] = middle();
        under = document.elementFromPoint(x, y);
        break;
      }
      return under && el.contains(under) ? { x, y } : { covered: under && (under.id || under.className || under.tagName) };
    },
    field(which) {
      const box = [...document.querySelectorAll("input")].filter(seen)[which - 1]?.getBoundingClientRect();
      return box ? { x: box.x + box.width / 2, y: box.y + box.height / 2 } : { all: [] };
    },
    /* Asks for all the drawings before they are needed: then a picture never comes before one of them. In the two ways: a mask asks for its own as if
       it were of another place, and does not take one that was asked for otherwise. */
    async ready(drawings) {
      window.kept = await Promise.all(drawings.flatMap(address => [null, "anonymous"].map(async how => {
        const one = new real.Image();
        one.crossOrigin = how;
        one.src = address;
        await one.decode().catch(() => {});
        return one;
      })));
    },
    facts() {
      const those = sent, fields = [...document.querySelectorAll("input")].filter(seen).map(el => [el.type, el.value, el.placeholder, el.maxLength, el.readOnly, el === document.activeElement]);
      sent = [];
      return { texts: document.body.innerText, buttons: buttons(), fields, moving: moving(), sent: those };
    },
    /* For how long what was said to whoever uses the page stays: it passes that time. */
    async noted() {
      const from = now, there = () => seen(document.getElementById("note"));
      if (!there()) return 0;
      while (there() && now - from < 9000) await pass(100);
      return now - from;
    },
  };
})();
