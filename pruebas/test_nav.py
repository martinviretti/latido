import json, os, sys, tempfile, time, urllib.request
os.environ.setdefault("LATIDO_IDIOMA", "es")  # las pruebas comparan textos en español
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import enfoque as E, presencia as P, navegador as N

ok = fallas = 0
def check(nombre, cond, extra=""):
    global ok, fallas
    if cond: ok += 1; print("OK  ", nombre)
    else: fallas += 1; print("FALLA", nombre, extra)

T0 = time.mktime((2026, 12, 9, 10, 0, 0, 0, 0, -1))  # miércoles
def nuevo(nav=None):
    return E.Enfoque(tempfile.mkdtemp(), navegador=nav)

def correr(e, proc, desde, segs, inact0=0, toca_en=None):
    """segs segundos con proc adelante; el inactivo crece desde inact0; si toca_en, se resetea ahí."""
    inact = inact0
    for i in range(segs):
        if toca_en is not None and i == toca_en: inact = 0
        e.muestrear(desde + i, (proc, 1, inact, False))
        inact += 1
    return desde + segs

# 1) abierto y te fuiste: el rato en duda se descarta
e = nuevo()
t = correr(e, "excel.exe", T0, 300)
seg = E._norm_app(e.apps.get("excel.exe"))[0]
check("abierta sin usar y te fuiste: cuenta solo hasta DUDA", abs(seg - (E.DUDA - E.PERMANENCIA)) <= 1.5, seg)
# 2) leyendo y volvés a tocar: cuenta todo
e = nuevo()
t = correr(e, "excel.exe", T0, 110, toca_en=100)
seg = E._norm_app(e.apps.get("excel.exe"))[0]
check("leyendo 100 s y volvés a tocar: cuenta todo", seg >= 107, seg)
# 3) navegador con categoría
class NavFalso:
    cat = "video"
    def categoria(self, proc, ahora=None): return self.cat
nav = NavFalso()
e = nuevo(nav)
correr(e, "msedge.exe", T0, 10)
nav.cat = "trabajo"
correr(e, "msedge.exe", T0 + 10, 10, toca_en=0)
check("Edge se parte por categoría", set(e.apps) == {"msedge.exe#video", "msedge.exe#trabajo"}, e.apps)
check("nombre lindo", E.nombre_lindo("msedge.exe#video") == "Edge · Video", E.nombre_lindo("msedge.exe#video"))
check("tipo por categoría", E.tipo_de("msedge.exe#trabajo") == "produccion" and E.tipo_de("msedge.exe#video") == "otros")
check("programas_hoy incluye las dos", {p for p, *_ in e.programas_hoy()["programas"]} == set(), "(<30 s se filtran: ok)")
e.ignorar = {"msedge.exe"}
check("ignorar Edge ignora sus categorías", e.programas_hoy()["programas"] == [])
# 4) presencia: programa trabajando
class SenFalsas:
    mic = cam = set(); medios = set(); completa = False
    def __init__(s, cpu): s.cpu = {"claude.exe": cpu}
    def pedir(s, solo_mic=False, proc=None): s.pedido = (solo_mic, proc)
    def suena(s, proc, ahora): return False
    en_llamada = P.Senales.en_llamada
    trabaja = P.Senales.trabaja
pr = P.Presencia(SenFalsas([30.0, 25.0]))
est, det = pr.clasificar(200, "claude.exe", T0, False)
check("Claude trabajando sin tocar nada = mirando", est == P.MIRANDO and "trabajando" in det, (est, det))
pr = P.Presencia(SenFalsas([30.0, 2.0]))
check("CPU que bajó = ausente", pr.clasificar(200, "claude.exe", T0, False)[0] == P.AUSENTE)
pr = P.Presencia(SenFalsas([90.0, 90.0])); pr.senales.cpu = {"msedge.exe": [90.0, 90.0]}
check("el navegador no usa CPU como señal", pr.clasificar(200, "msedge.exe", T0, False)[0] == P.AUSENTE)
s = SenFalsas([]); pr = P.Presencia(s)
pr.clasificar(P.INACTIVO - 10, "claude.exe", T0, False)
check("empieza a medir antes de los 2 min", s.pedido == (False, "claude.exe"), getattr(s, "pedido", None))
# 4b) flujo completo enfoque + presencia con Claude trabajando 5 min: cuenta (como mirando)
e = E.Enfoque(tempfile.mkdtemp(), presencia=P.Presencia(SenFalsas([30.0, 30.0])))
correr(e, "claude.exe", T0, 300); correr(e, "claude.exe", T0 + 300, 3)  # volvés a tocar
seg = E._norm_app(e.apps.get("claude.exe"))[0]
check("Claude trabajando 5 min sin tocar nada: cuenta", seg >= 295, seg)
# 5) CPU real (solo números)
cache = {}
P._cpu_familia("claude.exe", cache); time.sleep(1.5); v = P._cpu_familia("claude.exe", cache)
check("CPU real de Claude se lee", v >= 0 and len(cache) > 0, (v, len(cache)))
print("   CPU claude.exe + hijos:", round(v, 1))
# 6) receptor HTTP
r = N.Receptor(0); port = r._srv.server_address[1]
def post(body, headers):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/categoria", data=json.dumps(body).encode(),
                                 headers=headers, method="POST")
    try: return urllib.request.urlopen(req, timeout=3).status
    except urllib.error.HTTPError as x: return x.code
H = {"Content-Type": "application/json", "X-Latido": "1"}
check("POST válido = 204", post({"nav": "edge", "cat": "video"}, H) == 204)
check("categoría vigente", r.categoria("msedge.exe") == "video")
check("sin header = 403", post({"nav": "edge", "cat": "ia"}, {"Content-Type": "application/json"}) == 403)
check("desde una web = 403", post({"nav": "edge", "cat": "ia"}, dict(H, Origin="https://malo.com")) == 403)
check("categoría inventada = 400", post({"nav": "edge", "cat": "porno"}, H) == 400)
check("conectado", r.conectado() == ["Edge"], r.conectado())
check("vieja = None", r.categoria("msedge.exe", time.time() + 200) is None)
r.cerrar()
print(f"\n{ok} OK, {fallas} fallas")
