"""Opens the panel full screen on a Xeneon Edge (or another display) without taking the focus from the game.

Over the browser goes a nearly transparent window of ours, which takes the touches and the clicks and hands
them to the page through a tiny local server. The browser never gets them, so Windows never activates it.
It also holds the mouse lock: while it is on, the pointer cannot enter the panel's display.

    py ventana_edge.py            on the Edge
    py ventana_edge.py --elegir   asks which display
"""
import ctypes
import json
import os
import queue
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import puente

AQUI = os.path.dirname(os.path.abspath(__file__))
GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_EX_LAYERED = -20, 0x08000000, 0x8, 0x80, 0x80000
WS_POPUP = 0x80000000
SWP = 0x0010 | 0x0040   # no activar, mostrar
WM_DESTROY, WM_CLOSE, WM_MOUSEACTIVATE, WM_TIMER, WM_HOTKEY = 0x2, 0x10, 0x21, 0x113, 0x312
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_MOUSEWHEEL = 0x200, 0x201, 0x202, 0x203, 0x20A
WM_POINTERUPDATE, WM_POINTERDOWN, WM_POINTERUP, WM_POINTERACTIVATE, WM_POINTERCAPTURECHANGED = 0x245, 0x246, 0x247, 0x24B, 0x24C
WM_RATON = 0x8001       # mensaje propio: cambiar el bloqueo del raton
CLASE = "PanelDZEscudo"
TECLAS = "Ctrl + Alt + B"

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM) if sys.platform == "win32" else None


class WNDCLASS(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC or ctypes.c_void_p), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HANDLE),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HANDLE), ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR)]


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


def decir(texto):
    """Escribe en la ventana negra sin esperar: si esta parada (texto seleccionado) no se congelan los toques."""
    threading.Thread(target=lambda: print(texto, flush=True), daemon=True).start()


# ---------------------------------------------------------------- cuentas (sin Windows, se pueden probar aparte)

def comun(a, b):
    """Trozo que comparten dos rectangulos (izq, arriba, der, abajo), o None."""
    r = (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))
    return r if r[2] > r[0] and r[3] > r[1] else None


def area(r):
    return (r[2] - r[0]) * (r[3] - r[1]) if r else 0


def zona_libre(pantallas, panel):
    """Rectangulo mas grande por el que puede andar el raton sin pisar la pantalla del panel.

    Windows solo sabe encerrar el raton en un rectangulo. Se elige el lado del panel que deja dentro la pantalla
    principal y la mayor parte de las demas. Devuelve (zona, pantallas que se quedan fuera).
    """
    otras = [p for p in pantallas if p != panel]
    if not otras:
        return None, []
    x0, y0 = min(p[0] for p in pantallas), min(p[1] for p in pantallas)
    x1, y1 = max(p[2] for p in pantallas), max(p[3] for p in pantallas)
    lados = [(x0, y0, x1, panel[1]), (x0, panel[3], x1, y1), (x0, y0, panel[0], y1), (panel[2], y0, x1, y1)]
    lados = [z for z in lados if area(z)]
    principal = next((p for p in otras if p[0] == 0 and p[1] == 0), max(otras, key=area))
    if not lados:
        return None, []
    mejor = max(lados, key=lambda z: (area(comun(z, principal)), sum(area(comun(z, p)) for p in otras)))
    fuera = [p for p in otras if area(comun(mejor, p)) < area(p) * 0.5]
    return mejor, fuera


# ---------------------------------------------------------------- conversacion con la pagina

class Canal:
    """Servidor diminuto, solo dentro de este PC, que le pasa los toques a la pagina. La clave cambia cada vez."""

    def __init__(self, origen, al_raton):
        self.clave, self.origen, self.al_raton = secrets.token_urlsafe(18), origen, al_raton
        self.colas, self.cerrojo, self.estado = [], threading.Lock(), {"t": "raton", "bloqueado": False}
        canal = self

        class Peticion(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                pass

            def cabecera(self, codigo, tipo):
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Access-Control-Allow-Origin", canal.origen)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()

            def vale(self, ruta):
                return secrets.compare_digest(self.path.encode(), ("%s?clave=%s" % (ruta, canal.clave)).encode())

            def do_GET(self):
                if not self.vale("/toques"):
                    return self.cabecera(403, "text/plain")
                self.cabecera(200, "text/event-stream")
                cola = queue.Queue()
                with canal.cerrojo:
                    canal.colas.append(cola)
                    cola.put(canal.estado)
                try:
                    while True:
                        try:
                            texto = "data: %s\n\n" % json.dumps(cola.get(timeout=15))
                        except queue.Empty:
                            texto = ": sigo aqui\n\n"
                        self.wfile.write(texto.encode())
                        self.wfile.flush()
                except OSError:
                    pass
                finally:
                    with canal.cerrojo:
                        canal.colas.remove(cola)

            def do_POST(self):
                if not self.vale("/raton"):
                    return self.cabecera(403, "text/plain")
                self.cabecera(204, "text/plain")
                canal.al_raton()

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Peticion)
        self.servidor.daemon_threads = True
        self.puerto = self.servidor.server_address[1]
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def enviar(self, dato):
        with self.cerrojo:
            if dato.get("t") == "raton":
                self.estado = dato
            for c in self.colas:
                c.put(dato)

    def hay_pagina(self):
        with self.cerrojo:
            return bool(self.colas)


# ---------------------------------------------------------------- Windows

def cargar_user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    H, U, I, W, L = wintypes.HWND, wintypes.UINT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
    R = ctypes.POINTER(wintypes.RECT)
    firmas = {
        "GetWindowLongPtrW": (ctypes.c_ssize_t, [H, I]), "SetWindowLongPtrW": (ctypes.c_ssize_t, [H, I, ctypes.c_ssize_t]),
        "SetWindowPos": (wintypes.BOOL, [H, H, I, I, I, I, U]), "PostMessageW": (wintypes.BOOL, [H, U, W, L]),
        "GetForegroundWindow": (H, []), "SetForegroundWindow": (wintypes.BOOL, [H]), "IsWindow": (wintypes.BOOL, [H]),
        "WindowFromPoint": (H, [wintypes.POINT]), "GetAncestor": (H, [H, U]), "GetWindowRect": (wintypes.BOOL, [H, R]),
        "DefWindowProcW": (LRESULT, [H, U, W, L]), "ClipCursor": (wintypes.BOOL, [R]), "GetClipCursor": (wintypes.BOOL, [R]),
        "CreateWindowExW": (H, [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, I, I, I, I, H,
                                wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]),
        "SetLayeredWindowAttributes": (wintypes.BOOL, [H, wintypes.COLORREF, ctypes.c_ubyte, wintypes.DWORD]),
        "SetTimer": (ctypes.c_size_t, [H, ctypes.c_size_t, U, ctypes.c_void_p]), "DestroyWindow": (wintypes.BOOL, [H]),
        "RegisterHotKey": (wintypes.BOOL, [H, I, U, U]), "UnregisterHotKey": (wintypes.BOOL, [H, I]),
        "SetCapture": (H, [H]), "ReleaseCapture": (wintypes.BOOL, []), "PostQuitMessage": (None, [I]),
        "GetMessageW": (I, [ctypes.POINTER(wintypes.MSG), H, U, U]), "DispatchMessageW": (LRESULT, [ctypes.POINTER(wintypes.MSG)]),
        "LoadCursorW": (wintypes.HANDLE, [wintypes.HINSTANCE, ctypes.c_void_p]),
        "RegisterClassW": (wintypes.ATOM, [ctypes.POINTER(WNDCLASS)]),
        "FindWindowW": (H, [wintypes.LPCWSTR, wintypes.LPCWSTR]),
    }
    for nombre, (res, args) in firmas.items():
        f = getattr(u, nombre)
        f.restype, f.argtypes = res, args
    try:
        u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # medidas reales aunque haya escalado
    except AttributeError:
        pass
    return u


def monitores(u):
    lista = []
    tipo = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cada(_h, _dc, r, _l):
        c = r.contents
        lista.append((c.left, c.top, c.right, c.bottom))
        return 1

    u.EnumDisplayMonitors(None, None, tipo(cada), 0)
    return lista


def ventanas(u, titulo):
    halladas = []
    tipo = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cada(h, _l):
        if u.IsWindowVisible(h):
            texto, clase = ctypes.create_unicode_buffer(200), ctypes.create_unicode_buffer(80)
            u.GetWindowTextW(h, texto, 200)
            u.GetClassNameW(h, clase, 80)
            if texto.value.startswith(titulo) and clase.value.startswith("Chrome_WidgetWin"):
                halladas.append(h)
        return True

    u.EnumWindows(tipo(cada), 0)
    return halladas


def navegador():
    for resto in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
        for base in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
            ruta = os.path.join(os.environ.get(base, ""), resto)
            if os.path.isfile(ruta):
                return ruta
    return None


def abrir_navegador(exe, url, x, y, w, h):
    orden = [exe, "--kiosk", url, "--user-data-dir=" + os.path.join(tempfile.gettempdir(), "panel_dz_quiosco"),
             "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
             "--disable-pinch", "--overscroll-history-navigation=0", "--disable-backgrounding-occluded-windows",
             "--disable-features=CalculateNativeWinOcclusion",
             "--window-position=%d,%d" % (x, y), "--window-size=%d,%d" % (w, h)]
    if exe.lower().endswith("msedge.exe"):
        orden += ["--edge-kiosk-type=fullscreen", "--kiosk-idle-timeout-minutes=0"]
    return subprocess.Popen(orden)


def avisar_pantalla_completa(ventana):
    """Le dice a Windows que esta ventana es de pantalla completa, para que baje la barra de tareas de ese monitor."""
    try:
        ole = ctypes.OleDLL("ole32")
        ole.CoInitialize(None)
        clase, interfaz, objeto = GUID(), GUID(), ctypes.c_void_p()
        ole.CLSIDFromString(ctypes.c_wchar_p("{56FDF344-FD6D-11D0-958A-006097C9A090}"), ctypes.byref(clase))
        ole.CLSIDFromString(ctypes.c_wchar_p("{602D4995-B13A-429B-A66E-1935E44F4317}"), ctypes.byref(interfaz))
        ole.CoCreateInstance(ctypes.byref(clase), None, 1, ctypes.byref(interfaz), ctypes.byref(objeto))
        tabla = ctypes.cast(ctypes.cast(objeto, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p)(tabla[3])(objeto)
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, wintypes.HWND, wintypes.BOOL)(tabla[8])(objeto, ventana, 1)
    except Exception as e:
        print("(Windows no ha aceptado el aviso de pantalla completa: %s)" % e)


class Escudo:
    """Ventana casi transparente encima del panel. Recoge toques y clics sin activarse nunca."""

    def __init__(self, u, panel, rect, pantallas, canal, antes):
        self.u, self.panel, self.canal = u, panel, canal
        self.x, self.y, self.w, self.h = rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]
        self.zona, self.fuera = zona_libre(pantallas, rect)
        self.bloqueado, self.pulsado, self.ultima, self.motivo = False, False, antes, ""
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetModuleHandleW.restype, k.GetModuleHandleW.argtypes = wintypes.HMODULE, [wintypes.LPCWSTR]
        self.proc = WNDPROC(self.mensaje)
        c = WNDCLASS()
        c.lpfnWndProc, c.hInstance, c.lpszClassName = self.proc, k.GetModuleHandleW(None), CLASE
        c.hCursor = u.LoadCursorW(None, ctypes.c_void_p(32512))
        u.RegisterClassW(ctypes.byref(c))
        self.hwnd = u.CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_LAYERED, CLASE, "Panel DZ toques",
                                      WS_POPUP, self.x, self.y, self.w, self.h, None, None, c.hInstance, None)
        if not self.hwnd:
            raise OSError("no se ha podido crear la ventana de los toques (%d)" % ctypes.get_last_error())
        u.SetLayeredWindowAttributes(self.hwnd, 0, 1, 2)   # casi invisible, pero recibe los toques
        self.tecla = bool(u.RegisterHotKey(self.hwnd, 1, 0x4003, ord("B")))   # Ctrl+Alt+B, sin repetir
        self.subir()
        u.SetTimer(self.hwnd, 1, 50, None)
        u.SetTimer(self.hwnd, 2, 2000, None)

    def nuestro(self, px, py):
        return self.u.WindowFromPoint(wintypes.POINT(px, py)) == self.hwnd

    def tapa_todo(self):
        x, y, w, h = self.x, self.y, self.w, self.h
        return all(self.nuestro(*p) for p in ((x + w // 2, y + h - 6), (x + 30, y + h - 6), (x + w - 30, y + h - 6), (x + w // 2, y + 4)))

    def subir(self):
        for v in (self.panel, self.hwnd):
            self.u.SetWindowPos(v, wintypes.HWND(-1), self.x, self.y, self.w, self.h, SWP)

    def tocar(self, tipo, ident, px, py):
        self.canal.enviar({"t": tipo, "id": ident, "x": round(min(1, max(0, px / self.w)), 5), "y": round(min(1, max(0, py / self.h)), 5)})

    # ---- raton
    def cambiar_raton(self):
        if not self.bloqueado and not self.zona:
            decir("No hay otra pantalla para el raton: no se puede bloquear.")
            self.canal.enviar({"t": "aviso", "texto": "No hay otra pantalla para el ratón"})
            return
        self.bloqueado = not self.bloqueado
        if self.bloqueado:
            self.encerrar()
        else:
            self.u.ClipCursor(None)
        self.canal.enviar({"t": "raton", "bloqueado": self.bloqueado})
        decir("Raton: " + ("BLOQUEADO, no entra en el panel (%s para soltarlo)" % TECLAS if self.bloqueado else "libre"))

    def encerrar(self):
        r = wintypes.RECT()
        self.u.GetClipCursor(ctypes.byref(r))
        hay = (r.left, r.top, r.right, r.bottom)
        # si el juego ya lo tiene encerrado en un sitio mas pequeno, se respeta
        quiero = comun(hay, self.zona) or self.zona
        if quiero != hay:
            self.u.ClipCursor(ctypes.byref(wintypes.RECT(*quiero)))

    # ---- mensajes de Windows
    def mensaje(self, h, m, wp, lp):
        try:
            r = self.atender(h, m, wp, lp)
            if r is not None:
                return r
        except Exception as e:
            decir("(fallo en la ventana de los toques: %r)" % e)
        return self.u.DefWindowProcW(h, m, wp, lp)

    def atender(self, h, m, wp, lp):
        if m == WM_TIMER:
            if wp == 1:
                if self.bloqueado:
                    self.encerrar()
                delante = self.u.GetForegroundWindow()
                if delante == self.panel:
                    if self.ultima:
                        self.u.SetForegroundWindow(self.ultima)   # por si acaso el navegador se pone delante
                elif delante and delante != h:
                    self.ultima = delante
            elif not self.u.IsWindow(self.panel):
                self.motivo = "El panel se ha cerrado."
                self.u.DestroyWindow(h)
            elif not self.tapa_todo():
                self.subir()
            return 0
        if m == WM_MOUSEACTIVATE or m == WM_POINTERACTIVATE:
            return 3   # recibir el toque sin activarse
        if m in (WM_POINTERDOWN, WM_POINTERUP, WM_POINTERUPDATE):
            # no se deja que Windows lo convierta en raton: el cursor no se mueve de donde esta
            tipo = {WM_POINTERDOWN: "baja", WM_POINTERUP: "sube", WM_POINTERUPDATE: "mueve"}[m]
            if m != WM_POINTERUPDATE or (wp >> 16) & 0x4:
                px, py = ctypes.c_short(lp & 0xFFFF).value - self.x, ctypes.c_short((lp >> 16) & 0xFFFF).value - self.y
                self.tocar(tipo, wp & 0xFFFF, px, py)
            return 0
        if m == WM_POINTERCAPTURECHANGED:
            self.canal.enviar({"t": "cancela", "id": wp & 0xFFFF})
            return 0
        if m in (WM_LBUTTONDOWN, WM_LBUTTONDBLCLK, WM_LBUTTONUP, WM_MOUSEMOVE):
            px, py = ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short((lp >> 16) & 0xFFFF).value
            if m == WM_LBUTTONUP:
                if self.pulsado:
                    self.pulsado = False
                    self.u.ReleaseCapture()
                    self.tocar("sube", 0, px, py)
            elif m == WM_MOUSEMOVE:
                if self.pulsado:
                    self.tocar("mueve", 0, px, py)
            else:
                self.pulsado = True
                self.u.SetCapture(h)
                self.tocar("baja", 0, px, py)
            return 0
        if m == WM_MOUSEWHEEL:
            self.canal.enviar({"t": "rueda", "d": -ctypes.c_short((wp >> 16) & 0xFFFF).value})
            return 0
        if m == WM_HOTKEY or m == WM_RATON:
            self.cambiar_raton()
            return 0
        if m == WM_DESTROY:
            self.u.ClipCursor(None)
            self.u.UnregisterHotKey(h, 1)
            self.u.PostQuitMessage(0)
            return 0
        return None

    def bucle(self):
        m = wintypes.MSG()
        while self.u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            self.u.DispatchMessageW(ctypes.byref(m))


def elegir_pantalla(pantallas, preguntar):
    # la Edge es la mas alargada: 2560x720 (unas 3,5 veces mas ancha que alta)
    edge = [m for m in pantallas if (m[2] - m[0]) / max(1, m[3] - m[1]) >= 2.9]
    if edge and not preguntar:
        return edge[0]
    if not edge and not preguntar:
        print("No encuentro la Xeneon Edge en horizontal.")
    print("En que pantalla quieres el panel?")
    for i, m in enumerate(pantallas, 1):
        nota = "  (principal)" if m[0] == 0 and m[1] == 0 else "  (parece la Edge)" if m in edge else ""
        print("  %d) %d x %d%s" % (i, m[2] - m[0], m[3] - m[1], nota))
    try:
        n = int(input("Numero: "))
        return pantallas[n - 1] if 1 <= n <= len(pantallas) else None
    except (ValueError, EOFError):
        return None


def main():
    if sys.platform != "win32":
        print("Solo para Windows")
        return
    puerto = int(puente.cargar_config(os.path.join(AQUI, "config.json"))["puerto_panel"])
    origen = "http://localhost:%d" % puerto
    try:
        urllib.request.urlopen(origen + "/dz.html", timeout=3).close()
    except Exception:
        print("Primero abre panel.bat y dejalo abierto. Despues vuelve a abrir este.")
        return
    u = cargar_user32()
    pantallas = monitores(u)
    rect = elegir_pantalla(pantallas, "--elegir" in sys.argv)
    if not rect:
        print("No he entendido la pantalla. Vuelve a abrirlo.")
        return
    x, y, w, h = rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1]
    exe = navegador()
    if not exe:
        print("No encuentro Chrome ni Edge.")
        return
    # si quedo abierto un panel de otra vez, se cierra (solo los nuestros)
    viejo = u.FindWindowW(CLASE, None)
    if viejo:
        u.PostMessageW(viejo, WM_CLOSE, 0, 0)
    viejas = [v for v in ventanas(u, "Panel DZ") if u.GetWindowLongPtrW(v, GWL_EXSTYLE) & WS_EX_NOACTIVATE]
    for v in viejas:
        u.PostMessageW(v, WM_CLOSE, 0, 0)
    if viejas or viejo:
        time.sleep(2)

    escudo = None

    def pedir_raton():
        if escudo:
            u.PostMessageW(escudo.hwnd, WM_RATON, 0, 0)

    canal = Canal(origen, pedir_raton)
    antes = u.GetForegroundWindow()
    previas = set(ventanas(u, "Panel DZ"))
    proceso = abrir_navegador(exe, "%s/dz.html?ventana=%d&clave=%s" % (origen, canal.puerto, canal.clave), x, y, w, h)
    ventana = None
    for _ in range(80):
        time.sleep(0.25)
        nuevas = [v for v in ventanas(u, "Panel DZ") if v not in previas]
        if nuevas:
            ventana = nuevas[0]
            break
    if not ventana:
        print("El navegador no ha abierto la ventana del panel.")
        proceso.terminate()
        return
    time.sleep(1.0)
    u.SetWindowLongPtrW(ventana, GWL_EXSTYLE, u.GetWindowLongPtrW(ventana, GWL_EXSTYLE) | WS_EX_NOACTIVATE)
    u.SetWindowPos(ventana, wintypes.HWND(-1), x, y, w, h, SWP)
    avisar_pantalla_completa(ventana)
    if antes:
        u.SetForegroundWindow(antes)
    escudo = Escudo(u, ventana, rect, pantallas, canal, antes)

    def cerrar_todo():
        u.ClipCursor(None)
        u.PostMessageW(ventana, WM_CLOSE, 0, 0)

    # al cerrar esta ventana negra con la X, el raton queda libre y el panel se cierra
    al_salir = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(lambda _e: (cerrar_todo(), False)[1])
    ctypes.windll.kernel32.SetConsoleCtrlHandler(al_salir, True)

    def resumen():
        for _ in range(20):
            if canal.hay_pagina():
                break
            time.sleep(0.5)
        r = wintypes.RECT()
        u.GetWindowRect(ventana, ctypes.byref(r))
        si = lambda b: "si" if b else "NO"
        print()
        print("Pantalla:                 %dx%d en (%d,%d)" % (w, h, x, y))
        print("Ventana del panel:        %dx%d en (%d,%d)" % (r.right - r.left, r.bottom - r.top, r.left, r.top))
        print("Navegador:                " + os.path.basename(exe))
        print("Barra de Windows tapada:  " + si(escudo.tapa_todo()))
        print("Toques conectados:        " + si(canal.hay_pagina()))
        print("Teclas %s:     %s" % (TECLAS, "listas" if escudo.tecla else "NO, las usa otro programa"))
        if escudo.fuera:
            print("Ojo: con el raton bloqueado tampoco llegaras a: " + ", ".join("%dx%d" % (p[2] - p[0], p[3] - p[1]) for p in escudo.fuera))
        print()
        print("Haz clic en el juego una vez. Deja esta ventana abierta (minimizada vale).")
        print("Bloquear o soltar el raton: boton Raton del panel, o %s en el teclado." % TECLAS)
        print("Para cerrar el panel, pulsa Intro aqui. El raton queda libre.", flush=True)
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            return
        u.PostMessageW(escudo.hwnd, WM_CLOSE, 0, 0)

    threading.Thread(target=resumen, daemon=True).start()
    escudo.bucle()
    if escudo.motivo:
        print(escudo.motivo)
    cerrar_todo()
    time.sleep(1.0)
    if proceso.poll() is None:
        proceso.terminate()
    os._exit(0)


if __name__ == "__main__":
    main()
