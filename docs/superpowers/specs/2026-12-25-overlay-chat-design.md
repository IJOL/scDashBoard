# Group chat on the overlay — short design

**Why:** the user's queue of 2026-12-22: "group chat reachable from the overlay". The
group sees each other's ships but cannot say a word without leaving the game.

**Approved by the user on 2026-12-25** with the four choices below as proposed. The key
is tried with them, with the game open, before the box is built.

## What it looks like

Drawn with the overlay's own code; every pilot and message is invented. Under the
pilots, while there is something new, the last three messages; the oldest is already
going out:

![The last three messages under the pilots](assets/2026-12-25-overlay-chat/chat-reading.png)

The box is there only while you type:

![Writing a message](assets/2026-12-25-overlay-chat/chat-writing.png)

The compact layout does the same with half the width, so a long message is cut
sooner:

![Writing in the compact layout](assets/2026-12-25-overlay-chat/chat-compact.png)

The whole conversation of the session is in the window's GROUPS tab, with a line to
write from there too; a message that never left says so (this drawing is newer than
the approval):

![The conversation in the GROUPS tab](assets/2026-12-25-overlay-chat/chat-groups.png)

With messages the overlay grows 23 px for the first and 19 for
each other; with the box, 30 more.

## The user's four decisions, all as proposed

1. **How it opens.** The overlay never takes the keyboard from the game, so writing
   needs a moment in which it does: a key opens the box, Enter sends and gives the
   keyboard back to the game, Esc closes it. **While it is open the game does not
   get your keys**; your ship goes on as it was.
   *My choice:* a combination of Ctrl+Alt, as the rest of the overlay's gestures,
   set in SETTINGS. I first said Ctrl+Alt+Enter: better not, because Alt+Enter is what
   many games use to leave full screen, and this one may see the keys all the same.
   `Ctrl+Alt+Home` is my candidate, to be tried with the game open before it is fixed.
   With the mouse free, a CHAT button beside ½ / 1× opens it as well.
2. **Where messages show.** *My choice:* the last three, 15 s each, under the pilots;
   one line each, cut with an ellipsis, whole in GROUPS.
   Others: a fixed block (always there, always taking room), or only in the window.
3. **Whether they are kept.** *My choice:* no. They go straight from one app to the
   others; who joins later does not see what was said before, and nothing stays on the
   server. Keeping them needs a new table, a time limit, and somebody to answer for it.
4. **Whether Everyone has a chat.** *My choice:* yes. Everybody starts there, and only
   who has the group's key can write.

## How it works

- A message is one more kind of what the group's channel already carries, beside
  `ping` and `player_state`; older versions ignore a kind they do not know. A private
  group's messages go on its private channel, as the rest.
- Yours shows at once in your overlay. With the group switched off or not connected
  the box says so and keeps what you wrote.
- The library that sends does not tell when a message is lost, but the server returns
  each app its own messages: one that has not come back in six seconds shows again, in
  red, as `not sent`.
- The overlay stays where it was put. If the messages do not fit under it on the
  screen, it goes up while they show and comes back.
- 200 characters at most, one line. What comes from others is cleaned as their other
  texts are: one line, no control characters, never a link to click. More than one
  message a second from the same pilot is dropped.
- The app never presses a key in the game: it takes the keyboard for its own box and
  gives it back to the window that had it.
- No sound, no translation, no mute in this first version: whoever bothers a group is
  left out by changing group.

## Tried with the game open, on 2026-12-25

- The game does nothing with Ctrl+Alt and Home, End, Insert, Page Up or Page Down. The user
  chose Ctrl+Alt+Home.
- It lets no other program's hotkey through, so the overlay looks at the key itself, as it
  does with Ctrl+Alt.
- Windows does not give the keyboard to a program that is not in front, unless it joins for an
  instant the input of the window that is. That way the line has it in 0.15 s, and with Enter
  the game has it back in as long: the user went on walking without a click.
- The box is only useful where the overlay is: in borderless or windowed mode.

## Approaches considered

- **The box in the overlay (proposed)**, or **writing only from the window**: nothing to
  steal and nothing to try, but you have to leave the game, which is what the user
  wanted to avoid. Or **the game's own chat**: the app can neither read it nor write in it
  (the API has nothing for it, and typing for the player is not allowed).

## Changed while building

Seen in the final review:

- **What you are writing is for one group**, the one that the field names (`Write to Everyone`).
  A private group may be deleted, or expire, while you write, and the app goes to Everyone by
  itself: the words show as `not sent` and leave the field, so that the next Enter does not
  say them to other people.
- **A message shown as `not sent` may have left after all**, when the network only stopped for
  more than six seconds: when it comes back it shows again, as said.
- **The name.** An app that starts before the game joined as `Unknown` a minute later, and kept
  that name for as long as it ran. It joins at once, and again when the game says who plays.
  Two pilots with the same name read each other.
- **Eight pilots have a row.** With more, the rows pushed the messages off the overlay.
- **Two accents at most on a letter**, in the messages and in all that comes from others: a pile
  of them was drawn over the whole overlay.

Seen in the final review of the line to write from the game:

- **It says for whom it is.** A private group may be deleted while you fly, and nothing on the
  overlay said that you were in Everyone.
- **The game going quiet does not close it.** The keyboard went back to the game in the middle of
  a sentence, and its other letters were keys there. It closes with Enter, Esc, or when something
  else takes the keyboard; the telemetry's state shows then.
- **The game never sees the key that closes it**, held for as long as three seconds: not even
  Alt+F4, which would close the game.
- **€ can be written**, here and in every field of the app: AltGr made it look like a shortcut.

## Done when

Tests cover what is sent, what is accepted, how long it shows, and that the keyboard
goes back to where it was. Then the user writes from the game to a second copy of the
app.
