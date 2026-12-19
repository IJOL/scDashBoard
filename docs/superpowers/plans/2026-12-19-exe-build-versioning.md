# Exe, Build, Versioning and Updater Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship scDashBoard as one `scDashBoard.exe` released from GitHub on tag, with SCLogAnalyzer-style versioning, a one-command release script and an in-app updater.

**Architecture:** Pure versioning functions (`tools/versioning.py`) are driven by `tools/build.py`, which bumps `src/version.py`, commits, tags, optionally pushes, and builds with PyInstaller. The workflow calls that same `build.py --build`, so the PyInstaller arguments live in one place. `helpers/core/paths.py` gives frozen-aware paths to `ConfigManager` and to the updater. `helpers/services/updater.py` finds, downloads and stages a release, and replaces the exe through a copy of itself.

**Tech Stack:** Python 3.12, wxPython (native Yes/No dialog), stdlib `urllib`, `zipfile` and `subprocess`, PyInstaller (build-time, pinned), GitHub Actions on `windows-latest`.

**Spec:** `docs/superpowers/specs/2026-12-19-exe-build-versioning-design.md`

## Global Constraints

- Version format `vMAJOR.MINOR.RELEASE-<commit hash>-<maturity>`, first version `v0.1.0-<hash>-quartz`; maturity names are minerals.
- Exe `scDashBoard.exe`, updater copy `scDashBoard_updater.exe`, releases named `scDashBoard Release <tag>` with asset `scDashBoard-<tag>.zip` holding `scDashBoard.exe` at its root.
- Releases API: `https://api.github.com/repos/IJOL/scDashBoard/releases` (public repo, no token).
- Tags `v*.*.*` build and publish; tags `test-*` build without publishing; keep only the latest 3 releases.
- No new runtime dependency (no Plumbum, no requests). PyInstaller is pinned in `requirements-build.txt`.
- Nothing pushes unless `build.py --push` is passed; the agent never passes `--push` without the user's OK.
- Frozen: template from `sys._MEIPASS`, `config.json` next to the exe. From source: today's `src/` paths.
- The updater runs only in the frozen exe; running from source never checks, downloads or replaces anything.
- The update prompt is a native `wx.MessageBox` Yes/No until piece 2.
- No Discord step, no Docker job.
- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\exe-build` (branch `exe-build`), absolute paths, `git -C`; English commit messages ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; rebase onto `main` after each commit. Tests are dependency-free scripts with `check(name, cond, detail)`, run as `<worktree>\.venv\Scripts\python.exe -B tests\<file>.py`, expected last line `FAILURES: none`.

## Review Focus

1. **A release zip that is wrong or hostile** (no `scDashBoard.exe` at its root, or members such as `..\evil.exe`). The update stops with a message and never writes outside its temp dir.
2. **GitHub unreachable or rate-limited (HTTP 403) at startup.** No dialog appears, the app runs normally, and the failure is logged once.
3. **Tags that do not parse** (`test-*`, drafts, prereleases, the legacy `v0.1.0`). They are ignored as candidates; the current legacy `v0.1.0` compares as (0, 1, 0).
4. **Running from source.** The updater never starts and never copies or replaces `python.exe`.
5. **The old exe is still locked when the updater replaces it.** It retries with backoff. If it gives up, the old exe is left intact, because the new one goes in through a temp name and `os.replace`, never delete-then-copy, and it exits 1.

---

### Task 1: version.py format and the pure versioning functions

**Files:**
- Modify: `src/version.py` (SCLogAnalyzer format)
- Create: `tools/versioning.py`
- Test: `tests/test_versioning.py`

**Interfaces:**
- Produces in `tools/versioning.py`:
  - `read_fields(text: str) -> dict` with keys `major, minor, release, maturity, patch` read from version.py text.
  - `format_version(fields: dict) -> str`: `f"v{major}.{minor}.{release}-{patch}-{maturity}"`.
  - `bump(text: str, kind: str, commit_hash: str, maturity: str | None = None) -> tuple[str, str]`: returns `(new_text, version)`. `kind` is `"release"` (RELEASE+1), `"minor"` (MINOR+1, RELEASE=0, MATURITY set) or `"major"` (MAJOR+1, MINOR=0, RELEASE=0, MATURITY set). It always sets PATCH, and raises `ValueError` for an unknown kind or a missing maturity on minor/major.
  - `set_commit_messages(text: str, messages: list[str]) -> str`: replaces the `COMMIT_MESSAGES = [...]` literal (each item `json.dumps`-quoted).
  - `is_chore(subject: str) -> bool`: True for subjects starting with `[chore]` or `chore:` (case-insensitive).
  - `should_increment(git) -> tuple[bool, str]`: `git(args: list[str]) -> str`. No tag gives (True, ...); HEAD equal to the last tag's commit gives (False, ...); only chore commits since the tag give (False, ...); otherwise (True, ...).
  - `tag_name(version: str, test: bool = False) -> str`: `"test-" + version` when `test`.
- `src/version.py` keeps `VERSION`, `__version__` and `get_version()`, with `MAJOR=0, MINOR=1, RELEASE=0, MATURITY="quartz", PATCH="<current short hash>", COMMIT_MESSAGES=[]`.

- [ ] **Step 1: Write the failing tests** (`tests/test_versioning.py`)

```python
SAMPLE = 'MAJOR = 0\nMINOR = 1\nRELEASE = 0\nMATURITY = "quartz"\nPATCH = "abc1234"\nCOMMIT_MESSAGES = []\n'
check("fields read", read_fields(SAMPLE) == {"major": 0, "minor": 1, "release": 0, "maturity": "quartz", "patch": "abc1234"})
check("format", format_version(read_fields(SAMPLE)) == "v0.1.0-abc1234-quartz")
text, v = bump(SAMPLE, "release", "def5678")
check("release bump", v == "v0.1.1-def5678-quartz" and read_fields(text)["release"] == 1)
text, v = bump(SAMPLE, "minor", "def5678", "jade")
check("minor bump resets release, sets maturity", v == "v0.2.0-def5678-jade")
text, v = bump(SAMPLE, "major", "def5678", "opal")
check("major bump resets minor and release", v == "v1.0.0-def5678-opal")
check("minor needs a maturity", raises(ValueError, lambda: bump(SAMPLE, "minor", "x")))
check("unknown kind refused", raises(ValueError, lambda: bump(SAMPLE, "patch", "x")))
check("commit messages replaced and valid Python",
      ast.literal_eval(set_commit_messages(SAMPLE, ['a1: "quoted" msg']).split("COMMIT_MESSAGES = ")[1]) == ['a1: "quoted" msg'])
check("chore detection", is_chore("[chore] Increment version to v0.1.1") and is_chore("chore: x") and not is_chore("Fix chores list"))
check("no tag: increment", should_increment(FakeGit(tags=[]))[0])
check("HEAD at the tag: no increment", not should_increment(FakeGit(tags=["v0.1.0-a-quartz"], head_is_tag=True))[0])
check("only chores since the tag: no increment", not should_increment(FakeGit(tags=["t"], subjects=["[chore] Increment version to v0.1.1"]))[0])
check("a real commit since the tag: increment", should_increment(FakeGit(tags=["t"], subjects=["[chore] x", "Add updater"]))[0])
check("test tag", tag_name("v0.1.1-a-quartz", test=True) == "test-v0.1.1-a-quartz")
check("the repo's version.py parses", format_version(read_fields((ROOT / "src" / "version.py").read_text(encoding="utf-8"))).endswith("-quartz"))
```

`FakeGit(tags, head_is_tag=False, subjects=())` answers `describe --tags --abbrev=0`, `rev-list -n 1 <tag>`, `rev-parse HEAD` and `log <tag>..HEAD --pretty=format:%s`. It raises `subprocess.CalledProcessError` for `describe` when `tags` is empty.

- [ ] **Step 2: Run and verify they fail**

Run: `...\.venv\Scripts\python.exe -B tests\test_versioning.py`
Expected: `ModuleNotFoundError: versioning`.

- [ ] **Step 3: Rewrite `src/version.py` and implement `tools/versioning.py`**

Edit the text with `re.sub` on `NAME = value` lines, as SCLogAnalyzer does. Set PATCH in `src/version.py` to `git rev-parse --short HEAD` of the worktree when you write it.

- [ ] **Step 4: Run the whole suite and verify it passes**

Run: create the worktree venv first (`py -3 -m venv <worktree>\.venv`, then `pip install -r requirements.txt`), then run every `tests\test_*.py`.
Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Commit and rebase**

```bash
git -C <worktree> add src/version.py tools/versioning.py tests/test_versioning.py
git -C <worktree> commit -m "Adopt SCLogAnalyzer's version format and add the pure versioning functions"
git -C <worktree> rebase main
```

---

### Task 2: Frozen-aware paths for the configuration

**Files:**
- Create: `src/helpers/core/paths.py`
- Modify: `src/helpers/core/config_utils.py:25-27` (paths come from `paths.py`)
- Test: `tests/test_paths.py`

**Interfaces:**
- Produces in `helpers.core.paths`:
  - `is_frozen() -> bool`: `getattr(sys, "frozen", False)`.
  - `resource_dir() -> Path`: `Path(sys._MEIPASS)` when frozen, else the `src` directory.
  - `app_dir() -> Path`: `Path(sys.executable).parent` when frozen, else the `src` directory.
- `config_utils.TEMPLATE_PATH = resource_dir() / "config.json.template"` and `config_utils.CONFIG_PATH = app_dir() / "config.json"`, computed at import (the tests reload the module).

- [ ] **Step 1: Write the failing tests** (`tests/test_paths.py`)

```python
check("source: resources are src", resource_dir() == ROOT / "src" and app_dir() == ROOT / "src" and not is_frozen())
with frozen_as(meipass=tmp / "bundle", executable=tmp / "app" / "scDashBoard.exe"):
    check("frozen: resources from the bundle", resource_dir() == tmp / "bundle")
    check("frozen: app dir is the exe's folder", app_dir() == tmp / "app")
    reloaded = importlib.reload(config_utils)
    check("frozen: template from the bundle, config next to the exe",
          reloaded.TEMPLATE_PATH == tmp / "bundle" / "config.json.template"
          and reloaded.CONFIG_PATH == tmp / "app" / "config.json")
importlib.reload(config_utils)
check("back to source paths", config_utils.CONFIG_PATH == ROOT / "src" / "config.json")
```

`frozen_as` is a context manager in the test that sets `sys.frozen`, `sys._MEIPASS` and `sys.executable`, and restores them afterwards.

- [ ] **Step 2: Run and verify they fail**

Expected: `ModuleNotFoundError: helpers.core.paths`.

- [ ] **Step 3: Implement `paths.py` and use it in `config_utils.py`**

- [ ] **Step 4: Run the whole suite and verify it passes**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Commit and rebase**

```bash
git -C <worktree> add src/helpers/core/paths.py src/helpers/core/config_utils.py tests/test_paths.py
git -C <worktree> commit -m "Read the template from the exe bundle and keep config.json next to the exe"
git -C <worktree> rebase main
```

---

### Task 3: The updater and its startup hooks

**Files:**
- Create: `src/helpers/services/updater.py`
- Modify: `src/gui.py` (updater mode, cleanup, background check, Yes/No prompt)
- Test: `tests/test_updater.py`

**Interfaces:**
- Consumes: `is_frozen()`, `app_dir()` (Task 2).
- Produces in `helpers.services.updater`:
  - `RELEASES_URL`, `APP_EXE = "scDashBoard.exe"`, `UPDATER_EXE = "scDashBoard_updater.exe"`.
  - `version_tuple(version: str) -> tuple[int, int, int]`: parses `v0.1.2-hash-maturity`, `v0.1.2` or `0.1.2`; anything else raises `ValueError`.
  - `latest_release(releases: list[dict]) -> dict | None`: the newest by `published_at` among non-draft, non-prerelease releases whose `name` starts with `scDashBoard`, whose `tag_name` parses, and that carry a `.zip` asset.
  - `find_update(current: str, opener=urllib.request.urlopen) -> dict | None`: `{"tag": ..., "url": <zip browser_download_url>}` when newer than `current`, else None. Network, HTTP or JSON errors log one warning and return None.
  - `download_update(url: str, work_dir: Path, opener=urllib.request.urlopen) -> Path`: saves the zip into `work_dir` and extracts only the member named exactly `scDashBoard.exe` at the zip root. Returns its path, or raises `ValueError` when it is missing (other members are ignored, so nothing is written outside `work_dir`).
  - `stage_and_launch(new_exe: Path, target_dir: Path, popen=subprocess.Popen) -> None`: copies `new_exe` to `target_dir / UPDATER_EXE` and launches `[that path, str(target_dir), APP_EXE]`.
  - `run_updater_mode(argv: list[str], own_exe: Path, popen=subprocess.Popen, sleep=time.sleep, attempts: int = 6) -> int`: replaces `argv[1]/argv[2]` with `own_exe`. It copies to `<target>.new`, then `os.replace` with retries and backoff on `PermissionError`, starts the new app and returns 0. It returns 1 and leaves the old exe untouched when it gives up.
  - `cleanup_updater(target_dir: Path) -> None`: removes a leftover `UPDATER_EXE`, ignoring errors.
- In `gui.py`:
  - First thing in `main()`: when `is_frozen()` and the running exe's name equals `UPDATER_EXE` (case-insensitive), `sys.exit(run_updater_mode(sys.argv, Path(sys.executable)))`.
  - When frozen, call `cleanup_updater(app_dir())`, then start a daemon thread with `find_update(VERSION)`. When it finds one, `wx.CallAfter` shows `wx.MessageBox(f"scDashBoard {tag} is available. Update now?", "Update available", wx.YES_NO | wx.ICON_QUESTION)`. On Yes: download in a thread into a `tempfile.mkdtemp()` dir, `stage_and_launch`, then close the app. On error: one `wx.MessageBox` with the message.
  - Not frozen: none of this runs.

- [ ] **Step 1: Write the failing tests** (`tests/test_updater.py`)

```python
check("parses full, short and bare tags", version_tuple("v0.1.2-abc-quartz") == (0, 1, 2) and version_tuple("v0.1.0") == (0, 1, 0) and version_tuple("0.3.4") == (0, 3, 4))
check("test tag does not parse", raises(ValueError, lambda: version_tuple("test-v0.1.2-abc-quartz")))   # Review Focus 3
check("newest valid release picked, drafts/prereleases/test tags skipped", latest_release(RELEASES)["tag_name"] == "v0.2.0-bbb-quartz")
check("update found when newer", find_update("v0.1.0", FakeOpener(json.dumps(RELEASES)))["tag"] == "v0.2.0-bbb-quartz")
check("no update when equal or newer", find_update("v0.2.0-zzz-quartz", FakeOpener(json.dumps(RELEASES))) is None)
check("403 rate limit gives None, no exception", find_update("v0.1.0", FakeOpener(error=HTTPError(URL, 403, "rate", {}, None))) is None)  # Review Focus 2
check("only the root exe is extracted", download_update(URL, work, FakeOpener(zip_bytes({"scDashBoard.exe": b"NEW", "../evil.exe": b"X", "sub/scDashBoard.exe": b"Y"}))).read_bytes() == b"NEW"
      and not (work.parent / "evil.exe").exists())                                                       # Review Focus 1
check("a zip without the exe refused", raises(ValueError, lambda: download_update(URL, work2, FakeOpener(zip_bytes({"readme.txt": b"x"})))))
stage_and_launch(new_exe, target, popen=calls.append)
check("staged as the updater and launched with target and app name",
      (target / "scDashBoard_updater.exe").read_bytes() == b"NEW" and calls[-1] == [str(target / "scDashBoard_updater.exe"), str(target), "scDashBoard.exe"])
check("updater mode replaces the exe and starts it", run_updater_mode(["u", str(target), "scDashBoard.exe"], own, popen=calls.append, sleep=lambda s: None) == 0
      and (target / "scDashBoard.exe").read_bytes() == own.read_bytes() and calls[-1] == [str(target / "scDashBoard.exe")])
check("a locked exe is retried, then left intact with exit 1",                                           # Review Focus 5
      run_updater_mode([...], own, popen=calls.append, sleep=lambda s: None, attempts=3, replace=always_permission_error) == 1
      and (target / "scDashBoard.exe").read_bytes() == b"OLD")
check("from source the startup hooks never run", not gui_updater_hooks_run_when(frozen=False))           # Review Focus 4
```

The locked-exe check needs the replace step to be injectable: add `replace=os.replace` as the last keyword of `run_updater_mode`. The source check calls a small `gui.start_updater(frozen: bool, ...) -> bool` helper (it returns whether it started anything), which `main()` uses.

- [ ] **Step 2: Run and verify they fail**

Expected: `ModuleNotFoundError: helpers.services.updater`.

- [ ] **Step 3: Implement `updater.py`, `gui.start_updater(frozen, version, app, frame) -> bool` and the updater-mode check in `gui.main()`**

- [ ] **Step 4: Run the whole suite and verify it passes**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Commit and rebase**

```bash
git -C <worktree> add src/helpers/services/updater.py src/gui.py tests/test_updater.py
git -C <worktree> commit -m "Add the in-app updater: find, download and stage a release, then swap the exe safely"
git -C <worktree> rebase main
```

---

### Task 4: build.py, the icon, the self-test, the workflow and a local build

**Files:**
- Create: `tools/build.py`, `tools/make_icon.py`, `src/assets/scDashBoard.ico` (generated), `requirements-build.txt`, `.github/workflows/build-on-tag.yml`
- Modify: `src/gui.py` (`--self-test <file>`), `.gitignore` (`build/` and `dist/` are already ignored; check it), `README.md` (section "Releases"), `HANDOVER.md` (remote exists; release flow)
- Test: `tests/test_build.py`

**Interfaces:**
- Consumes: `read_fields`, `bump`, `set_commit_messages`, `should_increment`, `tag_name` (Task 1).
- Produces in `tools/build.py`:
  - `pyinstaller_args(root: Path) -> list[str]`: `--noconfirm --onefile --windowed --clean --name scDashBoard --icon <root>/src/assets/scDashBoard.ico --paths <root>/src --add-data "<root>/src/config.json.template;." --add-data "<root>/src/assets/scDashBoard.ico;assets"`, any `--hidden-import` the local build proves necessary, then `<root>/src/gui.py`.
  - `release(kind: str | None, maturity: str | None, test: bool, push: bool, dry_run: bool, git, root: Path) -> str | None`: `kind=None` means auto (`should_increment`). It bumps `src/version.py`, sets the commit messages (subjects since the last tag, newest first, `"<hash7>: <subject>"`), runs `git add src/version.py`, `git commit -m "[chore] Increment version to <v>"` and `git tag -a <tag> -m "Version <tag>"`. With `push` it also runs `git push` and `git push origin <tag>`. With `dry_run` it writes and runs nothing and returns the version it would create. It returns None when there is nothing to release.
  - `main(argv=None) -> int`: flags `--increment`, `--minor NAME`, `--major NAME`, `--test`, `--push`, `--build`, `--dry-run`. `--build` runs `python -m PyInstaller *pyinstaller_args(root)`.
- `gui.py --self-test <file>`: without creating any window, imports `wx`, the telemetry stubs, `supabase`, `realtime` and the app helpers; writes `ok <VERSION>` to `<file>`; exits 0, or exits 1 with the error written instead.

- [ ] **Step 1: Write the failing tests** (`tests/test_build.py`)

```python
args = pyinstaller_args(ROOT)
check("one windowed exe named scDashBoard", {"--onefile", "--windowed"} <= set(args) and args[args.index("--name") + 1] == "scDashBoard")
check("template bundled at the root", f"{ROOT / 'src' / 'config.json.template'};." in args and args[-1].endswith("gui.py"))
git = RecordingGit(tags=["v0.1.0-aaa-quartz"], subjects=["Add updater"], head="bbb1234")
version = release(None, None, test=False, push=False, dry_run=False, git=git, root=tmp_repo)
check("auto release bump", version == "v0.1.1-bbb1234-quartz" and "RELEASE = 1" in (tmp_repo / "src" / "version.py").read_text())
check("chore commit and annotated tag, no push", ["commit", "-m", "[chore] Increment version to v0.1.1-bbb1234-quartz"] in git.calls
      and ["tag", "-a", "v0.1.1-bbb1234-quartz", "-m", "Version v0.1.1-bbb1234-quartz"] in git.calls and not any(c[0] == "push" for c in git.calls))
check("--push pushes the commit and the tag", pushes(release(None, None, False, True, False, RecordingGit(...), tmp_repo2)) == [["push"], ["push", "origin", "v0.1.1-..."]])
check("dry run changes nothing", release(None, None, False, False, True, git3, tmp_repo3) and git3.mutations == [] and version_py_unchanged(tmp_repo3))
check("nothing to release returns None", release(None, None, False, False, False, RecordingGit(tags=["t"], subjects=["[chore] x"]), tmp_repo4) is None)
check("test release tags test-", any(c[:3] == ["tag", "-a", "test-v0.1.1-bbb1234-quartz"] for c in git5.calls))
check("workflow publishes only v tags and keeps 3 releases", workflow_has("tags:", "'v*.*.*'", "'test-*'", "tools/build.py --build", "startsWith(github.ref_name, 'test-') == false", "tail -n +4"))
```

`RecordingGit` records the arg lists and answers the read commands like Task 1's `FakeGit`. `git.mutations` lists the `add`, `commit`, `tag` and `push` calls. `tmp_repo*` are temp dirs holding a copy of `src/version.py`.

- [ ] **Step 2: Run and verify they fail**

Expected: `ModuleNotFoundError: build`.

- [ ] **Step 3: Implement `tools/build.py`, `tools/make_icon.py`, the icon, `requirements-build.txt`, the workflow and `gui.py --self-test`**

- Icon: `make_icon.py` draws, with `wx` (a `wx.App` without frames, then `wx.Bitmap` and a `wx.GraphicsContext`), a cyan `(53, 224, 255)` ring with an amber `(255, 176, 0)` dot on dark `(7, 11, 17)` at 256 px. It saves `src/assets/scDashBoard.ico` with `wx.BITMAP_TYPE_ICO`.
- `requirements-build.txt`: `-r requirements.txt` plus the exact `pyinstaller==<version>` the local build succeeds with. Install the latest into the worktree venv, then pin it.
- Workflow, mirroring SCLogAnalyzer's `build-on-tag.yml` without Discord or Docker: `actions/checkout@v4`, `actions/setup-python@v5` with `3.12`, `pip install -r requirements-build.txt`, `python tools/build.py --build`, `Compress-Archive dist/scDashBoard.exe dist/scDashBoard-${tag}.zip`, `ncipollo/release-action@v1` (`name: scDashBoard Release <tag>`, only when the tag does not start with `test-`), and a `cleanup-releases` job that keeps the latest 3 through the API with `GITHUB_TOKEN`.

- [ ] **Step 4: Run the whole suite and verify it passes**

Expected: `FAILURES: none` everywhere.

- [ ] **Step 5: Build the exe locally and self-test it**

Run, in the worktree: `.venv\Scripts\python.exe tools\build.py --build`, then `dist\scDashBoard.exe --self-test <worktree>\dist\self-test.txt` (wait for the process to end).
Expected: `dist\scDashBoard.exe` exists and `self-test.txt` reads `ok v0.1.0-<hash>-quartz`. If an import is missing, add its `--hidden-import` to `pyinstaller_args` and repeat. Never start the full app: it would put an overlay on the user's screen.

- [ ] **Step 6: Document and commit**

README "Releases" covers how participants download and update, and how the owner releases with `.venv\Scripts\python.exe tools\build.py --increment --push` (`--minor <mineral>` for a new MINOR). HANDOVER: the remote is `IJOL/scDashBoard` (public), and the release flow.

```bash
git -C <worktree> add tools/build.py tools/make_icon.py src/assets/scDashBoard.ico requirements-build.txt .github/workflows/build-on-tag.yml src/gui.py tests/test_build.py README.md HANDOVER.md .gitignore
git -C <worktree> commit -m "Add the release script, the icon, the exe self-test and the build-on-tag workflow"
git -C <worktree> rebase main
```

---

### Finish

- [ ] Whole suite green in the worktree venv; `git -C <worktree> rebase main`; from the main checkout `git merge --ff-only exe-build`, `git worktree remove <worktree>`, `git branch -d exe-build`.
- [ ] Do not push or tag. Ask the user before the first release (`build.py --increment --push` creates and pushes `v0.1.1-<hash>-quartz`, and the workflow then publishes it).
