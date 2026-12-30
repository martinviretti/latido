"""Primer arranque de alguien nuevo: sin datos, Latido saluda solo, la bienvenida entra en pantallas
chicas, el botón "Escribir una tarea" lleva a la primera tarea en marcha y el saludo no se repite.
Corre en español y en inglés en 1366×768, y en español en 1280×720 al 125 % (un subproceso por caso),
offscreen y con datos en una carpeta temporal.
Uso: python pruebas/test_primer_arranque.py"""
import faulthandler
import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# pantallas: (nombre, ancho y alto lógicos, dpi, escala). 1280×720 al 125 % son 1024×576 lógicos
PANTALLAS = {"1366x768": (1366, 768, 96, 1), "1280x720@125": (1024, 576, 120, 1.25)}
CASOS = [("es", "1366x768"), ("en", "1366x768"), ("es", "1280x720@125")]

if len(sys.argv) < 2:  # proceso padre: un hijo por caso
    total_ok = total_f = 0
    for idioma, pantalla in CASOS:
        env = dict(os.environ, LATIDO_IDIOMA=idioma, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, __file__, idioma, pantalla], env=env, capture_output=True,
                           text=True, encoding="utf-8", timeout=180)
        print(f"--- {idioma} · {pantalla} ---")
        print(r.stdout.rstrip())
        if r.returncode not in (0, 1) or "RESULTADO" not in r.stdout:
            print(r.stderr[-2000:])
            total_f += 1
            continue
        if "Thread 0x" in r.stderr:  # el vigía vio la interfaz trabada: queda la pila para investigar
            print("AVISO: la interfaz se trabó más de 3 s. Qué estaba haciendo cada hilo:")
            print(r.stderr[-6000:])
        o, f = r.stdout.rsplit("RESULTADO", 1)[1].split()[:2]
        total_ok, total_f = total_ok + int(o), total_f + int(f)
    print(f"\n{total_ok} OK, {total_f} fallas")
    sys.exit(1 if total_f else 0)

INGLES = sys.argv[1] == "en"
sys.path.insert(0, str(AQUI.parent / "herramientas" / "recorrido"))
from comun import preparar  # noqa: E402

ANCHO, ALTO, DPI, DPR = PANTALLAS[sys.argv[2] if len(sys.argv) > 2 else "1366x768"]
L, raiz = preparar("actual", screens=[{"name": "s1", "x": 0, "y": 0, "width": ANCHO, "height": ALTO,
                                        "logicalDpi": DPI, "dpr": DPR}])
(raiz / "config.json").write_text("{}", "utf-8")  # alguien que nunca abrió Latido: config vacía
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    ok, fallas = (ok + 1, fallas) if cond else (ok, fallas + 1)
    print("OK   " if cond else "FALLA", nombre, "" if cond else extra)


class AtajosFalso(L.QObject):
    disparo = L.Signal(str)
    soltado = L.Signal(str, float)

    def __init__(self, atajos):
        super().__init__()
        self.ok, self.fallidos, self.textos = set(atajos), [], dict(atajos)

    def texto(self, n):
        return self.textos.get(n, "")


def esperar(seg, hasta=None):
    fin = time.monotonic() + seg
    while time.monotonic() < fin:
        faulthandler.dump_traceback_later(3)  # vigía: si una vuelta de eventos tarda más, vuelca las pilas
        app.processEvents()
        faulthandler.cancel_dump_traceback_later()
        if hasta and hasta():
            return True
        time.sleep(0.02)
    return bool(hasta and hasta())


def bienvenida_visible(ctrl):
    b = ctrl.burbuja
    try:
        return b is not None and b.isVisible() and getattr(b, "fija", False)
    except RuntimeError:
        return False


def boton_con(widget, texto):
    for b in widget.findChildren(QPushButton):
        if texto in b.text():
            return b
    return None


L.Atajos = AtajosFalso
L.VOZ = None
app = QApplication(sys.argv)
ctrl = L.Control(app)
t0 = time.monotonic()  # desde que la app está armada: lo que tarde Python en cargar depende de la PC
salio = esperar(20, lambda: bienvenida_visible(ctrl))
demora = time.monotonic() - t0
check("sin datos, Latido saluda solo", salio)
# el saludo está programado a los 3 s; el margen cubre una PC cargada sin dejar pasar un saludo que no llega
check(f"el saludo aparece en pocos segundos (tardó {demora:.1f} s)", salio and demora < 10)
b = ctrl.burbuja
if not salio:
    print(f"\nRESULTADO {ok} {fallas}")
    sys.exit(1)

texto = " ".join(lbl.text() for lbl in b.findChildren(L.QLabel))
check("el saludo está en el idioma elegido",
      ("Hi, I'm Latido" in texto) if INGLES else ("Hola, soy Latido" in texto), texto[:120])
check("el saludo presenta a Lati, el personaje por defecto", "Lati" in texto.replace("Latido", ""), texto[:200])
check("no queda texto sin traducir", not INGLES or "Mantené" not in texto)
pant = app.primaryScreen().availableGeometry()
check(f"la bienvenida entra completa en la pantalla ({sys.argv[2] if len(sys.argv) > 2 else '1366x768'})",
      pant.contains(b.frameGeometry()), f"{b.frameGeometry()} fuera de {pant}")

escribir = boton_con(b, L.tr("Escribir una tarea"))
check("tiene el botón para escribir la primera tarea", escribir is not None)
check("cerrar el saludo todavía no lo marca como visto (sigue hasta que lo cierres)",
      not json.loads((raiz / "config.json").read_text("utf-8")).get("intro_vista"))
escribir.click()
esperar(0.3)
d = ctrl.tarjeta
check("el botón abre el diálogo de nueva tarea", isinstance(d, L.DialogoNueva) and d.isVisible())
check("el diálogo entra completo en la pantalla", pant.contains(d.frameGeometry()),
      f"{d.frameGeometry()} fuera de {pant}")
check("cerrar el saludo con el botón lo marca como visto",
      json.loads((raiz / "config.json").read_text("utf-8")).get("intro_vista") is True)

# apretar Empezar sin escribir nada: no crea una tarea vacía
empezar = boton_con(d, L.tr("▶︎  Empezar ahora"))
empezar.click()
esperar(0.2)
check("sin título no crea nada y marca el campo", not ctrl.dia.tareas and d.titulo.property("error"))

d.titulo.setText("Review the quarterly report" if INGLES else "Revisar el informe trimestral")
d.minutos.set(25)
empezar.click()
esperar(0.3)
check("con título, la primera tarea queda creada y en curso",
      len(ctrl.dia.tareas) == 1 and ctrl.dia.tareas[0]["estado"] == "activa",
      [(t["titulo"], t["estado"]) for t in ctrl.dia.tareas])
check("con los minutos que eligió", ctrl.dia.tareas and ctrl.dia.tareas[0]["estimado"] == 25)
guardadas = list((raiz / "datos").glob("*.json"))
check("la tarea quedó guardada en disco",
      any("quarterly" in p.read_text("utf-8") or "trimestral" in p.read_text("utf-8") for p in guardadas))

# segundo arranque: no vuelve a saludar
for w in app.topLevelWidgets():
    w.close()
saludos = []
L.Control.bienvenida = lambda self: saludos.append(1)
ctrl2 = L.Control(app)
# un temporizador testigo programado después y más tarde que el saludo: cuando él dispara, el saludo
# (si estuviera programado) ya tendría que haber disparado, por más cargada que esté la PC
testigo = []
L.QTimer.singleShot(3500, lambda: testigo.append(1))
esperar(60, lambda: testigo)
check("en el segundo arranque no vuelve a saludar", testigo and not saludos, f"testigo={testigo} saludos={saludos}")
check("y la tarea sigue ahí", len(ctrl2.dia.tareas) == 1)

print(f"\nRESULTADO {ok} {fallas}", flush=True)
os._exit(1 if fallas else 0)
