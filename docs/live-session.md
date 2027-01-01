# The next session with the game

Done on 2026-12-25: the live test (18:38-19:03) and a recorded flight (19:31-19:44, `captures/20261225-193107.jsonl`,
reviewed with `tools/flight/`): no fight in it. What both taught is in the designs and in `docs/GUIDE.md`.

Before: stop qwen4 (port 8088; ask if I did not start it) and tell the user that the harness loses its model.

1. **Being targeted, recorded** (CAPTURES > Record): does RADR go red when somebody targets you, before the first hit?
   Does the side of the shield that the app marks agree with the game's? Spend two or three decoys. Quickest guess:
   Arena Commander against NPCs (nobody has tried whether it sends telemetry). Read it with
   `tools/flight/review.py <capture> <out dir>`: lights.txt has RADR, HIT and MISL.
2. **The chat's box.** In this order; the first one needs no game and cannot fire anything.
   a. Without the game, a capture playing and Notepad in front: Alt+Shift+Insert, write `@ # € ~ ñ á ¿`, Enter, go on typing at
      once: the rest must land in Notepad. Again with Esc.
   b. On foot in the hangar: the same, then WASD with no click. Does a light strip flash when it opens?
   c. Keys that were down: hold W, open the line, let W go while writing, Enter: does the pilot stop? In the ship: does it go
      on strafing (Alt and Shift are down when the game loses the keyboard)?
   d. The mouse in flight: with the line open, does the ship go on turning? With the fire button held?
   e. A click on the game: the line closes; the key again: the words are back. Alt+Tab, quick and slow: where does it land?
   f. Win+L and a UAC prompt with the line open: who has the keyboard after it?
   g. `CHAT` with the mouse; the overlay at the bottom, on the second monitor, at 2x; dragging it with the line open.
   h. During a loading screen, press the key: does the overlay freeze until the game answers?
3. **HOLD** in ACTIONS: `Invoke ping`, 2 s, in the ship. Does the answer come at the start or at the end?
4. **Regenerate** in Options > Comms, FOIP, VR & Head Tracking: the overlay drops and comes back by itself.
5. **The window:** taskbar icon; the balloon of the first close (X).
6. **The packaged exe** in the game's folder: the balloon and USER.cfg, done on 2026-12-27. Left: Start with Windows.

7. **Orders groups.** With nobody else, first: create a private group with ORDERS on, and from main's checkout
   `.venv\Scripts\python.exe tools\realtime_tester.py --pilots 5 --group "<name>"` (tried live on 2026-12-25 with a made-up
   creator, and on 2026-12-26 by the user from the menu: five obeyed, 0 ms from their moment; `relay/tools/pilots_for.py Prueba prueba 5 30`
   waits for the group and puts them in). Then with a friend in the game, who needs the same version of the app: v0.1.5 or later (up to v0.1.4
   the app only knows Supabase, and from v0.1.5 only our server: both must have the same). The friend puts it in the
   game's LIVE folder and starts it before the game; the user copies the group's connection with COPY CONNECTION (SETTINGS),
   the friend pastes it with PASTE CONNECTION:
   a. JOIN asks; they accept; both overlays have the line, and GROUPS says "You are 2 of 2".
   b. On foot, `Emote salute` to EVERYBODY: do both do it? How long apart does each one SEE the other (the game's own delay)?
   c. ONE BY ONE at 0.5 s, and a HOLD.
   d. Lights in the ship: BLINK at 0.25 s: does the game take a switch each quarter of a second, or does it say "too soon"
      (RATE_LIMITED, 0.2 s for the same action)? The same on foot with the flashlight.
   e. Alt+Shift+Delete from the game in the middle of a rhythm: does it stop, with the lights on? And again: does it follow?
   f. A passenger or a gunner: what do the lights answer (MAP_INACTIVE?), and does LAST SENT say it?

8. **The map** (2026-12-27, tried only with made-up pilots and with recordings). Without the game, first: create a private
   group with ORDERS on, open the map and, from main's checkout,
   `.venv\Scripts\python.exe tools\realtime_tester.py --pilots 5 --places "<the game's LIVE folder>\atlas\LIVE.json" --group "<name>"`
   (the atlas that the app has made; `src\atlas\LIVE.json` when it runs from the source): four of them are on Nyx I, each with
   a contract, and one calls a meeting every minute (tried so on the real server that day, with an app without its window: the
   marks, the lines, and a meeting of one's own). Inside the game:
   a. Alt+Shift+Page Down: does it open, and does the game do anything with the key?
   b. Hold Alt+Shift over the map: the drag, `−` and `+`, a click on a place, and whether the game lets the wheel through.
   c. On the ground of Nyx I, `/showlocation`: is the arrow where you are, and how far off?
   d. On another planet, `/showlocation` at a small place, click it on the map and `I AM HERE`: from then on, is a second
      reading elsewhere on that planet right? Those figures, with the hour, are what the app needs to bring that planet.
      At a landing zone that the location line names it learns by itself, and then says "near" and "about": how far off is it?
      And a station in orbit: does it stay over the same place of the ground?
   e. A jump to a planet: the strip, and the planet's disc. Get up from the seat and sit down again: does it go on where it was?
   f. With a friend: `MEET HERE`, and where each one sees the other.

9. **The web panel** (2026-12-28), on a phone or a tablet, and on Guty's touch bar in its browser.
   a. RADR and MISL, with 1: does `TARGETED` come when somebody selects you? Is MISL steady while a missile is locking and
      blinking once it is on its way? That is what the panel takes them for, and nobody has seen it yet.
   b. A press of each kind: lights, gear, SCM and NAV, a system held to switch it off, the helmet, a gesture. Does each button
      then say how the thing is?
   c. Two devices at once; the phone asleep for a minute and awake again; the Wi-Fi off and on.
   d. The helmet: on, off to the hand, to the belt, stored, and dropped on the ground: nobody has seen what the log says of that.
   e. Two contracts at once, one shared, one abandoned: do they come and go from Mission?
   f. On a touch screen of the PC (Guty's): touch it while you fly, does the game keep the keyboard and the mouse? Two fingers, a slide
      over Mission, *Lock the mouse out*, and Alt+Shift+B with the game in front.
   g. What gutiforall added with #3, which nobody has seen in the game but for Group with four pilots on foot: squads, joining and
      creating groups from the panel, My panel, the colours of the height near the ground, and the panel opening over a running game.
   h. The pages of a monitor (2026-12-29), in the browser of the second screen. *Group*, with a friend: is each one's line right in
      PVE, PVP and Technical, with their server and their place? A squad's cards; the talk both ways; to meet where one is; and the
      hull at the left, under your name and your server. Is the ship's drawing yours, in an 890 Jump too? *My panel*: do the shields, the lights, the aids and the guns say what the ship does?
   i. *Locate me*, on the map of that page: does the game come to the front, does its chat open with Enter and take
      `/showlocation`, does it close after, and does the mark go to the exact spot? With the chat hidden (F12) too, in a ship and on foot.

10. **The keys of the three windows** (2026-12-29), in the game: Alt+Shift+Page Up opens the window over it, with the keyboard, and
    gives it back; Alt+Shift+Up, the overlay; Alt+Shift+Down, the web panel. Does the game do anything of its own with them?
    And in GROUPS, with a friend in a group of yours: each one to a squad; do they see it?

11. **What the Game.log says, in a capture** (2026-12-30): CAPTURES > Record, take the helmet off and put it on, `/showlocation`,
    Stop recording, and play it. Does the overlay show the helmet off and on when it was, and your mark on the map? And after
    Stop, is it the helmet that you have now?

12. **The way back to a saved spot** (2026-12-30), over a planet: Alt+Shift+End on the ground, fly some 20 km, Alt+Shift+Home and
    follow the arrow. Does it end at the spot, on a planet that turns too (Fuego does not)? And one saved the day before?
    Tried by the user 2026-12-30 (TODO item 40): Pyro IV, the planet that turns too. Left: a reading in Stanton, to know whether it is turned as Pyro is.

13. **The map of the system** (2026-12-30): in space, Alt+Shift+Home: are you where you should be, in Pyro, Nyx and above all Stanton,
    where only Wala has been measured? In a jump, does the mark go along the line? Near a station, the names and the distances?
    Tried by the user 2026-12-30 (TODO item 41). Left: the reading in Stanton, above all (only Wala has been measured).

After it: push main and publish the release (the user's decision of 2026-12-25).

## 14. A saved spot that is shared (2026-12-31)

The table `locations` is on the server since 2026-12-31.

1. With somebody else in your group: save a spot on a planet (Alt+Shift+End), pick it on the map, `SHARE`.
   It has to say "Shared with your group", and they have to see it within two minutes, with your name.
2. They press `GO BACK` and fly to it: the arrow and the distance, and `HERE` where you are standing.
3. Change its name in STATUS, and `UNSHARE`: they see both.
4. In Everyone, share another one: somebody who is in a group has to see it too.

## 15. How a planet is turned (2026-12-31)

Before: the table is made on the server, once (`relay/tools/tables.py calibration key:text! body:text
place:text degrees:number at:number error:number hand:bool build:text`).

1. On a planet or moon that nobody has measured, Bloom for one: land at an outpost and *Locate me*. The map
   has to say "Now it is known, more or less, how Bloom turns", and "near" that outpost.
2. At another outpost of it, again: "Now it is known how Bloom turns", and its name with no "near".
3. Somebody else on Bloom, half an hour later: *Locate me* says where they are the first time.
4. In Stanton, the same. If it says that the map of the system does not fit, the reading of the clipboard
   is what is needed to put it right.
