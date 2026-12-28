"""The bridge between Star Citizen and the panel.

Reads the game's local telemetry (or the simulator's), keeps the latest state, serves it to the page
as Server-Sent Events, at most ten times a second, and passes on to the game the action of each press.

    py puente.py               the game (config.json beside it, if there is one)
    py puente.py --simulador   the simulator
"""
import argparse
import collections
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import grpc

from sc_api import (AQUI, RUTA_ACCION, RUTA_LISTA, RUTA_STREAM, SECCIONES, Api, a_dict, cabeceras,
                    es_fallo_de_contrasena, explicar_fallo, leer_contrasena)

CONFIG_POR_DEFECTO = {
    "carpeta_juego": r"C:\Program Files\Roberts Space Industries\StarCitizen\LIVE",
    "host_juego": "127.0.0.1",
    "puerto_juego": 0,
    "puertos_a_probar": [2942, 50051],
    "puerto_panel": 8765,
    "abrir_en_red_local": False,
    "permitir_acciones": True,
    "acciones_bloqueadas": ["v_eject", "v_emergency_exit", "v_self_destruct"],
    "ocultar_saldo": True,
}
PUERTO_SIMULADOR = 50999
SEGUNDOS_SIN_DATOS = 3.0


def cargar_config(ruta):
    cfg = dict(CONFIG_POR_DEFECTO)
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8-sig") as fh:
            cfg.update(json.load(fh))
    return cfg


def puerto_desde_log(carpeta_juego):
    """Busca en Game.log el puerto en el que el juego dice haber abierto el servicio."""
    ruta = os.path.join(carpeta_juego, "Game.log")
    try:
        tam = os.path.getsize(ruta)
        with open(ruta, "rb") as fh:
            fh.seek(max(0, tam - 4_000_000))
            texto = fh.read().decode("utf-8", "replace")
    except OSError:
        return None
    encontrado = None
    for linea in texto.splitlines():
        if "Local services server" in linea or "GameTelemetryService" in linea:
            m = re.search(r"\d{1,3}(?:\.\d{1,3}){3}:(\d{4,5})\b", linea)
            if m:
                encontrado = int(m.group(1))
    return encontrado


class Estado:
    """Ultimo estado conocido, compartido entre el lector y el servidor web."""

    def __init__(self, ocultar_saldo):
        self.cond = threading.Condition()
        self.version = 0
        self.conexion = {"estado": "esperando", "origen": "", "detalle": "Buscando el juego..."}
        self.secciones = {s: None for s in SECCIONES}
        self.recibido = {s: 0.0 for s in SECCIONES}
        self.eventos = collections.deque(maxlen=30)
        self.ultima_trama = 0.0
        self.tramas = 0
        self.ocultar_saldo = ocultar_saldo
        # Comprobado en el juego el 18-12-2026: los detalles de la mision solo llegan en la trama en que cambian.
        self.mision = None          # (revision, detalles) de la mision seguida
        self.depuracion = None      # (momento, bloque de rendimiento), por si no viene en todas las tramas
        self.saldo = None           # solo para avisar de cobros y pagos; la cifra no sale de aqui

    def anotar_evento(self, tipo, ahora):
        self.eventos.append({"t": ahora, "tipo": tipo})

    def completar_actor(self, trama, datos, ahora):
        """Rellena lo que el juego no repite y avisa de cobros y de fin de mision."""
        estado = datos.setdefault("state", {})
        saldo = trama.actor.state.uec_balance
        if self.saldo is not None and saldo != self.saldo:
            self.anotar_evento("SALDO %+d aUEC" % (saldo - self.saldo), ahora)
        self.saldo = saldo
        contrato = estado.get("tracked_contract")
        if not contrato:
            if self.mision:
                self.anotar_evento("FIN DE MISION: %s" % (self.mision[1].get("title") or "sin titulo"), ahora)
            self.mision = None
            return
        if contrato.get("details"):
            self.mision = (contrato.get("revision"), contrato["details"])
        elif self.mision:
            # misma mision, sin cambios: se reponen los ultimos detalles conocidos
            contrato["details"] = self.mision[1]
            self.mision = (contrato.get("revision"), self.mision[1])

    def completar_juego(self, datos, ahora):
        if datos.get("debug"):
            self.depuracion = (ahora, datos["debug"])
        elif self.depuracion and ahora - self.depuracion[0] < 5.0:
            datos["debug"] = self.depuracion[1]

    def poner_conexion(self, estado, origen="", detalle=""):
        with self.cond:
            self.conexion = {"estado": estado, "origen": origen, "detalle": detalle}
            self.version += 1
            self.cond.notify_all()

    def aplicar_trama(self, trama):
        ahora = time.time()
        with self.cond:
            for s in SECCIONES:
                if trama.HasField(s):
                    datos = a_dict(getattr(trama, s))
                    if s == "actor":
                        self.completar_actor(trama, datos, ahora)
                        if self.ocultar_saldo:
                            datos.get("state", {}).pop("uec_balance", None)
                    elif s == "game":
                        self.completar_juego(datos, ahora)
                    self.secciones[s] = datos
                    self.recibido[s] = ahora
            if trama.HasField("events"):
                for ev in a_dict(trama.events).get("events", []):
                    tipo = ev.get("type", "").replace("GAME_EVENT_TYPE_", "")
                    # El juego repite varias veces el mismo evento al morir: se guarda una sola vez.
                    if any(e["tipo"] == tipo and ahora - e["t"] < 1.5 for e in self.eventos):
                        continue
                    self.eventos.append({"t": ahora, "tipo": tipo})
            self.ultima_trama = ahora
            self.tramas += 1
            self.version += 1
            self.cond.notify_all()

    def foto(self):
        ahora = time.time()
        with self.cond:
            conexion = dict(self.conexion)
            if conexion["estado"] == "conectado" and ahora - self.ultima_trama < SEGUNDOS_SIN_DATOS:
                conexion["estado"] = "en_vivo"
            foto = {
                "version": self.version,
                "conexion": conexion,
                "tramas": self.tramas,
                "eventos": [{"hace": round(ahora - e["t"], 1), "tipo": e["tipo"]} for e in self.eventos],
                "edad": {
                    s: (round(ahora - self.recibido[s], 1) if self.recibido[s] else None) for s in SECCIONES
                },
            }
            foto.update(self.secciones)
            return foto


class Lector(threading.Thread):
    """Mantiene la conexion con el juego y va aplicando las tramas al estado."""

    def __init__(self, api, cfg, estado, usar_simulador):
        super().__init__(daemon=True)
        self.api = api
        self.cfg = cfg
        self.estado = estado
        self.usar_simulador = usar_simulador
        self.canal = None
        self.acciones = []
        self.candado = threading.Lock()
        self.cabeceras = None

    def poner_contrasena(self):
        """Lee la contrasena en cada conexion, por si se ha cambiado en el juego."""
        if self.usar_simulador:  # el simulador solo la pide si se arranca con --contrasena (pruebas)
            contrasena = str(self.cfg.get("contrasena_simulador", "") or "")
        else:
            contrasena = leer_contrasena(self.cfg)
        self.cabeceras = cabeceras(contrasena)
        return bool(contrasena)

    def candidatos(self):
        if self.usar_simulador:
            return [PUERTO_SIMULADOR]
        if self.cfg["puerto_juego"]:
            return [int(self.cfg["puerto_juego"])]
        puertos = []
        del_log = puerto_desde_log(self.cfg["carpeta_juego"])
        if del_log:
            puertos.append(del_log)
        for p in self.cfg["puertos_a_probar"]:
            if p not in puertos:
                puertos.append(p)
        return puertos

    def conectar(self):
        host = "127.0.0.1" if self.usar_simulador else self.cfg["host_juego"]
        for puerto in self.candidatos():
            canal = grpc.insecure_channel("%s:%d" % (host, puerto))
            try:
                grpc.channel_ready_future(canal).result(timeout=1.5)
                return canal, "%s:%d" % (host, puerto)
            except grpc.FutureTimeoutError:
                canal.close()
        return None, ""

    def run(self):
        nombre = "simulador" if self.usar_simulador else "juego"
        while True:
            canal, origen = self.conectar()
            if canal is None:
                self.estado.poner_conexion(
                    "esperando", "", "No encuentro el %s. Reintentando..." % nombre
                )
                time.sleep(2.0)
                continue
            with self.candado:
                self.canal = canal
            hay_contrasena = self.poner_contrasena()
            self.estado.poner_conexion("conectado", origen, "Conectado al %s" % nombre)
            print("[puente] conectado al %s en %s (%s)" % (
                nombre, origen, "con contrasena" if hay_contrasena else "sin contrasena"), flush=True)
            self.cargar_acciones(canal)
            pausa = 2.0
            try:
                llamada = canal.unary_stream(
                    RUTA_STREAM,
                    request_serializer=lambda m: m.SerializeToString(),
                    response_deserializer=self.api.StreamResponse.FromString,
                )
                for trama in llamada(self.api.StreamRequest(), metadata=self.cabeceras):
                    self.estado.aplicar_trama(trama)
            except grpc.RpcError as err:
                if es_fallo_de_contrasena(err):
                    texto = explicar_fallo(err, hay_contrasena)
                    print("[puente] " + texto, flush=True)
                    with self.candado:
                        self.canal = None
                    canal.close()
                    self.estado.poner_conexion(
                        "sin_contrasena", origen,
                        "El juego rechaza la contrasena" if hay_contrasena else "Falta la contrasena del juego")
                    time.sleep(5.0)
                    continue
                print("[puente] conexion perdida (%s)" % explicar_fallo(err, hay_contrasena), flush=True)
            except Exception as err:  # trama con formato inesperado tras un parche
                print("[puente] trama no reconocida: %r" % (err,), flush=True)
                self.estado.poner_conexion(
                    "incompatible", origen, "El juego responde con un formato distinto. Actualiza las definiciones."
                )
                time.sleep(5.0)
            with self.candado:
                self.canal = None
            canal.close()
            self.estado.poner_conexion("esperando", "", "Conexion perdida. Reintentando...")
            time.sleep(2.0)

    def cargar_acciones(self, canal):
        try:
            llamada = canal.unary_unary(
                RUTA_LISTA,
                request_serializer=lambda m: m.SerializeToString(),
                response_deserializer=self.api.ListResponse.FromString,
            )
            resp = llamada(self.api.ListRequest(), timeout=3.0, metadata=self.cabeceras)
            self.acciones = [
                {"nombre": a.action_name, "categoria": a.category, "mantenible": a.holdable} for a in resp.actions
            ]
            print("[puente] el juego ofrece %d acciones" % len(self.acciones), flush=True)
        except grpc.RpcError as err:
            self.acciones = []
            if not es_fallo_de_contrasena(err):  # el fallo de contrasena ya lo explica la conexion principal
                print("[puente] no pude pedir la lista de acciones (%s)" % err.code().name, flush=True)

    def disparar(self, nombre, mantener_ms=None):
        if not self.cfg["permitir_acciones"]:
            return {"ok": False, "estado": "DESACTIVADO", "mensaje": "Las acciones estan desactivadas en config.json"}
        if nombre in self.cfg["acciones_bloqueadas"]:
            return {"ok": False, "estado": "BLOQUEADA", "mensaje": "Accion bloqueada en config.json"}
        with self.candado:
            canal = self.canal
        if canal is None:
            return {"ok": False, "estado": "SIN_CONEXION", "mensaje": "No hay conexion con el juego"}
        peticion = self.api.TriggerRequest(action_name=nombre)
        espera = 5.0
        if mantener_ms:
            peticion.hold_ms = int(mantener_ms)
            espera += int(mantener_ms) / 1000.0
        try:
            llamada = canal.unary_unary(
                RUTA_ACCION,
                request_serializer=lambda m: m.SerializeToString(),
                response_deserializer=self.api.TriggerResponse.FromString,
            )
            resp = llamada(peticion, timeout=espera, metadata=self.cabeceras)
        except grpc.RpcError as err:
            if es_fallo_de_contrasena(err):
                return {"ok": False, "estado": "SIN_CONTRASENA", "mensaje": "El juego pide la contrasena de telemetria"}
            return {"ok": False, "estado": "ERROR_" + err.code().name, "mensaje": err.details() or ""}
        estado = self.api.nombre_estado_accion(resp.status).replace("TRIGGER_GAME_ACTION_STATUS_", "")
        return {"ok": estado == "OK", "estado": estado, "mensaje": resp.message}


class ServidorPanel(ThreadingHTTPServer):
    """Servidor del panel. No comparte el puerto: un segundo puente falla al arrancar en vez de pisar al primero."""

    allow_reuse_address = False
    daemon_threads = True


def crear_manejador(estado, lector, carpeta_web):
    tipos = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".png": "image/png"}

    class Manejador(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, formato, *args):  # silencio: el panel pide muchas veces
            pass

        def permiso_overlay(self):
            # El overlay de OBS se abre como archivo local: OBS lo identifica como "http://absolute"
            # (otros navegadores como "file://" o "null"). Solo a esos se les deja LEER el estado;
            # las paginas web normales siguen sin poder leerlo.
            origen = self.headers.get("Origin")
            if origen in ("null", "file://", "http://absolute"):
                self.send_header("Access-Control-Allow-Origin", origen)
            elif origen and origen != "http://" + (self.headers.get("Host") or ""):   # la propia app no cuenta
                print("[puente] lectura rechazada desde %s (solo se permite al overlay local)" % origen[:80], flush=True)

        def enviar_json(self, objeto, codigo=200):
            cuerpo = json.dumps(objeto).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.permiso_overlay()
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            ruta = self.path.split("?")[0]
            if ruta == "/api/estado":
                return self.enviar_json(estado.foto())
            if ruta == "/api/acciones":
                return self.enviar_json({"acciones": lector.acciones})
            if ruta == "/api/flujo":
                return self.flujo()
            if ruta == "/":
                ruta = "/dz.html"
            nombre = os.path.basename(ruta)
            archivo = os.path.join(carpeta_web, nombre)
            if not os.path.isfile(archivo):
                return self.enviar_json({"error": "no existe"}, 404)
            with open(archivo, "rb") as fh:
                cuerpo = fh.read()
            self.send_response(200)
            self.send_header("Content-Type", tipos.get(os.path.splitext(nombre)[1], "application/octet-stream"))
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def flujo(self):
            """Envia el estado al panel de forma continua (Server-Sent Events), como mucho 10 veces/s."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.permiso_overlay()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            vista = -1
            try:
                while True:
                    with estado.cond:
                        if estado.version == vista:
                            estado.cond.wait(timeout=1.0)
                    foto = estado.foto()
                    vista = foto["version"]
                    self.wfile.write(b"data: " + json.dumps(foto).encode("utf-8") + b"\n\n")
                    self.wfile.flush()
                    time.sleep(0.1)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

        def do_POST(self):
            ruta = self.path.split("?")[0]
            if ruta != "/api/accion":
                return self.enviar_json({"error": "no existe"}, 404)
            try:
                largo = int(self.headers.get("Content-Length", "0"))
                datos = json.loads(self.rfile.read(min(largo, 4096)) or b"{}")
                nombre = str(datos.get("accion", ""))
                mantener = datos.get("mantener_ms")
            except (ValueError, json.JSONDecodeError):
                return self.enviar_json({"ok": False, "estado": "PETICION_INVALIDA", "mensaje": ""}, 400)
            if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", nombre):
                return self.enviar_json({"ok": False, "estado": "PETICION_INVALIDA", "mensaje": ""}, 400)
            resultado = lector.disparar(nombre, mantener)
            print("[puente] accion %s -> %s" % (nombre, resultado["estado"]), flush=True)
            self.enviar_json(resultado)

    return Manejador


def main():
    ap = argparse.ArgumentParser(description="Puente entre Star Citizen y el panel")
    ap.add_argument("--simulador", action="store_true", help="conectarse al simulador en vez de al juego")
    ap.add_argument("--config", default=os.path.join(AQUI, "config.json"))
    ap.add_argument("--puerto-panel", type=int, default=0)
    ap.add_argument("--contrasena-simulador", default="", help="solo para pruebas con simulador.py --contrasena")
    args = ap.parse_args()

    cfg = cargar_config(args.config)
    if args.puerto_panel:
        cfg["puerto_panel"] = args.puerto_panel
    if args.contrasena_simulador:
        cfg["contrasena_simulador"] = args.contrasena_simulador
    api = Api()
    estado = Estado(cfg["ocultar_saldo"])
    lector = Lector(api, cfg, estado, args.simulador)

    escucha = "0.0.0.0" if cfg["abrir_en_red_local"] else "127.0.0.1"
    try:
        servidor = ServidorPanel((escucha, int(cfg["puerto_panel"])), crear_manejador(
            estado, lector, os.path.join(AQUI, "web")))
    except OSError:
        print("[puente] Ya hay un puente abierto en el puerto %d. Cierra esta ventana y usa el otro." % cfg["puerto_panel"], flush=True)
        return
    lector.start()
    print("[puente] panel en http://localhost:%d" % cfg["puerto_panel"], flush=True)
    if cfg["abrir_en_red_local"]:
        print("[puente] abierto a la red local: otros dispositivos pueden ver el panel y pulsar botones", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
