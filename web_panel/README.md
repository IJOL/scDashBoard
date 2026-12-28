# Web panel

A touch panel for a phone, a tablet, a Xeneon Edge or any other display. It is a web page: the
devices open it over the home Wi-Fi and install nothing.

It stands on its own. It changes no file of the app, the app does not use it, and it can run beside
it. From the repository it takes only the schema in `src/sc/game/telemetry/v1`.

## What it shows

| Page | In a ship | On foot |
| --- | --- | --- |
| Nave / Piloto | Hull %, height over the ground, SCM or NAV, lights, gear, fuel, countermeasures; in a jump, the time and the distance left | Health, oxygen, air, armistice, crimes, food, drink, heart rate, outside temperature |
| Mandos | The ship's buttons. Power, engines, shields and weapons are switched off only by holding | Helmet, flashlight, visor, inventory and 16 emotes |
| Misión | The tracked objective, the list of objectives and the other accepted contracts | The same |

Targeted, locked and missile incoming take the whole screen: amber, steady red, blinking red.

## Run it

1. In the game's options, turn on Game Telemetry and Game Telemetry Actions.
2. Save the Game Telemetry Passphrase in `web_panel/contrasena.txt`. Git ignores that file.
3. `panel.bat` starts it and prints the address for the phone.
4. `panel_edge.bat` opens it on the Edge, or `panel_other_screen.bat` on the display you choose.

It uses the project's `.venv` when there is one. It needs only `grpcio` and `protobuf`.

A `config.json` beside it changes the defaults, which are in `puente.py`. The usual ones:

```json
{"carpeta_juego": "C:\\Program Files\\Roberts Space Industries\\StarCitizen\\LIVE", "abrir_en_red_local": true}
```

`abrir_en_red_local` is **off** by default: only this PC can open the panel. When it is on, every
device in the home network can see it and press its buttons, with no password.

## Without the game

    py simulador.py
    py puente.py --simulador

## Files

| File | What it does |
| --- | --- |
| `puente.py`, `sc_api.py` | Read the telemetry, serve the page, send the actions |
| `registro.py`, `casco.py`, `misiones.py` | What only `Game.log` says: the helmet, and every accepted contract with its objectives |
| `ventana_edge.py` | Full screen without taking the game's focus, and the mouse lock (Ctrl+Alt+B) |
| `web/dz.html` | The page, built. Do not edit it |
| `source/` | The page's source; `py source\build.py` builds it |
| `mockups/groups.html` | How groups could work. Invented people, connected to nothing |

## To know before relying on it

- It has been used in the game by one player, on one PC. The jump, the contract page and the ship's
  buttons have been tried mostly with the simulator and with logs.
- `Game.log` is not an interface that CIG offers to tools. Only the player's own data is read from it.
- One press is one action. Eject, emergency exit and self-destruct are refused.
- The names in the code and many comments are in Spanish, and so is the page.
- The typeface is Saira Extra Condensed, SIL Open Font License 1.1 (`source/fonts/OFL.txt`). The ship
  is drawn for this panel: it is no ship of the game.
