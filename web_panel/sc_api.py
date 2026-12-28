"""The game's local telemetry API (gRPC), over the schema in src/sc/game/telemetry/v1."""
import os
import sys

from google.protobuf import json_format, message_factory

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, os.pardir, "src"))

from sc.game.telemetry.v1 import api_pb2  # noqa: E402

PAQUETE = "sc.game.telemetry.v1"
SERVICIO = PAQUETE + ".GameTelemetryService"
RUTA_STREAM = "/" + SERVICIO + "/TelemetryStream"
RUTA_ACCION = "/" + SERVICIO + "/TriggerGameAction"
RUTA_LISTA = "/" + SERVICIO + "/ListTriggerableActions"

ARCHIVO_CONTRASENA = os.path.join(AQUI, "contrasena.txt")
LARGO_MAXIMO_CONTRASENA = 128


def leer_contrasena(cfg=None):
    """Contrasena de telemetria del juego (Opciones > Game Telemetry Passphrase).

    Se guarda en contrasena.txt (junto a este archivo; git lo ignora). Tambien vale
    la clave "contrasena_juego" de config.json. Vacia = no se envia ninguna.
    Se lee en cada conexion: si la cambias en el juego, basta con volver a guardarla.
    """
    try:
        with open(ARCHIVO_CONTRASENA, encoding="utf-8-sig") as fh:
            for linea in fh:
                linea = linea.strip()
                if linea and not linea.startswith("#"):
                    return linea
    except OSError:
        pass
    return str((cfg or {}).get("contrasena_juego", "") or "").strip()


def cabeceras(contrasena):
    """Cabeceras que acompanan a cada llamada. SUPUESTO, sin probar en el juego:
    'authorization: Bearer <contrasena>', que es como la piden otros proyectos que lo
    han leido del ejecutable. Si CIG lo cambia, solo hay que tocar esta funcion."""
    if not contrasena:
        return None
    return (("authorization", "Bearer " + contrasena),)


def es_fallo_de_contrasena(err):
    """True si el juego ha rechazado la llamada por la contrasena."""
    try:
        return err.code().name in ("UNAUTHENTICATED", "PERMISSION_DENIED")
    except Exception:
        return False


def explicar_fallo(err, hay_contrasena):
    """Texto en claro para un error de conexion del juego."""
    try:
        codigo, detalle = err.code().name, (err.details() or "")
    except Exception:
        return repr(err)
    if codigo in ("UNAUTHENTICATED", "PERMISSION_DENIED"):
        if hay_contrasena:
            return ("El juego rechaza la contrasena (%s). Copiala otra vez en Opciones > Game Telemetry "
                    "Passphrase y guardala en contrasena.txt. Detalle: %s" % (codigo, detalle))
        return ("El juego pide contrasena (%s). Copiala en Opciones > Game Telemetry Passphrase "
                "y guardala en contrasena.txt. Detalle: %s" % (codigo, detalle))
    # Segun la documentacion oficial de CIG (cig-oss/starcitizen-sdk, docs/telemetry-service.md):
    if codigo == "RESOURCE_EXHAUSTED":
        return "El juego ha recibido varias contrasenas erroneas seguidas y bloquea las llamadas un segundo. Detalle: %s" % detalle
    if codigo == "UNAVAILABLE" and "passphrase" in detalle.lower():
        return "El juego aun no tiene contrasena de telemetria. Activa Game Telemetry en las opciones. Detalle: %s" % detalle
    return "%s %s" % (codigo, detalle)


# the sections a frame may carry, from the schema itself: a new one of a patch shows up by itself
SECCIONES = tuple(c.name for c in api_pb2.DESCRIPTOR.message_types_by_name["TelemetryStreamResponse"].fields
                  if c.name not in ("events", "header"))


class Api:
    """The message classes of the API, from the schema that the repository already has."""

    def __init__(self):
        self.pool = api_pb2.DESCRIPTOR.pool
        self.StreamRequest = self.clase("TelemetryStreamRequest")
        self.StreamResponse = self.clase("TelemetryStreamResponse")
        self.TriggerRequest = self.clase("TriggerGameActionRequest")
        self.TriggerResponse = self.clase("TriggerGameActionResponse")
        self.ListRequest = self.clase("ListTriggerableActionsRequest")
        self.ListResponse = self.clase("ListTriggerableActionsResponse")
        self.estados_accion = self.pool.FindEnumTypeByName(PAQUETE + ".TriggerGameActionStatus")

    def clase(self, nombre):
        return message_factory.GetMessageClass(self.pool.FindMessageTypeByName(PAQUETE + "." + nombre))

    def enum(self, nombre_completo, valor):
        """Numero de un valor de enum, p. ej. enum('VehicleType', 'VEHICLE_TYPE_SPACESHIP')."""
        return self.pool.FindEnumTypeByName(PAQUETE + "." + nombre_completo).values_by_name[valor].number

    def nombre_estado_accion(self, numero):
        valor = self.estados_accion.values_by_number.get(numero)
        return valor.name if valor else "DESCONOCIDO_%d" % numero


def a_dict(mensaje):
    """Mensaje protobuf -> dict con los nombres originales y los valores por defecto incluidos."""
    try:
        return json_format.MessageToDict(
            mensaje, preserving_proto_field_name=True, always_print_fields_with_no_presence=True
        )
    except TypeError:  # versiones antiguas de protobuf
        return json_format.MessageToDict(
            mensaje, preserving_proto_field_name=True, including_default_value_fields=True
        )
