"""Pruebas del motor de voz sin cargar Whisper: un modelo falso anota si lo llamaron.
Uso: python pruebas/test_motor_voz.py"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("LATIDO_DATOS", tempfile.mkdtemp())
os.environ.setdefault("LATIDO_IDIOMA", "es")  # las pruebas comparan textos en español
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

import voz  # noqa: E402

ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    ok, fallas = (ok + 1, fallas) if cond else (ok, fallas + 1)
    print("OK   " if cond else "FALLA", nombre, "" if cond else extra)


class Resultado:
    def __init__(self, t):
        self.texts = [t]


class ModeloFalso:
    def __init__(self, texto="y"):
        self.llamadas, self.texto = 0, texto

    def generate(self, datos, **kw):
        self.llamadas += 1
        return Resultado(self.texto)


def motor(texto="y"):
    m = voz._Motor()
    m.pipe, m.dev = ModeloFalso(texto), "CPU"
    return m


SR = voz.SR
m = motor()
check("silencio total: no se llama a Whisper", m.transcribir(np.zeros(SR, np.float32), "") == "" and m.pipe.llamadas == 0)
m = motor()
check("audio vacío: no explota", m.transcribir(np.zeros(0, np.float32), "") == "" and m.pipe.llamadas == 0)
m = motor()
ruido = (np.random.default_rng(1).standard_normal(SR) * 0.0005).astype(np.float32)
check("ruido de fondo mínimo: tampoco", m.transcribir(ruido, "") == "" and m.pipe.llamadas == 0)
m = motor("revisar mails 20 minutos")
voz_baja = (np.sin(np.linspace(0, 400 * np.pi, SR)) * 0.05).astype(np.float32)
check("voz bajita: sí se transcribe", m.transcribir(voz_baja, "") == "revisar mails 20 minutos", m.pipe.llamadas)
m = motor("Subtítulos realizados por la comunidad de Amara.org")
check("alucinación conocida: se descarta", m.transcribir(voz_baja, "") == "")

print(f"\n{ok} OK, {fallas} fallas")
sys.exit(1 if fallas else 0)
