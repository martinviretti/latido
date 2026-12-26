"""Prueba de humo de Latido.exe: lo corre como lo correría alguien sin Python.

1. Motor de voz: `Latido.exe --servidor` carga Whisper y transcribe medio segundo de silencio.
2. La app: arranca con datos en una carpeta temporal (LATIDO_DATOS), sigue viva a los 25 s,
   escribe su log sin ERROR y levanta su motor de voz como otro Latido.exe.

El PATH queda solo con Windows: si algo dependiera de un Python instalado, falla.
Uso: python probar_exe.py [ruta a Latido.exe]   (por defecto dist/Latido/Latido.exe)
"""
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

AQUI = Path(__file__).resolve().parent
EXE = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / "dist" / "Latido" / "Latido.exe"
ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    ok, fallas = (ok + 1, fallas) if cond else (ok, fallas + 1)
    print("OK  " if cond else "FALLA", nombre, "" if cond else extra, flush=True)


def entorno_limpio(**extra):
    win = os.environ.get("SystemRoot", r"C:\Windows")
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PATH", "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "LATIDO_DATOS")}
    env["PATH"] = f"{win}\\System32;{win}"
    env.update(extra)
    return env


def matar_arbol(p):
    try:
        padre = psutil.Process(p.pid)
        for h in padre.children(recursive=True):
            h.kill()
        padre.kill()
    except psutil.NoSuchProcess:
        pass


check("existe Latido.exe", EXE.exists(), str(EXE))
if not EXE.exists():
    sys.exit(1)
tmp = Path(tempfile.mkdtemp(prefix="latido_exe_"))

# ---------------------------------------------------------------- 1. motor de voz
print("\n[motor de voz] cargando Whisper (la primera vez compila el caché, puede tardar)…", flush=True)
env = entorno_limpio(LATIDO_DATOS=str(tmp / "voz" / "datos"))
t0 = time.time()
m = subprocess.Popen([str(EXE), "--servidor"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, env=env, cwd=str(tmp))
lineas = queue.Queue()
threading.Thread(target=lambda: [lineas.put(l) for l in m.stdout], daemon=True).start()


def esperar_evento(segundos):
    try:
        return json.loads(lineas.get(timeout=segundos))
    except (queue.Empty, ValueError):
        return None


ev = esperar_evento(300)
check("el motor arranca sin Python y avisa 'listo'", ev and ev.get("ev") == "listo", ev)
if ev and ev.get("ev") == "listo":
    print(f"     en {time.time() - t0:.1f} s, dispositivo {ev.get('dev')}")
    import struct
    n = 8000
    m.stdin.write((json.dumps({"id": 7, "n": n, "pista": ""}) + "\n").encode())
    m.stdin.write(struct.pack(f"{n}f", *([0.0] * n)))
    m.stdin.flush()
    r = esperar_evento(120)
    check("transcribe y responde con el mismo id", r and r.get("ev") in ("texto", "fallo") and r.get("id") == 7, r)
    check("el silencio no inventa texto", r and r.get("txt", "") == "", r)
check("el caché del modelo va a la carpeta del usuario, no al programa",
      not (EXE.parent / "_internal" / "modelos" / "cache").exists())
m.stdin.close()
try:
    m.wait(10)
    check("el motor se cierra solo cuando Latido corta", True)
except subprocess.TimeoutExpired:
    check("el motor se cierra solo cuando Latido corta", False)
    matar_arbol(m)

# ---------------------------------------------------------------- 2. la app
print("\n[app] arrancando Latido.exe con datos temporales…", flush=True)
datos = tmp / "app" / "datos"
app = subprocess.Popen([str(EXE)], env=entorno_limpio(LATIDO_DATOS=str(datos)), cwd=str(tmp))
time.sleep(25)
viva = app.poll() is None
check("sigue abierta a los 25 s", viva, f"salió con {app.returncode}")
log = datos.parent / "latido.log"
texto = log.read_text("utf-8", errors="replace") if log.exists() else ""
check("escribió su log en la carpeta de datos", "inicio" in texto, str(log))
check("el log no tiene ERROR", "ERROR" not in texto, texto[-1500:])
hijos = []
if viva:
    hijos = [h.cmdline() for h in psutil.Process(app.pid).children(recursive=True)]
check("levantó su motor de voz como Latido.exe --servidor",
      any("--servidor" in c and c[0].lower().endswith("latido.exe") for c in hijos), hijos)
check("no escribió nada en la carpeta del programa",
      not any((EXE.parent / x).exists() for x in ("config.json", "datos", "latido.log", "sonidos")))
matar_arbol(app)

print(f"\n{ok} OK, {fallas} fallas")
sys.exit(1 if fallas else 0)
