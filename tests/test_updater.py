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
    find_update,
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
    check("no stray temp copy is left after giving up", not list(target.glob(f"{APP_EXE}.new*")))
    check("bad updater arguments exit 1", run_updater_mode(["u"], own, popen=calls.append, sleep=lambda s: None) == 1)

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

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
