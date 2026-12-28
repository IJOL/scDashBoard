"""In-app updater: find, download and stage a GitHub release, then swap the exe.

The scheme is SCLogAnalyzer's (helpers/services/updater.py), made safer:

1. at startup the frozen app asks the public releases API for the newest
   "scDashBoard Release <tag>" with a zip asset, and compares versions;
2. on the user's Yes it downloads the zip and takes only scDashBoard.exe
   from its root (nothing else is ever written, so a hostile zip cannot
   escape the temp dir);
3. it copies that exe next to the app as scDashBoard_updater.exe, launches
   it with the target folder and app name, and quits;
4. the updater copy waits for the app to release its file, swaps it in
   through a temp name and os.replace (never delete-then-copy, so a failed
   swap leaves the old exe intact), restarts the app and exits; the
   restarted app removes the leftover updater copy.

Only the frozen exe runs any of this; from source nothing is checked.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

log = logging.getLogger(__name__)

RELEASES_URL = "https://api.github.com/repos/IJOL/scDashBoard/releases"
APP_EXE = "scDashBoard.exe"
UPDATER_EXE = "scDashBoard_updater.exe"
RELEASE_PREFIX = "scDashBoard"
USER_AGENT = "scDashBoard-updater"
TIMEOUT_S = 15.0

_VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-.*)?$")


def version_tuple(version: str) -> tuple:
    """(major, minor, release) of v0.1.2-hash-maturity, v0.1.2 or 0.1.2; else ValueError."""
    match = _VERSION_RE.match((version or "").strip())
    if not match:
        raise ValueError(f"not a version: {version!r}")
    return tuple(int(part) for part in match.groups())


def _zip_asset(release: dict):
    for asset in release.get("assets") or []:
        if str(asset.get("name", "")).lower().endswith(".zip") and asset.get("browser_download_url"):
            return asset["browser_download_url"]
    return None


def latest_release(releases: list):
    """The newest published scDashBoard release with a zip and a parsable tag, or None."""
    candidates = []
    for release in releases or []:
        if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
            continue
        if not str(release.get("name") or "").startswith(RELEASE_PREFIX):
            continue
        try:
            version_tuple(release.get("tag_name", ""))
        except ValueError:
            continue
        if _zip_asset(release):
            candidates.append(release)
    return max(candidates, key=lambda r: r.get("published_at") or "", default=None)


def _get(url: str, opener, accept: str):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    with opener(request, timeout=TIMEOUT_S) as response:
        return response.read()


def find_update(current: str, opener=urllib.request.urlopen):
    """{"tag", "url"} of a newer release than `current`, or None (errors are logged, never raised)."""
    return look_for_update(current, opener)[1]


def look_for_update(current: str, opener=urllib.request.urlopen) -> tuple:
    """("newer", {"tag", "url"}), ("latest", None), or ("failed", None) when it could not be asked:
    whoever asks by hand must not hear that theirs is the latest because there was no network."""
    try:
        releases = json.loads(_get(RELEASES_URL, opener, "application/vnd.github+json"))
    except urllib.error.HTTPError as exc:
        log.warning("update check failed: HTTP %s", exc.code)
        return "failed", None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        log.warning("update check failed: %s", type(exc).__name__)
        return "failed", None
    release = latest_release(releases if isinstance(releases, list) else [])
    if release is None:
        return "failed", None
    try:
        newer = version_tuple(release["tag_name"]) > version_tuple(current)
    except ValueError:
        log.warning("update check skipped: current version %r does not parse", current)
        return "failed", None
    return ("newer", {"tag": release["tag_name"], "url": _zip_asset(release)}) if newer else ("latest", None)


def download_update(url: str, work_dir: Path, opener=urllib.request.urlopen) -> Path:
    """Download the release zip into `work_dir` and extract only its root scDashBoard.exe."""
    work_dir = Path(work_dir)
    archive_path = work_dir / "update.zip"
    archive_path.write_bytes(_get(url, opener, "application/octet-stream"))
    try:
        with zipfile.ZipFile(archive_path) as archive:
            if APP_EXE not in archive.namelist():
                raise ValueError(f"the release zip has no {APP_EXE} at its root")
            data = archive.read(APP_EXE)
    except zipfile.BadZipFile:
        raise ValueError("the downloaded release is not a valid zip") from None
    new_exe = work_dir / APP_EXE
    new_exe.write_bytes(data)
    return new_exe


def stage_and_launch(new_exe: Path, target_dir: Path, popen=subprocess.Popen) -> None:
    """Copy the new exe next to the app as the updater and start it."""
    updater = Path(target_dir) / UPDATER_EXE
    shutil.copyfile(new_exe, updater)
    popen([str(updater), str(target_dir), APP_EXE])


def fetch_and_stage(update: dict, target_dir: Path, opener=urllib.request.urlopen,
                    popen=subprocess.Popen, work_root=None) -> None:
    """Download `update`, stage the updater copy and launch it.

    The download folder (the zip plus the extracted exe, about 90 MB) is
    removed whether this succeeds or fails.
    """
    work = Path(tempfile.mkdtemp(prefix="scdashboard-update-", dir=work_root))
    try:
        new_exe = download_update(update["url"], work, opener)
        stage_and_launch(new_exe, target_dir, popen)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run_updater_mode(argv: list, own_exe: Path, popen=subprocess.Popen, sleep=time.sleep,
                     attempts: int = 12, replace=os.replace) -> int:
    """Swap <argv[1]>/<argv[2]> for `own_exe`, restart it; 0 on success, 1 otherwise.

    The app may take a while to shut down (its services join their threads),
    so the swap is retried with backoff for about 45 s. If it still cannot
    swap, the old exe is untouched and is started again, so the user gets
    their app back instead of nothing.
    """
    if len(argv) < 3:
        log.error("updater: expected <target dir> <app exe>, got %r", argv[1:])
        return 1
    target = Path(argv[1]) / argv[2]
    staged = target.with_name(target.name + ".new")
    sleep(2.0)  # let the app finish quitting
    try:
        shutil.copyfile(own_exe, staged)
    except OSError:
        log.exception("updater: could not stage the new exe")
        staged.unlink(missing_ok=True)
        return 1
    delay = 1.0
    for attempt in range(1, attempts + 1):
        try:
            replace(staged, target)
            break
        except PermissionError:
            if attempt == attempts:
                log.error("updater: %s still in use after %d attempts; left as it was", target, attempts)
                staged.unlink(missing_ok=True)
                popen([str(target)])  # give the user the old app back
                return 1
            sleep(delay)
            delay = min(delay * 1.5, 5.0)
    popen([str(target)])
    return 0


def cleanup_updater(target_dir: Path) -> None:
    """Remove a leftover updater copy (the app does this at startup)."""
    try:
        (Path(target_dir) / UPDATER_EXE).unlink(missing_ok=True)
    except OSError:
        log.warning("could not remove the leftover %s", UPDATER_EXE)
