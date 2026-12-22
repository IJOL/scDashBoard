# Hidden Start and Paste Connection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The app starts with only the overlay on screen, and a participant joins the group by copying the two lines posted on Discord and pressing PASTE CONNECTION.

**Architecture:** A pure parser (`helpers/realtime/connection.py`) turns clipboard text into a (URL, key) pair or a reason. The SETTINGS page gets a PASTE CONNECTION row at the top of GROUP (REALTIME) that reads wxhud's clipboard seam, saves both values, then switches the group on (restarting it if it ran). `gui.py` stops showing the window at start. `tools/supabase_setup.py` prints the two lines for Discord.

**Tech Stack:** Python 3.12, wxPython 4.4, wxhud (`packages/wxhud`), the repo's dependency-free test scripts.

**Spec:** `docs/superpowers/specs/2026-12-22-hidden-start-and-paste-connection-design.md`

## Global Constraints

- Work only in the worktree `C:\Users\nacho\git\scDashBoard-worktrees\hidden-start-paste` (branch `hidden-start-paste`), through absolute paths; `git -C <worktree>`.
- Run every test from the worktree with `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py`; a file passes when its last line is `FAILURES: none`.
- Tests never show a window: build pages on a headless `Surface`, call `wx.Log.SetActiveTarget(wx.LogStderr())` right after `wx.App(False)`, never touch the real clipboard (a fake with `get_text()`).
- UI text, comments and commit messages in English; commit messages carry no task or review-item numbers; end each with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- After every commit: `git -C <worktree> rebase main`.
- The Supabase key never appears in a log line, an error text or an unmasked field.
- Both or nothing: a refused paste saves nothing and calls no service.
- The README must keep the words STATUS, SETTINGS, CAPTURES, "tray" and "never edited by hand" (`tests/test_main_window.py` greps them).

## Review Focus

1. A clipboard copied from Discord with `\r\n` line ends, a greeting line above and the two lines in a code block (```` ``` ```` fences, or each line in single backticks): still parsed. → Task 1 test `discord shapes`.
2. A clipboard that cannot be read or holds an image: `SystemClipboard.get_text()` gives `""`; the page says the clipboard is empty and saves nothing. → Task 1 test `empty clipboard`.
3. Only one of the two lines copied: nothing saved, both fields unchanged, the group untouched. → Task 1 tests `url only` / `key only`.
4. Two key lines (the user pasted two groups' messages): refused, and the error text holds neither key. → Task 1 test `two keys, no key echoed`.
5. The group switch is on but the part failed to start (enabled, not running): the paste starts it, with no stop first. → Task 1 test `enabled but not running`.

---

### Task 1: PASTE CONNECTION

**Files:**
- Create: `src/helpers/realtime/connection.py`
- Modify: `src/helpers/ui/settings_page.py` (constructor, `__init__` GROUP block, new `_paste_row` and `_paste_connection`)
- Modify: `README.md` (Getting started, step 4), `docs/GUIDE.md` (the paragraph "The realtime layer is off by default…")
- Test: `tests/test_connection_text.py` (new), `tests/test_settings_page.py` (new section `paste`)

**Interfaces:**
- Produces: `class ConnectionTextError(ValueError)`; `parse_connection(text: str) -> tuple[str, str]` returning `(url, key)` or raising `ConnectionTextError(message)`. Module constants, exact copy:
  - `EMPTY = "the clipboard is empty"`
  - `NO_URL = "the clipboard has no Supabase URL (a line starting with https://)"`
  - `NO_KEY = "the clipboard has no Supabase key (a line starting with sb_publishable_)"`
  - `TWO_URLS = "the clipboard has more than one https:// line"`
  - `TWO_KEYS = "the clipboard has more than one key line"`
- Produces: `SettingsPage(config, services, version, choose_folder=None, template=None, clipboard=None)`; `clipboard` is any object with `get_text() -> str`, default `wxhud.clipboard.SystemClipboard()`. Attributes `paste_button: wxhud.Button`, `paste_error: wxhud.Label`, `paste_note: wxhud.Note`. Copy: button `"PASTE CONNECTION"` (kind `"primary"`), help line `PASTE_HELP = "Copy the two lines the group posts (URL, then key) and press PASTE CONNECTION."`.

Parsing rules (`parse_connection`): split on any line end; each line is stripped of whitespace and backticks (`` ` ``) on both ends; empty lines are dropped. A URL line starts with `https://` (any case) and is saved with trailing `/` removed. A key line starts with `sb_publishable_`, or is a legacy anon JWT (starts with `eyJ` and holds exactly two dots). Every other line is ignored. Check order: no lines → `EMPTY`; more than one URL line → `TWO_URLS`; more than one key line → `TWO_KEYS`; no URL line → `NO_URL`; no key line → `NO_KEY`.

`_paste_connection()` on success, in this order: `config.set("realtime.supabase_url", url)`; `config.set("realtime.supabase_key", key)`; both rows show the new values (setting value, the field's `saved` and text; the key field stays masked) and lose any error; if `services.running("realtime")`, `services.stop("realtime")`; then `services.set_enabled("realtime", True)`; the `realtime.enabled` toggle shows on; `paste_error` hidden; `paste_note` shows `SAVED` (and the previously shown note hides, as `_show_saved` does). On `ConnectionTextError`: `paste_error` shows `f"Not saved: {exc}"`, nothing else happens. One log line on success, `log.info("realtime: group connection pasted")`, with no value in it.

- [ ] **Step 1: Write the failing parser tests** in `tests/test_connection_text.py` (the repo's `check()`/`finish()` script style), with `U = "https://abcd.supabase.co"`, `K = "sb_publishable_0123456789abcdef"`, `J = "eyJhbGciOiJIUzI1NiJ9.eyJyZWYiOiJhYmNkIn0.c2ln"`:
  - `plain`: `parse_connection(f"{U}\n{K}") == (U, K)`
  - `reversed`: `parse_connection(f"{K}\n{U}") == (U, K)`
  - `discord shapes`: `parse_connection(f"Hola grupo!\r\n```\r\n{U}/\r\n{K}\r\n```\r\n") == (U, K)` and `parse_connection(f"`{U}`\n`{K}`") == (U, K)`
  - `legacy JWT`: `parse_connection(f"{U}\n{J}") == (U, J)`
  - `upper-case scheme`: `parse_connection(f"HTTPS://abcd.supabase.co\n{K}")[0] == "HTTPS://abcd.supabase.co"`
  - `empty clipboard`: `""` and `"  \n\n"` raise with message `EMPTY`
  - `url only` → `NO_KEY`; `key only` → `NO_URL`; `http:// is not a URL` (`f"http://abcd.supabase.co\n{K}"`) → `NO_URL`
  - `two urls` → `TWO_URLS`; `two keys, no key echoed`: `f"{U}\n{K}\nsb_publishable_other"` raises `TWO_KEYS` and `K not in str(exc)` and `"sb_publishable_other" not in str(exc)`

- [ ] **Step 2: Run it to verify it fails**

Run: `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\test_connection_text.py`
Expected: FAIL (the module does not import).

- [ ] **Step 3: Implement `parse_connection` and `ConnectionTextError` in `src/helpers/realtime/connection.py`** with the rules and constants above.

- [ ] **Step 4: Run it to verify it passes** (same command; `FAILURES: none`).

- [ ] **Step 5: Write the failing page tests** as a new `paste_checks` section in `tests/test_settings_page.py`. Add `class FakeClipboard` (holds `text`, `get_text()` returns it, counts reads) and an `Env(..., clipboard_text="")` parameter passed as `clipboard=FakeClipboard(...)`. Clicks go through `click(env.surface, *centre(env.page.paste_button))`. Checks:
  - `the GROUP section starts with PASTE CONNECTION`: the first plain child of `env.page.sections["GROUP (REALTIME)"]` contains `env.page.paste_button`, whose `text == "PASTE CONNECTION"`; `PASTE_HELP` is among its texts.
  - `a paste saves both, then switches the group on` (group stopped): clipboard `f"{U}\n{K}"`; after the click `env.config.sets == [("realtime.supabase_url", U), ("realtime.supabase_key", K), ("realtime.enabled", True)]`, `env.services.calls == [("set_enabled", "realtime", True)]`, the URL field's text is `U`, the key field's text is `K` and it is `masked`, the `realtime.enabled` toggle's value is `True`, `env.page.paste_note` shows `"\u2713 saved"`, `paste_error` hidden.
  - `a running group restarts once`: `Env(running=("telemetry", "overlay", "realtime"))`; calls `== [("stop", "realtime"), ("set_enabled", "realtime", True)]`.
  - `enabled but not running`: config's `realtime.enabled` is `True`, `running` without `"realtime"`; calls `== [("set_enabled", "realtime", True)]`.
  - `url only`: clipboard `U`; `env.config.sets == []`, `env.services.calls == []`, both fields keep their old text, `paste_error` visible with text `"Not saved: " + NO_KEY`.
  - `empty clipboard`: clipboard `""`; error `"Not saved: " + EMPTY`, nothing saved.
  - `a good paste after a refused one hides the error`.
  - `the key never reaches the log`: wrap the paste in a `logging` handler on the root logger that records messages; `K` appears in none of them.

- [ ] **Step 6: Run it to verify it fails**

Run: `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\test_settings_page.py`
Expected: the new `paste` checks FAIL (no `paste_button`); the old ones still OK.

- [ ] **Step 7: Implement the row and `_paste_connection()` in `src/helpers/ui/settings_page.py`** as specified above. The row is built like the setting rows: `Column(Row(paste_button, paste_note, gap=10, align="center"), Label(PASTE_HELP, color=T.dim, size=T.size_small), paste_error, gap=2)`, put first in the GROUP section's plain rows (`settings_schema.GROUP`).

- [ ] **Step 8: Run both test files** (`FAILURES: none` in each), then every other file in `tests\` and `packages\wxhud\tests\` that imports `settings_page` (`test_main_window.py`, `test_settings_page.py`).

- [ ] **Step 9: Update the docs.** README step 4 becomes: copy the two lines your group's owner posts on Discord (URL, then key) and press **PASTE CONNECTION** in *SETTINGS › GROUP (REALTIME)*: it saves both and switches the group on; no account, no login. In `docs/GUIDE.md`, the paragraph that starts "The realtime layer is off by default" says the same and keeps that the two fields can still be typed by hand.

- [ ] **Step 10: Commit and rebase**

```bash
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste add src/helpers/realtime/connection.py src/helpers/ui/settings_page.py tests/test_connection_text.py tests/test_settings_page.py README.md docs/GUIDE.md
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste commit -m "Paste the group's connection from the clipboard in one click"
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste rebase main
```

### Task 2: The window starts hidden

**Files:**
- Modify: `src/gui.py` (`main()`: drop `window.Show()`; the comment above `start_updater` says the window starts in the tray)
- Modify: `README.md` (Getting started, step 3), `docs/GUIDE.md` (the paragraph "✕ hides the window to the tray…")
- Test: `tests/test_main_window.py` (`app_checks`)

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces: nothing new; the tray's "Show window" and its left click keep showing the window (already tested).

- [ ] **Step 1: Write the failing check** in `app_checks()`, next to the other `gui.py` text checks, on `body = gui[gui.find("def main("):]`: `check("gui.py never shows the window at start: only the overlay", "window.Show()" not in body, ...)`.

- [ ] **Step 2: Run it to verify it fails**

Run: `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\test_main_window.py`
Expected: that one check FAILs.

- [ ] **Step 3: Remove `window.Show()` from `main()` in `src/gui.py`.** The updater's dialog is a parentless `wx.MessageBox`, so it shows with the window hidden; nothing else changes.

- [ ] **Step 4: Run it to verify it passes** (`FAILURES: none`).

- [ ] **Step 5: Update the docs.** README step 3: only the overlay shows; the window lives in the tray (click the icon to open it; Windows may keep a new icon behind the ^ arrow until you pin it); ✕ sends it back. `docs/GUIDE.md`: the window starts hidden in the tray at every start.

- [ ] **Step 6: Commit and rebase**

```bash
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste add src/gui.py tests/test_main_window.py README.md docs/GUIDE.md
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste commit -m "Start with only the overlay: the window waits in the tray"
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste rebase main
```

### Task 3: supabase_setup prints the two lines for Discord

**Files:**
- Modify: `tools/supabase_setup.py` (the end of `main()`, after the advisors)
- Modify: `docs/GUIDE.md` (section "Group settings (Supabase)": the script ends with the two lines to post on Discord)
- Test: `tests/test_supabase_setup.py` (the full-run checks)

**Interfaces:**
- Consumes: Task 1's parser rules (the two lines must parse with `parse_connection`).
- Produces: the script's last lines, exact copy:
  - `Post these two lines in the group's Discord, as they are (no account, no login):`
  - `https://<ref>.supabase.co`
  - the publishable key alone on its line; without one, instead: `Then add the publishable key on the next line: copy it from the dashboard, Project Settings > API Keys (sb_publishable_...).`

- [ ] **Step 1: Write the failing check**, replacing "the end prints the URL and the publishable key": in the full run's `output.splitlines()`, the line `"https://abcdefghijklmnopqrst.supabase.co"` exists, the line after it is exactly `"sb_publishable_abc"`, the line before it starts with `"Post these two lines in the group's Discord"`; and `parse_connection` (from `helpers.realtime.connection`, `src` on `sys.path`) over those two lines gives `("https://abcdefghijklmnopqrst.supabase.co", "sb_publishable_abc")`.

- [ ] **Step 2: Run it to verify it fails**

Run: `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\test_supabase_setup.py`
Expected: the new check FAILs (today's lines carry labels).

- [ ] **Step 3: Change the end of `main()` in `tools/supabase_setup.py`** to print the copy above with `say()`.

- [ ] **Step 4: Run it to verify it passes** (`FAILURES: none`), and the "no secret key ever printed" check stays OK.

- [ ] **Step 5: Update `docs/GUIDE.md`**, then commit and rebase

```bash
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste add tools/supabase_setup.py tests/test_supabase_setup.py docs/GUIDE.md
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste commit -m "End supabase_setup with the two lines to post on Discord"
git -C C:/Users/nacho/git/scDashBoard-worktrees/hidden-start-paste rebase main
```

### Finish

- [ ] Run every file in `tests\` and `packages\wxhud\tests\` from the worktree; each ends `FAILURES: none`.
- [ ] A fresh reviewer reads the branch against the spec, this plan and the Review Focus; one fix pass.
- [ ] `git rebase main`, then from the main checkout `git merge --ff-only hidden-start-paste`, `git worktree remove`, `git branch -d`. No push and no release without the user's word.
