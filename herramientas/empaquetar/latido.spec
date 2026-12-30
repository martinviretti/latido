# Receta de PyInstaller para Latido.exe (modo carpeta: arranca rápido y no se descomprime cada vez).
# Se usa desde empaquetar.ps1, que deja el resultado en dist\Latido\.
import os
import sys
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

datas += [(str(RAIZ / "docs" / "AVISOS_TERCEROS.md"), "."), (str(RAIZ / "docs" / "PRIVACIDAD.md"), ".")]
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

# Textos de licencia de cada paquete que de verdad quedó adentro (la LGPL de Qt y la MPL piden incluirlos).
# Se sale de lo que juntó PyInstaller, no de requirements.txt: los hooks suman paquetes que nadie pidió.
from importlib import metadata as _md
_dueños = _md.packages_distributions()  # "numpy" -> ["numpy"], "numpy.libs" -> ["numpy"], ...
_tops = {n.split(".")[0] for n, *_ in a.pure}
_tops |= {Path(n).parts[0] for n, *_ in list(a.binaries) + list(a.datas) if len(Path(n).parts) > 1}
_paquetes = {d for t in _tops for d in _dueños.get(t, [])}
_LIC = ("LICENSE", "LICENCE", "COPYING", "NOTICE", "AUTHORS", "LICENSEREF")
for _nombre in sorted(_paquetes):
    _dist = _md.distribution(_nombre)
    for _f in _dist.files or []:
        _rel = Path(str(_f))
        if ".dist-info" in str(_rel) and _rel.name.upper().startswith(_LIC):
            _ruta = Path(_dist.locate_file(_f))
            if _ruta.is_file():  # se conserva la ruta dentro del dist-info: numpy trae 19 con nombres repetidos
                _dentro = Path(*[p for p in _rel.parts if not p.endswith(".dist-info")])
                a.datas.append((f"licencias/{_dist.metadata['Name']}/{_dentro.as_posix()}", str(_ruta), "DATA"))
# lo que las ruedas no traen: la LGPL/GPL de Qt (solo traen el aviso comercial) y PortAudio (va dentro de sounddevice)
for _texto in (Path(SPECPATH) / "licencias_extra").glob("*/*.txt"):
    _destinos = [_texto.parent.name] + (["shiboken6"] if _texto.parent.name == "PySide6_Essentials" else [])
    for _d in _destinos:
        a.datas.append((f"licencias/{_d}/{_texto.name}", str(_texto), "DATA"))
if (Path(sys.base_prefix) / "LICENSE.txt").is_file():  # el intérprete también viaja (python3XX.dll)
    a.datas.append(("licencias/Python/LICENSE.txt", str(Path(sys.base_prefix) / "LICENSE.txt"), "DATA"))
LICENCIAS = sorted({_dist for _dist in _paquetes})
print("Licencias incluidas:", ", ".join(LICENCIAS))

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
