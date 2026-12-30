"""El motor de voz se duerme sin uso (libera ~900 MB) y se despierta solo al hablar.
Usa el modelo real (si no está, la prueba se saltea). Tarda ~30 s.
Uso: python pruebas/test_voz_dormir.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("LATIDO_DATOS", tempfile.mkdtemp())
os.environ.setdefault("LATIDO_IDIOMA", "es")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import psutil  # noqa: E402

import voz  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

app = QCoreApplication(sys.argv)  # las señales que vienen de otros hilos necesitan un event loop

ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    ok, fallas = (ok + 1, fallas) if cond else (ok, fallas + 1)
    print("OK   " if cond else "FALLA", nombre, "" if cond else extra, flush=True)


def esperar(cond, segundos):
    t0 = time.time()
    while time.time() - t0 < segundos:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.2)
    return False


# ---------------------------------------------------------------- 1. fallas al despertar (server falso)
import subprocess  # noqa: E402

TMP = Path(tempfile.mkdtemp())
(TMP / "bien.py").write_text("import sys, json, time\nprint(json.dumps({'ev': 'listo', 'dev': 'CPU'}), flush=True)\n"
                             "for l in sys.stdin.buffer:\n    pass\n", "utf-8")
(TMP / "mal.py").write_text("import sys, json, time\ntime.sleep(1)\n"
                            "print(json.dumps({'ev': 'error', 'msg': 'sin memoria'}), flush=True)\n", "utf-8")
REAL = subprocess.Popen
plan = []  # qué hace cada arranque: "bien", "mal" o "explota"


def popen_falso(cmd, **kw):
    que = plan.pop(0) if plan else "bien"
    if que == "explota":
        raise OSError("sin handles")
    return REAL([sys.executable, str(TMP / f"{que}.py")], **kw)


voz.subprocess.Popen = popen_falso
f = voz.Voz()
f.DORMIR, f.REVISAR = 1.5, 0.2
ev = []
f.fallo.connect(lambda d, m: ev.append(("fallo", d, m)))
f.procesando.connect(lambda d, on: ev.append(("proc", d, on)))
ruido = (np.random.default_rng(0).standard_normal(voz.SR * 3) * 0.1).astype(np.float32)


def hablar(destino):
    """Lo mismo que hace parar(): avisa 'procesando' y encola el audio."""
    f.procesando.emit(destino, True)
    f._cola.put((ruido, destino, ""))


f.iniciar()
esperar(lambda: f.st == "listo", 10)
check("[falso] se duerme", esperar(lambda: f.st == "dormida", 10), f.st)
plan[:] = ["explota"]
hablar("a")
esperar(lambda: ("proc", "a", False) in ev, 10)
check("[falso] no puede arrancar al despertar: avisa y no queda 'procesando'",
      [e[0] for e in ev if e[1] == "a"] == ["proc", "fallo", "proc"] and ev[-1] == ("proc", "a", False), ev)
check("[falso] …y queda dormida para reintentar (no muerta)", f.st == "dormida", f.st)
ev.clear()
plan[:] = ["mal"]
hablar("b")
esperar(lambda: ("proc", "b", False) in ev, 15)
esperar(lambda: False, 1.5)  # por si llegara un segundo aviso
avisos = [e for e in ev if e[0] == "fallo" and e[1] == "b"]
check("[falso] falla al cargar: un solo aviso, con el motivo real", len(avisos) == 1 and "sin memoria" in avisos[0][2], ev)
check("[falso] …y queda dormida para reintentar", f.st == "dormida", f.st)
ev.clear()
plan[:] = ["bien"]
f._cola.put(None)
check("[falso] el próximo intento la despierta bien", esperar(lambda: f.st == "listo", 10), f.st)
f.cerrar()
voz.subprocess.Popen = REAL

# ---------------------------------------------------------------- 2. con el modelo real
if not (voz.MODELOS / voz.MODELO).exists():
    print("sin modelo de voz: se saltea la parte real")
    print(f"\n{ok} OK, {fallas} fallas")
    sys.exit(1 if fallas else 0)

v = voz.Voz()
v.DORMIR, v.REVISAR = 3, 0.5
eventos = []
v.texto.connect(lambda d, t: eventos.append(("texto", d, t)))
v.fallo.connect(lambda d, m: eventos.append(("fallo", d, m)))
v.iniciar()
check("carga el motor", esperar(lambda: v.st == "listo", 180), v.st)
check("el rato sin uso cuenta desde que quedó lista (una carga larga no la duerme al instante)",
      time.monotonic() - v._uso < v.DORMIR, f"hace {time.monotonic() - v._uso:.1f} s")
proc = v._proc
mem = psutil.Process(proc.pid).children(recursive=True) + [psutil.Process(proc.pid)]
mb = sum(p.memory_info().rss for p in mem) / 2**20
print(f"     motor despierto: {mb:.0f} MB")
check("sin uso, se duerme", esperar(lambda: v.st == "dormida", 15), v.st)
check("…y cierra el proceso (libera la memoria)", esperar(lambda: not psutil.pid_exists(proc.pid), 10))
check("dormida no es un error para la interfaz", v.st != "error")

# hablarle: empezar() la despierta antes de que llegue el audio
t0 = time.time()
v._uso = 0
v._cola.put(None)
check("al apretar para hablar, se despierta", esperar(lambda: v._proc is not None, 5), v.st)
audio = (np.sin(np.linspace(0, 400 * np.pi, voz.SR)) * 0.05).astype(np.float32)
v._cola.put((audio, "destino", ""))
check("…y transcribe lo que dijiste", esperar(lambda: any(e[1] == "destino" for e in eventos), 120), eventos)
print(f"     despertar + transcribir: {time.time() - t0:.1f} s")
check("vuelve a estar lista (y se volverá a dormir sola)", v.st in ("listo", "dormida"), v.st)
check("ningún error en el camino", not any(e[0] == "fallo" and ("disponible" in e[2] or "cerró" in e[2])
                                         for e in eventos), eventos)
v.cerrar()
print(f"\n{ok} OK, {fallas} fallas")
sys.exit(1 if fallas else 0)
