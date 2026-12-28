"""Latido no se cae con datos raros, disco lleno ni sin micrófono.
Cada escenario arranca la app entera (offscreen, datos en una carpeta temporal) en un proceso
aparte, la usa un poco y revisa que no haya errores sin atrapar.
Uso: python pruebas/test_robustez.py [escenario]"""
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
HOY = date.today().isoformat()

ESCENARIOS = {
    # nombre: (archivos a escribir antes de arrancar {ruta relativa a la raíz: contenido}, qué esperar)
    "dia_basura": ({f"datos/{HOY}.json": "{esto no es json"}, "apartado"),
    "dia_forma_rara": ({f"datos/{HOY}.json": json.dumps({"tareas": [
        {"titulo": "sin estado"}, "un texto", None, 5, {"estado": "activa"},
        {"titulo": "ok", "estado": "activa", "estimado": "treinta", "segs": "x", "color": None},
        {"titulo": "bien", "estado": "plan", "estimado": 30, "segs": [], "id": "a1", "color": "#4f8cff"}],
        "ultimo_latido": "ayer"})}, "arranca"),
    "dia_lista": ({f"datos/{HOY}.json": "[1, 2, 3]"}, "arranca"),
    "config_basura": ({"config.json": "[1, 2]"}, "apartado"),
    "config_tipos_raros": ({"config.json": json.dumps({
        "atajos": "x", "enfoque": [], "personaje": 5, "idioma": 3, "voz_dormir_min": "30",
        "tamano": "gigante", "estilo": None, "ia": "claude", "vocabulario": "DLP", "x": "a", "bottom": []})},
        "arranca"),
    "enfoque_raro": ({"enfoque/metas.json": json.dumps([{"tipo": "bloques"}, "x", None]),
                      "enfoque/base.json": json.dumps("hola"),
                      "enfoque/aprendido.json": "{roto",
                      f"enfoque/{HOY}.json": json.dumps({"minutos": {"10:00": "x"}, "apps": []})}, "arranca"),
    "disco_lleno": ({}, "disco_lleno"),
    # con tareas en curso de hace un rato: al arrancar Latido quiere guardar (cierra el tramo)
    "disco_lleno_al_arrancar": ({f"datos/{HOY}.json": json.dumps({"ultimo_latido": 1, "tareas": [
        {"titulo": "en curso", "estado": "activa", "estimado": 30, "segs": [[0, None]], "id": "x1",
         "color": "#4f8cff"}]})}, "disco_lleno_al_arrancar"),
    "sin_microfono": ({}, "sin_microfono"),
}


def correr(nombre):
    archivos, esperar = ESCENARIOS[nombre]
    os.environ["LATIDO_IDIOMA"] = "es"
    sys.path.insert(0, str(AQUI.parent / "herramientas" / "recorrido"))
    from comun import preparar
    L, raiz = preparar("actual", screens=[{"name": "s1", "x": 0, "y": 0, "width": 1280, "height": 900,
                                            "logicalDpi": 96, "dpr": 1}])
    for rel, contenido in archivos.items():
        (raiz / rel).parent.mkdir(parents=True, exist_ok=True)
        (raiz / rel).write_text(contenido, "utf-8")
    errores = []
    import traceback
    sys.excepthook = lambda t, v, tb: errores.append("".join(traceback.format_exception(t, v, tb)))
    L.registro = lambda *p: (errores.append(" ".join(map(str, p))) if p and p[0] == "ERROR" else None)
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    class AtajosFalso(L.QObject):
        disparo = L.Signal(str)
        soltado = L.Signal(str, float)

        def __init__(self, a):
            super().__init__()
            self.ok, self.fallidos, self.textos = set(a), [], dict(a)

        def texto(self, n):
            return ""
    L.Atajos = AtajosFalso
    voz_real, L.VOZ = L.VOZ, None
    app = QApplication(sys.argv)
    resultado = {"errores": errores}
    from pathlib import Path as P
    escribir_real = P.write_text

    def lleno(self, *a, **k):
        if self.suffix == ".tmp":
            raise OSError(28, "No queda espacio en el disco")
        return escribir_real(self, *a, **k)

    def avisos_visibles():
        return [b for b in getattr(ctrl, "burbujas", []) if "No pude guardar" in str(getattr(b, "html", "") or
                                                                                         b.findChildren(L.QLabel)[0].text())]
    if esperar == "disco_lleno_al_arrancar":
        P.write_text = lleno
    try:
        ctrl = L.Control(app)
        resultado["arranco"] = True
        if esperar == "disco_lleno_al_arrancar":
            QTest.qWait(2500)  # los avisos de inicio salen a los 1,5 s
            resultado["aviso_disco"] = len(avisos_visibles()) == 1
            P.write_text = escribir_real
        # usarla un poco: crear, empezar, pausar, terminar, abrir todas las páginas
        t = ctrl.dia.nueva("Probar robustez", "", 20, True)
        ctrl.cambio()
        ctrl.pausar(t) if hasattr(ctrl, "pausar") else None
        ctrl.empezar(t)
        for pag in ("hoy", "enfoque", "semana", "historial", "ajustes", "privacidad"):
            ctrl.abrir_enfoque(pag)
            ctrl.ventana_enfoque.ir(pag)
            QTest.qWait(30)
        ctrl.terminar(t) if hasattr(ctrl, "terminar") else None
        ctrl.guardar()
        QTest.qWait(50)
        resultado["corruptos"] = sorted(p.name for p in raiz.rglob("*corrupto*")) + \
            sorted(p.name for p in raiz.rglob("*danado*"))
        resultado["avisos_inicio"] = len(L.AVISOS_INICIO)
        if esperar == "disco_lleno":
            P.write_text = lleno
            ctrl.dia.nueva("Con el disco lleno", "", 10, False)
            ctrl.cambio()
            ctrl.guardar()
            L.guardar_cfg(ctrl.cfg)
            QTest.qWait(50)
            P.write_text = escribir_real
            resultado["aviso_disco"] = len(avisos_visibles()) == 1  # uno solo, aunque fallaron varios
        if esperar == "sin_microfono":
            import types
            sd = types.ModuleType("sounddevice")

            def no_hay(*a, **k):
                raise RuntimeError("Error querying device -1")
            sd.InputStream = no_hay
            sys.modules["sounddevice"] = sd
            v = voz_real.Voz()
            v.st = "listo"
            fallos = []
            v.fallo.connect(lambda d, m: fallos.append(m))
            v.empezar("d")
            for _ in range(40):
                QTest.qWait(25)
                if fallos:
                    break
            resultado["fallo_mic"] = fallos[:1]
            resultado["mic_libre"] = not v.ocupado()
    except Exception:
        errores.append(traceback.format_exc())
    print("__RES__" + json.dumps(resultado, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(0)


def evaluar(nombre, r):
    _, esperar = ESCENARIOS[nombre]
    malos = []
    if not r.get("arranco"):
        malos.append("no arrancó")
    if r.get("errores"):
        malos.append("errores: " + r["errores"][0][-700:])
    if esperar == "apartado" and not (r.get("corruptos") and r.get("avisos_inicio")):
        malos.append(f"no apartó el archivo dañado ni avisó: {r.get('corruptos')} {r.get('avisos_inicio')}")
    if esperar in ("disco_lleno", "disco_lleno_al_arrancar") and not r.get("aviso_disco"):
        malos.append("con el disco lleno no avisó")
    if esperar == "sin_microfono":
        f = r.get("fallo_mic") or [""]
        if "micrófono" not in f[0] or not r.get("mic_libre"):
            malos.append(f"sin micrófono no avisó bien: {r.get('fallo_mic')} libre={r.get('mic_libre')}")
    return malos


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--uno":
        correr(sys.argv[2])
    ok = fallas = 0
    for nombre in (sys.argv[1:] or ESCENARIOS):
        p = subprocess.run([sys.executable, __file__, "--uno", nombre], capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"), timeout=180)
        lineas = [l for l in p.stdout.splitlines() if l.startswith("__RES__")]
        r = json.loads(lineas[-1][7:]) if lineas else {"errores": [p.stderr[-800:] or "sin salida"]}
        malos = evaluar(nombre, r)
        ok, fallas = (ok + 1, fallas) if not malos else (ok, fallas + 1)
        print("OK   " if not malos else "FALLA", nombre, "" if not malos else "\n      " + "\n      ".join(malos))
    print(f"\n{ok} OK, {fallas} fallas")
    sys.exit(1 if fallas else 0)
