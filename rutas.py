"""
Dónde vive cada cosa. Un solo lugar para decidirlo.

Hay tres formas de correr Latido:
- **Instalado** (Latido.exe, hecho con PyInstaller): el programa está en una carpeta
  que no se toca, y todo lo tuyo va a %LOCALAPPDATA%\\Latido.
- **Desde el código** (python Latido.pyw): todo queda junto al código, como siempre.
- **Pruebas** (variable LATIDO_DATOS): todo va a una carpeta temporal y nunca se tocan
  los datos reales.
"""
import os
import sys
from pathlib import Path

CONGELADO = bool(getattr(sys, "frozen", False))

# APP: archivos del programa, solo lectura (código, ícono, extensión, modelo de voz).
# PyInstaller deja los datos en sys._MEIPASS (la carpeta _internal en modo onedir).
APP = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) if CONGELADO \
    else Path(__file__).resolve().parent


def _usuario():
    if os.environ.get("LATIDO_DATOS"):
        return Path(os.environ["LATIDO_DATOS"]).parent
    if CONGELADO:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "Latido"
    return APP


# USUARIO: todo lo que se escribe (tus datos, ajustes, log y cosas que se generan).
USUARIO = _usuario()
DATOS = Path(os.environ["LATIDO_DATOS"]) if os.environ.get("LATIDO_DATOS") else USUARIO / "datos"
CONFIG = USUARIO / "config.json"
HISTORIAL = USUARIO / "historial"
ENFOQUE = USUARIO / "enfoque"
LOG = USUARIO / "latido.log"
SONIDOS = USUARIO / "sonidos"

# el modelo de voz viene con el programa; su caché (lo compila OpenVINO la primera vez) es tuyo
MODELOS = APP / "modelos"
CACHE_MODELOS = USUARIO / "cache-voz" if CONGELADO else MODELOS / "cache"


def preparar():
    """Crea la carpeta del usuario si falta. Se llama al arrancar."""
    try:
        USUARIO.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def comando_propio(*args):
    """Cómo volver a lanzar Latido (o una parte suya) en otro proceso.
    Instalado, el ejecutable es el propio Latido.exe; desde el código, python + el script."""
    if CONGELADO:
        return [sys.executable, *args]
    return [sys.executable, str(APP / "Latido.pyw"), *args]
