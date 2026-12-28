"""Follows Game.log and adds to the panel what the telemetry does not give. It only reads.

Each reader is a file of its own: casco.py (helmet) and misiones.py (contracts). Any patch may change
the log; if a reader stops finding its lines, the rest of the panel goes on as before.
"""
import os
import threading
import time

from casco import Casco
from misiones import Misiones


class Vigia(threading.Thread):
    """Va leyendo lo que el juego anade al registro, cuatro veces por segundo."""

    def __init__(self, ruta, al_cambiar):
        super().__init__(daemon=True)
        self.ruta, self.al_cambiar = ruta, al_cambiar
        self.lectores = {"casco": Casco(), "misiones": Misiones()}
        self.pos, self.resto = 0, b""
        self.actual = {k: None for k in self.lectores}

    def leer(self):
        try:
            tam = os.path.getsize(self.ruta)
            if tam < self.pos:              # el juego ha empezado un registro nuevo
                self.pos, self.resto = 0, b""
                for lector in self.lectores.values():
                    lector.reiniciar()
            if tam > self.pos:
                with open(self.ruta, "rb") as fh:
                    fh.seek(self.pos)
                    while True:
                        trozo = fh.read(1 << 20)
                        if not trozo:
                            break
                        self.pos += len(trozo)
                        lineas = (self.resto + trozo).split(b"\n")
                        self.resto = lineas.pop()
                        for texto in lineas:
                            for lector in self.lectores.values():
                                lector.linea(texto)
        except OSError:
            return
        for lector in self.lectores.values():
            lector.repasar()

    def run(self):
        while True:
            try:
                self.leer()
                foto = {k: lector.foto() for k, lector in self.lectores.items()}
                if foto != self.actual:
                    self.actual = foto
                    self.al_cambiar()
            except Exception as e:
                print("(fallo leyendo el registro del juego: %r)" % e, flush=True)
                time.sleep(5)
            time.sleep(0.25)


def enganchar(puente, carpeta_juego):
    """Anade "casco" y "misiones" a lo que el puente manda al panel, sin tocar puente.py."""
    estados = []

    def avisar():
        for e in estados:
            with e.cond:
                e.version += 1
                e.cond.notify_all()

    vigia = Vigia(os.path.join(carpeta_juego or "", "Game.log"), avisar)
    crear, foto = puente.Estado.__init__, puente.Estado.foto

    def nuevo(self, *a, **k):
        crear(self, *a, **k)
        estados.append(self)

    def con_registro(self):
        f = foto(self)
        f.update(vigia.actual)
        return f

    puente.Estado.__init__, puente.Estado.foto = nuevo, con_registro
    vigia.start()
    return vigia
