"""The web panel's scripts, for the checks that look at how they are written (src/web)."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "web"
IMPORT = re.compile(r"""(?:^|[;}\n])\s*(?:import|export)\b[^;"']*?["'](\.{1,2}/[^"']+)["']""")


def files() -> dict:
    """{its path in src/web: its text} of each script of ours: neither lit-html nor the Spanish."""
    return {path.relative_to(WEB).as_posix(): path.read_text(encoding="utf-8") for path in sorted(WEB.rglob("*.js")) if "vendor" not in path.parts and path.name != "es.js"}


def imports(path) -> set:
    """The files that one takes something from."""
    return {(path.parent / name).resolve() for name in IMPORT.findall(path.read_text(encoding="utf-8"))}


def templates(source) -> list:
    """What each html`...` says, with a \\0 for each ${...}; the ones that are inside another first."""
    out = []

    def regex(at):
        inside = False
        while source[at := at + 1] != "/" or inside:
            inside = source[at] == "[" or inside and source[at] != "]"
            at += source[at] == "\\"
        return at + 1

    def code(at, inside):
        """Past the JavaScript that begins there: to the } that ends it, when it is `inside` a text."""
        depth, before = 0, "("
        while at < len(source):
            char = source[at]
            if char in "\"'":
                while source[at := at + 1] != char:
                    at += source[at] == "\\"
                at += 1
            elif char == "`":
                at = text(at + 1, source.endswith("html", 0, at))
            elif source.startswith(("//", "/*"), at):
                at = source.index("\n" if source[at + 1] == "/" else "*/", at) + 2 - (source[at + 1] == "/")
                continue
            elif char == "/" and before in "(,=:[!&|?{};>+":
                at = regex(at)
            elif char == "}" and inside and not depth:
                return at + 1
            else:
                depth += (char == "{") - (char == "}")
                at += 1
            before = char if not char.isspace() else before
        return at

    def text(at, html):
        said = ""
        while source[at] != "`":
            if source.startswith("${", at):
                said, at = said + "\0", code(at + 2, True)
            else:
                many = 1 + (source[at] == "\\")
                said, at = said + source[at:at + many], at + many
        if html:
            out.append(said)
        return at + 1

    code(0, False)
    return out
