# Where the contract is, and the jump — plan

> Tasks run with their failing checks first. Tests are plain scripts (`FAILURES: none` is the last line), run with the project's own `.venv` and `-B`.

**Goal:** the overlay says where one's contract takes place, on one's own line and on the pilots' rows, and draws the jump under way.

**Spec:** `docs/superpowers/specs/2026-12-27-maps-and-on-foot-design.md`, sections 3, 4 and 7. On top of the atlas (`helpers/atlas`, sections 2).

**How it goes:** `Finder` (made once for each atlas) finds places in sentences and in the telemetry. The `Tracker` asks it with each frame and leaves what it found on the state (`S.goal`, `S.here`, `S.places`), so the overlay and the group read the same thing. Nobody holds the atlas but its keeper: everybody else gets a function, `places()`, that gives the finder there is now, or None.

## For all the tasks

- With no atlas, no place in the words or a body that the atlas does not have, everything is drawn as before, **stroke for stroke**.
- What a peer sends is checked in `payload.py` and never raises, neither there nor while it is drawn.
- Nothing is worked out twice in a redraw that could be kept: the overlay redraws up to 30 times a second and takes 2 % of a core.
- Names, words and comments in English; the names of the places come from the game, in its language.

### Task 1: The finder (done, by the reviewer)

`src/helpers/atlas/spots.py`, `spot_payload` and `read_spot` in `payload.py`, `tests/test_spots.py`, `tests/small_atlas.py`.

- Produces: `Spot(body, name, km | None)`; `Finder(atlas)` with `.atlas`, `.in_text(text)`, `.of_id(ident)`, `.of_location(hierarchy)`, `.mark(spot, text) -> (place, planet)`; `ContractSpot().update(mission, finder)`; `surface_km(atlas, one, other)`; `far(km)`.

### Task 2: From the telemetry to the group

**Files:** `src/helpers/overlay/state.py`, `src/helpers/realtime/payload.py`, `src/helpers/realtime/bridge.py`, `src/helpers/overlay/overlay.py`, `src/helpers/core/app_services.py`, `src/helpers/ui/settings_page.py` (`SENDS`), `docs/GUIDE.md` ("What your app sends of you")
**Checks:** `tests/test_contract_place.py`, its parts "the tracker", "the group" and "who gives them"; `tests/test_settings_page.py`

- `Tracker(places=None)`: a function that gives the finder there is, or None. `S.places` is that finder; `S.goal`, a `ContractSpot` updated with `S.mission`; `S.here`, `of_location` of the hierarchy, which is kept over the frames without a pilot and forgotten when the location is.
- `player_state_payload`: the key `goal`, only when there is one. `participant_from_envelope`: `goal`, a `Spot` or None. Where I am does not go to the group yet.
- `places=lambda: None` is the last argument of `Overlay`, `RealtimeBridge` and `AppServices`; the overlay gives it to both of its trackers. `gui.py` and the keeper are the reviewer's (Task 4).
- SETTINGS says that the place of the mission goes to the group ("its place"), in lines that the smallest window shows whole; the guide says it too.

### Task 3: The mark

**Files:** `src/helpers/overlay/panel.py`
**Checks:** `tests/test_contract_place.py`, its parts "my line", "the rows" and "the redraws"; the picture of the design, `assets/2026-12-27-maps/map-ship.webp`

- The ring: a circle of radius 3.6 with a stroke of 1.3 and a dot of 1.3 in it, 9 px left of its words and 4 above their baseline. Amber on my line, the colour of the title on the rows.
- **My line:** the mark goes before the progress and the time, which stay where they are. Its words are what the objective does not say, `finder.mark(S.goal, objective)`, as `Padre's Storage, Nyx I`, then two spaces and how far it is from `S.here`, when that is known (`surface_km`, `far`). Size 12, weight 600, `TEXT`. With neither words nor distance there is no mark.
- **What gives way:** the mission's words keep 330 px in the full layout and 200 in the compact one, and more when there is room. The mark takes what is left of the line; when it is not enough, first the distance goes, then the name of the place is cut, and the planet stays whole.
- **The rows** (full layout; the compact ones and PVP have no mission): title, ring, `finder.mark(goal, "")`, in the place of the objective, as `Padre's Storage, Nyx I`. A goal that is only a body leaves the objective when the objective says it. The mark takes 60 % of the column at most and less when the title is short; the planet stays whole.
- `Changes` draws again when what a mark says changes, and only where marks show.

### Task 4: The keeper gives the finder (the reviewer)

`AtlasKeeper.finder`, made in its thread with the atlas; `gui.py` makes the keeper before the services and gives them `places=lambda: atlas.finder`.

### Task 5: The jump (the reviewer)

`GdipCanvas.image`, a disc of the planet's map (`helpers/overlay/globe.py`), who reads the maps in a thread, and the strip (`helpers/overlay/jump.py`): where from, how far along, where to.

### Task 6: The guide, the pictures, the look of it (the reviewer)

As in the piece before: `docs/GUIDE.md`, `README.md`, `docs/TODO.md`, suite, whole app, mutants, a fresh review, one pass of fixes.
