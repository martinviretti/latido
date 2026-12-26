"""Carga Latido.pyw aislado: datos/config en carpeta temporal, sin voz, sin atajos globales,
sin escribir latido.log ni sonidos del proyecto."""
import importlib.machinery, importlib.util, json, os, sys, tempfile, types, time as _time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PROYECTO = AQUI.parents[1]  # la carpeta de Latido
LOG_LOCAL = AQUI / "latido_eval.log"


def preparar(estilo="actual", screens=None, cfg_extra=None):
    raiz = Path(tempfile.mkdtemp(prefix="latido_eval_"))
    (raiz / "datos").mkdir()
    cfg = {"estilo": estilo}
    cfg.update(cfg_extra or {})
    (raiz / "config.json").write_text(json.dumps(cfg), "utf-8")
    os.environ["LATIDO_DATOS"] = str(raiz / "datos")
    sys.modules.pop("rutas", None)  # rutas.py calcula las carpetas al importarse: que lea esta raíz
    if screens is not None and "QT_QPA_PLATFORM" not in os.environ:
        conf = AQUI / "pantallas.json"
        conf.write_text(json.dumps({"screens": screens}), "utf-8")
        os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
        os.chdir(AQUI)  # la ruta no puede llevar "C:" (el ":" separa opciones)
        os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=pantallas.json"
    ld = importlib.machinery.SourceFileLoader("lat", str(PROYECTO / "Latido.pyw"))
    spec = importlib.util.spec_from_loader("lat", ld)
    L = importlib.util.module_from_spec(spec)
    ld.exec_module(L)
    # nada de efectos fuera de la carpeta temporal
    L.registro = lambda *p: LOG_LOCAL.open("a", encoding="utf-8").write(
        f"{_time.strftime('%H:%M:%S')}  " + " ".join(map(str, p)) + "\n")
    L.crear_sonidos = lambda: None
    L.sonar = lambda n: None
    return L, raiz


class RelojFalso:
    """Reemplaza L.time y L.date para simular el paso del tiempo y la medianoche."""

    def __init__(self, L, t0):
        import datetime as dt
        self.t = t0
        reloj = self

        class FakeDate(dt.date):
            @classmethod
            def today(cls):
                d = dt.datetime.fromtimestamp(reloj.t).date()
                return cls(d.year, d.month, d.day)

        class FakeDT(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                d = dt.datetime.fromtimestamp(reloj.t)
                return cls(d.year, d.month, d.day, d.hour, d.minute, d.second)

        self.date = FakeDate
        L.date = FakeDate
        L.datetime = FakeDT
        L.time = types.SimpleNamespace(time=lambda: reloj.t, monotonic=_time.monotonic,
                                       sleep=_time.sleep, perf_counter=_time.perf_counter)

    def avanzar(self, seg):
        self.t += seg
