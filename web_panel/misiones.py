"""The accepted contracts and their objectives, from Game.log.

The telemetry only has the tracked contract and its current objective. The log has every one that is
accepted, each objective, when it is done and how the contract ends. Checked against the logs of 56 real
contracts (salvage, courier, combat, prison, security ranks): 41 completed and 5 failed, as the game says.
Most of them are from 4.10; those of 5.0 are a few.
"""
import calendar
import re
import time
from collections import OrderedDict

AVISO = re.compile(rb'Added notification "(.*)" \[\d+\] to queue\..*?MissionId: \[([0-9a-f-]{36})\], ObjectiveId: \[([^\]]*)\]', re.S)
OBJETIVO = re.compile(rb"mission_id (\S+) - objective_id (\S+) - state MISSION_OBJECTIVE_STATE_(\w+)")
FIN = re.compile(rb"<MissionEnded>.*?mission_id (\S+) - mission_state MISSION_STATE_(\w+)")
ACABA = re.compile(rb"<EndMission>.*?MissionId\[([^\]]*)\].*?PlayerId\[(\d+)\] CompletionType\[(\w+)\]")
SALE = re.compile(rb"<PlayerLeft>.*?mission_id (\S+) - player_id (\d+)")
CONTRATO = re.compile(rb"ContractId: \[([0-9a-f-]{36})\]\. MissionId: ([0-9a-f-]{36})")
YO = re.compile(rb"Queued Request\[\d+\] Type\[\w+\] for '[^']*' \[(\d+)\]")
MARCA = re.compile(rb"^<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)[^>]*> ?")
SIN_ID = b"00000000-0000-0000-0000-000000000000"
MAX_ACTIVAS, MAX_OBJETIVOS = 8, 14


def limpio(b):
    """Quita marcas de tiempo, etiquetas y los dos puntos del final."""
    t = b.decode("utf-8", "replace")
    t = re.sub(r"<[^>]*>", " ", t)
    return re.sub(r"\s+", " ", t).strip().rstrip(":").strip()


def momento(linea):
    m = MARCA.match(linea)
    try:
        return calendar.timegm(time.strptime(m.group(1).decode(), "%Y-%m-%dT%H:%M:%S")) if m else int(time.time())
    except ValueError:
        return int(time.time())


class Misiones:
    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.activas, self.ultima, self.contratos = OrderedDict(), None, {}
        self.yo, self.medio = None, None

    # ---- lo que pasa en una mision
    def acabar(self, ident, como, cuando):
        m = self.activas.pop(ident, None)
        if m and como:
            self.ultima = {"id": ident, "titulo": m["titulo"], "como": como, "cuando": cuando}

    def marcar(self, ident, obj, estado):
        m = self.activas.get(ident)
        if not m or obj not in m["objetivos"]:
            return                      # los objetivos internos del juego no tienen texto: no se ensenan
        if estado == "retirado":
            del m["objetivos"][obj]
        else:
            m["objetivos"][obj]["estado"] = estado

    def aviso(self, texto):
        a = AVISO.search(texto)
        if not a or a.group(2) == SIN_ID:
            return
        frase, ident, obj = limpio(a.group(1)), a.group(2).decode(), a.group(3).decode()
        tipo, _, resto = frase.partition(":")
        resto = resto.strip()
        if tipo == "Contract Accepted":
            self.activas[ident] = {"titulo": resto, "objetivos": OrderedDict()}
            self.activas.move_to_end(ident)
        elif tipo == "New Objective" and ident in self.activas and obj:
            opcional = resto.upper().startswith("OPTIONAL:")
            self.activas[ident]["objetivos"][obj] = {
                "texto": resto[9:].strip() if opcional else resto, "opcional": opcional, "estado": "pendiente"}
        elif tipo == "Objective Complete":
            self.marcar(ident, obj, "hecho")
        elif tipo == "Objective Failed":
            self.marcar(ident, obj, "fallido")
        elif tipo == "Objective Withdrawn":
            self.marcar(ident, obj, "retirado")
        elif tipo in ("Contract Complete", "Contract Failed", "Contract Withdrawn"):
            self.acabar(ident, {"Complete": "completada", "Failed": "fallida"}.get(tipo.split()[1]), momento(texto))

    def linea(self, texto):
        if self.medio is not None:       # algunos avisos vienen partidos en dos lineas
            self.medio += b" " + MARCA.sub(b"", texto)
            if b"to queue." in self.medio:
                entero, self.medio = self.medio, None
                self.aviso(entero)
            elif len(self.medio) > 3000 or b"[Notice]" in texto:
                self.medio = None
            else:
                return
            if b"[Notice]" not in texto:
                return
        if b"[Notice]" not in texto:
            return
        if b"<SHUDEvent_OnNotification>" in texto:
            if b"to queue." in texto:
                self.aviso(texto)
            elif b'Added notification "' in texto:
                self.medio = texto.rstrip(b"\r")
        elif b"<ObjectiveUpserted>" in texto:
            m = OBJETIVO.search(texto)
            if m:
                estado = {b"COMPLETED": "hecho", b"FAILED": "fallido", b"WITHDRAWN": "retirado"}.get(m.group(3))
                if estado:
                    self.marcar(m.group(1).decode(), m.group(2).decode(), estado)
        elif b"<MissionEnded>" in texto:
            m = FIN.search(texto)
            if m:
                self.acabar(m.group(1).decode(), {b"COMPLETED": "completada", b"FAILED": "fallida"}.get(m.group(2)), momento(texto))
        elif b"<EndMission>" in texto:
            m = ACABA.search(texto)
            if m:
                self.acabar(m.group(1).decode(), {b"Complete": "completada", b"Fail": "fallida"}.get(m.group(3)), momento(texto))
        elif b"<PlayerLeft>" in texto:
            m = SALE.search(texto)
            if m and m.group(2) == self.yo:
                self.acabar(m.group(1).decode(), None, 0)
        elif self.yo is None and b"<Inventory Mgmt Request Queued>" in texto:
            m = YO.search(texto)
            if m:
                self.yo = m.group(1)
        elif b"MissionStartCommsNotification>" in texto:
            m = CONTRATO.search(texto)
            if m:
                self.contratos[m.group(2).decode()] = m.group(1).decode()
        elif self.activas and b'gamerules="SC_Frontend"' in texto:
            self.activas.clear()        # has vuelto al menu principal: ya no hay ninguna en marcha

    def repasar(self):
        pass

    def foto(self):
        return {
            "activas": [
                {"id": i, "contrato": self.contratos.get(i, ""), "titulo": m["titulo"],
                 "objetivos": [dict(o) for o in list(m["objetivos"].values())[-MAX_OBJETIVOS:]]}
                for i, m in list(self.activas.items())[-MAX_ACTIVAS:]],
            "ultima": self.ultima,
        }
