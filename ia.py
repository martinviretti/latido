"""
Proveedores de IA para el planificador de Latido.

Todos cumplen lo mismo: `generar(sistema, mensaje) -> texto`. El planificador
(voz.py) arma el pedido, elige el proveedor con `crear(cfg)` y valida el JSON
que vuelve. Si algo falla, el planificador cae al plan local: nunca te quedás
sin plan.

Proveedores:
- "claude_code": tu Claude Code (`claude -p`), con el login de tu suscripción.
  Es el uso automatizado que Anthropic documenta para el CLI.
- "anthropic":   API de Anthropic con tu API key (pago por uso).
- "openai":      cualquier endpoint compatible con OpenAI (/v1/chat/completions):
  OpenAI, OpenRouter, LM Studio u Ollama en tu PC (sin key).

Las API keys NUNCA van a config.json: se leen de una variable de entorno o del
Administrador de credenciales de Windows (ver `leer_key` / `guardar_key`).
Sin dependencias: HTTP con urllib y el almacén de Windows con ctypes.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from idioma import elegir, tr

SIN_VENTANA = 0x08000000  # CREATE_NO_WINDOW
TIMEOUT = 150             # segundos: lo que espera el planificador como mucho

PROVEEDORES = {
    "claude_code": {"nombre": "Claude Code", "corto": "Claude",
                    "ayuda": tr("Usa tu Claude Code instalado (claude -p) con tu suscripción. Sin costo extra."),
                    "modelo": "sonnet", "url": "", "key": False, "env": ""},
    "anthropic": {"nombre": tr("API de Anthropic"), "corto": "Claude (API)",
                  "ayuda": tr("Llama directo a la API con tu API key. Se paga por uso."),
                  "modelo": "claude-sonnet-5-5", "url": "https://api.anthropic.com",
                  "key": True, "env": "ANTHROPIC_API_KEY"},
    "openai": {"nombre": tr("Compatible OpenAI"), "corto": tr("la IA"),
               "ayuda": tr("OpenAI, OpenRouter o un modelo local (Ollama, LM Studio). "
                           "Para uno local no hace falta key: nada sale de tu PC."),
               "modelo": "llama3.2", "url": "http://localhost:11434/v1",
               "key": True, "env": "OPENAI_API_KEY"},
}
DEFECTO = "claude_code"


class ErrorIA(RuntimeError):
    """Un fallo legible del proveedor (va a la nota del plan y al log)."""


# ====================================================================== config
def config(cfg_ia):
    """Normaliza cfg["ia"]: {"proveedor", y por proveedor {"modelo", "url"}}."""
    cfg_ia = cfg_ia if isinstance(cfg_ia, dict) else {}
    prov = cfg_ia.get("proveedor") if cfg_ia.get("proveedor") in PROVEEDORES else DEFECTO
    out = {"proveedor": prov}
    for k, p in PROVEEDORES.items():
        sub = cfg_ia.get(k) if isinstance(cfg_ia.get(k), dict) else {}
        out[k] = {"modelo": str(sub.get("modelo") or p["modelo"]).strip(),
                  "url": str(sub.get("url") or p["url"]).strip().rstrip("/")}
    return out


def nombre(cfg_ia, corto=False):
    p = PROVEEDORES[config(cfg_ia)["proveedor"]]
    return p["corto"] if corto else p["nombre"]


# ====================================================================== credenciales
class _BovedaWindows:
    """Administrador de credenciales de Windows (credenciales genéricas), vía advapi32."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as W
        self.c = ctypes

        class CRED(ctypes.Structure):
            _fields_ = [("Flags", W.DWORD), ("Type", W.DWORD), ("TargetName", W.LPWSTR),
                        ("Comment", W.LPWSTR), ("LastWritten", W.FILETIME),
                        ("CredentialBlobSize", W.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                        ("Persist", W.DWORD), ("AttributeCount", W.DWORD), ("Attributes", ctypes.c_void_p),
                        ("TargetAlias", W.LPWSTR), ("UserName", W.LPWSTR)]
        self.CRED = CRED
        a = ctypes.WinDLL("advapi32", use_last_error=True)
        self.CredReadW = a.CredReadW
        self.CredReadW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.POINTER(ctypes.POINTER(CRED))]
        self.CredReadW.restype = W.BOOL
        self.CredWriteW = a.CredWriteW
        self.CredWriteW.argtypes = [ctypes.POINTER(CRED), W.DWORD]
        self.CredWriteW.restype = W.BOOL
        self.CredDeleteW = a.CredDeleteW
        self.CredDeleteW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD]
        self.CredDeleteW.restype = W.BOOL
        self.CredFree = a.CredFree
        self.CredFree.argtypes = [ctypes.c_void_p]

    def leer(self, nombre):
        c = self.c
        p = c.POINTER(self.CRED)()
        if not self.CredReadW(nombre, 1, 0, c.byref(p)):  # 1 = CRED_TYPE_GENERIC
            return None
        try:
            n = p.contents.CredentialBlobSize
            return bytes(p.contents.CredentialBlob[:n]).decode("utf-16-le") if n else ""
        finally:
            self.CredFree(p)

    def guardar(self, nombre, valor):
        c = self.c
        blob = valor.encode("utf-16-le")
        buf = (c.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = self.CRED(Type=1, TargetName=nombre, CredentialBlobSize=len(blob),
                         CredentialBlob=c.cast(buf, c.POINTER(c.c_ubyte)),
                         Persist=2, UserName="Latido")  # 2 = CRED_PERSIST_LOCAL_MACHINE
        if not self.CredWriteW(c.byref(cred), 0):
            raise ErrorIA(tr("no pude guardar la key (error {codigo})", codigo=c.get_last_error()))

    def borrar(self, nombre):
        self.CredDeleteW(nombre, 1, 0)


class _BovedaMemoria:
    """Para pruebas o si no hay Windows: vive solo mientras corre el proceso."""

    def __init__(self):
        self.d = {}

    def leer(self, nombre):
        return self.d.get(nombre)

    def guardar(self, nombre, valor):
        self.d[nombre] = valor

    def borrar(self, nombre):
        self.d.pop(nombre, None)


try:
    BOVEDA = _BovedaWindows() if sys.platform == "win32" else _BovedaMemoria()
except Exception:  # pragma: no cover
    BOVEDA = _BovedaMemoria()


def _destino(prov):
    return f"Latido/{prov}"


def leer_key(prov):
    """La variable de entorno manda; si no está, el Administrador de credenciales."""
    p = PROVEEDORES.get(prov, {})
    if p.get("env") and os.environ.get(p["env"], "").strip():
        return os.environ[p["env"]].strip()
    try:
        return (BOVEDA.leer(_destino(prov)) or "").strip()
    except Exception:
        return ""


def origen_key(prov):
    """'entorno' | 'guardada' | '' (para mostrar en Ajustes, sin mostrar la key)."""
    p = PROVEEDORES.get(prov, {})
    if p.get("env") and os.environ.get(p["env"], "").strip():
        return "entorno"
    try:
        return "guardada" if BOVEDA.leer(_destino(prov)) else ""
    except Exception:
        return ""


def guardar_key(prov, valor):
    valor = (valor or "").strip()
    if not valor:
        raise ErrorIA(tr("la key está vacía"))
    BOVEDA.guardar(_destino(prov), valor)


def borrar_key(prov):
    BOVEDA.borrar(_destino(prov))


# ====================================================================== proveedores
class Proveedor:
    id = ""

    def __init__(self, modelo="", url="", key=""):
        self.modelo, self.url, self.key = modelo, url, key

    def generar(self, sistema, mensaje, timeout=TIMEOUT):
        raise NotImplementedError

    def cancelar(self):
        """Corta lo que esté en curso, si se puede (el planificador igual descarta la respuesta)."""


def _version(texto):
    """"2.1.345 (Claude Code)" -> (2, 1, 345); () si no se entiende."""
    import re
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", texto or "")
    return tuple(int(x) for x in m.groups()) if m else ()


def candidatos_claude():
    """[(versión, ruta)] de todos los Claude Code que hay en la PC: el del PATH, el de winget,
    el instalador nativo y el que trae la app de escritorio de Claude (siempre al día)."""
    vistos, res = set(), []
    sueltos = [shutil.which("claude"),
               Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links" / "claude.exe",
               Path.home() / ".local" / "bin" / "claude.exe"]
    for c in sueltos:
        if not c or not Path(c).exists():
            continue
        r = str(Path(c).resolve())
        if r.lower() in vistos:
            continue
        vistos.add(r.lower())
        try:  # la versión de estos solo se sabe preguntándole
            out = subprocess.run([str(c), "--version"], capture_output=True, timeout=15,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            v = _version(out.decode("utf-8", "replace"))
        except Exception:
            v = ()
        res.append((v, str(c)))
    app = Path(os.environ.get("APPDATA", "")) / "Claude" / "claude-code"
    if app.is_dir():  # la de la app trae la versión en el nombre de la carpeta
        for exe in app.glob("*/*/claude.exe"):
            if str(exe.resolve()).lower() not in vistos:
                res.append((_version(exe.parent.parent.name), str(exe)))
    return res


_EXE = {"ruta": None, "t": 0.0}


def exe_claude():
    """El Claude Code más nuevo que haya (la empresa puede exigir una versión mínima y el
    del PATH puede estar viejo si winget no lo deja actualizar). Se recalcula cada 10 min."""
    if _EXE["ruta"] and time.time() - _EXE["t"] < 600 and Path(_EXE["ruta"]).exists():
        return _EXE["ruta"]
    c = candidatos_claude()
    _EXE["ruta"] = max(c, key=lambda x: x[0])[1] if c else None
    _EXE["t"] = time.time()
    return _EXE["ruta"]


class ClaudeCode(Proveedor):
    id = "claude_code"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._proc = None

    def generar(self, sistema, mensaje, timeout=TIMEOUT):
        exe = exe_claude()
        if not exe:
            raise ErrorIA(tr("no encontré el comando claude"))
        tmp = Path(tempfile.gettempdir()) / "latido_claude"
        tmp.mkdir(exist_ok=True)
        cmd = [exe, "-p", "--model", self.modelo or "sonnet", "--effort", "low", "--tools", "",
               "--strict-mcp-config", "--no-session-persistence", "--setting-sources", "project",
               "--disable-slash-commands", "--output-format", "json", "--system-prompt", sistema]
        self._proc = subprocess.Popen(cmd, cwd=str(tmp), stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      creationflags=SIN_VENTANA)
        try:
            out, err = self._proc.communicate(mensaje.encode("utf-8"), timeout=timeout)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            raise ErrorIA(tr("Claude tardó demasiado"))
        finally:
            self._proc = None
        try:
            envoltorio = json.loads(out.decode("utf-8", "replace"))
        except ValueError:  # no devolvió JSON: el motivo suele venir por stderr (versión vieja, sin login…)
            motivo = next((l.strip() for l in err.decode("utf-8", "replace").splitlines() if l.strip()), "")
            raise ErrorIA(f"Claude Code: {motivo[:200]}" if motivo else
                          tr("Claude Code no respondió (¿está logueado?)"))
        if envoltorio.get("is_error"):
            raise ErrorIA(str(envoltorio.get("result") or tr("error de Claude"))[:200])
        return str(envoltorio.get("result", ""))

    def cancelar(self):
        p, self._proc = self._proc, None
        if p is not None:
            try:
                p.kill()
            except Exception:
                pass


def _post(url, cuerpo, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(cuerpo).encode("utf-8"),
                                 headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        try:
            det = json.loads(e.read().decode("utf-8", "replace"))
            det = (det.get("error") or {}).get("message") if isinstance(det.get("error"), dict) \
                else det.get("error") or det
        except Exception:
            det = ""
        raise ErrorIA(f"HTTP {e.code}" + (f": {str(det)[:160]}" if det else ""))
    except urllib.error.URLError as e:
        raise ErrorIA(tr("no me pude conectar ({motivo})", motivo=e.reason))
    except TimeoutError:
        raise ErrorIA(tr("tardó demasiado"))
    except ValueError:
        raise ErrorIA(tr("respuesta que no es JSON"))


class AnthropicAPI(Proveedor):
    id = "anthropic"

    def generar(self, sistema, mensaje, timeout=TIMEOUT):
        if not self.key:
            raise ErrorIA(tr("falta la API key de Anthropic"))
        d = _post(f"{self.url or PROVEEDORES['anthropic']['url']}/v1/messages",
                  {"model": self.modelo, "max_tokens": 2000, "system": sistema,
                   "messages": [{"role": "user", "content": mensaje}]},
                  {"x-api-key": self.key, "anthropic-version": "2023-06-01"}, timeout)
        partes = [b.get("text", "") for b in d.get("content") or [] if isinstance(b, dict)
                  and b.get("type") == "text"]
        if not partes:
            raise ErrorIA(tr("la API no devolvió texto"))
        return "".join(partes)


class CompatibleOpenAI(Proveedor):
    id = "openai"

    def generar(self, sistema, mensaje, timeout=TIMEOUT):
        if not self.url:
            raise ErrorIA(tr("falta la URL del servidor"))
        if not self.modelo:
            raise ErrorIA(tr("falta el modelo"))
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        d = _post(f"{self.url}/chat/completions",
                  {"model": self.modelo, "temperature": 0.2,
                   "messages": [{"role": "system", "content": sistema},
                                {"role": "user", "content": mensaje}]}, headers, timeout)
        try:
            return str(d["choices"][0]["message"]["content"] or "")
        except (KeyError, IndexError, TypeError):
            raise ErrorIA(tr("respuesta sin texto"))


CLASES = {"claude_code": ClaudeCode, "anthropic": AnthropicAPI, "openai": CompatibleOpenAI}


def crear(cfg_ia):
    """El proveedor elegido en Ajustes, con su modelo, URL y key."""
    c = config(cfg_ia)
    prov = c["proveedor"]
    key = leer_key(prov) if PROVEEDORES[prov]["key"] else ""
    return CLASES[prov](c[prov]["modelo"], c[prov]["url"], key)


# ====================================================================== utilidades
def extraer_json(texto):
    """El primer objeto JSON del texto (tolera ```json ... ``` y texto alrededor)."""
    texto = str(texto or "")
    a, b = texto.find("{"), texto.rfind("}")
    if a < 0 or b < a:
        raise ErrorIA(tr("la respuesta no trae un plan"))
    try:
        return json.loads(texto[a:b + 1])
    except ValueError:
        raise ErrorIA(tr("la respuesta trae un JSON roto"))


def probar(cfg_ia, timeout=60):
    """Prueba de conexión para Ajustes: (ok, mensaje legible)."""
    t0 = time.monotonic()
    try:
        p = crear(cfg_ia)
        r = p.generar('Respondé solo con este JSON, sin nada más: {"ok": true}',
                      "Prueba de conexión de Latido.", timeout=timeout)
        extraer_json(r)
    except Exception as e:
        return False, str(e) or type(e).__name__
    seg = f"{time.monotonic() - t0:.1f}".replace(".", elegir(",", "."))
    return True, tr("Responde bien · {segundos} s", segundos=seg)
