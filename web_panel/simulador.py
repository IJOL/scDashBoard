"""A made-up game: streams telemetry over gRPC and answers the actions, to try the panel without the game.

    py simulador.py [--puerto 50999]

It repeats a flight of about 90 seconds.
"""
import argparse
import math
import os
import re
import threading
import time
from concurrent import futures

import grpc

from sc_api import AQUI, SERVICIO, Api

DURACION_CICLO = 90.0
SIN_DATO = 3.4028234663852886e38  # valor que usa el juego cuando no hay dato


def cargar_acciones():
    """The actions that the panel has a button for."""
    with open(os.path.join(AQUI, "web", "dz.html"), encoding="utf-8") as fh:
        texto = fh.read()
    nombres = set(re.findall(r'"(v_[a-z0-9_]+|toggle_flashlight|toggleEquipHelmet|visor_wipe|pc_pit_inventory)"', texto))
    nombres |= {"emote_" + n for n in re.findall(r'em\("([a-z]+)"', texto)}
    return [{"action_name": n, "category": "panel", "holdable": "yes" if n == "v_invoke_ping" else "no"} for n in sorted(nombres)]


class Nave:
    """Estado simulado. Las acciones lo modifican; el guion mueve lo demas."""

    def __init__(self):
        self.candado = threading.Lock()
        self.inicio = time.time()
        self.energia = True
        self.motores = True
        self.escudos = True
        self.armas = True
        self.luces = False
        self.tren_fuera = True
        self.tren_movimiento_hasta = 0.0
        self.vtol = False
        self.modo_nav = False
        self.puertas_abiertas = False
        self.puertas_bloqueadas = True
        self.acoplado = True
        self.gsafe = True
        self.proximidad = True
        self.hud_avanzado = False
        self.eventos_pendientes = []
        self.ultimo_disparo = {}
        self.con_force_feedback = False

    # --- acciones ---------------------------------------------------------
    def aplicar(self, nombre):
        """Devuelve True si la accion cambia algo en el simulador."""
        with self.candado:
            n = nombre
            if n == "v_power_toggle":
                self.energia = not self.energia
            elif n == "v_power_set_on":
                self.energia = True
            elif n == "v_power_set_off":
                self.energia = False
            elif n == "v_power_toggle_thrusters":
                self.motores = not self.motores
            elif n == "v_power_set_thrusters_on":
                self.motores = True
            elif n == "v_power_set_thrusters_off":
                self.motores = False
            elif n == "v_power_toggle_shields":
                self.escudos = not self.escudos
            elif n == "v_power_set_shields_on":
                self.escudos = True
            elif n == "v_power_set_shields_off":
                self.escudos = False
            elif n == "v_power_toggle_weapons":
                self.armas = not self.armas
            elif n == "v_power_set_weapons_on":
                self.armas = True
            elif n == "v_power_set_weapons_off":
                self.armas = False
            elif n == "v_lights":
                self.luces = not self.luces
            elif n == "v_lights_on":
                self.luces = True
            elif n == "v_lights_off":
                self.luces = False
            elif n in ("v_toggle_landing_system", "v_deploy_landing_system", "v_retract_landing_system"):
                nuevo = (not self.tren_fuera) if n == "v_toggle_landing_system" else n == "v_deploy_landing_system"
                if nuevo != self.tren_fuera:
                    self.tren_fuera = nuevo
                    self.tren_movimiento_hasta = time.time() + 2.5
            elif n == "v_vtol_toggle":
                self.vtol = not self.vtol
            elif n == "v_vtol_on":
                self.vtol = True
            elif n == "v_vtol_off":
                self.vtol = False
            elif n == "v_master_mode_cycle":
                self.modo_nav = not self.modo_nav
            elif n == "v_master_mode_set_nav":
                self.modo_nav = True
            elif n == "v_master_mode_set_scm":
                self.modo_nav = False
            elif n == "v_toggle_all_doors":
                self.puertas_abiertas = not self.puertas_abiertas
            elif n == "v_open_all_doors":
                self.puertas_abiertas = True
            elif n == "v_close_all_doors":
                self.puertas_abiertas = False
            elif n == "v_toggle_all_doorlocks":
                self.puertas_bloqueadas = not self.puertas_bloqueadas
            elif n == "v_lock_all_doors":
                self.puertas_bloqueadas = True
            elif n == "v_unlock_all_doors":
                self.puertas_bloqueadas = False
            elif n == "v_ifcs_vector_decoupling_toggle":
                self.acoplado = not self.acoplado
            elif n == "v_ifcs_vector_decoupling_on":
                self.acoplado = False
            elif n == "v_ifcs_vector_decoupling_off":
                self.acoplado = True
            elif n == "v_ifcs_toggle_gforce_safety":
                self.gsafe = not self.gsafe
            elif n == "v_ifcs_gsafe_on":
                self.gsafe = True
            elif n == "v_ifcs_gsafe_off":
                self.gsafe = False
            elif n == "v_ifcs_proximity_assist_toggle":
                self.proximidad = not self.proximidad
            elif n == "v_flight_advanced_hud_toggle":
                self.hud_avanzado = not self.hud_avanzado
            elif n == "v_flightready":
                self.energia = self.motores = self.escudos = self.armas = True
            else:
                return False
            return True


def construir_trama(api, nave, en_porcentaje):
    """Crea una trama completa a partir del estado y del momento del guion."""
    ahora = time.time()
    t = (ahora - nave.inicio) % DURACION_CICLO
    k = 100.0 if en_porcentaje else 1.0
    A = "VehicleAnnunciator.AnnunciatorState"

    def testigo(nombre):
        return api.enum(A, "ANNUNCIATOR_STATE_" + nombre)

    with nave.candado:
        en_tierra = t < 12 or t > 82
        combate = 45 <= t < 65
        velocidad = 0.0
        altitud = 0.0
        if 12 <= t < 25:  # despegue
            f = (t - 12) / 13
            velocidad, altitud = 220 * f, 1500 * f
        elif 25 <= t < 72:  # vuelo
            velocidad = 220 + 60 * math.sin(t / 3.0) + (700 if nave.modo_nav else 0)
            altitud = 1500 + 400 * math.sin(t / 7.0)
        elif 72 <= t <= 82:  # aproximacion
            f = 1 - (t - 72) / 10
            velocidad, altitud = 220 * f, 1500 * f
        if not nave.energia or not nave.motores:
            velocidad *= 0.2

        hidrogeno = max(0.04, 1.0 - t / DURACION_CICLO * 0.9)
        cuantico = max(0.1, 0.8 - t / DURACION_CICLO * 0.3)
        escudo = 1.0
        vida = 1.0
        if combate:
            escudo = max(0.0, 1.0 - (t - 45) / 12) if t < 57 else min(1.0, (t - 57) / 8)
            vida = 1.0 - min(0.35, max(0.0, (t - 52) / 20))
        elif t >= 65:
            vida = 0.65
        if not nave.escudos or not nave.energia:
            escudo = 0.0
        golpe = combate and int(t * 3) % 4 == 0
        fijado = 46 <= t < 58          # otra nave te selecciona
        misil_fijado = 48 <= t < 50    # te fija un misil
        misil = 50 <= t < 54           # misil en vuelo

        resp = api.StreamResponse()
        v = resp.vehicle.state
        # Desde la build 13461600 el juego envia el nombre comercial y el fabricante.
        v.name = "Aurora MR"
        v.class_name = "ANVL_Aurora_MR"
        v.manufacturer = "Roberts Space Industries"
        v.type = api.enum("VehicleType", "VEHICLE_TYPE_SPACESHIP")
        v.lights_enabled = nave.luces
        v.health = vida * k
        D = "VehicleDoorState."
        v.doors.open_state = api.enum(
            D + "DoorOpenState", "DOOR_OPEN_STATE_OPENED" if nave.puertas_abiertas else "DOOR_OPEN_STATE_CLOSED"
        )
        v.doors.lock_state = api.enum(
            D + "DoorLockState", "DOOR_LOCK_STATE_LOCKED" if nave.puertas_bloqueadas else "DOOR_LOCK_STATE_UNLOCKED"
        )

        an = v.annunciators
        an.pwr = testigo("NOMINAL" if nave.energia else "MAJOR_ON")
        an.wpn = testigo("NOMINAL" if nave.armas and nave.energia else "OFF")
        an.thr = testigo("NOMINAL" if nave.motores and nave.energia else "MINOR_ON")
        if not nave.escudos or not nave.energia:
            an.shld = testigo("OFF")
        elif escudo < 0.25:
            an.shld = testigo("MAJOR_FLASHING")
        elif escudo < 0.6:
            an.shld = testigo("MINOR_ON")
        else:
            an.shld = testigo("NOMINAL")
        an.cool = testigo("MINOR_FLASHING" if combate and t > 55 else "NOMINAL")
        an.qdrv = testigo("NOMINAL" if nave.modo_nav else "OFF")
        an.radr = testigo("MINOR_ON" if fijado else "NOMINAL")
        an.prox = testigo("MINOR_FLASHING" if (0 < altitud < 150 and not en_tierra) else "NOMINAL")
        an.hit = testigo("MAJOR_FLASHING" if golpe else "NOMINAL")
        an.misl = testigo("MAJOR_FLASHING" if misil else "MAJOR_ON" if misil_fijado else "NOMINAL")

        C = "VehicleComponentDeploymentState"
        if ahora < nave.tren_movimiento_hasta:
            tren = "DEPLOYING" if nave.tren_fuera else "RETRACTING"
        else:
            tren = "DEPLOYED" if nave.tren_fuera else "RETRACTED"
        v.flight.state.is_landed = en_tierra and nave.tren_fuera
        v.flight.state.gear = api.enum(C, "VEHICLE_COMPONENT_DEPLOYMENT_STATE_" + tren)
        v.flight.state.vtol = api.enum(
            C, "VEHICLE_COMPONENT_DEPLOYMENT_STATE_" + ("DEPLOYED" if nave.vtol else "RETRACTED")
        )

        s = v.flight.settings
        s.ifcs_coupled.enabled = True
        s.ifcs_coupled.active = nave.acoplado
        s.ifcs_g_safe.enabled = True
        s.ifcs_g_safe.active = nave.gsafe
        s.ifcs_proximity_assist.enabled = True
        s.ifcs_proximity_assist.active = nave.proximidad
        s.ifcs_esp.enabled = True
        s.ifcs_esp.active = True
        s.advanced_hud_enabled_scm = nave.hud_avanzado

        ins = v.flight.instruments
        ins.speed = velocidad
        ins.hydrogen_fuel = hidrogeno * k
        ins.quantum_fuel = cuantico * k
        ins.g_meter.current = 1.0 + (3.5 * abs(math.sin(t * 1.3)) if combate else 0.2 * math.sin(t))
        ins.g_meter.max = 6.2 if t > 50 else 1.4
        ins.boost.engaged = combate and int(t) % 5 < 2
        ins.boost.output = 1.0 if ins.boost.engaged else 0.0
        ins.boost.reserves = (0.5 + 0.5 * math.sin(t / 4.0)) * k
        ins.boost.critical = ins.boost.reserves < 0.15 * k
        ins.altitude = SIN_DATO  # el juego real no rellena la altitud
        ins.radar_altitude = altitud if altitud < 1200 else SIN_DATO  # solo hay dato cerca de una superficie
        ins.vertical_speed_indicator = 0.0 if en_tierra else 40 * math.cos(t / 7.0)
        ins.atmospheric_density = max(0.0, 1.0 - altitud / 3000.0)
        ins.heading = (t * 4.0) % 360.0

        p = v.power
        p.powerplants = nave.energia
        p.engines = nave.energia and nave.motores
        p.weapons = nave.energia and nave.armas
        p.shield_generators = nave.energia and nave.escudos
        p.shield_emitters = nave.energia and nave.escudos
        p.coolers = p.life_support = p.gravity_generators = p.sensors = nave.energia

        v.shields.level = escudo * k
        v.shields.faces.append(escudo * k)  # una sola cara, como en la nave probada

        v.master_mode.mode = api.enum(
            "VehicleMasterMode", "VEHICLE_MASTER_MODE_NAVIGATION" if nave.modo_nav else "VEHICLE_MASTER_MODE_SCM"
        )
        v.master_mode.spooled = nave.modo_nav and nave.energia

        w = resp.weapons
        w.preset_index = 0
        w.preset_name = ""
        for nombre in ("KLWE_LaserRepeater_S2_877600000011", "KLWE_LaserRepeater_S2_877600000012"):
            arma = w.weapons.add()
            arma.name = nombre
            arma.is_powered = nave.energia and nave.armas
            arma.ready_to_fire = arma.is_powered and not nave.modo_nav
            arma.contained_in_preset = True
        CM = "Countermeasures.CountermeasureType"
        senuelos = w.countermeasures.add()
        senuelos.type = api.enum(CM, "COUNTERMEASURE_TYPE_DECOY")
        senuelos.amount = 24 - (int((t - 45) / 3) if combate else (6 if t >= 65 else 0))
        ruido = w.countermeasures.add()
        ruido.type = api.enum(CM, "COUNTERMEASURE_TYPE_NOISE")
        ruido.amount = 8

        a = resp.actor
        a.vitals.health.current, a.vitals.health.max = 100.0, 100.0
        a.vitals.oxygen.current, a.vitals.oxygen.max = 1.0, 1.0
        a.vitals.hunger.current, a.vitals.hunger.max = 100.0, 100.0
        a.vitals.thirst.current, a.vitals.thirst.max = 100.0, 100.0
        a.vitals.body_temperature.current, a.vitals.body_temperature.max = 36.5, 100.0
        a.vitals.heart_rate = 72 + (55 if combate else 0) + 4 * math.sin(t)
        a.vitals.gravity = 1.0
        a.vitals.pressure = 1.0
        a.state.locomotion = api.enum("ActorLocomotionState", "ACTOR_LOCOMOTION_STATE_SEATED")
        a.state.crew_role = api.enum("ActorCrewRole", "ACTOR_CREW_ROLE_PILOT")
        a.state.seat_name = "ANVL_Aurora_Seat_Pilot_877600000002"
        a.state.uec_balance = 123456 + (47250 if t >= 78 else 0)  # cobra al completar la mision

        # --- Datos nuevos de 5.0 (vistos en el juego el 18 de diciembre de 2026) ---
        nave.secuencia = getattr(nave, "secuencia", 0) + 1
        resp.header.sequence = nave.secuencia
        resp.header.game_time_unix_ms = int(ahora * 1000)
        salto = 28 <= t < 44                      # un salto cuantico dentro del guion
        a.state.player_name = "Piloto_Simulado"
        a.state.crime_stat = 0
        M = "ActorOperatorMode"
        if salto or nave.modo_nav:
            modo = "QUANTUM_NAVIGATION"
        elif 50 <= t < 54:
            modo = "MISSILE"
        elif 66 <= t < 70:
            modo = "SCANNING"
        else:
            modo = "COMBAT"
        a.state.operator_mode = api.enum(M, "ACTOR_OPERATOR_MODE_" + modo)
        lugar = a.state.location
        for ident, nombre in (("StantonSolarSystem", "Stanton System"), ("StantonStar", "Stanton"),
                              ("Stanton3_Area18", "Area18") if (t < 28 or t >= 44) else ("Stanton3", "ArcCorp")):
            nivel = lugar.hierarchy.add()
            nivel.id, nivel.display_name = ident, nombre
        en_armisticio = t < 20 or t > 78
        lugar.jurisdiction.id = "ArcCorp" if en_armisticio else "UnclaimedSpace"
        lugar.jurisdiction.display_name = "ArcCorp" if en_armisticio else "Ungoverned"
        lugar.armistice_zone = en_armisticio
        hechos = 0 if t < 45 else 1 if t < 65 else 2
        if t < 78:                                # a partir de ahi la mision esta completada y cobrada
            mision = a.state.tracked_contract
            mision.revision = 1 + hechos
            mision.details.contract_id = "00000000-0000-0000-0000-000000000001"
            mision.details.title = "Patrulla de prueba"
            mision.details.giver_name = "Simulador"
            mision.details.current_objective.text = ("Ve a la zona de patrulla", "Neutraliza a los hostiles", "Vuelve a Area18")[hechos]
            mision.details.objectives_completed = hechos
            mision.details.objectives_total = 3

        Q = "QuantumTravelState"
        qt = v.quantum_travel
        if 28 <= t < 31:
            qt.state = api.enum(Q, "QUANTUM_TRAVEL_STATE_ALIGNING")
            qt.spool_ratio, qt.calibration_ratio = 1.0, (t - 28) / 3.0
        elif 31 <= t < 41:
            qt.state = api.enum(Q, "QUANTUM_TRAVEL_STATE_TRAVELING")
            qt.spool_ratio = qt.calibration_ratio = 1.0
            qt.eta_seconds = 41 - t
            qt.remaining_distance_m = (41 - t) * 1.8e8
        elif 41 <= t < 44:
            qt.state = api.enum(Q, "QUANTUM_TRAVEL_STATE_COOLDOWN")
        else:
            qt.state = api.enum(Q, "QUANTUM_TRAVEL_STATE_IDLE" if nave.modo_nav else "QUANTUM_TRAVEL_STATE_OFF")
            qt.spool_ratio = 1.0 if nave.modo_nav else 0.0
        if salto:
            qt.destination.id, qt.destination.display_name = "Stanton3", "ArcCorp"

        g = resp.game
        g.state = api.enum("GameState", "GAME_STATE_IN_GAME")
        g.game_mode = "SC_Default"
        g.menu_open = False
        g.debug.fps = 75 + 20 * math.sin(t / 4.0)
        g.debug.frame_time_ms = 1000.0 / g.debug.fps
        g.debug.main_thread_ms, g.debug.render_thread_ms, g.debug.gpu_ms = 9.0, 4.0, 8.0
        g.debug.vram.used_mb, g.debug.vram.budget_mb = 7800, 11175
        g.debug.network.ping_ms = 115 + 25 * abs(math.sin(t / 7.0))
        g.debug.network.packet_loss_percent = 0.0
        g.debug.server.fps = 18 + 8 * math.sin(t / 9.0)
        g.debug.universe_time_unix_ms = int(ahora * 1000)
        g.debug.shard_id = "simulador_local_001"
        a.environment.external_temperature = -12.0 + altitud / 200.0
        a.environment.ambient_radiation_rate = 0.0
        a.environment.breathable_atmosphere = en_tierra

        if nave.con_force_feedback:  # el juego real no ha enviado esta seccion en las pruebas
            ff = resp.force_feedback
            ff.gunfire = 0.8 if (combate and int(t * 2) % 3 == 0) else 0.0
            ff.stick_shaker = 0.6 if golpe else 0.0

        if nave.eventos_pendientes:
            E = "GameEvent.GameEventType"
            for nombre in nave.eventos_pendientes:
                resp.events.events.add().type = api.enum(E, "GAME_EVENT_TYPE_" + nombre)
            nave.eventos_pendientes = []
        return resp


def crear_servidor(api, nave, puerto, en_porcentaje, intervalo, retardo_accion=0.3, contrasena=""):
    acciones = cargar_acciones()
    por_nombre = {a["action_name"]: a for a in acciones}
    S = "TRIGGER_GAME_ACTION_STATUS_"

    def estado(nombre):
        return api.estados_accion.values_by_name[S + nombre].number

    def exigir(contexto):
        """Imita al juego: sin 'authorization: Bearer <contrasena>' corta la llamada."""
        if not contrasena:
            return
        recibido = dict(contexto.invocation_metadata()).get("authorization", "")
        if recibido[:7].lower() != "bearer " or recibido[7:] != contrasena:
            contexto.abort(grpc.StatusCode.UNAUTHENTICATED,
                           "Missing or wrong telemetry passphrase. Send 'authorization: Bearer <passphrase>'.")

    def stream(peticion, contexto):
        exigir(contexto)
        nave.eventos_pendientes.append("ACTOR_ENTER_SEAT")
        revision_enviada = None
        while contexto.is_active():
            trama = construir_trama(api, nave, en_porcentaje)
            # Como el juego real: los detalles de la mision solo van en la trama en que cambian.
            contrato = trama.actor.state.tracked_contract if trama.actor.state.HasField("tracked_contract") else None
            if contrato is None:
                revision_enviada = None
            elif contrato.revision == revision_enviada:
                contrato.ClearField("details")
            else:
                revision_enviada = contrato.revision
            yield trama
            time.sleep(intervalo)

    def disparar(peticion, contexto):
        exigir(contexto)
        resp = api.TriggerResponse()
        accion = por_nombre.get(peticion.action_name)
        if accion is None:
            resp.status = estado("UNKNOWN_ACTION")
            resp.message = "accion desconocida"
            return resp
        if peticion.HasField("hold_ms") and peticion.hold_ms and accion["holdable"] != "yes":
            resp.status = estado("HOLD_NOT_ALLOWED")
            resp.message = "esta accion no admite mantenido"
            return resp
        ahora = time.time()
        if ahora - nave.ultimo_disparo.get(peticion.action_name, 0) < retardo_accion:
            resp.status = estado("RATE_LIMITED")
            resp.message = "demasiado seguido"
            return resp
        nave.ultimo_disparo[peticion.action_name] = ahora
        cambia = nave.aplicar(peticion.action_name)
        resp.status = estado("OK")
        resp.message = "" if cambia else "aceptada (el simulador no la representa)"
        print("[simulador] accion: %s" % peticion.action_name, flush=True)
        return resp

    def listar(peticion, contexto):
        exigir(contexto)
        resp = api.ListResponse()
        for a in acciones:
            item = resp.actions.add()
            item.action_name = a["action_name"]
            item.category = a["category"]
            item.holdable = a["holdable"] == "yes"
        return resp

    def ser(m):
        return m.SerializeToString()

    manejadores = {
        "TelemetryStream": grpc.unary_stream_rpc_method_handler(
            stream, request_deserializer=api.StreamRequest.FromString, response_serializer=ser
        ),
        "TriggerGameAction": grpc.unary_unary_rpc_method_handler(
            disparar, request_deserializer=api.TriggerRequest.FromString, response_serializer=ser
        ),
        "ListTriggerableActions": grpc.unary_unary_rpc_method_handler(
            listar, request_deserializer=api.ListRequest.FromString, response_serializer=ser
        ),
    }
    servidor = grpc.server(futures.ThreadPoolExecutor(max_workers=8))
    servidor.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(SERVICIO, manejadores),))
    servidor.add_insecure_port("127.0.0.1:%d" % puerto)
    return servidor


def main():
    ap = argparse.ArgumentParser(description="Simulador de la telemetria de Star Citizen")
    ap.add_argument("--puerto", type=int, default=50999)
    ap.add_argument("--porcentaje", action="store_true", help="emitir combustible/escudos de 0 a 100 (el juego real usa de 0 a 1)")
    ap.add_argument("--force-feedback", action="store_true", help="emitir tambien la seccion de force feedback")
    ap.add_argument("--intervalo-ms", type=int, default=50)
    ap.add_argument("--contrasena", default="", help="exigir esta contrasena, como hace el juego desde diciembre de 2026")
    args = ap.parse_args()
    api = Api()
    nave = Nave()
    nave.con_force_feedback = args.force_feedback
    servidor = crear_servidor(api, nave, args.puerto, args.porcentaje, max(1, args.intervalo_ms) / 1000.0,
                              contrasena=args.contrasena)
    servidor.start()
    print("[simulador] emitiendo en 127.0.0.1:%d (Ctrl+C para parar)" % args.puerto, flush=True)
    try:
        servidor.wait_for_termination()
    except KeyboardInterrupt:
        servidor.stop(0)


if __name__ == "__main__":
    main()
