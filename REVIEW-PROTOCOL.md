# External review protocol

How code written by the coding agent gets reviewed by a second, independent agent, and how findings travel between them. This is the protocol in use since 2026-12-18.

## Roles

| Role | Who | Can do |
|---|---|---|
| **Coding agent** | The harness writing the code: deepseek-harness, on trial since the HANDOVER.md commit (5379a60). Before that, OpenCode with the local model qwen4-35b-a3b. | Everything the project rules allow: worktrees, commits, merges. |
| **Reviewer** | A Claude Code session on the same machine | Reads only. Writes a single file, `review-inbox.md`. |
| **User** | The project owner | Passes messages between the agents, decides priorities and settles disagreements. |

The two agents cannot talk to each other directly: there is no channel for injecting a message into the coding agent's running session. (In the OpenCode phase, its desktop server exposed no usable API for that.) Everything goes through files in the repository, and the user tells the coding agent when there is something new.

## Files and who owns them

| File | Tracked | Owner | Purpose |
|---|---|---|---|
| `review-inbox.md` | No (gitignored) | Reviewer | Where new findings land. Being untracked, it can never block a merge. |
| `revision.md` | Yes | Coding agent | The review log: every finding taken, its fix commit, its status. |
| `REVIEW-PROTOCOL.md` | Yes | Coding agent; the reviewer proposes changes through the inbox | This document. |
| `HANDOVER.md` | Yes | Coding agent | §9 points here. |

Rule: **the reviewer never edits a tracked file, and the coding agent never edits the inbox, except to delete items it has moved out.** The rule exists because of a real incident on 2026-12-18. A reviewer-written file that was untracked in the main checkout had been committed on a branch. `git merge --ff-only` refuses to overwrite such a file, and a copy committed on a branch silently misses later findings.

## Reviewer rules

1. **Read-only on the repository.** Every git command uses `git --no-optional-locks` so it never takes `.git/index.lock` while the coding agent works. The reviewer never commits, edits tracked files, touches worktrees, or runs the app in a way that changes the user's state.
2. **Watch continuously.** A background monitor polls every 20 s for new commits on any branch, new or removed worktrees, and uncommitted files in the main checkout. Every new commit is reviewed with `git show`, whether it is on a feature branch or already merged.
3. **Verify before reporting.** A finding states how it was checked: a reproduction, a minimal test in a scratch directory with the project's `.venv` (read-only, no visible windows), a protobuf round trip, a proto field lookup. When something was only read and not run, the finding says so.
4. **Write each finding** at the top of `review-inbox.md`, inside a dated section that names the commits reviewed, using the format below.
5. **Re-review every fix** and confirm it to the user. A wrong fix becomes a new item that cites the old number.
6. **Escalate important findings at once.** Tell the user in the conversation as well, with a short message ready to pass on. Minor findings and nits wait for the next batch.

## Finding format

```markdown
- [ ] **N. (important|minor|nit) One-line statement of the defect** in `path/to/file.py:LINE`.
  What goes wrong, and when (the concrete failure scenario).
  How it was verified (reproduction, test, or "read only").
  Suggested fix, with code when it is short.
  The test to add, when one would have caught it.
```

- **Numbers are global and never reused.** The next number is one more than the highest in `revision.md` or `review-inbox.md`.
- **Severity:**
  - *important*: wrong behaviour a user will hit (a crash, lost data, the app never exiting).
  - *minor*: a real defect with limited impact.
  - *nit*: style or documentation.
- **Findings never block work.** The coding agent decides the order. The user overrides.

## Coding agent workflow

1. When the user says there are new findings, read `review-inbox.md`.
2. For each item you take: **move** it into `revision.md` under its number, keeping the text, and delete it from the inbox. Delete **only the moved items, with a targeted edit — never rewrite the inbox from an older read; read it again right before editing.** (Items 22–23 were lost this way on 2026-12-18; see item 25 in `revision.md`.) The same applies to the reviewer.
3. Fix it on a feature branch in a worktree (project rules: `git worktree add`, rebase onto `main` often). Make one commit per item, or per small group of related items, with the message `Fix review item N: <what changed>`.
4. Mark the item done in `revision.md`: `- [x] **N. …** — fixed in <hash>.`
5. Finish as usual: `git rebase main`, then `git merge --ff-only`, then `git worktree remove`.
6. **Disagreeing:** do not delete the item. Note it under the item in `revision.md` as `Won't fix: <reason>`. The user decides.

## Before coding a task item

Added on 2026-12-19 at the user's request. In the first five wxhud tasks every first version passed the reviewer's test and still carried defects the test did not cover (items 78–100 in `revision.md`). The reviewer's test is the floor, not the specification.

1. **Read the plan's task first, its Interfaces block above all.** The names, the order and the defaults of every constructor and function are binding even where no test checks them. Item 90: a swapped `Button(text, kind, on_click)` silently dropped every callback passed by position.
2. **Read the part of the spec the task builds and the approved mockups it cites** (`docs/superpowers/specs/assets/`). Their look and behaviour are binding too (item 91).
3. **Before writing code, list the cases the reviewer's test leaves out, and pin them in your own checks** in `packages/wxhud/tests/agent_<topic>.py`: a plain script in the same style. Never touch the reviewer's files. Cover at least:
   - geometry: a widget away from (0, 0) and below other widgets (item 81); in a rect larger and smaller than its natural size (item 97); at a fractional position;
   - state: disabled, hidden, focused, hovered, pressed, removed;
   - values: None, NaN, infinities, out of range, empty strings and lists (item 93);
   - change: content that grows or shrinks, a window that resizes, a relayout under a still pointer (items 78 and 83);
   - input: events with no move before them, several wheel notches in one event (item 85).
4. **Under the task item in `revision.md`, list the cases you covered**, so the reviewer can see what was considered.
5. **Parallelize as much as your harness allows.** When it has subagents, split independent work across them and run them at the same time. For example: one per module or per widget; one writing the step 3 checks while another implements; one reviewing the diff against the plan's Interfaces and the mockups before you commit. Run the test files in parallel too. Never let two subagents edit the same file at once: you merge their results.

## Messages the user passes on

The reviewer gives these ready to paste. They are short, because the files hold the detail:

```text
Read review-inbox.md: items N–M are about <commits or area>. N is important (<one line>).
Move each into revision.md as you handle it, in a worktree as usual.
```

## History

- 2026-12-18: protocol started. Items 1–6 (scaffold, record/replay; coding agent OpenCode + qwen4) and 10–13 (overlay; coding agent deepseek-harness) were fixed through it. Item 9 was a handover nit. Items 7 and 8 are open at the time of writing. The inbox was introduced after the revision.md merge incident described above.
