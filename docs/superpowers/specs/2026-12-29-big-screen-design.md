# The web panel on a big screen

User, 2026-12-29: "tenemos que adaptar un formato para una segunda pantalla grande como la mía; ahora se ve enorme;
podrían meterse muchos más datos y cosas según el tamaño del dispositivo". They went out for an hour and asked to go on
without them, so what follows is built on the branch `big-screen` for them to judge, and is not in main.

## What was wrong

The page has three layouts, for a phone upright, a phone on its side and a touch bar, and each one is enlarged until it fills
the window. A monitor of 1920 x 1080 got the phone's, 2.3 times larger: a label was 43 pixels high, and the page said about
fifteen things.

## Ways of doing it

1. **The same pages with smaller letters.** Little work, and the room that is won stays empty: the pages have no more to say.
2. **A page of its own for monitors, fixed.** All the room is used, and nobody can change it. Two pages to keep.
3. **My panel, with a finer grid and pieces that say more** (chosen). gutiforall's page is already a grid that everyone
   arranges, for each device and each shape of window. A monitor is one more shape, with a full layout to begin with. Whoever
   wants something else changes it with Edit, and the new pieces can go on the other devices too.

## How it is

- **When.** From 1180 x 680 CSS pixels, lying down, and not as long as a touch bar. CSS pixels already allow for the
  screen's density, so they tell a monitor from a phone, which the real ones do not. The page changes by itself.
- **Size.** A stage of 1500 x 844, enlarged between 0.85 and 1.45 times and no more: on a larger monitor there is more room
  and not larger letters. At 1920 x 1080 it is 1.28 times, against 2.27 before.
- **One page.** A grid of 16 x 10. Ship, Actions and Mission are not needed as pages of their own; Group stays, with a whole
  card for each pilot. A clock, for a game in full screen hides that of Windows.
- **New pieces** (`src/web/instruments.js`): shields side by side round the ship, speed, flight, warning lights, systems,
  flight aids, guns, quantum drive, place and law, game and server, body and air, the drawing of the pilot, and all the
  contracts together.
- **Their figures** (`helpers/web/instruments.py`) are in the telemetry that already comes; nothing more is asked of the game.
  Passed through both recorded flights. The game's own figures (frames, ping) are read once a second. Never the balance nor
  the player's name.
- **Warnings** still take the whole window, with the word where the flight was.
- **Nobody in the game:** it says why, in the same place.

## Measured

- The phone's, the tablet's and the touch bar's pages are as they were: 27 pictures before and after, the same but for some
  loose pixels. It found a clash of names that rounded the corners of the large buttons on foot.
- While one flies it takes 3 % of one core, against 1 % of the page that a monitor had before.

## Left out, to be thought about

- **The map** of the planet with the group on it, which the overlay has. It would go well where the group is when one plays
  alone, and it is a piece of work of its own.
- A large tablet held upright still has the phone's page.
