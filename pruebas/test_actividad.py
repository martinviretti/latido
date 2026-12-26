"""Actividad por tarea: en qué programas se fue el tiempo de cada una, y el aviso "¿Seguís con…?".
Corre Latido offscreen con datos en una carpeta temporal (no toca tus datos).
Uso: python pruebas\\test_actividad.py   (deja capturas en pruebas\\capturas\\)"""
import os
os.environ.setdefault("LATIDO_IDIOMA", "es")  # las pruebas comparan textos en español
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "herramientas" / "recorrido"))
from comun import preparar  # noqa: E402

L, RAIZ = preparar("90s", screens=[{"name": "s1", "x": 0, "y": 0, "width": 1280, "height": 752,
                                    "logicalDpi": 96, "dpr": 1}],
                   cfg_extra={"x": 1150, "bottom": 700, "intro_vista": True})
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QLabel  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

L.VOZ = None
L.IA.BOVEDA = L.IA._BovedaMemoria()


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
app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
app.setStyleSheet(L.QSS)
app.setFont(QFont(L.FUENTE, 10))
SAL = AQUI / "capturas"
SAL.mkdir(exist_ok=True)
ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    if cond:
        ok += 1
        print("OK   ", nombre)
    else:
        fallas += 1
        print("FALLA", nombre, extra)


def paso(n=4):
    for _ in range(n):
        app.processEvents()
        QTest.qWait(15)


def correr(proc, desde, segs, quieto_desde=None, toca_en=None):
    """segs segundos con proc adelante. Tocás algo cada 5 s, salvo desde quieto_desde
    (ahí el inactivo crece) hasta toca_en (volvés a tocar)."""
    inact = 0
    for i in range(segs):
        if quieto_desde is None or i < quieto_desde:
            inact = i % 5
        elif toca_en is not None and i >= toca_en:
            inact = 0 if i == toca_en else inact + 1
        else:
            inact += 1
        E.muestrear(desde + i, (proc, 5, inact, False))
    return desde + segs


def avisos():
    return [b for b in ctrl.burbujas if b.isVisible()]


def cerrar_avisos():
    for b in list(ctrl.burbujas):
        try:
            b.close()
        except RuntimeError:
            pass
    paso()


ctrl = L.Control(app)
E = ctrl.enfoque
E.fin_de_semana = lambda f=None: False
d = ctrl.dia
ahora = time.time()
T0 = ahora - 40 * 60

# --- 1) el tiempo de uso se suma a la tarea que corre, por programa
a = d.nueva("Informe trimestral", "", 45, False)
a["segs"] = [[T0, None]]
a["estado"] = "activa"
b = d.nueva("Mails", "", 20, False)  # en pausa: no suma nada
t = correr("excel.exe", T0, 600)
t = correr("ms-teams.exe", t, 120)
apps = a.get("apps", {})
check("suma Excel a la tarea en curso", 590 <= apps.get("excel.exe", 0) <= 600, apps)
check("suma Teams a la tarea en curso", 115 <= apps.get("ms-teams.exe", 0) <= 121, apps)
check("la tarea en pausa no suma", not b.get("apps"), b.get("apps"))
check("texto_actividad", L.texto_actividad(a).startswith("Excel 8"), L.texto_actividad(a))

# --- 2) los segundos "en duda" que se confirman al volver cuentan con su momento original
antes = apps.get("excel.exe", 0)
t = correr("excel.exe", t, 100, quieto_desde=0, toca_en=90)
check("leer 90 s y volver a tocar: suma todo", apps["excel.exe"] - antes >= 97, apps["excel.exe"] - antes)
antes = apps.get("excel.exe", 0)
t = correr("excel.exe", t, 200, quieto_desde=0)  # te fuiste: solo cuenta hasta que empezó la duda
check("te fuiste: no suma el rato en duda", apps["excel.exe"] - antes <= 16, apps["excel.exe"] - antes)

# --- 3) dos tareas a la vez: mitad y mitad
c = d.nueva("Llamada", "", 15, False)
c["segs"] = [[t, None]]
c["estado"] = "activa"
antes = apps.get("olk.exe", 0)
t = correr("olk.exe", t, 60)
check("dos tareas a la vez: mitad y mitad",
      abs(c["apps"].get("olk.exe", 0) - a["apps"].get("olk.exe", 0)) < 1
      and 27 <= c["apps"].get("olk.exe", 0) <= 31, (c.get("apps"), a["apps"].get("olk.exe")))
c["segs"][-1][1] = t
c["estado"] = "pausa"

# --- 4) "¿Seguís con…?": 10 min en otro lado, con la tarea en Excel de siempre
ctrl._recientes = []
a["apps"] = {"excel.exe": 1500.0, "ms-teams.exe": 100.0}
ahora = time.time()
SEG = L.SEGUIS_MIN * 60
ini = ahora - SEG
correr("excel.exe", ini, SEG)
check("10 min en los programas de siempre: no pregunta", ctrl._revisar_seguis(ahora) is None)
ctrl._recientes = []
a["apps"] = {"excel.exe": 1500.0, "ms-teams.exe": 100.0}
correr("spotify.exe", ini, SEG)
r = ctrl._revisar_seguis(ahora)
check("10 min en otro programa: pregunta", r is a, r)
paso()
burb = avisos()
txt = burb[-1].findChild(QLabel).text() if burb else ""
check("aviso nombra la tarea y los programas", "Informe trimestral" in txt and "estás en Spotify;" in txt and "usar Excel" in txt, txt)
btns = [x.text() for x in burb[-1].findChildren(QPushButton)] if burb else []
check("aviso con Sí, sigo / Pausarla", "Sí, sigo" in btns and any("Pausarla" in x for x in btns), btns)
if burb:
    burb[-1].grab().save(str(SAL / "seguis.png"))
check("no repite enseguida", ctrl._revisar_seguis(ahora + 60) is None)
if burb:
    [x for x in burb[-1].findChildren(QPushButton) if x.text() == "Sí, sigo"][0].click()
paso()
check("Sí, sigo: aprende el programa", "spotify.exe" in a.get("seguis_ok", []), a.get("seguis_ok"))
a["seguis_t"] = 0
check("aprendido: ya no pregunta por ese programa", ctrl._revisar_seguis(ahora) is None)
a["seguis_ok"] = []
ctrl.cfg["preguntar_seguis"] = False
check("ajuste apagado: no pregunta", ctrl._revisar_seguis(ahora) is None)
ctrl.cfg["preguntar_seguis"] = True
cerrar_avisos()

# --- 5) historial .md y tarjeta
md = L.md_dia(d)
check("historial: En qué la usaste", "**En qué la usaste:** Excel" in md)
a["apps"] = {"excel.exe": 1500.0, "ms-teams.exe": 420.0, "claude.exe": 300.0, "msedge.exe": 90.0}
ctrl.abrir_tarea(a, 100)
paso(6)
tj = ctrl.tarjeta
check("tarjeta: lista de programas", len(tj.lista_act.filas) == 4, [f[1] for f in tj.lista_act.filas])
tj.grab().save(str(SAL / "tarjeta_actividad.png"))
tj.close()
paso()
d.nueva("Sin empezar", "", 30, False)
ctrl.abrir_tarea(d.tareas[-1], 100)
paso(6)
check("tarjeta sin empezar: no muestra la sección", not ctrl.tarjeta.lista_act.isVisible())
ctrl.tarjeta.close()
paso()

# --- 6) línea de tiempo: columna Más usado
ctrl.abrir_resumen()
paso(6)
res = [ctrl.resumen] if ctrl.resumen is not None else []
textos = [w.text() for w in res[-1].tabla_w.findChildren(QLabel)] if res else []
check("línea de tiempo: Más usado", any(x.lower() == "más usado" for x in textos) and any(x.startswith("Excel 6") for x in textos),
      [x for x in textos if "%" in x])
if res:
    res[-1].adjustSize()
    paso()
    res[-1].grab().save(str(SAL / "linea_actividad.png"))

# --- 7) una tarea que pasa al día siguiente arranca su actividad de cero
nueva = dict(a, apps={"x.exe": 5}, seguis_t=1)
from datetime import date, timedelta  # noqa: E402
ayer = date.today() - timedelta(days=1)
L.escribir_seguro(L.Dia.ruta(ayer), L.json.dumps({"fecha": ayer.isoformat(), "tareas": [nueva]}))
L.escribir_seguro(L.Dia.ruta(date.today()), "{}")  # hoy vacío: se trae lo de ayer
L.Dia.ruta(date.today()).unlink()
d2 = L.Dia()
traida = [x for x in d2.tareas if x["titulo"] == "Informe trimestral"]
check("día nuevo: actividad en cero", traida and traida[0].get("apps") == {} and "seguis_t" not in traida[0],
      traida[0].get("apps") if traida else None)

print(f"\n{ok} OK, {fallas} fallas")
sys.stdout.flush()
os._exit(1 if fallas else 0)
