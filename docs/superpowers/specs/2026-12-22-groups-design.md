# Groups — design

Date: 2026-12-22. Size: a project. Third of the pieces the user ordered on
2026-12-22: (1+2) hidden start and paste connection (done), **(3) groups**,
(4) group chat on the overlay, then plan 5 (ACTIONS). Mockup of the chosen
layout: `assets/2026-12-22-groups/groups-where.html` (option B).

## Intent

The user, 2026-12-22: "hay que montar poder tener varios grupos y poder
cambiar entre grupos, los grupos se crean manualmente a voluntad"; "los
grupos los crea libremente cualquier usuario con acceso y los hace públicos
o privados (con password); cualquiera se puede unir a un grupo privado (si
tiene la contraseña) o público"; "cualquiera puede crear un grupo, público o
privado, y todo el mundo ve todos los canales". Today every participant sits
in one realtime channel; players want to split into their own crews, some of
them closed with a password, and move between them freely.

## Goals

1. **Anyone with the project's key creates a group at will:** a name,
   public or private; a private one gets a password. The creator enters it at
   once.
2. **Everyone sees every group:** one list with each group's name, PUBLIC or
   PRIVATE, and how many pilots are in it.
3. **Joining:** a public group with one click; a private one with its
   password, checked by the server. Without the password nobody can hear or
   see a private group's pilots.
4. **One group at a time; switching is free.** The overlay and STATUS ›
   GROUP show the pilots of the group you are in, as today.
5. **A group lives while somebody is in it** (user: "un grupo vacío se borra
   de inmediato, el creador entra por defecto en el grupo y si es el único y
   se sale, a cagarla"). The last one out deletes it at once; an app that
   crashed or lost the network counts as out after about 30 s without a sign
   of life (my call: there is no other way to notice a dead app).
6. **The creator can delete the group** even with pilots in it (the user
   chose "creator + expiry"); those pilots go back to the default group (my
   call).
7. **The default group never goes away** (my call): it is today's channel,
   the shared `realtime.channel` from `public.config`, listed first and
   marked DEFAULT. Nobody loses the group they have today, and v0.1.3 apps,
   which know nothing of groups, keep meeting everyone who stays there.
8. **The app comes back to its last group** at start when that group still
   exists (it keeps a private group's password locally to re-enter); else to
   the default group (my call).
9. **A GROUPS tab** in the window (user chose option B of the mockup), between
   STATUS and SETTINGS:
   - YOUR GROUP: its name, PUBLIC or PRIVATE, pilots, LEAVE (back to the
     default group; not shown in the default group), DELETE when you created
     it;
   - ALL GROUPS: every other group with JOIN, and a password field beside a
     private one;
   - NEW GROUP: name, PUBLIC / PRIVATE, password (private only), CREATE.
   STATUS › GROUP's title names the group you are in.

## Non-goals

- The chat (piece 4) and any overlay change; the overlay already shows your
  group's pilots.
- Kicking a pilot, changing a password, renaming a group, owners other than
  the creator.
- Being in several groups at once.
- Hiding private groups from the list (everyone sees all, user's words).
- A group switcher in the tray menu.
- Logins or accounts of any kind: the two Discord lines stay the only setup.

## Anti-goals

- A private group's channel that can be found or computed without its
  password.
- Passwords stored in plain text on the server.
- A window that freezes while the server answers: every network call runs
  off the wx main thread.
- Two groups with the same name (compared trimmed, any case).
- A key, a password or an owner token in a log line or an error text.

## Constraints

- App users stay the anonymous `anon` role of the publishable key; clients
  still cannot read or write any table directly. Everything goes through
  server functions that `anon` may execute (SECURITY DEFINER, empty
  `search_path`), applied as a new migration by `tools/supabase_setup.py`.
- pgcrypto (already in Supabase's `extensions` schema) for password hashes
  and the private channel's derivation.
- Supabase Realtime presence is invisible to Postgres, so "who is in a group"
  is a members table the apps keep alive with a heartbeat.
- The existing realtime bridge (`helpers/realtime/bridge.py`), its payload,
  its hardening (bounded texts, clamped numbers, dropped malformed messages)
  and the shared settings layer stay as they are; only the channel it joins
  changes. `gui --realtime-channel` (tools/realtime_tester.py) still beats
  everything for a test run.
- UI text in English; tests headless (no window, no real clipboard, no
  network): the server functions are reached through a seam tests replace.
- SDK terms §5: the user kept the group feature as it is (2026-12-19); groups
  send nothing more than today's payload.

## Approaches

The user handed me the how ("no entiendo las opciones"); these were weighed:

- **A. The server keeps the groups (chosen).** A groups table and a members
  table behind server functions: create, list, join, heartbeat, leave,
  delete. The server checks passwords against salted hashes, keeps names
  unique, deletes groups for real, and hands a private group's channel only
  to whoever gave the right password. Costs a migration and a heartbeat.
- **B. Everything in the apps.** Groups announced in a shared "lobby"
  presence, no server change. Groups would vanish exactly when empty, but a
  private group's password check would have to be shipped to every app (a
  hash anyone with the key could attack offline), two groups could take the
  same name in a race, and deleting a group would depend on every app
  obeying. Ruled out by the anti-goals.
- **C. Real logins** (Supabase anonymous sign-in, private Realtime channels
  with row-level security). The strongest closure, but a login and a session
  to keep per app, and the owner must switch anonymous sign-ins on; the user
  wanted none of that complexity.

## Decided parts of the how

- **Server.** `public.groups` (id, name, name key unique on the trimmed
  lower-case name, private, password hash, owner-token hash, permanent flag,
  created) and `public.group_members` (group, member id, handle, last seen).
  Row-level security on, no grant to `anon` on either table. Server
  functions, all granted to `anon`:
  - list: prunes members silent for 30 s and non-permanent groups left
    empty, then returns every group (id, name, private, permanent, pilots);
  - create: name 1-32 characters after trimming, unique; a private group's
    password at least 6 characters; makes the group and puts the creator in
    it; returns the group, its channel and an owner token;
  - join: first drops the members silent for 30 s and the groups left
    empty, as the list does, so a member coming back after a crash cannot
    revive a dead group; checks a private group's password; puts the member
    in it and takes the member out of any other group (one group at a time);
    returns the channel;
  - heartbeat: renews a member already in the group (true), says false when
    the group is gone and nothing when the member is no longer in it (pruned
    or moved), and the app then joins again; it never adds a member, so a
    late heartbeat cannot pull a pilot back into a group they left;
  - leave: takes the member out (no group: Everyone); deletes the group if
    it is now empty and not permanent;
  - delete: with the owner token, deletes a non-permanent group and its
    members.
- **Channels.** A public group's channel comes from its id; a private
  group's is derived by the server from its id and its password (a digest),
  so only a correct join reveals it. The default group's channel is the
  shared `realtime.channel`. The default group is one permanent public row,
  created by the migration.
- **Member id.** A random id per app install, kept in config.json (hidden
  key), never shown; with the handle it is how the server counts pilots.
- **Locally kept** (hidden config keys, never shown in SETTINGS): the
  current group (id, name, private, channel), a private group's password to
  re-enter at start, and apart from it the owner tokens of the groups you
  created (`realtime.owned`, by group id), so switching group keeps DELETE
  on a group you made; a token goes when its group is no longer listed.
- **The bridge** joins the current group's channel instead of the shared
  one. The membership (the join, then a heartbeat every 10 s) runs on its own
  thread, apart from the realtime connection, so a dropped connection does
  not take you out of the group; the bridge waits for the membership to join
  and uses its channel. When the group is gone (deleted by its creator or
  expired) the membership goes back to the default group and says so in the
  status. Switching group restarts the realtime part with the new channel,
  as a settings change does today. A private group's channel never reaches
  the log: the logging filter masks it as `grp-<private>`.
- **The group switch** (`realtime.enabled`, my calls): being in a group means
  the switch is on and the bridge runs, since the heartbeat lives in the
  bridge. CREATE and JOIN switch the group on, like PASTE CONNECTION: they
  are deliberate player actions and the switch shows it. Switching the group
  off (POWER, SETTINGS, the tray) stops the heartbeat, so after about 30 s
  you are out and, if you were the last, the group goes; a quick off and on
  keeps you in. Quitting leaves the group at once (user decision,
  2026-12-22): the last one to quit deletes it. The LEAVE waits at most 2 s;
  when it cannot reach the server the 30 s rule applies, and the JOIN's
  pruning keeps the dead group from coming back. Reading the list sends nothing of yours, so the
  GROUPS tab lists the groups whenever a connection is configured, switch on
  or off; without a URL and key it says to use PASTE CONNECTION first.
- **The GROUPS page** reads the list when shown and every 5 s while shown on
  screen (not while the window waits in the tray or is minimised),
  and after each action; every call runs off the wx thread and lands back
  with `wx.CallAfter`; a refused action (wrong password, taken name, short
  password, no connection configured, the server unreachable) says why
  under the row, in the page's usual `Not …: reason` form.

## Testing and rollout

The user, 2026-12-22: test the server functions against the real project.
- Headless tests cover the Python side through a fake of the server calls.
- When the code is ready, the user runs `tools/supabase_setup.py`, which
  applies the new migration (the CLI shows its plan and asks to confirm).
  The migration only adds tables and functions: v0.1.x apps do not notice.
- Then the builder checks every function for real as `anon`, with the
  publishable key from config.json, on test groups it deletes afterwards:
  create, list, join with a right and a wrong password, a taken name, a
  short password, heartbeat, the last one out deleting the group, the
  creator's delete, a member silent for 30 s pruned, and that `anon` can
  neither read nor write either table directly.
- The migration is live before any release that uses it.

## Left to the builder

The SQL itself and the functions' names; the exact error texts; the GROUPS
page's widgets within the approved mockup; how the page and the bridge share
the groups client; the test seams for the server calls.
