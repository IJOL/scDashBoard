"use strict";
/* The page in Spanish, in a browser that is in Spanish. It changes the page's own words where they
   are drawn and touches nothing of the other files; the game's texts (contracts, places, ships) stay. */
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
    "the game has not answered: is its chat on?": "El juego no ha contestado: \u00bftienes el chat a la vista?", "the game's window did not come to the front": "No he podido poner el juego delante", "the game was not in front: touch it again": "El juego no estaba delante. Ya lo est\u00e1: toca otra vez", "let go of the keys, and touch it again": "Suelta las teclas y vuelve a tocarlo", "wait a moment": "Espera un momento", "No crimes": "Sin delitos", "Meet there": "Quedar ah\u00ed", Write: "Escribirle", Close: "Cerrar", To: "Al grupo", "Write to the group": "Escribe al grupo", "Nobody has said anything yet": "Nadie ha dicho nada todav\u00eda",
    "Not sent:": "Sin enviar:", "Out of the group": "Fuera del grupo", "the group has changed": "Has cambiado de grupo: no se ha enviado", "not connected to the group": "Sin conexi\u00f3n con el grupo", "the group is switched off": "El grupo est\u00e1 apagado", "nobody would read it": "No lo leer\u00eda nadie",
    "nobody knows where that is": "No se sabe d\u00f3nde est\u00e1", "only in a group": "Solo dentro de un grupo", 
    "Nobody else": "Nadie m\u00e1s", "Whoever joins this group shows here.": "Quien entre en este grupo saldr\u00e1 aqu\u00ed.",
    // LOCATIONS
    Locations: "Localizaciones", "Save this location": "Guardar aqu\u00ed", "Update position": "Actualizar posici\u00f3n", "Where to?": "\u00bfAd\u00f3nde vamos?", "No location saved": "Nada guardado todav\u00eda",
    "Touch one of the list and the arrow takes you there.": "Toca una de la lista y la flecha te lleva.", "Save where you are, and the arrow brings you back whenever you want.": "Guarda donde est\u00e1s y la flecha te traer\u00e1 de vuelta cuando quieras.",
    "Touch Update position to know how far it is": "Toca Actualizar posici\u00f3n para saber a cu\u00e1nto est\u00e1", "Touch Update position: it has been a long way": "Toca Actualizar posici\u00f3n: llevas mucho sin hacerlo", "Old figure: touch Update position": "Dato viejo: toca Actualizar posici\u00f3n", "You have arrived": "Has llegado", HERE: "AQU\u00cd",
    "Straight on": "Todo recto", "No arrow on this planet yet": "A\u00fan no hay flecha en este planeta", "Get the arrow on this planet": "Activar la flecha en este planeta", "Take me there": "Ll\u00e9vame", "Stop following": "Dejar de seguir",
    Rename: "Cambiar nombre", "Delete it?": "\u00bfBorrar?", "The way back": "Localizaci\u00f3n: flecha y distancia",
    "Where were you when you saved or updated? Touch it, and there will be an arrow on this planet.": "\u00bfEn cu\u00e1l de estos sitios estabas al guardar o actualizar? T\u00f3calo y habr\u00e1 flecha en este planeta.",
    "Not made exact at the right place?": "\u00bfSe ha afinado con otro sitio?", "It was made exact by itself, with the place that the game says. If you had landed at another, touch it.": "Se ha afinado sola con el sitio que dice el juego. Si estabas aterrizado en otro, t\u00f3calo.",
    "Make the arrow exact here": "Afinar la flecha aqu\u00ed", "On this planet the arrow may be up to 3 km off. If you had landed at one of these when you updated, touch it and it will be exact.": "En este planeta la flecha puede fallar hasta 3 km. Si estabas aterrizado en uno de estos sitios al actualizar, t\u00f3calo y ser\u00e1 exacta.",
    "Land at a place with a name, touch Update position, and look here again.": "Aterriza en un sitio con nombre, toca Actualizar posici\u00f3n y vuelve aqu\u00ed.",
    "Asking the game\u2026": "Preguntando al juego\u2026", "No answer: type /showlocation": "El juego no contesta: escribe /showlocation en el chat", "Off in SETTINGS: Find me with /showlocation": "Apagado en SETTINGS: Find me with /showlocation", "The arrow works on this planet now": "Ya hay flecha en este planeta",
    "You are in space, far from everything": "Est\u00e1s en el espacio, lejos de todo", "Not saved: only on a planet or a moon": "No guardado: solo en un planeta o luna", "Not saved: the game's places are not read yet": "No guardado: a\u00fan se est\u00e1n leyendo los sitios del juego", "Ask the game where you are first": "Primero toca Actualizar posici\u00f3n",
    "Outpost": "Puesto", "Camp": "Campamento", "Homes": "Viviendas", "Outlaw cache": "Escondite de forajidos", "Security post": "Puesto de seguridad",
    "Survey site": "Zona de prospecci\u00f3n", "Science site": "Centro cient\u00edfico", "Construction site": "Obra", "Compound": "Complejo", "Farm": "Granja",
    "Comms site": "Comunicaciones", "Site": "Lugar", "Depot": "Dep\u00f3sito", "Moisture farm": "Granja de humedad", "Landing zone": "Zona de aterrizaje",
    "Saved by you": "Guardado por ti", "Jump to": "Salta a", "It has a jump point: jump to": "Tiene punto de salto: salta a", "Touch Update position near the ground, and fly": "Cerca del suelo toca Actualizar posici\u00f3n, y vuela", "At hand": "Favorito", "Off my list": "Quitar de mi lista", "Sure?": "\u00bfSeguro?", "it is a place of the game: its name stays": "Es un sitio del juego: su nombre no se cambia", "Saved locations": "Sitios guardados", "You are going there": "Vas hacia aqu\u00ed", "Explore places": "Explorar sitios", "Search": "Buscar", "Name of the place": "Nombre del sitio", "Reading the places\u2026": "Leyendo los sitios\u2026",
    "No place with that name": "Ning\u00fan sitio se llama as\u00ed", "Which system?": "\u00bfQu\u00e9 sistema?", "1 place": "1 sitio", "and 1 moon": "y 1 luna", "Nothing here yet: save the first one": "Nada todav\u00eda: guarda t\u00fa el primero",
    "The game's places are not read yet: open the game once with the program on": "A\u00fan no se han le\u00eddo los sitios: abre el juego una vez con el programa puesto", "The list of places has changed: look for it again": "La lista de sitios ha cambiado: b\u00fascalo otra vez", "Get the arrow on this planet first": "Activa antes la flecha en este planeta",
    "Drug lab": "Laboratorio de droga", "Bunker": "B\u00fanker", "Distribution centre": "Centro de distribuci\u00f3n", "Underground facility": "Instalaci\u00f3n subterr\u00e1nea", "Emergency shelter": "Refugio de emergencia", "Scrapyard": "Desguace", "Race track": "Circuito de carreras", "Orbital laser": "L\u00e1ser orbital", "Abandoned base": "Base abandonada", "Derelict": "En ruinas", "Trading post": "Puesto comercial",
    "Shared by": "Compartido por", Shared: "Compartido", Share: "Compartir", "Stop sharing": "Dejar de compartir", Hide: "Ocultar", "Shared with your group": "Compartido con tu grupo", "Shared with everybody": "Compartido con todos", "No longer shared": "Ya no se comparte", "Sharing\u2026": "Compartiendo\u2026",
    "Let go of Alt and Shift": "Suelta Alt y May\u00fas", "Windows did not let it": "Windows no lo ha permitido", "the server does not take this key: copy the new connection and use PASTE CONNECTION in SETTINGS": "el servidor no acepta esta clave: copia la conexi\u00f3n nueva y usa PASTE CONNECTION en SETTINGS",
    "it is of another player: its name stays": "Es de otro jugador: su nombre no se cambia", "there is nobody to share it with": "No hay con qui\u00e9n compartirlo",
    "your group is not reached yet": "a\u00fan no se ha conectado con tu grupo", "you have changed group": "has cambiado de grupo", "saved with no telemetry. Save it again": "se guard\u00f3 sin telemetr\u00eda. Gu\u00e1rdalo otra vez", "this server has no place for it": "este servidor no lo admite",
    "the server cannot be reached": "no se llega al servidor", "the server cannot answer now": "el servidor no puede contestar ahora", "the server refused it": "el servidor lo ha rechazado", "GROUP (REALTIME) is off or not connected": "el grupo est\u00e1 apagado o sin conexi\u00f3n",
    "that is not there any more": "Eso ya no est\u00e1", Base: "Base", Mine: "Mina", Cave: "Cueva", Loot: "Bot\u00edn", Ambush: "Emboscada", "Enemy base": "Base enemiga", "Meeting point": "Punto de reuni\u00f3n",
  };
  const FORMS = [
    [/^Spot (\d+)$/, "Sitio $1"], [/^(\d+)\u00b0 to the (right|left)$/, (_, n, side) => `${n}\u00b0 a la ${side === "right" ? "derecha" : "izquierda"}`], [/^Heading (.+)$/, "Rumbo $1"], [/^It is on (.+)$/, "Est\u00e1 en $1"], [/^Read now$/, "Le\u00eddo ahora"], [/^Read (\d+) (s|min|h) ago$/, "Le\u00eddo hace $1 $2"],
    [/^(\d+) places$/, "$1 sitios"], [/^and (\d+) moons$/, "y $1 lunas"], [/^(\d+) more: write a part of the name$/, "Hay $1 m\u00e1s: escribe parte del nombre"],
    [/^heading (.+)$/, "rumbo $1"],
    [/^Saved\. (.+)$/, (_, rest) => `Guardado. ${translate(rest)}`], [/^Now it is known, more or less, how (.+?) turns(?:, from (.+))?$/, (_, planet, place) => `Flecha aproximada en ${planet}${place ? `, desde ${place}` : ""}`],
    [/^Now it is known how (.+?) turns(?:, from (.+))?$/, (_, planet, place) => `Flecha exacta en ${planet}${place ? `, desde ${place}` : ""}`], [/^How (.+) turns does not fit any more: make another Locate me at a small place$/, "El giro de $1 ya no cuadra: actualiza la posici\u00f3n en otro sitio peque\u00f1o"],
    [/^The others see its old name: (.+)$/, (_, why) => `Los dem\u00e1s ven el nombre anterior: ${translate(why)}`], [/^The others still see it: (.+)$/, (_, why) => `Los dem\u00e1s a\u00fan lo ven: ${translate(why)}`],
    [/^Not there: you typed \/showlocation ([\d.,]+) (k?m) (?:further )?(north|south|higher|lower)$/, (_, n, unit, side) => `Ah\u00ed no: la lectura es ${number(n)} ${unit} m\u00e1s ${{ north: "al norte", south: "al sur", higher: "arriba", lower: "abajo" }[side]}`],
    [/^Too near a pole to tell how (.+) turns$/, "Demasiado cerca de un polo para saber c\u00f3mo gira $1"],
    [/^Not shared: (.+)$/, (_, why) => `No compartido: ${translate(why)}`], [/^Still shared: (.+)$/, (_, why) => `Sigue compartido: ${translate(why)}`],
    [/^Saved, you go back to it: (.+)$/, (_, name) => `Guardado: ${translate(name)}`], [/^Saved until the app closes: (.+)$/, (_, name) => `Guardado hasta cerrar el programa: ${translate(name)}`], [/^You are on (.+)$/, "Est\u00e1s en $1"], [/^You are (?:at )?(.+)$/, (_, name) => `Est\u00e1s ${/^(near|about|\d)/.test(name) ? "" : "en "}${translate(name)}`],
    [/^(about )?([\d.,]+) (k?m) from (.+)$/, (_, about, n, unit, name) => `a ${about ? "unos " : ""}${number(n)} ${unit} de ${name}`], [/^near (.+)$/, "cerca de $1"],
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
    if (parent?.closest(".way-far, .spot-far") && /^~?[\d.,]+( \S+)*$/.test(text)) return number(text);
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
  window.translated = text => translate(text);
  document.documentElement.lang = "es";
  for (const field of document.querySelectorAll("[placeholder]")) field.placeholder = SAYS[field.placeholder] || field.placeholder;
  texts(document.body);
  watch.observe(document.body, { childList: true, characterData: true, subtree: true });
})();
