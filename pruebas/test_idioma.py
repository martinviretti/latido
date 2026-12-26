"""Pruebas del idioma: ningún texto marcado con tr() se queda sin inglés.
Uso: python pruebas/test_idioma.py"""
import ast
import json
import os
import string
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
os.environ.setdefault("LATIDO_DATOS", tempfile.mkdtemp())
sys.path.insert(0, str(RAIZ))
ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    ok, fallas = (ok + 1, fallas) if cond else (ok, fallas + 1)
    print("OK   " if cond else "FALLA", nombre, "" if cond else extra)


FUENTES = [RAIZ / "Latido.pyw"] + sorted(p for p in RAIZ.glob("*.py"))
claves, no_literales = {}, []
for f in FUENTES:
    arbol = ast.parse(f.read_text("utf-8"))
    for n in ast.walk(arbol):
        if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute)) and \
                (getattr(n.func, "id", None) or getattr(n.func, "attr", None)) == "tr":
            if n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                claves.setdefault(n.args[0].value, f"{f.name}:{n.lineno}")
            else:
                no_literales.append(f"{f.name}:{n.lineno}")

EN = json.loads((RAIZ / "idiomas" / "en.json").read_text("utf-8"))


def campos(s):
    return {c for _, c, _, _ in string.Formatter().parse(s) if c is not None}


print(f"{len(claves)} textos marcados con tr(), {len(EN)} en idiomas/en.json\n")
check("tr() siempre recibe un texto fijo (si no, no se puede traducir)", not no_literales, no_literales[:10])
faltan = [f"{v}: {k!r}" for k, v in claves.items() if k not in EN or not EN[k].strip()]
check("todos los textos tienen inglés", not faltan, "\n      " + "\n      ".join(faltan[:40]))
malos = [k for k in claves if k in EN and campos(k) != campos(EN[k])]
check("el inglés tiene los mismos {campos} que el español", not malos, malos[:10])
acentos = [v for v in EN.values() if any(c in v for c in "áéíóúñ¿¡")]
check("el inglés no tiene restos de español (á é í ó ú ñ ¿ ¡)", not acentos, acentos[:10])
sobran = [k for k in EN if k not in claves]
check("en.json no tiene textos que ya no se usan", not sobran, sobran[:10])
check("hay textos marcados (la prueba no corre en vacío)", len(claves) > 0)

# --- la función tr en cada idioma (en procesos aparte: el idioma se fija al importar)
import subprocess  # noqa: E402


def probar(idioma, codigo):
    env = dict(os.environ, LATIDO_IDIOMA=idioma)
    r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(RAIZ)!r}); "
                        f"import idioma as I; {codigo}"], capture_output=True, text=True, env=env,
                       encoding="utf-8")
    return r.stdout.strip() or r.stderr.strip()


check("español: tr devuelve el mismo texto con los datos puestos",
      probar("es", "print(I.tr('Hola {n}', n=3), I.IDIOMA)") == "Hola 3 es")
if claves and EN:
    k = next(iter(k for k in claves if k in EN and not campos(k)), None)
    if k:
        check("inglés: tr traduce", probar("en", f"print(I.tr({k!r}))") == EN[k])
check("inglés: si falta la traducción se ve el español (nunca vacío)",
      probar("en", "print(I.tr('texto que no existe xyz'))") == "texto que no existe xyz")
check("idioma inválido: cae en el de Windows", probar("klingon", "print(I.IDIOMA)") in ("es", "en"))
check("elegir() respeta el idioma", probar("en", "print(I.elegir('a', 'b'))") == "b"
      and probar("es", "print(I.elegir('a', 'b'))") == "a")

print(f"\n{ok} OK, {fallas} fallas")
sys.exit(1 if fallas else 0)
