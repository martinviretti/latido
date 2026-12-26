# Receta de PyInstaller para Latido.exe (modo carpeta: arranca rápido y no se descomprime cada vez).
# Se usa desde empaquetar.ps1, que deja el resultado en dist\Latido\.
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

RAIZ = Path(SPECPATH).resolve().parent.parent
MODELO = RAIZ / "modelos" / "whisper-small-fp16-ov"
if not MODELO.exists():
    raise SystemExit(f"Falta el modelo de voz en {MODELO}: el instalador lo incluye.")

datas = [
    (str(RAIZ / "icono.ico"), "."),
    (str(RAIZ / "extension_navegador"), "extension_navegador"),
    (str(RAIZ / "idiomas"), "idiomas"),
    (str(MODELO), "modelos/whisper-small-fp16-ov"),
]
binaries = []
hiddenimports = ["voz", "ia", "enfoque", "presencia", "navegador", "rutas", "version", "idioma", "voz_en"]

# OpenVINO trae sus plugins (CPU, GPU, NPU) y librerías como archivos sueltos: van todos
for paquete in ("openvino", "openvino_genai", "openvino_tokenizers"):
    try:
        d, b, h = collect_all(paquete)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

# winrt se importa por partes (medios de Windows para detectar videos y reuniones)
hiddenimports += collect_submodules("winrt")
hiddenimports += ["pycaw", "comtypes", "comtypes.stream", "psutil", "sounddevice"]

a = Analysis(
    [str(RAIZ / "Latido.pyw")],
    pathex=[str(RAIZ)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "PyInstaller"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Latido",
    icon=str(RAIZ / "icono.ico"),
    console=False,          # app de bandeja: sin ventana negra
    disable_windowed_traceback=True,  # nunca un cuadro "Unhandled exception": los errores van a latido.log
    version=os.environ.get("LATIDO_VERSION_FILE") or None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Latido", upx=False)
