"""Pruebas de los proveedores de IA del planificador (ia.py) con servidores y proveedores falsos.
No llama a ninguna IA real ni toca config.json: la bóveda de keys es en memoria, salvo una prueba
que escribe y borra una credencial descartable para comprobar el Administrador de credenciales."""
import json, os, sys, tempfile, threading, time, uuid
os.environ.setdefault("LATIDO_IDIOMA", "es")  # las pruebas comparan textos en español
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
os.environ.setdefault("LATIDO_DATOS", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for v in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(v, None)
import ia as IA

ok = fallas = 0
def check(nombre, cond, extra=""):
    global ok, fallas
    if cond: ok += 1; print("OK  ", nombre)
    else: fallas += 1; print("FALLA", nombre, extra)

PLAN = {"dia": "hoy", "tareas": [{"id": "", "titulo": "Informe", "desc": "", "inicio": "10:00",
                                  "minutos": 60}], "nota": "Listo"}

# ------------------------------------------------------------ servidor falso (Anthropic + OpenAI)
class Falso(BaseHTTPRequestHandler):
    modo = "ok"
    visto = {}
    def log_message(self, *a): pass
    def do_POST(self):
        cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Falso.visto = {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                       "cuerpo": cuerpo}
        if Falso.modo == "lento":
            time.sleep(3)
        if Falso.modo == "401":
            return self._json(401, {"error": {"type": "authentication_error", "message": "invalid x-api-key"}})
        texto = "```json\n" + json.dumps(PLAN) + "\n```" if Falso.modo == "ok" else "{roto}"
        if self.path.endswith("/v1/messages"):
            self._json(200, {"content": [{"type": "text", "text": texto}]})
        else:
            self._json(200, {"choices": [{"message": {"content": texto}}]})
    def _json(self, code, d):
        b = json.dumps(d).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

srv = ThreadingHTTPServer(("127.0.0.1", 0), Falso)
srv.handle_error = lambda *a: None  # el cliente que cortó por timeout no es un error del test
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}"

IA.BOVEDA = IA._BovedaMemoria()

# 1) config
c = IA.config(None)
check("por defecto Claude Code", c["proveedor"] == "claude_code")
check("proveedor inventado -> por defecto", IA.config({"proveedor": "x"})["proveedor"] == "claude_code")
check("modelo por defecto de cada uno", c["anthropic"]["modelo"] and c["openai"]["url"].endswith("/v1"))
check("la config no tiene keys", "key" not in json.dumps(c).lower(), c)

# 2) credenciales: entorno manda sobre la bóveda
IA.guardar_key("anthropic", "  sk-guardada  ")
check("key guardada (y recortada)", IA.leer_key("anthropic") == "sk-guardada")
check("origen = guardada", IA.origen_key("anthropic") == "guardada")
os.environ["ANTHROPIC_API_KEY"] = "sk-entorno"
check("la variable de entorno manda", IA.leer_key("anthropic") == "sk-entorno" and
      IA.origen_key("anthropic") == "entorno")
del os.environ["ANTHROPIC_API_KEY"]
try: IA.guardar_key("anthropic", "  "); vacia = False
except IA.ErrorIA: vacia = True
check("key vacía = error", vacia)

# 3) API de Anthropic contra el servidor falso
cfg = {"proveedor": "anthropic", "anthropic": {"url": URL, "modelo": "modelo-x"}}
p = IA.crear(cfg)
d = IA.extraer_json(p.generar("SIS", "hola", timeout=5))
check("anthropic: plan ok (con ```json)", d == PLAN, d)
v = Falso.visto
check("anthropic: endpoint, key y versión", v["path"] == "/v1/messages" and v["headers"].get("x-api-key")
      == "sk-guardada" and v["headers"].get("anthropic-version") == "2023-06-01", v["headers"])
check("anthropic: system y modelo", v["cuerpo"]["system"] == "SIS" and v["cuerpo"]["model"] == "modelo-x")
Falso.modo = "401"
try: p.generar("S", "m", timeout=5); err = ""
except IA.ErrorIA as e: err = str(e)
check("anthropic: 401 legible", "401" in err and "invalid x-api-key" in err, err)
IA.borrar_key("anthropic")
try: IA.crear(cfg).generar("S", "m", timeout=5); err = ""
except IA.ErrorIA as e: err = str(e)
check("anthropic: sin key no llama", "falta la API key" in err, err)

# 4) compatible OpenAI (sin key, como Ollama) y con key
Falso.modo = "ok"
cfg = {"proveedor": "openai", "openai": {"url": URL + "/v1/", "modelo": "llama-x"}}
d = IA.extraer_json(IA.crear(cfg).generar("SIS", "hola", timeout=5))
v = Falso.visto
check("openai: plan ok", d == PLAN)
check("openai: endpoint y mensajes", v["path"] == "/v1/chat/completions" and
      [m["role"] for m in v["cuerpo"]["messages"]] == ["system", "user"], v)
check("openai: sin key no manda Authorization", "authorization" not in v["headers"])
IA.guardar_key("openai", "sk-oa")
IA.crear(cfg).generar("S", "m", timeout=5)
check("openai: con key manda Bearer", Falso.visto["headers"].get("authorization") == "Bearer sk-oa")
IA.borrar_key("openai")
Falso.modo = "lento"
t0 = time.monotonic()
try: IA.crear(cfg).generar("S", "m", timeout=1); err = ""
except IA.ErrorIA as e: err = str(e)
check("timeout corta y avisa", err and time.monotonic() - t0 < 2.5, (err, time.monotonic() - t0))
try: IA.crear({"proveedor": "openai", "openai": {"url": "http://127.0.0.1:9"}}).generar("S", "m", timeout=2); err = ""
except IA.ErrorIA as e: err = str(e)
check("servidor apagado = error legible", "no me pude conectar" in err or "tardó" in err, err)

# 5) prueba de conexión
Falso.modo = "ok"
okp, msg = IA.probar(cfg, timeout=5)
check("probar: ok", okp and "Responde bien" in msg, msg)
Falso.modo = "roto"
okp, msg = IA.probar(cfg, timeout=5)
check("probar: JSON roto = falla", not okp and "JSON" in msg, msg)

# 6) planificador: usa el proveedor elegido y cae al plan local si falla
import voz as VOZ
class ProvFalso(IA.Proveedor):
    id = "falso"
    def __init__(s, respuesta=None, error=None): s.r, s.e = respuesta, error
    def generar(s, sistema, mensaje, timeout=IA.TIMEOUT):
        s.sistema, s.mensaje = sistema, mensaje
        if s.e: raise s.e
        return s.r
original = IA.crear
def con(prov):
    IA.crear = lambda cfg: prov
    pl = VOZ.Planificador(); pl.cfg_ia = {"proveedor": "anthropic"}
    salida = []
    pl.listo.connect(salida.append)
    return pl, salida
pend = [{"id": "a1", "titulo": "Mails", "estimado": 20}]
prov = ProvFalso(respuesta=json.dumps(PLAN))
pl, salida = con(prov)
pl._correr(pl._gen, "informe a las diez", pend, None)
r = salida[-1]
check("plan con el proveedor", r["origen"] == "falso" and r["tareas"][0]["titulo"] == "Informe", r)
check("nombre del proveedor en el resultado", r["proveedor"] == "Claude (API)", r.get("proveedor"))
check("el pedido lleva pendientes y texto", '"a1"' in prov.sistema and "informe a las diez" in prov.mensaje)
pl, salida = con(ProvFalso(error=IA.ErrorIA("HTTP 500")))
pl._correr(pl._gen, "reunión 30 minutos a las 11", [], None)
r = salida[-1]
check("si falla: plan local", r["origen"] == "local" and r["tareas"] and r["error"] == "HTTP 500", r)
pl, salida = con(ProvFalso(respuesta="no sé"))
pl._correr(pl._gen, "mails 20 minutos", [], None)
check("respuesta sin JSON: plan local", salida[-1]["origen"] == "local", salida[-1])
actual = {"dia": "hoy", "tareas": PLAN["tareas"]}
pl, salida = con(ProvFalso(error=IA.ErrorIA("caído")))
pl._correr(pl._gen, "movelo a las 12", [], actual)
check("corrección sin IA: queda el plan como estaba", salida[-1]["tareas"] == PLAN["tareas"])
pl, salida = con(ProvFalso(error=IA.ErrorIA("x")))
g = pl._gen; pl.cancelar()
pl._correr(g, "algo", [], None)
check("cancelado: no emite nada", salida == [])
IA.crear = original

# 7) Claude Code: con un "claude" falso (.cmd) que devuelve JSON o falla por stderr
if sys.platform == "win32":
    carpeta = Path(tempfile.mkdtemp())
    bueno, malo = carpeta / "bueno.cmd", carpeta / "malo.cmd"
    bueno.write_text('@more >nul\r\n@echo {"is_error": false, "result": "{\\"ok\\": true}"}\r\n', "utf-8")
    malo.write_text("@more >nul\r\n@echo Claude Code 1.0 is older than the minimum version 1>&2\r\n@exit /b 1\r\n", "utf-8")
    exe_orig = IA.exe_claude
    IA.exe_claude = lambda: str(bueno)
    try: r = IA.extraer_json(IA.ClaudeCode("sonnet").generar("S", "m", timeout=20)); err = ""
    except Exception as e: r, err = None, str(e)
    check("claude code: lee el envoltorio JSON", r == {"ok": True}, (r, err))
    IA.exe_claude = lambda: str(malo)
    try: IA.ClaudeCode("sonnet").generar("S", "m", timeout=20); err = ""
    except IA.ErrorIA as e: err = str(e)
    check("claude code: muestra el motivo de stderr", "older than the minimum" in err, err)
    IA.exe_claude = lambda: None
    try: IA.ClaudeCode().generar("S", "m"); err = ""
    except IA.ErrorIA as e: err = str(e)
    check("claude code: sin el comando = error legible", "no encontré" in err, err)
    IA.exe_claude = exe_orig

# 8) Administrador de credenciales real (credencial descartable que se borra al final)
if sys.platform == "win32":
    b = IA._BovedaWindows()
    nombre = f"LatidoPrueba/{uuid.uuid4().hex}"
    try:
        b.guardar(nombre, "clave-ñ-123")
        check("Windows: guarda y lee", b.leer(nombre) == "clave-ñ-123")
    finally:
        b.borrar(nombre)
    check("Windows: borrada", b.leer(nombre) is None)

# --- elegir el Claude Code más nuevo (el del PATH puede estar viejo)
check("versión: lee '2.1.345 (Claude Code)'", IA._version("2.1.345 (Claude Code)") == (2, 1, 345))
check("versión: texto raro = ()", IA._version("sin versión") == ())
cand_orig = IA.candidatos_claude
IA.candidatos_claude = lambda: [((2, 1, 168), "viejo.exe"), ((2, 1, 345), "app.exe"), ((), "raro.exe")]
IA._EXE.update(ruta=None, t=0.0)
check("elige el más nuevo", IA.exe_claude() == "app.exe", IA._EXE)
IA.candidatos_claude = lambda: []
IA._EXE.update(ruta=None, t=0.0)
check("sin Claude Code = None", IA.exe_claude() is None)
IA.candidatos_claude = cand_orig
IA._EXE.update(ruta=None, t=0.0)
reales = IA.candidatos_claude()
print("   Claude Code en esta PC:", [(".".join(map(str, v)) or "?", Path(r).parent.name) for v, r in reales])

srv.shutdown()
print(f"\n{ok} OK, {fallas} fallas")
sys.exit(1 if fallas else 0)
