"""El selector de idioma de Ajustes: guarda la elección y reinicia solo si el idioma cambia de verdad.
Offscreen, con datos en una carpeta temporal. Uso: python pruebas/test_ajuste_idioma.py"""
import json
import os
import sys
from pathlib import Path

os.environ["LATIDO_IDIOMA"] = "es"
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "herramientas" / "recorrido"))
from comun import preparar  # noqa: E402

L, raiz = preparar("actual", screens=[{"name": "s1", "x": 0, "y": 0, "width": 1280, "height": 900,
                                        "logicalDpi": 96, "dpr": 1}])
from PySide6.QtWidgets import QApplication  # noqa: E402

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


L.Atajos = AtajosFalso
L.VOZ = None
app = QApplication(sys.argv)
ctrl = L.Control(app)
reinicios = []
ctrl.reiniciar = lambda: reinicios.append(1)
ctrl.abrir_enfoque("ajustes")
v = ctrl.ventana_enfoque
cfg_disco = lambda: json.loads((raiz / "config.json").read_text("utf-8")).get("idioma")  # noqa: E731

check("hay tres opciones: como Windows, español e inglés", list(v.idiomas) == ["auto", "es", "en"])
check("por defecto sigue a Windows", v.idiomas["auto"].isChecked())
v._idioma("es")
check("elegir el idioma que ya está: no reinicia", not reinicios)
check("…pero guarda la elección", cfg_disco() == "es" and v.idiomas["es"].isChecked())
v._idioma("en")
check("elegir inglés estando en español: reinicia", len(reinicios) == 1)
check("…y queda guardado en config.json", cfg_disco() == "en")
reinicios.clear()
v._idioma("auto")
esperado = 1 if L.IDI.idioma_de_windows() != "es" else 0
check("volver a 'como Windows' reinicia solo si Windows no está en español", len(reinicios) == esperado)
print(f"\n{ok} OK, {fallas} fallas")
sys.stdout.flush()
os._exit(1 if fallas else 0)
