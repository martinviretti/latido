"""Navegador: qué TIPO de sitio tenés adelante en Edge / Chrome (trabajo, video, redes...).

La extensión de la carpeta `extension_navegador/` (opcional, la cargás vos) decide la categoría adentro
del navegador, con una lista de dominios, y le manda a Latido SOLO la categoría: nunca la
dirección, el dominio ni el título. Latido la escucha en 127.0.0.1 (no sale de tu PC).
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from idioma import tr

PUERTO = 47615
FRESCO = 75          # s: la extensión avisa cada 30 s; más viejo que esto, no le creo
# categoría -> (nombre para mostrar, tipo de trabajo de enfoque). La categoría es el id que manda la
# extensión y que se guarda en disco ("msedge.exe#video"): solo el nombre para mostrar se traduce.
CATEGORIAS = {
    "trabajo": (tr("Trabajo"), "produccion"),
    "ia": (tr("IA"), "produccion"),
    "comunicacion": (tr("Correo y chat"), "comunicacion"),
    "consulta": (tr("Búsqueda y docs"), "navegacion"),
    "video": (tr("Video"), "otros"),
    "redes": (tr("Redes"), "otros"),
    "noticias": (tr("Noticias"), "otros"),
    "compras": (tr("Compras"), "otros"),
    "otro": (tr("Otros sitios"), "navegacion"),
}
NAVEGADORES = {"edge": "msedge.exe", "chrome": "chrome.exe"}


class Receptor:
    """Servidor mínimo en 127.0.0.1: POST /categoria {"nav": "edge", "cat": "video"}."""

    def __init__(self, puerto=PUERTO):
        self.ultimo = {}          # proceso -> (categoría, momento)
        self.visto = 0.0          # último aviso de cualquier navegador
        self.error = None
        self._srv = None
        receptor = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):  # con pythonw no hay consola: no escribir nada
                pass

            def _responder(self, codigo):
                self.send_response(codigo)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_OPTIONS(self):  # sin CORS: una página web no puede mandarme nada
                self._responder(403)

            def do_GET(self):
                self._responder(404)

            def do_POST(self):
                # primero leer el cuerpo (si no, Windows corta la conexión al responder antes)
                try:
                    largo = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    largo = -1
                if not 0 <= largo <= 512:
                    self.close_connection = True
                    return self._responder(413 if largo > 512 else 400)
                cuerpo = self.rfile.read(largo) if largo else b""
                origen = self.headers.get("Origin", "")
                if (self.path != "/categoria" or self.headers.get("X-Latido") != "1"
                        or (origen and not origen.startswith(("chrome-extension://", "extension://")))):
                    return self._responder(403)
                try:
                    d = json.loads(cuerpo or b"{}")
                    proc = NAVEGADORES.get(d.get("nav"))
                    cat = d.get("cat")
                except Exception:
                    return self._responder(400)
                if proc is None or cat not in CATEGORIAS:
                    return self._responder(400)
                receptor.recibir(proc, cat)
                self._responder(204)

        try:
            self._srv = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
            self._srv.daemon_threads = True
            threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        except OSError as e:  # puerto ocupado: sigo sin navegador, como antes
            self.error = str(e)

    def recibir(self, proc, cat, ahora=None):
        ahora = time.time() if ahora is None else ahora
        self.ultimo[proc] = (cat, ahora)
        self.visto = ahora

    def categoria(self, proc, ahora=None):
        """Categoría vigente del navegador `proc`, o None si no hay extensión o está vieja."""
        ahora = time.time() if ahora is None else ahora
        x = self.ultimo.get(proc)
        if x and ahora - x[1] <= FRESCO:
            return x[0]
        return None

    def conectado(self, ahora=None):
        """Nombres de los navegadores que avisaron en los últimos 10 minutos."""
        ahora = time.time() if ahora is None else ahora
        inv = {v: k for k, v in NAVEGADORES.items()}
        return sorted(inv[p].capitalize() for p, (_, t) in self.ultimo.items() if ahora - t <= 600)

    def cerrar(self):
        if self._srv is not None:
            try:
                self._srv.shutdown()
                self._srv.server_close()
            except Exception:
                pass
