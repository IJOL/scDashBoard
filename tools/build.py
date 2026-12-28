r"""Release and build scDashBoard, the way SCLogAnalyzer's build.py does.

    .venv\Scripts\python.exe tools\build.py --increment --push   bump RELEASE, commit, tag, push
    .venv\Scripts\python.exe tools\build.py --minor jade --push  new MINOR with a new mineral
    .venv\Scripts\python.exe tools\build.py --build              build dist\scDashBoard.exe locally
    add --test for a test-<version> tag (built by the workflow, not published)
    add --dry-run to see what would happen without changing anything

A pushed v* tag makes .github/workflows/build-on-tag.yml build the exe with
this same script (--build) and publish it as a GitHub release. Nothing is
pushed without --push. The version format and the bump rules live in
tools/versioning.py; this file only drives git and PyInstaller.
"""

import argparse
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from versioning import bump, set_commit_messages, should_increment, tag_name  # noqa: E402

REPO_ROOT = TOOLS.parent
VERSION_FILE = Path("src") / "version.py"
APP_NAME = "scDashBoard"


def pyinstaller_args(root: Path) -> list:
    """The PyInstaller command line (shared by local builds and the workflow)."""
    src = Path(root) / "src"
    # wxhud is never installed (plan 4, "wxhud on the path"): like src, it
    # goes on PyInstaller's search path so the frozen exe can import it.
    wxhud_src = Path(root) / "packages" / "wxhud" / "src"
    return [
        "--noconfirm", "--onefile", "--windowed", "--clean",
        "--name", APP_NAME,
        "--icon", str(src / "assets" / "scDashBoard.ico"),
        "--paths", str(src),
        "--paths", str(wxhud_src),
        "--add-data", f"{src / 'config.json.template'};.",
        "--add-data", f"{src / 'assets' / 'scDashBoard.ico'};assets",
        "--add-data", f"{src / 'web'};web",
        str(src / "gui.py"),
    ]


def _commit_messages(git) -> list:
    """'<hash>: <subject>' of the commits since the last tag (all, if none), newest first."""
    try:
        last_tag = git(["describe", "--tags", "--abbrev=0"]).strip()
        revision = f"{last_tag}..HEAD"
    except subprocess.CalledProcessError:
        revision = "HEAD"
    return [line for line in git(["log", revision, "--pretty=format:%h: %s"]).splitlines() if line.strip()]


def release(kind, maturity, test, push, dry_run, git, root) -> str | None:
    """Bump src/version.py, commit, tag and optionally push; return the version.

    `kind` None means automatic: a RELEASE bump only when there are
    non-chore commits since the last tag. Returns None when there is
    nothing to release. A dry run writes and runs nothing.
    """
    if kind is None:
        go, reason = should_increment(git)
        print(reason)
        if not go:
            return None
        kind = "release"
    commit_hash = git(["rev-parse", "--short", "HEAD"]).strip()
    version_path = Path(root) / VERSION_FILE
    text, version = bump(version_path.read_text(encoding="utf-8"), kind, commit_hash, maturity)
    text = set_commit_messages(text, _commit_messages(git))
    tag = tag_name(version, test)
    if dry_run:
        print(f"[dry run] would write {VERSION_FILE} -> {version}, commit, tag {tag}"
              + (", push both" if push else ""))
        return version
    version_path.write_text(text, encoding="utf-8")
    git(["add", VERSION_FILE.as_posix()])
    # Naming the file commits only version.py: anything else the owner had
    # staged stays staged instead of riding along unreviewed.
    git(["commit", "-m", f"[chore] Increment version to {version}", "--", VERSION_FILE.as_posix()])
    git(["tag", "-a", tag, "-m", f"Version {tag}"])
    if push:
        git(["push"])
        git(["push", "origin", tag])
    print(f"released {tag}" + ("" if push else " (not pushed: add --push)"))
    return version


def _git(root):
    def run(args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout
    return run


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Release and build scDashBoard.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--increment", "-i", action="store_true",
                       help="bump RELEASE when there are non-chore commits since the last tag")
    group.add_argument("--minor", metavar="MATURITY", help="bump MINOR with a new maturity (a mineral)")
    group.add_argument("--major", metavar="MATURITY", help="bump MAJOR with a new maturity (a mineral)")
    parser.add_argument("--test", "-t", action="store_true", help="tag test-<version> (not published)")
    parser.add_argument("--push", "-p", action="store_true", help="push the commit and the tag")
    parser.add_argument("--build", "-b", action="store_true", help="build dist/scDashBoard.exe with PyInstaller")
    parser.add_argument("--dry-run", "-d", action="store_true", help="show what would happen, change nothing")
    args = parser.parse_args(argv)

    if not (args.increment or args.minor or args.major or args.build):
        parser.print_help()
        return 2

    if args.increment or args.minor or args.major:
        kind = "minor" if args.minor else "major" if args.major else None
        try:
            release(kind, args.minor or args.major, args.test, args.push, args.dry_run, _git(REPO_ROOT), REPO_ROOT)
        except subprocess.CalledProcessError as exc:
            print(f"git failed: {' '.join(exc.cmd)}\n{exc.stderr or ''}", file=sys.stderr)
            return 1

    if args.build:
        command = [sys.executable, "-m", "PyInstaller", *pyinstaller_args(REPO_ROOT)]
        if args.dry_run:
            print("[dry run] would run:", " ".join(command))
            return 0
        return subprocess.run(command, cwd=REPO_ROOT).returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
