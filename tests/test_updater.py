r"""Tests for helpers.services.updater: find, download, stage and swap a release.

Run from the project root:  .venv\Scripts\python.exe tests\test_updater.py

No network and no real exe: GitHub answers come from a fake opener, the
zip is built in memory, and processes are recorded instead of started.
"""

import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import gui  # noqa: E402
from helpers.services.updater import (  # noqa: E402
    APP_EXE,
    RELEASES_URL,
    UPDATER_EXE,
    cleanup_updater,
    download_update,
    fetch_and_stage,
    find_update,
    look_for_update,
    latest_release,
    run_updater_mode,
    stage_and_launch,
    version_tuple,
)

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


class FakeOpener:
    def __init__(self, body=b"", error=None):
        self.body = body.encode() if isinstance(body, str) else body
        self.error = error
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return FakeResponse(self.body)


def zip_bytes(members):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def release(tag, published, draft=False, prerelease=False, name=None, zip_asset=True):
    assets = [{"name": f"scDashBoard-{tag}.zip", "browser_download_url": f"https://dl/{tag}.zip"}] if zip_asset \
        else [{"name": "scDashBoard.exe", "browser_download_url": f"https://dl/{tag}.exe"}]
    return {"name": name or f"scDashBoard Release {tag}", "tag_name": tag, "draft": draft,
            "prerelease": prerelease, "published_at": published, "assets": assets}


RELEASES = [
    release("v0.1.5-aaa-quartz", "2026-12-19T10:00:00Z"),
    release("v0.2.0-bbb-quartz", "2026-12-20T10:00:00Z"),
    release("v0.3.0-ccc-quartz", "2026-12-21T10:00:00Z", draft=True),
    release("v0.4.0-ddd-quartz", "2026-12-22T10:00:00Z", prerelease=True),
    release("test-v0.9.0-eee-quartz", "2026-12-23T10:00:00Z"),
    release("v9.9.9", "2026-12-24T10:00:00Z", name="Something else"),
    release("v0.5.0-fff-quartz", "2026-12-25T10:00:00Z", zip_asset=False),
]
URL = "https://dl/v0.2.0-bbb-quartz.zip"

# 1. versions and release choice (Review Focus 3) -------------------------------

check("parses full, short and bare versions",
      version_tuple("v0.1.2-abc-quartz") == (0, 1, 2) and version_tuple("v0.1.0") == (0, 1, 0)
      and version_tuple("0.3.4") == (0, 3, 4))
check("a test tag does not parse", raises(ValueError, lambda: version_tuple("test-v0.1.2-abc-quartz")))
check("garbage does not parse", raises(ValueError, lambda: version_tuple("dev")))
check("newest valid release picked; drafts, prereleases, test tags, other names and zip-less skipped",
      (latest_release(RELEASES) or {}).get("tag_name") == "v0.2.0-bbb-quartz",
      repr((latest_release(RELEASES) or {}).get("tag_name")))
check("no valid release gives none", latest_release([RELEASES[2], RELEASES[4]]) is None)

opener = FakeOpener(json.dumps(RELEASES))
check("update found when newer",
      find_update("v0.1.0", opener) == {"tag": "v0.2.0-bbb-quartz", "url": URL})
check("asks the public releases API", opener.requests and opener.requests[0].full_url == RELEASES_URL
      and RELEASES_URL == "https://api.github.com/repos/IJOL/scDashBoard/releases")
check("no update when equal", find_update("v0.2.0-zzz-quartz", FakeOpener(json.dumps(RELEASES))) is None)
check("no update when newer", find_update("v0.3.0-zzz-quartz", FakeOpener(json.dumps(RELEASES))) is None)

# 2. network failures (Review Focus 2) -------------------------------------------

check("403 rate limit gives none, no exception",
      find_update("v0.1.0", FakeOpener(error=HTTPError(RELEASES_URL, 403, "rate limited", {}, None))) is None)
check("offline gives none", find_update("v0.1.0", FakeOpener(error=URLError("down"))) is None)
check("asked by hand: a newer one", look_for_update("v0.1.0", FakeOpener(json.dumps(RELEASES))) == ("newer", {"tag": "v0.2.0-bbb-quartz", "url": URL}))
check("asked by hand: the latest is here", look_for_update("v0.2.0-zzz-quartz", FakeOpener(json.dumps(RELEASES))) == ("latest", None))
check("asked by hand: with no network it is not told as the latest", look_for_update("v0.1.0", FakeOpener(error=URLError("down"))) == ("failed", None))
check("asked by hand: nor when GitHub refuses", look_for_update("v0.1.0", FakeOpener(error=HTTPError(RELEASES_URL, 403, "rate limited", {}, None))) == ("failed", None))
check("non-JSON answer gives none", find_update("v0.1.0", FakeOpener("<html>")) is None)

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)

    # 3. download: only the root exe, nothing outside the work dir (Review Focus 1)
    work = tmp / "work"
    work.mkdir()
    hostile = zip_bytes({"scDashBoard.exe": b"NEW", "../evil.exe": b"X", "sub/scDashBoard.exe": b"Y"})
    new_exe = download_update(URL, work, FakeOpener(hostile))
    check("only the root exe is extracted", new_exe.read_bytes() == b"NEW" and new_exe.parent == work)
    check("nothing written outside the work dir", not (tmp / "evil.exe").exists()
          and not (work / "sub").exists())
    work2 = tmp / "work2"
    work2.mkdir()
    check("a zip without the exe is refused",
          raises(ValueError, lambda: download_update(URL, work2, FakeOpener(zip_bytes({"readme.txt": b"x"})))))
    check("a corrupt zip is refused",
          raises(ValueError, lambda: download_update(URL, work2, FakeOpener(b"not a zip"))))

    # 4. stage: copy as the updater and launch it with the target -------------
    target = tmp / "app"
    target.mkdir()
    (target / APP_EXE).write_bytes(b"OLD")
    calls = []
    stage_and_launch(new_exe, target, popen=calls.append)
    check("staged as the updater and launched with target and app name",
          (target / UPDATER_EXE).read_bytes() == b"NEW"
          and calls[-1] == [str(target / UPDATER_EXE), str(target), APP_EXE], repr(calls[-1:]))

    # 5. updater mode: swap safely (Review Focus 5) ----------------------------
    own = target / UPDATER_EXE
    code = run_updater_mode(["u", str(target), APP_EXE], own, popen=calls.append, sleep=lambda s: None)
    check("updater mode replaces the exe and starts it",
          code == 0 and (target / APP_EXE).read_bytes() == b"NEW" and calls[-1] == [str(target / APP_EXE)])

    (target / APP_EXE).write_bytes(b"OLD")
    tried = []

    def always_locked(src, dst):
        tried.append(1)
        raise PermissionError("in use")

    code = run_updater_mode(["u", str(target), APP_EXE], own, popen=calls.append, sleep=lambda s: None,
                            attempts=3, replace=always_locked)
    check("a locked exe is retried, then left intact with exit 1",
          code == 1 and len(tried) == 3 and (target / APP_EXE).read_bytes() == b"OLD")
    # Final review: when the swap gives up, the user gets the old app back
    # instead of being left with nothing running.
    check("giving up restarts the old app", calls[-1] == [str(target / APP_EXE)], repr(calls[-1:]))
    waits = []
    run_updater_mode(["u", str(target), APP_EXE], own, popen=calls.append, sleep=waits.append,
                     replace=always_locked)
    check("the default wait covers a slow shutdown (at least 40 s)", sum(waits) >= 40, f"{sum(waits):.1f} s")
    check("no stray temp copy is left after giving up", not list(target.glob(f"{APP_EXE}.new*")))
    check("bad updater arguments exit 1", run_updater_mode(["u"], own, popen=calls.append, sleep=lambda s: None) == 1)

    # 5b. download + stage in one step, and the ~90 MB temp dir always removed
    work_root = tmp / "work-root"
    work_root.mkdir()
    staged_calls = []
    fetch_and_stage({"tag": "v0.2.0-bbb-quartz", "url": URL}, target,
                    opener=FakeOpener(zip_bytes({"scDashBoard.exe": b"NEWER"})),
                    popen=staged_calls.append, work_root=work_root)
    check("fetch_and_stage stages the updater and launches it",
          (target / UPDATER_EXE).read_bytes() == b"NEWER" and staged_calls
          and staged_calls[-1][0] == str(target / UPDATER_EXE))
    check("the download folder is removed after staging", list(work_root.iterdir()) == [])
    check("a bad download raises and still removes its folder",
          raises(ValueError, lambda: fetch_and_stage({"tag": "t", "url": URL}, target,
                                                     opener=FakeOpener(zip_bytes({"x.txt": b"x"})),
                                                     popen=staged_calls.append, work_root=work_root))
          and list(work_root.iterdir()) == [])

    # 6. cleanup of a leftover updater at startup --------------------------------
    (target / UPDATER_EXE).write_bytes(b"left")
    cleanup_updater(target)
    check("leftover updater removed", not (target / UPDATER_EXE).exists())
    cleanup_updater(target)  # nothing left: no error
    check("cleanup with nothing to remove is quiet", True)

# 7. the startup hook (Review Focus 4) -------------------------------------------

found = []
check("from source the updater never starts",
      gui.start_updater(False, "v0.1.0", None, None, finder=lambda v: found.append(v), spawn=lambda fn: fn()) is False
      and found == [])
check("frozen: the check runs in the background and stays quiet when nothing is new",
      gui.start_updater(True, "v0.1.0", None, None, finder=lambda v: found.append(v), spawn=lambda fn: fn()) is True
      and found == ["v0.1.0"])

# 8. the frozen exe logs to a file, and a failed swap says so (final review) --------

import logging  # noqa: E402

SECRET_CHANNEL = "grp-" + "cd" * 32  # a private group's channel (groups, 2026-12-22)

with tempfile.TemporaryDirectory() as tmp:
    log_path = gui.configure_logging(True, Path(tmp))
    logging.getLogger("scdashboard.test").warning("hello from the frozen exe")
    logging.getLogger("realtime._async.channel").info("channel realtime:%s leave", SECRET_CHANNEL)
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, "baseFilename", None) == str(log_path):
            handler.close()
            root.removeHandler(handler)
    written = log_path.read_text(encoding="utf-8")
    check("frozen: logs go to a file next to the exe",
          log_path == Path(tmp) / "scDashBoard.log" and "hello from the frozen exe" in written)
    check("a private group's channel never reaches the log file",
          SECRET_CHANNEL not in written and "grp-<private>" in written, written[-300:])

notes = []
code = gui.updater_entry(["u", "x", APP_EXE], Path("own.exe"), notify=lambda text, title: notes.append(text),
                         runner=lambda argv, own: 1)
check("a failed swap is reported with a native message", code == 1 and notes and "not applied" in notes[0], repr(notes))
notes.clear()
check("a successful swap says nothing",
      gui.updater_entry(["u", "x", APP_EXE], Path("own.exe"), notify=lambda t, ti: notes.append(t),
                        runner=lambda argv, own: 0) == 0 and notes == [])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
