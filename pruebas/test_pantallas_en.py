"""Recorre offscreen todas las pantallas de Latido en inglés y junta cada texto visible
(etiquetas, botones, tooltips, menús, lo que se dibuja, los .md). Falla si alguno parece español
o si alguna pantalla tira un error. Datos de ejemplo en una carpeta temporal.
Uso: python pruebas/test_pantallas_en.py [salida.json]"""
import json, os, sys, time, re, traceback
from pathlib import Path
os.environ["LATIDO_IDIOMA"] = "en"
PROY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROY)); sys.path.insert(0, str(PROY / "herramientas" / "recorrido"))
from comun import preparar
L, RAIZ = preparar("actual", screens=[{"name": "s1", "x": 0, "y": 0, "width": 1280, "height": 900,
                                        "logicalDpi": 96, "dpr": 1}],
                   cfg_extra={"x": 1150, "bottom": 850, "encima": True, "personaje": "claude"})
assert L.INGLES, "no está en inglés"
from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import (QApplication, QMenu, QLabel, QPushButton, QLineEdit, QTextEdit, QCheckBox, QWidget)
from PySide6.QtTest import QTest
VOZ_REAL = L.VOZ
L.VOZ = None
L.IA.BOVEDA = L.IA._BovedaMemoria()
TEXTOS = {}  # texto -> origen
ERRORES = []

def anotar(t, origen):
    if t and isinstance(t, str) and t.strip():
        TEXTOS.setdefault(t, origen)

_dt = QPainter.drawText
def drawText(self, *a):
    for x in a:
        if isinstance(x, str):
            anotar(x, "painter")
    return _dt(self, *a)
try:
    QPainter.drawText = drawText
except Exception as e:
    print("no pude interceptar drawText:", e)

class AtajosFalso(L.QObject):
    disparo = L.Signal(str); soltado = L.Signal(str, float)
    def __init__(self, atajos):
        super().__init__(); self.ok, self.fallidos, self.textos = set(atajos), [], dict(atajos)
    def texto(self, n): return self.textos.get(n, "")
L.Atajos = AtajosFalso
if L.PRES is not None:
    class _SinPres:
        def __init__(self, *a, **k): raise RuntimeError("sin presencia")
    L.PRES.Presencia = _SinPres
os.startfile = lambda p: None
MENUS = []
class MenuFalso(QMenu):
    def exec(self, *a, **k): MENUS.append(self)
L.QMenu = MenuFalso
app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setStyleSheet(L.QSS); app.setFont(QFont(L.FUENTE, 10))

def paso(n=4):
    for _ in range(n):
        app.processEvents(); QTest.qWait(15)

def juntar(origen):
    for w in app.allWidgets():
        try:
            if isinstance(w, (QLabel,)):
                anotar(w.text(), origen)
            if isinstance(w, (QPushButton, QCheckBox)):
                anotar(w.text(), origen)
            if isinstance(w, (QLineEdit, QTextEdit)):
                anotar(w.placeholderText(), origen + ":placeholder")
            anotar(w.toolTip(), origen + ":tooltip")
            anotar(w.windowTitle(), origen + ":title")
        except RuntimeError:
            pass
    for m in MENUS:
        for a in m.actions():
            anotar(a.text(), origen + ":menu")

def intentar(nombre, fn):
    try:
        fn(); paso(); juntar(nombre)
    except Exception:
        ERRORES.append((nombre, traceback.format_exc()))

ctrl = L.Control(app)
L.VOZ = VOZ_REAL
d = ctrl.dia
E = ctrl.enfoque
ahora = time.time()
a = d.nueva("Report X", "notes", 45, False); d.empezar(a); a["segs"] = [[ahora - 21 * 60, None]]
a["apps"] = {"excel.exe": 760.0, "ms-teams.exe": 230.0, "claude.exe": 180.0, "msedge.exe#trabajo": 70.0, "olk.exe": 50, "code.exe": 40}
b = d.nueva("Mail", "", 20, False); b["segs"] = [[ahora - 5000, ahora - 4300]]; b["estado"] = "pausa"
c = d.nueva("Meeting X", "", 30, False, hora="16:00")
p2 = d.nueva("Over", "", 5, False); p2["segs"] = [[ahora - 4000, ahora - 3000]]; p2["estado"] = "pausa"
h = d.nueva("Daily", "", 15, False); h["segs"] = [[ahora - 9000, ahora - 8000]]; d.terminar(h)
for i in range(6):
    d.nueva(f"T{i}", "", 30, False)
ctrl.cambio(); paso()
juntar("inicio")
# rótulos (mouse y voz)
for esc_ in ("", "abriendo", "grabando", "procesando"):
    def f(esc_=esc_):
        ctrl.escucha = esc_
        ctrl.rotulos.pedir(por_mouse=True, ya=True); ctrl.rotulos.show(); ctrl.rotulos.repaint()
        ctrl.columna.repaint()
    intentar("rotulos-" + (esc_ or "mouse"), f)
ctrl.escucha = ""
intentar("menu_corazon", lambda: ctrl.menu_corazon(QPoint(900, 500)))
intentar("menu_tarea_activa", lambda: ctrl.menu_tarea(a, QPoint(900, 500)))
intentar("menu_tarea_pausa", lambda: ctrl.menu_tarea(b, QPoint(900, 500)))
intentar("menu_tarea_plan", lambda: ctrl.menu_tarea(c, QPoint(900, 500)))
intentar("menu_ocultas", lambda: ctrl.menu_ocultas(QPoint(900, 500)))
for pag in ("hoy", "enfoque", "semana", "historial", "ajustes", "privacidad"):
    def f(pag=pag):
        ctrl.abrir_enfoque(pag); paso(6)
        v = ctrl.ventana_enfoque; v.ir(pag); v.repaint()
        for w in v.findChildren(QWidget): w.repaint()
    intentar("panel-" + pag, f)
v = ctrl.ventana_enfoque
def ajustes_extra():
    v.ir("ajustes"); v._plegar_fino(); v._medir()
    for k in list(v.ia_chips):
        v._ia_elegir(k); juntar("ia-" + k)
    v._ia_resultado(True, "ok"); v._estado_nav(); v._ayuda_nav()
    v.ir("privacidad"); v._borrar(); juntar("borrar1")
    v._volver_borrar()
intentar("ajustes-extra", ajustes_extra)
def semana_ant():
    v.ir("semana"); v._mover(-7)
intentar("semana-anterior", semana_ant)
intentar("panel-cerrar", lambda: v.close())
for t_ in (a, b, c, h, p2):
    def f(t_=t_):
        ctrl.abrir_tarea(t_, 100); paso(); ctrl.tarjeta.repaint(); juntar("tarjeta-" + t_["titulo"]); ctrl.tarjeta.close()
    intentar("tarjeta", f)
def nueva():
    ctrl.dialogo_nueva(False); paso(); tj = ctrl.tarjeta
    tj._decir_listo("Thing", 30); juntar("nueva"); tj.close()
    ctrl.dialogo_nueva(True); paso(); tj = ctrl.tarjeta
    tj._decir_listo("Thing", 30); tj.titulo.setText("X"); tj._principal(); juntar("nueva-plan"); tj.close()
intentar("dialogo_nueva", nueva)
def plan():
    ctrl.abrir_plan(); paso(6); pl = ctrl.plan
    juntar("plan-entrada")
    pl._armar(); juntar("plan-vacio")
    pl._modo("pensando"); pl._pensando_tic(); juntar("plan-pensando")
    res = {"tareas": [{"titulo": "A", "inicio": "09:00", "minutos": 60}, {"titulo": "B", "inicio": "09:30", "minutos": 30}],
           "origen": "local", "error": "boom", "dia": "manana"}
    pl._respuesta(res); juntar("plan-propuesta")
    pl._modo("pensando", corrigiendo=True); pl._respuesta(dict(res)); juntar("plan-corr")
    pl._modo("pensando", corrigiendo=True); pl._respuesta({"tareas": []}); juntar("plan-corr-vacio")
    pl._modo("pensando"); pl.caja_prop.hide(); pl._respuesta({"tareas": []}); juntar("plan-vacio2")
    pl.close()
intentar("plan", plan)
def resumen():
    ctrl.abrir_resumen(); paso(6)
    w = ctrl.resumen; w.repaint()
    for x in w.findChildren(QWidget): x.repaint()
    juntar("resumen"); w.mover(-1); juntar("resumen-ant"); w.close()
intentar("resumen", resumen)
def ayuda():
    ctrl.mostrar_ayuda(); paso(); ctrl.ayuda.repaint()
    for x in ctrl.ayuda.findChildren(QWidget): x.repaint()
    juntar("ayuda"); ctrl.ayuda.close()
    ctrl.mostrar_ayuda_texto(); ctrl.bienvenida()
intentar("ayuda", ayuda)
def avisos():
    a["segs"] = [[time.time() - 46 * 60, None]]; a["aviso_est"] = None
    c["hora"] = time.strftime("%H:%M"); c["aviso_hora"] = None
    ctrl._avisos()
    a["seguis_t"] = 0; a["segs"] = [[time.time() - 30 * 60, None]]
    a["apps"] = {"excel.exe": 1200.0, "ms-teams.exe": 200.0}
    t0 = time.time()
    ctrl._recientes = [(t0 - 590 + i * 10, "spotify.exe", 10.0, a["id"]) for i in range(59)]
    ctrl._revisar_seguis(t0)
    ctrl.empezar(b, avisar=True)
    ctrl.terminar(p2) if hasattr(ctrl, "terminar") else None
    ctrl.borrar(c) if hasattr(ctrl, "borrar") else None
    ctrl.hablar() if ctrl.voz is None else None
    ctrl._voz_fallo(ctrl.PTT, L.tr("No te entendí"))
    if ctrl.enfoque is None: ctrl.abrir_enfoque()
    for x in ("<b>a</b>",): ctrl._avisar(x, L.AZUL, "listo")
intentar("avisos", avisos)
def comandos():
    for frase in ("what do I have today", "pause everything", "finish the zzz report", "pause qqq", "start foo bar now", "new task check email 20 minutes",
                  "plan my day", "blah", "mm"):
        try:
            ctrl.ejecutar_comando(frase); paso(2); juntar("cmd:" + frase)
        except Exception:
            ERRORES.append(("cmd " + frase, traceback.format_exc()))
intentar("comandos", comandos)
def pregunta():
    for tipo in ("mirando", "reunion"):
        bp = L.BurbujaPregunta(ctrl, {"id": tipo, "tipo": tipo, "proc": "msedge.exe#video", "segundos": 1500,
                                      "clave": "k", "buf": []}); bp.show(); paso(); juntar("pregunta-" + tipo); bp.close()
intentar("pregunta", pregunta)
def textos_enf():
    anotar(ctrl.texto_enfoque(), "texto_enfoque")
    anotar(L.md_dia(ctrl.dia), "md_dia")
    L.escribir_indice(); anotar((L.HIST / "historial.md").read_text("utf-8"), "historial.md")
    for f_ in (L.texto_resta(60), L.texto_resta(-60), L.fecha_larga(L.date.today())):
        anotar(f_, "fmt")
    for t_ in d.tareas: anotar(L.texto_estado(t_), "texto_estado")
intentar("textos", textos_enf)
paso(); juntar("final")
SOSPECHA = re.compile(r"[áéíóúñ¿¡«»]|\b(de|tu|que|la|el|las|los|en|con|para|por|una|un|hoy|semana|tarea|tareas|hecha|hechas|sin|más|todavía|tocá|mantené)\b", re.I)
IGNORAR = re.compile(r"^(Clawd|Latido|LATIDO|Español)$")  # nombres propios; los idiomas van en su idioma
sosp = {t: o for t, o in TEXTOS.items() if SOSPECHA.search(t) and not IGNORAR.match(t)}
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(json.dumps({"total": len(TEXTOS), "sospechosos": sosp, "errores": ERRORES,
                                             "todos": TEXTOS}, ensure_ascii=False, indent=1), "utf-8")
print("textos:", len(TEXTOS), "sospechosos:", len(sosp), "errores:", len(ERRORES))
for t, o in sosp.items(): print("  [", o, "]", t[:200].replace("\n", " | "))
for n, e in ERRORES: print("ERROR", n, e[-600:])
fallas = (1 if sosp else 0) + (1 if ERRORES else 0) + (0 if len(TEXTOS) > 300 else 1)
print(f"\n{3 - fallas} OK, {fallas} fallas")
sys.stdout.flush(); os._exit(1 if fallas else 0)
