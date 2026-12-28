"""Enfoque: cuánto estás saltando entre programas, por hora de uso.

Solo mira QUÉ programa está en primer plano (ej. "excel.exe"), nunca el contenido de la
pantalla ni los títulos. Cuando no tocás nada, `presencia` decide si estás en una reunión,
mirando algo o ausente. Al disco van cantidades por minuto y minutos por programa, en tu PC.

Tipos de tiempo: activo (mouse/teclado), reunión, mirando, sin confirmar, ausente (no se guarda).
Solo se mide de lunes a viernes.

Programa abierto pero sin usar: los segundos en que hace rato que no tocás nada quedan "en duda";
si volvés a tocar algo, cuentan; si resulta que te fuiste, se descartan; si había video, una
reunión o el programa trabajando, pasan a ese tipo.
Navegador: si está la extensión (navegador.py), el tiempo va a "Edge · Video", "Edge · Trabajo"...
"""
import ctypes
import ctypes.wintypes as W
import json
import os
import time
import uuid
from collections import Counter, deque
from datetime import date, datetime, timedelta
from pathlib import Path

import presencia as P
from idioma import INGLES, elegir, tr

try:
    import navegador as N
except Exception:  # sin el módulo, el navegador cuenta como un solo programa
    N = None

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetForegroundWindow.restype = W.HWND
kernel32.OpenProcess.restype = W.HANDLE
kernel32.GetTickCount.restype = W.DWORD


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]


CLASES_SISTEMA = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW",
                  "TaskSwitcherWnd", "MultitaskingViewFrame", "XamlExplorerHostIslandWindow",
                  "ForegroundStaging", "TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow"}
PROCESOS_SISTEMA = {"lockapp.exe", "searchhost.exe", "searchapp.exe", "startmenuexperiencehost.exe",
                    "shellexperiencehost.exe", "textinputhost.exe", "logonui.exe",
                    "shellhost.exe", "screenclippinghost.exe"}
REMOTOS = {"mstsc.exe", "wfica32.exe", "cdviewer.exe", "msrdc.exe", "vmconnect.exe",
           "vmware-view.exe", "anydesk.exe", "teamviewer.exe"}

NOMBRES = {"ms-teams.exe": "Teams", "teams.exe": "Teams", "olk.exe": "Outlook",
           "outlook.exe": "Outlook", "chrome.exe": "Chrome", "msedge.exe": "Edge",
           "firefox.exe": "Firefox", "powerpnt.exe": "PowerPoint", "excel.exe": "Excel",
           "winword.exe": "Word", "onenote.exe": "OneNote", "code.exe": "VS Code",
           "explorer.exe": tr("Explorador"), "claude.exe": "Claude", "windowsterminal.exe": "Terminal",
           "powershell.exe": "PowerShell", "pwsh.exe": "PowerShell", "pbidesktop.exe": "Power BI",
           "acrobat.exe": "Acrobat", "acrord32.exe": "Acrobat", "slack.exe": "Slack",
           "notepad.exe": tr("Bloc de notas"), "notepad++.exe": "Notepad++", "zoom.exe": "Zoom",
           "msaccess.exe": "Access", "visio.exe": "Visio", "mspub.exe": "Publisher",
           "snippingtool.exe": tr("Recortes"), "whatsapp.exe": "WhatsApp", "spotify.exe": "Spotify",
           "mstsc.exe": tr("Escritorio remoto"), "wfica32.exe": "Citrix"}

# tipo de trabajo por programa (lo no listado va a "otros"); las reuniones salen de presencia
TIPOS = {
    "produccion": {"excel.exe", "winword.exe", "powerpnt.exe", "onenote.exe", "code.exe",
                   "pbidesktop.exe", "acrobat.exe", "acrord32.exe", "notepad.exe", "notepad++.exe",
                   "msaccess.exe", "visio.exe", "mspub.exe", "windowsterminal.exe", "powershell.exe",
                   "pwsh.exe", "claude.exe", "cursor.exe", "devenv.exe", "pycharm64.exe", "idea64.exe",
                   "ssms.exe", "figma.exe", "obsidian.exe", "notion.exe", "drawio.exe"},
    "comunicacion": {"ms-teams.exe", "teams.exe", "olk.exe", "outlook.exe", "slack.exe",
                     "whatsapp.exe", "zoom.exe", "telegram.exe", "webex.exe", "discord.exe"},
    "navegacion": {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
                   "vivaldi.exe", "arc.exe"},
}
# id del tipo (se guarda y se compara) -> nombre para mostrar
NOMBRE_TIPO_TRABAJO = {"produccion": tr("Producción"), "comunicacion": tr("Comunicación"),
                       "reunion": tr("Reuniones"), "navegacion": tr("Navegación"), "otros": tr("Otros")}


def base(proc):
    """"msedge.exe#video" -> "msedge.exe" (el navegador con la categoría del sitio)."""
    return proc.split("#", 1)[0] if proc else proc


def categoria_de(proc):
    return proc.split("#", 1)[1] if proc and "#" in proc else None


def tipo_de(proc):
    cat = categoria_de(proc)
    if cat and N is not None and cat in N.CATEGORIAS:
        return N.CATEGORIAS[cat][1]
    proc = base(proc)
    for tipo, procs in TIPOS.items():
        if proc in procs:
            return tipo
    return "otros"


def _norm_app(v):
    """apps[proc] = [segundos de uso, veces que saltaste a él, segundos en reunión]."""
    v = list(v or [])
    return (v + [0, 0, 0])[:3]


PRESETS = [(tr("Pocas ventanas"), 1.2, tr("Programar, escribir, analizar datos")),
           (tr("Intermedio"), 2.0, tr("Trabajo de oficina típico")),
           (tr("Muchas ventanas"), 3.5, tr("Soporte, coordinación, consultoría"))]

PERMANENCIA = 2.0     # s que un programa tiene que quedar adelante para contar como cambio
MIN_DATOS = 120       # s de uso en la ventana para opinar
DUDA = 15            # s sin tocar nada a partir de los cuales el tiempo queda "en duda"
GRACIA = 180          # s después de que termina el video sin tocar nada: si no volvés, te fuiste
BASE_HORAS = 25       # horas de uso (lunes a viernes) para cerrar la línea base
JORNADA = 7           # horas de uso que cuentan como "un día" para promedios por día
BLOQUE_MIN = 20       # minutos mínimos de un bloque de foco
RETENER_DIAS = 84     # 12 semanas
DIAS = elegir(["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"],
              ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
DIAS_C = elegir(["lun", "mar", "mié", "jue", "vie"], ["Mon", "Tue", "Wed", "Thu", "Fri"])
FECHA_C = elegir("%d/%m", "%m/%d")  # día y mes, en el orden de cada idioma

# minuto: [cambios, activo, reunion, mirando, sin_confirmar]  (segundos, salvo cambios)
I_ACT, I_REU, I_MIR, I_SC = 1, 2, 3, 4
IDX = {P.ACTIVO: I_ACT, P.REUNION: I_REU, P.MIRANDO: I_MIR, "sin_confirmar": I_SC}


def nombre_lindo(proc):
    if not proc:
        return "—"
    cat = categoria_de(proc)
    proc = base(proc)
    nombre = NOMBRES.get(proc) or proc.removesuffix(".exe").replace("_", " ").capitalize()
    if cat and N is not None and cat in N.CATEGORIAS:
        return f"{nombre} · {N.CATEGORIAS[cat][0]}"
    return nombre


RUTAS = {}             # proceso -> ruta de su .exe, solo para mostrar el logo (queda en tu PC)
_RUTAS_CAMBIO = [False]


def primer_plano():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, None
    clase = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, clase, 256)
    if clase.value in CLASES_SISTEMA:
        return None, None
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return None, pid.value
    try:
        ruta = ctypes.create_unicode_buffer(1024)
        tam = W.DWORD(1024)
        if not kernel32.QueryFullProcessImageNameW(h, 0, ruta, ctypes.byref(tam)):
            return None, pid.value
    finally:
        kernel32.CloseHandle(h)
    proc = os.path.basename(ruta.value).lower()
    if proc in PROCESOS_SISTEMA:
        return None, pid.value
    if proc not in RUTAS:
        RUTAS[proc] = ruta.value
        _RUTAS_CAMBIO[0] = True
    return proc, pid.value


def segundos_inactivo():
    li = _LASTINPUTINFO(ctypes.sizeof(_LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def nivel_de(ratio):
    """0 = enfocado ... 1 = muy disperso. ratio = tus cambios/min ÷ tu normal."""
    return max(0.0, min(1.0, (ratio - 0.8) / 1.2))


def texto_nivel(nivel):
    return tr("Enfocado") if nivel < 0.25 else tr("Saltando un poco") if nivel < 0.67 else tr("Muy disperso")


def escalon(nivel):
    return 0 if nivel < 0.25 else 1 if nivel < 0.67 else 2


def uso(m):
    return m[I_ACT] + m[I_REU] + m[I_MIR]


def _norm(v):
    v = list(v) + [0] * (5 - len(v))
    return v[:5]


def fmt_h(seg):
    m = int(round(seg / 60))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d}" if m % 60 else f"{m // 60} h"


def coma(x, d=1):
    return f"{x:.{d}f}".replace(".", elegir(",", "."))


def lunes_de(f):
    return f - timedelta(days=f.weekday())


def bloques_de(minutos):
    """Bloques de foco: tramos de ≥20 min con uso y como mucho 1 cambio cada 5 min."""
    if not minutos:
        return []
    claves = sorted(minutos)
    t0 = datetime.strptime(claves[0], "%H:%M")
    t1 = datetime.strptime(claves[-1], "%H:%M")
    res, run, cambios = [], [], []
    t = t0
    while t <= t1:
        k = t.strftime("%H:%M")
        m = _norm(minutos.get(k, [0, 0, 0, 0, 0]))
        presente = uso(m) >= 30
        if presente:
            cambios.append(m[0])
            if sum(cambios[-5:]) > 1:
                if len(run) >= BLOQUE_MIN:
                    res.append((run[0], len(run)))
                run, cambios = [k], [m[0]]
            else:
                run.append(k)
        else:
            if len(run) >= BLOQUE_MIN:
                res.append((run[0], len(run)))
            run, cambios = [], []
        t += timedelta(minutes=1)
    if len(run) >= BLOQUE_MIN:
        res.append((run[0], len(run)))
    return res



# estado de la meta: id (Latido lo compara) -> texto para el informe
ESTADO_META = {"cumplida": tr("cumplida"), "en curso": tr("en curso"), "pocos datos": tr("pocos datos")}


def texto_meta(meta):
    """El texto de la meta, rearmado con sus datos en el idioma de ahora. Así una meta guardada en
    otro idioma (o antes de que hubiera idiomas) se ve igual que una nueva. Si faltan datos, el guardado."""
    try:
        tipo, obj, desde = meta["tipo"], meta["objetivo"], meta["desde"]
        if tipo == "bloques":
            if meta.get("sostener", str(meta.get("texto", "")).startswith("Sostener")):
                return tr("Sostener y subir a {objetivo} bloques de foco por día", objetivo=coma(obj))
            return tr("Llegar a {objetivo} bloques de foco por día (venís de {desde})",
                      objetivo=coma(obj), desde=coma(desde))
        if tipo == "app":
            return tr("Que {programa} te saque menos: de {desde} a {objetivo} veces por hora",
                      programa=nombre_lindo(meta["proc"]), desde=desde, objetivo=obj)
        if tipo == "franja":
            h = meta["hora"]
            return tr("Bajar la dispersión del {dia} de {desde_h} a {hasta_h}: de {desde} a {objetivo} cambios/min",
                      dia=DIAS[meta["dia"]], desde_h=h, hasta_h=h + 2, desde=coma(desde), objetivo=coma(obj))
    except (KeyError, IndexError, TypeError, ValueError):
        pass
    return str(meta.get("texto", ""))


def _fecha_ok(x):
    try:
        date.fromisoformat(x)
        return True
    except (TypeError, ValueError):
        return False


def meta_valida(m):
    """Una meta guardada con todo lo que necesita para evaluarse (las rotas se ignoran)."""
    def num(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)
    if not isinstance(m, dict) or not num(m.get("objetivo")):
        return False
    if m.get("tipo") == "bloques":
        return True
    if m.get("tipo") == "app":
        return isinstance(m.get("proc"), str)
    return isinstance(m.get("hora"), int) and isinstance(m.get("dia"), int) and 0 <= m["dia"] < 7


class Enfoque:
    def __init__(self, carpeta, normal=2.0, ventana_min=10, ignorar=(), propio_pid=None,
                 pregunta_mirando=20, pregunta_reunion=90, presencia=None, navegador=None):
        self.carpeta = Path(carpeta)
        self.normal = float(normal)
        self.ventana = int(ventana_min) * 60
        self.ignorar = set(ignorar)
        self.propio_pid = propio_pid
        self.preg_mir = pregunta_mirando   # minutos; 0 = nunca preguntar
        self.preg_reu = pregunta_reunion
        self.presencia = presencia
        self.navegador = navegador  # navegador.Receptor (opcional)
        self.dudoso = []            # segundos sin tocar nada que todavía no sé si cuentan
        # al_contar(t, programa, segundos, tipo): se llama por cada segundo que cuenta como uso
        # (también los que se confirman después). Latido lo usa para la actividad por tarea.
        self.al_contar = None
        self.actual = None
        self.candidato, self.cand_t0 = None, 0.0
        self.muestras = deque()     # (t, programa, dt) de cada segundo con uso
        self.cambios = deque()
        self.vistos = Counter()
        self.estado_pres, self.detalle_pres = P.ACTIVO, ""
        self.remoto = False
        self.inactivo = False
        self.pendiente = []         # segundos pasivos que esperan confirmación: (t, tipo, proc, dt)
        self.gracia = []            # silencio después de lo pasivo, sin tocar nada
        self.gracia_vencida = False
        self.pregunta = None        # {"id", "tipo", "proc", "segundos", "buf"}
        self._ultimo = None
        self.fecha = date.today()
        dia = self._leer_dia(self.fecha)
        self.minutos, self.apps = dia["minutos"], dia["apps"]
        self.aprendido = self._json("aprendido.json", {})
        self.base = self._json("base.json", None)
        if not isinstance(self.base, dict) or self.base.get("estado") not in ("midiendo", "lista", "salteada") \
                or (self.base["estado"] == "midiendo" and not _fecha_ok(self.base.get("inicio"))):
            self.base = None  # sin base o rota: se vuelve a medir
        if self.base is None:
            self.base = {"estado": "midiendo", "inicio": date.today().isoformat()}
            self._guardar_json("base.json", self.base)
        self.metas = {k: m for k, m in self._json("metas.json", {}).items() if meta_valida(m)}
        for k, r in self._json("rutas.json", {}).items():
            RUTAS.setdefault(k, r)
        self._podar_viejos()

    # --- configuración
    def configurar(self, normal=None, ventana_min=None, ignorar=None, pregunta_mirando=None,
                   pregunta_reunion=None):
        if normal is not None:
            self.normal = max(0.2, float(normal))
        if ventana_min is not None:
            self.ventana = int(ventana_min) * 60
        if ignorar is not None:
            self.ignorar = set(ignorar)
        if pregunta_mirando is not None:
            self.preg_mir = int(pregunta_mirando)
        if pregunta_reunion is not None:
            self.preg_reu = int(pregunta_reunion)

    # --- medición (~1 vez por segundo)
    def muestrear(self, ahora=None, lectura=None):
        """lectura = (proceso, pid, segundos_inactivo, bloqueado) para pruebas."""
        ahora = time.time() if ahora is None else ahora
        if lectura is None:
            proc, pid = primer_plano()
            inact, bloq = segundos_inactivo(), None
        else:
            proc, pid, inact = lectura[:3]
            bloq = lectura[3] if len(lectura) > 3 else False
        dt = 1.0 if self._ultimo is None else max(0.0, min(ahora - self._ultimo, 2.0))
        self._ultimo = ahora
        hoy = datetime.fromtimestamp(ahora).date()
        if hoy != self.fecha:
            self._resolver(ahora, forzar="sin_confirmar")
            self.guardar()
            self.fecha = hoy
            self.minutos, self.apps = {}, {}
            self.vistos.clear()
            self.dudoso = []
        if self.fin_de_semana():
            self.estado_pres = None
            return
        if pid is not None and pid == self.propio_pid:
            proc = None  # las ventanas de Latido no cuentan
        self.remoto = proc in REMOTOS
        if self.presencia is not None:
            estado, det = self.presencia.clasificar(inact, proc, ahora, bloq)
        else:
            estado, det = (P.ACTIVO, "") if inact < P.INACTIVO else (P.AUSENTE, "")
        self.estado_pres, self.detalle_pres = estado, det
        self.inactivo = estado == P.AUSENTE

        if estado == P.ACTIVO:
            if self.pendiente:
                self._resolver(ahora)
            self.gracia, self.gracia_vencida = [], False
            if proc is not None and proc not in self.ignorar:
                if proc != self.candidato:
                    self.candidato, self.cand_t0 = proc, ahora
                if self.candidato != self.actual and ahora - self.cand_t0 >= PERMANENCIA:
                    if self.actual is not None:
                        self.cambios.append(ahora)
                        self._minuto(ahora)[0] += 1
                        self.apps.setdefault(self._clave(self.candidato, ahora), [0, 0, 0])[1] += 1
                    self.actual = self.candidato
            if self.actual is not None:
                llamada = det == P.EN_LLAMADA  # escribís durante una reunión: cuenta como reunión
                s = (ahora, self.actual, self._clave(self.actual, ahora), dt, llamada)
                if inact >= DUDA:  # abierto sin tocar nada: ¿lo estás leyendo o te fuiste?
                    self.dudoso.append(s)
                else:
                    for x in self.dudoso:  # volviste a tocar algo: lo estabas usando
                        self._contar(*x)
                    self.dudoso = []
                    self._contar(*s)
        elif estado in P.PASIVOS:
            if self.dudoso:  # los segundos antes de que arranque lo pasivo son del mismo tramo
                self.pendiente.extend((t, estado, c, d) for t, _, c, d, _ in self.dudoso)
                self.dudoso = []
            if self.gracia:  # el silencio era parte del video o la reunión
                self.pendiente.extend(self.gracia)
            self.gracia, self.gracia_vencida = [], False
            self.pendiente.append((ahora, estado, self._clave(proc or self.actual, ahora), dt))
            self.muestras.append((ahora, self.actual, dt))  # provisorio, para el color en vivo
            if sum(x[3] for x in self.pendiente) > P.TOPE:
                self.pendiente = []
        else:  # ausente
            self.dudoso = []  # te fuiste: el rato sin tocar nada antes de irte no cuenta
            if self.pendiente and det == P.BLOQUEADA:
                self.gracia = []
                self.gracia_vencida = True
            elif self.pendiente and not self.gracia_vencida:
                ult = self.pendiente[-1]
                self.gracia.append((ahora, ult[1], ult[2], dt))
                if sum(x[3] for x in self.gracia) >= GRACIA:  # terminó y nadie tocó nada
                    self.gracia, self.gracia_vencida = [], True
        self._podar(ahora)

    def _clave(self, proc, ahora):
        """El programa, o "navegador#categoría" si la extensión dice qué tipo de sitio es."""
        if proc and self.navegador is not None and proc in TIPOS["navegacion"]:
            try:
                cat = self.navegador.categoria(proc, ahora)
            except Exception:
                cat = None
            if cat:
                return f"{proc}#{cat}"
        return proc

    def _contar(self, t, proc, clave, dt, llamada):
        """Un segundo de uso con teclado/mouse (o leyendo, si después volviste a tocar algo)."""
        if datetime.fromtimestamp(t).date() != self.fecha:
            return
        self.muestras.append((t, proc, dt))
        self.vistos[proc] += dt
        self._minuto(t)[I_REU if llamada else I_ACT] += dt
        a = self.apps.setdefault(clave, [0, 0, 0])
        a[0] += dt
        if llamada:
            a[2] += dt
        self._uso(t, clave, dt, P.REUNION if llamada else P.ACTIVO)

    def _uso(self, t, clave, dt, tipo):
        if self.al_contar is not None and clave:
            try:
                self.al_contar(t, clave, dt, tipo)
            except Exception:
                pass  # un error de quien escucha no frena la medición

    def _minuto(self, t):
        k = datetime.fromtimestamp(t).strftime("%H:%M")
        m = self.minutos.get(k)
        if m is None or len(m) < 5:
            m = _norm(m or [])
            self.minutos[k] = m
        return m

    def _podar(self, ahora):
        limite = ahora - self.ventana
        while self.muestras and self.muestras[0][0] < limite:
            self.muestras.popleft()
        while self.cambios and self.cambios[0] < limite:
            self.cambios.popleft()

    # --- tramos sin tocar nada: confirmar, aprender
    def _anotar(self, buf, como=None):
        for t, tipo, proc, dt in buf:
            if datetime.fromtimestamp(t).date() == self.fecha:
                efectivo = como or tipo
                self._minuto(t)[IDX[efectivo]] += dt
                # reunión o video confirmados también son "usar" ese programa
                if proc and efectivo in P.PASIVOS and base(proc) not in self.ignorar:
                    a = self.apps.setdefault(proc, [0, 0, 0])
                    a[0] += dt
                    if efectivo == P.REUNION:
                        a[2] += dt
                    self._uso(t, proc, dt, efectivo)

    def _resolver(self, ahora, forzar=None):
        buf = self.pendiente + (self.gracia if not self.gracia_vencida else [])
        self.pendiente, self.gracia = [], []
        dur = sum(x[3] for x in buf)
        if dur <= 0:
            return
        if forzar:
            self._anotar(buf, forzar)
            return
        tipos = Counter()
        procs = Counter()
        for _, tipo, proc, dt in buf:
            tipos[tipo] += dt
            procs[proc] += dt
        tipo = tipos.most_common(1)[0][0]
        proc = procs.most_common(1)[0][0]
        umbral = self.preg_reu if tipo == P.REUNION else self.preg_mir
        clave = f"{proc}|{tipo}"
        decision = self.decision_aprendida(clave)
        if umbral == 0 or dur <= umbral * 60 or decision == "si":
            self._anotar(buf)
        elif decision == "no":
            pass
        else:
            if self.pregunta is not None:  # quedó una sin contestar
                self._anotar(self.pregunta["buf"], "sin_confirmar")
            self.pregunta = {"id": uuid.uuid4().hex[:8], "tipo": tipo, "proc": proc,
                             "segundos": dur, "clave": clave, "buf": buf}

    def responder(self, si):
        """si=True: lo estabas mirando · False: te fuiste · None: no contestó (sin confirmar)."""
        p, self.pregunta = self.pregunta, None
        if p is None:
            return
        if si is None:
            self._anotar(p["buf"], "sin_confirmar")
            return
        if si:
            self._anotar(p["buf"])
        a = self.aprendido.setdefault(p["clave"], [0, 0])
        a[0 if si else 1] += 1
        self._guardar_json("aprendido.json", self.aprendido)

    def decision_aprendida(self, clave):
        si, no = self.aprendido.get(clave, [0, 0])
        tot = si + no
        if tot >= 3 and si / tot >= 0.8:
            return "si"
        if tot >= 3 and no / tot >= 0.8:
            return "no"
        return None

    def olvidar_aprendido(self):
        self.aprendido = {}
        self._guardar_json("aprendido.json", self.aprendido)

    def resumen_aprendido(self):
        res = []
        for clave in self.aprendido:
            proc, tipo = clave.split("|")
            d = self.decision_aprendida(clave)
            if not d:
                continue
            n = nombre_lindo(proc)
            if tipo == P.REUNION:
                res.append(tr("{programa} en reunión: cuenta solo", programa=n) if d == "si"
                           else tr("{programa} en reunión: no cuenta", programa=n))
            else:
                res.append(tr("{programa} mirando: cuenta solo", programa=n) if d == "si"
                           else tr("{programa} mirando: no cuenta", programa=n))
        return res

    # --- lectura en vivo
    def fin_de_semana(self, f=None):
        return (f or self.fecha).weekday() >= 5

    def estado(self):
        activos = sum(dt for _, _, dt in self.muestras)
        usos = Counter()
        for _, app, dt in self.muestras:
            usos[app] += dt
        cpm = len(self.cambios) / max(activos / 60, 3.0)
        ratio = cpm / self.normal
        listo = activos >= MIN_DATOS
        nivel = nivel_de(ratio) if listo else None
        top, seg = usos.most_common(1)[0] if usos else (None, 0)
        pres = self.estado_pres
        return {"listo": listo, "inactivo": pres == P.AUSENTE, "presencia": pres,
                "pasivo": pres in P.PASIVOS, "finde": self.fin_de_semana(),
                "remoto": self.remoto, "nivel": nivel, "cpm": cpm, "ratio": ratio,
                "cambios": len(self.cambios), "activos": activos, "programas": len(usos),
                "dominante": top, "dominio": seg / activos if activos else 0.0,
                "base": self.base["estado"],
                "texto": texto_nivel(nivel) if nivel is not None else tr("Midiendo…")}

    def recientes(self, n=12):
        return [p for p, _ in self.vistos.most_common(n)]

    def hoy(self):
        """Totales de hoy (incluye lo pasivo pendiente como provisorio)."""
        tot = [0, 0.0, 0.0, 0.0, 0.0]
        for m in self.minutos.values():
            for i, v in enumerate(_norm(m)):
                tot[i] += v
        for _, tipo, _, dt in self.pendiente:
            tot[IDX[tipo]] += dt
        bl = bloques_de(self.minutos)
        return {"cambios": tot[0], "activo": tot[1], "reunion": tot[2], "mirando": tot[3],
                "sin_confirmar": tot[4], "uso": tot[1] + tot[2] + tot[3],
                "bloques": len(bl), "en_foco": sum(n for _, n in bl) * 60}

    def programas_hoy(self, n=8):
        """Tiempo de uso por programa y por tipo de trabajo (solo lo confirmado: teclado/mouse,
        o reunión / video confirmados). Las reuniones van a su propio tipo."""
        tipos = Counter()
        lista = []
        for proc, v in self.apps.items():
            if base(proc) in self.ignorar:
                continue
            seg, _n, reu = _norm_app(v)
            if seg < 30:  # menos de medio minuto: ruido
                continue
            tipo = tipo_de(proc)
            tipos["reunion"] += reu
            tipos[tipo] += seg - reu
            lista.append((seg, proc, tipo, reu))
        lista.sort(reverse=True)
        resto = lista[n:]
        return {"tipos": [(k, tipos[k]) for k in NOMBRE_TIPO_TRABAJO if tipos[k] >= 1],
                "programas": [(p, s, t, r) for s, p, t, r in lista[:n]],
                "otros": (len(resto), sum(x[0] for x in resto)),
                "total": sum(x[0] for x in lista)}

    # --- disco
    @staticmethod
    def _escribir(ruta, texto):
        """Atómico (tmp + replace) con reintentos: si algo traba el archivo un instante, no se pierde."""
        tmp = ruta.with_name(ruta.name + ".tmp")
        tmp.write_text(texto, "utf-8")
        for i in range(6):
            try:
                tmp.replace(ruta)
                return
            except PermissionError:
                time.sleep(0.05 * (i + 1))

    def _ruta(self, f):
        return self.carpeta / f"{f.isoformat()}.json"

    def _leer_dia(self, f):
        ruta = self._ruta(f)
        try:
            d = json.loads(ruta.read_text("utf-8"))
            return {"minutos": {k: _norm(v) for k, v in d.get("minutos", {}).items()},
                    "apps": {k: _norm_app(v) for k, v in d.get("apps", {}).items()}}
        except FileNotFoundError:
            return {"minutos": {}, "apps": {}}
        except Exception:
            if f == date.today():  # el de hoy se va a reescribir: guardar aparte el roto
                try:
                    ruta.replace(ruta.with_name(f"{ruta.stem}.danado-{int(time.time())}.json"))
                except Exception:
                    pass
            return {"minutos": {}, "apps": {}}

    def dia(self, f):
        if f == self.fecha:
            return {"minutos": self.minutos, "apps": self.apps}
        return self._leer_dia(f)

    def _json(self, nombre, defecto):
        try:
            d = json.loads((self.carpeta / nombre).read_text("utf-8"))
        except Exception:
            return defecto
        # un archivo con otra forma (editado a mano, de otra versión) vale como si no existiera
        return d if defecto is None or isinstance(d, type(defecto)) else defecto

    def _guardar_json(self, nombre, datos):
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            self._escribir(self.carpeta / nombre, json.dumps(datos, ensure_ascii=False))
        except Exception:
            pass

    def guardar(self):
        if _RUTAS_CAMBIO[0]:
            _RUTAS_CAMBIO[0] = False
            self._guardar_json("rutas.json", RUTAS)
        if not self.minutos and not self.apps:
            return
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            datos = {"minutos": {k: [v[0]] + [round(x) for x in v[1:]]
                                 for k, v in sorted(self.minutos.items())},
                     "apps": {k: [round(v[0]), v[1], round(v[2])]
                              for k, v in self.apps.items()}}
            self._escribir(self._ruta(self.fecha), json.dumps(datos))
        except Exception:
            pass

    def cerrar(self):
        self._resolver(time.time(), forzar="sin_confirmar")
        if self.pregunta is not None:
            self.responder(None)
        self.guardar()

    def _podar_viejos(self):
        limite = date.today() - timedelta(days=RETENER_DIAS)
        try:
            for p in self.carpeta.glob("20*.json"):
                try:
                    if date.fromisoformat(p.stem) < limite:
                        p.unlink()
                except ValueError:
                    pass
        except Exception:
            pass

    def borrar_todo(self):
        try:
            for p in self.carpeta.glob("*.json"):
                p.unlink()
        except Exception:
            pass
        self.minutos, self.apps = {}, {}
        RUTAS.clear()
        self.muestras.clear()
        self.cambios.clear()
        self.vistos.clear()
        self.pendiente, self.gracia, self.pregunta = [], [], None
        self.aprendido, self.metas = {}, {}
        self.base = {"estado": "midiendo", "inicio": date.today().isoformat()}
        self._guardar_json("base.json", self.base)

    # --- normal y línea base
    def _dias_laborales(self, desde, hasta):
        f = desde
        while f <= hasta:
            if f.weekday() < 5:
                yield f
            f += timedelta(days=1)

    def horas_desde(self, desde):
        tot = 0.0
        for f in self._dias_laborales(desde, self.fecha):
            tot += sum(uso(m) for m in self.dia(f)["minutos"].values())
        return tot / 3600

    def sugerir_normal(self, desde=None, dias=10):
        """Mediana de cambios/min en bloques de 10 min, ponderada por su tiempo de uso."""
        desde = desde or self.fecha - timedelta(days=dias)
        pares, total = [], 0.0
        for f in self._dias_laborales(desde, self.fecha):
            bloques = {}
            for hm, m in self.dia(f)["minutos"].items():
                b = bloques.setdefault(hm[:4], [0, 0.0])
                b[0] += m[0]
                b[1] += uso(m)
            for c, s in bloques.values():
                total += s
                if s >= 300:
                    pares.append((c / (s / 60), s))
        if sum(s for _, s in pares) < 3600:
            return None, total / 60
        pares.sort()
        mitad, acum = sum(s for _, s in pares) / 2, 0.0
        for tasa, s in pares:
            acum += s
            if acum >= mitad:
                return round(max(0.3, tasa), 1), total / 60
        return round(max(0.3, pares[-1][0]), 1), total / 60

    def progreso_base(self):
        if self.base["estado"] != "midiendo":
            return None
        return self.horas_desde(date.fromisoformat(self.base["inicio"]))

    def revisar_base(self):
        """Si la línea base juntó sus horas, fija tu normal. Devuelve el normal nuevo o None."""
        h = self.progreso_base()
        if h is None or h < BASE_HORAS:
            return None
        sug, _ = self.sugerir_normal(desde=date.fromisoformat(self.base["inicio"]))
        sug = sug or self.normal
        self.normal = sug
        self.base.update(estado="lista", fin=self.fecha.isoformat(), normal=sug)
        self._guardar_json("base.json", self.base)
        return sug

    def volver_a_medir(self):
        self.base = {"estado": "midiendo", "inicio": self.fecha.isoformat()}
        self._guardar_json("base.json", self.base)

    def saltear_base(self):
        self.base = {"estado": "salteada", "inicio": self.base.get("inicio"),
                     "fin": self.fecha.isoformat()}
        self._guardar_json("base.json", self.base)

    # --- informe semanal
    def informe(self, lunes):
        dias = []
        heat = []
        apps = {}
        tot = {"uso": 0.0, "activo": 0.0, "reunion": 0.0, "mirando": 0.0, "sin_confirmar": 0.0,
               "cambios": 0, "bloques": 0, "en_foco": 0}
        por_hora = {}  # hora -> [cambios, uso] sumando la semana
        celdas = []    # (día, hora, cambios, uso)
        for i in range(5):
            f = lunes + timedelta(days=i)
            d = self.dia(f) if f <= self.fecha else {"minutos": {}, "apps": {}}
            mins = d["minutos"]
            t = [0, 0.0, 0.0, 0.0, 0.0]
            horas = {}
            for k, m in mins.items():
                for j, v in enumerate(m):
                    t[j] += v
                h = horas.setdefault(int(k[:2]), [0, 0.0])
                h[0] += m[0]
                h[1] += uso(m)
            bl = bloques_de(mins)
            u = t[1] + t[2] + t[3]
            dias.append({"fecha": f, "uso": u, "activo": t[1], "reunion": t[2], "mirando": t[3],
                         "sin_confirmar": t[4], "cambios": t[0], "bloques": len(bl),
                         "en_foco": sum(n for _, n in bl) * 60,
                         "cpm": t[0] / (u / 60) if u >= 600 else None})
            fila = []
            for hh in range(8, 20):
                c, s = horas.get(hh, [0, 0.0])
                fila.append(-1 if s < 600 else escalon(nivel_de((c / (s / 60)) / self.normal)))
                if s >= 600:
                    celdas.append((i, hh, c, s))
            heat.append(fila)
            for hh, (c, s) in horas.items():
                ph = por_hora.setdefault(hh, [0, 0.0])
                ph[0] += c
                ph[1] += s
            for proc, v in d["apps"].items():
                a = apps.setdefault(proc, [0.0, 0])
                a[0] += v[0]
                a[1] += v[1]
            for k in ("uso", "activo", "reunion", "mirando", "sin_confirmar", "cambios", "bloques",
                      "en_foco"):
                tot[k] += dias[-1][k]
        horas_uso = tot["uso"] / 3600
        jornadas = max(horas_uso / JORNADA, 1e-9)
        bloques_dia = tot["bloques"] / jornadas if horas_uso >= 1 else 0.0
        top = sorted(((n / max(horas_uso, 1e-9), p) for p, (s, n) in apps.items() if n > 0),
                     reverse=True)[:5]
        # peor franja (día + 2 h) y mejor franja de la semana (hora del día, 2 h)
        peor = None
        mapa = {(i, h): (c, s) for i, h, c, s in celdas}
        for i, h, c, s in celdas:
            c2, s2 = mapa.get((i, h + 1), (0, 0.0))
            if s + s2 >= 3600:
                tasa = (c + c2) / ((s + s2) / 60)
                if peor is None or tasa > peor[0]:
                    peor = (tasa, i, h)
        mejor = None
        for h in range(7, 21):
            c, s = por_hora.get(h, [0, 0.0])
            c2, s2 = por_hora.get(h + 1, [0, 0.0])
            if s + s2 >= 7200:
                tasa = (c + c2) / ((s + s2) / 60)
                if mejor is None or tasa < mejor[0]:
                    mejor = (tasa, h)
        anterior = None
        if lunes - timedelta(days=7) >= self.fecha - timedelta(days=RETENER_DIAS):
            prev = [self.dia(lunes - timedelta(days=7 - i))["minutos"] for i in range(5)]
            if any(prev):
                anterior = sum(len(bloques_de(m)) for m in prev)
        inf = {"lunes": lunes, "dias": dias, "heat": heat, "tot": tot, "horas_uso": horas_uso,
               "bloques_dia": bloques_dia, "top": top, "peor": peor, "mejor": mejor,
               "anterior": anterior, "cpm": tot["cambios"] / (tot["uso"] / 60) if tot["uso"] else 0,
               "normal": self.normal}
        inf["texto"] = self._texto_informe(inf)
        inf["meta"] = self._evaluar_meta(inf)
        inf["sugerencias"] = self._sugerencias(inf)
        return inf

    def _texto_informe(self, inf):
        if inf["horas_uso"] < 1:
            return tr("Todavía no hay datos de esta semana.")
        n = inf["tot"]["bloques"]
        if inf["anterior"] is not None:
            dif = n - inf["anterior"]
            txt = tr("{bloques} bloques de foco ({dif} vs la semana anterior).", bloques=n,
                     dif=f"{'+' if dif >= 0 else ''}{dif}")
        else:
            txt = tr("{bloques} bloques de foco.", bloques=n)
        if inf["peor"]:
            _, i, h = inf["peor"]
            txt += " " + tr("Tu franja más dispersa: {dia} de {desde} a {hasta}.", dia=DIAS[i], desde=h, hasta=h + 2)
        if inf["mejor"]:
            h = inf["mejor"][1]
            txt += " " + tr("Tu mejor franja: de {desde} a {hasta}.", desde=h, hasta=h + 2)
        if inf["horas_uso"] < 10:
            txt += " " + tr("Semana con pocos datos: tomalo con pinzas.")
        return txt

    def _sugerencias(self, inf):
        s = []
        if inf["mejor"]:
            h = inf["mejor"][1]
            s.append(tr("Tu mejor franja es de {desde} a {hasta}: dejá ahí lo que requiere más foco.",
                        desde=h, hasta=h + 2))
        if inf["top"] and inf["top"][0][0] >= 6:
            n, p = inf["top"][0]
            s.append(tr("{programa} te saca {veces} veces por hora: probá silenciar sus "
                        "avisos durante tus bloques de foco.", programa=nombre_lindo(p), veces=coma(n, 0)))
        if inf["peor"]:
            _, i, h = inf["peor"]
            s.append(tr("El {dia} de {desde} a {hasta} saltaste más que nunca: si se repite, "
                        "reservá esa franja para tareas livianas o reuniones.", dia=DIAS[i], desde=h, hasta=h + 2))
        return s[:3]

    def proponer_meta(self, inf, semana):
        """Una sola meta para `semana` (lunes), a partir del punto más débil de `inf`."""
        previa = self.metas.get(inf["lunes"].isoformat())
        if previa and previa.get("cumplida") is False and previa.get("falla_seguida", 0) >= 1:
            facil = True  # dos semanas sin cumplir: más fácil
        else:
            facil = False
        if inf["horas_uso"] < 5:
            return None
        if inf["bloques_dia"] < 3:
            obj = round(inf["bloques_dia"] + (0.5 if facil else 1), 1)
            meta = {"tipo": "bloques", "objetivo": obj, "desde": round(inf["bloques_dia"], 1)}
        elif inf["top"] and inf["top"][0][0] >= 10:
            n, p = inf["top"][0]
            obj = round(n * (0.85 if facil else 0.7))
            meta = {"tipo": "app", "proc": p, "objetivo": obj, "desde": round(n)}
        elif inf["peor"]:
            tasa, i, h = inf["peor"]
            obj = round(tasa * (0.9 if facil else 0.85), 1)
            meta = {"tipo": "franja", "dia": i, "hora": h, "objetivo": obj, "desde": round(tasa, 1)}
        else:
            obj = round(inf["bloques_dia"] + 0.5, 1)
            meta = {"tipo": "bloques", "objetivo": obj, "desde": round(inf["bloques_dia"], 1),
                    "sostener": True}
        meta["texto"] = texto_meta(meta)  # se guarda por compatibilidad; al mostrar se rearma
        meta["falla_seguida"] = (previa.get("falla_seguida", 0) + 1
                                 if previa and previa.get("cumplida") is False else 0)
        self.metas[semana.isoformat()] = meta
        self._guardar_json("metas.json", self.metas)
        return meta

    def _evaluar_meta(self, inf):
        """La meta de la semana con su avance (None si no hay)."""
        meta = self.metas.get(inf["lunes"].isoformat())
        if not meta:
            return None
        if inf["horas_uso"] < 10:
            return dict(meta, texto=texto_meta(meta), estado="pocos datos", valor=None)
        if meta["tipo"] == "bloques":
            valor = inf["bloques_dia"]
            ok = valor >= meta["objetivo"]
        elif meta["tipo"] == "app":
            n = next((x for x, p in inf["top"] if p == meta["proc"]), 0)
            valor, ok = n, n <= meta["objetivo"]
        else:
            c, s = 0, 0.0
            for d in (meta["hora"], meta["hora"] + 1):
                f = inf["lunes"] + timedelta(days=meta["dia"])
                for k, m in self.dia(f)["minutos"].items():
                    if int(k[:2]) == d:
                        c += m[0]
                        s += uso(m)
            valor = c / (s / 60) if s >= 1800 else None
            ok = valor is not None and valor <= meta["objetivo"]
        return dict(meta, texto=texto_meta(meta), valor=valor, estado="cumplida" if ok else "en curso")

    def cerrar_meta(self, lunes, inf):
        meta = self.metas.get(lunes.isoformat())
        if meta and inf.get("meta"):
            meta["cumplida"] = inf["meta"]["estado"] == "cumplida"
            self._guardar_json("metas.json", self.metas)
        return meta

    def informe_md(self, inf):
        l = inf["lunes"]
        v = l + timedelta(days=4)
        t = inf["tot"]
        out = ["# " + tr("Enfoque · semana del {desde} al {hasta}", desde=l.strftime(FECHA_C),
                         hasta=v.strftime(FECHA_C + "/%Y")), "", inf["texto"], "",
               "- " + tr("Horas de uso: {uso} (activo {activo}, reuniones {reunion}, mirando {mirando})",
                         uso=fmt_h(t["uso"]), activo=fmt_h(t["activo"]), reunion=fmt_h(t["reunion"]),
                         mirando=fmt_h(t["mirando"])),
               "- " + tr("Sin confirmar: {tiempo}", tiempo=fmt_h(t["sin_confirmar"])),
               "- " + tr("Cambios por minuto: {cpm} (lo normal para vos: {normal})", cpm=coma(inf["cpm"]),
                         normal=coma(inf["normal"])),
               "- " + tr("Bloques de foco: {bloques} ({por_dia} por día de {jornada} h de uso)",
                         bloques=t["bloques"], por_dia=coma(inf["bloques_dia"]), jornada=JORNADA),
               "", "## " + tr("Por día"), "",
               tr("| Día | Uso | Cambios/min | Bloques de foco | En foco |"), "|---|---|---|---|---|"]
        for i, d in enumerate(inf["dias"]):
            cpm = coma(d["cpm"]) if d["cpm"] is not None else "—"
            out.append(f"| {DIAS[i]} {d['fecha'].strftime(FECHA_C)} | {fmt_h(d['uso'])} | {cpm} | "
                       f"{d['bloques']} | {fmt_h(d['en_foco'])} |")
        if inf["top"]:
            out += ["", "## " + tr("Qué te saca del foco"), ""]
            out += ["- " + tr("{programa}: {veces} veces por hora", programa=nombre_lindo(p), veces=coma(n, 0))
                    for n, p in inf["top"]]
        if inf["meta"]:
            m = inf["meta"]
            est = ESTADO_META.get(m["estado"], m["estado"])
            out += ["", "## " + tr("Meta"), "", f"- {m['texto']} → **{est}**"]
        if inf["sugerencias"]:
            out += ["", "## " + tr("Sugerencias"), ""] + [f"- {s}" for s in inf["sugerencias"]]
        return "\n".join(out) + "\n"

    def contexto_planificador(self):
        """Una línea para el planificador con tus mejores horas (si hay datos)."""
        inf = self.informe(lunes_de(self.fecha) - timedelta(days=7))
        if not inf["mejor"]:
            inf = self.informe(lunes_de(self.fecha))
        if not inf["mejor"]:
            return ""
        h = inf["mejor"][1]
        if INGLES:  # va al prompt del planificador, que también está en inglés
            txt = f"According to their history, their best focus window is {h}:00 to {h + 2}:00"
            if inf["peor"]:
                _, i, hp = inf["peor"]
                txt += f" and the most scattered is {DIAS[i]} {hp}:00 to {hp + 2}:00"
            return txt + ". If some tasks need focus, prefer placing them in their best window."
        txt = f"Según su historial, su mejor franja para concentrarse es de {h}:00 a {h + 2}:00"
        if inf["peor"]:
            _, i, hp = inf["peor"]
            txt += f" y la más dispersa {DIAS[i]} de {hp}:00 a {hp + 2}:00"
        return txt + ". Si hay tareas que requieren foco, preferí ubicarlas en su mejor franja."
