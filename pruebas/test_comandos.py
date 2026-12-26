"""Pruebas de lo que entiende Latido cuando le hablás, en español y en inglés.
Corre cada idioma en un proceso aparte (el idioma se fija al arrancar).
Uso: python pruebas/test_comandos.py"""
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

CASOS = {
    "es": {
        "comandos": [
            ("revisar mails 20 minutos", ("nueva", {"titulo": "Revisar mails", "minutos": 20, "empezar": True})),
            ("terminé el informe", ("terminar", {"nombre": "el informe"})),
            ("el informe está terminado", ("terminar", {"nombre": "el informe"})),
            ("pausar todo", ("pausar_todo", {})),
            ("pausá mails", ("pausar", {"nombre": "mails"})),
            ("empiezo con la daily", ("empezar", {"nombre": "la daily"})),
            ("qué tengo", ("agenda", {})),
            ("cómo vengo", ("resumen", {})),
            ("historial", ("historial", {})),
            ("planificar el día", ("planificar", {"texto": ""})),
            ("la daily a las nueve y media", ("nueva", {"hora": "09:30", "empezar": False})),
            ("informe para después", ("nueva", {"empezar": False})),
        ],
        "duracion": [("informe como hora y media", (90, "informe")), ("mails media hora", (30, "mails")),
                     ("revisar algo", (None, "revisar algo"))],
        "hora": [("la daily a las 9:15", ("09:15", "la daily")), ("llamada a las tres", ("15:00", "llamada"))],
        "plan": ("reunión a las 10 una hora, después informe 30 minutos",
                 [("10:00", 60, "Reunión"), ("11:00", 30, "Informe")]),
    },
    "en": {
        "comandos": [
            ("check emails 20 minutes", ("nueva", {"titulo": "Check emails", "minutos": 20, "empezar": True})),
            ("add a task called budget review for half an hour",
             ("nueva", {"titulo": "Budget review", "minutos": 30})),
            ("I finished the report", ("terminar", {"nombre": "report"})),
            ("the report is done", ("terminar", {"nombre": "the report"})),
            ("done with emails", ("terminar", {"nombre": "emails"})),
            ("pause everything", ("pausar_todo", {})),
            ("pause emails", ("pausar", {"nombre": "emails"})),
            ("start the standup", ("empezar", {"nombre": "standup"})),
            ("back to the report", ("empezar", {"nombre": "report"})),
            ("what's left", ("agenda", {})),
            ("what do I have today", ("agenda", {})),
            ("how am I doing", ("resumen", {})),
            ("history", ("historial", {})),
            ("plan my day", ("planificar", {"texto": ""})),
            ("standup at nine thirty", ("nueva", {"titulo": "Standup", "hora": "09:30", "empezar": False})),
            ("call the client at 3pm", ("nueva", {"hora": "15:00", "empezar": False})),
            ("write the proposal later", ("nueva", {"empezar": False})),
            ("", ("nada", {})),
            # encontrados en la revisión: palabras comunes que no tienen que disparar otra cosa
            ("ah, call mom", ("nueva", {"titulo": "Call mom", "minutos": None})),
            ("write the summary report", ("nueva", {"titulo": "Write the summary report"})),
            ("history homework for 30 minutes", ("nueva", {"titulo": "History homework", "minutos": 30})),
            ("new task: history essay", ("nueva", {"titulo": "History essay"})),
            ("review pending invoices", ("nueva", {"titulo": "Review pending invoices"})),
            ("show my summary", ("resumen", {})),
            ("open history", ("historial", {})),
            ("pending tasks", ("agenda", {})),
            ("look at two options for the report", ("nueva", {"hora": None, "empezar": True})),
            ("meeting in an hour", ("nueva", {"minutos": None})),
            ("gym at 0", ("nueva", {"hora": None})),
        ],
        "duracion": [("quarterly report for an hour and a half", (90, "quarterly report")),
                     ("emails half an hour", (30, "emails")), ("deep work 2 hours", (120, "deep work")),
                     ("review a couple of hours", (120, "review")), ("inbox 15 mins", (15, "inbox")),
                     ("something", (None, "something"))],
        "hora": [("standup at 9:15", ("09:15", "standup")), ("call at three", ("15:00", "call")),
                 ("lunch at half past twelve", ("12:30", "lunch")), ("gym at 7 a.m.", ("07:00", "gym")),
                 ("review at 11 am", ("11:00", "review")), ("dentist at 12pm", ("12:00", "dentist")),
                 ("call at two, then emails", ("14:00", "call, then emails")),
                 ("lunch at one o'clock", ("13:00", "lunch")), ("look at two options", (None, "look at two options"))],
        "plan": ("meeting at 10 for an hour, then write the report 30 minutes, and then emails",
                 [("10:00", 60, "Meeting"), ("11:00", 30, "Write the report"), ("11:30", 30, "Emails")]),
    },
}


def correr(idioma):
    os.environ["LATIDO_IDIOMA"] = idioma
    os.environ.setdefault("LATIDO_DATOS", tempfile.mkdtemp())
    sys.path.insert(0, str(RAIZ))
    import voz
    ok = fallas = 0

    def check(nombre, cond, extra=""):
        nonlocal ok, fallas
        ok, fallas = (ok + 1, fallas) if cond else (ok, fallas + 1)
        print("OK   " if cond else "FALLA", f"[{idioma}]", nombre, "" if cond else extra)

    c = CASOS[idioma]
    for frase, (accion, datos) in c["comandos"]:
        a, d = voz.interpretar_comando(frase)
        bien = a == accion and all(d.get(k) == v for k, v in datos.items())
        check(f"{frase!r} -> {accion}", bien, f"salió {a} {d}")
    for frase, esperado in c["duracion"]:
        r = voz.extraer_duracion(frase)
        check(f"duración {frase!r}", r == esperado, r)
    for frase, esperado in c["hora"]:
        r = voz.extraer_hora(frase)
        check(f"hora {frase!r}", r == esperado, r)
    frase, esperado = c["plan"]
    plan = voz.plan_local(frase, datetime(2026, 12, 28, 9, 0))
    r = [(t["inicio"], t["minutos"], t["titulo"]) for t in plan["tareas"]]
    check(f"plan sin IA {frase!r}", r == esperado, r)
    tareas = [{"titulo": t} for t in (["Informe trimestral", "Revisar mails", "Daily"] if idioma == "es"
                                      else ["Quarterly report", "Check emails", "Standup"])]
    buscado = "el informe" if idioma == "es" else "the report"
    hallada = voz.buscar_tarea(buscado, tareas)
    check(f"buscar tarea {buscado!r}", hallada is tareas[0], hallada)
    check("buscar algo que no está devuelve None", voz.buscar_tarea("xyzzy", tareas) is None)
    sis, msg = voz.Planificador().armar_pedido("hola", [], None, datetime(2026, 12, 28, 9, 0))
    check("el pedido al planificador va en el idioma", ("in English" in sis) == (idioma == "en"), sis[:80])
    return ok, fallas


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--idioma":
        o, f = correr(sys.argv[2])
        print(f"__RES__ {o} {f}")
        sys.exit(0)
    tot_ok = tot_f = 0
    for idioma in ("es", "en"):
        r = subprocess.run([sys.executable, __file__, "--idioma", idioma], capture_output=True, text=True,
                           encoding="utf-8", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        salida = r.stdout + r.stderr
        print("\n".join(l for l in salida.splitlines() if not l.startswith("__RES__")))
        res = [l for l in salida.splitlines() if l.startswith("__RES__")]
        if not res:
            tot_f += 1
            continue
        o, f = map(int, res[0].split()[1:])
        tot_ok, tot_f = tot_ok + o, tot_f + f
    print(f"\n{tot_ok} OK, {tot_f} fallas")
    sys.exit(1 if tot_f else 0)
