"""Saca las capturas del recorrido con un Latido real, offscreen y con datos de ejemplo
(carpeta temporal: no toca tus datos). Uso: python capturas_tour.py  y después  python gen_tour.py"""
import json, os, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from comun import preparar

ESTILO = sys.argv[1] if len(sys.argv) > 1 else "90s"
TAM = sys.argv[2] if len(sys.argv) > 2 else "normal"
L, RAIZ = preparar(ESTILO, screens=[{"name": "s1", "x": 0, "y": 0, "width": 1280, "height": 752,
                                      "logicalDpi": 96, "dpr": 1}],
                   cfg_extra={"x": 1150, "bottom": 700, "encima": True, "personaje": "claude", "tamano": TAM})
print("ENF:", L.ENF, getattr(L, "ENF_ERROR", ""))
from PySide6.QtCore import Qt, QPoint, QRect
from PySide6.QtGui import QFont, QPixmap, QPainter, QColor
from PySide6.QtWidgets import QApplication, QMenu
from PySide6.QtTest import QTest

SAL = Path(__file__).parent / "capturas"
SAL.mkdir(exist_ok=True)
L.VOZ = None
L.IA.BOVEDA = L.IA._BovedaMemoria()  # no leer tus keys reales


class AtajosFalso(L.QObject):
    disparo = L.Signal(str)
    soltado = L.Signal(str, float)

    def __init__(self, atajos):
        super().__init__()
        self.ok, self.fallidos, self.textos = set(atajos), [], dict(atajos)

    def texto(self, n):
        return self.textos.get(n, "")


L.Atajos = AtajosFalso
if L.PRES is not None:
    class _SinPres:
        def __init__(self, *a, **k):
            raise RuntimeError("sin presencia en la prueba")
    L.PRES.Presencia = _SinPres
os.startfile = lambda p: None
MENU = []


class MenuFalso(QMenu):
    def exec(self, *a, **k):
        MENU.append(self)


L.QMenu = MenuFalso
app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setStyleSheet(L.QSS)
app.setFont(QFont(L.FUENTE, 10))


def paso(n=4):
    for _ in range(n):
        app.processEvents()
        QTest.qWait(15)


ctrl = L.Control(app)
import random
from datetime import date, timedelta
random.seed(7)
d = ctrl.dia
E = ctrl.enfoque
E.fin_de_semana = lambda f=None: False
# --- días anteriores de la semana (lunes a ayer)
hoy = E.fecha
lunes = L.ENF.lunes_de(hoy)
f = lunes
while f < hoy:
    mins = {}
    for h in range(9, 18):
        for m in range(60):
            k = f"{h:02d}:{m:02d}"
            if h == 13:
                continue
            if h == 11:
                mins[k] = [0, 0, 60, 0, 0]
            else:
                salto = random.random() < (0.35 if h < 11 else 0.2 if h < 13 else 0.5 if h < 15 else 0.95)
                mins[k] = [random.randint(1, 5) if salto else 0, 55, 0, 0, 0]
    apps = {"excel.exe": [9000, 40, 0], "claude.exe": [6000, 30, 0], "ms-teams.exe": [5400, 60, 3600],
            "msedge.exe#trabajo": [3600, 30, 0], "olk.exe": [2400, 50, 0], "msedge.exe#video": [600, 5, 0]}
    E._ruta(f).write_text(json.dumps({"minutos": mins, "apps": apps}), "utf-8")
    f += timedelta(days=1)
E.saltear_base()
E.normal = 1.5
# --- hoy en vivo, con la extensión del navegador
R = ctrl.navegador
t = time.time() - 7230
t_reu = t - 3 * 3600
for proc, s, cat in [("excel.exe", 1500, None), ("msedge.exe", 900, "trabajo"), ("claude.exe", 1400, None),
                     ("msedge.exe", 600, "ia"), ("ms-teams.exe", 500, None), ("excel.exe", 900, None),
                     ("msedge.exe", 420, "video"), ("olk.exe", 300, None), ("code.exe", 700, None)]:
    for _ in range(s):
        if cat:
            R.recibir(proc, cat, t)
        E.muestrear(t, (proc, 5, 0, False))
        t += 1
E._anotar([(t_reu + i, L.PRES.REUNION, "ms-teams.exe", 1.0) for i in range(1800)])
R.recibir("msedge.exe", "trabajo")
import ctypes, ctypes.wintypes as W
k32 = ctypes.windll.kernel32
k32.OpenProcess.restype = W.HANDLE
pids = (W.DWORD * 4096)(); nb = W.DWORD()
ctypes.windll.psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(nb))
for pid in pids[: nb.value // 4]:
    h_ = k32.OpenProcess(0x1000, False, pid)
    if h_:
        buf = ctypes.create_unicode_buffer(1024); tam = W.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h_, 0, buf, ctypes.byref(tam)):
            L.ENF.RUTAS.setdefault(os.path.basename(buf.value).lower(), buf.value)
        k32.CloseHandle(h_)
# --- tareas
ahora = time.time()
a = d.nueva("Informe trimestral para el cliente", "Armar el resumen de resultados de noviembre", 45, False)
d.empezar(a)
a["segs"] = [[ahora - 21 * 60, None]]
a["apps"] = {"excel.exe": 760.0, "ms-teams.exe": 230.0, "claude.exe": 180.0, "msedge.exe#trabajo": 70.0}
b = d.nueva("Mails del día", "", 20, False)
b["segs"] = [[ahora - 5000, ahora - 4300]]
b["estado"] = "pausa"
d.nueva("Reunión de equipo", "", 30, False, hora="16:00")
d.nueva("Revisar el presupuesto", "", 30, False)
d.nueva("Curso de IA", "", 45, False)
h = d.nueva("Daily", "", 15, False)
h["segs"] = [[ahora - 9000, ahora - 8000]]
d.terminar(h)
h2 = d.nueva("Responder a Seguridad", "", 20, False)
h2["segs"] = [[ahora - 7000, ahora - 6000]]
d.terminar(h2)
ctrl.cambio()
paso()


def foto_pantalla(nombre, ventanas):
    rects = [w.frameGeometry() for w in ventanas]
    zona = rects[0]
    for r in rects[1:]:
        zona = zona.united(r)
    zona = zona.adjusted(-20, -20, 20, 20)
    px = QPixmap(zona.size())
    px.fill(QColor("#2a3342"))
    pp = QPainter(px)
    for w in ventanas:
        pp.drawPixmap(w.frameGeometry().topLeft() - zona.topLeft(), w.grab())
    pp.end()
    px.save(str(SAL / f"{nombre}.png"))


col = ctrl.columna
foto_pantalla("columna", [col])
ctrl.rotulos.pedir(por_mouse=True)
col.hover = a
paso()
foto_pantalla("columna_mouse", [col, ctrl.rotulos])
ctrl.rotulos.pedir(por_mouse=False, ya=True)
col.hover = None
ctrl.escucha = "grabando"
ctrl.rotulos.pedir(por_voz=True)
paso()
foto_pantalla("columna_voz", [col, ctrl.rotulos])
ctrl.escucha = ""
ctrl.rotulos.pedir(por_voz=False, ya=True)
paso()
ctrl.menu_corazon(QPoint(900, 500))
m = MENU[-1]; m.adjustSize(); m.show(); paso()
m.grab().save(str(SAL / "menu.png")); m.hide()
ctrl.menu_tarea(a, QPoint(900, 500))
m = MENU[-1]; m.adjustSize(); m.show(); paso()
m.grab().save(str(SAL / "menu_tarea.png")); m.hide()

for pag in ("hoy", "enfoque", "semana", "historial", "ajustes", "privacidad"):
    ctrl.abrir_enfoque(pag)
    paso(6)
    v = ctrl.ventana_enfoque
    if pag != "hoy":
        v.ir(pag)
    v.adjustSize()
    paso()
    v.grab().save(str(SAL / f"panel_{pag}.png"))
    if pag in ("hoy", "ajustes"):
        sb = v.scroll.verticalScrollBar(); sb.setValue(sb.maximum()); paso()
        v.grab().save(str(SAL / f"panel_{pag}_abajo.png"))
    print("panel", pag, v.size().toTuple())
# Ajustes · planificador (IA): un modelo local por la API compatible OpenAI, con la prueba hecha
ctrl.abrir_enfoque("ajustes"); paso(6)
v = ctrl.ventana_enfoque
v.ir("ajustes"); paso()
v._ia_elegir("openai"); v._ia_resultado(True, "Responde bien · 1,4 s"); v.adjustSize(); paso()
v.scroll.verticalScrollBar().setValue(v.ia_chips["claude_code"].mapTo(v.scroll.widget(), QPoint(0, 0)).y() - 60)
paso()
v.grab().save(str(SAL / "panel_ajustes_ia.png"))
for nom, w_ in [("chips", v.ia_chips["openai"]), ("modelo", v.ia_modelo), ("url", v.ia_url),
                ("key", v.ia_key), ("probar", v.btn_ia_probar), ("resultado", v.lbl_ia_prueba)]:
    c_ = w_.mapTo(v, w_.rect().center())
    print("ia", nom, c_.x(), c_.y())
v._ia_elegir("claude_code")
v.close(); paso()
ctrl.abrir_tarea(a, 100); paso()
ctrl.tarjeta.grab().save(str(SAL / "tarea.png")); ctrl.tarjeta.close(); paso()
try:
    ctrl.abrir_plan(); paso(6)
    ctrl.plan.grab().save(str(SAL / "plan.png")); ctrl.plan.close(); paso()
except Exception:
    traceback.print_exc()
try:
    ctrl.abrir_resumen(); paso(6)
    w = [x for x in app.topLevelWidgets() if isinstance(x, L.Resumen) and x.isVisible()][-1]
    w.adjustSize(); paso()
    w.grab().save(str(SAL / "resumen.png")); w.close(); paso()
except Exception:
    traceback.print_exc()
ctrl.mostrar_ayuda(); paso(6)
ctrl.ayuda.grab().save(str(SAL / "ayuda.png")); ctrl.ayuda.close(); paso()
# aviso: tiempo cumplido
a["segs"] = [[time.time() - 46 * 60, None]]
ctrl._avisos(); paso()
ctrl.burbujas[-1].grab().save(str(SAL / "aviso_tiempo.png"))
for x in list(ctrl.burbujas):
    try: x.close()
    except Exception: pass
paso()
# aviso: ¿seguís con…?
a["seguis_t"] = 0
a["segs"] = [[time.time() - 30 * 60, None]]
a["apps"] = {"excel.exe": 1200.0, "ms-teams.exe": 200.0}
t_ = time.time()
ctrl._recientes = [(t_ - 590 + i * 10, "spotify.exe", 10.0, a["id"]) for i in range(59)]
ctrl._revisar_seguis(t_); paso()
ctrl.burbujas[-1].grab().save(str(SAL / "aviso_seguis.png"))
for x in list(ctrl.burbujas):
    try: x.close()
    except Exception: pass
paso()
# pregunta de presencia
E.pregunta = {"id": "x", "tipo": "mirando", "proc": "msedge.exe#video", "segundos": 1500, "clave": "k", "buf": []}
bp = L.BurbujaPregunta(ctrl, E.pregunta); bp.show(); paso()
bp.grab().save(str(SAL / "pregunta.png"))
from PySide6.QtGui import QImage
import glob
for f_ in sorted(glob.glob(str(SAL / "*.png"))): q_ = QImage(f_); print(Path(f_).name, q_.width(), q_.height())
print("ok")
sys.stdout.flush()
os._exit(0)
