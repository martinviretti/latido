"""Presencia: cuando no tocás el mouse ni el teclado, ¿estás en una reunión, mirando algo o te fuiste?

Solo usa señales de Windows, todo local y sin cámara:
- pantalla bloqueada (OpenInputDesktop)
- micrófono / cámara en uso y qué programa los usa (registro de privacidad de Windows)
- pantalla completa o modo presentación (SHQueryUserNotificationState)
- qué programas están sonando y si están en mute (Core Audio, vía pycaw)
- qué reproducción de medios está en curso (sesiones de medios de Windows, vía winrt) — sin títulos
- si el programa de adelante está trabajando (CPU suya y de lo que lanzó, vía psutil): ej. Claude
  respondiendo o una compilación. Solo el número de CPU, nada del contenido.
Las señales caras se leen en un hilo aparte cada 5 s y solo cuando llevás un rato sin tocar nada.
"""
import asyncio
import ctypes
import os
import threading
import time
import winreg

from idioma import tr

user32 = ctypes.windll.user32
shell32 = ctypes.windll.shell32

ACTIVO, REUNION, MIRANDO, AUSENTE = "activo", "reunion", "mirando", "ausente"
PASIVOS = (REUNION, MIRANDO)
EN_LLAMADA = tr("en llamada")  # detalle de ACTIVO: usás la compu con una reunión en curso
# El detalle se muestra tal cual en la ventana, así que ya va traducido. No se guarda en disco:
# quien lo compare tiene que usar estas constantes, nunca el texto.
BLOQUEADA = tr("pantalla bloqueada")

INACTIVO = 120            # s sin tocar nada para dejar de ser "activo"
TOPE = 3 * 3600           # más de 3 h sin tocar nada: ausente sí o sí
ECO_SONIDO = 30           # un programa "suena" si sonó en los últimos 30 s (silencios del video)
MUSICA = {"spotify.exe", "applemusic.exe", "music.ui.exe", "tidal.exe", "deezer.exe",
          "amazon music.exe", "itunes.exe", "vlc.exe"}
_CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"
PROPIOS = {"python.exe", "pythonw.exe"}  # el mic de Latido (dictado) no es una reunión
MIC_ACTIVO = 10           # s entre lecturas del mic mientras usás la compu (solo registro, barato)
CPU_TRABAJANDO = 15.0     # % de un núcleo (programa + lo que lanzó) para decir "está trabajando"
LECTURAS_CPU = 2          # tantas lecturas seguidas por encima (~10 s) para creerle
ANTICIPO = 15             # s antes de INACTIVO en que ya empiezo a leer (para no perder el arranque)
# los navegadores siempre gastan algo de CPU (pestañas, publicidad): el video ya lo cubren
# el sonido y las sesiones de medios
SIN_CPU = {"msedge.exe", "chrome.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
           "arc.exe", "explorer.exe"}


def bloqueado():
    h = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not h:
        return True
    user32.CloseDesktop(h)
    return False


def pantalla_completa():
    st = ctypes.c_int()
    if shell32.SHQueryUserNotificationState(ctypes.byref(st)) != 0:
        return False
    return st.value in (2, 3, 4)  # ocupado (pantalla completa), juego D3D, modo presentación


def _en_uso(capacidad):
    """Programas que están usando el mic o la cámara AHORA (LastUsedTimeStop == 0)."""
    usando = set()

    def recorrer(ruta):
        try:
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta)
        except OSError:
            return
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(k, i)
            except OSError:
                break
            i += 1
            if sub == "NonPackaged":
                recorrer(ruta + "\\" + sub)
                continue
            try:
                kk = winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta + "\\" + sub)
                stop, _ = winreg.QueryValueEx(kk, "LastUsedTimeStop")
                inicio, _ = winreg.QueryValueEx(kk, "LastUsedTimeStart")
                if stop == 0 and inicio:
                    usando.add(sub.split("#")[-1].lower())
            except OSError:
                pass

    recorrer(_CONSENT + "\\" + capacidad)
    return usando


def _sonando():
    """{proceso: True} de los programas que emiten sonido (sin mute) en este instante."""
    from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
    res = set()
    for s in AudioUtilities.GetAllSessions():
        try:
            if not s.Process or s.SimpleAudioVolume.GetMute():
                continue
            m = s._ctl.QueryInterface(IAudioMeterInformation)
            if m.GetPeakValue() > 0.003:
                res.add(s.Process.name().lower())
        except Exception:
            pass
    return res


def _cpu_familia(proc, cache):
    """% de CPU (de un núcleo) del programa `proc` y todo lo que lanzó, desde la lectura anterior.
    `cache` guarda los procesos entre lecturas (psutil mide la diferencia). Sin Latido."""
    import psutil
    yo = os.getpid()
    hijos, raices = {}, []
    for p in psutil.process_iter(["name", "ppid"]):
        hijos.setdefault(p.info["ppid"], []).append(p)
        if (p.info["name"] or "").lower() == proc:
            raices.append(p)
    fam, pila = {}, list(raices)
    while pila:
        p = pila.pop()
        if p.pid in fam or p.pid == yo:
            continue
        fam[p.pid] = p
        pila.extend(hijos.get(p.pid, ()))
    total, nuevo = 0.0, {}
    for pid, p in fam.items():
        q = cache.get(pid, p)
        try:
            v = q.cpu_percent(None)
        except Exception:
            continue
        nuevo[pid] = q
        if pid in cache:  # la primera lectura de un proceso siempre da 0
            total += v
    cache.clear()
    cache.update(nuevo)
    return total


async def _medios_async():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as M
    mgr = await M.request_async()
    ses = mgr.get_sessions()
    res = set()
    for i in range(ses.size):
        x = ses.get_at(i)
        try:
            if x.get_playback_info().playback_status == 4:  # Playing
                res.add((x.source_app_user_model_id or "").lower())
        except Exception:
            pass
    return res


class Senales:
    """Lee las señales caras en un hilo, cada 5 s, solo mientras haga falta."""

    def __init__(self):
        self.ultimo_sonido = {}   # proceso -> último momento en que sonó
        self.mic = set()
        self.cam = set()
        self.medios = set()
        self.completa = False
        self.ok = {"audio": True, "medios": True, "cpu": True}
        self.cpu = {}             # proceso -> últimas lecturas de CPU (las más nuevas al final)
        self._cpu_cache, self._cpu_de = {}, None
        self._proc = None
        self._pedido = threading.Event()
        self._completo = False
        self._vivo = True
        self._loop = None
        threading.Thread(target=self._trabajar, daemon=True).start()

    def pedir(self, solo_mic=False, proc=None):
        """solo_mic=True: solo mic/cámara (registro), sin audio ni medios.
        proc: el programa de adelante, para medir si está trabajando."""
        if not solo_mic:
            self._completo = True
            self._proc = proc
        self._pedido.set()

    def cerrar(self):
        self._vivo = False
        self._pedido.set()

    def _trabajar(self):
        try:
            import comtypes
            comtypes.CoInitialize()
        except Exception:
            pass
        while self._vivo:
            self._pedido.wait()
            self._pedido.clear()
            if not self._vivo:
                break
            completo, self._completo = self._completo, False
            ahora = time.time()
            try:
                self.mic = _en_uso("microphone")
                self.cam = _en_uso("webcam")
            except Exception:
                pass
            if not completo:
                continue
            try:
                self.completa = pantalla_completa()
            except Exception:
                pass
            if self.ok["audio"]:
                try:
                    for p in _sonando():
                        self.ultimo_sonido[p] = ahora
                except Exception:
                    self.ok["audio"] = False
            if self.ok["medios"]:
                try:
                    if self._loop is None:
                        self._loop = asyncio.new_event_loop()
                    self.medios = self._loop.run_until_complete(
                        asyncio.wait_for(_medios_async(), 3))
                except Exception:
                    self.medios = set()
            proc = self._proc
            if self.ok["cpu"] and proc and proc not in SIN_CPU:
                try:
                    if proc != self._cpu_de:
                        self._cpu_cache, self._cpu_de = {}, proc
                        self.cpu = {}
                    v = _cpu_familia(proc, self._cpu_cache)
                    self.cpu[proc] = (self.cpu.get(proc, []) + [v])[-LECTURAS_CPU:]
                except ImportError:
                    self.ok["cpu"] = False
                except Exception:
                    pass

    def suena(self, proc, ahora):
        return proc is not None and ahora - self.ultimo_sonido.get(proc, 0) <= ECO_SONIDO

    def en_llamada(self):
        return bool((self.mic | self.cam) - PROPIOS)

    def trabaja(self, proc):
        """El programa (y lo que lanzó) viene gastando CPU en las últimas lecturas."""
        v = self.cpu.get(proc) or []
        return len(v) >= LECTURAS_CPU and min(v) >= CPU_TRABAJANDO


class Presencia:
    """Clasifica cada segundo en activo / reunion / mirando / ausente."""

    def __init__(self, senales=None):
        self.senales = senales if senales is not None else Senales()
        self._ultima_lectura = 0.0
        self._ultima_mic = 0.0

    def clasificar(self, inactivo, proc, ahora=None, bloq=None):
        """inactivo = s sin tocar nada; proc = programa adelante. Devuelve (estado, detalle).
        Activo con el mic o la cámara en uso (de otro programa) = escribís durante una llamada."""
        ahora = time.time() if ahora is None else ahora
        if inactivo < INACTIVO:
            if inactivo >= INACTIVO - ANTICIPO and ahora - self._ultima_lectura >= 5:
                self._ultima_lectura = ahora  # ya empiezo a medir, así al pasar los 2 min hay datos
                self.senales.pedir(proc=proc)
            elif ahora - self._ultima_mic >= MIC_ACTIVO:
                self._ultima_mic = ahora
                self.senales.pedir(solo_mic=True)
            return ACTIVO, (EN_LLAMADA if self.senales.en_llamada() else "")
        if bloq is None:
            try:
                bloq = bloqueado()
            except Exception:
                bloq = False
        if bloq:
            return AUSENTE, BLOQUEADA
        if inactivo >= TOPE:
            return AUSENTE, tr("más de 3 h sin tocar nada")
        if ahora - self._ultima_lectura >= 5:  # señales caras: cada 5 s, en otro hilo
            self._ultima_lectura = ahora
            self.senales.pedir(proc=proc)
        s = self.senales
        if s.en_llamada():
            return REUNION, tr("micrófono o cámara en uso")
        if proc and proc not in MUSICA and s.suena(proc, ahora):
            return MIRANDO, tr("sonando en {programa}", programa=proc)
        raiz = (proc or "").removesuffix(".exe")
        if raiz and proc not in MUSICA and any(raiz in m for m in s.medios):
            return MIRANDO, tr("reproduciendo en {programa}", programa=proc)  # cubre partes en silencio del video
        if s.completa:
            return MIRANDO, tr("pantalla completa")
        if proc and proc not in SIN_CPU and s.trabaja(proc):
            return MIRANDO, tr("programa trabajando ({programa})", programa=proc)  # ej. Claude respondiendo
        return AUSENTE, tr("sin señales")
