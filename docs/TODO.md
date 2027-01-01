# Everything that is left (2027-01-01)

One list for all of it. The steps of the session with the game are in `live-session.md`. Questions go through AskUserQuestion.

## With the user and the game

- [ ] 1. A recorded fight: being targeted and hit, two or three decoys. Confirms LOCK, the sides of the shield, the countermeasures.
- [ ] 2. The chat's line over the game (Alt+Shift+Insert): write, send, the keyboard back in the game.
- [ ] 3. HOLD in ACTIONS (`Invoke ping`, 2 s).
- [ ] 4. Regenerate in the game's options: the app connects again by itself.
- [ ] 5. The taskbar icon, the balloon of the first close.
- [ ] 6. The packaged exe in the game's folder. DONE 2026-12-27 with the published v0.1.5 in LIVE, its USER.cfg without our lines: it
      found the game, wrote the lines in 1.1 s, showed the balloon, and at the next game start it was connected 3 s after the
      game's service came up, with nothing touched. Left: Start with Windows.
- [ ] 7. Orders groups. Alone with invented pilots, from the menu: DONE 2026-12-26 (flashlight, mobiGlas). Left: inside the game, where
      one's own is done too; the rhythms of lights; and with a friend, who downloads v0.1.5.

- [ ] 7b. The map, `/showlocation`, the jump and the meetings, inside the game: `live-session.md`, 8.

## Needs the user's word

- [x] 8. Push main and publish the release: v0.1.4, 2026-12-26 ("push y release").
- [x] 8b. v0.1.5 without Supabase: published 2026-12-26, 18:54 ("Sí, publícala").
- [x] 8c. v0.1.6, with the maps and the pilot on foot (19 to 23): published 2026-12-27, 20:17 ("publica lo que tenemos ya"). It also mends that
      v0.1.5 lost about half of the objectives of the group's contracts. The exe that GitHub built was checked before the tag (its own
      test, and the atlas of the real game, the same as from the source), and the published one after it. The user's v0.1.5 in LIVE offered it at its next
      start, changed itself, and made the atlas of their game in 4.1 s.
- [x] 8d. `tools/atlas/read_game.py`, the proof of the atlas, deleted on 2026-12-27 ("Sí, bórralo"): all that it did is in `src/helpers/atlas`.
- [x] 8e. From v0.1.7 to v0.3.1 (2026-12-28 to 2026-12-31): the web panel and its templates, the shared spots
      and the calibrations, the tables in the server (published on the server 2026-12-31), the map of the system
      and the shared locations. Checked on GitHub 2027-01-01: v0.3.1 is the Latest release.

## Mine, needs nobody

- [x] 9. An exe of today's main (b39cb21), checked, for the session and for the friend. Superseded by the published v0.1.5.
- [x] 10. The small leftovers of the reviews. Gone through one by one on 2026-12-26: four were still true, fixed by the helper and
      reviewed (in main, 971540c to b39cb21): the balloon of an update, a pilot's place cut at its end, no overlay when Windows has
      no room for its zoom, a recorder that went on working after a disk error. The rest was fixed already, or nobody would notice.
- [x] 11. HANDOVER.md up to today (e4ec5f4). Tell the helper to read it again.
- [x] 12. The release workflow's actions on Node 24 (f8a42f1). Tried only by GitHub: after the push, `gh workflow run build-on-tag.yml`
      (it builds and publishes nothing) before the tag.

## Later, when the user says

- [ ] 13. Voice commands (own brainstorm).
- [x] 14. Supabase out: our own server on the user's Cloudflare does all it did. In main and published as v0.1.5 (2026-12-26, 18:54). The
      user is on it since 18:39, with the game open; gave two orders to five invented pilots from ACTIONS, done 0 ms from their moment.
- [ ] 14b. The Supabase project `scDashBoard`: "Déjalo unos días" (2026-12-26). Ask again after they have played some days with the new
      server; deleting it cannot be undone, and SCLogAnalyzer's is another one.
- [ ] 15. The rest of SCLogAnalyzer's tools: kill statistics, tournaments, alarms and timers, the shared log of events, RSI profiles,
      VIP alerts, Discord messages. The user chooses which.

## The maps and the pilot on foot (approved 2026-12-27)

The design is in `superpowers/specs/2026-12-27-maps-and-on-foot-design.md`. Each piece is joined to main and shown by itself.

- [x] 19. The pilot on foot, and the time that a contract has left. In v0.1.6.
- [x] 20. The atlas: what the game's own files know of its planets, read by each app from its player's game. In v0.1.6.
      An exe built on this PC on 2026-12-27 passed its own test and read the real game in 4.9 s, the same atlas as from the source.
- [x] 21. Where the contract is, and the jump drawn. In v0.1.6.
- [x] 22. The map in the overlay, with the player's own point after a `/showlocation`. In v0.1.6.
- [x] 23. A place to meet, told to the group. In v0.1.6: both pilots need it.
- [ ] 24. To see in play, when it happens: what lowers the most that the health can reach (then the overlay can say WOUNDED), an outpost
      in Stanton, and the angles of the other planets, one `/showlocation` at a known place of each.

## The web panel (approved 2026-12-28)

Guty's touch panel inside the app: `superpowers/specs/2026-12-28-web-panel-design.md`, plans `2026-12-28-web-panel-*`.

- [x] 25. The server, the page with its buttons, the code, SETTINGS and the tray. Built and tried in a browser with an invented
      flight, 2026-12-28; published in v0.1.7. Left: the user's phone, Guty's touch bar and the game (`live-session.md`, 9).
- [x] 26. The game's drawings: the ship that is flown, the icons, the body on foot. Published too, the same left.
- [x] 27. The helmet and every accepted contract, from the Game.log (the user's exception of 2026-12-28), read as SCLogAnalyzer does:
      `helpers/gamelog/events.py`. Tried with the 19 logs of LIVE 5.0 that there are. Published too, the same left.
- [x] 28. The touch screen of the PC, without taking the focus from the game (from gutiforall's `ventana_edge.py`). Only for who has a touch
      screen on the PC where they play. Tried on the user's second monitor with fingers made by Windows, 2026-12-28: each touch arrives
      once and the window in front stays. Left: a real touch screen, the game in front, and the mouse kept out (`live-session.md`, 9).
- [x] 30. That touch screen is found by itself, a button opens the panel on it, and a link opens the browser, with no code on this PC. Made for
      Guty's Xeneon Edge (2560x720). Left: seeing it on his (`live-session.md`, 9).
- [x] 31. The mouse locked out of the touch panel says so all the time, and how to undo it (Guty, 2026-12-28). Left: with real windows, on his.
- [x] 32. Group, squads, groups from the panel, My panel, SIMULATE and Spanish on the page, by gutiforall (#3), accepted as it was on
      2026-12-29. Left: the game (`live-session.md`, 9 g).
- [x] 33. GitHub runs the tests on each push to main and on each pull request (`.github/workflows/tests.yml`), 2026-12-29.
- [x] 34. The page of a monitor or a large tablet (user, 2026-12-29): `superpowers/specs/2026-12-29-big-screen-design.md`. Tried in a
      browser with invented figures and with the two recorded flights. Left: the game (`live-session.md`, 9 h).
- [x] 35. The group first on a monitor, with PVE, PVP and Technical, the talk and the map (user, 2026-12-29):
      `superpowers/specs/2026-12-29-group-board-design.md`. Left: the game (`live-session.md`, 9 h).
- [ ] 37. The pilots of the group in GROUPS, squad by squad, and moving them there; and a key for each of the three windows (user,
      2026-12-29). Left: the game (`live-session.md`, 10).
- [ ] 36. *Locate me*: `/showlocation` with a button (user, 2026-12-29), in the same design. Left: whether the game's chat takes it
      (`live-session.md`, 9 i).
- [x] 38. In the web panel, one's own server by one's name in every size; the drawings of 16 more ships, the 890 Jump among them, and
      no other ship in the place of one that the game does not draw (user, 2026-12-29).
- [ ] 39. The captures keep what the Game.log says and each `/showlocation`, and play it back (user, 2026-12-30):
      `superpowers/specs/2026-12-30-capture-log-design.md`. Left: the game (`live-session.md`, 11).
- [x] 40. Saved spots and the way back to them (user, 2026-12-30): `superpowers/specs/2026-12-30-saved-spots-design.md`. Tried in the game by the user, 2026-12-30, Pyro IV that turns too.
      Left: one reading in Stanton, to know whether it is turned as Pyro is.
- [x] 41. The map of the system, in space (user, 2026-12-30): `superpowers/specs/2026-12-30-system-map-design.md`. Tried in the game by the user, 2026-12-30.
- [x] 42. No key with Ctrl, and SAVE beside LOCATE on the overlay (user, 2026-12-30). Tried in the game by the user, 2026-12-30.
- [x] 43. Tables in our server that make themselves for the owner, and SQL (user, 2026-12-31): `superpowers/specs/2026-12-31-server-tables-design.md`.
      Published 2026-12-31 (70a1289), with an admin key.
- [ ] 44. Saved spots that are shared, with one's group or with everybody (user, 2026-12-31): `superpowers/specs/2026-12-31-locations-design.md`.
      Left: the game with somebody else (`live-session.md`, 14).
- [ ] 45. How each planet is turned, learnt once and shared (user, 2026-12-31): `superpowers/specs/2026-12-31-calibration-design.md`.
      Stanton is not turned as Pyro is: gutiforall measured Wala, 2026-12-31 (PR 4). The five that were in the code are rows of the
      published table, and no longer in the app (user, 2026-12-31).
      Left: the game: a planet that nobody has measured, and Stanton (`live-session.md`, 15).
- [ ] 46. LOCATIONS in the web panel: to any place of the game, and to the saved spots (gutiforall, PR 4, 2026-12-31). Tried by them on Wala.
      Left: the arrow made exact by itself, the routes, and sharing from the page.
- [x] 47. The web panel's code put in order: templates (lit-html), and nothing written twice (user, 2026-12-31):
      `superpowers/specs/2026-12-31-web-templates-design.md`. Every page says the same of a thing, with the overlay's limits.
- [x] 29. The overlay tells the helmet, and the hull and the health with their %. Left: seeing it in the game.

## Ideas on hold

- [ ] 16. The character's equipment and wounds, from the Game.log. The user, 2026-12-27: nothing new from the log for now.
- [ ] 17. Orders: from the chat's line, to some members only, numbers by hand, a script with its times for a film.
- [ ] 18. ACTIONS favourites on the overlay; a button that gives the keyboard back to the game.

Unconfirmed, to tell and not to ask: Windows' own scale is applied to the overlay (nothing changes at 100 %).

Known and left as it is (2026-12-27): SCLogAnalyzer kept a `config.json` in the same folder and with the same name as ours, and our
first start empties it. The user: that file is obsolete, SCLogAnalyzer is not used any more.
