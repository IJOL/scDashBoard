r"""The web panel's page (src/web): what it presses, reads and says.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_page.py

Plan 2026-12-28-web-panel-1, Task 4. It reads the files; no browser and no server.
"""

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "web"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools" / "dev"))
sys.path.insert(0, str(ROOT / "tests"))

import web_source  # noqa: E402
from web_panel import STATES  # noqa: E402

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        failures.append(name)


html, css, es_js = ((WEB / name).read_text(encoding="utf-8") for name in ("panel.html", "panel.css", "es.js"))
scripts = web_source.files()
js = "\n".join(scripts.values())

# --- what it presses
from helpers.web.buttons import ACTIONS  # noqa: E402

pressed = set(re.findall(r'"((?:v|emote)_\w+|toggleEquipHelmet|toggle_flashlight|visor_wipe|pc_pit_inventory)"', js))
check("every action of the page is one that the server takes", pressed <= ACTIONS, pressed - ACTIONS)
check("... and every one that it takes has its button", ACTIONS <= pressed, ACTIONS - pressed)
from helpers.atlas.build import DRAWINGS  # noqa: E402

icon_names = set(re.findall(r"^  (\w+): svg`", scripts["parts/icon.js"], re.M))
asked = set(re.findall(r'"(\w+)"', re.search(r"const BUTTONS = \[(.*?)\]", scripts["parts/drawings.js"])[1])) | {f"body/{piece}" for piece in re.findall(r'"(\w+)"', re.search(r"const PIECES = \[(.*?)\]", scripts["parts/drawings.js"])[1])}
check("every drawing that it asks of the game is one that the app knows", asked == set(DRAWINGS), asked ^ set(DRAWINGS))
check("... and gutiforall's is there for each one, until it comes", icon_names - {"visor"} == {name for name in DRAWINGS if "/" not in name}, icon_names)
check("every button's icon is there", set(re.findall(r'^  \["(\w+)", "', scripts["parts/key.js"], re.M)) <= icon_names)

# --- what it says of what it reads (that it reads nothing else, tests/test_web_pages.py sees)
more = STATES["ship"]["more"]
for name, words in (("SYSTEMS", more["systems"]), ("LIGHTS", more["lights"]), ("AIDS", more["aids"])):
    said = set(re.findall(r"(\w+): \"", re.search(rf"const {name} = {{(.*?)}};", scripts["facts/words.js"])[1]))
    check(f"it has a word for each of the ship's {name.lower()}", said == {one[0] for one in words}, said ^ {one[0] for one in words})
check("every state has them all", all(set(one["more"]) == set(more) for one in STATES.values()))
keys = set(re.findall(r'^  \["\w*", "[^"]+", "\w*", "(\w+)"', scripts["parts/key.js"], re.M)) - {"scm", "nav", "helmet"}
check("each button's own switch exists", keys and keys <= set(STATES["ship"]["ship"]["on"]), keys - set(STATES["ship"]["ship"]["on"]))

# --- the group on a monitor (pages/board.js)
squads = re.search(r"const COLOURS = \[(.*?)\]", scripts["facts/group.js"])[1]
check("a colour for each squad and for who is in none", len(re.findall(r'"#[0-9a-f]{6}"', squads)) == 7, squads)
from helpers.overlay.panel import PVE, PVP  # noqa: E402
check("its two modes are the overlay's", set(re.findall(r'\["(\w+)", "PV[EP]"\]', scripts["pages/board.js"])) == {PVE, PVP})
server_py = (ROOT / "src" / "helpers" / "web" / "server.py").read_text(encoding="utf-8")
asked = set(re.findall(r'\b(?:tell|ask|send)\("(\w+)"', js))
check("what it asks for, the server has", asked == {"press", "wing", "groups", "say", "meet", "mode", "locate", "spots", "places", "layout", "mouse"} and all(f'path == "/{one}"' in server_py for one in asked), asked)
check("the PC is talked to, and what is kept is asked for, in one place each", [name for name, text in scripts.items() if "fetch(" in text] == ["lib/pc.js"] and [name for name, text in scripts.items() if "Storage" in text] == ["lib/keep.js"])

# --- the server where one is, by one's name, whatever the size (user, 2026-12-29)
check("every state has it, with no group too", all(one["group"]["shard"] == "euw1b-230" for one in STATES.values()) and STATES["ship"]["group"]["state"] == "off")
check("... and it is not translated", "#shard" in re.search(r'const GAME = "(.*?)"', es_js)[1].split(", "))

# --- what the corner and the wait say can be read
for shape in ("tall", "wide"):
    wedge = re.search(rf"\.{shape} #main \.wedge {{ right:0; top:0; width:(\d+)px; height:(\d+)px; clip-path:polygon\(0 0,100% 0,100% 100%\)", css)
    who = re.search(rf"\.{shape} \.who {{ right:(\d+)px; top:(\d+)px; background-position:right -(\d+)px top -(\d+)px; background-size:(\d+)px (\d+)px", css)
    check(f"{shape}: the letters change their colour where the wedge ends", wedge and who and who.groups() == (who[1], who[2], who[1], who[2], *wedge.groups()), (wedge, who))
check("with the buttons at the left, the wait is beside them", re.search(r"\.wide #menu {[^}]*width:(\d+)px", css)[1] == re.search(r"\.wide #waiting { left:(\d+)px", css)[1])

# --- the ship is one's own, or none
check("no other ship stands in for one that has no drawing", "<img" not in html and not re.search(r"<img\b|\bcraft\b", js) and "craft" not in css and not list(WEB.glob("*.webp")))

# --- the styles
rules = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
named_colours = re.findall(r"(--[\w-]+):(#[0-9a-f]{3,8});", re.search(r":root \{(.*?)\}", rules, re.S)[1])
body_of = re.sub(r":root \{.*?\}", "", rules, count=1, flags=re.S)
again = {code for code in re.findall(r"(?<![\w-])#(?:[0-9a-f]{3}){1,2}\b", body_of) if body_of.count(code) > 2} - {"#fff", "#000"}
check("a colour that is used here and there has a name", not again, again)
check("... and is written nowhere else", not [code for name, code in named_colours if name not in ("--accent", "--ground", "--off-text", "--piece") and re.search(rf"{code}\b", body_of)])
check("each name of the styles is one that there is", set(re.findall(r"var\((--[\w-]+)", rules)) <= set(re.findall(r"(--[\w-]+):", rules)) | {"--sign", "--squad", "--n"}, set(re.findall(r"var\((--[\w-]+)", rules)) - set(re.findall(r"(--[\w-]+):", rules)))
said_by_the_app = {"failed", "passed", "is-contract", "is-meet", "is-saved", "is-me", "is-pilot"}  # an objective's state, and what a mark of the map is
styled = {name for selector in re.findall(r"([^{}]+)\{", rules) if not selector.strip().startswith("@") for name in re.findall(r"[.#]([a-zA-Z][\w-]*)", selector)}
unused = {name for name in styled - said_by_the_app if not re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", html + js)}
check("nothing is styled that is not in the page", not unused, unused)

# --- one's own shields, on every shape of the page
check("the first page has them round the ship", 'ring("around")' in scripts["pages/first.js"] and all(f".{one} #around {{" in css for one in ("bar", "wide", "tall")))
check("a layout kept with the drawing alone has them too", 'kind === "ship" ? "shields" : kind' in scripts["pages/layouts.js"] and not re.search(r"^  ship: ", scripts["parts/pieces.js"], re.M))
check("a side that is gone is seen under a warning too", "body.alarm .ring>svg .gone" in css and re.search(r"^\.ring>svg \.gone \{ stroke-dasharray", css, re.M) is not None)

check("one that the game does not draw is a plain mark, which says that it is one", "drawn || PLAIN" in scripts["parts/ring.js"] and 'drawn ? "ring" : "ring plain"' in scripts["parts/ring.js"] and ".plain .hulk" in css)
# --- what it says, and to whom
everything = html + css + js.replace("http://www.w3.org/2000/svg", "")  # the name of what a drawing is written in: nothing is asked of it
check("nothing from elsewhere", not re.search(r"https?://|//cdn|@import", everything))
check("LOCATIONS asks whether one is sure for one spot, and not for the next", "sure === one.id" in scripts["pages/locations.js"] and "sure ?" not in scripts["pages/locations.js"])
check("what the sharing and the turns say is in Spanish too", all(words in es_js for words in ("The others see its old name: ", "The others still see it: ", "Not there: you typed ", "Too near a pole to tell how ", "Let go of Alt and Shift", "Windows did not let it", "the server does not take this key: copy the new connection")))
check("the browser offers no translation over it", all('translate="no"' in page and 'content="notranslate"' in page for page in (html, (WEB / "enter.html").read_text(encoding="utf-8"))))
sign = re.search(r'<button id="mouse-sign">(.*?)</button>', html)
check("the locked mouse says how it is let in, outside the stage that is scaled", sign is not None and "Alt+Shift+B" in sign.group(1) and html.index("mouse-sign") > html.index('id="waiting"') and "body.mouse-out #mouse-sign" in css)
check("no handler inside the HTML", not re.search(r"<[^>]*\son\w+=", html))
check("no Spanish", not re.search(r"[\u00e1\u00e9\u00ed\u00f3\u00fa\u00f1\u00bf\u00a1]|\b(casco|mandos|nave|mision|conexion|puesto|misil|fijado|apuntado|raton|tren|luces)\b", everything, re.I))
check("nothing is ever read as HTML: what comes from the game and from others is only text", not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|unsafeHTML|unsafeSVG|document\.write|\bstatic\.js", js))
for words in ("TARGETED", "somebody has selected you", "LOCKED", "a missile is locking on you", "MISSILE", "incoming", "Waiting for the game",
              "The game asks for its passphrase", "Cannot reach the PC", "Buttons are off in SETTINGS", "Alt+Shift+B", "REPLAY", "Altitude", "Oxygen", "Hull", "Health"):
    check(f"it says: {words}", words in everything)

# --- its files
named = {name.removeprefix("files/") for name in re.findall(r'(?:src|href)="([^"]+)"', html) if not name.startswith("data:")}
check("the page has one script of ours, and the Spanish after it", re.findall(r"<script[^>]*>", html) == [f'<script type="module" src="files/{name}.js">' for name in ("main", "es")], re.findall(r"<script[^>]*>", html))
named |= set(re.findall(r'url\("([^"]+)"\)', css))
check("every file that it names is there", len(named) == 6 and all((WEB / name).is_file() for name in named), sorted(named))
reached, coming = set(), [WEB / "main.js"]
while coming:
    one = coming.pop()
    if one not in reached:
        reached.add(one)
        coming += web_source.imports(one) if one.is_file() else ()
check("every file that a script takes something from is there", all(one.is_file() for one in reached), [str(one) for one in reached if not one.is_file()])
ours = {WEB / name for name in web_source.files()} | set((WEB / "vendor").rglob("*.js"))
check("... and every script is taken by some other", ours <= reached, sorted(one.relative_to(WEB).as_posix() for one in ours - reached))
check("they share nothing through the window, but what the pictures and the Spanish need", set(re.findall(r"\bwindow\.(\w+)", js)) <= {"show", "STILL", "translated"}, set(re.findall(r"\bwindow\.(\w+)", js)))

# --- lit-html is the one that was published, untouched: 3.3.3, of npm
LIT = {"LICENSE": "2b66f9390afde29edfe4314daff93f01fb182e1178053e228120178987e5db75", "lit-html.js": "b878e7f95dec8a9b6e9b217faca6b6a11bad82ebc44c0caa77419ed83edd81f2",
       "directive.js": "3344c4f41c69cd0701d3937e8f9ef90bd845614bf6456d0b8314b7c51d415b9d", "directive-helpers.js": "f7fb1154b8f72ed2cc08b05eaeed71c99270e9ad2d48620ed24688a1af4c2b62",
       "directives/class-map.js": "3b5db19e9f8b2a974ea3a4685184bd02cdd38809e4f105ce06253da0c1092a4f", "directives/repeat.js": "083140026ecd8665fedd15b17769f9d516252a9f1502f1e91e6967686ee82626",
       "directives/style-map.js": "3a7a07effa80f3fb042179863ed830c1cce23bbd4741a46d2ea3df61219c785e"}
there = {path.relative_to(WEB / "vendor" / "lit").as_posix(): hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in (WEB / "vendor" / "lit").rglob("*") if path.is_file()}
check("lit-html is the one that was published, with its licence", there == LIT, {name for name in {*there, *LIT} if there.get(name) != LIT.get(name)})

# --- the Spanish is put over whole texts: a phrase in pieces would stay in English
pieces = [text.replace("\0", "${}") for source in web_source.files().values() for one in web_source.templates(source) for text in re.findall(r">([^<>]*)<", f">{re.sub(chr(92) * 2 + 'u[0-9a-f]{4}', '', one)}<") if "\0" in text and re.search(r"[A-Za-z0-9]", text)]
check("no phrase is cut in a template", not pieces, pieces)
check("... which would be seen", web_source.templates("x = html`<b>Hull ${`${n} %`} ${on ? html`<i>a ${b}</i>` : \"}\"}</b>`") == ["<i>a \0</i>", "<b>Hull \0 \0</b>"], web_source.templates("x = html`<b>Hull ${`${n} %`} ${on ? html`<i>a ${b}</i>` : \"}\"}</b>`"))
check("the typeface's licence goes with it", (WEB / "fonts" / "OFL.txt").is_file())

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
