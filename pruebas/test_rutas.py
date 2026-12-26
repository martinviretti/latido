"""Pruebas de rutas.py: dónde guarda las cosas Latido en cada modo.
Cada caso corre en un proceso aparte para que las variables no se mezclen.
Uso: python pruebas/test_rutas.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    if cond:
        ok += 1
        print("OK  ", nombre)
    else:
        fallas += 1
        print("FALLA", nombre, extra)


def rutas(codigo_previo="", env_extra=None, quitar=()):
    env = {k: v for k, v in os.environ.items() if k not in quitar and k != "LATIDO_DATOS"}
    env.update(env_extra or {})
    prog = (f"import sys, json; sys.path.insert(0, {str(RAIZ)!r}); {codigo_previo}\n"
            "import rutas as R\n"
            "print(json.dumps({k: str(getattr(R, k)) for k in "
            "('APP','USUARIO','DATOS','CONFIG','HISTORIAL','ENFOQUE','LOG','SONIDOS','MODELOS','CACHE_MODELOS')}"
            " | {'cmd': R.comando_propio('--servidor'), 'congelado': R.CONGELADO}))")
    r = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, env=env)
    return json.loads(r.stdout)


# --- desde el código: todo junto al código, como siempre
d = rutas()
check("fuente: no está congelado", d["congelado"] is False)
check("fuente: los datos quedan junto al código", d["USUARIO"] == str(RAIZ))
check("fuente: config.json junto al código", d["CONFIG"] == str(RAIZ / "config.json"))
check("fuente: caché del modelo como antes", d["CACHE_MODELOS"] == str(RAIZ / "modelos" / "cache"))
check("fuente: relanzar usa python + Latido.pyw", d["cmd"][1].endswith("Latido.pyw") and d["cmd"][-1] == "--servidor")

# --- pruebas: LATIDO_DATOS manda todo a la carpeta temporal
tmp = Path(tempfile.mkdtemp()) / "datos"
d = rutas(env_extra={"LATIDO_DATOS": str(tmp)})
check("pruebas: datos en la carpeta pedida", d["DATOS"] == str(tmp))
escribibles = ("USUARIO", "CONFIG", "HISTORIAL", "ENFOQUE", "LOG", "SONIDOS")
check("pruebas: nada se escribe fuera de la carpeta temporal",
      all(d[k].startswith(str(tmp.parent)) for k in escribibles), d)

# --- instalado (PyInstaller): programa de solo lectura, tus datos en LOCALAPPDATA
falso = "sys.frozen = True; sys._MEIPASS = r'C:\\Programa\\_internal'; sys.executable = r'C:\\Programa\\Latido.exe'"
local = tempfile.mkdtemp()
d = rutas(falso, env_extra={"LOCALAPPDATA": local})
check("instalado: está congelado", d["congelado"] is True)
check("instalado: archivos del programa en _internal", d["APP"] == r"C:\Programa\_internal")
check("instalado: tus datos en %LOCALAPPDATA%\\Latido", d["USUARIO"] == str(Path(local) / "Latido"))
check("instalado: nada se escribe en la carpeta del programa",
      not any(d[k].startswith(r"C:\Programa") for k in escribibles + ("CACHE_MODELOS",)), d)
check("instalado: el modelo de voz viene con el programa", d["MODELOS"] == r"C:\Programa\_internal\modelos")
check("instalado: el motor de voz es el mismo Latido.exe", d["cmd"] == [r"C:\Programa\Latido.exe", "--servidor"])

# --- instalado sin LOCALAPPDATA (raro, pero que no explote)
d = rutas(falso, quitar=("LOCALAPPDATA",))
check("instalado sin LOCALAPPDATA: cae en la carpeta del usuario",
      d["USUARIO"].endswith(str(Path("AppData") / "Local" / "Latido")), d["USUARIO"])

# --- pruebas mandan aunque esté instalado
d = rutas(falso, env_extra={"LATIDO_DATOS": str(tmp)})
check("instalado + LATIDO_DATOS: las pruebas siguen aisladas", d["USUARIO"] == str(tmp.parent))

print(f"\n{ok} OK, {fallas} fallas")
sys.exit(1 if fallas else 0)
