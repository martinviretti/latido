"""
Voz para Latido.

- Voz: graba del micrófono y lo pasa a texto con Whisper corriendo LOCAL
  (OpenVINO, en la NPU de la notebook; si no hay NPU, en la GPU o la CPU).
  El audio nunca sale de la PC.
- Planificador: convierte lo que contaste del día en tareas con horario y
  duración con el proveedor de IA que elijas en Ajustes (ia.py: Claude Code,
  API de Anthropic o compatible OpenAI / modelo local). Si no responde,
  arma una versión simple local para que nunca te quedes sin plan.
"""
import difflib
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

import ia as IA

import rutas as R
from idioma import INGLES, elegir, tr
import voz_en as EN  # la misma gramática, en inglés

BASE = R.APP
MODELOS = R.MODELOS
MODELO = "whisper-small-fp16-ov"
SR = 16000
# pista genérica para Whisper; las palabras propias de cada persona van en Ajustes → Vocabulario
VOCAB = elegir("Tareas del día de trabajo: daily, reunión, mails, informe, cliente, kick off, sprint, backlog.",
               "Work tasks for the day: standup, meeting, emails, report, client, kickoff, sprint, backlog.")
LENGUA = elegir("<|es|>", "<|en|>")  # Whisper escucha en el idioma de la interfaz
ALUCINACIONES = ("subtítulos realizados por", "subtitulos realizados por", "amara.org",
                 "gracias por ver", "suscríbete", "suscribete", "transcripción de", "www.",
                 "thanks for watching", "thank you for watching", "please subscribe", "subtitles by")
SIN_VENTANA = 0x08000000  # CREATE_NO_WINDOW: que no aparezca una consola
PRIORIDAD_BAJA = 0x00004000  # BELOW_NORMAL_PRIORITY_CLASS: la interfaz siempre primero


# ====================================================================== voz → texto
class Voz(QObject):
    estado = Signal(str)          # "cargando" | "listo" | "error"
    nivel = Signal(float)         # 0..1 mientras graba
    abriendo = Signal(object)     # (destino) apretaste: el micrófono se está abriendo
    grabando = Signal(object, bool)   # (destino, está grabando) True = ya escucha (bip)
    procesando = Signal(object, bool)
    texto = Signal(object, str)   # (destino, texto reconocido)
    fallo = Signal(object, str)   # (destino, motivo legible)
    _auto_parar = Signal()

    def __init__(self):
        super().__init__()
        self.st = "cargando"
        self.motivo = ""
        self.dispositivo = None
        self._cola = queue.Queue()
        self._stream = None
        self._mic = ""          # "" | "abriendo" | "grabando"
        self._pendiente = None
        self._gen_mic = 0
        self._lock = threading.RLock()
        self._destino = None
        self._buf = []
        self._habla = False
        self._ruido = None
        self._silencio = 0.0
        self._inicio = 0.0
        self._cfg = {}
        self._iniciado = False
        self._auto_parar.connect(self.parar)

    # --- motor de voz: corre en un PROCESO APARTE (voz.py --servidor).
    # OpenVINO no suelta el intérprete mientras carga/transcribe; en el mismo
    # proceso congelaba la interfaz decenas de segundos y la ventana desaparecía.
    # Ocupa ~0,9 a 1,4 GB: si no lo usás por DORMIR segundos se cierra ("dormida") y vuelve a cargar
    # apenas apretás para hablar, mientras todavía estás hablando (medido: 5,5 a 17 s con el caché
    # armado). Por eso 30 min: quien la usa seguido no lo nota. Config: "voz_dormir_min" (0 = nunca).
    DORMIR = 1800
    REVISAR = 20  # cada cuánto se fija si ya puede dormir

    def iniciar(self):
        if not self._iniciado:
            self._iniciado = True
            self._pend = {}
            self._n = 0
            self._proc = None
            self._uso = time.monotonic()
            threading.Thread(target=self._trabajador, daemon=True).start()

    def _lanzar(self, despertando=False):
        padre = ["--servidor", "--padre", str(os.getpid())]
        cmd = R.comando_propio(*padre) if R.CONGELADO else [sys.executable, str(BASE / "voz.py"), *padre]
        try:
            proc = subprocess.Popen(cmd, cwd=str(R.USUARIO), stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    creationflags=SIN_VENTANA | PRIORIDAD_BAJA)
        except Exception as e:
            motivo = tr("no pude arrancar el motor de voz: {error}", error=e)
            if despertando:
                self._falla_al_despertar(motivo)
            else:
                self._error(motivo)
            return False
        self._proc = proc
        threading.Thread(target=self._lector, args=(proc,), daemon=True).start()
        return True

    def _trabajador(self):
        try:  # precargar la librería de audio: así F9 no espera 1 s extra la primera vez
            __import__("sounddevice")
        except Exception:
            pass
        if not self._lanzar():
            return
        while True:
            try:
                item = self._cola.get(timeout=self.REVISAR)
            except queue.Empty:
                self._quizas_dormir()
                continue
            if self.st == "error":
                if item is not None:
                    self.fallo.emit(item[1], tr("La voz no está disponible: {motivo}", motivo=self.motivo))
                    self.procesando.emit(item[1], False)
                continue
            if self._proc is None:  # estaba dormida: despertarla
                self.st, self._uso = "despertando", time.monotonic()
                if not self._lanzar(despertando=True):
                    if item is not None:  # el audio que esperaba: que no quede "procesando" para siempre
                        self.fallo.emit(item[1], tr("La voz no está disponible: {motivo}", motivo=self.motivo))
                        self.procesando.emit(item[1], False)
                    continue
            if item is None:  # solo despertar (apretaste para hablar)
                continue
            audio, destino, pista = item
            self._uso = time.monotonic()
            self._n += 1
            self._pend[self._n] = destino
            cab = json.dumps({"id": self._n, "n": int(audio.size), "pista": pista}) + "\n"
            try:
                self._proc.stdin.write(cab.encode("utf-8"))
                self._proc.stdin.write(audio.astype(np.float32).tobytes())
                self._proc.stdin.flush()
            except Exception:
                # si el lector ya avisó (el motor mandó su error y se cerró), no se repite el aviso
                if self._pend.pop(self._n, None) is not None:
                    self.fallo.emit(destino, tr("El motor de voz se cerró. Reiniciá Latido."))
                    self.procesando.emit(destino, False)

    def _quizas_dormir(self):
        """Cierra el motor si hace rato que no se usa y no hay nada en curso."""
        proc = self._proc
        if (proc is None or self.st != "listo" or self._pend or self.ocupado()
                or time.monotonic() - self._uso < self.DORMIR):
            return
        self._proc, self.st = None, "dormida"
        try:
            proc.kill()
        except Exception:
            pass

    def _lector(self, proc):
        try:
            for linea in proc.stdout:
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue
                ev = d.get("ev")
                if ev == "listo":
                    self._uso = time.monotonic()  # el rato sin uso cuenta desde que está lista, no desde que empezó a cargar
                    self.st, self.dispositivo = "listo", d.get("dev")
                    self.estado.emit("listo")
                elif ev == "error":
                    if self.st == "despertando" and proc is self._proc:
                        self._falla_al_despertar(d.get("msg", "error"))  # se reintenta la próxima vez
                    else:
                        self._error(d.get("msg", "error"))
                elif ev in ("texto", "fallo"):
                    self._uso = time.monotonic()
                    destino = self._pend.pop(d.get("id"), None)
                    txt = d.get("txt", "")
                    if ev == "texto" and txt:
                        self.texto.emit(destino, txt)
                    elif ev == "texto":
                        self.fallo.emit(destino, tr("No entendí nada, probá de nuevo."))
                    else:
                        self.fallo.emit(destino, tr("Falló el reconocimiento: {motivo}", motivo=d.get("msg", "")))
                    self.procesando.emit(destino, False)
        except Exception:
            pass
        if proc is not self._proc:
            return  # lo cerramos a propósito (se durmió)
        if self.st != "error":
            self._error(tr("el motor de voz se cerró"))

    def _falla_al_despertar(self, motivo):
        """No pudo volver a cargar (p. ej. poca memoria): avisa y queda dormida, así el próximo
        intento reintenta. Si fuera un error definitivo, la voz quedaría muerta hasta reiniciar."""
        pend, self._pend = self._pend, {}
        self._proc, self.st, self.motivo = None, "dormida", motivo
        for _id, destino in pend.items():
            self.fallo.emit(destino, tr("La voz no está disponible: {motivo}", motivo=motivo))
            self.procesando.emit(destino, False)

    def _error(self, motivo):
        self.st, self.motivo = "error", motivo
        self.estado.emit("error")
        for _id, destino in list(getattr(self, "_pend", {}).items()):
            self.fallo.emit(destino, tr("La voz no está disponible: {motivo}", motivo=motivo))
            self.procesando.emit(destino, False)
        self._pend = {}

    def cerrar(self):
        p = getattr(self, "_proc", None)
        if p is not None:
            try:
                p.kill()
            except Exception:
                pass

    # --- grabación
    # Abrir el micrófono tarda ~0,7 s (driver). Se abre en otro hilo para no trabar la
    # ventana: `abriendo` sale al instante y `grabando(True)` (con el bip) cuando ya escucha.
    def ocupado(self):
        return self._mic != ""

    def empezar(self, destino, silencio=1.6, maximo=60, pista=""):
        """Empieza a grabar. Corta solo después de `silencio` segundos callado."""
        if self.st == "error":
            self.fallo.emit(destino, tr("La voz no está disponible: {motivo}", motivo=self.motivo))
            return
        if self.ocupado():
            self.cancelar()
        self._uso = time.monotonic()
        if self._iniciado and self._proc is None and self.st == "dormida":
            self._cola.put(None)  # que vaya cargando mientras hablás
        with self._lock:
            self._gen_mic += 1
            gen = self._gen_mic
            self._destino, self._buf = destino, []
            self._habla, self._ruido, self._silencio = False, None, 0.0
            self._inicio = time.monotonic()
            self._cfg = {"silencio": silencio, "maximo": maximo, "pista": pista}
            self._mic, self._pendiente = "abriendo", None
        self.abriendo.emit(destino)
        threading.Thread(target=self._abrir, args=(gen, destino), daemon=True).start()

    def _abrir(self, gen, destino):
        try:
            import sounddevice as sd
            s = sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=1600,
                               callback=self._callback)
            s.start()
        except Exception as e:
            with self._lock:
                if gen != self._gen_mic:
                    return
                self._mic = ""
            self.grabando.emit(destino, False)
            self.fallo.emit(destino, tr("No pude abrir el micrófono. Revisá Configuración › "
                                        "Privacidad › Micrófono (apps de escritorio). ({error})", error=e))
            return
        with self._lock:
            if gen != self._gen_mic:  # lo cancelaron mientras abría
                s.stop()
                s.close()
                return
            self._stream, self._mic = s, "grabando"
            self._inicio = time.monotonic()
            pendiente = self._pendiente
        self.grabando.emit(destino, True)
        if pendiente == "parar":  # soltaste la tecla antes de que abriera
            self._auto_parar.emit()

    def _callback(self, indata, frames, tinfo, status):
        if time.monotonic() - self._inicio < 0.45:
            return  # el "bip" de inicio: ni se graba ni cuenta como voz
        x = indata[:, 0].copy()
        self._buf.append(x)
        rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
        if self._ruido is None:
            self._ruido = rms
        elif not self._habla:
            self._ruido = 0.9 * self._ruido + 0.1 * rms
        umbral = max(0.012, self._ruido * 3.0)
        dt = frames / SR
        if rms > umbral:
            self._habla = True
            self._silencio = 0.0
        elif self._habla:
            self._silencio += dt
        self.nivel.emit(min(1.0, rms / 0.12))
        dur = time.monotonic() - self._inicio
        if (self._habla and self._silencio >= self._cfg["silencio"]) or dur >= self._cfg["maximo"]                 or (not self._habla and dur > 9):
            self._auto_parar.emit()

    def ajustar_silencio(self, segundos):
        """Cambia, mientras graba, cuánto silencio hace falta para cortar solo."""
        if self.ocupado():
            self._cfg["silencio"] = segundos

    def parar(self):
        """Corta la grabación y manda el audio a reconocer."""
        with self._lock:
            if self._mic == "abriendo":
                self._pendiente = "parar"
                return
            if self._stream is None:
                return
            destino, habla = self._destino, self._habla
            self._cerrar_stream()
        self.grabando.emit(destino, False)
        audio = np.concatenate(self._buf) if self._buf else np.zeros(0, np.float32)
        self._buf = []
        if not habla or audio.size < SR // 3:
            self.fallo.emit(destino, tr("No te escuché: esperá el bip y hablá."))
            return
        self.procesando.emit(destino, True)  # si el modelo aún carga, espera en la cola
        self._cola.put((audio, destino, self._cfg.get("pista", "")))

    def cancelar(self):
        with self._lock:
            if self._mic == "":
                return
            destino = self._destino
            self._gen_mic += 1
            if self._stream is not None:
                self._cerrar_stream()
            self._mic = ""
            self._buf = []
        self.grabando.emit(destino, False)

    def _cerrar_stream(self):
        s, self._stream = self._stream, None
        self._mic = ""
        try:
            s.stop()
            s.close()
        except Exception:
            pass


# ====================================================================== texto → tiempos
NUM = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
       "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15,
       "veinte": 20, "veinticinco": 25, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45,
       "cincuenta": 50, "noventa": 90}
_N = r"(\d+(?:[.,]5)?|" + "|".join(sorted(map(re.escape, NUM), key=len, reverse=True)) + r")"
_APROX = r"(?:(?:como|unos|unas|más o menos|mas o menos|aprox(?:imadamente)?|durante|por|de|en)\s+)*"


def _num(s):
    s = s.strip().lower()
    return NUM[s] if s in NUM else float(s.replace(",", "."))


def extraer_duracion(texto):
    """'informe trimestral como hora y media' -> (90, 'informe trimestral')."""
    if INGLES:
        return EN.extraer_duracion(texto)
    reglas = [
        (_APROX + r"(?:una\s+)?hora\s+y\s+media", lambda m: 90),
        (_APROX + _N + r"\s*(?:h|hs|horas?)\s+y\s+media", lambda m: _num(m.group(1)) * 60 + 30),
        (_APROX + r"un\s+par\s+de\s+horas", lambda m: 120),
        (_APROX + r"media\s+hora", lambda m: 30),
        (_APROX + r"(?:un\s+)?cuarto\s+de\s+hora", lambda m: 15),
        (_APROX + _N + r"\s*(?:h|hs|horas?)\b", lambda m: _num(m.group(1)) * 60),
        (_APROX + r"una\s+hora", lambda m: 60),
        (_APROX + _N + r"\s*(?:minutos?\b|mins?\b|')", lambda m: _num(m.group(1))),
    ]
    for patron, fn in reglas:
        m = re.search(r"(?<![\w:])" + patron, texto, re.I)
        if m:
            try:
                minutos = int(round(fn(m)))
            except (ValueError, KeyError):
                continue
            resto = (texto[:m.start()] + " " + texto[m.end():])
            return max(5, min(720, minutos)), re.sub(r"\s{2,}", " ", resto).strip(" ,.")
    return None, texto


def extraer_hora(texto):
    """'la daily a las nueve y media' -> ('09:30', 'la daily')."""
    if INGLES:
        return EN.extraer_hora(texto)
    horas = r"(\d{1,2}|" + "|".join(k for k in NUM if NUM[k] <= 12) + r")"
    m = re.search(r"\ba\s+las?\s+" + horas +
                  r"(?:\s*[:.]\s*(\d{2})|\s+y\s+(media|cuarto)|\s+(?:en\s+)?punto)?"
                  r"(?:\s*(?:hs|h|horas))?", texto, re.I)
    if not m:
        return None, texto
    try:
        h = int(_num(m.group(1)))
    except (ValueError, KeyError):
        return None, texto
    mi = int(m.group(2)) if m.group(2) else 30 if m.group(3) == "media" else 15 if m.group(3) else 0
    if h < 7:  # "a las 3" en un día de trabajo es a la tarde
        h += 12
    if not (0 <= h < 24 and 0 <= mi < 60):
        return None, texto
    resto = texto[:m.start()] + " " + texto[m.end():]
    return f"{h:02d}:{mi:02d}", re.sub(r"\s{2,}", " ", resto).strip(" ,.")


_RELLENO = re.compile(r"^(?:y\s+|e\s+|bueno\s*,?\s*|eh+\s*,?\s*|hoy\s+|después\s+|despues\s+|luego\s+|"
                      r"primero\s+|tengo\s+que\s+|tengo\s+|quiero\s+|voy\s+a\s+|necesito\s+|hay\s+que\s+|"
                      r"me\s+toca\s+|arranco\s+con\s+|empiezo\s+con\s+|a\s+la\s+(?:mañana|tarde)\s*,?\s*|"
                      r"meterle\s+(?:al?\s+)?|hacer\s+(?:el\s+|la\s+)?)", re.I)


def limpiar_titulo(s):
    if INGLES:
        return EN.limpiar_titulo(s)
    s = s.strip(" ,.;:¿?¡!")
    anterior = None
    while anterior != s:
        anterior = s
        s = _RELLENO.sub("", s).strip(" ,.")
    s = re.sub(r"^(?:el|la|los|las|un|una)\s+", "", s, flags=re.I)
    return (s[:1].upper() + s[1:]) if s else s


def interpretar_tarea(texto):
    """Una sola tarea dictada -> (titulo, minutos|None, hora|None)."""
    hora, resto = extraer_hora(texto)
    minutos, resto = extraer_duracion(resto)
    return limpiar_titulo(resto) or limpiar_titulo(texto), minutos, hora


def _redondear(dt, paso=5):
    dt = dt.replace(second=0, microsecond=0)
    return dt + timedelta(minutes=(-dt.minute) % paso)


def plan_local(texto, ahora=None):
    """Plan simple sin IA: corta por comas / 'después' / 'luego' y saca horas y duraciones."""
    ahora = ahora or datetime.now()
    partes = re.split(EN.CORTES if INGLES else
                      r"(?<!\d)[,;.\n]+|\b(?:y\s+)?(?:después|despues|luego|más tarde|mas tarde)\b"
                      r"|\by\s+(?=a\s+las?\b)", texto, flags=re.I)
    items = []  # [hora, minutos, titulo]
    for p in partes:
        p = (p or "").strip()
        if len(p) < 3:
            continue
        hora, p2 = extraer_hora(p)
        minutos, p2 = extraer_duracion(p2)
        titulo = limpiar_titulo(p2)
        if not titulo:  # "..., quince minutos": es la duración de la anterior
            if items and minutos and items[-1][1] is None:
                items[-1][1] = minutos
            if items and hora and items[-1][0] is None:
                items[-1][0] = hora
            continue
        items.append([hora, minutos, titulo])
    cursor = _redondear(ahora)
    tareas = []
    for hora, minutos, titulo in items:
        if hora:
            h, m = map(int, hora.split(":"))
            cursor = cursor.replace(hour=h, minute=m)
        minutos = minutos or 30
        tareas.append({"titulo": titulo[:60], "desc": "", "inicio": cursor.strftime("%H:%M"),
                       "minutos": minutos})
        cursor += timedelta(minutes=minutos)
    return {"tareas": tareas, "dia": "hoy",
            "nota": tr("Lo armé sin IA: revisá horarios y tiempos.")}


# ====================================================================== comandos de voz (F9)
def normalizar(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s:']", " ", s)).strip()


def buscar_tarea(nombre, tareas):
    """La tarea cuyo título más se parece a lo que dijiste (o None)."""
    n = normalizar(nombre)
    n = re.sub(r"^(?:con |de |el |la |los |las |lo |mi |una? )+", "", n)
    if INGLES:
        n = re.sub(r"^(?:with |on |the |a |an |my |to )+", "", n)
    if not n:
        return None
    vacias = {"de", "del", "la", "el", "los", "las", "con", "para", "por", "a", "al", "un", "una", "y",
              "o", "en", "mi", "lo", "que", "se", "su", "sus", "le"} | EN.VACIAS  # no cuentan
    pal = set(n.split()) - vacias
    mejor, puntaje = None, 0.0
    for t in tareas:
        tt = normalizar(t["titulo"])
        p = difflib.SequenceMatcher(None, n, tt).ratio()
        comunes = pal & (set(tt.split()) - vacias)
        if comunes:
            p = max(p, 0.45 + 0.5 * len(comunes) / max(len(pal), 1))
        if n in tt or tt in n:
            p = max(p, 0.9)
        if p > puntaje:
            mejor, puntaje = t, p
    return mejor if puntaje >= 0.55 else None


_NUEVA = re.compile(r"^(?:nueva tarea|tarea nueva|agrega(?:r|me)?|agregue|anota(?:r|me)?|anote|"
                    r"suma(?:r|me)?|sume|crea(?:r)?|tarea)\s*:?\s*")
_EMPEZAR = r"(?:empiezo|empezar|empeza|empece|arranco|arrancar|arranca|comienzo|comenzar|inicio|iniciar|" \
           r"retomo|retomar|reanudo|reanudar|sigo|seguir|vuelvo a)"
_PAUSAR = r"(?:pauso|pausar|pausa|pause|frena|freno|frenar|paro|parar|corto|cortar)"
_TERMINAR = r"(?:termine|terminar|termina|terminado|ya termine|listo|lista|finalice|finalizar|" \
            r"cierro|cerrar|complete|hecho|hecha)"


def interpretar_comando(texto):
    """Lo que dijiste -> (acción, datos). Todo local e instantáneo.
    Acciones: resumen, agenda, planificar(texto), pausar_todo, historial,
    empezar(nombre), pausar(nombre), terminar(nombre), nueva(titulo, minutos, hora, empezar)."""
    if INGLES:
        return EN.interpretar_comando(texto)
    n = normalizar(texto)
    if not n:
        return "nada", {}
    if re.search(r"\b(?:resumen|como vengo|como voy hoy|que hice|como me fue)\b", n):
        return "resumen", {}
    if re.search(r"\b(?:historial)\b", n):
        return "historial", {}
    if re.search(r"\b(?:que tengo|que me queda|que sigue|que hay|mi agenda|lo que tengo|pendientes)\b", n):
        return "agenda", {}
    if re.search(r"\b(?:planific\w*|organiz\w* (?:el|mi) dia|arm\w* (?:el|mi) dia|plan del dia)\b", n):
        resto = re.sub(r"^.*?\b(?:planific\w*|organiz\w*|arm\w*)\s+(?:el|mi)?\s*dia\b\s*:?\s*", "", n)
        return "planificar", {"texto": texto if len(resto.split()) >= 4 else ""}
    if re.search(_PAUSAR + r"\s+(?:todo|todas|todas las tareas)\b", n):
        return "pausar_todo", {}
    m = re.match(r"^(?:ya\s+)?" + _TERMINAR + r"\s+(?:con\s+)?(.+)$", n)
    if m:
        return "terminar", {"nombre": m.group(1)}
    m = re.match(r"^(.+?)\s+(?:esta\s+)?(?:terminad[ao]|lista|listo|hecha|hecho)$", n)
    if m:
        return "terminar", {"nombre": m.group(1)}
    m = re.match(r"^" + _PAUSAR + r"\s+(?:con\s+)?(.+)$", n)
    if m:
        return "pausar", {"nombre": m.group(1)}
    m = re.match(r"^(?:ahora\s+)?" + _EMPEZAR + r"\s+(?:con\s+)?(.+)$", n)
    if m:
        return "empezar", {"nombre": m.group(1), "texto": texto}
    # por defecto: tarea nueva (en el texto original, para conservar mayúsculas y tildes)
    despues = bool(re.search(r"\b(?:para despues|mas tarde|luego|planificad\w*|manana)\b", n))
    _, minutos, hora = interpretar_tarea(texto)  # tiempo y hora, de la frase entera
    # "…una tarea de 30 minutos que se llame Atención 2" -> el nombre es lo que sigue
    m = re.search(r"\b(?:que se llame|que se llama|se llama|llamada|llamado|que diga|"
                  r"con el nombre(?: de)?|de nombre|titulada|titulado|con el t[ií]tulo)\s+(.+)$",
                  texto, re.I)
    t = m.group(1) if m else texto
    t = re.sub(r"^\s*(?:quiero|quisiera|necesito|tengo que|voy a|hay que)?\s*"
               r"(?:realizar|hacer|crear|agregar|anotar|sumar|empezar|arrancar)?\s*"
               r"(?:una\s+)?(?:nueva\s+tarea|tarea\s+nueva|tarea)?\b\s*:?\s*", "", t, flags=re.I)
    t = re.sub(r"^\s*(?:nueva tarea|tarea nueva|agreg\w*|anot\w*|sum\w*|cre\w*|tarea)\b\s*:?\s*", "",
               t, flags=re.I)
    t = re.sub(r"\b(?:ahora mismo|ya mismo|ahora|ya)\b\s*,?", "", t, flags=re.I)
    titulo, _m, _h = interpretar_tarea(t)
    titulo = re.sub(r"\s*\b(?:para después|para despues|más tarde|mas tarde)\b", "", titulo,
                    flags=re.I)
    titulo = re.sub(r"^(?:de|que|poco|para)\s+", "", titulo.strip(" ,.;"), flags=re.I).strip(" ,.;")
    titulo = (titulo[:1].upper() + titulo[1:]) if titulo else titulo
    return "nueva", {"titulo": titulo, "minutos": minutos, "hora": hora,
                     "empezar": not (despues or hora)}


# ====================================================================== planificador (IA)
SISTEMA = """Sos el planificador de Latido, una app de tareas. El usuario te cuenta hablando (transcripto \
automáticamente: puede tener errores de transcripción) qué quiere hacer. Devolvés su plan del día.
Reglas:
- No hagas preguntas. Si falta un dato, suponé algo razonable y contalo en "nota".
- Ahora es {ahora}. Si planifica hoy, nada empieza antes de las {desde}. Si ya es tarde (después de las \
19) o habla de mañana, planificá para mañana ("dia": "manana") empezando 09:00 salvo que diga otra hora.
- Respetá exactamente los horarios, el orden y las duraciones que dijo. Si no dijo duración, estimá una \
realista para esa tarea.
- Sin superposiciones, salvo que pida hacer cosas a la vez.
- No agregues tareas que no mencionó (nada de almuerzo, pausas ni buffers) salvo que lo pida.
- Si no dice otra cosa, la jornada termina a las 18:00.
- "titulo": corto (máx. 6 palabras), en español, con mayúscula inicial. Corregí errores obvios de \
transcripción (ej. "ka pe i" -> "KPI").
- "desc": detalle que haya dicho de esa tarea, o "" si no dijo nada.
- Tareas pendientes que ya tiene cargadas: {pendientes}. Si menciona una de esas, devolvela con su \
"id" y su título; si no la menciona, no la incluyas.
Respondé SOLO con un objeto JSON, sin markdown ni texto alrededor:
{{"dia": "hoy", "tareas": [{{"id": "", "titulo": "...", "desc": "", "inicio": "HH:MM", \
"minutos": 30}}], "nota": "una frase corta, hablándole al usuario de vos (rioplatense), con lo que \
supusiste; si planificaste para mañana, decilo"}}"""


def _validar(d):
    if not isinstance(d, dict) or not isinstance(d.get("tareas"), list):
        raise ValueError("respuesta sin tareas")
    out = []
    for t in d["tareas"]:
        if not isinstance(t, dict) or not str(t.get("titulo", "")).strip():
            continue
        ini = str(t.get("inicio", "")).strip()
        m = re.match(r"^(\d{1,2}):(\d{2})$", ini)
        ini = f"{int(m.group(1)):02d}:{m.group(2)}" if m and int(m.group(1)) < 24 else ""
        try:
            mins = int(round(float(t.get("minutos", 30))))
        except (TypeError, ValueError):
            mins = 30
        out.append({"id": str(t.get("id") or ""), "titulo": str(t["titulo"]).strip()[:80],
                    "desc": str(t.get("desc") or "").strip(), "inicio": ini,
                    "minutos": max(5, min(720, mins))})
    dia = "manana" if str(d.get("dia", "")).lower().startswith("ma") else "hoy"
    return {"tareas": out, "dia": dia, "nota": str(d.get("nota") or "").strip()}


class Planificador(QObject):
    """Arma el plan con el proveedor de IA elegido (ia.py); si falla, el plan local."""
    listo = Signal(object)  # dict: tareas, dia, nota, origen (id del proveedor | "local"), proveedor, error

    def __init__(self):
        super().__init__()
        self._prov = None
        self._gen = 0
        self.cfg_ia = None    # cfg["ia"]: lo pone Latido y lo cambia Ajustes
        self.contexto = ""    # mejores horas de foco, según el detector de enfoque

    def nombre(self, corto=True):
        return IA.nombre(self.cfg_ia, corto)

    def pedir(self, texto, pendientes=(), plan_actual=None):
        """Lanza el pedido en segundo plano; el resultado llega por `listo`."""
        self._gen += 1
        threading.Thread(target=self._correr, args=(self._gen, texto, list(pendientes), plan_actual),
                         daemon=True).start()

    def cancelar(self):
        self._gen += 1
        p, self._prov = self._prov, None
        if p is not None:
            p.cancelar()

    def _correr(self, gen, texto, pendientes, plan_actual):
        ahora = datetime.now()
        nombre = self.nombre()
        try:
            prov = self._prov = IA.crear(self.cfg_ia)
            sistema, msg = self.armar_pedido(texto, pendientes, plan_actual, ahora)
            res = _validar(IA.extraer_json(prov.generar(sistema, msg)))
            res["origen"] = prov.id
        except Exception as e:
            if gen != self._gen:
                return  # lo cancelaron
            if plan_actual is None:
                res = plan_local(texto, ahora)
            else:  # una corrección no la puedo aplicar sin IA: queda el plan como estaba
                res = {"tareas": plan_actual["tareas"], "dia": plan_actual.get("dia", "hoy"),
                       "nota": ""}
            res["origen"] = "local"
            res["error"] = str(e) or type(e).__name__
        finally:
            if gen == self._gen:
                self._prov = None
        res["proveedor"] = nombre
        if gen == self._gen:
            self.listo.emit(res)

    def armar_pedido(self, texto, pendientes, plan_actual, ahora):
        """(sistema, mensaje): lo mismo para cualquier proveedor."""
        if INGLES:
            return EN.armar_pedido(self.contexto, texto, pendientes, plan_actual, ahora,
                                   _redondear(ahora).strftime("%H:%M"))
        dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        pend = "; ".join(json.dumps({"id": p["id"], "titulo": p["titulo"], "minutos": p["estimado"]},
                                    ensure_ascii=False) for p in pendientes) or "ninguna"  # comillas seguras
        sistema = SISTEMA.format(ahora=f"{dias[ahora.weekday()]} {ahora:%d/%m/%Y %H:%M}",
                                 desde=_redondear(ahora).strftime("%H:%M"), pendientes=pend)
        if self.contexto:
            sistema += "\n- " + self.contexto
        if plan_actual is None:
            msg = f"Lo que me contó el usuario:\n{texto}"
        else:
            msg = (f"Plan actual (JSON):\n{json.dumps(plan_actual, ensure_ascii=False)}\n\n"
                   f"Cambio que pide el usuario:\n{texto}\n\n"
                   "Devolvé el plan COMPLETO ya corregido, con el mismo formato.")
        return sistema, msg


# ====================================================================== proceso del motor de voz
class _Motor:
    def __init__(self):
        self.pipe = self.dev = None
        self.sin_pista = False

    def cargar(self):
        import openvino_genai as og
        ruta = MODELOS / MODELO
        if not ruta.exists():
            raise RuntimeError(tr("falta el modelo de voz en la carpeta 'modelos'"))
        ultimo = None
        for dev in ("NPU", "GPU", "CPU"):
            try:
                pipe = og.WhisperPipeline(str(ruta), dev, CACHE_DIR=str(R.CACHE_MODELOS))
                pipe.generate(np.zeros(SR // 2, np.float32).tolist(),
                              language=LENGUA, task="transcribe")  # calentar
                self.pipe, self.dev = pipe, dev
                return
            except Exception as e:  # probar el siguiente dispositivo
                ultimo = e
        raise RuntimeError(tr("no pude cargar Whisper: {error}", error=ultimo))

    def transcribir(self, audio, pista):
        pico = float(np.abs(audio).max()) if audio.size else 0
        if pico < 0.003:  # silencio total (o micrófono muteado): Whisper inventaría palabras sueltas
            return ""
        if 0 < pico < 0.5:  # micrófono bajito: normalizar ayuda a Whisper
            audio = audio * (0.9 / pico)
        datos = audio.astype(np.float32).tolist()
        r = None
        if not self.sin_pista:
            try:  # la pista de vocabulario ayuda, pero la NPU no siempre la soporta
                r = self.pipe.generate(datos, language=LENGUA, task="transcribe",
                                       initial_prompt=(VOCAB + " " + pista).strip())
            except Exception:
                self.sin_pista = True
        if r is None:
            r = self.pipe.generate(datos, language=LENGUA, task="transcribe")
        txt = (r.texts[0] if getattr(r, "texts", None) else str(r)).strip()
        if any(a in txt.lower() for a in ALUCINACIONES):
            return ""
        if re.fullmatch(r"[\W_]*(?:(?:bip|beep|pip|bit)[\W_]*)+", txt.lower()):
            return ""  # solo se oyó el bip de inicio
        return txt.strip(" .…") if len(txt) < 80 else txt


def _vigilar_padre():
    """Si Latido se cierra (aunque sea de golpe), este proceso se cierra solo."""
    if "--padre" not in sys.argv:
        return
    try:
        pid = int(sys.argv[sys.argv.index("--padre") + 1])
    except (ValueError, IndexError):
        return
    import ctypes
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        os._exit(0)  # Latido ya no existe

    def esperar():
        k32.WaitForSingleObject(h, 0xFFFFFFFF)
        os._exit(0)
    threading.Thread(target=esperar, daemon=True).start()


def servidor():
    """Protocolo por pipes: entra una línea JSON {id, n, pista} + n float32;
    sale una línea JSON por evento (listo / error / texto / fallo)."""
    _vigilar_padre()
    proto = os.fdopen(os.dup(1), "wb", buffering=0)
    try:
        os.dup2(2, 1)  # lo que impriman las librerías no ensucia el protocolo
    except OSError:
        pass
    entrada = os.fdopen(0, "rb")

    def enviar(d):
        proto.write((json.dumps(d, ensure_ascii=False) + "\n").encode("utf-8"))

    m = _Motor()
    try:
        m.cargar()
        enviar({"ev": "listo", "dev": m.dev})
    except Exception as e:
        enviar({"ev": "error", "msg": str(e)})
        return
    while True:
        linea = entrada.readline()
        if not linea:
            return  # Latido se cerró
        try:
            h = json.loads(linea)
            audio = np.frombuffer(entrada.read(int(h["n"]) * 4), np.float32)
        except Exception:
            return
        try:
            enviar({"ev": "texto", "id": h["id"], "txt": m.transcribir(audio, h.get("pista", ""))})
        except Exception as e:
            enviar({"ev": "fallo", "id": h["id"], "msg": str(e)})


if __name__ == "__main__" and "--servidor" in sys.argv:
    servidor()
