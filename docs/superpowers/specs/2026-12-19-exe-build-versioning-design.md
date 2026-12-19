# Exe, build, versioning and updater — design

A small piece the user inserted on 2026-12-19, between the Supabase shared
configuration (piece 1, done) and the custom-drawn window (piece 2): ship
scDashBoard as one Windows exe, the way SCLogAnalyzer does it.

## Intent

Participants should download one `scDashBoard.exe` from GitHub releases,
run it without Python, and get new versions from inside the app. The owner
releases with one command. This reuses SCLogAnalyzer's own system: its
`version.py`, its `build.py`, its `build-on-tag.yml` workflow and its
two-process updater (read from its code only).

## Goals

- A version string `vMAJOR.MINOR.RELEASE-<commit hash>-<maturity>` with the
  recent commit messages, starting at `v0.1.0-<hash>-quartz`.
- `tools/build.py`: bump the version (automatic RELEASE bump when there are
  non-`[chore]` commits since the last tag, or `--minor/--major` with a new
  maturity name), commit `[chore] Increment version to <v>`, create the
  annotated tag, optionally push both, and build the exe locally.
- A GitHub Actions workflow that, on a pushed `v*.*.*` tag, builds the exe
  on Windows, publishes it zipped as a release, and keeps only the latest
  three releases. `test-*` tags build without publishing.
- An updater in the app: at startup it checks the latest release of
  `IJOL/scDashBoard`, asks with a native Yes/No dialog for now (piece 2
  restyles it), downloads the zip, and replaces the running exe through a
  copy of itself launched as `scDashBoard_updater.exe`.

## Non-goals

- Discord notification and the Docker image of SCLogAnalyzer's workflow.
- Code signing, an installer, auto-start (that is piece 2's settings).
- The custom-drawn update prompt (piece 2).

## Constraints

- The repository is public: https://github.com/IJOL/scDashBoard. Release
  assets are public, so the updater needs no token.
- No new runtime dependency: `subprocess` instead of Plumbum, `urllib`
  instead of `requests`. PyInstaller is a build-time dependency, pinned.
- Pushing commits or tags happens only with `--push`, which the owner
  passes; the agent never pushes without the user's OK.
- Frozen-app paths: inside the exe there is no `src/`. The template must be
  read from the bundle (`sys._MEIPASS`) and `config.json` written next to
  the exe. Running from source keeps today's paths.

## Approaches considered

- **Port SCLogAnalyzer's system (chosen).** It is proven on the user's own
  project and their release habits. Changes: subprocess, urllib, no Discord
  or Docker, frozen-path handling, tests.
- Python-semantic-release or a similar tool. It brings its own conventions
  and dependencies, and differs from what the user knows. Discarded.
- Nuitka instead of PyInstaller. SCLogAnalyzer's `build.py` supports both,
  but its workflow ships PyInstaller. Kept to PyInstaller only (YAGNI).

## Decisions taken with the user

- Public repository on GitHub (created 2026-12-19 after a history audit).
- Scope: versioning with build.py, the release workflow, and the in-app
  updater.
- The update prompt is a native Yes/No dialog until piece 2.
- Maturity names are minerals, as in SCLogAnalyzer; the first is `quartz`.

## Left to the builder

The exact CLI flags of `build.py` beyond SCLogAnalyzer's (kept compatible
where sensible), the icon drawing, PyInstaller hidden imports (found by a
local build), and the retry and wait timings of the updater.
