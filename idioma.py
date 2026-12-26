"""
Idioma de Latido: español o inglés.

El código está escrito en español, y ese texto es la clave. `tr("Hola {nombre}", nombre=x)`
devuelve el texto en el idioma elegido, con los datos ya puestos. El inglés está en
`idiomas/en.json` (texto en español → texto en inglés). Si falta una traducción, se ve el
español, y `pruebas/test_idioma.py` falla para que no se escape ninguna.

El idioma se elige en Ajustes ("idioma" en config.json: "auto", "es" o "en") y se aplica al
reiniciar, igual que el estilo. Con "auto" sigue el idioma de Windows: español si Windows está
en español, inglés para cualquier otro.
"""
import ctypes
import json
import os

import rutas as R

IDIOMAS = {"es": "Español", "en": "English"}


def idioma_de_windows():
    try:
        lang = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return "es"
    return "es" if (lang & 0x3FF) == 0x0A else "en"  # 0x0A = español (todas sus variantes)


def _elegido():
    pedido = os.environ.get("LATIDO_IDIOMA", "")
    if not pedido:
        try:
            pedido = json.loads(R.CONFIG.read_text("utf-8")).get("idioma", "auto")
        except Exception:
            pedido = "auto"
    return pedido if pedido in IDIOMAS else idioma_de_windows()


def _catalogo(codigo):
    if codigo == "es":
        return {}
    try:
        return json.loads((R.APP / "idiomas" / f"{codigo}.json").read_text("utf-8"))
    except Exception:
        return {}


IDIOMA = _elegido()
_CAT = _catalogo(IDIOMA)
INGLES = IDIOMA == "en"


def tr(texto, /, **datos):
    """Texto en el idioma elegido. Los {campos} se completan con `datos` (cualquier nombre, hasta `texto`)."""
    s = _CAT.get(texto, texto) if _CAT else texto
    return s.format(**datos) if datos else s


def elegir(es, en):
    """Para lo que no es una frase fija (listas, expresiones regulares): uno u otro."""
    return en if INGLES else es
