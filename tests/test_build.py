r"""Tests for tools/build.py (release flow, PyInstaller args), the workflow and the self-test.

Run from the project root:  .venv\Scripts\python.exe tests\test_build.py

git is a recording fake and every repo is a temp dir holding a copy of
src/version.py: nothing is committed, tagged or pushed for real.
"""

import ast
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import build  # noqa: E402
import gui  # noqa: E402
from build import pyinstaller_args, release  # noqa: E402
from versioning import read_fields  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


MUTATIONS = {"add", "commit", "tag", "push"}


class RecordingGit:
    def __init__(self, tags=("v0.1.0-aaa-quartz",), subjects=("Add updater",), head="bbb1234"):
        self.tags = list(tags)
        self.subjects = list(subjects)
        self.head = head
        self.calls = []

    @property
    def mutations(self):
        return [c for c in self.calls if c[0] in MUTATIONS]

    def __call__(self, args):
        self.calls.append(list(args))
        if args[0] == "describe":
            if not self.tags:
                raise subprocess.CalledProcessError(128, ["git", *args])
            return self.tags[-1] + "\n"
        if args[0] == "rev-list":
            return "tagcommit\n"
        if args[:2] == ["rev-parse", "--short"]:
            return self.head + "\n"
        if args[0] == "rev-parse":
            return "headcommit\n"
        if args[0] == "log":
            if args[-1] == "--pretty=format:%s":
                return "\n".join(self.subjects)
            return "\n".join(f"c{i:06d}: {s}" for i, s in enumerate(self.subjects))
        if args[0] in MUTATIONS:
            return ""
        raise AssertionError(f"unexpected git call {args}")


# A fixed version.py, not the repo's: the repo's moves with every release,
# and the expectations below are pinned to v0.1.0.
FIXED_VERSION = '''"""Version (test fixture)."""

MAJOR = 0
MINOR = 1
RELEASE = 0
MATURITY = "quartz"
PATCH = "1782d56"

VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    return VERSION


COMMIT_MESSAGES = []
'''


def temp_repo(parent, name):
    repo = Path(parent) / name
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "version.py").write_text(FIXED_VERSION, encoding="utf-8")
    return repo


# 1. PyInstaller arguments -------------------------------------------------------

args = pyinstaller_args(ROOT)
check("one windowed exe named scDashBoard",
      {"--onefile", "--windowed", "--noconfirm", "--clean"} <= set(args) and args[args.index("--name") + 1] == "scDashBoard")
check("template and icon bundled, gui.py last",
      f"{ROOT / 'src' / 'config.json.template'};." in args
      and f"{ROOT / 'src' / 'assets' / 'scDashBoard.ico'};assets" in args and args[-1] == str(ROOT / "src" / "gui.py"))
check("the web panel's page is bundled, and it is there", f"{ROOT / 'src' / 'web'};web" in args and (ROOT / "src" / "web" / "panel.html").is_file())
check("the icon file exists", (ROOT / "src" / "assets" / "scDashBoard.ico").is_file())


def search_paths(arguments):
    """Every folder given to PyInstaller's --paths (either form, ;-joined or repeated)."""
    found = []
    for index, argument in enumerate(arguments):
        if argument == "--paths" and index + 1 < len(arguments):
            value = arguments[index + 1]
        elif argument.startswith("--paths="):
            value = argument[len("--paths="):]
        else:
            continue
        found.extend(Path(part).resolve() for part in value.split(os.pathsep) if part)
    return found


# Plan 4: wxhud is never installed; like src it goes on PyInstaller's path.
paths = search_paths(args)
check("src and packages/wxhud/src are on PyInstaller's --paths",
      (ROOT / "src").resolve() in paths and (ROOT / "packages" / "wxhud" / "src").resolve() in paths,
      [str(path) for path in paths])

with tempfile.TemporaryDirectory() as tmp:
    # 2. automatic release bump, commit and tag, no push ------------------------
    repo = temp_repo(tmp, "auto")
    git = RecordingGit()
    version = release(None, None, test=False, push=False, dry_run=False, git=git, root=repo)
    text = (repo / "src" / "version.py").read_text(encoding="utf-8")
    check("auto release bump", version == "v0.1.1-bbb1234-quartz" and read_fields(text)["release"] == 1, version)
    check("commit messages since the tag written", '"c000000: Add updater"' in text)
    # Final review: the version commit names its file, so anything else the
    # owner had staged never rides along under "[chore] Increment version".
    check("chore commit of version.py only, and annotated tag, no push",
          ["add", "src/version.py"] in git.calls
          and ["commit", "-m", "[chore] Increment version to v0.1.1-bbb1234-quartz", "--", "src/version.py"] in git.calls
          and ["tag", "-a", "v0.1.1-bbb1234-quartz", "-m", "Version v0.1.1-bbb1234-quartz"] in git.calls
          and not any(c[0] == "push" for c in git.calls))

    # 3. --push pushes the commit and then the tag ----------------------------------
    git2 = RecordingGit()
    version2 = release(None, None, test=False, push=True, dry_run=False, git=git2, root=temp_repo(tmp, "push"))
    check("--push pushes the commit and the tag",
          [c for c in git2.calls if c[0] == "push"] == [["push"], ["push", "origin", version2]])

    # 4. dry run changes nothing -------------------------------------------------------
    repo3 = temp_repo(tmp, "dry")
    before = (repo3 / "src" / "version.py").read_text(encoding="utf-8")
    git3 = RecordingGit()
    version3 = release(None, None, test=False, push=True, dry_run=True, git=git3, root=repo3)
    check("dry run reports the version but changes nothing",
          version3 == "v0.1.1-bbb1234-quartz" and git3.mutations == []
          and (repo3 / "src" / "version.py").read_text(encoding="utf-8") == before)

    # 5. nothing to release --------------------------------------------------------
    check("only chore commits: nothing to release",
          release(None, None, False, False, False, RecordingGit(subjects=["[chore] x"]), temp_repo(tmp, "none")) is None)

    # 6. explicit minor bump with a new mineral and a test tag ------------------------
    git5 = RecordingGit(subjects=["[chore] x"])
    version5 = release("minor", "jade", test=True, push=False, dry_run=False, git=git5, root=temp_repo(tmp, "minor"))
    check("an explicit minor bump ignores the chore-only history",
          version5 == "v0.2.0-bbb1234-jade")
    check("a test release tags test-",
          any(c[:3] == ["tag", "-a", "test-v0.2.0-bbb1234-jade"] for c in git5.calls))

    # 7. first release ever (no tag): all history goes into the messages --------------
    git6 = RecordingGit(tags=[], subjects=["Initial", "Second"])
    version6 = release(None, None, False, False, False, git6, temp_repo(tmp, "first"))
    check("first release with no tag", version6 == "v0.1.1-bbb1234-quartz"
          and any(c[0] == "log" and "HEAD" in c and not any(".." in a for a in c) for c in git6.calls))

    # 7b. two releases in a row with a [chore] subject (final review, Critical 1)
    repo7 = temp_repo(tmp, "twice")
    release(None, None, False, False, False, RecordingGit(subjects=["Add feature X", "[chore] Update README"]), repo7)
    release(None, None, False, False, False,
            RecordingGit(tags=["v0.1.1-bbb1234-quartz"], subjects=["Add feature Y"], head="ccc5678"), repo7)
    twice = (repo7 / "src" / "version.py").read_text(encoding="utf-8")
    namespace = {}
    try:
        exec(compile(twice, "version.py", "exec"), namespace)
        twice_ok = namespace.get("VERSION") == "v0.1.2-ccc5678-quartz"
    except SyntaxError:
        twice_ok = False
    check("two releases in a row after a [chore] subject leave a valid version.py", twice_ok, twice)

    # 8. the self-test checks the bundle without any window ---------------------------
    out = Path(tmp) / "self-test.txt"
    # A module that the app loads only when it needs it is the one a build can miss
    # without anybody noticing: the self-test has to load them all, in a new process.
    left_out = subprocess.run([sys.executable, "-B", "-c", """
import sys
from pathlib import Path
root = Path(sys.argv[1])
folders = [root / "src", root / "packages" / "wxhud" / "src"]
sys.path[:0] = [str(folder) for folder in folders]
import gui
gui.self_test(sys.argv[2])
names = {".".join(path.relative_to(folder).with_suffix("").parts).removesuffix(".__init__")
         for folder, part in zip(folders, ("helpers", "wxhud")) for path in (folder / part).rglob("*.py")}
print(sorted(names - set(sys.modules) - {"wxhud.testing"}))
""", str(ROOT), str(Path(tmp) / "all.txt")], capture_output=True, text=True, encoding="utf-8")
    check("the self-test loads every module of the app and of wxhud", left_out.stdout.strip().splitlines()[-1:] == ["[]"],
          left_out.stdout[-300:] + left_out.stderr[-300:])
    # ... and the exe has what the imports lead to from gui.py, wherever they are, and nothing that
    # is only a name in a list: one that nobody imports stops the release at its self-test.
    folders = {"helpers": ROOT / "src", "wxhud": ROOT / "packages" / "wxhud" / "src"}

    def file_of(name):
        """The file of a module of ours, or None."""
        path = folders.get(name.split(".")[0], ROOT / "src").joinpath(*name.split("."))
        return next((file for file in (path / "__init__.py", path.with_suffix(".py")) if file.is_file()), None)

    reached, to_read = {"gui"}, ["gui"]
    while to_read:
        name = to_read.pop()
        file = file_of(name)
        package = name if file.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found = [one.name for one in node.names]
            elif isinstance(node, ast.ImportFrom):
                above = package.split(".")[:len(package.split(".")) - node.level + 1] if node.level else []
                base = ".".join([*above, *([node.module] if node.module else [])])
                found = [base, *(f"{base}.{one.name}" for one in node.names)]
            else:
                continue
            for one in found:
                for module in [one, *(one.rsplit(".", n)[0] for n in range(1, one.count(".") + 1))]:
                    if module not in reached and module and file_of(module):
                        reached.add(module)
                        to_read.append(module)
    ours = {".".join(path.relative_to(folder).with_suffix("").parts).removesuffix(".__init__") for part, folder in folders.items() for path in (folder / part).rglob("*.py")}
    check("every module is reached from gui.py by its imports, as the exe is made", ours - {"wxhud.testing"} <= reached, sorted(ours - {"wxhud.testing"} - reached))
    from helpers.core import config_utils, paths  # noqa: F401 - the first one keeps where its template is
    real = paths.resource_dir
    paths.resource_dir = lambda: Path(tmp)  # a build that has lost the page
    code = gui.self_test(out)
    paths.resource_dir = real
    check("the self-test misses the web panel's page", code == 1 and "bundled page missing" in out.read_text(encoding="utf-8"), out.read_text(encoding="utf-8"))
    code = gui.self_test(out)
    check("self-test writes ok and the version", code == 0
          and out.read_text(encoding="utf-8").strip() == f"ok {read_fields((ROOT / 'src' / 'version.py').read_text(encoding='utf-8')) and __import__('version').VERSION}",
          out.read_text(encoding="utf-8") if out.exists() else "no file")

# 9. the workflow -----------------------------------------------------------------------

workflow = (ROOT / ".github" / "workflows" / "build-on-tag.yml").read_text(encoding="utf-8")
check("workflow triggers on v and test tags", "'v*.*.*'" in workflow and "'test-*'" in workflow)
check("workflow builds through build.py", "python tools/build.py --build" in workflow)
# Final review: a manual run has a branch as ref_name; publishing and the
# cleanup must require a real v tag, or a "Release main" appears and an old
# real release is deleted.
V_TAG_GATE = "github.ref_type == 'tag' && startsWith(github.ref_name, 'v')"
check("workflow publishes only v tags", workflow.count(V_TAG_GATE) == 2
      and "startsWith(github.ref_name, 'test-') == false" not in workflow
      and "ncipollo/release-action" in workflow and "scDashBoard Release" in workflow)
check("workflow keeps the latest 3 releases", "tail -n +4" in workflow)
check("no Discord and no Docker", "discord" not in workflow.lower() and "docker" not in workflow.lower())
check("build.py has no Plumbum", "plumbum" not in (ROOT / "tools" / "build.py").read_text(encoding="utf-8").lower())
# 2026-12-26: `cryptography`, which signs the orders, was only there because another package
# brought it; when that one went, the exe built without a word and could not start.
import ast  # noqa: E402

PACKAGES = {"wx": "wxPython", "google": "protobuf", "grpc": "grpcio"}  # whose name to install is another one
OURS = {"helpers", "sc", "version", "gui", "wxhud"}
used = {}
for folder in ("src", "packages/wxhud/src"):
    for path in (ROOT / folder).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) and not node.level else []
            for top in {name.split(".")[0] for name in names} - OURS - set(sys.stdlib_module_names):
                used.setdefault(PACKAGES.get(top, top), path.name)
pinned = {line.split("==")[0] for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines() if "==" in line and not line.startswith("#")}
check("what the app uses of others is asked for by its name, and nothing else is", set(used) == pinned, (sorted(set(used) - pinned), sorted(pinned - set(used))))
check("PyInstaller is pinned for the build",
      any(line.lower().startswith("pyinstaller==")
          for line in (ROOT / "requirements-build.txt").read_text(encoding="utf-8").splitlines()))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
