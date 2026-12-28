"""Whether the helmet is on, from Game.log, which the game itself writes. It only reads.

The telemetry does not say it. Seen in real 5.0 logs, 2026-12-22 to 28:
  - helmet at the port Armor_Helmet           -> on
  - the same helmet at weapon_attach_hand_... -> off, in the hand
  - the same helmet at helmethook_attach      -> off, on the belt
  - StoreItem with that helmet                -> put away in an inventory
  - Body_ItemPort                             -> a new body (joining, respawning): look again
Any patch may change the log. When it stops coming, the panel says that it does not know.
"""
import re
import time

PIEZA = re.compile(rb"<AttachmentReceived> Player\[[^\]]*\] Attachment\[[^\]]*?, ([^,\]]*), (\d+)\] Status\[persistent\] Port\[([^\]]*)\]")
GUARDA = re.compile(rb"<StoreItem>.*?\[(\d+)\] by ")


class Casco:
    """Estado del casco a partir de las lineas del registro. puesto: True, False o None (no se sabe)."""

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.puesto, self.donde, self.ident, self.cuerpo = None, "", None, 0.0

    def linea(self, texto, ahora=None):
        if b"<AttachmentReceived>" in texto:
            m = PIEZA.search(texto)
            if not m:
                return
            clase, ident, hueco = m.groups()
            if hueco == b"Body_ItemPort":
                self.reiniciar()
                self.cuerpo = ahora or time.monotonic()
            elif hueco == b"Armor_Helmet":
                self.puesto, self.donde, self.ident, self.cuerpo = True, "", ident, 0.0
            elif ident == self.ident or (self.puesto is not True and hueco == b"helmethook_attach"):
                self.puesto, self.ident, self.cuerpo = False, ident, 0.0
                self.donde = "cinturon" if hueco == b"helmethook_attach" else "mano" if b"hand" in hueco else ""
        elif b"<StoreItem>" in texto:
            m = GUARDA.search(texto)
            if m and self.ident and m.group(1) == self.ident:
                self.puesto, self.donde = False, "guardado"

    def repasar(self, ahora=None):
        # cuerpo nuevo y ningun casco en los segundos siguientes: vas sin casco
        if self.cuerpo and (ahora or time.monotonic()) - self.cuerpo > 3:
            self.puesto, self.donde, self.cuerpo = False, "", 0.0

    def foto(self):
        return None if self.puesto is None else {"puesto": self.puesto, "donde": self.donde}
