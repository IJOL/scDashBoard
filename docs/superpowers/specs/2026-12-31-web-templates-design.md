# The web panel with templates, and nothing written twice: design

Date: 2026-12-31. Size: a project, in `src/web` and its checks. The server and the app do not change.

**Why:** the user wants the code of the web panel gone through and put in order, "using some scheme of templates
and render, of course without changing anything graphically, for we love it", and above all "that there is no
duplication, or that what there is is more than justified".

## Where we are

Some 2,150 lines of JavaScript in seven files, 970 of styles and 80 of HTML. It works. But the screen is made by
hand, element by element (368 calls to `make`), the files reach one another through `window`, so their order
matters, and each page was written on its own:

| The same thing | Times | Where |
| --- | --- | --- |
| Sending something to the PC, with its errors | 10 | every page |
| Whether a figure is low or critical | 4 | panel, own, board, instruments |
| The altitude, a jump's arrival, and their colour | 3 | panel, own, board |
| Fuel, decoys, food, heart..., with their limits | 3 or 4 | the same |
| The contract with its objectives | 2 | panel, instruments |
| The body full up to its health | 2 | instruments, board |
| The four sides of a shield | 3 | group, board, instruments |
| That nobody is in the game, and why | 3 | panel, instruments, board |
| Remembering something in the browser | 7 | most |

In the styles amber is written 27 times and red 21, and 67 selectors are in more than one block.

## Goals

- **Not a pixel changes**, on a phone, lying down, on a touch bar and on a monitor, in English and in Spanish.
- Each fact is worked out in one place: what a figure says, its unit, its limits and its colour.
- What is on the screen is written as templates, and only what changes is touched. What is under a finger stays the
  same element.
- One can find each page in a file of its own, and a file says what it needs from the others.

**Not in this piece:** changes of look or of words, new pages, the Python side, the page where the code is entered.

**It would be a failure if** something looked or answered otherwise, if the page became slower on an old tablet, or
if it needed a build step or the internet.

## Approaches

- **A. lit-html inside the project (the user's choice).** Small (some 12 KB with what is needed), BSD, and tried by
  many. It is copied as it is, version 3.3.3, with its licence. One writes HTML in a template and it changes only
  what is not as before.
- B. An engine of our own of some hundred lines. No dependency, and its mistakes would be ours.
- C. No templates, only gathering what is repeated. The shortest, and the screen would go on being made by hand.

Tried on 2026-12-31 with our Spanish: it translates what lit-html writes, leaves the names of players alone, and in a list
that changes its order the elements are the same ones.

## How it is divided

    src/web/
      panel.html        the page's frame, and one script
      main.js           starts it, and gives each state to the page that is open
      vendor/lit/       lit-html, untouched, with its licence
      lib/              what has no screen: talking to the PC, the stream, what the browser remembers,
                        the touches that come from the app
      facts/            what is said of a ship, a pilot, somebody of the group and a contract: words, unit, limits, colour
      parts/            what several pages have: ring of shields, body, dials, contract, map, keyboard, game button
      pages/            one for each: first, actions, mission, group, board, locations, own
      es.js             the Spanish, as it is
      panel.css         as it is, with each colour named once

They are the browser's own modules: a file imports what it uses, nothing goes through `window`, and there is nothing to
build.

**A fact** is one function that says it all, and the pages choose what to show of it. For instance
`altitude(ship)` gives its title, its figure, its unit and its colour, for a jump and over the sea too.

## Rules

- **A phrase goes whole in a template,** never cut by a value: the Spanish is put over what is written, and a phrase in
  pieces stays in English. A check looks for it.
- **What comes from the game or from others is only ever text.** Only our own icons are HTML.
- **What the page already does so as not to be slow stays:** a page that is not open is not drawn.

## What stays twice, and why

- The card of a pilot on a phone and the one on a monitor: they are two designs. They share the facts.
- The page of the code: it comes before one is let in, and can load nothing else.

## What was not alike, and what is said now

They were copies that had drifted apart. In the refactor they stayed as they were, so that nothing changed; on the same day the
user asked for one rule for all of them. Where the overlay has a rule, it is that one.

| What | Before | Now, on every page |
| --- | --- | --- |
| Hydrogen and quantum fuel | under 5 %, amber on the first page and red on the others | amber under 20 %, red under 5 % |
| Decoys | amber under 6 for oneself and under 9 for the others; with none left, amber on a phone and red on a monitor | amber under 9, red with none left |
| The health of another pilot | under 25 %, amber on a phone and red on a monitor | amber under 50 %, red under 25 % |
| The noises of another pilot | no colour on a phone | amber with one or none |
| Being hurt | "Max 88 %" or "Max health 88 %" | "Max health 88 %" |
| Nobody in the game | two phrases | "Nobody in the game. A menu, or it is loading" |
| Crimes | amber on a phone, red on a monitor | amber, and red from three. With none, "None" under a title and "No crimes" where there is no title |
| A gear of which nothing is known | a dash, or "Moving" | a dash |
| No air to breathe | "No helmet" was only on the first page | "No air" in amber, and "No helmet" in red with it off |
| How bright a side of a shield is | two ways | one |
| The page that is open when one comes back | LOCATIONS was forgotten | all are remembered |
| A tablet lying down | the page of a monitor from 1180 wide, and on a smaller one that of a phone, enlarged | the page of a monitor, from 1024 x 640 |

On a tablet, Flight, Quantum drive and Body and air left some of their figures out of sight, for lack of a few pixels. All of
them are seen now, and where the window is smaller, so are the letters.

## What did change, for it was a fault

- On a phone, on foot, two thirds of the HELMET button did not answer.
- MY PANEL asked the PC for its layout without rest when the PC refused it.
- The clock of the contract on MY PANEL stood still until something else changed, and the pilot's drawing there was one state behind.
- On a phone, the row of squads jumped back when one of them was touched.
- On a monitor, oneself and what is said stood still while one organized the squads or looked at the groups; and the names in what is
  said kept the colour of the squad where each one had been.
- What LOCATIONS says took a state to show, and "Max 62 %" could stay in English after a jump.
- When the PC was lost while a button was held to switch something off, letting go of it could switch it on.
- The button that lets the mouse in says so when the PC does not take it. It said nothing.

## How it is known that nothing changes

**First of all, and before touching anything,** a tool that takes the pictures of today: every page, in the four shapes, in
each state of the game that `tools/dev/web_panel.py` has, with a group that fights and with none, in English and in
Spanish. It uses the Edge that Windows has, with no window, and nothing is installed. The clock and what moves are stopped.

After each step it takes them again and compares: **not one pixel may differ.** And two more things that a picture does not
show: the texts in their order, and what is sent to the PC when each button is pressed.

The pictures are not kept in git: they are made from the commit before, on each PC.

The checks of today that look for words in the source (`tests/test_web_page.py`) go to looking at what the page does,
or stay where the source is what matters.

## In what order

1. The tool of the pictures, on the code of today.
2. What has no screen, and the facts, used by the pages as they are.
3. The parts, and then a page each time: actions, mission, first, locations, group, own, board.
4. The styles: each colour with its name, and what is written twice.
5. The list of what is not alike, for the user.

Each step is a commit that works and passes. It is published at the end, all at once.

gutiforall is told, for what they write meanwhile in `src/web` would clash with it.

## Done when

- The pictures, the texts and the presses are the same as before the first step, in the four shapes and both languages.
- No `window.` is used to share anything among our files, and no element is made by hand but where a template cannot.
- Each row of the table above is in one place.
- A state takes no longer to draw than today, measured with sixteen pilots on the monitor.
- It works in the packaged exe, on the touch screen window too, and with the internet cut.
- With the user: a look at it on the phone and on the monitor.
