# The web panel with templates, and nothing written twice: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the same web panel, to the pixel, written with templates, with each thing worked out and drawn in one place.

**Architecture:** `panel.html` loads one module, `main.js`. `lib/` talks to the PC and the browser, `facts/` turns a state into words, units and colours, `parts/` has the pieces that several pages share, and `pages/` one file each. They draw with lit-html, copied in `vendor/lit/`. `es.js` goes on putting the Spanish over what is written.

**Tech stack:** the browser's own modules, lit-html 3.3.3, no build step; the checks in Python 3.12, with Edge driven through `websockets`, that the app has already.

**Spec:** `docs/superpowers/specs/2026-12-31-web-templates-design.md`

## Global constraints

- Not a pixel, a text nor a request to the PC may change. What is not alike among today's copies stays, and goes in `docs/web-panel-differences.md` (settled on the same day: what each one says now is in the design).
- A phrase goes whole in one `${}`: never `<b>Hull ${n} %</b>`, but `<b>${`Hull ${n} %`}</b>`.
- No `unsafeHTML` but for our own icons (`lib/icon.js`). No text of the game nor of others in an attribute that runs.
- Nothing on `window` among our files, but `window.show` and `window.STILL`, for the pictures, and `window.translated`, of `es.js`.
- No build step, nothing from the internet, no new package in `requirements.txt`.
- What is under a finger stays the same element: lists of people, buttons and letters go with `repeat` and a key.
- `src/helpers/web` does not change. If a file has to be served otherwise, stop and say it.
- Code, comments and commits in English.

## Review focus

1. A finger down on a button while a new state comes: the press ends on the same button, also through the touches of the app. (Tasks 6 to 9)
2. The lists keep where they were scrolled to when a state changes them. (Tasks 5 to 9)
3. The text that one is writing, and where the cursor is, stay when a state comes: names, passwords, the search and the talk. (Tasks 7 to 9)
4. The stream is lost and comes back, and the game closes and opens, on every page. (Tasks 3 to 9)
5. Another ship, or another version of the game, while its drawings are still coming. (Task 5)
6. The names of players and places that are also words of ours ("On", "Power", "Cave") are not translated. (Tasks 6 to 9)

---

### Task 1: The pictures of today

**Files:**
- Create: `tools/dev/web_shots.py`, `tests/test_web_shots.py`
- Modify: `tools/dev/web_panel.py` (more states)

**Interfaces:**
- Produces: `web_shots.py take <folder> [--web <src/web>] [--only <word>]` and `web_shots.py compare <before> <after>`, that says each one that differs, writes a picture of where, and leaves with 1.
- Produces: `browser.py` in `tools/dev`: `Edge(port)` with `open(address, width, height, language)`, `run(script) -> value`, `picture() -> bytes`, `close()`; it has no window, and a folder of its own that goes with it.

- [ ] **Step 1: States.** Add to `STATES`: sixteen pilots in squads and in none, one leads; spots of one's own and of others with the way to one, `ask`, and a place of the game with its route; the map with all its marks; two that differ in one figure, for what stays the same element.
- [ ] **Step 2: Failing test:** `compare` of a folder with itself finds nothing; with one pixel changed, a text changed or a request missing, it says which.
- [ ] **Step 3: Write it.** For each shape (390x750, 844x390, 1280x360, 1920x1080), language (en, es), page and state: the picture, the visible texts in their order, and what pressing each button of it sends to the PC. `Date`, `Math.random` and the timers stand still, and nothing moves. The game's drawings are made-up ones. It takes the pages in several tabs at once, and ends in some two minutes.
- [ ] **Step 4:** taken twice from the code of today, they are the same. Taken from it with one colour changed, it is seen.
- [ ] **Step 5: Commit:** `Pictures of every page of the web panel, to compare`. From here on, "**the pictures**" is: take, compare with the ones of this commit, and nothing differs.

### Task 2: The same code, as modules

**Files:** Create `src/web/main.js`, `src/web/vendor/lit/*`; modify the seven scripts, `panel.html`, `tests/test_web_page.py`.

- [ ] **Step 1: Failing checks** in `test_web_page.py`: `panel.html` has one script of ours and `es.js`; the files of `vendor/lit` have the SHA-256 written in the test; every `import` names a file that is there; every file is reached from `main.js`; no phrase is cut in a template (a text beside a `${}` in the same element, but for spaces).
- [ ] **Step 2: Write it.** Each script exports what the others took from `window`, and imports what it takes. Nothing else changes in them.
- [ ] **Step 3: The pictures, and the suite.** The packaged exe has the new folders: `tools/build.py --build` and its `--self-test`.
- [ ] **Step 4: Commit:** `The web panel's scripts as modules`

### Task 3: What has no screen

**Files:** Create `src/web/lib/{pc,keep,stream,touch,note,icon,dom}.js`.

**Interfaces:**
- `pc.js`: `ask(where, what) -> answer | null` and `tell(where, what, {ms}) -> boolean`, that says why not with `note`. It takes the place of the ten calls. Leaves for the door when the answer is 401, where it does today.
- `keep.js`: `kept(name, otherwise, {session})`, `keep(name, value, {session})`; a private window keeps nothing and breaks nothing.
- `dom.js`: `html`, `render`, `nothing`, `repeat`, `classMap`, `styleMap` of lit, and `$`.
- `stream.js`: `listen({state, lost, touch})`. `touch.js`: `touched(what)`, `SCREEN`, `HOME`.

- [ ] **Step 1: Failing checks,** run in Edge by `tests/test_web_lib.py`: each kind of answer (200 with `why`, 200 without, 401, 403, 500, none) says and does what it does today; `keep` with a browser that refuses.
- [ ] **Step 2: Write them, and use them in the pages as they are.** No `fetch(` nor `Storage` stays out of `lib/`.
- [ ] **Step 3: The pictures, and the suite. Commit:** `One way to talk to the PC, and one to remember`

### Task 4: The facts

**Files:** Create `src/web/facts/{figures,ship,pilot,group,contract,words}.js`, `tests/test_web_facts.py`, `docs/web-panel-differences.md`.

**Interfaces:**
- `figures.js`: `level(value, low, critical) -> "" | "low" | "critical"`, `over(value, low, critical)`, `percent`, `count`, `thousands`, `clock`, `distance`, `NONE`.
- A fact is `{title, value, unit, look}`. `ship.js`: `hull, altitude, hydrogen, quantum, decoys, noise, climb, gear, lights, mode, shieldsOff, second`. `pilot.js`: `health, oxygen, food, drink, heart, outside, air, zone, crimes, helmet, ceiling, stance`. `group.js`: `value, inShip, here, doing, breath, faces, figures`. `contract.js`: `secondsLeft, amount, objectives`. `words.js`: `nobody(state)`, `WARNINGS`, `LIGHTS`, `SYSTEMS`, `AIDS`, `DRIVE`.
- Where two pages differ today, the fact takes a name for it: `hydrogen(ship, {plain: true})`; each one is a line of `web-panel-differences.md`, with where it is and what each one does.

- [ ] **Step 1: Failing checks,** in Edge: each fact with none, 0, its two limits and one under them, for a jump, over the sea, landed, and falling; with the values written by hand from today's code.
- [ ] **Step 2: Write them, and use them in the pages as they are.** What the table of the spec has goes: no threshold stays in a page.
- [ ] **Step 3: The pictures, and the suite. Commit:** `Each figure worked out in one place`

### Task 5: The parts

**Files:** Create `src/web/parts/{ring,body,shield,dials,tags,contract,map,keyboard,key,way,drawings}.js`.

**Interfaces:** each exports a function that gives a template: `dials(facts)`, `tags(list)`, `contract(state, {whole})`, `bodyOf(health)`, `shield(faces, {size})`, `keyboard(entry)`, `gameKey(key, state)`, `wayTo(spots)`. `ring()` and `map()` keep what they remember (the liquid, the picture that is shown) and give `{el, tell}`, as today.

- [ ] **Step 1: Failing checks,** in Edge: a list that changes keeps its elements and its scroll; a key held to switch off sends once, and not when it is let go early; the drawings of a ship that comes after another do not show.
- [ ] **Step 2: Write them, one at a time, each used by the pages as they are in the place of their copies.** The pictures after each one.
- [ ] **Step 3: The suite. Commit,** one for each part or for two that go together: `The contract, drawn in one place`, and so on.

### Tasks 6 to 9: The pages, one at a time

| Task | Files created in `src/web/pages/` | It takes the place of |
| --- | --- | --- |
| 6 | `actions.js`, `mission.js`, `first.js` | the rest of `panel.js` |
| 7 | `locations.js` | `locations.js` |
| 8 | `group.js`, `rooms.js` (the list of groups, and a new one) | `group.js` |
| 9 | `own.js`, `layouts.js` (where each piece goes), `board.js` | `own.js`, `board.js`, `instruments.js` |

**Interfaces:** each page exports `{name, draw(state)}`; `main.js` calls `draw` of the one that is open, and of the others only when they are opened.

For each one:

- [ ] **Step 1: Failing checks,** in Edge: the lines of the Review Focus that are of this page.
- [ ] **Step 2: Write it** as templates over the facts and the parts, and take the old one away.
- [ ] **Step 3: The pictures, and the suite.** What `test_web_page.py` looked for in that source goes to looking at what the page does.
- [ ] **Step 4: Commit:** `<Page>, with templates`

After Task 9: none of the seven old files is there, and `make(` is in none.

### Task 10: The styles

**Files:** Modify `src/web/panel.css`, `tests/test_web_page.py`.

- [ ] **Step 1: Failing checks:** each colour that is used more than twice has a name in `:root`, and is written nowhere else; no selector that names what is not in the page.
- [ ] **Step 2: Write it.** Rules that say the same for several go together only where their order allows it. The pictures after each block.
- [ ] **Step 3: The suite. Commit:** `Each colour of the web panel has one name`

### Task 11: That it is not slower, and what is written about it

- [ ] **Step 1:** `web_shots.py time`: a hundred states with sixteen pilots on the monitor and on the phone, before the first commit and now, with the processor held to a sixth. Not slower than today.
- [ ] **Step 2:** the exe, with its `--self-test`, and with the internet cut.
- [ ] **Step 3:** `docs/GUIDE.md` (how the panel is written, and the rule of the phrases), `docs/TODO.md`, the licences of what goes in the exe. Commit: `How the web panel is written`

### After the last task

- One fresh review of the branch, with the Review Focus; its serious findings are mended with a check that failed first.
- The list of differences goes to the user, to decide on each.
- **With the user:** a look on the phone and on the monitor. Then ask about merging and publishing, and tell gutiforall that `src/web` is free.
