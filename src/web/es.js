"use strict";
/* The page in Spanish, in a browser that is in Spanish. It changes the page's own words where they
   are drawn and touches nothing of panel.js; the game's texts (contracts, places, ships) stay. */
(() => {
  if (!/^es\b/i.test(navigator.language || "") || new URLSearchParams(location.search).get("lang") === "en") return;
  const SAYS = {
    Ship: "Nave", Pilot: "Piloto", Actions: "Mandos", Mission: "Misi\u00f3n", Mouse: "Rat\u00f3n", Hull: "Casco", Altitude: "Altura", "Over the sea": "Sobre el mar", Landed: "En tierra",
    Health: "Salud", Oxygen: "Ox\u00edgeno", Combat: "Combate", Travel: "Viaje", Spooling: "Cargando", Moving: "Moviendo", Lights: "Luces", Gear: "Tren",
    On: "Activo", Off: "Apagado", Down: "Abajo", Up: "Arriba", Hydrogen: "Hidr\u00f3geno", Quantum: "Cu\u00e1ntico", Decoys: "Se\u00f1uelos", Decoy: "Se\u00f1uelos", Noise: "Ruido",
    Power: "Energ\u00eda", Engines: "Motores", Shields: "Escudos", Weapons: "Armas", "Under way": "En marcha", Engage: "Iniciar", "Ask to land": "Pedir aterrizar",
    Docking: "Acoplar", Request: "Pedir", Decoupled: "Desacople", "G-safe": "Seguro G", Limiter: "Limitador", Doors: "Puertas", Locks: "Cerrojos",
    Open: "Abrir", Closed: "Cerradas", Locked: "Echados", Unlocked: "Quitados", Send: "Enviar", Helmet: "Casco", Flashlight: "Linterna", Visor: "Visera",
    Inventory: "Inventario", "On or off": "Cambiar", "Wipe it": "Limpiar", "In the hand": "En la mano", "On the belt": "En el cintur\u00f3n", Stored: "Guardado",
    Wave: "Saludar", Salute: "Firmes", Yes: "S\u00ed", No: "No", Come: "Ven", Wait: "Espera", Point: "Se\u00f1alar", Attention: "Atenci\u00f3n", Clap: "Aplaudir", Cheer: "Animar",
    Dance: "Bailar", Laugh: "Re\u00edr", Flex: "Fuerza", Taunt: "Burla", Bow: "Reverencia", Sit: "Sentarse", Seated: "Sentado", "On foot": "A pie",
    Air: "Aire", Breathable: "Respirable", "No helmet": "Sin casco", "No air": "Sin aire", Zone: "Zona", Armistice: "Armisticio", "Not safe": "Insegura",
    Crimes: "Delitos", None: "Ninguno", Food: "Comida", Drink: "Bebida", Heart: "Pulso", Outside: "Fuera", "Max health": "Salud m\u00e1x.",
    TARGETED: "APUNTADO", LOCKED: "FIJADO", MISSILE: "MISIL", "somebody has selected you": "te han seleccionado", "a missile is locking on you": "te est\u00e1n fijando un misil",
    incoming: "en camino", "No objective in sight": "Sin objetivo a la vista", "Time left ": "Quedan ", " (optional)": " (opcional)", "No mission": "Sin misi\u00f3n",
    "Track a contract in the mobiGlas and it shows here.": "Sigue un contrato en el mobiGlas y saldr\u00e1 aqu\u00ed.", Completed: "Completada", Failed: "Fallida",
    "Waiting for the game": "Esperando al juego", "Its telemetry is not there yet": "Todav\u00eda no hay telemetr\u00eda", "Connected, and nothing comes yet": "Conectado, sin datos todav\u00eda",
    "The game asks for its passphrase": "El juego pide su contrase\u00f1a", "scDashBoard has another one: open its STATUS tab": "scDashBoard tiene otra: abre su pesta\u00f1a STATUS",
    "Nobody is flying nor walking: a menu, or it is loading": "No est\u00e1s en partida: un men\u00fa, o est\u00e1 cargando", "Cannot reach the PC": "No llego al PC",
    "It comes back by itself: see that scDashBoard is open": "Vuelve solo: mira que scDashBoard siga abierto", "A capture is playing": "Se est\u00e1 viendo una grabaci\u00f3n",
    "Buttons are off in SETTINGS": "Los botones est\u00e1n apagados en SETTINGS", "Hold it to switch off": "Mant\u00e9n pulsado para apagar", REPLAY: "GRABACI\u00d3N",
    "Blocked by the game": "Bloqueado por el juego", "Too soon": "Demasiado seguido", "Not available now": "Ahora no se puede", "Not allowed": "No permitido",
    "Cannot be held": "No se puede mantener", "Off in the game": "Apagado en el juego", "Not connected": "Sin conexi\u00f3n", "No answer": "Sin respuesta",
    "Still waiting for the game": "Esperando al juego", "Lock mouse": "Bloquear rat\u00f3n", "Unlock mouse": "Soltar rat\u00f3n", "MOUSE LOCKED OUT": "RAT\u00d3N BLOQUEADO", "Alt+Shift+B, or touch here, to let it in": "Alt+Shift+B, o toca aqu\u00ed, para soltarlo", "The mouse can come in": "Rat\u00f3n libre",
    "Wrong code": "C\u00f3digo incorrecto",
    "My panel": "Mi panel", "Quantum fuel": "Combustible QT", Edit: "Editar", Place: "Lugar", "Arrives in": "Llegas en", "The whole group": "Todo el grupo", "My squad": "Mi grupo", "My squad, all of it": "Mi grupo, detalle",
    Width: "Ancho", Height: "Alto", "Take away": "Quitar", "In a ship": "En nave", "As at first": "Como al principio", "What goes here": "Qu\u00e9 pones aqu\u00ed", "The dim ones are on it already": "Los apagados ya los tienes puestos",
    "Touch a piece to change it, or a + to add one": "Toca una pieza para cambiarla, o un + para a\u00f1adir otra", "It does not fit there: make it smaller, or move another one": "Ah\u00ed no cabe: hazla m\u00e1s peque\u00f1a o mueve otra",
    "There is no room: move or take away what is beside it": "No hay sitio: mueve o quita lo de al lado", "It could not be kept: cannot reach the PC": "No se ha guardado: no llego al PC",
    Groups: "Grupos", Create: "Crear", "New group": "Grupo nuevo", Join: "Entrar", Leave: "Salir", Delete: "Borrar", "Delete it for all?": "\u00bfBorrarlo para todos?", "You are here": "Est\u00e1s aqu\u00ed",
    "For everybody": "General", Private: "Privado", Public: "P\u00fablico", Yours: "Tuyo", Orders: "\u00d3rdenes", Name: "Nombre", Password: "Contrase\u00f1a", "Who gets in": "Qui\u00e9n entra",
    "Touch to write": "Toca para escribir", Look: "Ver", Back: "Volver", "Create the group": "Crear el grupo", "It needs a name": "Le falta el nombre", "Looking for the groups": "Buscando los grupos",
    "Give the name and the password to your people: they join from their own Groups. Six characters at least.": "Pasa el nombre y la contrase\u00f1a a los tuyos: entran desde sus Grupos. M\u00ednimo seis caracteres.",
    "Anybody with the connection sees it and gets in.": "Lo ve y entra cualquiera que tenga la conexi\u00f3n.", "It is a group for orders: join it in the window of scDashBoard": "Es un grupo de \u00f3rdenes: entra desde la ventana de scDashBoard",
    "one thing at a time": "De una en una: espera un momento", "type its password": "Escribe su contrase\u00f1a", "the name needs 1 to 32 characters": "El nombre necesita de 1 a 32 caracteres", "that name is taken": "Ese nombre ya est\u00e1 cogido",
    "a private group's password needs at least 6 characters": "La contrase\u00f1a necesita seis caracteres o m\u00e1s", "there are too many groups; try later": "Hay demasiados grupos; prueba luego", "that group no longer exists": "Ese grupo ya no existe",
    "wrong password": "Contrase\u00f1a incorrecta", "only its creator can delete it": "Solo puede borrarlo quien lo cre\u00f3", "too many wrong passwords: wait a minute": "Demasiados intentos: espera un minuto", "the server cannot be reached": "No se llega al servidor",
    "the server refused the request": "El servidor no lo ha aceptado", "this server has no groups": "Este servidor no tiene grupos", "no connection yet: use PASTE CONNECTION in SETTINGS > GROUP (REALTIME)": "Falta la conexi\u00f3n: p\u00e9gala en SETTINGS con PASTE CONNECTION",
    Flight: "Vuelo", Mode: "Modo", Operator: "Operador", Heading: "Rumbo", Climb: "Ascenso", "Air density": "Densidad aire", "Quantum navigation": "Navegaci\u00f3n cu\u00e1ntica", Scanning: "Escaneo",
    "Shields, off": "Escudos apagados", "Warning lights": "Luces de aviso", Targeted: "Apuntado", Proximity: "Proximidad", Hit: "Impacto", Missile: "Misil", Systems: "Sistemas", Sensors: "Sensores", "Life support": "Soporte vital",
    "Flight aids": "Ayudas de vuelo", Coupled: "Acoplado", Gravity: "Gravedad", Wind: "Viento", Stability: "Estabilidad", Landing: "Aterrizaje", Guns: "Armas", Ready: "Listo",
    Spool: "Carga", Aligned: "Alineado", Aligning: "Alineando", "Cooling down": "Enfriando", Fuel: "Combustible", Left: "Faltan", Law: "Ley", "Place and law": "Lugar y ley",
    "Game and server": "Juego y servidor", Server: "Servidor", "Server FPS": "FPS servidor", Frame: "Fotograma", "Video memory": "Memoria v\u00eddeo", "Body and air": "Cuerpo y aire", Body: "Cuerpo", Pressure: "Presi\u00f3n", Radiation: "Radiaci\u00f3n",
    "Drawing of the pilot": "Dibujo del piloto", Map: "Mapa", Contract: "Contrato", "No planet to show yet": "Todav\u00eda no hay planeta que ense\u00f1ar", Contracts: "Contratos", "Nobody in the game": "Nadie en el juego", "A menu, or it is loading": "Un men\u00fa, o est\u00e1 cargando",
    Simulate: "Simular", Warnings: "Avisos", Organize: "Organizar", Names: "Nombres", Done: "Listo", Save: "Guardar", Space: "Espacio", All: "Todos", Speed: "Velocidad", Boost: "Impulso", Thrusters: "Propulsores", Coolers: "Refrigeraci\u00f3n", "Quantum drive": "Motor cu\u00e1ntico",
    Fighters: "Caza", FPS: "FPS", Capitals: "Capitales", Bombers: "Bombarderos", Support: "Apoyo", Medics: "M\u00e9dicos", Cargo: "Carga", Reserve: "Reserva",
    "Touch the one that you want to name": "Toca abajo el que quieras nombrar", "Nobody else here": "No hay nadie m\u00e1s aqu\u00ed", "No squad": "Sin grupo", You: "T\u00fa", "Touch the pilots first, and then the squad": "Toca primero los pilotos y despu\u00e9s el grupo",
    "Only who created the group can do it": "Solo puede hacerlo quien cre\u00f3 el grupo",
    Group: "Grupo", Everyone: "Todos", Flying: "Volando", "Missile incoming": "Misil en camino", Disabled: "Inutilizada", "In a jump": "En salto", "In a jump gate": "En un punto de salto",
    "At the menu": "En el men\u00fa", Loading: "Cargando", Gunner: "Artillero", Crew: "Tripulaci\u00f3n", "Another server": "Otro servidor", "No group": "Sin grupo",
    "Touch Groups to join one or make yours.": "Toca Grupos para entrar en uno o crear el tuyo.", Connecting: "Conectando", "The group's server has not answered yet.": "El servidor del grupo todav\u00eda no ha contestado.",
    "No connection": "Sin conexi\u00f3n", "The group's server cannot be reached. It is tried again by itself.": "No se llega al servidor del grupo. Lo vuelve a intentar solo.",
    "% Hull": "% casco", "% Health": "% salud", Rename: "Cambiar nombre", "Your squad": "Tu grupo", "In detail": "En detalle", Technical: "T\u00e9cnico", Doing: "Estado", Heard: "O\u00eddo hace", Game: "Juego", "Locate me": "Local\u00edzame", "There you are": "Aqu\u00ed est\u00e1s", "you are not in the game": "No est\u00e1s en partida", "it is off in SETTINGS: Find me with /showlocation": "Est\u00e1 apagado en SETTINGS: Find me with /showlocation", "the game is not open": "El juego no est\u00e1 abierto",
    "the game has not answered: is its chat on?": "El juego no ha contestado: \u00bftienes el chat a la vista?", "the game's window did not come to the front": "No he podido poner el juego delante", "let go of the keys, and touch it again": "Suelta las teclas y vuelve a tocarlo", "wait a moment": "Espera un momento", "No crimes": "Sin delitos", "Meet there": "Quedar ah\u00ed", Write: "Escribirle", Close: "Cerrar", To: "Al grupo", "Write to the group": "Escribe al grupo", "Nobody has said anything yet": "Nadie ha dicho nada todav\u00eda",
    "Not sent:": "Sin enviar:", "Out of the group": "Fuera del grupo", "the group has changed": "Has cambiado de grupo: no se ha enviado", "not connected to the group": "Sin conexi\u00f3n con el grupo", "the group is switched off": "El grupo est\u00e1 apagado", "nobody would read it": "No lo leer\u00eda nadie",
    "nobody knows where that is": "No se sabe d\u00f3nde est\u00e1", "only in a group": "Solo dentro de un grupo", 
    "Nobody else": "Nadie m\u00e1s", "Whoever joins this group shows here.": "Quien entre en este grupo saldr\u00e1 aqu\u00ed.",
  };
  const FORMS = [
    [/^Arriving at (.+) in$/, "Llegas a $1 en"], [/^Aligning with (.+)$/, "Alineando con $1"], [/^the destination$/, "el destino"],
    [/^(\S+) (Gm|km) left$/, (_, n, unit) => `Faltan ${number(n)} ${unit}`], [/^Down (\S+) m\/s$/, (_, n) => `Baja ${number(n)} m/s`], [/^Up (\S+) m\/s$/, (_, n) => `Sube ${number(n)} m/s`],
    [/^Hull (.+)$/, "Casco $1"], [/^Boost (.+)$/, "Impulso $1"], [/^Contract (.+)$/, "Contrato, a $1"], [/^(\w+), spooling$/, "$1, cargando"], [/^Health (.+)$/, "Salud $1"], [/^Oxygen (.+)$/, "Ox\u00edgeno $1"], [/^Max (.+)$/, "M\u00e1x. $1"], [/^Wanted, (\d+)$/, "Buscado, $1"],
    [/^(\d+) of (\d+) on your server$/, "$1 de $2 en tu servidor"], [/^Squad (\d)$/, "Grupo $1"], [/^(\d+) pilots$/, "$1 pilotos"], [/^1 pilot$/, "1 piloto"], [/^(\d+) of (\d+)$/, "$1 de $2"], [/^(\d+) accepted$/, "$1 aceptadas"],
    [/^([^:]{1,14}): (.+)$/, (all, what, why) => SAYS[what] && SAYS[why] ? `${SAYS[what]}: ${SAYS[why]}` : all],
  ];
  const number = text => text.replace(/[.,]/g, mark => mark === "." ? "," : ".");
  const GAME = "#place, #shard, #giver, #contract .title span, #contract .text, #contract .list span, #contract .others b, #contract .others span, .pilot b, .pilot .where, .person span, .line b, .line .ship, .given, .contract .title span, .contract .list span, .contract .others b, .contract .others span";
  function translate(text, parent) {
    if (parent && parent.closest(GAME) && !(text in { " (optional)": 1, "No objective in sight": 1 }) && !/^\d+ accepted$/.test(text)) return text;
    if (parent && parent.id === "group-name" && !["Group", "Groups", "New group", "Everyone"].includes(text)) return text;
    if (text === "Down" && parent?.closest(".doing, .line, .card-top, .row")) return "Ca\u00eddo";
    if (parent && (parent.id === "second-figure" || parent.classList.contains("bit-figure"))) return number(text);
    if (parent?.closest(".mine-second b, .row em, .card-where em, .dials, .rows b") && /^-?[\d.,]+( \S+)?$/.test(text)) return number(text);
    if ((text === "On" || text === "Off") && (/^(Helmet|Casco)/.test(parent?.closest(".key b")?.textContent) || /^(Helmet|Casco)$/.test(parent?.previousElementSibling?.textContent))) return text === "On" ? "Puesto" : "Quitado";
    if (Object.hasOwn(SAYS, text)) return SAYS[text];
    for (const [form, to] of FORMS) if (form.test(text)) return text.replace(form, to).replace("the destination", "el destino");
    return text;
  }
  const done = new WeakMap();  // what was written in each: an element that is put in and filled is told twice, and a figure's point would go and come back
  function change(node) {
    const now = node.data;
    if (done.get(node) === now) return;
    const then = translate(now, node.parentElement);
    if (then !== now) node.data = then;
    done.set(node, then);
  }
  const watch = new MutationObserver(all => {
    for (const one of all) {
      if (one.type === "characterData") change(one.target);
      for (const added of one.addedNodes) texts(added);
    }
    watch.takeRecords();  // what we have just written is not looked at again
  });
  function texts(root) {
    if (root.nodeType === Node.TEXT_NODE) { change(root); return; }
    if (root.nodeType !== Node.ELEMENT_NODE || root.tagName === "SCRIPT") return;
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const found = [];
    while (walk.nextNode()) if (walk.currentNode.parentElement.tagName !== "SCRIPT") found.push(walk.currentNode);
    found.forEach(change);
  }
  document.documentElement.lang = "es";
  for (const field of document.querySelectorAll("[placeholder]")) field.placeholder = SAYS[field.placeholder] || field.placeholder;
  texts(document.body);
  watch.observe(document.body, { childList: true, characterData: true, subtree: true });
})();
