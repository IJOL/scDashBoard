"""Starts the bridge, if it is not running yet, and prints the address of the panel for the phone."""
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import puente

AQUI = os.path.dirname(os.path.abspath(__file__))


def direccion():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))   # no envia nada: solo pregunta que tarjeta de red usaria
        return s.getsockname()[0]
    except OSError:
        return "IP-DE-TU-PC"
    finally:
        s.close()


def abierto(puerto):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/dz.html" % puerto, timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    cfg = puente.cargar_config(os.path.join(AQUI, "config.json"))
    puerto = int(cfg["puerto_panel"])
    if "--puerto-panel" in sys.argv[:-1]:
        puerto = int(sys.argv[sys.argv.index("--puerto-panel") + 1])
    print("=" * 62)
    print("  PANEL DZ")
    print("  En el movil o la tablet (misma wifi), abre:")
    print()
    print("      http://%s:%d/dz.html" % (direccion(), puerto))
    print()
    print("  En este PC:  http://localhost:%d/dz.html" % puerto)
    if not cfg.get("abrir_en_red_local"):
        print("  OJO: el movil no podra entrar: en config.json falta abrir_en_red_local en true")
    print("=" * 62, flush=True)
    if abierto(puerto):
        print("El puente ya estaba abierto en otra ventana. No hace falta nada mas.")
        webbrowser.open("http://localhost:%d/dz.html" % puerto)
        return

    def navegador():
        for _ in range(20):
            time.sleep(0.5)
            if abierto(puerto):
                webbrowser.open("http://localhost:%d/dz.html" % puerto)
                return

    threading.Thread(target=navegador, daemon=True).start()
    try:
        import registro
        registro.enganchar(puente, cfg.get("carpeta_juego"))
    except Exception as e:
        print("(no puedo leer el registro del juego: %s)" % e, flush=True)
    puente.main()


if __name__ == "__main__":
    main()
