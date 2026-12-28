"""
Latido - tus tareas del día como puntitos flotantes.

- El corazón (punto grande de abajo) late y cambia de color según cuántas cosas
  tenés en curso a la vez. Tocalo para el menú. Arrastrá para mover.
- Cada tarea es un punto arriba del corazón, con un anillo-cronómetro que se
  llena contra tu estimación (rojo si te pasás). Tocalo para ver el detalle.
- Click derecho en un punto: empezar / pausar / terminar rápido.
- Voz (voz.py): micrófono en "Nueva tarea" y "Planificar el día". Whisper corre local
  en la NPU; el plan lo arma la IA que elijas en Ajustes (ia.py: Claude Code, API de
  Anthropic o compatible OpenAI / modelo local) y lo corregís antes de confirmar.
- Los datos quedan en .\\datos\\AAAA-MM-DD.json (uno por día).
"""
import copy
import ctypes
import html
import json
import math
import os
import re
import sys
import threading
import time
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import (QObject, QPoint, QPointF, QRectF, QRegularExpression, Qt, QTime,
                            QTimer, Signal)
from PySide6.QtGui import (QAction, QColor, QCursor, QFont, QGuiApplication, QIcon, QPainter,
                           QLinearGradient, QPainterPath, QPen, QPixmap, QRadialGradient,
                           QRegularExpressionValidator)
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QButtonGroup, QFrame, QGridLayout, QLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QCheckBox, QSlider, QSpinBox, QTextEdit, QTimeEdit, QToolTip, QVBoxLayout,
                               QWidget)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rutas as R  # dónde vive cada cosa: código, instalado o pruebas
from idioma import tr, elegir, INGLES
import idioma as IDI
from version import VERSION
BASE = R.APP
try:  # la voz es opcional: si algo falta, Latido anda igual sin micrófono
    import voz as VOZ
    VOZ_ERROR = ""
except Exception as _e:
    VOZ, VOZ_ERROR = None, str(_e)
import ia as IA  # proveedores de IA del planificador (sin dependencias)
try:  # detector de enfoque (qué programa tenés adelante + presencia); opcional como la voz
    import enfoque as ENF
    import presencia as PRES
except Exception as _e:
    ENF = PRES = None
    ENF_ERROR = str(_e)
try:  # categoría del sitio en Edge/Chrome (con la extensión de extension_navegador/); opcional
    import navegador as NAV
except Exception:
    NAV = None
# LATIDO_DATOS permite probar con una carpeta aparte sin tocar los datos reales (ver rutas.py)
DATA = R.DATOS
CFG_PATH = R.CONFIG
HIST = R.HISTORIAL
ICONO = BASE / "icono.ico"
LOG = R.LOG

# ------------------------------------------------------------------ paleta
BG = "#15171c"
CARD2 = "#1f232b"
LINEA = "#2b303b"
TXT = "#eceef2"
TXT2 = "#9aa1ad"
TXT3 = "#626a78"
VERDE = "#34c77b"
AMBAR = "#f0b43c"
ROJO = "#ff5c5c"
AZUL = "#4f8cff"
PALETA = ["#4f8cff", "#a66bff", "#2ec4b6", "#5ad1ff", "#e879f9", "#7c83ff", "#22d3ee", "#c084fc"]
# (sin rojo, ámbar ni verde: en la columna esos colores significan "te pasaste", "es su hora", "en curso")


def _estilo_guardado():
    try:
        return json.loads(CFG_PATH.read_text("utf-8")).get("estilo", "actual")
    except Exception:
        return "actual"


# estilo años 90: chasis metálico con relieve, pantallas LCD verdes, ranuras terracota.
# Cambia solo el look; se elige desde el menú y se aplica al reiniciar.
RETRO = _estilo_guardado() == "90s"
FUENTE = FUENTE_LCD = "Segoe UI"
if RETRO:
    BG, CARD2, LINEA = "#2b2c38", "#14151b", "#4a4c5c"
    TXT, TXT2, TXT3 = "#e6e8ee", "#a6aab8", "#6e7184"
    VERDE, AMBAR, ROJO, AZUL = "#46f07f", "#f2c94c", "#ff5a4a", "#5b8cff"
    FUENTE, FUENTE_LCD = "Tahoma", "Lucida Console"
LUZ, OSCURO = "#7d7f92", "#0e0e14"   # relieve: borde claro arriba-izquierda, oscuro abajo-derecha
TERRA, TERRA_CLARO = "#d97757", "#ec9a74"
LCD = "#060a07"
BOTON90 = "#4a4c5c"
ESTADOS = {"plan": tr("Planificada"), "activa": tr("En curso"), "pausa": tr("En pausa"), "hecha": tr("Hecha")}
COLOR_ESTADO = {"plan": TXT2, "activa": VERDE, "pausa": AMBAR, "hecha": AZUL}
DIAS = elegir(["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
              ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
MESES = elegir(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                "octubre", "noviembre", "diciembre"],
               ["January", "February", "March", "April", "May", "June", "July", "August", "September",
                "October", "November", "December"])


def color_carga(n):
    return TXT3 if n == 0 else VERDE if n == 1 else AMBAR if n == 2 else ROJO


def mezclar(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(int(a.red() + (b.red() - a.red()) * k), int(a.green() + (b.green() - a.green()) * k),
                  int(a.blue() + (b.blue() - a.blue()) * k))


def color_enfoque(nivel):
    """0 = enfocado (verde) → 0,5 saltando (ámbar) → 1 muy disperso (rojo), en degradé."""
    if nivel <= 0.5:
        return mezclar(VERDE, AMBAR, nivel / 0.5)
    return mezclar(AMBAR, ROJO, (nivel - 0.5) / 0.5)


ENFOQUE_DEF = {"activo": True, "normal": 2.0, "ventana": 10, "ignorar": [], "preg_mirando": 20,
               "preg_reunion": 90, "ultimo_informe": None}


QSS = f"""
* {{ font-family: 'Segoe UI'; color: {TXT}; }}
QLabel {{ background: transparent; }}
QLabel#sub {{ color: {TXT2}; font-size: 12px; }}
QLabel#mini {{ color: {TXT3}; font-size: 11px; font-weight: 600; letter-spacing: 0.5px; }}
QLabel#h1 {{ font-size: 17px; font-weight: 600; }}
QLabel#reloj {{ font-family: 'Segoe UI'; font-size: 30px; font-weight: 600; }}
QLineEdit, QTextEdit, QSpinBox, QTimeEdit {{
    background: {CARD2}; border: 1px solid {LINEA}; border-radius: 10px;
    padding: 6px 9px; font-size: 13px; selection-background-color: {AZUL};
}}
QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QTimeEdit:focus {{ border-color: {AZUL}; }}
QTimeEdit[error="true"] {{ border-color: {ROJO}; color: #ff8a8a; }}
QTextEdit:disabled, QLineEdit:disabled {{ color: {TXT2}; }}
QLabel#aviso {{ color: {TXT2}; font-size: 12px; }}
QLabel#nota {{ color: {TXT2}; font-size: 12px; font-style: italic; }}
QPushButton#texto2 {{ background: transparent; border: none; color: {TXT2}; padding: 6px 8px; }}
QPushButton#texto2:hover {{ color: {TXT}; }}
QLineEdit#titulo {{ background: transparent; border: 1px solid transparent; font-size: 16px;
    font-weight: 600; padding: 3px 6px; }}
QLineEdit#titulo:hover {{ border-color: {LINEA}; }}
QLineEdit#titulo:focus {{ border-color: {AZUL}; background: {CARD2}; }}
QLineEdit[error="true"] {{ border-color: {ROJO}; }}
QPushButton {{ background: {CARD2}; border: 1px solid {LINEA}; border-radius: 15px;
    padding: 7px 15px; font-size: 13px; }}
QPushButton:hover {{ background: {LINEA}; }}
QPushButton#primario {{ background: {VERDE}; color: #0b2417; border: none; font-weight: 600; }}
QPushButton#primario:hover {{ background: #46d88c; }}
QPushButton#pausa {{ background: {AMBAR}; color: #2b2109; border: none; font-weight: 600; }}
QPushButton#pausa:hover {{ background: #ffc552; }}
QPushButton#chip {{ border-radius: 12px; padding: 4px 9px; font-size: 12px; }}
QPushButton#chip:checked {{ background: {AZUL}; border-color: {AZUL}; color: white; }}
QPushButton#texto {{ background: transparent; border: none; color: {TXT3}; padding: 6px 8px; }}
QPushButton#texto:hover {{ color: {ROJO}; }}
QPushButton#cerrar {{ background: transparent; border: none; color: {TXT3}; font-size: 18px;
    padding: 0px 6px; border-radius: 12px; }}
QPushButton#cerrar:hover {{ color: {TXT}; background: {LINEA}; }}
QPushButton#nav {{ border-radius: 13px; padding: 2px 10px; font-size: 14px; }}
QPushButton#navlat {{ background: transparent; border: none; border-radius: 9px; color: {TXT2};
    padding: 8px 14px 8px 10px; text-align: left; font-size: 13px; min-width: 104px; }}
QPushButton#navlat:hover {{ background: {CARD2}; color: {TXT}; }}
QPushButton#navlat:checked {{ background: {LINEA}; color: {TXT}; }}
QPushButton#chip:disabled {{ color: {TXT}; }}
QSlider::groove:horizontal {{ height: 6px; background: {LINEA}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: {TXT}; width: 16px; height: 16px; margin: -5px 0;
    border-radius: 8px; }}
QMenu {{ background: #1a1d24; border: 1px solid {LINEA}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 8px 22px 8px 14px; border-radius: 8px; font-size: 13px; }}
QMenu::item:selected {{ background: {LINEA}; }}
QMenu::separator {{ height: 1px; background: {LINEA}; margin: 5px 8px; }}
QMenu::indicator {{ width: 0px; }}
QToolTip {{ background: #1a1d24; color: {TXT}; border: 1px solid {LINEA}; border-radius: 8px;
    padding: 6px 9px; font-size: 12px; }}
QFrame#tile {{ background: {CARD2}; border-radius: 12px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {LINEA}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""
_ALTO = f"border: 2px solid; border-color: {LUZ} {OSCURO} {OSCURO} {LUZ};"     # en relieve
_HUNDIDO = f"border: 2px solid; border-color: {OSCURO} {LUZ} {LUZ} {OSCURO};"  # hundido
if RETRO:
    QSS = f"""
* {{ font-family: '{FUENTE}'; color: {TXT}; }}
QLabel {{ background: transparent; }}
QLabel#sub {{ color: {TXT2}; font-size: 12px; }}
QLabel#mini {{ color: {TERRA_CLARO}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QLabel#h1 {{ font-size: 17px; font-weight: 700; }}
QLabel#reloj {{ font-family: '{FUENTE_LCD}'; font-size: 28px; color: {VERDE}; background: {LCD};
    {_HUNDIDO} padding: 3px 10px; }}
QLineEdit, QTextEdit, QSpinBox, QTimeEdit {{
    background: {CARD2}; {_HUNDIDO} border-radius: 0px;
    padding: 5px 8px; font-size: 13px; selection-background-color: {TERRA};
}}
QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QTimeEdit:focus {{ border-color: {TERRA}; }}
QTimeEdit[error="true"] {{ border-color: {ROJO}; color: #ff8a8a; }}
QTextEdit:disabled, QLineEdit:disabled {{ color: {TXT2}; }}
QLabel#aviso {{ color: {TXT2}; font-size: 12px; }}
QLabel#nota {{ color: {TXT2}; font-size: 12px; font-style: italic; }}
QPushButton#texto2 {{ background: transparent; border: none; color: {TXT2}; padding: 6px 8px; }}
QPushButton#texto2:hover {{ color: {TXT}; }}
QLineEdit#titulo {{ background: transparent; border: 2px solid transparent; font-size: 16px;
    font-weight: 700; padding: 3px 6px; }}
QLineEdit#titulo:hover {{ border-color: {LINEA}; }}
QLineEdit#titulo:focus {{ background: {CARD2}; {_HUNDIDO} }}
QLineEdit[error="true"] {{ border-color: {ROJO}; }}
QPushButton {{ background: {BOTON90}; {_ALTO} border-radius: 0px; padding: 6px 14px; font-size: 13px; }}
QPushButton:hover {{ background: #575a6c; }}
QPushButton:pressed {{ {_HUNDIDO} padding: 7px 13px 5px 15px; }}
QPushButton#primario {{ background: {VERDE}; color: #06210f; font-weight: 700;
    border: 2px solid; border-color: #b4ffcf #146b33 #146b33 #b4ffcf; }}
QPushButton#primario:hover {{ background: #6bf59a; }}
QPushButton#pausa {{ background: {AMBAR}; color: #2b2109; font-weight: 700;
    border: 2px solid; border-color: #fff0b0 #7a5d12 #7a5d12 #fff0b0; }}
QPushButton#pausa:hover {{ background: #f7d66e; }}
QPushButton#chip {{ padding: 4px 9px; font-size: 12px; }}
QPushButton#chip:checked {{ background: {TERRA}; color: white; {_HUNDIDO} }}
QPushButton#chip:disabled {{ color: {TXT}; }}
QPushButton#texto {{ background: transparent; border: none; color: {TXT3}; padding: 6px 8px; }}
QPushButton#texto:hover {{ color: {ROJO}; }}
QPushButton#cerrar {{ background: {BOTON90}; {_ALTO} color: {TXT}; font-size: 14px;
    padding: 0px 5px; }}
QPushButton#cerrar:hover {{ background: {ROJO}; color: white; }}
QPushButton#nav {{ padding: 2px 10px; font-size: 14px; }}
QPushButton#navlat {{ background: transparent; border: 2px solid transparent; color: {TXT2};
    padding: 7px 14px 7px 10px; text-align: left; font-size: 13px; min-width: 104px; }}
QPushButton#navlat:hover {{ color: {TXT}; background: {BOTON90}; }}
QPushButton#navlat:checked {{ background: {CARD2}; color: {VERDE}; {_HUNDIDO} }}
QSlider::groove:horizontal {{ height: 6px; background: {CARD2}; border: 1px solid; border-color: {OSCURO} {LUZ} {LUZ} {OSCURO}; }}
QSlider::handle:horizontal {{ background: #d9a080; width: 12px; height: 18px; margin: -7px 0;
    border: 1px solid #6b3a26; }}
QMenu {{ background: {BG}; {_ALTO} padding: 3px; }}
QMenu::item {{ padding: 7px 22px 7px 12px; font-size: 13px; }}
QMenu::item:selected {{ background: {TERRA}; color: white; }}
QMenu::separator {{ height: 1px; background: {OSCURO}; border-bottom: 1px solid #5f6174; margin: 4px 6px; }}
QMenu::indicator {{ width: 0px; }}
QToolTip {{ background: {LCD}; color: {TXT}; border: 1px solid {TERRA}; padding: 5px 8px; font-size: 12px; }}
QFrame#tile {{ background: {CARD2}; {_HUNDIDO} }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: {CARD2}; width: 12px; }}
QScrollBar::handle:vertical {{ background: {BOTON90}; {_ALTO} min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""

QSS += f"""
QCheckBox {{ spacing: 8px; font-size: 13px; color: {TXT}; }}
QCheckBox::indicator {{ width: 15px; height: 15px; background: {CARD2};
    border: {'2px solid; border-color: ' + OSCURO + ' ' + LUZ + ' ' + LUZ + ' ' + OSCURO if RETRO else '1px solid ' + LINEA + '; border-radius: 4px'}; }}
QCheckBox::indicator:checked {{ background: {VERDE}; }}
"""


def redondeado(p, r, rx, ry=None):
    """drawRoundedRect; en el estilo 90s, esquinas rectas."""
    if RETRO:
        p.drawRect(r)
    else:
        p.drawRoundedRect(r, rx, rx if ry is None else ry)


def bisel(p, r, hundido=False, grosor=1):
    """Borde 3D de los 90: claro arriba-izquierda y oscuro abajo-derecha (al revés si está hundido)."""
    luz, som = QColor(LUZ), QColor(OSCURO)
    if hundido:
        luz, som = som, luz
    p.save()
    p.setRenderHint(QPainter.Antialiasing, False)
    p.setBrush(Qt.NoBrush)
    for i in range(grosor):
        a = QRectF(r).adjusted(i, i, -i - 1, -i - 1)
        p.setPen(QPen(luz, 1))
        p.drawLine(a.topLeft(), a.topRight())
        p.drawLine(a.topLeft(), a.bottomLeft())
        p.setPen(QPen(som, 1))
        p.drawLine(a.bottomLeft(), a.bottomRight())
        p.drawLine(a.topRight(), a.bottomRight())
    p.restore()


def ranuras(p, x0, x1, y, color, texto="LATIDO"):
    """Barra de título con ranuras y el nombre al medio."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing, False)
    f = QFont(FUENTE)
    f.setPixelSize(10)
    f.setBold(True)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
    p.setFont(f)
    tw = p.fontMetrics().horizontalAdvance(texto) + 14 if texto else 0
    cx = (x0 + x1) / 2
    for k, c in ((0, color), (1, QColor(OSCURO)), (3, color), (4, QColor(OSCURO))):
        p.setPen(QPen(c, 1))
        if tw:
            p.drawLine(QPointF(x0, y + k), QPointF(cx - tw / 2, y + k))
            p.drawLine(QPointF(cx + tw / 2, y + k), QPointF(x1, y + k))
        else:
            p.drawLine(QPointF(x0, y + k), QPointF(x1, y + k))
    if texto:
        p.setPen(color)
        p.drawText(QRectF(cx - tw / 2, y - 5, tw, 15), Qt.AlignCenter, texto)
    p.restore()


# ------------------------------------------------------------------ formato
def fmt_punto(seg):
    m = int(seg // 60)
    return f"{m}'" if m < 60 else f"{m // 60}h{m % 60:02d}"


def fmt_resta(seg):
    """Cuenta regresiva para el punto: 25' … 59s … y si te pasaste, +3'."""
    if seg >= 60:
        return f"{math.ceil(seg / 60)}'" if seg < 3600 else             f"{int(seg // 3600)}h{math.ceil(seg % 3600 / 60):02d}"
    if seg >= 0:
        return f"{int(seg)}s"
    if seg > -60:
        return f"+{int(-seg)}s"
    m = int(-seg // 60)
    return f"+{m}'" if m < 60 else f"+{m // 60}h{m % 60:02d}"


def texto_resta(seg):
    return tr("quedan {duracion}", duracion=fmt_dur(seg)) if seg >= 0 else \
        tr("te pasaste {duracion}", duracion=fmt_dur(-seg))


def fmt_reloj(seg):
    seg = int(seg)
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_dur(seg):
    m = int(round(seg / 60))
    return f"{m} min" if m < 60 else f"{m // 60}h {m % 60:02d}m"


def fecha_larga(f):
    return tr("{dia} {numero} de {mes}", dia=DIAS[f.weekday()], numero=f.day, mes=MESES[f.month - 1])


def fin_del_dia(f):
    return datetime.combine(f + timedelta(days=1), datetime.min.time()).timestamp()


# ------------------------------------------------------------------ disco
def escribir_seguro(ruta, texto):
    """Escribe de forma atómica (archivo temporal + reemplazo). Reintenta: Defender o un programa
    que está leyendo el archivo pueden trabarlo un instante."""
    ruta = Path(ruta)
    tmp = ruta.with_name(ruta.name + ".tmp")
    try:
        tmp.write_text(texto, "utf-8")
        for i in range(6):
            try:
                tmp.replace(ruta)
                return True
            except PermissionError:
                time.sleep(0.05 * (i + 1))
        registro("no pude guardar", ruta.name, "(archivo trabado)")
        return False
    except OSError as e:  # disco lleno, sin permiso, carpeta que ya no existe…
        registro("no pude guardar", ruta.name, "|", e)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        if AL_FALLAR_GUARDADO and ruta.suffix == ".json":  # el .md del historial se rehace solo
            AL_FALLAR_GUARDADO(e)
        return False


AL_FALLAR_GUARDADO = None  # Control pone acá cómo avisarte (una vez cada tanto) que no se pudo guardar


def _num_o(v, defecto):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else defecto


def sanear_tarea(t, colores=PALETA):
    """Una tarea leída de disco, con todos sus campos y tipos bien (o None si no es una tarea).
    Así un archivo editado a mano o de otra versión no tumba la app."""
    if not isinstance(t, dict) or not isinstance(t.get("titulo"), str) or not t["titulo"].strip():
        return None
    t = dict(t)
    t["id"] = str(t.get("id") or uuid.uuid4().hex[:8])
    t["desc"] = t["desc"] if isinstance(t.get("desc"), str) else ""
    t["estado"] = t["estado"] if t.get("estado") in ESTADOS else "plan"
    t["estimado"] = max(1, int(_num_o(t.get("estimado"), 30)))
    t["progreso"] = _num_o(t.get("progreso"), 0)
    t["color"] = t["color"] if isinstance(t.get("color"), str) and QColor(t["color"]).isValid() else colores[0]
    segs = []
    for sg in t.get("segs") if isinstance(t.get("segs"), list) else []:
        if isinstance(sg, (list, tuple)) and len(sg) == 2 and _num_o(sg[0], None) is not None \
                and (sg[1] is None or _num_o(sg[1], None) is not None):
            segs.append([sg[0], sg[1]])
    abiertos = [sg for sg in segs if sg[1] is None]
    for sg in abiertos[:-1]:  # solo puede haber un tramo abierto, el último
        sg[1] = sg[0]
    if t["estado"] == "activa" and not abiertos:
        t["estado"] = "pausa" if segs else "plan"
    if t["estado"] != "activa" and abiertos:
        abiertos[-1][1] = abiertos[-1][0]
    t["segs"] = segs
    t["creada"] = _num_o(t.get("creada"), time.time())
    t["terminada"] = _num_o(t.get("terminada"), None)
    if "hora" in t and not (isinstance(t["hora"], str) and re.fullmatch(r"\d{1,2}:\d{2}", t["hora"])):
        t.pop("hora")
        t.pop("dia_plan", None)
    if "dia_plan" in t and not isinstance(t["dia_plan"], str):
        t.pop("dia_plan")
    if not isinstance(t.get("apps", {}), dict):
        t.pop("apps")
    return t


def apartar_danado(ruta, motivo):
    """Un archivo que no se puede leer no se pisa: se guarda aparte y se avisa."""
    ruta = Path(ruta)
    destino = ruta.with_name(f"{ruta.stem}.corrupto-{datetime.now():%Y%m%d-%H%M%S}{ruta.suffix}")
    try:
        ruta.replace(destino)
    except Exception:
        destino = ruta
    registro("archivo dañado:", ruta.name, "->", destino.name, "|", motivo)
    AVISOS_INICIO.append(tr("<b>No pude leer {archivo}</b><br>Lo guardé aparte como "
                            "{copia} para no perder nada.", archivo=html.escape(ruta.name),
                            copia=html.escape(destino.name)))
    return destino


AVISOS_INICIO = []  # problemas encontrados al arrancar, se muestran como aviso


def esc(x):
    return html.escape(str(x), quote=False)


MULETILLAS = {"nada", "eh", "este", "bueno", "ok", "okay", "gracias", "listo", "dale", "si", "sí", "no",
              "ah", "mm", "mmm", "em", "o", "y", "a", "che", "hola", "chau", "perdón", "perdon"}
if INGLES:  # muletillas en inglés (Whisper transcribe en el idioma de la app)
    MULETILLAS |= {"um", "uh", "hmm", "so", "well", "yeah", "yes", "thanks", "thank", "you", "hi", "hello", "bye",
                   "sorry", "nothing", "done", "the", "and", "oh", "like"}


def es_ruido(titulo):
    """Lo que Whisper devuelve con ruido o muletillas no es una tarea."""
    palabras = re.findall(r"[\wáéíóúñü]+", (titulo or "").lower())
    utiles = [w for w in palabras if w not in MULETILLAS]
    return not utiles or len("".join(utiles)) < 3


VACIAS = {"de", "del", "la", "el", "los", "las", "con", "para", "por", "a", "al", "un", "una", "y",
          "o", "en", "mi", "lo", "que", "se", "su", "sus", "le"}
if INGLES:
    VACIAS |= {"the", "of", "to", "for", "with", "on", "in", "at", "an", "and", "or", "my", "by", "from", "it"}


def parecidas(nombre, tareas, n=3):
    """Tareas que se parecen de verdad (palabras con significado en común o texto parecido); si no, []."""
    import difflib
    nom = (nombre or "").lower()
    pal = set(re.findall(r"\w+", nom)) - VACIAS
    res = []
    for t in tareas:
        tt = t["titulo"].lower()
        comunes = len(pal & (set(re.findall(r"\w+", tt)) - VACIAS))
        r = difflib.SequenceMatcher(None, nom, tt).ratio()
        if comunes or r >= 0.5:
            res.append((comunes, r, t))
    res.sort(key=lambda x: (-x[0], -x[1]))
    return [t for _, _, t in res[:n]]


def norm_hora(h):
    """'9:5' / '9:05' → '09:05' (las horas se comparan como texto)."""
    if not h:
        return h
    try:
        a, b = str(h).strip().split(":")
        return f"{int(a):02d}:{int(b):02d}"
    except ValueError:
        return h


# ------------------------------------------------------------------ modelo
def transcurrido(t, tope):
    total = 0.0
    for a, b in t["segs"]:
        b = tope if b is None else min(b, tope)
        total += max(0.0, b - a)
    return total


def cerrar_seg(t, cuando):
    if t["segs"] and t["segs"][-1][1] is None:
        t["segs"][-1][1] = max(cuando, t["segs"][-1][0])


def hora_plan(t, fecha=None):
    """Hora planificada (HH:MM) si es para ese día; si no, None."""
    if not t.get("hora"):
        return None
    f = (fecha or date.today()).isoformat()
    return norm_hora(t["hora"]) if t.get("dia_plan") in (None, f) else None


def primer_inicio(t):
    return t["segs"][0][0] if t["segs"] else t["creada"]


def ultimo_fin(t):
    return (t["segs"][-1][1] or time.time()) if t["segs"] else t["creada"]


def metricas(tareas, tope):
    ev = []
    for t in tareas:
        for a, b in t["segs"]:
            b = tope if b is None else min(b, tope)
            if b > a:
                ev += [(a, 1), (b, -1)]
    ev.sort(key=lambda e: (e[0], e[1]))
    union = paralelo = 0.0
    maximo = n = 0
    prev = None
    tramos = []
    for ts, d in ev:
        if prev is not None and n > 0 and ts > prev:
            union += ts - prev
            if n >= 2:
                paralelo += ts - prev
            tramos.append((prev, ts, n))
        n += d
        maximo = max(maximo, n)
        prev = ts
    return {"union": union, "paralelo": paralelo, "max": maximo, "tramos": tramos}


# ------------------------------------------------------------------ actividad por tarea
SEGUIS_MIN = 10        # minutos en otros programas para preguntar "¿seguís con…?"
SEGUIS_PERFIL = 300    # s de historia que necesita una tarea para saber qué programas son "suyos"
SEGUIS_PAUSA = 30 * 60  # no volver a preguntar por la misma tarea antes de esto


def tareas_en(tareas, ts):
    """Tareas que estaban corriendo en el momento ts."""
    return [t for t in tareas if any(a <= ts and (b is None or ts <= b) for a, b in t.get("segs", []))]


def actividad(t, n=4):
    """([(programa, segundos)], total): en qué programas se fue el tiempo de la tarea."""
    items = sorted(((s, p) for p, s in (t.get("apps") or {}).items() if s >= 1), reverse=True)
    return [(p, s) for s, p in items[:n]], sum(s for s, _ in items)


def nombre_programa(p):
    return ENF.nombre_lindo(p) if ENF is not None else (p or "").split("#")[0].removesuffix(".exe")


def texto_actividad(t, n=3):
    """"Excel 70% · Teams 20%" (solo lo que pasa del 5%)."""
    top, tot = actividad(t, n)
    if tot < 60:
        return ""
    return " · ".join(f"{nombre_programa(p)} {round(s / tot * 100)}%" for p, s in top if s / tot >= 0.05)


class Dia:
    def __init__(self, fecha=None, solo_lectura=False):
        self.fecha = fecha or date.today()
        self.solo_lectura = solo_lectura
        self.tareas = []
        self.ultimo_latido = None
        self.cargar()

    @staticmethod
    def ruta(f):
        return DATA / f"{f.isoformat()}.json"

    @staticmethod
    def fechas_guardadas():
        DATA.mkdir(exist_ok=True)
        out = []
        for p in DATA.glob("*.json"):
            try:
                out.append(date.fromisoformat(p.stem))
            except ValueError:
                pass
        return sorted(set(out))

    def tope(self):
        if self.fecha == date.today():
            return time.time()
        fin = fin_del_dia(self.fecha)
        return min(self.ultimo_latido or fin, fin)

    def cargar(self):
        p = self.ruta(self.fecha)
        if p.exists():
            try:
                d = json.loads(p.read_text("utf-8"))
                if not isinstance(d, dict):
                    raise ValueError("no es un día de Latido")
            except Exception as e:
                if self.solo_lectura:
                    return
                apartar_danado(p, e)
                self._traer_pendientes()
                return
            crudas = d.get("tareas") if isinstance(d.get("tareas"), list) else []
            self.tareas = [t for t in (sanear_tarea(x) for x in crudas) if t is not None]
            if len(self.tareas) < len(crudas):
                registro("tareas descartadas por estar dañadas:", len(crudas) - len(self.tareas), p.name)
            self.ultimo_latido = _num_o(d.get("ultimo_latido"), None)
            if not self.solo_lectura:
                self._reparar_corte()
        elif not self.solo_lectura:
            self._traer_pendientes()

    def _reparar_corte(self):
        # La app estuvo cerrada (PC apagada) con tareas en curso: no contar ese hueco.
        if self.ultimo_latido and time.time() - self.ultimo_latido > 300:
            for t in self.tareas:
                if t["estado"] == "activa":
                    cerrar_seg(t, self.ultimo_latido)
                    t["estado"] = "pausa"
            self.guardar()

    def _traer_pendientes(self, seguir_activas=()):
        previas = [f for f in self.fechas_guardadas() if f < self.fecha]
        if not previas:
            return
        f = previas[-1]
        p = self.ruta(f)
        try:
            d = json.loads(p.read_text("utf-8"))
            if not isinstance(d, dict):
                return
        except Exception:
            return
        crudas = d.get("tareas") if isinstance(d.get("tareas"), list) else []
        d["tareas"] = [t for t in (sanear_tarea(x) for x in crudas) if t is not None]
        fin = min(_num_o(d.get("ultimo_latido"), None) or fin_del_dia(f), fin_del_dia(f))
        cambio = False
        for t in d.get("tareas", []):
            if t["estado"] == "activa":
                cerrar_seg(t, fin)
                t["estado"] = "pausa"
                cambio = True
        if cambio:
            escribir_seguro(p, json.dumps(d, ensure_ascii=False, indent=1))
        for t in d.get("tareas", []):
            if t["estado"] == "hecha":
                continue
            nueva = dict(t, id=uuid.uuid4().hex[:8], segs=[], creada=time.time(), de_antes=True,
                         estado="pausa" if t["segs"] else "plan", apps={})
            nueva.pop("seguis_t", None)
            if (t.get("dia_plan") or "") < self.fecha.isoformat():  # la hora era para un día que ya pasó
                nueva.pop("hora", None)
                nueva.pop("dia_plan", None)
            if t["id"] in seguir_activas:
                nueva["estado"] = "activa"
                nueva["segs"] = [[fin_del_dia(f), None]]
            self.tareas.append(nueva)
        self.guardar()

    def revisar_fecha(self):
        """Si la app quedó abierta pasada la medianoche, arranca el día nuevo."""
        hoy = date.today()
        if hoy == self.fecha:
            return False
        fin = fin_del_dia(self.fecha)
        activas = {t["id"] for t in self.tareas if t["estado"] == "activa"}
        for t in self.tareas:
            if t["estado"] == "activa":
                cerrar_seg(t, fin)
                t["estado"] = "pausa"
        self.guardar()
        self.fecha, self.tareas, self.ultimo_latido = hoy, [], None
        self._traer_pendientes(seguir_activas=activas)
        return True

    def guardar(self):
        if self.solo_lectura:
            return
        DATA.mkdir(exist_ok=True)
        self.ultimo_latido = time.time()
        datos = {"fecha": self.fecha.isoformat(), "ultimo_latido": self.ultimo_latido,
                 "tareas": self.tareas}
        escribir_seguro(self.ruta(self.fecha), json.dumps(datos, ensure_ascii=False, indent=1))
        exportar_historial(self)

    def color_libre(self):
        usados = {t["color"] for t in self.tareas if t["estado"] != "hecha"}
        for c in PALETA:
            if c not in usados:
                return c
        return PALETA[len(self.tareas) % len(PALETA)]

    def nueva(self, titulo, desc, estimado, empezar, hora=None, dia_plan=None):
        t = {"id": uuid.uuid4().hex[:8], "titulo": titulo, "desc": desc, "estimado": estimado,
             "estado": "plan", "progreso": 0, "color": self.color_libre(), "segs": [],
             "creada": time.time(), "terminada": None}
        if hora:
            t["hora"] = norm_hora(hora)
            t["dia_plan"] = dia_plan or self.fecha.isoformat()
        self.tareas.append(t)
        if empezar:
            self.empezar(t)
        self.guardar()
        return t

    def empezar(self, t):
        if t["estado"] != "activa":
            t["segs"].append([time.time(), None])
            t["estado"] = "activa"
        self.guardar()

    def pausar(self, t):
        cerrar_seg(t, time.time())
        if t["estado"] == "activa":
            t["estado"] = "pausa"
        self.guardar()

    def terminar(self, t):
        cerrar_seg(t, time.time())
        t["estado"] = "hecha"
        t["progreso"] = 100
        t["terminada"] = time.time()
        self.guardar()

    def borrar(self, t):
        self.tareas = [x for x in self.tareas if x["id"] != t["id"]]
        self.guardar()

    def activas(self):
        return [t for t in self.tareas if t["estado"] == "activa"]

    def visibles(self):
        """Orden desde el corazón hacia arriba: en curso, en pausa, planificadas."""
        act = sorted((t for t in self.tareas if t["estado"] == "activa"), key=primer_inicio)
        pau = sorted((t for t in self.tareas if t["estado"] == "pausa"), key=ultimo_fin)
        pla = sorted((t for t in self.tareas if t["estado"] == "plan"),  # la próxima, más cerca
                     key=lambda t: (hora_plan(t, self.fecha) or "99:99", t["creada"]))
        return act + pau + pla


# ------------------------------------------------------------------ historial en Markdown
def _hora(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def _celda(texto):
    return str(texto).replace("|", "\\|").replace("\n", " ")


def _desvio(real, est):
    if not est:
        return "—"
    d = real - est
    return f"{'+' if d >= 0 else '−'}{fmt_dur(abs(d))}"


def md_dia(dia):
    tope = dia.tope()
    ts = dia.tareas
    m = metricas(ts, tope)
    hechas = [t for t in ts if t["estado"] == "hecha"]
    con_tiempo = [t for t in ts if t["segs"]]
    fecha = fecha_larga(dia.fecha)
    L = [tr("# {fecha} de {anio}", fecha=fecha[:1].upper() + fecha[1:], anio=dia.fecha.year), ""]
    if dia.fecha == date.today():
        L += [tr("_Actualizado a las {hora} (se reescribe solo mientras Latido está abierto)_",
                hora=f"{datetime.now():%H:%M}"), ""]

    pct = tr(" ({porcentaje}% del tiempo)", porcentaje=int(m['paralelo'] / m['union'] * 100)) if m["union"] else ""
    L += [tr("## Resumen"), "",
          tr("- **Tiempo dedicado:** {duracion}", duracion=fmt_dur(m['union'])),
          tr("- **Con 2 o más tareas a la vez:** {duracion}{porcentaje}", duracion=fmt_dur(m['paralelo']),
             porcentaje=pct),
          tr("- **Máximo de tareas a la vez:** {maximo}", maximo=m['max']),
          tr("- **Hechas:** {hechas} de {total}", hechas=len(hechas), total=len(ts))]
    if con_tiempo:
        e_tot = sum(t["estimado"] * 60 for t in con_tiempo)
        r_tot = sum(transcurrido(t, tope) for t in con_tiempo)
        if e_tot:
            dv = (r_tot - e_tot) / e_tot * 100
            L.append(tr("- **Estimación:** estimaste {estimado}, te llevó {real} ({desvio}%)",
                        estimado=fmt_dur(e_tot), real=fmt_dur(r_tot),
                        desvio=f"{'+' if dv >= 0 else '−'}{abs(int(dv))}"))
        top = max(con_tiempo, key=lambda t: transcurrido(t, tope))
        L.append(tr("- **A lo que más tiempo le dedicaste:** {tarea}", tarea=top['titulo']))

    orden = sorted(ts, key=lambda t: (t["estado"] == "plan", hora_plan(t, dia.fecha) or "",
                                      primer_inicio(t)))
    L += ["", tr("## Tareas"), ""]
    if not ts:
        L.append(tr("_Sin tareas._"))
    else:
        L += [tr("| Tarea | Plan | Estado | Estimado | Real | Diferencia | Cómo voy |"),
              "|---|---|---|---|---|---|---|"]
        for t in orden:
            real = transcurrido(t, tope)
            est = t["estimado"] * 60
            L.append(f"| {_celda(t['titulo'])} | {hora_plan(t, dia.fecha) or '—'} | "
                     f"{ESTADOS[t['estado']]} | {fmt_dur(est)} | "
                     f"{fmt_dur(real) if t['segs'] else '—'} | "
                     f"{_desvio(real, est) if t['segs'] else '—'} | {t.get('progreso', 0)}% |")

    # momentos de multitasking: tramos contiguos con 2+ en curso
    bloques = []
    for a, b, n in m["tramos"]:
        if n >= 2:
            if bloques and abs(bloques[-1][1] - a) < 1:
                bloques[-1][1] = b
                bloques[-1][2] = max(bloques[-1][2], n)
            else:
                bloques.append([a, b, n])
    bloques = [x for x in bloques if x[1] - x[0] >= 60]
    if bloques:
        L += ["", tr("## Momentos con varias cosas a la vez"), ""]
        for a, b, n in bloques:
            L.append(tr("- {desde}–{hasta} · {duracion} · hasta {cantidad} a la vez", desde=_hora(a),
                        hasta=_hora(b), duracion=fmt_dur(b - a), cantidad=n))

    if ts:
        L += ["", tr("## Detalle"), ""]
        for t in orden:
            real = transcurrido(t, tope)
            L += [f"### {t['titulo']}", "",
                  tr("- **Estado:** {estado} · **Cómo voy:** {progreso}%", estado=ESTADOS[t['estado']],
                     progreso=t.get('progreso', 0)),
                  tr("- **Estimado:** {estimado} · **Real:** {real}", estimado=fmt_dur(t['estimado'] * 60),
                     real=fmt_dur(real) if t['segs'] else '—')]
            if hora_plan(t, dia.fecha):
                L.append(tr("- **Planificada para:** {hora}", hora=hora_plan(t, dia.fecha)))
            if t["segs"]:
                tramos = ", ".join(f"{_hora(a)}–{_hora(b) if b else tr('en curso')}" for a, b in t["segs"])
                L.append(tr("- **Tramos:** {tramos}", tramos=tramos))
            if texto_actividad(t, 5):
                L.append(tr("- **En qué la usaste:** {programas}", programas=texto_actividad(t, 5)))
            if t.get("de_antes"):
                L.append(tr("- _Venía de un día anterior_"))
            if t.get("desc"):
                L += [""] + [f"> {linea}" if linea else ">" for linea in t["desc"].splitlines()]
            L.append("")
    return "\n".join(L).rstrip() + "\n"


_INDICE = {}  # fecha -> (fecha de modificación del archivo, resumen del día)
_INDICE_TXT = [None]  # último historial.md escrito (si no cambió, no se reescribe)


def dias_guardados():
    """{fecha: modificado} en una sola pasada por la carpeta (en Windows scandir trae la fecha gratis)."""
    out = {}
    try:
        with os.scandir(DATA) as it:
            for e in it:
                if e.name.endswith(".json"):
                    try:
                        out[date.fromisoformat(e.name[:-5])] = e.stat().st_mtime
                    except ValueError:
                        pass
    except FileNotFoundError:
        pass
    return out


def resumen_dia(f, mt=None):
    """Resumen de un día guardado, cacheado: solo se recalcula si el archivo cambió."""
    if mt is None:
        try:
            mt = Dia.ruta(f).stat().st_mtime
        except OSError:
            return None
    if f in _INDICE and _INDICE[f][0] == mt:
        return _INDICE[f][1]
    d = Dia(f, solo_lectura=True)
    if d.tareas:
        m = metricas(d.tareas, d.tope())
        r = {"union": m["union"], "paralelo": m["paralelo"], "max": m["max"], "total": len(d.tareas),
             "hechas": sum(1 for t in d.tareas if t["estado"] == "hecha")}
    else:
        r = None
    _INDICE[f] = (mt, r)
    return r


def escribir_indice():
    filas = []
    dias = dias_guardados()
    for f in sorted(dias, reverse=True):
        r = resumen_dia(f, dias[f])
        if not r:
            continue
        nombre = tr("{dia} {d}/{m}/{anio}", dia=DIAS[f.weekday()][:3], d=f.day, m=f.month, anio=f.year)
        filas.append(f"| [{nombre}]({f.isoformat()}.md) | {fmt_dur(r['union'])} | "
                     f"{fmt_dur(r['paralelo'])} | {r['max']} | "
                     + tr("{hechas} de {total}", hechas=r['hechas'], total=r['total']) + " |")
    L = [tr("# Historial de Latido"), "",
         tr("Un archivo por día. Se actualiza solo mientras Latido está abierto."), "",
         tr("| Día | Tiempo dedicado | 2+ a la vez | Máx. a la vez | Hechas |"),
         "|---|---|---|---|---|"] + filas
    texto = "\n".join(L) + "\n"
    if texto != _INDICE_TXT[0]:
        escribir_seguro(HIST / "historial.md", texto)
        _INDICE_TXT[0] = texto


def exportar_historial(dia):
    try:
        HIST.mkdir(exist_ok=True)
        escribir_seguro(HIST / f"{dia.fecha.isoformat()}.md", md_dia(dia))
        escribir_indice()
    except Exception as e:
        registro("historial fallo:", e)  # el historial nunca debe frenar la app


def completar_historial():
    """Genera los .md de días que todavía no tienen (p.ej. la primera vez)."""
    try:
        HIST.mkdir(exist_ok=True)
        for f in Dia.fechas_guardadas():
            destino = HIST / f"{f.isoformat()}.md"
            if not destino.exists() and f != date.today():
                destino.write_text(md_dia(Dia(f, solo_lectura=True)), "utf-8")
        escribir_indice()
    except Exception:
        pass


# ------------------------------------------------------------------ config
def leer_cfg():
    base = {"x": None, "bottom": None, "encima": True, "sonido": True,
            "atajos": dict(ATAJOS_DEF)}  # los atajos se pueden cambiar acá (ej. "Ctrl+Shift+F9")
    if CFG_PATH.exists():
        try:
            leida = json.loads(CFG_PATH.read_text("utf-8"))
            if not isinstance(leida, dict):
                raise ValueError("no es una configuración de Latido")
            base.update(sanear_cfg(leida))
        except Exception as e:
            apartar_danado(CFG_PATH, e)
    base["enfoque"] = {**ENFOQUE_DEF, **(base.get("enfoque") or {})}
    base["atajos"] = {**ATAJOS_DEF, **base["atajos"]}
    return base


_NUM = (int, float)
TIPOS_CFG = {  # clave: (tipos válidos, valores válidos o None)
    "x": (_NUM + (type(None),), None), "bottom": (_NUM + (type(None),), None), "ancho_col": (_NUM, None),
    "encima": (bool, None), "sonido": (bool, None), "una_a_la_vez": (bool, None),
    "preguntar_seguis": (bool, None), "intro_vista": (bool, None),
    "atajos": (dict, None), "enfoque": (dict, None), "ia": (dict, None), "vocabulario": (list, None),
    "personaje": (str, ("lati", "corazon", "claude")), "idioma": (str, ("auto", "es", "en")),
    "tamano": (str, None), "estilo": (str, ("actual", "90s")), "voz_dormir_min": (_NUM + (type(None),), None),
}


def sanear_cfg(leida):
    """Saca de la config lo que tenga un tipo o un valor que Latido no entiende: vuelve al de
    fábrica en vez de romper (por ejemplo, un config.json editado a mano)."""
    buena = {}
    for k, v in leida.items():
        regla = TIPOS_CFG.get(k)
        if regla is None:
            buena[k] = v  # clave que no valida acá (la usa otra parte, con sus propios cuidados)
            continue
        tipos, valores = regla
        if isinstance(v, bool) and bool not in (tipos if isinstance(tipos, tuple) else (tipos,)):
            ok = False  # True/False no valen como número
        else:
            ok = isinstance(v, tipos) and (valores is None or v in valores)
        if k == "tamano":
            ok = ok and v in TAMANOS
        if ok and isinstance(v, float) and not math.isfinite(v):
            ok = False
        if not ok:
            registro("config: valor ignorado", k, repr(v)[:40])
            continue
        if k == "vocabulario":
            v = [w for w in v if isinstance(w, str)][:40]
        elif k == "atajos":
            v = {n: a for n, a in v.items() if n in ATAJOS_DEF and isinstance(a, str) and parsear_atajo(a)}
        elif k == "enfoque":
            v = {n: x for n, x in v.items() if n in ENFOQUE_DEF and (
                ENFOQUE_DEF[n] is None or isinstance(x, type(ENFOQUE_DEF[n])) or
                (isinstance(ENFOQUE_DEF[n], float) and isinstance(x, int) and not isinstance(x, bool)))}
        buena[k] = v
    return buena


def guardar_cfg(cfg):
    try:
        escribir_seguro(CFG_PATH, json.dumps(cfg, indent=2))
    except Exception as e:
        registro("config no guardada:", e)


def estilizar_menu(m):
    m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    m.setAttribute(Qt.WA_TranslucentBackground)
    return m


def accion(menu, texto, fn):
    a = QAction(texto, menu)
    a.triggered.connect(lambda checked=False: fn())
    menu.addAction(a)
    return a


# ------------------------------------------------------------------ el bichito de Claude Code
# Sale del logo en bloques del CLI:   ▐▛███▜▌ / ▝▜█████▛▘ / ▘▘ ▝▝   -> grilla de 18 x 5.
# Cada "pixel" es el doble de alto que de ancho (como un cuarto de carácter en la terminal).
CLAWD = "#D97757"
CLAWD_OJO = "#1d1410"


def dibujar_clawd(p, cx, cy, uw, pose=None, color=CLAWD):
    """Dibuja el personaje centrado en (cx, cy). uw = ancho de un pixel (alto = 2*uw).
    pose: dy, dx, mirar (-1/0/1), ojos ("abiertos"/"cerrados"), brazo_izq/brazo_der
    ("abajo"/"arriba"), piernas ("quietas"/"A"/"B"/"recogidas")."""
    pose = pose or {}
    uh = uw * 2
    x0 = cx - 9 * uw + pose.get("dx", 0)
    y0 = cy - 2.5 * uh + pose.get("dy", 0)
    p.setPen(Qt.NoPen)

    def px(x, y, c, alto=1.0, desde=0.0):
        p.setBrush(c if isinstance(c, QColor) else QColor(c))
        p.drawRect(QRectF(x0 + x * uw - 0.3, y0 + (y + desde) * uh - 0.3, uw + 0.6, uh * alto + 0.6))

    for y in range(4):  # cuerpo
        for x in range(3, 15):
            px(x, y, color)
    brazos = {"izq": {"abajo": [(1, 2), (2, 2)], "arriba": [(2, 1), (1, 0)]},
              "der": {"abajo": [(15, 2), (16, 2)], "arriba": [(15, 1), (16, 0)]}}
    for lado in ("izq", "der"):
        for x, y in brazos[lado][pose.get(f"brazo_{lado}", "abajo")]:
            px(x, y, color)
    piernas = pose.get("piernas", "quietas")
    for i, x in enumerate((4, 6, 11, 13)):
        if piernas == "recogidas":
            px(x, 4, color, alto=0.45)
        elif piernas in ("A", "B") and (i % 2 == (0 if piernas == "A" else 1)):
            px(x, 4, color, alto=0.5)  # pierna levantada
        else:
            px(x, 4, color)
    m = pose.get("mirar", 0)
    ojo = color if isinstance(color, QColor) and color.alpha() < 255 else CLAWD_OJO  # en la sombra, sin ojos
    for x in (5 + m, 12 + m):  # ojos
        if pose.get("ojos", "abiertos") == "cerrados":
            px(x, 1, ojo, alto=0.22, desde=0.6)
        else:
            px(x, 1, ojo)


# ------------------------------------------------------------------ Lati, el personaje de Latido
# Un corazón pixelado con brazos y piernas. Misma caja (18 x 10 pixeles) y mismas poses que el
# anterior, así todas las animaciones (salto, festejo, saludo, mirar, baile) le sirven igual.
LATI = "#EC6F8E"
LATI_OJO = "#2a1018"
LATI_CUERPO = [  # columnas 4..13, filas de un pixel
    ".XXX..XXX.",
    "XXXXXXXXXX",
    "XXXXXXXXXX",
    "XXXXXXXXXX",
    ".XXXXXXXX.",
    "..XXXXXX..",
    "...XXXX...",
    "....XX....",
]


def dibujar_lati(p, cx, cy, uw, pose=None, color=LATI):
    """Dibuja a Lati centrado en (cx, cy). uw = ancho de un pixel. Mismas poses que dibujar_clawd."""
    pose = pose or {}
    x0 = cx - 9 * uw + pose.get("dx", 0)
    y0 = cy - 5 * uw + pose.get("dy", 0)
    p.setPen(Qt.NoPen)

    def px(x, y, c, alto=1.0, desde=0.0):
        p.setBrush(c if isinstance(c, QColor) else QColor(c))
        p.drawRect(QRectF(x0 + x * uw - 0.3, y0 + (y + desde) * uw - 0.3, uw + 0.6, uw * alto + 0.6))

    for y, fila_ in enumerate(LATI_CUERPO):
        for i, ch in enumerate(fila_):
            if ch == "X":
                px(4 + i, y, color)
    brazos = {"izq": {"abajo": [(3, 4), (2, 5)], "arriba": [(3, 2), (2, 1), (2, 0)]},
              "der": {"abajo": [(14, 4), (15, 5)], "arriba": [(14, 2), (15, 1), (15, 0)]}}
    for lado in ("izq", "der"):
        for x, y in brazos[lado][pose.get(f"brazo_{lado}", "abajo")]:
            px(x, y, color)
    piernas = pose.get("piernas", "quietas")
    for i, x in enumerate((7, 10)):
        if piernas == "recogidas":
            px(x, 7, color, alto=1.2)
        elif piernas in ("A", "B") and (i % 2 == (0 if piernas == "A" else 1)):
            px(x, 7, color, alto=1.8)  # pierna levantada
        else:
            px(x, 7, color, alto=3.0)
    if isinstance(color, QColor) and color.alpha() < 255:
        return  # en la sombra, sin ojos
    m = pose.get("mirar", 0)
    for x in (6 + m, 11 + m):  # ojos de 1 x 2
        if pose.get("ojos", "abiertos") == "cerrados":
            px(x, 2, LATI_OJO, alto=0.45, desde=1.2)
        else:
            px(x, 2, LATI_OJO, alto=2.0)


PERSONAJE_DEF = "lati"


def personaje(cfg):
    return cfg.get("personaje", PERSONAJE_DEF)


def nombre_personaje(cfg, objeto=False):
    """Cómo nombrarlo en una frase: sujeto ("Lati toma el color…") u objeto ("Tocá a Lati…")."""
    k = personaje(cfg)
    if k == "corazon":
        return elegir("el corazón", "the heart") if objeto else elegir("El corazón", "The heart")
    nombre = "Clawd" if k == "claude" else "Lati"
    return elegir("a " + nombre, nombre) if objeto else nombre


# ------------------------------------------------------------------ la columna de puntos
# Tamaños: "normal" (por defecto) y "compacto". Se eligen en el panel → Ajustes.
TAMANOS = {
    "normal": {"W": 84, "R": 17, "HR": 24, "GAP": 8, "PAD": 12, "UW": 2.4, "FS": 10, "ARO": 3.0},
    "compacto": {"W": 60, "R": 11, "HR": 18, "GAP": 6, "PAD": 10, "UW": 1.8, "FS": 0, "ARO": 2.4},
}
MAX_PUNTOS = 5   # con más tareas, las de más arriba se juntan en un "+N"
CHIP = 18        # alto del "+N"


class Columna(QWidget):
    DUR = {"salto": 0.7, "festejo": 1.8, "saludo": 1.4, "mirar": 1.8, "baile": 1.6}

    def __init__(self, ctrl):
        super().__init__(None)
        self.ctrl = ctrl
        self.setWindowTitle("Latido")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.items = []
        self.ocultas = []
        self.hover = None
        self.press = None
        self.arrastrando = False
        self.t0 = time.time()
        self.accion, self.accion_t0 = None, 0.0  # animación de Clawd en curso (solo ante eventos)
        self.prox_parpadeo = time.time() + 3
        self._nivel_vis = None  # nivel de enfoque que se está mostrando (va hacia el real)
        self._toca_ahora = None
        self.medidas()
        self.aplicar_flags()
        self.reloj = QTimer(self)
        self.reloj.setSingleShot(True)
        self.reloj.timeout.connect(self._tic)
        self.reloj.start(40)

    def medidas(self):
        m = TAMANOS.get(self.ctrl.cfg.get("tamano"), TAMANOS["normal"])
        self.W, self.R, self.HR, self.GAP, self.PAD = m["W"], m["R"], m["HR"], m["GAP"], m["PAD"]
        self.UW, self.FS, self.ARO = m["UW"], m["FS"], m["ARO"]

    # --- repintado: 25 por segundo solo mientras algo se mueve; si no, una vez por segundo
    def animando(self):
        if self.accion is not None or getattr(self.ctrl, "escucha", ""):
            return True
        if personaje(self.ctrl.cfg) == "corazon" and self.ctrl.dia.activas():
            return True  # el corazón late
        e = getattr(self.ctrl, "enfoque_estado", None)
        # nivel es None mientras no hay datos suficientes (ej. al volver de un rato ausente)
        return bool(e and self._nivel_vis is not None and e.get("nivel") is not None
                    and abs(e["nivel"] - self._nivel_vis) > 0.04)

    def _tic(self):
        self.update()
        ahora = time.time()
        if self.animando():
            ms = 40
        else:  # quieto: se despierta para el próximo parpadeo o al segundo
            ms = int(max(40, min(1000, (self.prox_parpadeo - ahora) * 1000)))
        rot = getattr(self.ctrl, "rotulos", None)
        if rot is not None and rot.isVisible() and ahora - getattr(self, "_rot_t", 0) > 0.5:
            self._rot_t = ahora
            rot.update()
        self.reloj.start(ms)

    def aplicar_flags(self):
        flags = Qt.FramelessWindowHint
        if self.ctrl.cfg["encima"]:
            flags |= Qt.WindowStaysOnTopHint | Qt.Tool  # Tool: no ocupa lugar en la barra de tareas
        visible = self.isVisible()
        self.setWindowFlags(flags)
        if visible:
            self.show()

    def alto_para(self, n, mas=False):
        return self.PAD * 2 + 2 * self.HR + n * (2 * self.R + self.GAP) + (CHIP + self.GAP if mas else 0)

    def relayout(self):
        cfg = self.ctrl.cfg
        viejo = cfg.get("ancho_col", 116)
        self.medidas()
        todas = self.ctrl.dia.visibles()
        self.ocultas = todas[MAX_PUNTOS:]
        h = self.alto_para(min(len(todas), MAX_PUNTOS), bool(self.ocultas))
        x, b = int(cfg["x"]), int(cfg["bottom"])
        pant = QGuiApplication.screenAt(QPoint(x + viejo // 2, b - 10)) or QGuiApplication.primaryScreen()
        g = pant.availableGeometry()
        if viejo != self.W:  # cambió el ancho: si está a la derecha, que no se despegue del borde
            if x + viejo // 2 > g.center().x():
                x += viejo - self.W
            cfg["x"], cfg["ancho_col"] = x, self.W
            guardar_cfg(cfg)
        self.setFixedSize(self.W, h)
        # nunca fuera de la pantalla, por más tareas que haya o adonde la hayas arrastrado
        x = max(g.left(), min(x, g.right() - self.W + 1))
        y = max(g.top(), min(b - h, g.bottom() - h + 1))
        self.move(x, y)
        self.update()
        rot = getattr(self.ctrl, "rotulos", None)
        if rot is not None and rot.isVisible():
            rot.ubicar()

    def centro_corazon(self):
        return self.W / 2, self.height() - self.PAD - self.HR

    def a_la_derecha(self):
        g = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        return self.frameGeometry().center().x() > g.center().x()

    # --- pintura
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ahora = time.time()
        fase = ahora - self.t0
        cx, hcy = self.centro_corazon()
        vis = self.ctrl.dia.visibles()[:MAX_PUNTOS]
        self.items = []
        ya = datetime.now().strftime("%H:%M")
        vencidas = [t for t in vis if t["estado"] == "plan" and (hora_plan(t) or "99") <= ya]
        self._toca_ahora = max(vencidas, key=hora_plan) if vencidas else None
        paso = 2 * self.R + self.GAP
        tope = hcy - self.HR - self.GAP - self.R - (len(vis) - 1) * paso
        if self.ocultas:
            tope = hcy - self.HR - self.GAP - len(vis) * paso - CHIP / 2
        if vis:  # "columna vertebral" que une los puntos
            if RETRO:
                p.setPen(QPen(QColor(LUZ), 2, Qt.DotLine))
            else:
                p.setPen(QPen(QColor(255, 255, 255, 28), 2))
            p.drawLine(QPointF(cx, tope), QPointF(cx, hcy))
        for i, t in enumerate(vis):
            cy = hcy - self.HR - self.GAP - self.R - i * paso
            self.pintar_punto(p, cx, cy, t, ahora)
            self.items.append((cx, cy, self.R, t))
        if self.ocultas:
            self.pintar_mas(p, cx, tope)
            self.items.append((cx, tope, CHIP * 0.9, "mas"))
        self.pintar_corazon(p, cx, hcy, fase, ahora)
        self.items.append((cx, hcy, self.HR, None))

    def pintar_nuevo(self, p, cx, cy):
        r = self.R * (1.08 if self.hover == "nuevo" else 1.0)
        col = QColor(VERDE if self.hover == "nuevo" else TXT2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(col, 1.6, Qt.DashLine))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(QPen(col, 2.2, Qt.SolidLine, Qt.RoundCap))
        s = r * 0.42
        p.drawLine(QPointF(cx - s, cy), QPointF(cx + s, cy))
        p.drawLine(QPointF(cx, cy - s), QPointF(cx, cy + s))

    def pintar_mas(self, p, cx, cy):
        txt = f"+{len(self.ocultas)}"
        f = QFont(FUENTE_LCD if RETRO else FUENTE)
        f.setPixelSize(10)
        f.setBold(not RETRO)
        p.setFont(f)
        w = max(CHIP + 6, p.fontMetrics().horizontalAdvance(txt) + 12)
        r = QRectF(cx - w / 2, cy - CHIP / 2, w, CHIP)
        if RETRO:
            p.fillRect(r, QColor(LCD))
            bisel(p, r, hundido=True)
            p.setPen(QColor(VERDE))
        else:
            p.setPen(QPen(QColor(LINEA), 1))
            p.setBrush(QColor(22, 24, 30, 240) if self.hover != "mas" else QColor(LINEA))
            p.drawRoundedRect(r, CHIP / 2, CHIP / 2)
            p.setPen(QColor(TXT))
        p.drawText(r, Qt.AlignCenter, txt)

    def pintar_punto(self, p, cx, cy, t, ahora):
        r = self.R * (1.08 if self.hover is t else 1.0)
        c = QPointF(cx, cy)
        col = QColor(t["color"])
        est = t["estimado"] * 60
        el = transcurrido(t, ahora)
        frac = el / est if est > 0 else 0
        pasado = frac > 1
        estado = t["estado"]

        if estado == "activa":  # halo fijo: es la que está en curso
            g = QRadialGradient(c, r + 8)
            g.setColorAt(0.6, QColor(col.red(), col.green(), col.blue(), 95))
            g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(c, r + 8, r + 8)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(6, 10, 7, 248) if RETRO else QColor(22, 24, 30, 245))
        p.drawEllipse(c, r, r)
        if RETRO:  # aro con relieve: luz arriba-izquierda, sombra abajo-derecha
            p.setBrush(Qt.NoBrush)
            aro = QRectF(cx - r - 1, cy - r - 1, 2 * r + 2, 2 * r + 2)
            p.setPen(QPen(QColor(LUZ), 2, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(aro, 45 * 16, 180 * 16)
            p.setPen(QPen(QColor(OSCURO), 2, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(aro, 225 * 16, 180 * 16)
        if estado == "activa":
            tinte = QColor(col)
            tinte.setAlpha(60)
            p.setPen(Qt.NoPen)
            p.setBrush(tinte)
            p.drawEllipse(c, r, r)

        ancho = self.ARO
        rr = r - ancho / 2 - 1
        rect = QRectF(cx - rr, cy - rr, 2 * rr, 2 * rr)
        if estado == "plan":
            if t is self._toca_ahora:  # ya es su hora: aro ámbar fijo
                p.setPen(QPen(QColor(AMBAR), 2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, r + 3, r + 3)
            pen = QPen(QColor(col.red(), col.green(), col.blue(), 160), 2)
            pen.setDashPattern([2.2, 2.6])
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(rect)
        else:
            pista = QColor(col)
            pista.setAlpha(55 if estado == "activa" else 35)
            p.setPen(QPen(pista, ancho))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(rect)
            arco = QColor(ROJO) if pasado else QColor(col)
            if estado == "pausa":
                arco = arco.darker(150)
            span = 360 if pasado else max(0.0, 1.0 - frac) * 360  # se vacía hasta 0
            if span > 0.5:
                pen = QPen(arco, ancho, Qt.SolidLine, Qt.RoundCap)
                if RETRO:  # el arco en segmentos, como un vúmetro de LEDs
                    pen = QPen(arco, ancho, Qt.CustomDashLine, Qt.FlatCap)
                    pen.setDashPattern([1.1, 0.55])
                p.setPen(pen)
                p.drawArc(rect, 90 * 16, int(-span * 16))

        # el número significa siempre lo mismo: cuánto le queda (+ si te pasaste)
        pausa_y = cy
        if self.FS:
            f = QFont(FUENTE_LCD)
            f.setPixelSize(self.FS)
            f.setBold(not RETRO)
            p.setFont(f)
            txt = fmt_resta(est - el)
            if pasado:
                tc = QColor("#ff8a8a")
            elif estado == "activa":
                tc = QColor(VERDE if RETRO else TXT)
            else:
                tc = QColor(TXT2)
            p.setPen(tc)
            dy = -3 if estado == "pausa" else 0
            p.drawText(QRectF(cx - r, cy - r + dy, 2 * r, 2 * r), Qt.AlignCenter, txt)
            pausa_y = cy + r * 0.42
        if estado == "pausa":  # dos barritas de pausa
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(AMBAR))
            h = max(4.0, r * 0.36)
            redondeado(p, QRectF(cx - 3.4, pausa_y - h / 2, 2.4, h), 1, 1)
            redondeado(p, QRectF(cx + 1.0, pausa_y - h / 2, 2.4, h), 1, 1)

    # --- Clawd: quieto; se mueve solo cuando pasa algo (empezás, terminás, le hablás)
    def animar(self, accion):
        """Dispara una animación (festejo al terminar, salto al empezar, etc.)."""
        self.accion, self.accion_t0 = accion, time.time()
        if hasattr(self, "reloj"):
            self.reloj.start(0)

    def pose_clawd(self, fase, ahora, escucha):
        import random
        pose, extras = {}, set()
        k = self.UW / 3.6
        if ahora >= self.prox_parpadeo:  # parpadea cada tanto
            if ahora - self.prox_parpadeo < 0.13:
                pose["ojos"] = "cerrados"
            else:
                self.prox_parpadeo = ahora + random.uniform(3.5, 7)
        if escucha in ("abriendo", "grabando"):
            extras.add("ondas")
            pose["mirar"] = 0
            return pose, extras
        if escucha == "procesando":
            extras.add("puntos")
            pose["mirar"] = 1 if int(fase * 1.5) % 2 else -1
            return pose, extras
        if self.accion:
            t = (ahora - self.accion_t0) / self.DUR[self.accion]
            if t >= 1:
                self.accion = None
            elif self.accion == "salto":
                pose.update(dy=-14 * k * math.sin(math.pi * t),
                            brazo_izq="arriba" if 0.3 < t < 0.7 else "abajo",
                            brazo_der="arriba" if 0.3 < t < 0.7 else "abajo",
                            piernas="recogidas" if 0.1 < t < 0.9 else "quietas")
            elif self.accion == "festejo":
                tt = (t * 2) % 1
                pose.update(dy=-16 * k * math.sin(math.pi * tt), brazo_izq="arriba", brazo_der="arriba",
                            piernas="recogidas" if 0.1 < tt < 0.9 else "quietas", ojos="cerrados")
                extras.add("chispas")
            elif self.accion == "saludo":
                pose["brazo_der"] = "arriba" if int(t * 7) % 2 == 0 else "abajo"
            elif self.accion == "mirar":
                pose["mirar"] = -1 if t < 0.45 else (1 if t < 0.9 else 0)
            elif self.accion == "baile":
                pose.update(dx=3 * k * math.sin(t * math.pi * 4), piernas="A" if int(t * 8) % 2 else "B",
                            brazo_izq="arriba" if int(t * 4) % 2 else "abajo",
                            brazo_der="abajo" if int(t * 4) % 2 else "arriba")
        return pose, extras

    def pintar_extras(self, p, cx, cy, extras, fase, uw):
        k = uw / 3.6
        if "ondas" in extras:  # te escucha
            nv = self.ctrl.nivel_voz
            for lado in (-1, 1):
                for i in range(3):
                    a = int(220 * max(0.15, nv) * (1 - i * 0.28))
                    p.setPen(QPen(QColor(255, 120, 100, a), 2, Qt.SolidLine, Qt.RoundCap))
                    rr = (9 + i * 5) * k
                    x = cx + lado * (9.5 * uw + 1)
                    rect = QRectF(x - rr, cy - rr, 2 * rr, 2 * rr)
                    p.drawArc(rect, (-40 if lado > 0 else 140) * 16, 80 * 16)
        if "puntos" in extras:  # pensando
            for i in range(3):
                on = int(fase * 3) % 3 == i
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 240 if on else 90))
                p.drawEllipse(QPointF(cx - 7 + i * 7, cy - 22 * k - 4), 2.2, 2.2)
        if "chispas" in extras:  # festejo
            p.setPen(QPen(QColor(255, 214, 102), 1.6, Qt.SolidLine, Qt.RoundCap))
            for i in range(6):
                ang = fase * 3 + i * math.pi / 3
                d = (27 + 3 * math.sin(fase * 9 + i)) * k + 4
                x, y = cx + d * math.cos(ang), cy - 4 + d * 0.8 * math.sin(ang)
                p.drawLine(QPointF(x - 2.5, y), QPointF(x + 2.5, y))
                p.drawLine(QPointF(x, y - 2.5), QPointF(x, y + 2.5))

    def color_bicho(self):
        """Color del detector de enfoque, suavizado para que cambie de a poco (None = sin datos)."""
        e = getattr(self.ctrl, "enfoque_estado", None)
        if not e or e["finde"]:
            return None
        if e["inactivo"]:
            return QColor(TXT3)  # ausente: se apaga
        if e["base"] == "midiendo" or not e["listo"]:
            return None  # semana de medición: color neutro, sin juzgar
        if self._nivel_vis is None:
            self._nivel_vis = e["nivel"]
        paso = 0.03 if self.animando() else 0.5  # a 1 cuadro por segundo, salta más de golpe
        self._nivel_vis += (e["nivel"] - self._nivel_vis) * paso
        return color_enfoque(self._nivel_vis)

    def pintar_corazon(self, p, cx, cy, fase, ahora):
        n = len(self.ctrl.dia.activas())
        enf = self.color_bicho()  # el color de Clawd = tu enfoque (una sola cosa)
        escucha = getattr(self.ctrl, "escucha", "")
        pers = personaje(self.ctrl.cfg)
        c = QPointF(cx, cy)
        p.setPen(Qt.NoPen)
        if pers in ("lati", "claude"):  # personaje pixelado, sin círculo
            dibujo, color_base = (dibujar_clawd, CLAWD) if pers == "claude" else (dibujar_lati, LATI)
            # disco invisible (alfa 1): no se ve, pero hace que el click no "atraviese"
            # los huecos entre pixeles (en ventanas transparentes, alfa 0 = click-through)
            p.setBrush(QColor(0, 0, 0, 1))
            p.drawEllipse(c, self.HR, self.HR)
            pose, extras = self.pose_clawd(fase, ahora, escucha)
            uw = self.UW * (1.06 if self.hover == "corazon" else 1.0)
            y = cy + 2
            if RETRO:  # sprite: sombra dura de un pixel y bordes nítidos
                p.setRenderHint(QPainter.Antialiasing, False)
                sp = dict(pose, dx=pose.get("dx", 0) + uw * 0.8, dy=pose.get("dy", 0) + uw * 0.8)
                dibujo(p, cx, y, uw, sp, QColor(0, 0, 0, 110))
            dibujo(p, cx, y, uw, pose, enf or QColor(color_base))
            p.setRenderHint(QPainter.Antialiasing)
            ee = getattr(self.ctrl, "enfoque_estado", None)
            if ee and ee.get("pasivo"):  # en reunión o mirando: auriculares
                y0 = y - 5 * uw
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(TXT2), max(1.6, uw * 0.66), Qt.SolidLine, Qt.RoundCap))
                p.drawArc(QRectF(cx - 7 * uw, y0 - 3.2 * uw, 14 * uw, 9 * uw), 0, 180 * 16)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(TXT2))
                p.drawRoundedRect(QRectF(cx - 7.9 * uw, y0 + 0.4 * uw, 1.8 * uw, 3.2 * uw), 2, 2)
                p.drawRoundedRect(QRectF(cx + 6.1 * uw, y0 + 0.4 * uw, 1.8 * uw, 3.2 * uw), 2, 2)
            self.pintar_extras(p, cx, y, extras, fase, uw)
            return
        # corazón (opcional): late según cuántas cosas tenés en curso
        col = enf or QColor(color_carga(n))
        bpm = {0: 0, 1: 60, 2: 84}.get(n, 112)
        if bpm:
            k = (fase * bpm / 60) % 1
            pulso = math.exp(-((k - 0.06) / 0.05) ** 2) + 0.55 * math.exp(-((k - 0.27) / 0.05) ** 2)
            esc = 1 + 0.07 * pulso
        else:
            pulso, esc = 0, 1
        if self.hover == "corazon":
            esc *= 1.04
        r = self.HR * 0.82 * esc
        g = QRadialGradient(c, r * 1.5)
        g.setColorAt(0.55, QColor(col.red(), col.green(), col.blue(), int(70 + 90 * pulso)))
        g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setBrush(g)
        p.drawEllipse(c, r * 1.5, r * 1.5)
        cuerpo = QRadialGradient(QPointF(cx - r * 0.3, cy - r * 0.35), r * 1.5)
        cuerpo.setColorAt(0.0, col.lighter(135))
        cuerpo.setColorAt(0.55, col)
        cuerpo.setColorAt(1.0, col.darker(150))
        p.setBrush(cuerpo)
        p.drawEllipse(c, r, r)
        if escucha in ("abriendo", "grabando"):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 92, 92, 220), 2.6))
            p.drawEllipse(c, r + 4 + 5 * self.ctrl.nivel_voz, r + 4 + 5 * self.ctrl.nivel_voz)
            self.ctrl.nivel_voz *= 0.9
        elif escucha == "procesando":
            rr = r + 5
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(AZUL), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(cx - rr, cy - rr, 2 * rr, 2 * rr), int(-fase * 400 * 16) % 5760, 110 * 16)
        f = QFont(FUENTE)
        f.setBold(True)
        f.setPixelSize(int(r * 0.9))
        p.setFont(f)
        p.setPen(QColor("#10131a") if n in (1, 2) else QColor("#ffffff"))
        p.drawText(QRectF(cx - r, cy - r, 2 * r, 2 * r), Qt.AlignCenter, str(n))

    # --- mouse
    def item_en(self, pos):
        for cx, cy, r, t in reversed(self.items):
            if (pos.x() - cx) ** 2 + (pos.y() - cy) ** 2 <= (r + 4) ** 2:
                return "corazon" if t is None else t
        return None

    def mousePressEvent(self, e):
        it = self.item_en(e.position())
        if e.button() == Qt.LeftButton:
            self.press = e.globalPosition().toPoint()
            self.press_win = self.pos()
            self.press_item = it
            self.arrastrando = False
        elif e.button() == Qt.RightButton:
            if it == "corazon":
                self.ctrl.menu_corazon(e.globalPosition().toPoint())
            elif it == "nuevo":
                self.ctrl.dialogo_nueva(False)
            elif it == "mas":
                self.ctrl.menu_ocultas(e.globalPosition().toPoint())
            elif it is not None:
                self.ctrl.menu_tarea(it, e.globalPosition().toPoint())

    def mouseMoveEvent(self, e):
        if self.press is not None and e.buttons() & Qt.LeftButton:
            delta = e.globalPosition().toPoint() - self.press
            if self.arrastrando or delta.manhattanLength() > 5:
                self.arrastrando = True
                self.ctrl.rotulos.pedir(por_mouse=False, ya=True)
                self.move(self.press_win + delta)
            return
        it = self.item_en(e.position())
        if it is not self.hover:
            self.hover = it
            self.setCursor(Qt.PointingHandCursor if it is not None else Qt.ArrowCursor)
            self.update()
            self.ctrl.rotulos.update()

    def enterEvent(self, _):
        if not hasattr(self, "_entrar"):
            self._entrar = QTimer(self)
            self._entrar.setSingleShot(True)
            self._entrar.timeout.connect(lambda: self.underMouse() and self.ctrl.rotulos.pedir(por_mouse=True))
        self._entrar.start(250)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or self.press is None:
            return
        if self.arrastrando:
            self.ctrl.cfg["x"] = self.x()
            self.ctrl.cfg["bottom"] = self.y() + self.height()
            guardar_cfg(self.ctrl.cfg)
            self.relayout()
        else:
            it = self.press_item
            if it == "corazon":
                self.ctrl.menu_corazon(QCursor.pos())
            elif it == "nuevo":
                self.ctrl.dialogo_nueva(False)
            elif it == "mas":
                self.ctrl.menu_ocultas(QCursor.pos())
            elif it is not None:
                y = next((cy for _, cy, _, t in self.items if t is it), self.height() / 2)
                self.ctrl.abrir_tarea(it, y)
        self.press = None
        self.arrastrando = False

    def leaveEvent(self, _):
        self.hover = None
        self.update()
        if hasattr(self, "_entrar"):
            self._entrar.stop()
        self.ctrl.rotulos.pedir(por_mouse=False)


def texto_estado(t, ahora=None):
    """Una línea en criollo: en qué está la tarea y cuánto le queda."""
    ahora = ahora or time.time()
    est = t["estimado"] * 60
    resta = est - transcurrido(t, ahora)
    hp = hora_plan(t) if t["estado"] == "plan" else None
    if t["estado"] == "activa":
        return tr("En curso · {resta}", resta=texto_resta(resta))
    if t["estado"] == "pausa":
        return tr("En pausa · {resta}", resta=texto_resta(resta))
    if t["estado"] == "hecha":
        return tr("Hecha")
    if hp:
        return tr("Planificada a las {hora} · {duracion}", hora=hp, duracion=fmt_dur(est))
    return tr("Para hacer · {duracion}", duracion=fmt_dur(est))


def texto_plano(html_txt):
    return re.sub(r"<[^>]+>", "", html_txt or "").replace("&nbsp;", " ").strip()


class Rotulos(QWidget):
    """Al pasar el mouse por la columna: el nombre de cada tarea al costado, con botones a mano.
    También muestra lo que pasa con la voz ("te escucho…") aunque no tengas el mouse encima."""
    ANCHO = 262

    def __init__(self, ctrl):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.ctrl = ctrl
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.zonas = []
        self.hover = None
        self.por_mouse = self.por_voz = self.encima = False
        self._chau = QTimer(self)
        self._chau.setSingleShot(True)
        self._chau.timeout.connect(self._ocultar)

    def pedir(self, por_mouse=None, por_voz=None, ya=False):
        if por_mouse is not None:
            self.por_mouse = por_mouse
        if por_voz is not None:
            self.por_voz = por_voz
        if self.por_mouse or self.por_voz:
            self._chau.stop()
            self.ubicar()
            if not self.isVisible():
                self.show()
            self.raise_()
            self.update()
        elif ya:
            self._chau.stop()
            self.hide()
        else:
            self._chau.start(350)  # tiempo para pasar el mouse de la columna a los rótulos

    def _ocultar(self):
        if not (self.por_mouse or self.por_voz or self.encima):
            self.hide()

    def ubicar(self):
        col = self.ctrl.columna
        geo = col.frameGeometry()
        x = geo.left() - self.ANCHO - 2 if col.a_la_derecha() else geo.right() + 3
        self.setGeometry(x, geo.top(), self.ANCHO, geo.height())

    def enterEvent(self, _):
        self.encima = True
        self._chau.stop()

    def leaveEvent(self, _):
        self.encima = False
        self.hover = None
        self.update()
        self.pedir()

    # --- pintura
    def _panel(self, p, r, borde=None):
        if RETRO:
            p.fillRect(r, QColor(BG))
            bisel(p, r)
            if borde:
                p.fillRect(QRectF(r.left() + 2, r.top() + 2, 3, r.height() - 4), QColor(borde))
        else:
            p.setPen(QPen(QColor(LINEA), 1))
            p.setBrush(QColor(BG))
            p.drawRoundedRect(r, 9, 9)
            if borde:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(borde))
                p.drawRoundedRect(QRectF(r.left() + 3, r.top() + 6, 3, r.height() - 12), 1.5, 1.5)

    def _boton(self, p, r, glifo, clave, color=None):
        on = self.hover == clave
        if RETRO:
            p.fillRect(r, QColor("#575a6c" if on else BOTON90))
            bisel(p, r)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LINEA if on else CARD2))
            p.drawRoundedRect(r, 7, 7)
        f = QFont(FUENTE)
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(color or TXT))
        p.drawText(r, Qt.AlignCenter, glifo)
        self.zonas.append((r, clave))

    def _texto(self, p, r, txt, px, color, negrita=False):
        f = QFont(FUENTE)
        f.setPixelSize(px)
        f.setBold(negrita)
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(r, Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(txt, Qt.ElideRight, int(r.width())))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.zonas = []
        col = self.ctrl.columna
        der = col.a_la_derecha()  # los botones van del lado de la columna
        ahora = time.time()
        paso = 2 * col.R + col.GAP
        alto = min(40.0, paso - 4.0)
        for cx, cy, r, obj in col.items:
            if obj is None:
                self._fila_clawd(p, cy, col)
            elif not self.por_mouse:
                continue
            elif obj == "nuevo":
                rr = QRectF(8, cy - 12, self.ANCHO - 12, 24)
                self._panel(p, rr)
                self._texto(p, rr.adjusted(10, 0, -8, 0), tr("+ Nueva tarea · tocá el círculo"), 12, TXT2)
                self.zonas.append((rr, ("nueva",)))
            elif obj == "mas":
                rr = QRectF(8, cy - 12, self.ANCHO - 12, 24)
                self._panel(p, rr)
                self._texto(p, rr.adjusted(10, 0, -8, 0), tr("+{cantidad} tareas más · tocá para verlas", cantidad=len(col.ocultas)),
                            12, TXT2)
                self.zonas.append((rr, ("mas",)))
            else:
                self._fila_tarea(p, obj, cy, alto, der, ahora, col.hover is obj)

    def _fila_tarea(self, p, t, cy, alto, der, ahora, resaltada):
        rr = QRectF(4, cy - alto / 2, self.ANCHO - 8, alto)
        self._panel(p, rr, t["color"])
        if resaltada and not RETRO:
            p.setPen(QPen(QColor(t["color"]), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rr, 9, 9)
        bw = 26
        if der:
            b2 = QRectF(rr.right() - 6 - bw, cy - 12, bw, 24)
            b1 = QRectF(b2.left() - 4 - bw, cy - 12, bw, 24)
            txt = QRectF(rr.left() + 12, rr.top(), b1.left() - rr.left() - 16, rr.height())
        else:
            b1 = QRectF(rr.left() + 10, cy - 12, bw, 24)
            b2 = QRectF(b1.right() + 4, cy - 12, bw, 24)
            txt = QRectF(b2.right() + 8, rr.top(), rr.right() - b2.right() - 14, rr.height())
        if t["estado"] == "activa":
            self._boton(p, b1, "❚❚", ("pausar", t["id"]), AMBAR)
        else:
            self._boton(p, b1, "▶", ("empezar", t["id"]), VERDE)
        self._boton(p, b2, "✓", ("terminar", t["id"]))
        if alto >= 34:
            self._texto(p, QRectF(txt.left(), txt.top() + 3, txt.width(), txt.height() / 2 - 2),
                        t["titulo"], 13, TXT, True)
            sub = texto_estado(t, ahora)
            pasada = t["estado"] in ("activa", "pausa") and transcurrido(t, ahora) > t["estimado"] * 60
            self._texto(p, QRectF(txt.left(), txt.center().y(), txt.width(), txt.height() / 2 - 3), sub,
                        11, ROJO if pasada else TXT2)
        else:
            self._texto(p, txt, f"{t['titulo']} · {texto_estado(t, ahora)}", 12, TXT)
        self.zonas.append((txt, ("abrir", t["id"])))

    def _fila_clawd(self, p, cy, col):
        c = self.ctrl
        esc = getattr(c, "escucha", "")
        tecla = c.atajos.texto("hablar") if getattr(c, "atajos", None) else ""
        if esc == "abriendo":
            l1, l2 = tr("Abriendo el micrófono…"), tr("Esperá el sonido y hablá")
        elif esc == "grabando":
            l1 = tr("Te escucho…")
            l2 = tr("Soltá {tecla} cuando termines", tecla=tecla) if tecla else tr("Callate un segundo para terminar")
        elif esc == "procesando":
            l1, l2 = tr("Pensando…"), tr("Ya casi")
        elif not self.por_mouse:
            return
        else:
            m = metricas(c.dia.tareas, time.time())
            hechas = sum(1 for t in c.dia.tareas if t["estado"] == "hecha")
            if not c.dia.tareas:
                l1 = tr("Sin tareas todavía")
            elif hechas == 1:
                l1 = tr("1 hecha · {duracion} en tareas", duracion=fmt_dur(m['union']))
            else:
                l1 = tr("{hechas} hechas · {duracion} en tareas", hechas=hechas, duracion=fmt_dur(m['union']))
            l2 = (tr("Mantené {tecla} y decí la tarea", tecla=tecla) if tecla else tr("Tocá {a_quien} para el menú", a_quien=nombre_personaje(self.ctrl.cfg, True)))
        alto = 46
        rr = QRectF(4, cy - alto / 2, self.ANCHO - 8, alto)
        self._panel(p, rr, ROJO if esc in ("abriendo", "grabando") else None)
        derecha = rr.right() - 8
        if self.por_mouse and not esc:
            b = QRectF(rr.right() - 30, cy - 11, 22, 22)
            self._boton(p, b, "?", ("ayuda",))
            derecha = b.left() - 6
            if not c.dia.visibles():  # nada en la columna: crear desde acá
                bn = QRectF(derecha - 22, cy - 11, 22, 22)
                self._boton(p, bn, "+", ("nueva",), VERDE)
                derecha = bn.left() - 6
        txt = QRectF(rr.left() + 12, rr.top(), derecha - rr.left() - 12, alto)
        self._texto(p, QRectF(txt.left(), txt.top() + 4, txt.width(), alto / 2 - 4), l1, 13, TXT, True)
        self._texto(p, QRectF(txt.left(), txt.top() + alto / 2, txt.width(), alto / 2 - 5), l2, 11, TXT2)

    # --- mouse
    def _zona(self, pos):
        for r, clave in reversed(self.zonas):
            if r.contains(pos):
                return clave
        return None

    def mouseMoveEvent(self, e):
        z = self._zona(e.position())
        if z != self.hover:
            self.hover = z
            self.setCursor(Qt.PointingHandCursor if z else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, e):
        z = self._zona(e.position())
        if not z or e.button() != Qt.LeftButton:
            return
        c = self.ctrl
        if z[0] == "ayuda":
            self.pedir(por_mouse=False, ya=True)
            c.mostrar_ayuda()
            return
        if z[0] == "nueva":
            self.pedir(por_mouse=False, ya=True)
            c.dialogo_nueva(False)
            return
        if z[0] == "mas":
            c.menu_ocultas(QCursor.pos())
            return
        t = next((x for x in c.dia.tareas if x["id"] == z[1]), None)
        if t is None:
            return
        if z[0] == "abrir":
            self.encima = self.por_mouse = False
            self.hide()
            c.abrir_tarea(t, c._y_de(t))
        elif z[0] == "empezar":
            c.empezar(t)
        elif z[0] == "pausar":
            c.pausar(t)
        elif z[0] == "terminar":
            c.terminar(t)
        self.update()


# ------------------------------------------------------------------ tarjetas flotantes
class Tarjeta(QWidget):
    SOMBRA = 14

    def __init__(self, popup=True, ancho=380):
        flags = Qt.FramelessWindowHint
        flags |= Qt.Popup if popup else (Qt.Tool | Qt.WindowStaysOnTopHint)
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedWidth(ancho + 2 * self.SOMBRA)
        self.acento = None
        self.cuerpo = QVBoxLayout(self)
        m = self.SOMBRA + 18
        self.cuerpo.setContentsMargins(m, m, m, m - 2)
        self.cuerpo.setSpacing(10)
        self._drag = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.SOMBRA
        r = QRectF(self.rect()).adjusted(s, s, -s, -s)
        if RETRO:
            p.setRenderHint(QPainter.Antialiasing, False)
            p.fillRect(r.translated(5, 5), QColor(0, 0, 0, 120))  # sombra dura, como antes
            p.fillRect(r, QColor(BG))
            bisel(p, r, grosor=2)
            ranuras(p, r.left() + 10, r.right() - 10, r.top() + 7,
                    QColor(self.acento) if self.acento else QColor(TERRA_CLARO))
            return
        for i in range(1, s + 1):  # sombra suave
            a = int(46 * (1 - i / s) ** 2)
            p.setPen(QPen(QColor(0, 0, 0, a), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-i, -i + 3, i, i + 3), 16 + i, 16 + i)
        camino = QPainterPath()
        camino.addRoundedRect(r, 16, 16)
        p.fillPath(camino, QColor(BG))
        if self.acento:
            p.save()
            p.setClipPath(camino)
            p.fillRect(QRectF(r.left(), r.top(), r.width(), 4), QColor(self.acento))
            p.restore()
        p.setPen(QPen(QColor(LINEA), 1))
        p.drawPath(camino)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)

    # ventanas no-popup se arrastran desde el fondo
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _):
        self._drag = None

    def ubicar_junto(self, columna, cy_local):
        self.adjustSize()
        geo = columna.frameGeometry()
        pantalla = (columna.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        w, h = self.width(), self.height()
        if geo.center().x() > pantalla.center().x():
            x = geo.left() - w + self.SOMBRA + 6
        else:
            x = geo.right() - self.SOMBRA - 6
        y = geo.top() + int(cy_local) - h // 2
        x = max(pantalla.left(), min(x, pantalla.right() - w))
        y = max(pantalla.top(), min(y, pantalla.bottom() - h))
        self.move(x, y)


def fila(*widgets, espacio=8):
    h = QHBoxLayout()
    h.setSpacing(espacio)
    h.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        if w == "stretch":
            h.addStretch(1)
        elif isinstance(w, int):
            h.addSpacing(w)
        else:
            h.addWidget(w)
    return h


def etiqueta(texto, nombre=None):
    l = QLabel(texto)
    if nombre:
        l.setObjectName(nombre)
    return l


def boton(texto, fn, nombre=None):
    b = QPushButton(texto)
    b.setCursor(Qt.PointingHandCursor)
    if nombre:
        b.setObjectName(nombre)
    b.clicked.connect(lambda checked=False: fn())
    return b


def con_tip(w, texto):
    w.setToolTip(texto)
    return w


def punto_color(color, d=12):
    l = QLabel()
    l.setFixedSize(d, d)
    l.setStyleSheet(f"background: {color}; border-radius: {d // 2}px;")
    return l


class BarraTiempo(QWidget):
    def __init__(self, color):
        super().__init__()
        self.color = color
        self.frac = 0.0
        self.setFixedHeight(8)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if RETRO:  # segmentos de LED en una ranura hundida
            p.fillRect(r, QColor(LCD))
            bisel(p, r, hundido=True)
            f = min(self.frac, 1.0)
            col = QColor(ROJO if self.frac > 1 else self.color)
            x, fin = r.left() + 2, r.left() + 2 + (r.width() - 4) * f
            while x + 4 <= fin:
                p.fillRect(QRectF(x, r.top() + 2, 4, r.height() - 4), col)
                x += 6
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LINEA))
        redondeado(p, r, 4, 4)
        f = min(self.frac, 1.0)
        if f > 0:
            p.setBrush(QColor(ROJO if self.frac > 1 else self.color))
            redondeado(p, QRectF(r.left(), r.top(), max(8.0, r.width() * f), r.height()), 4, 4)


class ElegirMinutos(QWidget):
    """Chips 15/30/45/60/90/120 + campo libre."""

    def __init__(self, valor=30):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.grupo = QButtonGroup(self)
        self.grupo.setExclusive(False)
        self.chips = {}
        for m in (15, 30, 45, 60, 90, 120):
            b = QPushButton(f"{m}'" if m < 60 else f"{m // 60}h" if m % 60 == 0 else "1h30")
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda checked=False, m=m: self.set(m))
            self.grupo.addButton(b)
            self.chips[m] = b
            h.addWidget(b)
        self.spin = QSpinBox()
        self.spin.setRange(5, 720)
        self.spin.setSingleStep(5)
        self.spin.setSuffix(" min")
        self.spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.spin.setFixedWidth(72)
        self.spin.valueChanged.connect(self._marcar)
        h.addWidget(self.spin)
        self.set(valor)

    def set(self, m):
        self.spin.setValue(int(m))
        self._marcar(int(m))

    def _marcar(self, m):
        for k, b in self.chips.items():
            b.setChecked(k == m)

    def valor(self):
        return self.spin.value()


class BotonMic(QWidget):
    """Micrófono redondo. Tocá para hablar; corta solo cuando te callás (o tocá de nuevo).
    Rojo y latiendo con tu voz mientras graba; un arco gira mientras pasa a texto."""

    def __init__(self, ctrl, al_texto, d=36, silencio=1.6, maximo=60, aviso=None, pista=None):
        super().__init__()
        self.ctrl, self.al_texto, self.d = ctrl, al_texto, d
        self.silencio, self.maximo, self.aviso, self.pista = silencio, maximo, aviso, pista
        self.setFixedSize(d + 14, d + 14)
        self.setCursor(Qt.PointingHandCursor)
        self.modo = "listo"
        self.nv = 0.0
        self.encima = False
        self.t0 = time.time()
        self.voz = ctrl.voz
        if self.voz is None:
            self.modo = "error"
            self.setToolTip(tr("La voz no está disponible: {motivo}", motivo=VOZ_ERROR or tr("sin módulo")))
        else:
            self.voz.abriendo.connect(self._abriendo)
            self.voz.grabando.connect(self._grabando)
            self.voz.procesando.connect(self._procesando)
            self.voz.nivel.connect(self._nivel)
            self.voz.texto.connect(self._texto)
            self.voz.fallo.connect(self._fallo)
            if self.voz.st == "error":
                self.modo = "error"
                self.setToolTip(tr("La voz no está disponible: {motivo}", motivo=self.voz.motivo))
            else:
                self.setToolTip(tr("Hablá: tocá y contame (corta solo cuando te callás)"))
        self._anim = QTimer(self)
        self._anim.timeout.connect(self.update)

    # --- control
    def grabar(self):
        if self.modo in ("listo",) and self.voz is not None:
            pista = self.pista() if self.pista else ""
            self.voz.empezar(self, silencio=self.silencio, maximo=self.maximo, pista=pista)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.modo == "grabando":
            self.voz.parar()
        elif self.modo == "listo":
            self.grabar()
        elif self.modo == "error":
            self._decir(self.toolTip(), True)

    def soltar(self):
        """Llamar al cerrar la ventana: corta si estaba grabando para este botón."""
        if self.voz is not None:
            if self.voz.ocupado() and self.voz._destino is self:
                self.voz.cancelar()
            for s, f in ((self.voz.abriendo, self._abriendo),
                         (self.voz.grabando, self._grabando), (self.voz.procesando, self._procesando),
                         (self.voz.nivel, self._nivel), (self.voz.texto, self._texto),
                         (self.voz.fallo, self._fallo)):
                try:
                    s.disconnect(f)
                except (RuntimeError, TypeError):
                    pass

    # --- señales de la voz
    def _set(self, modo):
        self.modo = modo
        if modo in ("grabando", "procesando"):
            self._anim.start(33)
        else:
            self._anim.stop()
        self.update()

    def _decir(self, txt, error=False):
        if self.aviso is None:
            return
        self.aviso.setText(txt)
        self.aviso.setStyleSheet(f"color: {'#ff8a8a' if error else TXT2};")
        self.aviso.setVisible(bool(txt))
        w = self.window()
        if w is not None:
            QTimer.singleShot(0, w.adjustSize)

    def _abriendo(self, destino):
        if destino is self:
            self._set("grabando")
            self._decir(tr("Un segundo… hablá después del bip"))

    def _grabando(self, destino, on):
        if destino is not self:
            return
        if on:
            self._set("grabando")
            self._decir(tr("Te escucho…  cuando termines, callate un segundo (o tocá de nuevo)"))
        elif self.modo == "grabando":
            self._set("listo")

    def _procesando(self, destino, on):
        if destino is not self:
            return
        if on:
            self._set("procesando")
            st = self.voz.st
            self._decir(tr("Preparando la voz: la primera vez tarda 1 o 2 minutos…") if st == "cargando"
                        else tr("Despertando la voz…") if st in ("dormida", "despertando")
                        else tr("Pasando a texto…"))
        else:
            self._set("listo")

    def _nivel(self, v):
        if self.modo == "grabando":
            self.nv = max(v, self.nv * 0.8)

    def _texto(self, destino, txt):
        if destino is self:
            self._decir("")
            self.al_texto(txt)

    def _fallo(self, destino, motivo):
        if destino is self:
            self._set("error" if self.voz.st == "error" else "listo")
            self._decir(motivo, True)

    # --- pintura
    def enterEvent(self, _):
        self.encima = True
        self.update()

    def leaveEvent(self, _):
        self.encima = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.d / 2
        fase = time.time() - self.t0
        if self.modo == "grabando":
            self.nv *= 0.92
            halo = r + 2 + 6 * self.nv + 1.5 * math.sin(fase * 5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 92, 92, 70))
            p.drawEllipse(c, halo, halo)
            p.setBrush(QColor(ROJO))
            p.drawEllipse(c, r, r)
            glifo = QColor("#ffffff")
        else:
            p.setPen(QPen(QColor(AZUL if self.encima and self.modo == "listo" else LINEA), 1.2))
            p.setBrush(QColor(LINEA if self.encima and self.modo == "listo" else CARD2))
            p.drawEllipse(c, r, r)
            glifo = QColor(TXT3 if self.modo == "error" else TXT if self.encima else TXT2)
        if self.modo == "procesando":
            p.setPen(QPen(QColor(AZUL), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            rr = r - 1.5
            p.drawArc(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr),
                      int(-fase * 360 * 16) % (360 * 16), 100 * 16)
        # el micrófono
        s = self.d / 36
        cx, cy = c.x(), c.y() - 1.5 * s
        p.setPen(Qt.NoPen)
        p.setBrush(glifo)
        p.drawRoundedRect(QRectF(cx - 3.6 * s, cy - 8 * s, 7.2 * s, 11.5 * s), 3.6 * s, 3.6 * s)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(glifo, 1.7 * s, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 6.4 * s, cy - 4.5 * s, 12.8 * s, 11 * s), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, cy + 6.5 * s), QPointF(cx, cy + 9.5 * s))
        p.drawLine(QPointF(cx - 3.5 * s, cy + 9.5 * s), QPointF(cx + 3.5 * s, cy + 9.5 * s))
        if self.modo == "error":
            p.setPen(QPen(QColor(TXT3), 1.8 * s, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(cx - 8 * s, cy - 8 * s), QPointF(cx + 8 * s, cy + 11 * s))


class TarjetaTarea(Tarjeta):
    def __init__(self, ctrl, t):
        super().__init__(popup=True, ancho=430)
        self.ctrl, self.t = ctrl, t
        self.acento = t["color"]

        self.titulo = QLineEdit(t["titulo"])
        self.titulo.setObjectName("titulo")
        self.titulo.setCursorPosition(0)  # títulos largos: que se vea el principio
        self.chip_estado = etiqueta("")
        self.cuerpo.addLayout(fila(punto_color(t["color"]), self.titulo, self.chip_estado,
                                   boton("×", self.close, "cerrar"), espacio=6))

        self.reloj = etiqueta("00:00", "reloj")
        self.de = etiqueta("", "sub")
        self.de.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.cuerpo.addLayout(fila(self.reloj, "stretch", self.de))
        self.barra = BarraTiempo(t["color"])
        self.cuerpo.addWidget(self.barra)
        self.cuerpo.addSpacing(4)

        self.cuerpo.addWidget(etiqueta(tr("DESCRIPCIÓN"), "mini"))
        self.desc = QTextEdit()
        self.desc.setPlainText(t.get("desc", ""))
        self.desc.setPlaceholderText(tr("Qué es, qué falta, links, notas…"))
        self.desc.setFixedHeight(78)
        self.cuerpo.addWidget(self.desc)

        self.lbl_prog = etiqueta("", "sub")
        self.cuerpo.addLayout(fila(etiqueta(tr("CÓMO VOY"), "mini"), "stretch", self.lbl_prog))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setValue(int(t.get("progreso", 0)))
        self.slider.setStyleSheet(
            f"QSlider::sub-page:horizontal {{ background: {t['color']}; border-radius: 3px; }}")
        self.slider.valueChanged.connect(self._prog)
        self.cuerpo.addWidget(self.slider)

        self.lbl_act_t = etiqueta(tr("EN QUÉ LA USASTE"), "mini")
        self.lbl_act_tot = etiqueta("", "sub")
        self.cuerpo.addLayout(fila(self.lbl_act_t, "stretch", self.lbl_act_tot))
        self.lista_act = ListaProgramas()
        self.cuerpo.addWidget(self.lista_act)
        self.lbl_act = texto_sub("", chico=True)
        self.cuerpo.addWidget(self.lbl_act)
        self._act_firma = None

        self.cuerpo.addWidget(etiqueta(tr("ESTIMADO"), "mini"))
        self.minutos = ElegirMinutos(t["estimado"])
        self.minutos.spin.valueChanged.connect(self._estimado)
        self.cuerpo.addWidget(self.minutos)

        self.hora = None
        if t["estado"] == "plan":
            self.hora = QLineEdit(hora_plan(t) or "")
            self.hora.setPlaceholderText("--:--")
            self.hora.setFixedWidth(70)
            self.hora.setAlignment(Qt.AlignCenter)
            self.hora.setValidator(QRegularExpressionValidator(
                QRegularExpression(r"^(([01]?\d|2[0-3]):[0-5]\d)?$")))
            self.hora.editingFinished.connect(self._hora)
            self.cuerpo.addLayout(fila(etiqueta(tr("PLANIFICADA PARA LAS"), "mini"), self.hora,
                                       "stretch"))

        self.cuerpo.addSpacing(6)
        self.btn_main = boton("", self._principal)
        self.btn_fin = boton(tr("✓  Terminar"), self._terminar)
        self.cuerpo.addLayout(fila(self.btn_main, self.btn_fin, "stretch",
                                   boton(tr("Borrar"), self._borrar, "texto")))

        self._refrescar()
        reloj = QTimer(self)
        reloj.timeout.connect(self._refrescar)
        reloj.start(1000)

    def _refrescar_actividad(self, sin_empezar):
        top, tot = actividad(self.t)
        firma = (tuple((p, int(s // 5)) for p, s in top), sin_empezar)
        if firma == self._act_firma:
            return
        self._act_firma = firma
        hay = ENF is not None and not sin_empezar
        for w in (self.lbl_act_t, self.lbl_act_tot, self.lista_act, self.lbl_act):
            w.setVisible(hay)
        if not hay:
            return
        if tot < 60:
            self.lista_act.poner([], 0)
            self.lbl_act_tot.setText("")
            self.lbl_act.setText(tr("Todavía no hay datos: lo voy anotando mientras la tarea corre y usás la compu."))
        else:
            filas = [(p, nombre_programa(p), s, COLOR_TRABAJO[ENF.tipo_de(p)], 0) for p, s in top]
            self.lista_act.poner(filas, tot)
            self.lbl_act_tot.setText(tr("{duracion} medidos", duracion=ENF.fmt_h(tot)))
            resto = len(self.t.get("apps") or {}) - len(top)
            cuenta = tr("Cuenta solo el tiempo en que usaste la compu con la tarea corriendo.")
            if resto == 1:
                cuenta = tr("+ 1 programa más. {aclaracion}", aclaracion=cuenta)
            elif resto > 1:
                cuenta = tr("+ {cantidad} programas más. {aclaracion}", cantidad=resto, aclaracion=cuenta)
            self.lbl_act.setText(cuenta)
        self.adjustSize()

    def _refrescar(self):
        t = self.t
        el = transcurrido(t, time.time())
        est = self.minutos.valor() * 60
        resta = est - el
        frac = el / est if est else 0
        sin_empezar = t["estado"] == "plan" and not t["segs"]
        self.reloj.setVisible(not sin_empezar)  # sin empezar, un reloj "30:00" no dice nada
        self.barra.setVisible(not sin_empezar)
        self.de.setAlignment((Qt.AlignLeft if sin_empezar else Qt.AlignRight) | Qt.AlignVCenter)
        if sin_empezar:
            hp = hora_plan(t)
            if hp:
                self.de.setText(tr("Todavía no la empezaste · estimaste {duracion} · a las {hora}",
                                   duracion=fmt_dur(est), hora=hp))
            else:
                self.de.setText(tr("Todavía no la empezaste · estimaste {duracion}", duracion=fmt_dur(est)))
        elif resta >= 0:
            self.reloj.setText(fmt_reloj(resta))
            self.reloj.setStyleSheet("")
            self.de.setText(tr("quedan · llevás {llevas}<br>de ~{estimado}", llevas=fmt_dur(el), estimado=fmt_dur(est)))
        else:
            self.reloj.setText("+" + fmt_reloj(-resta))
            self.reloj.setStyleSheet(f"color: {ROJO};")
            self.de.setText(tr("<span style='color:{color}'>te pasaste</span> · llevás {llevas}<br>de ~{estimado}",
                               color=ROJO, llevas=fmt_dur(el), estimado=fmt_dur(est)))
        self.barra.frac = 1.0001 if frac > 1 else max(0.0, 1 - frac)  # se vacía hasta 0
        self.barra.update()
        self._refrescar_actividad(sin_empezar)
        c = COLOR_ESTADO[t["estado"]]
        hp = hora_plan(t) if t["estado"] == "plan" else None
        self.chip_estado.setText(ESTADOS[t["estado"]] + (f" · {hp}" if hp else ""))
        self.chip_estado.setStyleSheet(
            f"color: {c}; border: 1px solid {c}; border-radius: {0 if RETRO else 10}px; padding: 2px 8px; font-size: 11px;")
        if t["estado"] == "activa":
            self.btn_main.setText(tr("❚❚  Pausar"))
            self.btn_main.setObjectName("pausa")
        else:
            self.btn_main.setText(tr("▶︎  Reanudar") if t["segs"] else tr("▶︎  Empezar"))
            self.btn_main.setObjectName("primario")
        self.btn_main.style().unpolish(self.btn_main)
        self.btn_main.style().polish(self.btn_main)
        self.lbl_prog.setText(f"{self.slider.value()}%")

    def _prog(self, v):
        self.t["progreso"] = v
        self.lbl_prog.setText(f"{v}%")

    def _estimado(self, v):
        self.t["estimado"] = v
        self._refrescar()

    def _hora(self):
        txt = self.hora.text().strip()
        if txt:
            self.t["hora"] = norm_hora(txt)
            self.t["dia_plan"] = self.ctrl.dia.fecha.isoformat()
        else:
            self.t.pop("hora", None)
            self.t.pop("dia_plan", None)
        self.ctrl.cambio()
        self._refrescar()

    def _commit(self):
        self.t["titulo"] = self.titulo.text().strip() or self.t["titulo"]
        self.t["desc"] = self.desc.toPlainText().strip()

    def _principal(self):
        self._commit()
        if self.t["estado"] == "activa":
            self.ctrl.pausar(self.t)
        else:
            self.ctrl.empezar(self.t)
        self._refrescar()

    def _terminar(self):
        self._commit()
        self.ctrl.terminar(self.t)
        self.close()

    def _borrar(self):
        self.ctrl.borrar(self.t)
        self.t = None
        self.close()

    def closeEvent(self, e):
        if self.t is not None:
            self._commit()
            self.ctrl.guardar()
        super().closeEvent(e)


class DialogoNueva(Tarjeta):
    def __init__(self, ctrl, planificar, con_voz=False):
        super().__init__(popup=False, ancho=430)
        self.ctrl, self.planificar = ctrl, planificar
        self.acento = AZUL if planificar else VERDE

        tit = tr("Cargar el plan a mano") if planificar else tr("Nueva tarea")
        self.cuerpo.addLayout(fila(etiqueta(tit, "h1"), "stretch", boton("×", self.close, "cerrar")))
        if planificar:
            s = etiqueta(tr("Cargá lo que pensás hacer hoy. Aparecen como puntos punteados: "
                            "tocá uno para empezarlo."), "sub")
            s.setWordWrap(True)
            self.cuerpo.addWidget(s)

        self.titulo = QLineEdit()
        self.titulo.setPlaceholderText(tr("¿Qué vas a hacer?  Escribilo o tocá el micrófono"))
        self.titulo.returnPressed.connect(self._principal)
        self.aviso = etiqueta("", "aviso")
        self.aviso.setWordWrap(True)
        self.aviso.hide()
        self.mic = BotonMic(ctrl, self._dictado, d=34, silencio=1.4, maximo=30, aviso=self.aviso)
        self.cuerpo.addLayout(fila(self.titulo, self.mic, espacio=4))
        self.cuerpo.addWidget(self.aviso)
        if con_voz:
            QTimer.singleShot(200, self.mic.grabar)
        self.desc = QTextEdit()
        self.desc.setPlaceholderText(tr("Detalle (opcional)"))
        self.desc.setFixedHeight(58)
        self.cuerpo.addWidget(self.desc)
        self.cuerpo.addWidget(etiqueta(tr("¿CUÁNTO ESTIMÁS?"), "mini"))
        self.minutos = ElegirMinutos(30)
        self.cuerpo.addWidget(self.minutos)

        self.lista = etiqueta("", "sub")
        self.lista.setWordWrap(True)
        self.lista.hide()
        self.cuerpo.addWidget(self.lista)
        self.agregadas = []

        self.cuerpo.addSpacing(6)
        if planificar:
            self.cuerpo.addLayout(fila(boton(tr("+  Agregar al plan"), self._principal, "primario"),
                                       "stretch", boton(tr("Listo"), self.close)))
        else:
            self.cuerpo.addLayout(fila(boton(tr("▶︎  Empezar ahora"), self._principal, "primario"),
                                       boton(tr("Planificar para después"), self._secundario), "stretch"))
        QTimer.singleShot(0, self.titulo.setFocus)

    def _leer(self):
        titulo = self.titulo.text().strip()
        if not titulo:
            self.titulo.setProperty("error", True)
            self.titulo.style().unpolish(self.titulo)
            self.titulo.style().polish(self.titulo)
            self.titulo.setFocus()
            return None
        return titulo, self.desc.toPlainText().strip(), self.minutos.valor()

    def _dictado(self, txt):
        titulo, minutos, _hora = VOZ.interpretar_tarea(txt)
        self.titulo.setText(titulo)
        self.titulo.setProperty("error", False)
        self.titulo.style().unpolish(self.titulo)
        self.titulo.style().polish(self.titulo)
        if minutos:
            self.minutos.set(minutos)
        self._decir_listo(titulo, minutos)
        self.activateWindow()
        self.titulo.setFocus()

    def _decir_listo(self, titulo, minutos):
        extra = f" · ~{fmt_dur(minutos * 60)}" if minutos else ""
        if self.planificar:
            self.aviso.setText(tr("Entendí: <b>{titulo}</b>{extra}.  Enter para agregarla, o corregí lo que "
                                  "haga falta.", titulo=titulo, extra=extra))
        else:
            self.aviso.setText(tr("Entendí: <b>{titulo}</b>{extra}.  Enter para empezarla, o corregí lo que "
                                  "haga falta.", titulo=titulo, extra=extra))
        self.aviso.setStyleSheet(f"color: {TXT2};")
        self.aviso.show()
        QTimer.singleShot(0, self.adjustSize)

    def closeEvent(self, e):
        self.mic.soltar()
        super().closeEvent(e)

    def _principal(self):
        d = self._leer()
        if not d:
            return
        if self.planificar:
            self.ctrl.nueva(*d, empezar=False)
            self.agregadas.append(f"• {d[0]}  (~{fmt_dur(d[2] * 60)})")
            self.lista.setText(tr("Agregadas:") + "<br>" + "<br>".join(self.agregadas[-6:]))
            self.lista.show()
            self.aviso.hide()
            self.titulo.clear()
            self.titulo.setProperty("error", False)
            self.titulo.style().unpolish(self.titulo)
            self.titulo.style().polish(self.titulo)
            self.desc.clear()
            self.titulo.setFocus()
            self.adjustSize()
        else:
            self.ctrl.nueva(*d, empezar=True)
            self.close()

    def _secundario(self):
        d = self._leer()
        if d:
            self.ctrl.nueva(*d, empezar=False)
            self.close()


class FilaPlan(QWidget):
    """Una tarea de la propuesta: hora · título · minutos · quitar."""

    def __init__(self, ventana, t):
        super().__init__()
        self.ventana = ventana
        self.id, self.desc = t.get("id", ""), t.get("desc", "")
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.hora = QTimeEdit()
        self.hora.setDisplayFormat("HH:mm")
        self.hora.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.hora.setAlignment(Qt.AlignCenter)
        self.hora.setFixedWidth(66)
        q = QTime.fromString(t.get("inicio") or "", "HH:mm")
        self.hora.setTime(q if q.isValid() else QTime.currentTime())
        self.titulo = QLineEdit(t.get("titulo", ""))
        self.titulo.setPlaceholderText(tr("Tarea"))
        if self.desc:
            self.titulo.setToolTip(self.desc)
        self.min = QSpinBox()
        self.min.setRange(5, 720)
        self.min.setSingleStep(5)
        self.min.setSuffix(" min")
        self.min.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.min.setAlignment(Qt.AlignCenter)
        self.min.setFixedWidth(74)
        self.min.setValue(int(t.get("minutos", 30)))
        h.addWidget(self.hora)
        h.addWidget(self.titulo, 1)
        h.addWidget(self.min)
        h.addWidget(boton("×", lambda: ventana.quitar(self), "cerrar"))
        for s in (self.hora.timeChanged, self.min.valueChanged, self.titulo.textChanged):
            s.connect(lambda *_: ventana.recalcular())

    def datos(self):
        return {"id": self.id, "titulo": self.titulo.text().strip(), "desc": self.desc,
                "inicio": self.hora.time().toString("HH:mm"), "minutos": self.min.value()}

    def marcar(self, error):
        if self.hora.property("error") != error:
            self.hora.setProperty("error", error)
            self.hora.style().unpolish(self.hora)
            self.hora.style().polish(self.hora)


class VentanaPlan(Tarjeta):
    """Planificar hablando: contás el día → Claude propone horarios y tiempos → corregís → OK."""

    def __init__(self, ctrl):
        super().__init__(popup=False, ancho=520)
        self.ctrl = ctrl
        self.acento = AZUL
        self.filas = []
        self.dia_plan = "hoy"
        self.t_pedido = 0.0
        self.cuerpo.addLayout(fila(etiqueta(tr("Planificar el día"), "h1"), "stretch",
                                   boton("×", self.close, "cerrar")))

        # 1) contar el día
        self.caja_in = QWidget()
        v = QVBoxLayout(self.caja_in)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        s = etiqueta(tr("Contame qué querés hacer, como te salga: horarios, cuánto le querés dedicar a "
                        "cada cosa, en qué orden. Yo te propongo el plan y después lo corregís."), "sub")
        s.setWordWrap(True)
        v.addWidget(s)
        self.aviso = etiqueta("", "aviso")
        self.aviso.setWordWrap(True)
        self.aviso.hide()
        self.mic = BotonMic(ctrl, self._dictado, d=46, silencio=2.6, maximo=120, aviso=self.aviso,
                            pista=self._pista)
        self.texto = QTextEdit()
        self.texto.setPlaceholderText(tr("Ej: \"a las 9:30 la daily, después el informe trimestral como hora y "
                                         "media, a la tarde mails y la propuesta del cliente, quiero "
                                         "terminar a las 18\""))
        self.texto.setFixedHeight(86)
        v.addLayout(fila(self.mic, self.texto, espacio=10))
        v.addWidget(self.aviso)
        self.btn_armar = boton(tr("✦  Armar plan"), self._armar, "primario")
        v.addLayout(fila(self.btn_armar, "stretch", boton(tr("Cargar a mano"), self._a_mano, "texto2")))
        self.cuerpo.addWidget(self.caja_in)

        # 2) esperando a Claude
        self.lbl_pensando = etiqueta("", "aviso")
        self.btn_cancelar = boton(tr("Cancelar"), self._cancelar, "texto2")
        self.caja_pens = QWidget()
        hp = QHBoxLayout(self.caja_pens)
        hp.setContentsMargins(0, 0, 0, 0)
        hp.addWidget(self.lbl_pensando, 1)
        hp.addWidget(self.btn_cancelar)
        self.cuerpo.addWidget(self.caja_pens)

        # 3) la propuesta, editable
        self.caja_prop = QWidget()
        v = QVBoxLayout(self.caja_prop)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.lbl_total = etiqueta("", "sub")
        v.addLayout(fila(etiqueta(tr("TU PLAN"), "mini"), "stretch", self.lbl_total))
        self.nota = etiqueta("", "nota")
        self.nota.setWordWrap(True)
        v.addWidget(self.nota)
        self.lista = QVBoxLayout()
        self.lista.setSpacing(6)
        v.addLayout(self.lista)
        v.addLayout(fila(boton(tr("+  Agregar tarea"), lambda: self._agregar({}), "texto2"), "stretch"))
        self.corr = QLineEdit()
        self.corr.setPlaceholderText(tr("¿Algo para cambiar? Decilo o escribilo…"))
        self.corr.returnPressed.connect(self._corregir)
        self.aviso2 = etiqueta("", "aviso")
        self.aviso2.setWordWrap(True)
        self.aviso2.hide()
        self.mic2 = BotonMic(ctrl, self._dictado_corr, d=34, silencio=1.8, maximo=40,
                             aviso=self.aviso2, pista=self._pista)
        v.addLayout(fila(self.corr, self.mic2, boton(tr("Corregir"), self._corregir), espacio=6))
        v.addWidget(self.aviso2)
        v.addSpacing(4)
        v.addLayout(fila(boton(tr("✓  Confirmar plan"), self._confirmar, "primario"),
                         boton(tr("Empezar de nuevo"), self._reiniciar, "texto2"), "stretch"))
        self.cuerpo.addWidget(self.caja_prop)

        self._tic = QTimer(self)
        self._tic.timeout.connect(self._pensando_tic)
        if ctrl.planificador is not None:
            ctrl.planificador.listo.connect(self._respuesta)
        self._modo("entrada")

    # --- estados
    def _modo(self, modo, corrigiendo=False):
        self.modo = modo
        self.caja_in.setVisible(modo == "entrada" or (modo == "pensando" and not corrigiendo))
        self.caja_in.setEnabled(modo == "entrada")
        self.caja_pens.setVisible(modo == "pensando")
        self.caja_prop.setVisible(modo == "propuesta" or (modo == "pensando" and corrigiendo))
        self.caja_prop.setEnabled(modo == "propuesta")
        if modo == "pensando":
            self.t_pedido = time.time()
            self._pensando_tic()
            self._tic.start(250)
        else:
            self._tic.stop()
        QTimer.singleShot(0, self.adjustSize)

    def _pensando_tic(self):
        seg = int(time.time() - self.t_pedido)
        puntos = "." * (1 + int(time.time() * 2) % 3)
        quien = self.ctrl.planificador.nombre() if self.ctrl.planificador is not None else "Claude"
        self.lbl_pensando.setText(tr("Armando tu plan con {quien}{puntos}   {segundos} s", quien=quien, puntos=puntos,
                                     segundos=seg))

    def _pista(self):  # palabras que Whisper debería reconocer mejor
        return " ".join(t["titulo"] for t in self.ctrl.dia.tareas[-12:])

    # --- acciones
    def _dictado(self, txt):
        previo = self.texto.toPlainText().strip()
        self.texto.setPlainText((previo + " " + txt).strip() if previo else txt)
        self._armar()

    def _dictado_corr(self, txt):
        self.corr.setText(txt)
        self._corregir()

    def _pendientes(self):
        return [{"id": t["id"], "titulo": t["titulo"], "estimado": t["estimado"]}
                for t in self.ctrl.dia.tareas if t["estado"] in ("plan", "pausa")]

    def _armar(self):
        txt = self.texto.toPlainText().strip()
        if not txt:
            self.aviso.setText(tr("Contame algo primero: tocá el micrófono o escribilo."))
            self.aviso.show()
            return
        if self.ctrl.planificador is None:
            self._respuesta(dict(VOZ.plan_local(txt), origen="local", error=tr("la voz no cargó"))
                            if VOZ else {"tareas": []})
            return
        self._modo("pensando")
        self.ctrl.planificador.pedir(txt, self._pendientes())

    def _corregir(self):
        txt = self.corr.text().strip()
        if not txt or self.ctrl.planificador is None:
            return
        actual = {"dia": self.dia_plan, "tareas": [f.datos() for f in self.filas]}
        self._modo("pensando", corrigiendo=True)
        self.ctrl.planificador.pedir(txt, self._pendientes(), plan_actual=actual)

    def _cancelar(self):
        if self.ctrl.planificador is not None:
            self.ctrl.planificador.cancelar()
        self._modo("propuesta" if self.filas else "entrada")

    def _respuesta(self, res):
        if self.modo != "pensando":
            return
        corrigiendo = self.caja_prop.isVisible()
        if not res.get("tareas"):
            if corrigiendo:
                self._modo("propuesta")
                self.nota.setText(tr("No pude aplicar ese cambio, probá decirlo de otra forma."))
                return
            self._modo("entrada")
            self.aviso.setText(tr("No encontré tareas en lo que me contaste. Probá de nuevo."))
            self.aviso.setStyleSheet("color: #ff8a8a;")
            self.aviso.show()
            return
        for f in self.filas:
            f.setParent(None)
            f.deleteLater()
        self.filas = []
        self.dia_plan = res.get("dia", "hoy")
        for t in sorted(res["tareas"], key=lambda t: t.get("inicio") or "99:99"):
            self._agregar(t, recalcular=False)
        if res.get("origen") == "local":
            quien = res.get("proveedor") or tr("la IA")
            if corrigiendo:
                nota = tr("No pude hablar con {quien} ({error}), el cambio no se aplicó. Corregilo a mano.",
                          quien=quien, error=res.get('error', ''))
            else:
                nota = tr("No pude hablar con {quien} ({error}). Te armé una versión simple: revisala.",
                          quien=quien, error=res.get('error', ''))
        else:
            nota = res.get("nota", "")
        self.nota.setText(nota)
        self.nota.setVisible(bool(nota))
        self.corr.clear()
        self.aviso2.hide()
        self._modo("propuesta")
        self.recalcular()

    def _agregar(self, t, recalcular=True):
        if not t:
            ultimo = max((f.hora.time().addSecs(f.min.value() * 60) for f in self.filas),
                         default=QTime.currentTime())
            t = {"inicio": ultimo.toString("HH:mm"), "minutos": 30, "titulo": ""}
        f = FilaPlan(self, t)
        self.filas.append(f)
        self.lista.addWidget(f)
        if recalcular:
            self.recalcular()
            f.titulo.setFocus()
        QTimer.singleShot(0, self.adjustSize)

    def quitar(self, f):
        self.filas.remove(f)
        f.setParent(None)
        f.deleteLater()
        self.recalcular()
        QTimer.singleShot(0, self.adjustSize)

    def recalcular(self):
        orden = sorted(self.filas, key=lambda f: f.hora.time().msecsSinceStartOfDay())
        fin_prev = None
        for f in orden:
            ini = f.hora.time().msecsSinceStartOfDay()
            f.marcar(fin_prev is not None and ini < fin_prev)
            fin_prev = max(fin_prev or 0, ini + f.min.value() * 60_000)
        if not orden:
            self.lbl_total.setText("")
            return
        total = sum(f.min.value() for f in self.filas)
        desde = orden[0].hora.time().toString("HH:mm")
        hasta = QTime(0, 0).addMSecs(min(fin_prev, 86_399_000)).toString("HH:mm")
        choca = any(f.hora.property("error") for f in self.filas)
        resumen = tr("{cantidad} tareas · {duracion} · {desde}–{hasta}", cantidad=len(self.filas),
                     duracion=fmt_dur(total * 60), desde=desde, hasta=hasta)
        if self.dia_plan == "manana":
            resumen = tr("mañana · {resumen}", resumen=resumen)
        self.lbl_total.setText(resumen +
                               (tr("  <span style='color:#ff8a8a'>· hay horarios que se pisan</span>")
                                if choca else ""))

    def _confirmar(self):
        dia = self.ctrl.dia
        fecha = dia.fecha + timedelta(days=1) if self.dia_plan == "manana" else dia.fecha
        por_id = {t["id"]: t for t in dia.tareas}
        datos = sorted((f.datos() for f in self.filas if f.titulo.text().strip()),
                       key=lambda d: d["inicio"])
        for d in datos:
            t = por_id.get(d["id"]) if d["id"] else None
            if t is not None and t["estado"] != "hecha":  # ya existía: le pongo hora y tiempo
                t["titulo"], t["estimado"] = d["titulo"], d["minutos"]
                t["hora"], t["dia_plan"] = d["inicio"], fecha.isoformat()
                if d["desc"] and not t.get("desc"):
                    t["desc"] = d["desc"]
            else:
                dia.nueva(d["titulo"], d["desc"], d["minutos"], False, hora=d["inicio"],
                          dia_plan=fecha.isoformat())
        self.ctrl.guardar()
        self.ctrl.cambio()
        self.close()

    def _reiniciar(self):
        for f in self.filas:
            f.setParent(None)
            f.deleteLater()
        self.filas = []
        self.texto.clear()
        self.aviso.hide()
        self._modo("entrada")

    def _a_mano(self):
        self.close()
        self.ctrl.dialogo_nueva(True)

    def closeEvent(self, e):
        self.mic.soltar()
        self.mic2.soltar()
        if self.ctrl.planificador is not None:
            if self.modo == "pensando":
                self.ctrl.planificador.cancelar()
            try:
                self.ctrl.planificador.listo.disconnect(self._respuesta)
            except (RuntimeError, TypeError):
                pass
        super().closeEvent(e)


class LineaDia(QWidget):
    """Línea de tiempo: un carril por tarea + franja de carga (cuántas a la vez)."""

    def __init__(self):
        super().__init__()
        self.tareas, self.tope = [], time.time()

    def set_datos(self, tareas, tope):
        self.tareas = [t for t in tareas if t["segs"]]
        self.tope = tope
        self.setFixedHeight(36 + 16 * max(1, len(self.tareas)) + 4)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        if not self.tareas:
            p.setPen(QColor(TXT3))
            p.drawText(self.rect(), Qt.AlignCenter, tr("Todavía no empezaste ninguna tarea"))
            return
        t_min = min(primer_inicio(t) for t in self.tareas)
        t_max = max(max((b if b is not None else self.tope) for _, b in t["segs"]) for t in self.tareas)
        h0 = datetime.fromtimestamp(t_min).replace(minute=0, second=0, microsecond=0)
        t_min = h0.timestamp()
        t_max = max(t_max, t_min + 3600)
        span = t_max - t_min

        def X(ts):
            return (ts - t_min) / span * (w - 4) + 2

        f = QFont(FUENTE)
        f.setPixelSize(10)
        p.setFont(f)
        hora = h0
        paso = 1 if span <= 6 * 3600 else 2
        while hora.timestamp() <= t_max:
            x = X(hora.timestamp())
            p.setPen(QPen(QColor(LINEA), 1))
            p.drawLine(QPointF(x, 16), QPointF(x, self.height()))
            p.setPen(QColor(TXT3))
            p.drawText(QRectF(x + 3, 0, 40, 14), Qt.AlignLeft | Qt.AlignVCenter, hora.strftime("%H:%M"))
            hora += timedelta(hours=paso)

        # franja de carga (fina, sobre una pista, separada de los carriles)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LINEA))
        redondeado(p, QRectF(2, 20, w - 4, 4), 2, 2)
        for a, b, n in metricas(self.tareas, self.tope)["tramos"]:
            p.setBrush(QColor(color_carga(n)))
            p.drawRect(QRectF(X(a), 20, max(1.0, X(b) - X(a)), 4))

        y = 36
        for t in self.tareas:
            col = QColor(t["color"])
            for a, b in t["segs"]:
                b = self.tope if b is None else min(b, self.tope)
                p.setBrush(col)
                redondeado(p, QRectF(X(a), y, max(3.0, X(b) - X(a)), 11), 4, 4)
            y += 16


class Resumen(Tarjeta):
    def __init__(self, ctrl):
        super().__init__(popup=False, ancho=600)
        self.ctrl = ctrl
        self.acento = AZUL
        self.fecha = date.today()

        self.lbl_fecha = etiqueta("", "sub")
        self.cuerpo.addLayout(fila(etiqueta(tr("Línea de tiempo"), "h1"), 10, self.lbl_fecha, "stretch",
                                   boton("‹", lambda: self.mover(-1), "nav"),
                                   boton("›", lambda: self.mover(1), "nav"),
                                   boton("×", self.close, "cerrar"), espacio=6))

        self.tiles = QHBoxLayout()
        self.tiles.setSpacing(8)
        self.kpis = {}
        for clave, nombre in (("union", tr("Tiempo en tareas")), ("paralelo", tr("Con 2 o más a la vez")),
                              ("max", tr("Máximo a la vez")), ("hechas", tr("Hechas"))):
            fr = QFrame()
            fr.setObjectName("tile")
            v = QVBoxLayout(fr)
            v.setContentsMargins(12, 10, 12, 10)
            v.setSpacing(0)
            val = etiqueta("—")
            val.setStyleSheet("font-size: 20px; font-weight: 600;")
            v.addWidget(val)
            v.addWidget(etiqueta(nombre, "sub"))
            self.kpis[clave] = val
            self.tiles.addWidget(fr)
        self.cuerpo.addLayout(self.tiles)

        self.cuerpo.addSpacing(4)
        self.cuerpo.addWidget(etiqueta(tr("LÍNEA DEL DÍA"), "mini"))
        self.linea = LineaDia()
        self.cuerpo.addWidget(self.linea)
        leyenda = etiqueta(tr("Franja de arriba: <span style='color:{verde}'>■</span> 1 cosa  "
                              "<span style='color:{ambar}'>■</span> 2 a la vez  "
                              "<span style='color:{rojo}'>■</span> 3 o más", verde=VERDE, ambar=AMBAR,
                              rojo=ROJO), "sub")
        self.cuerpo.addWidget(leyenda)

        self.cuerpo.addSpacing(4)
        self.cuerpo.addWidget(etiqueta(tr("POR TAREA"), "mini"))
        self.tabla_w = QWidget()
        self.tabla = QGridLayout(self.tabla_w)
        self.tabla.setContentsMargins(0, 0, 0, 0)
        self.tabla.setHorizontalSpacing(14)
        self.tabla.setVerticalSpacing(7)
        self.cuerpo.addWidget(self.tabla_w)

        self.insight = etiqueta("", "sub")
        self.insight.setWordWrap(True)
        self.cuerpo.addWidget(self.insight)

        self.refrescar()
        t = QTimer(self)
        t.timeout.connect(lambda: self.fecha == date.today() and self.refrescar())
        t.start(5000)

    def mover(self, paso):
        fechas = sorted(set(Dia.fechas_guardadas()) | {date.today()})
        i = fechas.index(self.fecha) if self.fecha in fechas else len(fechas) - 1
        i = max(0, min(len(fechas) - 1, i + paso))
        self.fecha = fechas[i]
        self.refrescar()

    def refrescar(self):
        dia = self.ctrl.dia if self.fecha == date.today() else Dia(self.fecha, solo_lectura=True)
        tope = dia.tope()
        ts = dia.tareas
        m = metricas(ts, tope)
        hechas = [t for t in ts if t["estado"] == "hecha"]
        self.lbl_fecha.setText(tr("hoy, {fecha}", fecha=fecha_larga(self.fecha)) if self.fecha == date.today()
                               else fecha_larga(self.fecha))
        self.kpis["union"].setText(fmt_dur(m["union"]))
        pct = f"  <span style='font-size:12px;color:{TXT2}'>{int(m['paralelo'] / m['union'] * 100)}%</span>" \
            if m["union"] else ""
        self.kpis["paralelo"].setText(fmt_dur(m["paralelo"]) + pct)
        self.kpis["max"].setText(str(m["max"]))
        self.kpis["max"].setStyleSheet(f"font-size: 20px; font-weight: 600; color: {color_carga(m['max'])};"
                                       if m["max"] >= 2 else "font-size: 20px; font-weight: 600;")
        self.kpis["hechas"].setText(tr("{hechas} <span style='font-size:12px;color:{color}'>de {total}</span>",
                                        hechas=len(hechas), color=TXT2, total=len(ts)))
        self.linea.set_datos(ts, tope)

        while self.tabla.count():
            w = self.tabla.takeAt(0).widget()
            if w:
                w.deleteLater()
        for c, h in enumerate(("", tr("Tarea"), tr("Estimado"), tr("Real"), tr("Diferencia"), tr("Estado"),
                               tr("Más usado"))):
            self.tabla.addWidget(etiqueta(h.upper(), "mini"), 0, c)
        orden = sorted(ts, key=lambda t: (t["estado"] == "plan", primer_inicio(t)))
        for i, t in enumerate(orden, start=1):
            real = transcurrido(t, tope)
            est = t["estimado"] * 60
            self.tabla.addWidget(punto_color(t["color"], 10), i, 0)
            nom = etiqueta(t["titulo"])
            nom.setStyleSheet("font-size: 13px;")
            nom.setToolTip(t.get("desc") or t["titulo"])
            self.tabla.addWidget(nom, i, 1)
            self.tabla.addWidget(etiqueta(fmt_dur(est), "sub"), i, 2)
            self.tabla.addWidget(etiqueta(fmt_dur(real) if t["segs"] else "—"), i, 3)
            if t["segs"]:
                d = real - est
                col = (ROJO if d > est * 0.1 else VERDE if d < 0 else TXT2) if t["estado"] == "hecha" else TXT2
                signo = "+" if d >= 0 else "−"
                dif = etiqueta(f"{signo}{fmt_dur(abs(d))}")
                dif.setStyleSheet(f"color: {col}; font-size: 13px;")
            else:
                dif = etiqueta("—", "sub")
            self.tabla.addWidget(dif, i, 4)
            ce = COLOR_ESTADO[t["estado"]]
            est_l = etiqueta(ESTADOS[t["estado"]])
            est_l.setStyleSheet(f"color: {ce}; font-size: 12px;")
            self.tabla.addWidget(est_l, i, 5)
            top, tot = actividad(t, 1)
            if top and tot >= 60:
                mu = etiqueta(f"{nombre_programa(top[0][0])} {round(top[0][1] / tot * 100)}%", "sub")
                mu.setToolTip(tr("En qué la usaste: {programas}", programas=texto_actividad(t, 5)))
            else:
                mu = etiqueta("—", "sub")
            self.tabla.addWidget(mu, i, 6)
        self.tabla.setColumnStretch(1, 1)
        if not ts:
            self.tabla.addWidget(etiqueta(tr("No hay tareas este día."), "sub"), 1, 1, 1, 6)

        # conclusiones en una línea
        con_tiempo = [t for t in ts if t["segs"]]
        partes = []
        if con_tiempo:
            e_tot = sum(t["estimado"] * 60 for t in con_tiempo)
            r_tot = sum(transcurrido(t, tope) for t in con_tiempo)
            if e_tot:
                desvio = (r_tot - e_tot) / e_tot * 100
                partes.append(tr("En lo que trabajaste estimaste {estimado} y te llevó {real} ({desvio}%).",
                                 estimado=fmt_dur(e_tot), real=fmt_dur(r_tot),
                                 desvio=f"{'+' if desvio >= 0 else '−'}{abs(int(desvio))}"))
            if m["paralelo"] > 60:
                partes.append(tr("Estuviste {duracion} con 2 o más cosas abiertas a la vez.",
                                 duracion=fmt_dur(m['paralelo'])))
            top = max(con_tiempo, key=lambda t: transcurrido(t, tope))
            partes.append(tr("A lo que más tiempo le dedicaste: <b>{tarea}</b>.", tarea=top['titulo']))
        self.insight.setText(" ".join(partes))
        self.adjustSize()


# ------------------------------------------------------------------ control
# ------------------------------------------------------------------ sonidos
SONIDOS = R.SONIDOS
VERSION_SONIDOS = "2"


def crear_sonidos():
    """Genera los .wav una sola vez (tonos suaves sintetizados, sin archivos externos)."""
    marca = SONIDOS / f"v{VERSION_SONIDOS}.ok"
    if marca.exists():
        return
    import wave
    import numpy as np
    sr = 44100

    def nota(f, dur, decay=7.0, brillo=0.25, campana=False):
        t = np.arange(int(sr * dur)) / sr
        parc = [(1, 1.0), (2, brillo)] if not campana else [(1, 1.0), (2.76, 0.35), (5.4, 0.12)]
        y = sum(a * np.sin(2 * np.pi * f * k * t) for k, a in parc)
        return y * np.exp(-decay * t) * np.minimum(1, t / 0.006)

    def silencio(d):
        return np.zeros(int(sr * d))

    def mezclar(*partes):
        y = np.concatenate(partes)
        return y / (np.abs(y).max() + 1e-9) * 0.55

    sonidos = {
        "grabar": mezclar(nota(587, 0.06, 18), nota(880, 0.09, 16)),
        "fin": mezclar(nota(880, 0.09, 14), nota(587, 0.16, 11)),
        "listo": mezclar(nota(659, 0.07, 16), nota(784, 0.07, 16), nota(988, 0.4, 6)),
        "tiempo": mezclar(nota(880, 0.9, 3.5, campana=True), silencio(0.05),
                          nota(880, 1.2, 3, campana=True)),
        "toca": mezclar(nota(784, 0.8, 3.5, campana=True), nota(622, 1.3, 2.8, campana=True)),
        "error": mezclar(nota(247, 0.12, 12), nota(220, 0.22, 10)),
    }
    SONIDOS.mkdir(parents=True, exist_ok=True)
    for nombre, y in sonidos.items():
        with wave.open(str(SONIDOS / f"{nombre}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((y * 32767).astype(np.int16).tobytes())
    marca.write_text("ok")


def sonar(nombre):
    try:
        import winsound
        winsound.PlaySound(str(SONIDOS / f"{nombre}.wav"),
                           winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass


# ------------------------------------------------------------------ atajos de teclado globales
ATAJOS_DEF = {"hablar": "Ctrl+J", "dictar": "Ctrl+Alt+N", "planificar": "Ctrl+Alt+P"}
_MODS = {"ctrl": 0x2, "alt": 0x1, "shift": 0x4, "win": 0x8}


def parsear_atajo(txt):
    partes = [p.strip().lower() for p in txt.split("+") if p.strip()]
    mods, vk = 0, None
    for p in partes:
        if p in _MODS:
            mods |= _MODS[p]
        elif len(p) == 1 and p.isalnum():
            vk = ord(p.upper())
        elif p.startswith("f") and p[1:].isdigit():
            vk = 0x6F + int(p[1:])  # F1 = 0x70
        elif p in ("space", "espacio"):
            vk = 0x20
    return (mods, vk) if vk else None


class Atajos(QObject):
    """RegisterHotKey en un hilo propio: funcionan aunque Latido no tenga el foco.
    `disparo` al apretar; `soltado` al soltar la tecla (para mantener-y-hablar)."""
    disparo = Signal(str)
    soltado = Signal(str, float)  # (nombre, segundos que estuvo apretada)

    def __init__(self, atajos):
        super().__init__()
        self.nombres = list(atajos)
        self.textos = dict(atajos)
        self.ok, self.fallidos = set(), []
        self.vk = {}
        self._esperando = set()  # un solo "esperar a que la sueltes" por tecla
        listo = threading.Event()
        threading.Thread(target=self._bucle, args=(listo,), daemon=True).start()
        listo.wait(2)

    def _bucle(self, listo):
        import ctypes.wintypes as wt
        u = ctypes.windll.user32
        for i, nombre in enumerate(self.nombres, start=1):
            combo = parsear_atajo(self.textos[nombre])
            if combo and u.RegisterHotKey(None, i, combo[0] | 0x4000, combo[1]):  # NOREPEAT
                self.ok.add(nombre)
                self.vk[nombre] = combo[1]
            else:
                self.fallidos.append(nombre)
        listo.set()
        msg = wt.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312 and 1 <= msg.wParam <= len(self.nombres):  # WM_HOTKEY
                nombre = self.nombres[msg.wParam - 1]
                self.disparo.emit(nombre)
                if nombre not in self._esperando:
                    self._esperando.add(nombre)
                    threading.Thread(target=self._esperar_soltar, args=(nombre,), daemon=True).start()

    def _esperar_soltar(self, nombre):
        u = ctypes.windll.user32
        vk, t0 = self.vk[nombre], time.monotonic()
        try:
            while u.GetAsyncKeyState(vk) & 0x8000 and time.monotonic() - t0 < 120:
                time.sleep(0.025)
        finally:
            self._esperando.discard(nombre)
        self.soltado.emit(nombre, time.monotonic() - t0)

    def texto(self, nombre):
        t = self.textos[nombre] if nombre in self.ok else ""
        return elegir(t, t.replace("Espacio", "Space"))  # solo para mostrar: la config guarda el original


# ------------------------------------------------------------------ globito de aviso
def coma(x, d=1):
    return f"{x:.{d}f}".replace(".", elegir(",", "."))


class Medidor(QWidget):
    """Barra verde → ámbar → rojo con la marca de 'tu normal' y dónde estás ahora."""
    TOPE = 2.5  # el extremo derecho = 2,5 veces tu normal

    def __init__(self):
        super().__init__()
        self.setFixedHeight(46)
        self.ratio = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x0, x1, y, h = 8.0, self.width() - 8.0, 10.0, 10.0
        g = QLinearGradient(x0, 0, x1, 0)
        for i in range(11):
            g.setColorAt(i / 10, color_enfoque(ENF.nivel_de(self.TOPE * i / 10)))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        redondeado(p, QRectF(x0, y, x1 - x0, h), 5, 5)
        xn = x0 + (x1 - x0) / self.TOPE
        p.setPen(QPen(QColor(TXT), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(xn, y - 4), QPointF(xn, y + h + 4))
        f = QFont(FUENTE)
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(TXT2))
        p.drawText(QRectF(x0, y + h + 8, 90, 16), Qt.AlignLeft, tr("enfocado"))
        p.drawText(QRectF(xn - 70, y + h + 8, 140, 16), Qt.AlignCenter, tr("lo normal para vos"))
        p.drawText(QRectF(x1 - 90, y + h + 8, 90, 16), Qt.AlignRight, tr("muy disperso"))
        if self.ratio is not None:
            xr = x0 + (x1 - x0) * min(self.ratio, self.TOPE) / self.TOPE
            p.setPen(QPen(QColor(BG), 3))
            p.setBrush(QColor(TXT))
            p.drawEllipse(QPointF(xr, y + h / 2), 7, 7)


COLOR_TIPO = {"activo": AZUL, "reunion": "#2ec4b6", "mirando": "#a66bff", "sin_confirmar": TXT2}
NOMBRE_TIPO = {"activo": tr("activo"), "reunion": tr("reunión"), "mirando": tr("mirando"),
               "sin_confirmar": tr("sin confirmar")}
ESCALON_COLOR = {-1: LINEA, 0: VERDE, 1: AMBAR, 2: ROJO}


def chip(texto, al_tocar=None, marcado=False, ayuda=None):
    b = QPushButton(texto)
    b.setObjectName("chip")
    b.setCheckable(True)
    b.setChecked(marcado)
    b.setCursor(Qt.PointingHandCursor)
    if ayuda:
        b.setToolTip(ayuda)
    if al_tocar:
        b.clicked.connect(lambda on=False: al_tocar(on))
    return b


def texto_sub(texto, chico=False):
    l = etiqueta(texto, "sub")
    l.setWordWrap(True)
    if chico:
        l.setStyleSheet(f"color: {TXT3}; font-size: 11px;")
    return l


class BarraUso(QWidget):
    """Barra apilada: activo / reunión / mirando / sin confirmar (o los colores que le pases)."""

    def __init__(self, colores=None):
        super().__init__()
        self.setFixedHeight(14)
        self.partes = {}
        self.colores = colores or COLOR_TIPO

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        camino = QPainterPath()
        camino.addRoundedRect(r, 0 if RETRO else 7, 0 if RETRO else 7)
        p.fillPath(camino, QColor(LINEA))
        tot = sum(self.partes.values())
        if tot < 60:  # menos de un minuto: nada que mostrar todavía
            return
        p.setClipPath(camino)
        x = r.left()
        for k, color in self.colores.items():
            w = r.width() * self.partes.get(k, 0) / tot
            if w > 0:
                p.fillRect(QRectF(x, r.top(), w, r.height()), QColor(color))
                x += w


COLOR_TRABAJO = {"produccion": "#7c83ff", "comunicacion": "#e879f9", "reunion": "#2ec4b6",
                 "navegacion": "#5ad1ff", "otros": TXT3}  # sin verde/ámbar/rojo: esos son del enfoque


_ICONOS = {}


def icono_app(proc, color):
    """Logo del .exe (lo da Windows, local). Si no hay, un cuadrito con la inicial."""
    pm = _ICONOS.get(proc)
    if pm is not None:
        return pm
    ruta = ENF.RUTAS.get(ENF.base(proc)) if ENF is not None else None  # "Edge · Video" usa el logo de Edge
    if ruta and os.path.exists(ruta):
        try:
            from PySide6.QtCore import QFileInfo
            from PySide6.QtWidgets import QFileIconProvider
            pm = QFileIconProvider().icon(QFileInfo(ruta)).pixmap(64)
            if not pm.isNull():
                _ICONOS[proc] = pm
                return pm
        except Exception:
            pass
    pm = QPixmap(64, 64)  # sin ruta todavía: no se guarda, se reintenta la próxima
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    redondeado(p, QRectF(4, 4, 56, 56), 14)
    f = QFont(FUENTE)
    f.setPixelSize(34)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(BG))
    nombre = ENF.nombre_lindo(proc) if ENF is not None else (proc or "?")
    p.drawText(QRectF(0, 0, 64, 64), Qt.AlignCenter, nombre[:1].upper())
    p.end()
    return pm


class ListaProgramas(QWidget):
    """Una fila por programa: logo · nombre · % del día · tiempo, y una barra fina debajo
    (la parte en reunión, en su color)."""
    FILA = 38
    LOGO = 24

    def __init__(self):
        super().__init__()
        self.filas = []  # (proc, nombre, segundos, color, segundos en reunión)
        self.total = 0
        self.setFixedHeight(0)

    def poner(self, filas, total):
        self.total = total
        if filas != self.filas:
            alto_cambia = len(filas) != len(self.filas)
            self.filas = filas
            if alto_cambia:
                self.setFixedHeight(len(filas) * self.FILA)
            self.update()
            return alto_cambia
        return False

    def paintEvent(self, _):
        if not self.filas:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        f_nom = QFont(FUENTE)
        f_nom.setPixelSize(13)
        f_nom.setWeight(QFont.DemiBold)
        f_t = QFont(FUENTE)
        f_t.setPixelSize(13)
        f_pct = QFont(FUENTE)
        f_pct.setPixelSize(11)
        w = self.width()
        x_txt = self.LOGO + 12
        ancho_t, ancho_pct = 64, 40
        maximo = max(f[2] for f in self.filas) or 1
        for i, (proc, nombre, seg, color, reu) in enumerate(self.filas):
            y = i * self.FILA
            # logo
            pm = icono_app(proc, color)
            p.drawPixmap(QRectF(0, y + (self.FILA - self.LOGO) / 2, self.LOGO, self.LOGO),
                         pm, QRectF(pm.rect()))
            # nombre y tiempo
            fila_txt = QRectF(x_txt, y + 3, w - x_txt, 18)
            p.setFont(f_t)
            p.setPen(QColor(TXT))
            p.drawText(fila_txt, Qt.AlignVCenter | Qt.AlignRight, ENF.fmt_h(seg))
            p.setFont(f_pct)
            p.setPen(QColor(TXT3))
            pct = f"{seg / self.total:.0%}" if self.total else ""
            p.drawText(QRectF(w - ancho_t - ancho_pct, y + 3, ancho_pct, 18),
                       Qt.AlignVCenter | Qt.AlignRight, pct)
            p.setFont(f_nom)
            p.setPen(QColor(TXT))
            ancho_nom = w - x_txt - ancho_t - ancho_pct - 8
            p.drawText(QRectF(x_txt, y + 3, ancho_nom, 18), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(nombre, Qt.ElideRight, int(ancho_nom)))
            # barra fina debajo
            fondo = QRectF(x_txt, y + 25, w - x_txt, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LINEA))
            redondeado(p, fondo, 0 if RETRO else 2.5)
            lleno = QRectF(fondo.left(), fondo.top(), max(4.0, fondo.width() * seg / maximo), 5)
            p.setBrush(QColor(color))
            redondeado(p, lleno, 0 if RETRO else 2.5)
            if reu >= 30 and seg > 0:  # tramo en reunión, al final de la barra
                w_reu = lleno.width() * min(reu, seg) / seg
                p.save()
                camino = QPainterPath()
                if RETRO:
                    camino.addRect(lleno)
                else:
                    camino.addRoundedRect(lleno, 2.5, 2.5)
                p.setClipPath(camino)
                p.fillRect(QRectF(lleno.right() - w_reu, lleno.top(), w_reu, lleno.height()),
                           QColor(COLOR_TRABAJO["reunion"]))
                p.restore()


class MapaCalor(QWidget):
    """Lunes a viernes × 8 a 19 h, de verde (enfocado) a rojo (disperso)."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(5 * 23 + 18)
        self.filas = [[-1] * 12 for _ in range(5)]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(FUENTE)
        f.setPixelSize(11)
        p.setFont(f)
        x0 = 36
        w = (self.width() - x0) / 12
        p.setPen(QColor(TXT2))
        for j in range(12):
            p.drawText(QRectF(x0 + j * w, 0, w, 14), Qt.AlignCenter, str(8 + j))
        for i, fila in enumerate(self.filas):
            y = 18 + i * 23
            p.setPen(QColor(TXT2))
            p.drawText(QRectF(0, y, x0 - 4, 20), Qt.AlignVCenter | Qt.AlignLeft, ENF.DIAS_C[i])
            p.setPen(Qt.NoPen)
            for j, v in enumerate(fila):
                p.setBrush(QColor(ESCALON_COLOR[v]))
                redondeado(p, QRectF(x0 + j * w + 1.5, y, w - 3, 20), 3, 3)


class BarrasBloques(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(5 * 22)
        self.dias = []

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(FUENTE)
        f.setPixelSize(11)
        p.setFont(f)
        tope = max([d["bloques"] for d in self.dias] + [4])
        for i, d in enumerate(self.dias):
            y = i * 22
            p.setPen(QColor(TXT2))
            p.drawText(QRectF(0, y, 30, 16), Qt.AlignVCenter, ENF.DIAS_C[i])
            x0, ancho = 32, self.width() - 32 - 120
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LINEA))
            redondeado(p, QRectF(x0, y + 3, ancho, 10), 5, 5)
            if d["bloques"]:
                p.setBrush(QColor(AZUL))
                redondeado(p, QRectF(x0, y + 3, max(10, ancho * d["bloques"] / tope), 10), 5, 5)
            p.setPen(QColor(TXT2 if d["uso"] >= 3600 else TXT3))
            txt = tr("{bloques} · {duracion} de uso", bloques=d['bloques'], duracion=ENF.fmt_h(d['uso'])) \
                if d["uso"] else tr("sin uso")
            p.drawText(QRectF(x0 + ancho + 8, y, 112, 16), Qt.AlignVCenter, txt)


class PanelEnfoque(Tarjeta):
    """El panel de Latido: Hoy (tareas + enfoque) · Semana · Historial · Ajustes · Privacidad."""
    prueba_ia = Signal(bool, str)  # resultado de "Probar conexión" (llega desde otro hilo)
    PAGINAS = [("hoy", tr("◉  Hoy")), ("enfoque", tr("◎  Enfoque")), ("semana", tr("▥  Semana")),
               ("historial", tr("▤  Historial")), ("ajustes", tr("⚙  Ajustes")), ("privacidad", tr("◈  Privacidad"))]

    def __init__(self, ctrl, pagina="hoy"):
        super().__init__(popup=False, ancho=660)
        self.cuerpo.setSizeConstraint(QLayout.SetNoConstraint)  # el alto lo manejo yo (adjustSize)
        self.ctrl = ctrl
        self.enf = ctrl.enfoque
        self.acento = VERDE
        self.lunes = ENF.lunes_de(date.today())
        self.cuerpo.addLayout(fila(etiqueta("Latido", "h1"), "stretch",
                                   boton("×", self.close, "cerrar")))
        h = QHBoxLayout()
        h.setSpacing(18)
        nav = QVBoxLayout()
        nav.setSpacing(4)
        self.botones = {}
        for clave, nombre in self.PAGINAS:
            b = QPushButton(nombre)
            b.setObjectName("navlat")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda on=False, c=clave: self.ir(c))
            self.botones[clave] = b
            nav.addWidget(b)
        nav.addStretch(1)
        h.addLayout(nav)
        # páginas apiladas a mano (QStackedWidget no calcula bien el alto con textos que se parten)
        self.pila = QWidget()
        pl = QVBoxLayout(self.pila)
        pl.setContentsMargins(0, 0, 0, 0)
        self.paginas = {"hoy": self._pagina_hoy(), "enfoque": self.detalle, "semana": self._pagina_semana(),
                        "historial": self._pagina_historial(), "ajustes": self._pagina_ajustes(),
                        "privacidad": self._pagina_privacidad()}
        for w in self.paginas.values():
            pl.addWidget(w)
            w.hide()
        pl.addStretch(1)
        # con scroll: el panel nunca es más alto que la pantalla
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.scroll.setWidget(self.pila)
        self.actual = pagina
        h.addWidget(self.scroll, 1)
        self.cuerpo.addLayout(h)
        self.ir(pagina)
        t = QTimer(self)
        t.timeout.connect(self._tic)
        t.start(1000)

    def adjustSize(self):
        # el alto lo calculo yo: la página entera si entra; si no, hasta el 88% de la pantalla y scroll
        self.ensurePolished()  # sin el estilo aplicado, los textos miden menos de lo que van a medir
        g = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        vp = self.scroll.viewport().width()
        ancho = vp if self.isVisible() and vp > 100 else self.width() - 2 * (self.SOMBRA + 18) - 150
        pag = self.paginas[self.actual]
        lay = pag.layout()
        lay.invalidate()
        alto = lay.totalHeightForWidth(ancho) if lay.hasHeightForWidth() else pag.sizeHint().height()
        alto = max(alto, pag.minimumSizeHint().height())
        tope = int(g.height() * 0.88) - 120
        self.scroll.setFixedHeight(max(220, min(alto + 6, tope)))
        self.cuerpo.invalidate()
        h = max(self.sizeHint().height(), self.cuerpo.totalHeightForWidth(self.width()))
        self.setFixedHeight(h)
        if self.isVisible() and self.y() + h > g.bottom():  # que no quede cortado abajo
            self.move(self.x(), max(g.top(), g.bottom() - h))

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.adjustSize)

    def _ec(self):
        return self.ctrl.cfg["enfoque"]

    def ir(self, clave, lunes=None):
        if lunes is not None:
            self.lunes = lunes
        for c, b in self.botones.items():
            b.setChecked(c == clave)
        for c, w in self.paginas.items():
            w.setVisible(c == clave)
        self.actual = clave
        self._tic(forzar=True)
        self.adjustSize()

    def _tic(self, forzar=False):
        if self.actual in ("hoy", "enfoque"):
            self._refrescar_hoy()
        elif forzar and self.actual == "historial":
            self._refrescar_historial()
        elif forzar and self.actual == "semana":
            self._refrescar_semana()
        elif forzar and self.actual == "ajustes":
            self._refrescar_ajustes()

    # ------------------------------------------------------------ Hoy
    def _pagina_hoy(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        # 1) resumen en tres cuadros: lo que querés saber de un vistazo
        tiles = QHBoxLayout()
        tiles.setSpacing(8)
        self.res = {}
        for clave, nombre in (("hechas", tr("tareas hechas")), ("tareas", tr("en tareas")), ("ahora", tr("ahora"))):
            fr = QFrame()
            fr.setObjectName("tile")
            vv = QVBoxLayout(fr)
            vv.setContentsMargins(12, 9, 12, 9)
            vv.setSpacing(0)
            val = etiqueta("—")
            val.setStyleSheet("font-size: 19px; font-weight: 600;")
            sub = etiqueta(nombre, "sub")
            vv.addWidget(val)
            vv.addWidget(sub)
            self.res[clave] = (val, sub)
            tiles.addWidget(fr, 1)
        v.addLayout(tiles)
        v.addSpacing(8)
        # 2) tareas
        v.addLayout(fila(etiqueta(tr("TUS TAREAS DE HOY"), "mini"), "stretch",
                         boton(tr("+  Nueva"), lambda: self.ctrl.dialogo_nueva(False)),
                         boton(tr("Línea de tiempo"), self.ctrl.abrir_resumen), espacio=6))
        self.lista_w = QWidget()
        self.lista = QVBoxLayout(self.lista_w)
        self.lista.setContentsMargins(0, 0, 0, 0)
        self.lista.setSpacing(6)
        v.addWidget(self.lista_w)
        self._firma, self._filas = None, []
        v.addSpacing(10)
        # 3) en qué se fue el día: programas con su logo
        self.lbl_prog_t = etiqueta(tr("EN QUÉ SE FUE TU DÍA"), "mini")
        v.addWidget(self.lbl_prog_t)
        self.barra_trabajo = BarraUso(COLOR_TRABAJO)
        self.barra_trabajo.setFixedHeight(10)
        v.addWidget(self.barra_trabajo)
        self.lbl_trabajo = texto_sub("")
        self.lbl_trabajo.setWordWrap(True)
        v.addWidget(self.lbl_trabajo)
        v.addSpacing(2)
        self.lista_prog = ListaProgramas()
        v.addWidget(self.lista_prog)
        self.lbl_prog_otros = texto_sub("")
        v.addWidget(self.lbl_prog_otros)
        v.addWidget(texto_sub(tr("Solo cuenta el tiempo que lo usaste de verdad (teclado, mouse, o una reunión "
                                 "o video confirmados). Nunca miro qué hay adentro."), chico=True))
        v.addSpacing(6)
        # 4) el detalle del enfoque vive en su propia página ("Enfoque")
        self.detalle = QWidget()
        d = QVBoxLayout(self.detalle)
        d.setContentsMargins(0, 0, 0, 0)
        d.setSpacing(8)
        d.addWidget(etiqueta(tr("TU ENFOQUE AHORA"), "mini"))
        self.lbl_ahora = etiqueta("")
        self.lbl_detalle = texto_sub("")
        d.addWidget(self.lbl_ahora)
        d.addWidget(self.lbl_detalle)
        self.medidor = Medidor()
        d.addWidget(self.medidor)
        self.lbl_remoto = texto_sub(tr("Estás en un escritorio remoto o Citrix: lo veo como un solo "
                                       "programa y no puedo ver qué pasa adentro."))
        self.lbl_remoto.setStyleSheet(f"color: {AMBAR}; font-size: 12px;")
        d.addWidget(self.lbl_remoto)
        d.addWidget(etiqueta(tr("TU TIEMPO POR TIPO"), "mini"))
        self.barra_uso = BarraUso()
        d.addWidget(self.barra_uso)
        self.lbl_uso = texto_sub("")
        d.addWidget(self.lbl_uso)
        tiles2 = QHBoxLayout()
        tiles2.setSpacing(8)
        self.kpi = {}
        for clave, nombre in (("bloques", tr("bloques de foco")), ("en_foco", tr("en foco"))):
            fr = QFrame()
            fr.setObjectName("tile")
            vv = QVBoxLayout(fr)
            vv.setContentsMargins(12, 9, 12, 9)
            vv.setSpacing(0)
            val = etiqueta("—")
            val.setStyleSheet("font-size: 19px; font-weight: 600;")
            vv.addWidget(val)
            vv.addWidget(etiqueta(nombre, "sub"))
            self.kpi[clave] = val
            tiles2.addWidget(fr, 1)
        d.addLayout(tiles2)
        d.addWidget(texto_sub(tr("Bloque de foco = 20 minutos o más sin saltar de programa."), chico=True))
        self.lbl_base_t = etiqueta(tr("LÍNEA BASE"), "mini")
        d.addWidget(self.lbl_base_t)
        self.barra_base = BarraTiempo(CLAWD)
        d.addWidget(self.barra_base)
        self.lbl_base = texto_sub("")
        d.addWidget(self.lbl_base)
        self.btn_saltear = boton(tr("Usar un perfil y ver colores ya"), self._saltear)
        d.addLayout(fila(self.btn_saltear, "stretch"))
        d.addStretch(1)
        v.addStretch(1)
        return w

    def _refrescar_tareas(self):
        dia = self.ctrl.dia
        ts = dia.visibles() + [t for t in dia.tareas if t["estado"] == "hecha"]
        firma = tuple((t["id"], t["estado"], t["titulo"]) for t in ts)
        if firma != self._firma:  # cambió la lista: se rearma
            self._firma = firma
            while self.lista.count():
                it = self.lista.takeAt(0)
                if it.widget():
                    it.widget().deleteLater()
            self._filas = []
            if not ts:
                tecla = self.ctrl.atajos.texto("hablar") or tr("el atajo")
                self.lista.addWidget(texto_sub(tr("Sin tareas todavía. Mantené {tecla} y decí, por ejemplo: "
                                                  "“revisar mails 20 minutos”.", tecla=tecla)))
            for t in ts:
                fw = QWidget()
                h = QHBoxLayout(fw)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(10)
                h.addWidget(punto_color(t["color"], 10))
                col = QVBoxLayout()
                col.setSpacing(0)
                tit = etiqueta("")
                tit.setTextFormat(Qt.RichText)
                tit.linkActivated.connect(lambda _l, t=t: self.ctrl.abrir_tarea(t, self.ctrl._y_de(t)))
                sub = etiqueta("", "sub")
                col.addWidget(tit)
                col.addWidget(sub)
                h.addLayout(col, 1)
                if t["estado"] != "hecha":
                    act = t["estado"] == "activa"
                    b1 = boton("❚❚" if act else "▶", lambda t=t, a=act: self._accion(t, "pausar" if a else "empezar"),
                               "nav")
                    b1.setToolTip(tr("Pausar") if act else tr("Empezar"))
                    b2 = boton("✓", lambda t=t: self._accion(t, "terminar"), "nav")
                    b2.setToolTip(tr("Terminar"))
                    h.addWidget(b1)
                    h.addWidget(b2)
                self.lista.addWidget(fw)
                self._filas.append((t, tit, sub))
            QTimer.singleShot(0, self.adjustSize)
        ahora = time.time()
        for t, tit, sub in self._filas:
            fm = tit.fontMetrics()
            nombre = esc(fm.elidedText(t["titulo"], Qt.ElideRight, 330))
            estilo = f"color:{TXT3}; text-decoration:line-through" if t["estado"] == "hecha" else \
                f"color:{TXT}; text-decoration:none"
            tit.setText(f"<a href='abrir' style='{estilo}; font-weight:600'>{nombre}</a>")
            txt = texto_estado(t, ahora)
            sub.setText(txt)
            pasada = t["estado"] in ("activa", "pausa") and transcurrido(t, ahora) > t["estimado"] * 60
            sub.setStyleSheet(f"color: {ROJO if pasada else TXT2}; font-size: 12px;")
        m = metricas(dia.tareas, ahora)
        hechas = sum(1 for t in dia.tareas if t["estado"] == "hecha")
        extra = tr("{duracion} con 2 o más a la vez", duracion=fmt_dur(m['paralelo'])) if m["paralelo"] >= 60 else ""
        val, sub = self.res["tareas"]
        val.setText(fmt_dur(m["union"]) if m["union"] >= 60 else "0 min")
        sub.setToolTip(extra)
        self.res["hechas"][0].setText(tr("{hechas} de {total}", hechas=hechas, total=len(dia.tareas))
                                      if dia.tareas else "—")

    def _refrescar_programas(self):
        ph = self.enf.programas_hoy()
        self.barra_trabajo.partes = dict(ph["tipos"])
        self.barra_trabajo.setVisible(bool(ph["tipos"]))
        self.barra_trabajo.update()
        if ph["tipos"]:
            self.lbl_trabajo.setText(" &nbsp; ".join(  # &nbsp;: cada ítem no se corta a la mitad
                f"<span style='color:{COLOR_TRABAJO[k]}'>■</span>&nbsp;"
                + f"{ENF.NOMBRE_TIPO_TRABAJO[k]} {ENF.fmt_h(s)}".replace(" ", "&nbsp;")
                for k, s in ph["tipos"]))
        else:
            self.lbl_trabajo.setText(tr("Todavía no hay datos de hoy: usá la compu un rato."))
        filas = [(p, ENF.nombre_lindo(p), s, COLOR_TRABAJO[t], r) for p, s, t, r in ph["programas"]]
        cambio = self.lista_prog.poner(filas, ph["total"])
        n, s = ph["otros"]
        if n == 1:
            self.lbl_prog_otros.setText(tr("+ 1 programa más · {duracion}", duracion=ENF.fmt_h(s)))
        else:
            self.lbl_prog_otros.setText(tr("+ {cantidad} programas más · {duracion}", cantidad=n,
                                           duracion=ENF.fmt_h(s)) if n else "")
        self.lbl_prog_otros.setVisible(bool(n))
        if cambio:
            QTimer.singleShot(0, self.adjustSize)

    def _accion(self, t, que):
        getattr(self.ctrl, que)(t)
        self._firma = None
        self._refrescar_tareas()

    def _refrescar_hoy(self):
        self._refrescar_tareas()
        ec = self._ec()
        e = self.enf.estado()
        if not ec["activo"]:
            titulo, col, det = tr("Detector apagado"), QColor(TXT3), tr("Prendelo en Ajustes.")
        elif e["finde"]:
            titulo, col, det = tr("Fin de semana"), QColor(TXT3), tr("Solo mido de lunes a viernes. Descansá.")
        elif e["presencia"] == "ausente":
            titulo, col = tr("Ausente"), QColor(TXT3)
            det = tr("No estás usando la compu ({motivo}).", motivo=self.enf.detalle_pres or tr("sin señales"))
        elif e["pasivo"]:
            titulo = tr("En reunión") if e["presencia"] == "reunion" else tr("Mirando o escuchando")
            col = QColor(COLOR_TIPO[e["presencia"]])
            det = tr("Sin tocar nada, pero {motivo}: cuenta como foco.", motivo=self.enf.detalle_pres or "")
        elif not e["listo"]:
            titulo, col = tr("Midiendo…"), QColor(TXT2)
            det = tr("Necesito un par de minutos de uso (llevo {minutos} min).", minutos=coma(e['activos'] / 60, 0))
        else:
            titulo, col = e["texto"], color_enfoque(e["nivel"])
            det = tr("{saltos} saltos entre programas por minuto en los últimos {ventana} min · "
                     "{programas} programas · más usado: {dominante} ({dominio:.0%})", saltos=coma(e['cpm']),
                     ventana=ec['ventana'], programas=e['programas'],
                     dominante=ENF.nombre_lindo(e['dominante']), dominio=e['dominio'])
            if PRES is not None and self.enf.detalle_pres == PRES.EN_LLAMADA:
                det = tr("Estás en una llamada: lo que hagas ahora cuenta como reunión. {detalle}", detalle=det)
        if e["base"] == "midiendo" and ec["activo"] and not e["finde"]:
            det += tr("  El personaje no cambia de color mientras mido tu semana.")
        self.lbl_ahora.setText(titulo)
        val, sub = self.res["ahora"]
        val.setText(titulo)
        val.setStyleSheet(f"font-size: {19 if len(titulo) <= 10 else 15}px; font-weight: 600; "
                          f"color: {col.name()};")
        val.setToolTip(det)
        self.lbl_ahora.setStyleSheet(f"font-size: 17px; font-weight: 600; color: {col.name()};")
        self.lbl_detalle.setText(det)
        self.medidor.ratio = e["ratio"] if e["listo"] and not e["inactivo"] and ec["activo"] else None
        self.medidor.update()
        self.lbl_remoto.setVisible(bool(e["remoto"]))
        h = self.enf.hoy()
        self.barra_uso.partes = {k: h[k] for k in COLOR_TIPO}
        self.barra_uso.update()
        self.lbl_uso.setText(" &nbsp; ".join(
            f"<span style='color:{COLOR_TIPO[k]}'>■</span>&nbsp;"
            + f"{NOMBRE_TIPO[k]} {ENF.fmt_h(h[k])}".replace(" ", "&nbsp;")
            for k in COLOR_TIPO if h[k] >= 60 or k == "activo"))
        self.kpi["bloques"].setText(str(h["bloques"]))
        self.kpi["en_foco"].setText(ENF.fmt_h(h["en_foco"]))
        self.lbl_prog_t.setText(tr("EN QUÉ SE FUE TU DÍA · {duracion} EN LA COMPU", duracion=ENF.fmt_h(h['uso']))
                                if h["uso"] >= 60 else tr("EN QUÉ SE FUE TU DÍA"))
        self._refrescar_programas()
        prog = self.enf.progreso_base()
        if prog is not None:
            self.lbl_base_t.setText(tr("LÍNEA BASE"))
            self.barra_base.frac = min(prog / ENF.BASE_HORAS, 1.0)
            self.barra_base.show()
            self.lbl_base.setText(tr("{horas} h de {total} medidas (lunes a viernes). "
                                     "Al completarla ajusto lo normal para vos y se prenden los colores.",
                                     horas=coma(prog, 0), total=ENF.BASE_HORAS))
            self.btn_saltear.show()
        else:
            self.lbl_base_t.setText(tr("TU NORMAL"))
            self.barra_base.hide()
            b = self.enf.base
            origen = (tr("medido en tu semana (hasta el {fecha})",
                         fecha=f"{date.fromisoformat(b['fin']):{elegir('%d/%m', '%m/%d')}}")
                      if b["estado"] == "lista" and b.get("fin") else tr("elegido a mano"))
            self.lbl_base.setText(tr("{cambios} cambios por minuto · {origen}. Lo podés cambiar en Ajustes.",
                                     cambios=coma(self.enf.normal), origen=origen))
            self.btn_saltear.hide()
        if e["listo"] and not e["inactivo"] and e["base"] != "midiendo":
            self.acento = col.name()
            self.update()

    def _saltear(self):
        self.enf.saltear_base()
        self.ctrl.guardar_enfoque_cfg()
        self.ir("ajustes")

    # ------------------------------------------------------------ Semana
    def _pagina_semana(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.lbl_semana = etiqueta("")
        self.lbl_semana.setStyleSheet("font-size: 15px; font-weight: 600;")
        v.addLayout(fila(self.lbl_semana, "stretch",
                         con_tip(boton("‹", lambda: self._mover(-7), "nav"), tr("Semana anterior")),
                         con_tip(boton("›", lambda: self._mover(7), "nav"), tr("Semana siguiente")), espacio=6))
        self.lbl_sem_uso = texto_sub("")
        v.addWidget(self.lbl_sem_uso)
        self.lbl_sem_txt = texto_sub("")
        self.lbl_sem_txt.setStyleSheet(f"color: {TXT}; font-size: 13px;")
        v.addWidget(self.lbl_sem_txt)
        self.sem_datos = QWidget()
        v0 = v
        v = QVBoxLayout(self.sem_datos)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        v0.addWidget(self.sem_datos)
        v.addWidget(etiqueta(tr("CUÁNDO TE DISPERSÁS"), "mini"))
        self.mapa = MapaCalor()
        v.addWidget(self.mapa)
        v.addWidget(texto_sub(tr("<span style='color:{verde}'>■</span> enfocado  "
                                 "<span style='color:{ambar}'>■</span> saltando  "
                                 "<span style='color:{rojo}'>■</span> muy disperso  "
                                 "<span style='color:{gris}'>■</span> sin uso", verde=VERDE, ambar=AMBAR,
                                 rojo=ROJO, gris=LINEA)))
        dos = QHBoxLayout()
        dos.setSpacing(16)
        izq = QVBoxLayout()
        izq.addWidget(etiqueta(tr("BLOQUES DE FOCO POR DÍA"), "mini"))
        self.barras = BarrasBloques()
        izq.addWidget(self.barras)
        der = QVBoxLayout()
        der.addWidget(etiqueta(tr("QUÉ TE SACA DEL FOCO"), "mini"))
        self.lbl_top = etiqueta("")
        self.lbl_top.setStyleSheet("font-size: 12px;")
        self.lbl_top.setAlignment(Qt.AlignTop)
        der.addWidget(self.lbl_top, 1)
        dos.addLayout(izq, 3)
        dos.addLayout(der, 2)
        v.addLayout(dos)
        v = v0
        fr = QFrame()
        fr.setObjectName("tile")
        fv = QVBoxLayout(fr)
        fv.setContentsMargins(12, 10, 12, 10)
        fv.setSpacing(3)
        fv.addWidget(etiqueta(tr("META DE LA SEMANA"), "mini"))
        self.lbl_meta = etiqueta("")
        self.lbl_meta.setWordWrap(True)
        self.lbl_meta.setStyleSheet("font-weight: 600;")
        fv.addWidget(self.lbl_meta)
        self.lbl_meta2 = texto_sub("")
        fv.addWidget(self.lbl_meta2)
        v.addWidget(fr)
        self.lbl_sug = texto_sub("")
        v.addWidget(self.lbl_sug)
        self.btn_md = boton(tr("Abrir informe (.md)"), self._abrir_md)
        v.addLayout(fila(self.btn_md, "stretch"))
        v.addStretch(1)
        return w

    def _mover(self, dias):
        nuevo = self.lunes + timedelta(days=dias)
        if nuevo > ENF.lunes_de(date.today()):
            return
        self.lunes = nuevo
        self._refrescar_semana()

    def _refrescar_semana(self):
        inf = self.enf.informe(self.lunes)
        self._inf = inf
        v = self.lunes + timedelta(days=4)
        actual = self.lunes == ENF.lunes_de(date.today())
        dm = elegir("%d/%m", "%m/%d")
        if actual:
            self.lbl_semana.setText(tr("Esta semana · {lunes} al {viernes}", lunes=self.lunes.strftime(dm),
                                       viernes=v.strftime(dm)))
        else:
            self.lbl_semana.setText(tr("Semana · {lunes} al {viernes}", lunes=self.lunes.strftime(dm),
                                       viernes=v.strftime(dm)))
        t = inf["tot"]
        self.lbl_sem_uso.setText(tr("{uso} de uso · {reunion} en reuniones · {mirando} mirando · {saltos} saltos "
                                    "entre programas por minuto (lo normal para vos: {normal})",
                                    uso=ENF.fmt_h(t['uso']), reunion=ENF.fmt_h(t['reunion']),
                                    mirando=ENF.fmt_h(t['mirando']), saltos=coma(inf['cpm']),
                                    normal=coma(inf['normal'])))
        hay = t["uso"] >= 600
        self.sem_datos.setVisible(hay)
        self.lbl_sem_uso.setVisible(hay)
        self.btn_md.setVisible(hay)
        self.lbl_sem_txt.setText(inf["texto"] if hay else
                                 tr("Todavía no hay datos de esta semana. Con el detector prendido, a medida que "
                                    "uses la compu acá vas a ver tus días, tus mejores horas y tus programas."))
        self.mapa.filas = inf["heat"]
        self.mapa.update()
        self.barras.dias = inf["dias"]
        self.barras.update()
        if inf["top"]:
            self.lbl_top.setText("<br>".join(
                tr("{programa} <span style='color:{color}'>· {veces} veces por hora</span>",
                   programa=ENF.nombre_lindo(p), color=TXT2, veces=coma(n, 0))
                for n, p in inf["top"]))
        else:
            self.lbl_top.setText(tr("<span style='color:{color}'>Sin datos todavía.</span>", color=TXT2))
        m = inf["meta"]
        if m:
            self.lbl_meta.setText(m["texto"])
            if m["estado"] == "pocos datos":
                est = tr("Semana con pocos datos: no la evalúo.")
            elif m["valor"] is None:
                est = tr("Todavía sin datos de esa franja.")
            else:
                val = coma(m["valor"]) if m["tipo"] != "app" else str(round(m["valor"]))
                est = (tr("Cumplida. Vas en {valor}.", valor=val) if m["estado"] == "cumplida"
                       else tr("En curso. Vas en {valor}.", valor=val))
            self.lbl_meta2.setText(est)
        else:
            base = self.enf.base["estado"] == "midiendo"
            self.lbl_meta.setText(tr("Sin meta esta semana"))
            self.lbl_meta2.setText(tr("La primera meta llega cuando termine tu semana de medición.")
                                   if base else tr("Se propone el lunes, con el informe de la semana anterior."))
        self.lbl_sug.setText("<br>".join("· " + s for s in inf["sugerencias"]))
        self.adjustSize()

    def _abrir_md(self):
        try:
            HIST.mkdir(exist_ok=True)
            ruta = HIST / f"enfoque-{self.lunes.isoformat()}.md"
            ruta.write_text(self.enf.informe_md(self.enf.informe(self.lunes)), "utf-8")
            os.startfile(ruta)
        except Exception as e:
            registro("informe md fallo:", e)

    # ------------------------------------------------------------ Historial
    def _pagina_historial(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        v.addWidget(texto_sub(tr("Tus últimos días. Cada uno también queda guardado como archivo .md.")))
        self.hist_w = QWidget()
        self.hist = QGridLayout(self.hist_w)
        self.hist.setContentsMargins(0, 0, 0, 0)
        self.hist.setHorizontalSpacing(14)
        self.hist.setVerticalSpacing(6)
        v.addWidget(self.hist_w)
        v.addLayout(fila(boton(tr("Abrir carpeta del historial"), self.ctrl.abrir_historial), "stretch"))
        v.addStretch(1)
        return w

    def _refrescar_historial(self):
        while self.hist.count():
            it = self.hist.takeAt(0).widget()
            if it:
                it.deleteLater()
        hoy = date.today()
        fila_n = 0
        for f in list(reversed(Dia.fechas_guardadas()))[:21]:
            if f == hoy:
                ts = self.ctrl.dia.tareas
                m = metricas(ts, time.time())
                r = {"union": m["union"], "total": len(ts),
                     "hechas": sum(1 for t in ts if t["estado"] == "hecha")} if ts else None
            else:
                r = resumen_dia(f)
            if not r:
                continue
            nombre = tr("Hoy") if f == hoy else tr("{dia} {d}/{m}", dia=DIAS[f.weekday()].capitalize(), d=f.day,
                                                      m=f.month)
            n = etiqueta(nombre)
            n.setStyleSheet("font-weight: 600;")
            self.hist.addWidget(n, fila_n, 0)
            self.hist.addWidget(etiqueta(tr("{duracion} en tareas", duracion=fmt_dur(r['union'])), "sub"), fila_n, 1)
            self.hist.addWidget(etiqueta(tr("{hechas} de {total} hechas", hechas=r['hechas'], total=r['total']),
                                         "sub"), fila_n, 2)
            self.hist.addWidget(boton(tr("Ver"), lambda f=f: self.ctrl.abrir_resumen(f), "nav"), fila_n, 3)
            fila_n += 1
        if not fila_n:
            self.hist.addWidget(texto_sub(tr("Todavía no hay días guardados.")), 0, 0)
        self.hist.setColumnStretch(1, 1)

    # ------------------------------------------------------------ Ajustes
    def _pagina_ajustes(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(7)
        ec = self._ec()
        cfg = self.ctrl.cfg
        v.addWidget(etiqueta(tr("LA COLUMNA"), "mini"))
        self.tam = {k: chip(n, lambda on, k=k: self._gral("tamano", k)) for k, n in
                    (("normal", tr("Normal")), ("compacto", tr("Compacta (sin números)")))}
        self.pers = {k: chip(n, lambda on, k=k: self._gral("personaje", k)) for k, n in
                     (("lati", "Lati"), ("corazon", tr("Corazón")), ("claude", "Clawd"))}
        v.addLayout(fila(etiqueta(tr("Tamaño"), "sub"), 6, *self.tam.values(), "stretch", espacio=6))
        v.addLayout(fila(etiqueta(tr("Personaje"), "sub"), 6, *self.pers.values(), "stretch", espacio=6))
        self.estilos = {k: chip(n, lambda on, k=k: self._estilo(k)) for k, n in
                        (("90s", tr("Años 90")), ("actual", tr("Actual")))}
        v.addLayout(fila(etiqueta(tr("Estilo"), "sub"), 6, *self.estilos.values(), 8,
                         etiqueta(tr("cambiarlo reinicia Latido"), "sub"), "stretch", espacio=6))
        # nombres de idioma en su propio idioma, como en cualquier programa
        self.idiomas = {k: chip(n, lambda on, k=k: self._idioma(k),
                                ayuda=tr("La interfaz y la voz: Latido entiende lo que le decís en este idioma."))
                        for k, n in (("auto", tr("Como Windows")), ("es", "Español"), ("en", "English"))}
        v.addLayout(fila(etiqueta(tr("Idioma"), "sub"), 6, *self.idiomas.values(), 8,
                         etiqueta(tr("reinicia Latido"), "sub"), "stretch", espacio=6))
        self.chk_encima = QCheckBox(tr("Siempre visible, encima de las otras ventanas"))
        self.chk_encima.setChecked(cfg["encima"])
        self.chk_encima.toggled.connect(lambda on: self.ctrl.set_encima(on))
        self.chk_sonido = QCheckBox(tr("Sonidos"))
        self.chk_sonido.setChecked(cfg.get("sonido", True))
        self.chk_sonido.toggled.connect(lambda on: self._gral("sonido", bool(on)))
        v.addLayout(fila(self.chk_encima, 18, self.chk_sonido, "stretch"))
        self.chk_una = QCheckBox(tr("De a una tarea: al empezar una, pauso las demás"))
        self.chk_una.setChecked(cfg.get("una_a_la_vez", True))
        self.chk_una.toggled.connect(lambda on: self._gral("una_a_la_vez", bool(on)))
        v.addLayout(fila(self.chk_una, "stretch"))
        self.chk_seguis = QCheckBox(tr("Preguntarme «¿Seguís con…?» si me voy a otros programas"))
        self.chk_seguis.setToolTip(tr("Si hace {minutos} min que estás en programas que no son los de "
                                      "la tarea en curso, te pregunta si seguís con ella.", minutos=SEGUIS_MIN))
        self.chk_seguis.setChecked(cfg.get("preguntar_seguis", True))
        self.chk_seguis.toggled.connect(lambda on: self._gral("preguntar_seguis", bool(on)))
        v.addLayout(fila(self.chk_seguis, "stretch"))
        pantallas = QGuiApplication.screens()
        if len(pantallas) > 1:
            v.addLayout(fila(etiqueta(tr("Llevarla a"), "sub"), 6,
                             *[boton(tr("Pantalla {numero}", numero=i), lambda s=s: self.ctrl.mover_a(s), "nav")
                               for i, s in enumerate(pantallas, start=1)], "stretch", espacio=6))
        v.addSpacing(6)
        v.addWidget(etiqueta(tr("HABLARLE"), "mini"))
        v.addWidget(texto_sub(tr("Atajo para hablarle: mantenelo apretado mientras hablás y soltalo al terminar. "
                                 "Ctrl+J también lo usan VS Code y Chrome; si te molesta, elegí otro "
                                 "(Latido se reinicia para tomarlo).")))
        self.atajos_c = {k: chip(elegir(k, k.replace("Espacio", "Space")), lambda on, k=k: self._atajo_hablar(k))
                         for k in
                         ("Ctrl+J", "Ctrl+Alt+Espacio", "Ctrl+Shift+Espacio")}
        v.addLayout(fila(*self.atajos_c.values(), "stretch", espacio=6))
        v.addWidget(texto_sub(tr("Palabras que usás seguido (clientes, siglas, nombres): así te entiende mejor."),
                              chico=True))
        self.vocab = QLineEdit(", ".join(self.ctrl.cfg.get("vocabulario", [])))
        self.vocab.setPlaceholderText(tr("Ej.: nombres de clientes, siglas de tu equipo, kick off"))
        self.vocab.editingFinished.connect(self._guardar_vocab)
        v.addWidget(self.vocab)
        v.addSpacing(6)
        self._seccion_ia(v)
        v.addSpacing(6)
        v.addWidget(etiqueta(tr("ENFOQUE · PARA VOS ES NORMAL"), "mini"))
        self.presets = {}
        chips = []
        for nombre, valor, ayuda in ENF.PRESETS:
            b = chip(nombre, lambda on, val=valor: self.slider.setValue(round(val * 10)),
                     ayuda=tr("{ayuda} · {cambios} cambios por minuto", ayuda=ayuda, cambios=coma(valor)))
            self.presets[valor] = b
            chips.append(b)
        v.addLayout(fila(*chips, "stretch", espacio=6))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(3, 60)
        self.slider.setValue(round(ec["normal"] * 10))
        self.lbl_normal = etiqueta("", "sub")
        self.lbl_normal.setMinimumWidth(150)
        self.slider.valueChanged.connect(self._normal)
        self.fino = QWidget()  # ajuste fino: plegado, para no repetir lo mismo tres veces
        fv = QVBoxLayout(self.fino)
        fv.setContentsMargins(0, 0, 0, 0)
        fv.setSpacing(6)
        fv.addLayout(fila(self.slider, 10, self.lbl_normal))
        fv.addLayout(fila(boton(tr("Medir con mis datos"), self._medir),
                          boton(tr("Volver a medir la semana"), self._volver_a_medir), "stretch"))
        self.fino.hide()
        self.btn_fino = boton(tr("Ajuste fino ▾"), self._plegar_fino, "texto2")
        v.addLayout(fila(self.btn_fino, "stretch"))
        v.addWidget(self.fino)
        self.lbl_sug_normal = texto_sub("")
        self.lbl_sug_normal.hide()
        v.addWidget(self.lbl_sug_normal)

        v.addWidget(etiqueta(tr("MIRAR LOS ÚLTIMOS"), "mini"))
        self.ventanas = {m: chip(f"{m} min", lambda on, m=m: self._set("ventana", m)) for m in (5, 10, 15)}
        v.addLayout(fila(*self.ventanas.values(), 8,
                         etiqueta(tr("menos = reacciona rápido · más = más estable"), "sub"), "stretch",
                         espacio=6))

        v.addWidget(etiqueta(tr("PRESENCIA SIN TOCAR NADA"), "mini"))
        v.addWidget(texto_sub(tr("Si estás mirando algo (video, sonido o un programa trabajando), preguntar después de")))
        self.preg_mir = {m: chip(f"{m} min", lambda on, m=m: self._set("preg_mirando", m))
                         for m in (10, 20, 30)}
        v.addLayout(fila(*self.preg_mir.values(), "stretch", espacio=6))
        v.addWidget(texto_sub(tr("En reuniones con micrófono o cámara, preguntar después de")))
        self.preg_reu = {m: chip(f"{m} min" if m else tr("nunca"), lambda on, m=m: self._set("preg_reunion", m))
                         for m in (60, 90, 0)}
        v.addLayout(fila(*self.preg_reu.values(), "stretch", espacio=6))
        self.lbl_aprendido = texto_sub("")
        v.addWidget(self.lbl_aprendido)
        self.btn_olvidar = boton(tr("Olvidar lo aprendido"), self._olvidar, "texto2")
        v.addLayout(fila(self.btn_olvidar, "stretch"))

        v.addWidget(etiqueta(tr("NO CUENTAN COMO SALTO"), "mini"))
        v.addWidget(texto_sub(tr("Marcá los programas que son parte de lo que hacés: ir y volver de ellos no suma.")))
        self.apps_w = QWidget()
        self.apps = QGridLayout(self.apps_w)
        self.apps.setContentsMargins(0, 0, 0, 0)
        self.apps.setSpacing(6)
        v.addWidget(self.apps_w)

        v.addWidget(etiqueta(tr("NAVEGADOR"), "mini"))
        self.lbl_nav = texto_sub("", chico=True)
        v.addWidget(self.lbl_nav)
        v.addLayout(fila(boton(tr("Cómo sumar la extensión"), self._ayuda_nav), "stretch"))
        self._estado_nav()
        v.addWidget(etiqueta(tr("CUÁNDO MEDIR"), "mini"))
        self.activo = QCheckBox(tr("Detector de enfoque encendido"))
        self.activo.setChecked(ec["activo"])
        self.activo.toggled.connect(lambda on: self._set("activo", bool(on)))
        v.addLayout(fila(self.activo, 12, etiqueta(tr("Solo mide de lunes a viernes."), "sub"), "stretch"))
        v.addWidget(texto_sub(tr("Si lo apagás, se vuelve a prender solo la próxima vez que abras Latido."),
                              chico=True))
        v.addStretch(1)
        self._normal(self.slider.value(), guardar=False)
        return w

    # ------------------------------------------------------------ Ajustes · planificador (IA)
    def _seccion_ia(self, v):
        v.addWidget(etiqueta(tr("PLANIFICADOR · QUÉ IA ARMA TU PLAN"), "mini"))
        v.addWidget(texto_sub(tr("Si la IA elegida no responde, te armo igual un plan simple local.")))
        self.ia_chips = {k: chip(p["nombre"], lambda on, k=k: self._ia_elegir(k), ayuda=p["ayuda"])
                         for k, p in IA.PROVEEDORES.items()}
        v.addLayout(fila(*self.ia_chips.values(), "stretch", espacio=6))
        self.lbl_ia_ayuda = texto_sub("", chico=True)
        v.addWidget(self.lbl_ia_ayuda)
        self.ia_modelo = QLineEdit()
        self.ia_modelo.setPlaceholderText(tr("modelo"))
        self.ia_modelo.editingFinished.connect(lambda: self._ia_campo("modelo", self.ia_modelo.text()))
        self.ia_url = QLineEdit()
        self.ia_url.setPlaceholderText(tr("URL base, ej. http://localhost:11434/v1"))
        self.ia_url.editingFinished.connect(lambda: self._ia_campo("url", self.ia_url.text()))
        self.lbl_ia_url = etiqueta(tr("Servidor"), "sub")
        self.fila_ia_url = QWidget()
        self.fila_ia_url.setLayout(fila(self.lbl_ia_url, 6, self.ia_url))
        v.addLayout(fila(etiqueta(tr("Modelo"), "sub"), 6, self.ia_modelo))
        v.addWidget(self.fila_ia_url)
        self.ia_key = QLineEdit()
        self.ia_key.setEchoMode(QLineEdit.Password)
        self.ia_key.setPlaceholderText(tr("pegá la API key"))
        self.btn_ia_guardar = boton(tr("Guardar key"), self._ia_guardar_key)
        self.btn_ia_borrar = boton(tr("Borrar"), self._ia_borrar_key, "texto2")
        self.fila_ia_key = QWidget()
        self.fila_ia_key.setLayout(fila(etiqueta("API key", "sub"), 6, self.ia_key, 6,
                                        self.btn_ia_guardar, self.btn_ia_borrar))
        v.addWidget(self.fila_ia_key)
        self.lbl_ia_key = texto_sub("", chico=True)
        v.addWidget(self.lbl_ia_key)
        self.btn_ia_probar = boton(tr("Probar conexión"), self._ia_probar)
        self.lbl_ia_prueba = etiqueta("", "sub")
        self.lbl_ia_prueba.setWordWrap(True)
        h = fila(self.btn_ia_probar, 8, self.lbl_ia_prueba)
        h.setStretch(2, 1)  # el resultado ocupa el resto, el botón queda de su tamaño
        v.addLayout(h)
        self.prueba_ia.connect(self._ia_resultado)

    def _ia_cfg(self):
        self.ctrl.cfg["ia"] = IA.config(self.ctrl.cfg.get("ia"))
        return self.ctrl.cfg["ia"]

    def _ia_aplicar(self):
        guardar_cfg(self.ctrl.cfg)
        if self.ctrl.planificador is not None:
            self.ctrl.planificador.cfg_ia = self.ctrl.cfg["ia"]

    def _ia_elegir(self, k):
        c = self._ia_cfg()
        if c["proveedor"] != k:
            c["proveedor"] = k
            self._ia_aplicar()
            registro("planificador ->", k)
            self.lbl_ia_prueba.setText("")
        self._refrescar_ia()

    def _ia_campo(self, campo, valor):
        c = self._ia_cfg()
        prov = c["proveedor"]
        valor = valor.strip().rstrip("/") or IA.PROVEEDORES[prov][campo]
        if c[prov][campo] != valor:
            c[prov][campo] = valor
            self._ia_aplicar()
        self._refrescar_ia()

    def _ia_guardar_key(self):
        prov = self._ia_cfg()["proveedor"]
        try:
            IA.guardar_key(prov, self.ia_key.text())
        except Exception as e:
            self.lbl_ia_prueba.setText(f"<span style='color:#ff8a8a'>{html.escape(str(e))}</span>")
        self.ia_key.clear()
        self._refrescar_ia()

    def _ia_borrar_key(self):
        try:
            IA.borrar_key(self._ia_cfg()["proveedor"])
        except Exception as e:
            registro("no pude borrar la key:", e)
        self._refrescar_ia()

    def _ia_probar(self):
        self.btn_ia_probar.setEnabled(False)
        self.lbl_ia_prueba.setText(tr("Probando…"))
        cfg = copy.deepcopy(self._ia_cfg())
        def correr():
            res = IA.probar(cfg)
            try:
                self.prueba_ia.emit(*res)
            except RuntimeError:  # cerraron el panel mientras probaba
                pass
        threading.Thread(target=correr, daemon=True).start()

    def _ia_resultado(self, ok, msg):
        self.btn_ia_probar.setEnabled(True)
        col = VERDE if ok else "#ff8a8a"
        self.lbl_ia_prueba.setText(f"<span style='color:{col}'>●</span> {html.escape(msg)}")
        registro("prueba del planificador:", ok, msg)
        self.adjustSize()

    def _refrescar_ia(self):
        c = self._ia_cfg()
        prov = c["proveedor"]
        p = IA.PROVEEDORES[prov]
        for k, b in self.ia_chips.items():
            b.setChecked(k == prov)
        self.lbl_ia_ayuda.setText(p["ayuda"])
        self.ia_modelo.setText(c[prov]["modelo"])
        self.ia_modelo.setPlaceholderText(p["modelo"])
        self.fila_ia_url.setVisible(prov == "openai")
        self.ia_url.setText(c[prov]["url"])
        self.fila_ia_key.setVisible(p["key"])
        self.lbl_ia_key.setVisible(p["key"])
        if p["key"]:
            org = IA.origen_key(prov)
            if org == "entorno":
                t = tr("Uso la key de la variable de entorno {variable}.", variable=p['env'])
            elif org == "guardada":
                t = tr("Key guardada en el Administrador de credenciales de Windows (no en config.json).")
            elif prov == "openai":
                t = tr("Sin key (opcional para un modelo local). Se guarda en el Administrador de credenciales de "
                       "Windows, nunca en config.json. También podés usar la variable {variable}.", variable=p['env'])
            else:
                t = tr("Sin key. Se guarda en el Administrador de credenciales de Windows, "
                       "nunca en config.json. También podés usar la variable {variable}.", variable=p['env'])
            self.lbl_ia_key.setText(t)
            self.btn_ia_borrar.setVisible(org == "guardada")

    def _estado_nav(self):
        rec = getattr(self.ctrl, "navegador", None)
        con = rec.conectado() if rec is not None else []
        if con:
            t = tr("<span style='color:{color}'>●</span> Extensión conectada ({navegadores}): "
                   "el navegador se parte en Trabajo, IA, Video, Redes…", color=VERDE, navegadores=', '.join(con))
        else:
            t = tr("Sin extensión: Edge y Chrome cuentan como un solo programa. Con la extensión "
                   "(opcional) sé si es trabajo, video o redes; nunca qué página.")
        self.lbl_nav.setText(t)

    def _ayuda_nav(self):
        carpeta = BASE / "extension_navegador"
        try:
            os.startfile(carpeta)
        except Exception as e:
            registro("no pude abrir la carpeta de la extensión:", e)
        self.ctrl._avisar(tr(
            "<b>Sumar la extensión (2 minutos)</b><br>"
            "1. En Edge abrí <b>edge://extensions</b> (en Chrome, chrome://extensions).<br>"
            "2. Prendé <b>Modo de desarrollador</b>.<br>"
            "3. <b>Cargar desempaquetada</b> y elegí la carpeta que te acabo de abrir "
            "(<i>latido\\extension_navegador</i>).<br>"
            "Solo manda la categoría del sitio a Latido, dentro de tu PC. Para sumar dominios "
            "tuyos, abrí las opciones de la extensión."), AZUL, "listo", segundos=0, ancho=330)

    def _guardar_vocab(self):
        palabras = [w.strip() for w in re.split(r"[,;]", self.vocab.text()) if w.strip()]
        self.ctrl.cfg["vocabulario"] = palabras[:40]
        guardar_cfg(self.ctrl.cfg)

    def _plegar_fino(self):
        self.fino.setVisible(not self.fino.isVisible())
        self.btn_fino.setText(tr("Ajuste fino ▴") if self.fino.isVisible() else tr("Ajuste fino ▾"))
        self.adjustSize()

    def _gral(self, clave, valor):
        self.ctrl.cfg[clave] = valor
        guardar_cfg(self.ctrl.cfg)
        if clave == "tamano":
            self.ctrl.columna.relayout()
        self.ctrl.columna.update()
        self._refrescar_ajustes()

    def _idioma(self, k):
        self.ctrl.cfg["idioma"] = k
        guardar_cfg(self.ctrl.cfg)
        efectivo = k if k in IDI.IDIOMAS else IDI.idioma_de_windows()
        registro("idioma ->", k, efectivo)
        if efectivo != IDI.IDIOMA:
            self.ctrl.reiniciar()
        else:
            self._refrescar_ajustes()

    def _estilo(self, k):
        if (k == "90s") != RETRO:
            self.ctrl._alternar_estilo()
        else:
            self._refrescar_ajustes()

    def _atajo_hablar(self, k):
        if self.ctrl.cfg.get("atajos", {}).get("hablar", ATAJOS_DEF["hablar"]) == k:
            self._refrescar_ajustes()
            return
        self.ctrl.cfg.setdefault("atajos", {})["hablar"] = k
        guardar_cfg(self.ctrl.cfg)
        registro("atajo para hablar ->", k)
        self.ctrl.reiniciar()

    def _refrescar_ajustes(self):
        cfg = self.ctrl.cfg
        for k, b in self.tam.items():
            b.setChecked(k == cfg.get("tamano", "normal"))
        for k, b in self.pers.items():
            b.setChecked(k == personaje(cfg))
        for k, b in self.estilos.items():
            b.setChecked((k == "90s") == RETRO)
        for k, b in self.idiomas.items():
            b.setChecked(k == cfg.get("idioma", "auto"))
        actual = cfg.get("atajos", {}).get("hablar", ATAJOS_DEF["hablar"])
        for k, b in self.atajos_c.items():
            b.setChecked(k == actual)
        self._refrescar_ia()
        ec = self._ec()
        for m, b in self.ventanas.items():
            b.setChecked(m == ec["ventana"])
        for m, b in self.preg_mir.items():
            b.setChecked(m == ec["preg_mirando"])
        for m, b in self.preg_reu.items():
            b.setChecked(m == ec["preg_reunion"])
        self.activo.blockSignals(True)
        self.activo.setChecked(ec["activo"])
        self.activo.blockSignals(False)
        if round(ec["normal"] * 10) != self.slider.value():
            self.slider.blockSignals(True)
            self.slider.setValue(round(ec["normal"] * 10))
            self.slider.blockSignals(False)
            self._normal(self.slider.value(), guardar=False)
        apr = self.enf.resumen_aprendido()
        self.lbl_aprendido.setText(tr("Aprendido de tus respuestas: {lista}", lista=" · ".join(apr)) if apr else
                                   tr("Cuando contestes \"¿lo estabas mirando?\" voy aprendiendo y pregunto menos."))
        self.btn_olvidar.setVisible(bool(apr))
        self._armar_apps()
        self.adjustSize()

    def _set(self, clave, valor):
        self._ec()[clave] = valor
        self.ctrl.guardar_enfoque_cfg()
        self._refrescar_ajustes()

    def _normal(self, v, guardar=True):
        n = v / 10
        self.lbl_normal.setText(tr("{cambios} cambios por minuto", cambios=coma(n)))
        for valor, b in self.presets.items():
            b.setChecked(abs(valor - n) < 0.05)
        if guardar:
            self._ec()["normal"] = n
            self.ctrl.guardar_enfoque_cfg()

    def _medir(self):
        sug, mins = self.enf.sugerir_normal()
        self.lbl_sug_normal.show()
        if sug is None:
            self.lbl_sug_normal.setText(tr("Todavía tengo pocos datos (llevo {minutos} min). "
                                           "Necesito al menos una hora de uso.", minutos=coma(mins, 0)))
        else:
            self.slider.setValue(round(sug * 10))
            self.lbl_sug_normal.setText(tr("Con {horas} h medidas, lo normal para vos es {cambios} "
                                           "cambios por minuto.", horas=coma(mins / 60), cambios=coma(sug)))
        self.adjustSize()

    def _volver_a_medir(self):
        self.enf.volver_a_medir()
        self.ctrl.guardar_enfoque_cfg()
        self.ir("hoy")

    def _olvidar(self):
        self.enf.olvidar_aprendido()
        self._refrescar_ajustes()

    def _armar_apps(self):
        while self.apps.count():
            it = self.apps.takeAt(0).widget()
            if it:
                it.deleteLater()
        ign = self._ec()["ignorar"]
        lista = list(dict.fromkeys(self.enf.recientes(12) + ign))
        if not lista:
            self.apps.addWidget(texto_sub(tr("Todavía no vi programas: usá la compu un rato.")), 0, 0)
            self.apps_w.setMinimumHeight(20)
            return
        for i, proc in enumerate(lista):
            b = chip(ENF.nombre_lindo(proc), lambda on, proc=proc: self._ignorar(proc, on),
                     proc in ign, proc)
            b.setMinimumHeight(28)
            self.apps.addWidget(b, i // 4, i % 4)
        self.apps_w.setMinimumHeight(((len(lista) + 3) // 4) * 34 - 6)

    def _ignorar(self, proc, on):
        ign = [x for x in self._ec()["ignorar"] if x != proc]
        if on:
            ign.append(proc)
        self._ec()["ignorar"] = ign
        self.ctrl.guardar_enfoque_cfg()

    # ------------------------------------------------------------ Privacidad
    def _pagina_privacidad(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(9)
        for ok, txt in ((True, tr("Qué programa está adelante y cuántas veces cambiás de programa.")),
                        (True, tr("Si el micrófono, la cámara o el sonido están en uso, y qué programa los usa.")),
                        (True, tr("Si la pantalla está bloqueada o en pantalla completa.")),
                        (True, tr("Si el programa de adelante está trabajando (cuánta CPU usa), "
                                  "para no descontarte el rato en que Claude responde o algo compila.")),
                        (True, tr("Con la extensión del navegador (opcional): solo el tipo de sitio "
                                  "(trabajo, video, redes…), nunca la dirección ni la página.")),
                        (True, tr("Lo que le contás al planificador va a la IA que elegiste en Ajustes "
                                  "(con un modelo local, no sale de tu PC). Nada más se manda.")),
                        (False, tr("Nunca: el contenido de la pantalla, los títulos de las ventanas, "
                                   "lo que se dice o lo que se ve. No uso la cámara."))):
            l = etiqueta(f"<span style='color:{VERDE if ok else ROJO}'>{'✓' if ok else '✕'}</span>  {txt}")
            l.setWordWrap(True)
            v.addWidget(l)
        v.addWidget(texto_sub(tr("Se guarda solo en tu PC, por {semanas} semanas: segundos de "
                                 "uso y cambios por minuto, y minutos por programa. Nada sale de tu PC.",
                                 semanas=ENF.RETENER_DIAS // 7)))
        self.btn_borrar = boton(tr("Borrar mis datos de enfoque"), self._borrar, "texto")
        self._seguro_borrar = False  # primer toque: pide confirmación; segundo: borra
        v.addLayout(fila(boton(tr("Abrir carpeta de datos"), self._abrir_carpeta), self.btn_borrar, "stretch"))
        v.addStretch(1)
        acerca = etiqueta(tr("Latido {version} · <a href='{web}'>código y novedades</a>",
                             version=VERSION, web="https://github.com/martinviretti/latido"), "sub")
        acerca.setOpenExternalLinks(True)
        v.addWidget(acerca)
        return w

    def _abrir_carpeta(self):
        self.enf.carpeta.mkdir(parents=True, exist_ok=True)
        os.startfile(self.enf.carpeta)

    def _borrar(self):
        if not self._seguro_borrar:
            self._seguro_borrar = True
            self.btn_borrar.setText(tr("¿Seguro? Tocá de nuevo para borrar"))
            QTimer.singleShot(5000, self._volver_borrar)
            return
        self._seguro_borrar = False
        self.enf.borrar_todo()
        self.btn_borrar.setText(tr("Datos borrados"))
        self.ctrl.guardar_enfoque_cfg()


    def _volver_borrar(self):
        self._seguro_borrar = False  # a los 5 s vuelve al estado inicial (como antes)
        self.btn_borrar.setText(tr("Borrar mis datos de enfoque"))


class BurbujaPregunta(Tarjeta):
    """¿Estabas mirando? / ¿Seguías en la reunión? — un click, o queda sin confirmar."""

    def __init__(self, ctrl, pregunta):
        super().__init__(popup=False, ancho=300)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.ctrl = ctrl
        self.acento = AZUL
        self.respondida = False
        dur = ENF.fmt_h(pregunta["segundos"])
        app = ENF.nombre_lindo(pregunta["proc"])
        if pregunta["tipo"] == "reunion":
            titulo, txt = tr("¿Seguías en la reunión?"), tr("Estuviste {duracion} en una llamada ({programa}) sin "
                                                            "tocar nada.", duracion=dur, programa=app)
        else:
            titulo, txt = tr("¿Lo estabas mirando?"), tr("Estuviste {duracion} sin tocar nada con {programa} adelante, "
                                                         "y algo estaba pasando (sonido, video o el programa "
                                                         "trabajando).", duracion=dur, programa=app)
        l1 = etiqueta(titulo)
        l1.setStyleSheet("font-weight: 600; font-size: 14px;")
        self.cuerpo.addLayout(fila(l1, "stretch", boton("×", lambda: self._responder(None), "cerrar")))
        self.cuerpo.addWidget(texto_sub(txt))
        self.cuerpo.addLayout(fila(boton(tr("Sí, contalo"), lambda: self._responder(True), "primario"),
                                   boton(tr("No, me fui"), lambda: self._responder(False)), "stretch"))
        _, cy = ctrl.columna.centro_corazon()
        self.ubicar_junto(ctrl.columna, cy)
        QTimer.singleShot(120_000, lambda: self._responder(None))

    def _responder(self, si):
        if self.respondida:
            return
        self.respondida = True
        self.ctrl.responder_presencia(si)
        try:
            self.close()
        except RuntimeError:
            pass


class Burbuja(Tarjeta):
    """Aviso que aparece al lado de la columna unos segundos. Tocarlo hace la acción."""

    def __init__(self, ctrl, html, color, al_tocar=None, segundos=12, boton_extra=None, ancho=290):
        super().__init__(popup=False, ancho=ancho)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.acento = color
        self.al_tocar = al_tocar
        lbl = QLabel(html)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 13px;")
        lbl.ensurePolished()
        lbl.setMinimumHeight(lbl.heightForWidth(ancho - 36 - 40))  # que no se corte el texto
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(lbl, 1)
        h.addWidget(boton("×", self.close, "cerrar"), 0, Qt.AlignTop)
        self.cuerpo.addLayout(h)
        if boton_extra:  # ("Deshacer", fn) o una lista de esos
            botones = [boton_extra] if isinstance(boton_extra[0], str) else list(boton_extra)
            self.cuerpo.addLayout(fila(*[boton(texto, lambda fn=fn: (self.close(), fn()))
                                         for texto, fn in botones], "stretch", espacio=6))
        if al_tocar:
            self.setCursor(Qt.PointingHandCursor)
        _, cy = ctrl.columna.centro_corazon()
        self.ubicar_junto(ctrl.columna, cy)
        self.fija = not segundos
        self.al_cerrar = None
        if segundos:
            QTimer.singleShot(segundos * 1000, self.close)

    def closeEvent(self, e):
        fn, self.al_cerrar = self.al_cerrar, None
        if fn:
            fn()
        super().closeEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.al_tocar:
            fn = self.al_tocar
            self.close()
            fn()


class LeyendaPuntos(QWidget):
    """Los círculos de verdad (los dibuja la columna) con su explicación al lado."""
    FILA = 44

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        ahora = time.time()
        base = {"titulo": "", "desc": "", "progreso": 0, "creada": ahora, "terminada": None, "id": "demo"}
        self.filas = [
            (dict(base, estado="plan", color=PALETA[0], estimado=30, segs=[]),
             tr("Planificada"), tr("Borde punteado. El número es lo que estimaste.")),
            (dict(base, estado="activa", color=PALETA[1], estimado=30, segs=[[ahora - 12 * 60, None]]),
             tr("En curso"), tr("El anillo se vacía y el número es lo que le queda.")),
            (dict(base, estado="pausa", color=PALETA[2], estimado=30, segs=[[ahora - 3600, ahora - 3000]]),
             tr("En pausa"), tr("Quieta, con ❚❚. Tocala para seguir.")),
            (dict(base, estado="activa", color=PALETA[3], estimado=20, segs=[[ahora - 27 * 60, None]]),
             tr("Te pasaste"), tr("Rojo, con + y los minutos de más.")),
        ]
        self.setFixedHeight(len(self.filas) * self.FILA)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        col = self.ctrl.columna
        ahora = time.time()
        x_txt = 2 * col.R + 22
        for i, (t, tit, txt) in enumerate(self.filas):
            cy = i * self.FILA + self.FILA / 2
            try:
                col.pintar_punto(p, col.R + 6, cy, t, ahora)
            except Exception as e:  # la leyenda nunca rompe la ayuda
                registro("leyenda:", e)
            f = QFont(FUENTE)
            f.setPixelSize(13)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(TXT))
            p.drawText(QRectF(x_txt, cy - 18, self.width() - x_txt, 18), Qt.AlignLeft | Qt.AlignBottom, tit)
            f.setBold(False)
            f.setPixelSize(12)
            p.setFont(f)
            p.setPen(QColor(TXT2))
            p.drawText(QRectF(x_txt, cy + 1, self.width() - x_txt, 18), Qt.AlignLeft | Qt.AlignTop, txt)


class AyudaColumna(Tarjeta):
    """Cómo leer la columna, con los dibujos reales. No se cierra sola."""

    def __init__(self, ctrl):
        super().__init__(popup=False, ancho=400)
        self.acento = AZUL
        tecla = ctrl.atajos.texto("hablar") or tr("el atajo")
        self.cuerpo.addLayout(fila(etiqueta(tr("Cómo leer la columna"), "h1"), "stretch",
                                   boton("×", self.close, "cerrar")))
        self.cuerpo.addWidget(LeyendaPuntos(ctrl))
        self.cuerpo.addWidget(texto_sub(tr(
            "{quien} toma el color de tu enfoque: verde enfocado, ámbar saltando, rojo muy disperso, gris si no "
            "estás. Con auriculares: reunión o video. Un aro ámbar en un círculo planificado: ya es su hora.",
            quien=nombre_personaje(ctrl.cfg))))
        self.cuerpo.addWidget(texto_sub(tr(
            "Pasá el mouse por la columna para ver nombres y botones. Mantené <b>{tecla}</b> para hablarle.",
            tecla=tecla)))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()


class Control:
    def __init__(self, app):
        self.app = app
        self.cfg = leer_cfg()
        global AL_FALLAR_GUARDADO
        AL_FALLAR_GUARDADO = self._no_pude_guardar
        self._aviso_disco, self._aviso_disco_t = False, 0.0
        self.dia = Dia()
        completar_historial()
        self.tarjeta = None
        self.ayuda = None
        self.resumen = None
        self.plan = None
        self.voz = self.planificador = None
        if VOZ is not None:
            self.voz = VOZ.Voz()
            dormir = self.cfg.get("voz_dormir_min", 30)
            self.voz.DORMIR = 60 * dormir if isinstance(dormir, (int, float)) and dormir > 0 else float("inf")
            self.planificador = VOZ.Planificador()
            self.planificador.cfg_ia = self.cfg.get("ia")
            QTimer.singleShot(2500, self.voz.iniciar)  # el modelo carga en segundo plano
        self._validar_posicion()
        self.columna = Columna(self)
        self.rotulos = Rotulos(self)
        self.columna.relayout()
        self.columna.show()
        latido = QTimer(self.columna)  # guarda cada minuto y detecta cambio de día
        latido.timeout.connect(self._cada_minuto)
        latido.start(60_000)

        # sonidos
        try:
            crear_sonidos()
        except Exception:
            pass
        if self.voz is not None:
            self.voz.grabando.connect(lambda _d, on: self._sonido("grabar" if on else "fin"))
            self.voz.texto.connect(lambda *_: self._sonido("listo"))
            self.voz.fallo.connect(lambda *_: self._sonido("error"))
        if self.planificador is not None:
            self.planificador.listo.connect(lambda *_: self._sonido("listo"))
        # atajos de teclado globales (se pueden cambiar en config.json → "atajos")
        self.atajos = Atajos({**ATAJOS_DEF, **self.cfg.get("atajos", {})})
        registro("atajos ok:", sorted(self.atajos.ok), "fallidos:", self.atajos.fallidos)
        self.atajos.disparo.connect(self._atajo)
        self.atajos.soltado.connect(self._atajo_soltado)
        # hablarle a Latido (Ctrl+J): estado que dibuja el corazón
        self.PTT = "ptt"  # destino de la voz para los comandos
        self._ptt_destino = None
        self.escucha = ""
        self.nivel_voz = 0.0
        if self.voz is not None:
            self.voz.abriendo.connect(self._voz_abriendo)
            self.voz.grabando.connect(self._voz_grabando)
            self.voz.procesando.connect(self._voz_procesando)
            self.voz.nivel.connect(self._voz_nivel)
            self.voz.texto.connect(self._voz_texto)
            self.voz.fallo.connect(self._voz_fallo)
        # avisos: tiempo estimado cumplido y hora planificada
        self.burbuja = None
        self.burbujas = []
        avisos = QTimer(self.columna)
        avisos.timeout.connect(self._avisos)
        avisos.start(1000)  # chequea cada segundo: la campana suena justo en 0
        # enfoque: cuánto saltás entre programas (solo mira qué programa está adelante)
        self.enfoque = self.enfoque_estado = None
        self.ventana_enfoque = None
        self._pregunta_id = None
        if not self.cfg.get("intro_vista"):
            QTimer.singleShot(3000, self.bienvenida)  # se marca vista recién cuando la cerrás
        for aviso in AVISOS_INICIO:  # archivos dañados al arrancar
            QTimer.singleShot(1500, lambda a=aviso: self._avisar(a, AMBAR, "error"))
        if ENF is not None:
            ec = self.cfg["enfoque"]
            if not ec.get("activo", True):  # siempre arranca prendido; apagarlo es solo hasta reiniciar
                ec["activo"] = True
                guardar_cfg(self.cfg)
                registro("detector de enfoque: estaba apagado, se prendió al arrancar")
            try:
                pres = PRES.Presencia()
            except Exception as e:
                registro("presencia no disponible:", e)
                pres = None
            self.navegador = None
            if NAV is not None:  # en pruebas (LATIDO_DATOS) un puerto cualquiera, para no chocar
                self.navegador = NAV.Receptor(0 if os.environ.get("LATIDO_DATOS") else NAV.PUERTO)
                if self.navegador.error:
                    registro("navegador: no pude escuchar a la extensión:", self.navegador.error)
            self.enfoque = ENF.Enfoque(R.ENFOQUE, ec["normal"], ec["ventana"],
                                       ec["ignorar"], propio_pid=os.getpid(),
                                       pregunta_mirando=ec["preg_mirando"],
                                       pregunta_reunion=ec["preg_reunion"], presencia=pres,
                                       navegador=self.navegador)
            self.enfoque.al_contar = self._uso_tarea
            QTimer.singleShot(4000, self._revisar_enfoque)
            mide = QTimer(self.columna)
            mide.timeout.connect(self._medir_enfoque)
            mide.start(1000)

    def _sonido(self, nombre):
        if self.cfg.get("sonido", True):
            sonar(nombre)

    def _tecla(self):
        return self.atajos.texto("hablar") or tr("el atajo")

    # --- hablarle a Latido: Ctrl+J (mantener = walkie-talkie; tocar = corta solo al callarte)
    def _destino_voz(self):
        """Si hay una ventana con micrófono abierta, el atajo le habla a esa; si no, a Latido."""
        try:
            if self.plan is not None and self.plan.isVisible() and self.plan.modo != "pensando":
                return self.plan.mic2 if self.plan.modo == "propuesta" else self.plan.mic
        except RuntimeError:
            self.plan = None
        try:
            if isinstance(self.tarjeta, DialogoNueva) and self.tarjeta.isVisible():
                return self.tarjeta.mic
        except RuntimeError:
            pass
        return self.PTT

    def hablar(self, mantener=False):
        if self.voz is None:
            self._avisar(tr("La voz no está disponible: {motivo}", motivo=VOZ_ERROR or tr("sin módulo")), ROJO, "error")
            return
        if self.voz.ocupado():
            self.voz.parar()
            return
        destino = self._destino_voz()
        self._ptt_destino = destino
        if destino is self.PTT:
            pista = ", ".join(self.cfg.get("vocabulario", [])[:40] + [t["titulo"] for t in self.dia.tareas[-12:]])
            self.voz.empezar(self.PTT, silencio=1.6, maximo=90, pista=pista)
        else:
            destino.grabar()
        if mantener:
            self.voz.ajustar_silencio(90)  # mientras la tecla esté apretada, no corta solo
        registro("hablar ->", "latido" if destino is self.PTT else type(destino).__name__,
                 "| grabando:", self.voz.ocupado())

    def _atajo_soltado(self, nombre, segundos):
        registro("soltado", nombre, f"{segundos:.2f}s")
        if nombre != "hablar" or self.voz is None or not self.voz.ocupado():
            return
        if self.voz._destino is not self._ptt_destino:
            return
        if segundos < 0.45:  # fue un toque: sigue escuchando y corta cuando te callás
            self.voz.ajustar_silencio(1.6)
        else:  # la soltaste: listo, procesar
            self.voz.parar()

    def _voz_abriendo(self, destino):
        if destino is self.PTT:
            self.escucha = "abriendo"
            self._voz_cambio()

    def _voz_grabando(self, destino, on):
        if destino is self.PTT:
            self.escucha = "grabando" if on else ""
            self._voz_cambio()

    def _voz_procesando(self, destino, on):
        if destino is self.PTT:
            self.escucha = "procesando" if on else ""
            self._voz_cambio()

    def _voz_cambio(self):
        """La voz cambió de estado: Clawd lo muestra y el rótulo lo dice en palabras."""
        self.columna.reloj.start(0)
        self.rotulos.pedir(por_voz=bool(self.escucha))

    def _voz_nivel(self, v):
        if self.escucha == "grabando":
            self.nivel_voz = max(v, self.nivel_voz * 0.8)

    def _voz_fallo(self, destino, motivo, oi=""):
        registro("voz fallo:", motivo)
        if destino is self.PTT:
            self._avisar(tr("<b>{motivo}</b><br><span style='color:{color}'>Mantené {tecla} y decí, por "
                            "ejemplo: “revisar mails 20 minutos”, “terminé el informe”, "
                            "“resumen del día”, “qué tengo hoy”.</span>{oi}", motivo=motivo, color=TXT2,
                            tecla=self._tecla(), oi=oi), ROJO, "error")

    def _voz_texto(self, destino, txt):
        registro("oí:", repr(txt), "->", VOZ.interpretar_comando(txt)[0] if destino is self.PTT
                 else type(destino).__name__)
        if destino is self.PTT:
            self.ejecutar_comando(txt)

    def ejecutar_comando(self, txt):
        a, d = VOZ.interpretar_comando(txt)
        oi = tr("<br><span style='color:{color}; font-size:11px'>Oí: “{frase}”</span>", color=TXT3, frase=txt)
        dia = self.dia
        abrir = lambda t: (lambda: self.abrir_tarea(t, self._y_de(t)))  # noqa: E731
        if a == "resumen":
            self.abrir_resumen()
        elif a == "historial":
            self.abrir_enfoque("historial")
        elif a == "agenda":
            act = dia.activas()
            pla = [t for t in dia.visibles() if t["estado"] == "plan"]
            pau = [t for t in dia.tareas if t["estado"] == "pausa"]
            hechas = sum(1 for t in dia.tareas if t["estado"] == "hecha")
            ahora = time.time()
            filas = []
            if act:
                filas.append(tr("<b>En curso:</b> ") + ", ".join(
                    f"{esc(t['titulo'])} ({texto_resta(t['estimado'] * 60 - transcurrido(t, ahora))})"
                    for t in act))
            if pla:
                filas.append(tr("<b>Planificadas:</b> ") + ", ".join(
                    (f"{hora_plan(t)} " if hora_plan(t) else "") + esc(t["titulo"]) for t in pla[:6]))
            if pau:
                filas.append(tr("<b>En pausa:</b> ") + ", ".join(esc(t["titulo"]) for t in pau[:5]))
            filas.append(tr("<b>Hechas:</b> {hechas}", hechas=hechas))
            self._avisar("<br>".join(filas), AZUL, "listo")
        elif a == "planificar":
            self.abrir_plan()
            if d["texto"]:
                self.plan.texto.setPlainText(d["texto"])
                self.plan._armar()
            else:
                self._avisar(tr("<b>Contame tu día</b><br>Mantené {tecla} y hablá: horarios, cuánto le "
                                "querés dedicar a cada cosa y en qué orden.", tecla=self._tecla()), AZUL, "listo")
        elif a == "pausar_todo":
            n = len(dia.activas())
            self.pausar_todo()
            self._avisar(tr("<b>Pausé 1 tarea</b>{oi}", oi=oi) if n == 1 else
                         tr("<b>Pausé {cantidad} tareas</b>{oi}", cantidad=n, oi=oi), AMBAR, "listo")
        elif a in ("terminar", "pausar", "empezar"):
            pool = {"terminar": [t for t in dia.tareas if t["estado"] != "hecha"],
                    "pausar": dia.activas(),
                    "empezar": [t for t in dia.tareas if t["estado"] in ("plan", "pausa")]}[a]
            t = VOZ.buscar_tarea(d["nombre"], pool)
            if t is None and a == "empezar":  # no existe: es una tarea nueva que arranca ya
                # en inglés el verbo puede ser de varias palabras ("back to", "let's start"): se usa el de voz_en
                resto = re.sub(elegir(r"^\s*(?:ahora\s+)?\S+\s+(?:con\s+|a\s+)?",
                                      r"^\s*(?:now\s+)?" + VOZ.EN._EMPEZAR +
                                      r"\s+(?:working\s+on\s+|on\s+|with\s+)?(?:the\s+)?"), "", d["texto"],
                               flags=re.I)
                self._nueva_por_voz(*VOZ.interpretar_tarea(resto), empezar=True, oi=oi)
            elif t is None:
                cand = parecidas(d["nombre"], pool)
                hacer = {"terminar": self.terminar, "pausar": self.pausar,
                         "empezar": lambda x: self.empezar(x, avisar=True)}[a]
                extra = [(x["titulo"][:22], lambda x=x: hacer(x)) for x in cand]
                nombre = (d["nombre"] or "").strip()
                nombre = nombre[:1].upper() + nombre[1:]
                if not cand and nombre and not es_ruido(nombre):
                    if a == "terminar":
                        extra = [(tr("Anotarla como hecha"), lambda: self._crear_hecha(nombre))]
                    else:
                        extra = [(tr("Crear «{nombre}»", nombre=nombre[:20]),
                                  lambda: self._nueva_por_voz(nombre, None, None, False))]
                extra = extra or None
                self._avisar(tr("<b>No tengo una tarea así</b>") + (tr("<br>¿Era alguna de estas?") if cand else
                             tr("<br>Decí el nombre como aparece en la columna.")) + oi, ROJO, "error",
                             boton_extra=extra, segundos=20, ancho=330)
            elif a == "terminar":
                self.terminar(t, avisar=False)
                self._avisar(tr("<b>✓ Terminada: «{tarea}»</b><br>Te llevó {real} (estimaste {estimado}){oi}",
                                tarea=esc(t['titulo']), real=fmt_dur(transcurrido(t, time.time())),
                                estimado=fmt_dur(t['estimado'] * 60), oi=oi), VERDE, "listo",
                             boton_extra=(tr("Deshacer"), self._deshacer_de(t)))
            elif a == "pausar":
                self.pausar(t)
                self._avisar(tr("<b>❚❚ En pausa: «{tarea}»</b>{oi}", tarea=esc(t['titulo']), oi=oi), AMBAR, "listo",
                             abrir(t))
            else:
                self.empezar(t, avisar=True, oi=oi)
        elif a == "nueva":
            self._nueva_por_voz(d["titulo"], d["minutos"], d["hora"], d["empezar"], oi)
        else:
            self._voz_fallo(self.PTT, tr("No te entendí"), oi)

    def _nueva_por_voz(self, titulo, minutos, hora, empezar, oi=""):
        if not titulo or es_ruido(titulo):
            self._voz_fallo(self.PTT, tr("No te entendí"), oi)
            return
        fotos = [self._deshacer_de(x) for x in self.dia.activas()]
        t = self.dia.nueva(titulo, "", minutos or 30, empezar and not hora, hora=hora)
        pausadas = self._pausar_otras(t) if t["estado"] == "activa" else []
        self.columna.animar("salto" if t["estado"] == "activa" else "saludo")
        self.cambio()
        est = f"~{fmt_dur((minutos or 30) * 60)}"
        if t["estado"] == "activa":
            msg = tr("<b>▶ Nueva tarea en curso: «{tarea}»</b><br>{estimado}", tarea=esc(titulo), estimado=est)
            if pausadas:
                msg += tr(" · pausé {tareas}", tareas=", ".join(tr("«{tarea}»", tarea=esc(x['titulo']))
                                                                for x in pausadas[:2]))
        elif hora:
            msg = tr("<b>Planificada para las {hora}: «{tarea}»</b><br>{estimado}", hora=hora, tarea=esc(titulo),
                     estimado=est)
        else:
            msg = tr("<b>Anotada para después: «{tarea}»</b><br>{estimado}", tarea=esc(titulo), estimado=est)
        self._avisar(msg + tr("<br><span style='color:{color}'>Tocá para corregirla.</span>{oi}", color=TXT2, oi=oi),
                     t["color"], "listo", lambda: self.abrir_tarea(t, self._y_de(t)),
                     boton_extra=[(tr("Deshacer"), lambda: self._quitar(t))]
                     + ([(tr("Seguir con las dos"), lambda: [f() for f in fotos])] if pausadas else []))

    def _crear_hecha(self, titulo):
        t = self.dia.nueva(titulo, "", 30, False)
        self.terminar(t)

    def _quitar(self, t):
        """Deshacer una tarea recién creada, sin otro aviso."""
        if t in self.dia.tareas:
            self.dia.borrar(t)
            self.cambio()

    def _atajo(self, nombre):
        registro("atajo", nombre, "| voz:", self.voz.st if self.voz else "-",
                 self.voz.motivo if self.voz else VOZ_ERROR)
        if nombre == "hablar":
            self.hablar(mantener=True)
            return
        if self.voz is not None and self.voz.ocupado():  # mismo atajo otra vez: corta
            self.voz.parar()
            return
        if nombre == "dictar":
            t = self.tarjeta
            try:
                if isinstance(t, DialogoNueva) and t.isVisible():
                    t.mic.grabar()
                    return
            except RuntimeError:
                pass
            self.dialogo_nueva(False, con_voz=True)
        elif nombre == "planificar":
            self.abrir_plan(con_voz=True)

    def _avisar(self, html, color, sonido, al_tocar=None, boton_extra=None, segundos=12, ancho=290):
        self._sonido(sonido)
        vivas = []
        for b in self.burbujas:
            try:
                if b.isVisible():
                    vivas.append(b)
            except RuntimeError:
                pass
        b = Burbuja(self, html, color, al_tocar, segundos=segundos, boton_extra=boton_extra, ancho=ancho)
        sueltas = [x for x in vivas if not getattr(x, "fija", False)]
        if len(sueltas) >= 3:  # máximo 3 avisos a la vez: se va el más viejo (los fijos no cuentan)
            viejo = sueltas[0]
            vivas.remove(viejo)
            viejo.close()
        self.burbujas = vivas + [b]
        self._apilar()
        b.show()
        self.burbuja = b

    def _apilar(self):
        """El aviso más nuevo al lado de Clawd; los anteriores, arriba, sin pisarse."""
        g = (self.columna.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        bs = self.burbujas
        if not bs:
            return
        for b in bs:
            b.adjustSize()
        y = bs[-1].y()
        ys = [y]
        for b, siguiente in zip(reversed(bs[:-1]), reversed(bs[1:])):
            y = y - b.height() + Tarjeta.SOMBRA
            ys.append(y)
        ys.reverse()
        if ys[0] < g.top():  # no entran arriba: correr todo para abajo
            d = g.top() - ys[0]
            ys = [v + d for v in ys]
        for b, v in zip(bs, ys):
            b.move(b.x(), min(v, g.bottom() - b.height()))

    def _y_de(self, t):
        return next((cy for _, cy, _, x in self.columna.items if x is t), self.columna.height() / 2)

    def _avisos(self):
        ahora = time.time()
        hm = datetime.now().strftime("%H:%M")
        cambio = False
        for t in self.dia.tareas:
            if t["estado"] == "activa":
                est = t["estimado"] * 60
                if transcurrido(t, ahora) >= est and t.get("aviso_est") != t["estimado"]:
                    t["aviso_est"] = t["estimado"]
                    cambio = True
                    self._avisar(tr("<b>Se cumplió el tiempo de «{tarea}»</b><br>"
                                    "Estimaste {estimado}. ¿La terminás o le das más tiempo?",
                                    tarea=esc(t['titulo']), estimado=fmt_dur(est)),
                                 t["color"], "tiempo",
                                 lambda t=t: self.abrir_tarea(t, self._y_de(t)),
                                 boton_extra=[(tr("✓ Terminar"), lambda t=t: self.terminar(t)),
                                              ("+10 min", lambda t=t: self.extender(t, 10)),
                                              ("+30 min", lambda t=t: self.extender(t, 30))],
                                 segundos=45, ancho=320)
            elif t["estado"] == "plan":
                hp = hora_plan(t)
                clave = f"{t.get('dia_plan')} {hp}"
                if hp and hp <= hm and t.get("aviso_hora") != clave:
                    h, m = map(int, hp.split(":"))
                    atraso = (datetime.now() - datetime.now().replace(hour=h, minute=m)).seconds
                    t["aviso_hora"] = clave
                    cambio = True
                    if atraso <= 15 * 60:  # no avisar de golpe lo que ya pasó hace rato
                        self._avisar(tr("<b>Son las {hora}: te toca «{tarea}»</b>", hora=hp, tarea=esc(t['titulo'])),
                                     t["color"], "toca", lambda t=t: self.abrir_tarea(t, self._y_de(t)),
                                     boton_extra=[(tr("▶ Empezar"), lambda t=t: self.empezar(t, avisar=True)),
                                                  (tr("En 15 min"), lambda t=t: self.posponer(t, 15))],
                                     segundos=45)
        if cambio:
            self.dia.guardar()

    def _validar_posicion(self):
        x, b = self.cfg.get("x"), self.cfg.get("bottom")
        if x is None or b is None or QGuiApplication.screenAt(QPoint(int(x) + 30, int(b) - 60)) is None:
            g = QGuiApplication.primaryScreen().availableGeometry()
            w = TAMANOS.get(self.cfg.get("tamano"), TAMANOS["normal"])["W"]
            self.cfg["x"] = g.right() - w - 24
            self.cfg["ancho_col"] = w
            self.cfg["bottom"] = g.bottom() - 24
            guardar_cfg(self.cfg)

    def _medir_enfoque(self):
        if self.enfoque is None or not self.cfg["enfoque"]["activo"]:
            self.enfoque_estado = None
            return
        try:
            self.enfoque.muestrear()
            self.enfoque_estado = self.enfoque.estado()
            p = self.enfoque.pregunta
            if p is not None and p["id"] != self._pregunta_id:
                self._pregunta_id = p["id"]
                b = BurbujaPregunta(self, p)
                b.show()
                self._sonido("toca")
        except Exception as e:
            registro("enfoque fallo:", e)

    def responder_presencia(self, si):
        if self.enfoque is not None:
            self.enfoque.responder(si)
            registro("presencia respuesta:", si)

    def texto_enfoque(self):
        e = self.enfoque_estado
        if not e:
            return ""
        if e["finde"]:
            return tr("<b>Enfoque:</b> fin de semana, no mido nada<br>")
        if e["presencia"] == "ausente":
            return tr("<b>Enfoque:</b> ausente (no estás usando la compu)<br>")
        if e["pasivo"]:
            que = tr("en reunión") if e["presencia"] == "reunion" else tr("mirando o escuchando")
            return tr("<b>Enfoque:</b> {estado} · cuenta como foco<br>", estado=que)
        if e["base"] == "midiendo":
            h = self.enfoque.progreso_base() or 0
            return tr("<b>Midiendo tu semana:</b> {horas} h de {total}<br>", horas=coma(h, 0), total=ENF.BASE_HORAS)
        if not e["listo"]:
            return tr("<b>Enfoque:</b> midiendo… (necesito un par de minutos)<br>")
        col = color_enfoque(e["nivel"]).name()
        return tr("<b style='color:{color}'>{estado}</b> · {cambios} cambios/min (lo normal para vos: {normal})<br>",
                  color=col, estado=e['texto'], cambios=coma(e['cpm']), normal=coma(self.enfoque.normal))

    def guardar_enfoque_cfg(self):
        guardar_cfg(self.cfg)
        if self.enfoque is not None:
            ec = self.cfg["enfoque"]
            self.enfoque.configurar(ec["normal"], ec["ventana"], ec["ignorar"], ec["preg_mirando"],
                                    ec["preg_reunion"])
            self.enfoque_estado = self.enfoque.estado() if ec["activo"] else None
        self.columna.update()

    def abrir_enfoque(self, pagina="hoy", lunes=None):
        if self.enfoque is None:
            self._avisar(tr("El detector de enfoque no está disponible."), ROJO, "error")
            return
        try:
            if self.ventana_enfoque is not None and self.ventana_enfoque.isVisible():
                self.ventana_enfoque.ir(pagina, lunes)
                self.ventana_enfoque.raise_()
                self.ventana_enfoque.activateWindow()
                return
        except RuntimeError:
            pass
        v = PanelEnfoque(self, pagina)
        if lunes is not None:
            v.ir(pagina, lunes)
        v.adjustSize()
        g = (self.columna.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        v.move(g.center().x() - v.width() // 2, max(g.top(), g.center().y() - v.height() // 2))
        v.show()
        v.activateWindow()
        self.ventana_enfoque = v

    def _revisar_enfoque(self):
        """Cada minuto: cierre de la línea base, informe del lunes y contexto del planificador."""
        enf = self.enfoque
        if enf is None:
            return
        ec = self.cfg["enfoque"]
        hoy = date.today()
        lunes = ENF.lunes_de(hoy)
        try:
            normal = enf.revisar_base()
            if normal is not None:
                ec["normal"] = normal
                ec["ultimo_informe"] = lunes.isoformat()
                guardar_cfg(self.cfg)
                inf = enf.informe(lunes)
                enf.proponer_meta(inf, lunes + timedelta(days=7))
                self._escribir_informe(lunes)
                self.columna.animar("festejo")
                self._avisar(tr("<b>Tu semana de medición está lista</b><br>Tu normal: {cambios} "
                                "cambios por minuto. Ya se prenden los colores. Tocá para ver tu informe.",
                                cambios=coma(normal)),
                             VERDE, "listo", lambda: self.abrir_enfoque("semana", lunes))
                registro("línea base lista, normal", normal)
            previa = lunes - timedelta(days=7)
            if enf.base["estado"] != "midiendo" and ec.get("ultimo_informe") != previa.isoformat() \
                    and (ec.get("ultimo_informe") or "") < previa.isoformat():
                ec["ultimo_informe"] = previa.isoformat()
                guardar_cfg(self.cfg)
                inf = enf.informe(previa)
                if inf["horas_uso"] >= 3:
                    enf.cerrar_meta(previa, inf)
                    enf.proponer_meta(inf, lunes)
                    self._escribir_informe(previa)
                    self._avisar(tr("<b>Tu informe de la semana está listo</b><br>{resumen}<br>Tocá para verlo.",
                                    resumen=inf["texto"]), AZUL, "listo",
                                 lambda: self.abrir_enfoque("semana", previa))
            if self.planificador is not None and (not hasattr(self, "_ctx_t") or
                                                  time.time() - self._ctx_t > 1800):
                self._ctx_t = time.time()
                self.planificador.contexto = enf.contexto_planificador()
        except Exception as e:
            registro("revisar enfoque fallo:", e)

    def _escribir_informe(self, lunes):
        try:
            HIST.mkdir(exist_ok=True)
            (HIST / f"enfoque-{lunes.isoformat()}.md").write_text(
                self.enfoque.informe_md(self.enfoque.informe(lunes)), "utf-8")
        except Exception as e:
            registro("informe md fallo:", e)

    # --- actividad por tarea: en qué programas se fue el tiempo de cada una
    def _uso_tarea(self, ts, programa, dt, tipo):
        """Lo llama el detector por cada segundo que cuenta como uso (también los confirmados
        después, con su momento original): se suma a las tareas que corrían en ese momento."""
        ts_tareas = tareas_en(self.dia.tareas, ts)
        if not ts_tareas:
            return
        parte = dt / len(ts_tareas)  # dos tareas a la vez: mitad y mitad
        for t in ts_tareas:
            a = t.setdefault("apps", {})
            a[programa] = round(a.get(programa, 0) + parte, 1)
        if tipo == "activo" and len(ts_tareas) == 1:
            r = self.__dict__.setdefault("_recientes", [])
            r.append((ts, programa, dt, ts_tareas[0]["id"]))
            limite = time.time() - SEGUIS_MIN * 60 - 120
            while r and r[0][0] < limite:
                r.pop(0)

    def _revisar_seguis(self, ahora=None):
        """Si la tarea en curso tiene sus programas de siempre y hace SEGUIS_MIN minutos que estás
        en otros, pregunta si seguís con ella. Devuelve la tarea por la que preguntó (o None)."""
        if not self.cfg.get("preguntar_seguis", True) or self.enfoque is None:
            return None
        act = self.dia.activas()
        if len(act) != 1:
            return None
        t = act[0]
        ahora = time.time() if ahora is None else ahora
        if ahora - t.get("seguis_t", 0) < SEGUIS_PAUSA:
            return None
        desde = ahora - SEGUIS_MIN * 60
        if not any(a <= desde for a, b in t["segs"] if b is None):  # recién la (re)empezaste
            return None
        recientes = Counter()
        for ts, prog, dt, tid in getattr(self, "_recientes", []):
            if ts >= desde and tid == t["id"]:
                recientes[prog] += dt
        rec_tot = sum(recientes.values())
        if rec_tot < SEGUIS_MIN * 60 * 0.5:  # casi no usaste la compu: no hay de qué preguntar
            return None
        perfil = Counter(t.get("apps") or {})
        perfil.subtract(recientes)  # el perfil es lo de ANTES de estos minutos
        perfil = {p: s for p, s in perfil.items() if s > 0}
        p_tot = sum(perfil.values())
        if p_tot < SEGUIS_PERFIL:
            return None
        suyos = {p for p, s in perfil.items() if s / p_tot >= 0.1}
        suyos |= set(t.get("seguis_ok", []))
        ignorar = set(self.cfg["enfoque"].get("ignorar", []))
        dentro = sum(s for p, s in recientes.items() if p in suyos or p.split("#")[0] in ignorar)
        if dentro / rec_tot >= 0.2:
            return None
        t["seguis_t"] = ahora
        afuera = [p for p, s in recientes.most_common()
                  if p not in suyos and p.split("#")[0] not in ignorar and s >= rec_tot * 0.1][:2]
        de_siempre = [p for p, _ in Counter(perfil).most_common(2)]
        y = tr(" y ")
        self._avisar(tr(
            "<b>¿Seguís con «{tarea}»?</b><br>"
            "Hace {minutos} min que estás en {afuera}; en esta tarea solés usar {de_siempre}.",
            tarea=esc(t['titulo']), minutos=SEGUIS_MIN, afuera=esc(y.join(map(nombre_programa, afuera))),
            de_siempre=esc(y.join(map(nombre_programa, de_siempre)))),
            AZUL, "toca", segundos=60, ancho=330,
            boton_extra=[(tr("Sí, sigo"), lambda: self._seguis_si(t, afuera)),
                         (tr("❚❚  Pausarla"), lambda: self.pausar(t))])
        registro("¿seguís con…? preguntado")
        return t

    def _seguis_si(self, t, programas):
        """Esos programas también son parte de esta tarea: no vuelvo a preguntar por ellos."""
        ok = t.setdefault("seguis_ok", [])
        for p in programas:
            if p not in ok:
                ok.append(p)
        self.dia.guardar()

    def _cada_minuto(self):
        if self.enfoque is not None:
            self.enfoque.guardar()
            self._revisar_enfoque()
            try:
                self._revisar_seguis()
            except Exception as e:
                registro("seguís con fallo:", e)
        if self.dia.fecha != date.today():
            self._cerrar_tarjeta()  # guarda lo que estabas escribiendo antes de pasar al día nuevo
        if self.dia.revisar_fecha():
            self.columna.relayout()
        else:
            self.dia.guardar()

    def cambio(self):
        self.columna.relayout()
        if self.resumen is not None:
            try:
                self.resumen.refrescar()
            except RuntimeError:
                self.resumen = None

    # acciones sobre tareas
    def guardar(self):
        self.dia.guardar()
        self.columna.update()

    def nueva(self, titulo, desc, est, empezar):
        t = self.dia.nueva(titulo, desc, est, empezar)
        if empezar:
            self._pausar_otras(t)
            self.columna.animar("salto")
        self.cambio()

    def _pausar_otras(self, t):
        """Una tarea a la vez (cfg "una_a_la_vez", por defecto sí): pausa las demás en curso."""
        if not self.cfg.get("una_a_la_vez", True):
            return []
        otras = [x for x in self.dia.activas() if x is not t]
        for x in otras:
            self.dia.pausar(x)
        return otras

    def empezar(self, t, avisar=False, oi=""):
        fotos = [self._deshacer_de(x) for x in self.dia.activas() if x is not t]
        self.dia.empezar(t)
        otras = self._pausar_otras(t)
        self.columna.animar("salto")
        self.cambio()
        if otras and avisar is not None:
            nombres = ", ".join(tr("«{tarea}»", tarea=esc(x['titulo'])) for x in otras[:2])
            self._avisar(tr("<b>▶ En curso: «{tarea}»</b><br>Pausé {pausadas} para que vayas de a una.",
                            tarea=esc(t['titulo']), pausadas=nombres)
                         + oi, t["color"], "listo",
                         boton_extra=(tr("Seguir con las dos"), lambda: [f() for f in fotos]))
        elif avisar:
            self._avisar(tr("<b>▶ En curso: «{tarea}»</b>{oi}", tarea=esc(t['titulo']), oi=oi), t["color"], "listo",
                         lambda: self.abrir_tarea(t, self._y_de(t)))

    def extender(self, t, minutos):
        t["estimado"] = int(t["estimado"]) + minutos  # el aviso vuelve a sonar al nuevo tiempo
        self.dia.guardar()
        self.cambio()

    def posponer(self, t, minutos):
        nueva = (datetime.now() + timedelta(minutes=minutos)).strftime("%H:%M")
        t["hora"] = nueva
        t["dia_plan"] = self.dia.fecha.isoformat()
        t.pop("aviso_hora", None)
        self.dia.guardar()
        self.cambio()

    def pausar(self, t):
        self.dia.pausar(t)
        self.cambio()

    def _deshacer_de(self, t):
        """Foto de la tarea antes de tocarla: el botón Deshacer la deja como estaba."""
        foto, pos = copy.deepcopy(t), next((i for i, x in enumerate(self.dia.tareas) if x is t), None)

        def deshacer():
            actual = next((x for x in self.dia.tareas if x["id"] == foto["id"]), None)
            if actual is not None:
                actual.clear()
                actual.update(foto)
            else:
                self.dia.tareas.insert(pos if pos is not None else len(self.dia.tareas), foto)
            self.dia.guardar()
            self.cambio()
        return deshacer

    def terminar(self, t, avisar=True):
        deshacer = self._deshacer_de(t)
        self.dia.terminar(t)
        self.columna.animar("festejo")
        self.cambio()
        if avisar:
            self._avisar(tr("<b>✓ Terminada: «{tarea}»</b>", tarea=esc(t['titulo'])), VERDE, "listo",
                         boton_extra=(tr("Deshacer"), deshacer))

    def borrar(self, t):
        deshacer = self._deshacer_de(t)
        self.dia.borrar(t)
        self.cambio()
        self._avisar(tr("<b>Borrada: «{tarea}»</b>", tarea=esc(t['titulo'])), TXT3, "listo",
                     boton_extra=(tr("Deshacer"), deshacer))

    def pausar_todo(self):
        for t in self.dia.activas():
            self.dia.pausar(t)
        self.cambio()

    # ventanas
    def _cerrar_tarjeta(self):
        if self.tarjeta is not None:
            try:
                self.tarjeta.close()
            except RuntimeError:
                pass
            self.tarjeta = None

    def abrir_tarea(self, t, cy_local):
        self.rotulos.pedir(por_mouse=False, ya=True)
        self._cerrar_tarjeta()
        self.tarjeta = TarjetaTarea(self, t)
        self.tarjeta.ubicar_junto(self.columna, cy_local)
        self.tarjeta.show()

    def dialogo_nueva(self, planificar, con_voz=False):
        self._cerrar_tarjeta()
        self.tarjeta = DialogoNueva(self, planificar, con_voz)
        _, cy = self.columna.centro_corazon()
        self.tarjeta.ubicar_junto(self.columna, cy)
        self.tarjeta.show()
        self.tarjeta.activateWindow()

    def abrir_plan(self, con_voz=False):
        if self.plan is not None:
            try:
                self.plan.show()
                self.plan.raise_()
                self.plan.activateWindow()
                if con_voz:
                    (self.plan.mic2 if self.plan.modo == "propuesta" else self.plan.mic).grabar()
                return
            except RuntimeError:
                self.plan = None
        self._cerrar_tarjeta()
        self.plan = VentanaPlan(self)
        _, cy = self.columna.centro_corazon()
        self.plan.ubicar_junto(self.columna, cy - 120)
        self.plan.show()
        self.plan.activateWindow()
        self.plan.destroyed.connect(lambda *_: setattr(self, "plan", None))
        if con_voz:
            QTimer.singleShot(250, self.plan.mic.grabar)

    def abrir_resumen(self, fecha=None):
        if self.resumen is not None:
            try:
                self.resumen.fecha = fecha or date.today()
                self.resumen.refrescar()
                self.resumen.show()
                self.resumen.raise_()
                return
            except RuntimeError:
                self.resumen = None
        self.resumen = Resumen(self)
        if fecha:
            self.resumen.fecha = fecha
            self.resumen.refrescar()
        self.resumen.adjustSize()
        g = (self.columna.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.resumen.move(g.center().x() - self.resumen.width() // 2,
                          g.center().y() - self.resumen.height() // 2)
        self.resumen.show()
        self.resumen.destroyed.connect(lambda *_: setattr(self, "resumen", None))

    def menu_ocultas(self, pos):
        m = estilizar_menu(QMenu())
        for t in self.columna.ocultas:
            accion(m, f"{t['titulo']}   ·   {texto_estado(t)}",
                   lambda t=t: self.abrir_tarea(t, self.columna.height() / 3))
        m.exec(pos)

    def bienvenida(self):
        tecla = self.atajos.texto("hablar") or tr("el atajo")
        self._avisar(tr(
            "<b>Hola, soy Latido</b><br>Te ayudo a llevar tus tareas del día y a ver en qué se te va el tiempo."
            "<br><br><b>1.</b> Mantené <b>{tecla}</b> y decí, por ejemplo: <i>“revisar mails 20 minutos”</i>."
            "<br><b>2.</b> Cada círculo de la columna es una tarea: pasá el mouse para ver nombres y botones."
            "<br><b>3.</b> Tocá {a_quien} para el menú y el panel con tu día.", tecla=tecla,
            a_quien=nombre_personaje(self.cfg, True)),
            LATI, "listo", segundos=0, ancho=380,
            boton_extra=[(tr("Escribir una tarea"), lambda: self.dialogo_nueva(False)),
                         (tr("Cómo leer la columna"), self.mostrar_ayuda)])
        self.burbuja.al_cerrar = self._intro_vista

    def _intro_vista(self):
        self.cfg["intro_vista"] = True
        guardar_cfg(self.cfg)

    def mostrar_ayuda(self):
        try:
            if self.ayuda is not None and self.ayuda.isVisible():
                self.ayuda.raise_()
                return
        except (RuntimeError, AttributeError):
            pass
        self.ayuda = AyudaColumna(self)
        _, cy = self.columna.centro_corazon()
        self.ayuda.ubicar_junto(self.columna, cy - 120)
        self.ayuda.show()

    def mostrar_ayuda_texto(self):
        tecla = self.atajos.texto("hablar") or tr("el atajo")
        self._avisar(tr(
            "<b>Cómo leer Latido</b><br>"
            "• Cada círculo es una tarea. El número es <b>cuánto le queda</b> (con + si te pasaste).<br>"
            "• Borde punteado: planificada · anillo que se vacía: en curso · ❚❚: en pausa · "
            "rojo: te pasaste · aro ámbar: ya es su hora.<br>"
            "• {quien} toma el color de tu enfoque: verde enfocado, ámbar saltando, rojo muy disperso, "
            "gris si no estás. Con auriculares: reunión o video.<br>"
            "• Pasá el mouse por la columna para ver nombres y botones. Mantené {tecla} para hablarle.", tecla=tecla,
            quien=nombre_personaje(self.cfg)),
            AZUL, "listo", segundos=40, ancho=380)

    def mover_a(self, pantalla):
        g = pantalla.availableGeometry()
        self.cfg["x"] = g.right() - self.columna.W - 24
        self.cfg["bottom"] = g.bottom() - 24
        guardar_cfg(self.cfg)
        self.columna.relayout()

    def set_encima(self, on):
        self.cfg["encima"] = bool(on)
        guardar_cfg(self.cfg)
        self.columna.aplicar_flags()
        self.columna.relayout()

    def _no_pude_guardar(self, error):
        """Algo no se pudo escribir en disco: avisar, pero no más de una vez cada 10 minutos.
        Si pasa al arrancar (todavía no hay dónde mostrarlo), queda para cuando la columna exista."""
        if time.time() - self._aviso_disco_t < 600:
            return
        lleno = getattr(error, "errno", None) == 28
        texto = (tr("<b>No pude guardar tus tareas</b><br>El disco está lleno. Liberá espacio: "
                    "mientras tanto sigo andando, pero lo último puede no quedar guardado.") if lleno else
                 tr("<b>No pude guardar tus tareas</b><br>{motivo}<br>Sigo andando, pero lo último "
                    "puede no quedar guardado.", motivo=html.escape(str(error))))
        if not hasattr(self, "burbujas"):  # arrancando: se muestra con los demás avisos de inicio
            if texto not in AVISOS_INICIO:
                AVISOS_INICIO.append(texto)
            return
        try:
            self._avisar(texto, ROJO, "error", segundos=30, ancho=360)
            self._aviso_disco, self._aviso_disco_t = True, time.time()
        except Exception as e:
            registro("aviso de guardado falló:", e)

    def _alternar_personaje(self):
        pixelado = personaje(self.cfg) != "corazon"
        self.cfg["personaje"] = "corazon" if pixelado else PERSONAJE_DEF
        guardar_cfg(self.cfg)
        if not pixelado:
            self.columna.animar("festejo")
        self.columna.update()

    def _alternar_sonido(self):
        self.cfg["sonido"] = not self.cfg.get("sonido", True)
        guardar_cfg(self.cfg)
        if self.cfg["sonido"]:
            sonar("listo")

    def abrir_historial(self):
        self.dia.guardar()  # asegura que el .md de hoy esté al día
        HIST.mkdir(exist_ok=True)
        os.startfile(HIST)

    def _alternar_estilo(self):
        self.cfg["estilo"] = "actual" if RETRO else "90s"
        guardar_cfg(self.cfg)
        registro("estilo ->", self.cfg["estilo"])
        self.reiniciar()

    def reiniciar(self):
        """Cierra Latido y lo vuelve a abrir (el estilo se aplica al arrancar).
        Un proceso chiquito espera a que este termine (por el candado de instancia única) y lo relanza."""
        import subprocess
        try:
            # el ayudante es el mismo Latido con --relanzar: así anda igual instalado (Latido.exe)
            subprocess.Popen(R.comando_propio("--relanzar", str(os.getpid())), cwd=str(R.USUARIO),
                             creationflags=0x08000000)
        except Exception as e:
            registro("reinicio fallo:", e)
        self.salir()

    def salir(self):
        self.pausar_todo()  # al salir se frena el cronómetro de todo
        if self.enfoque is not None:
            self.enfoque.cerrar()
            if self.enfoque.presencia is not None:
                self.enfoque.presencia.senales.cerrar()
        if getattr(self, "navegador", None) is not None:
            self.navegador.cerrar()
        if self.voz is not None:
            self.voz.cerrar()
        self.app.quit()

    # menús
    def menu_corazon(self, pos):
        """Menú corto: lo que hacés todos los días. Los ajustes están en el panel."""
        m = estilizar_menu(QMenu())
        if self.voz is not None:
            f9 = self.atajos.texto("hablar")
            accion(m, tr("◉   Hablarle a Latido") + "\t" + (tr("{tecla} (mantené)", tecla=f9) if f9 else ""),
                   lambda: self.hablar())
        accion(m, tr("+   Nueva tarea") + "\t" + self.atajos.texto("dictar"), lambda: self.dialogo_nueva(False))
        accion(m, tr("☰   Planificar el día") + "\t" + self.atajos.texto("planificar"), self.abrir_plan)
        if self.dia.activas():
            accion(m, tr("❚❚  Pausar todo"), self.pausar_todo)
        m.addSeparator()
        accion(m, tr("◎   Abrir Latido  (hoy, semana, ajustes)"), lambda: self.abrir_enfoque("hoy"))
        accion(m, tr("?    Cómo leer Latido"), self.mostrar_ayuda)
        m.addSeparator()
        accion(m, tr("Salir"), self.salir)
        m.exec(pos)

    def menu_tarea(self, t, pos):
        m = estilizar_menu(QMenu())
        if t["estado"] == "activa":
            accion(m, tr("❚❚  Pausar"), lambda: self.pausar(t))
        else:
            accion(m, tr("▶︎  Reanudar") if t["segs"] else tr("▶︎  Empezar"), lambda: self.empezar(t))
        accion(m, tr("✓   Terminar"), lambda: self.terminar(t))
        m.addSeparator()
        y = next((cy for _, cy, _, x in self.columna.items if x is t), self.columna.height() / 2)
        accion(m, tr("Ver detalle"), lambda: self.abrir_tarea(t, y))
        m.exec(pos)


def crear_icono():
    marca = BASE / "icono.v4"  # v4: Lati, fondo transparente
    if R.CONGELADO or (ICONO.exists() and marca.exists()):
        return
    try:
        px = QPixmap(256, 256)
        px.fill(Qt.transparent)
        p = QPainter(px)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.Antialiasing, False)  # pixeles nítidos
        dibujar_lati(p, 128, 132, 13.5)
        p.end()
        px.save(str(ICONO), "ICO")
        marca.write_text("ok")
    except Exception:
        pass


def registro(*partes):
    """Anota en latido.log (con pythonw no hay consola donde ver errores)."""
    try:
        ruta = LOG
        if ruta.exists() and ruta.stat().st_size > 500_000:
            ruta.unlink()
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  " + " ".join(map(str, partes)) + "\n")
    except Exception:
        pass


def relanzar(pid):
    """Espera a que termine el Latido que pidió reiniciarse y abre uno nuevo."""
    import subprocess
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(h, 30000)
    subprocess.Popen(R.comando_propio(), cwd=str(R.USUARIO))


def main():
    if "--servidor" in sys.argv:  # instalado, el motor de voz es el mismo Latido.exe
        # proceso oculto: si algo falla, se cierra en silencio (Latido muestra "voz no disponible")
        try:
            if VOZ is not None:
                VOZ.servidor()
        except BaseException:
            pass
        os._exit(0)
    if "--relanzar" in sys.argv:
        try:
            relanzar(int(sys.argv[sys.argv.index("--relanzar") + 1]))
        except (ValueError, IndexError):
            pass
        return
    R.preparar()
    kernel32 = ctypes.windll.kernel32
    candado = "Local\\Latido_unica_instancia"
    if os.environ.get("LATIDO_DATOS"):  # pruebas: una instancia por carpeta, sin chocar con el Latido real
        import hashlib
        candado += "_" + hashlib.sha1(str(R.USUARIO).encode()).hexdigest()[:12]
    kernel32.CreateMutexW(None, False, candado)
    if kernel32.GetLastError() == 183:  # ya está abierta
        return
    import traceback
    sys.excepthook = lambda t, v, tb: registro("ERROR", "".join(traceback.format_exception(t, v, tb)))
    registro("inicio")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(QSS)
    app.setFont(QFont(FUENTE, 10))
    crear_icono()
    if ICONO.exists():
        app.setWindowIcon(QIcon(str(ICONO)))
    Control(app)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
