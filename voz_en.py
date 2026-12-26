"""
English grammar for Latido's voice commands and planner (the Spanish one lives in voz.py).

Same contract as the Spanish functions: voz.py calls these when the interface is in English.
Everything runs locally and instantly; no AI involved.
"""
import json
import re
import unicodedata

NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
       "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
       "twenty five": 25, "twenty-five": 25, "thirty": 30, "forty": 40, "forty five": 45,
       "forty-five": 45, "fifty": 50, "ninety": 90}
# "a"/"an" solo cuentan en frases fijas ("an hour"): si no, "ah, call mom" sería "a h" = una hora
_N = r"(\d+(?:[.,]5)?|" + "|".join(sorted((k for k in NUM if k not in ("a", "an")), key=len, reverse=True)) + r")"
# sin "in": "meeting in an hour" es "dentro de una hora", no "una hora de duración"
_APROX = r"(?:(?:about|around|roughly|approximately|approx|for|like|maybe)\s+)*"
VACIAS = {"the", "a", "an", "of", "to", "for", "with", "on", "in", "and", "or", "my", "at", "by", "it"}
# where a spoken day plan is split into tasks
CORTES = (r"(?<!\d)[,;.\n]+|\b(?:and\s+)?(?:then|after that|afterwards|later)\b"
          r"|\band\s+(?=at\s+\d|at\s+(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b)")


def _num(s):
    s = s.strip().lower()
    return NUM[s] if s in NUM else float(s.replace(",", "."))


def normalizar(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.replace("\u2019", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s:']", " ", s)).strip()


def _quitar(texto, m):
    resto = texto[:m.start()] + " " + texto[m.end():]
    resto = re.sub(r"\s+([,.;])", r"\1", resto)  # "call , then" -> "call, then"
    return re.sub(r"\s{2,}", " ", resto).strip(" ,.")


def extraer_duracion(texto):
    """'quarterly report for an hour and a half' -> (90, 'quarterly report')."""
    reglas = [
        (_APROX + r"(?:an?\s+|one\s+)?hour\s+and\s+a\s+half", lambda m: 90),
        (_APROX + _N + r"\s+and\s+a\s+half\s+hours?", lambda m: _num(m.group(1)) * 60 + 30),
        (_APROX + r"(?:a\s+)?couple\s+(?:of\s+)?hours", lambda m: 120),
        (_APROX + r"half\s+an?\s+hour", lambda m: 30),
        (_APROX + r"(?:a\s+)?quarter\s+(?:of\s+an?\s+)?hour", lambda m: 15),
        (_APROX + _N + r"(?:\s*(?:h|hrs?)\b|\s*hours?\b)", lambda m: _num(m.group(1)) * 60),
        (_APROX + r"(?:an?|one)\s+hour\b", lambda m: 60),
        (_APROX + _N + r"\s*(?:minutes?\b|mins?\b|')", lambda m: _num(m.group(1))),
    ]
    for patron, fn in reglas:
        # "in an hour" es "dentro de una hora", no una duración
        m = re.search(r"(?<![\w:])(?<!\bin\s)" + patron, texto, re.I)
        if m:
            try:
                minutos = int(round(fn(m)))
            except (ValueError, KeyError):
                continue
            return max(5, min(720, minutos)), _quitar(texto, m)
    return None, texto


_HORAS = r"(\d{1,2}|" + "|".join(k for k in NUM if NUM[k] <= 12 and k not in ("a", "an")) + r")"
_AMPM = r"(?:\s*([ap])\.?\s*m\.?)?"


def extraer_hora(texto):
    """'standup at nine thirty' -> ('09:30', 'standup'). Also 'at 3pm', 'at half past two'."""
    m = re.search(r"\bat\s+(half|quarter)\s+past\s+" + _HORAS + _AMPM + r"(?![\w])", texto, re.I)
    if m:
        h, mi, ampm = m.group(2), 30 if m.group(1).lower() == "half" else 15, m.group(3)
    else:
        m = re.search(r"\bat\s+" + _HORAS +
                      r"(?:\s*[:.]\s*(\d{2})|\s+(thirty|fifteen|forty[\s-]five)|\s+o'?\s*clock)?" + _AMPM +
                      r"(?![\w])", texto, re.I)
        if not m:
            return None, texto
        sigue = texto[m.end():].lstrip()
        if not (m.group(2) or m.group(3) or m.group(4) or re.search(r"o'?\s*clock", m.group(0), re.I)):
            # "at two options": no es una hora. Vale si termina ahí o sigue algo de agenda
            if m.group(1).isalpha() and sigue and not re.match(
                    r"(?:[,.;]|for\b|and\b|then\b|today\b|tomorrow\b|until\b|to\b|sharp\b)", sigue, re.I):
                return None, texto
            if m.group(1).isdigit() and int(m.group(1)) == 0:
                return None, texto  # "at 0" no es una hora
        extra = (m.group(3) or "").lower().replace("-", " ")
        mi = int(m.group(2)) if m.group(2) else {"thirty": 30, "fifteen": 15, "forty five": 45}.get(extra, 0)
        h, ampm = m.group(1), m.group(4)
    try:
        h = int(_num(h))
    except (ValueError, KeyError):
        return None, texto
    if ampm:
        if ampm.lower() == "p" and h < 12:
            h += 12
        elif ampm.lower() == "a" and h == 12:
            h = 0
    elif h < 7:  # "at 3" on a workday means the afternoon
        h += 12
    if not (0 <= h < 24 and 0 <= mi < 60):
        return None, texto
    return f"{h:02d}:{mi:02d}", _quitar(texto, m)


_RELLENO = re.compile(r"^(?:and\s+|so\s+|well\s*,?\s*|um+\s*,?\s*|uh+\s*,?\s*|ah+\s*,?\s*|oh\s*,\s*|okay\s*,?\s*|ok\s*,\s*|today\s+|then\s+|"
                      r"after\s+that\s*,?\s*|first\s+|i\s+have\s+to\s+|i\s+need\s+to\s+|i\s+want\s+to\s+|"
                      r"i'?m\s+going\s+to\s+|i'?ll\s+|i\s+will\s+|need\s+to\s+|have\s+to\s+|gotta\s+|"
                      r"in\s+the\s+(?:morning|afternoon)\s*,?\s*|work\s+on\s+|do\s+(?:the\s+|my\s+)?)", re.I)


def limpiar_titulo(s):
    s = s.strip(" ,.;:?!")
    anterior = None
    while anterior != s:
        anterior = s
        s = _RELLENO.sub("", s).strip(" ,.")
    s = re.sub(r"^(?:the|a|an|my)\s+", "", s, flags=re.I)
    return (s[:1].upper() + s[1:]) if s else s


def interpretar_tarea(texto):
    hora, resto = extraer_hora(texto)
    minutos, resto = extraer_duracion(resto)
    return limpiar_titulo(resto) or limpiar_titulo(texto), minutos, hora


_EMPEZAR = r"(?:start(?:ing)?|begin|resume|continue|back\s+to|let'?s\s+start|i'?m\s+starting|now\s+starting)"
_PAUSAR = r"(?:pause|stop|hold)"
_TERMINAR = r"(?:finish(?:ed)?|done\s+with|i'?m\s+done\s+with|completed?|close|wrap\s+up|wrapped\s+up)"


def interpretar_comando(texto):
    """What you said -> (action, data). Same actions as the Spanish version."""
    n = normalizar(texto)
    if not n:
        return "nada", {}
    pedido = r"^(?:show\s+(?:me\s+)?|open\s+)?(?:my\s+|the\s+|today'?s\s+)?"
    if re.search(r"\b(?:how am i doing|how'?s my day|what did i do|how did (?:it|today) go)\b", n) or \
            re.fullmatch(pedido + r"summary", n):
        return "resumen", {}
    if re.fullmatch(pedido + r"history", n):
        return "historial", {}
    if re.search(r"\b(?:what do i have|what'?s left|whats left|what'?s next|whats next|my agenda|"
                 r"my schedule|what'?s on|whats on)\b", n) or re.fullmatch(pedido + r"pending(?: tasks)?", n):
        return "agenda", {}
    if re.search(r"\b(?:plan (?:my|the) day|plan today|organi[sz]e (?:my|the) day|day plan)\b", n):
        resto = re.sub(r"^.*?\b(?:plan|organi[sz]e)\s+(?:my|the)?\s*(?:day|today)\b\s*:?\s*", "", n)
        return "planificar", {"texto": texto if len(resto.split()) >= 4 else ""}
    if re.search(_PAUSAR + r"\s+(?:everything|all|all tasks|all my tasks)\b", n):
        return "pausar_todo", {}
    m = re.match(r"^(?:i\s+)?(?:just\s+)?" + _TERMINAR + r"\s+(?:with\s+)?(?:the\s+)?(.+)$", n)
    if m:
        return "terminar", {"nombre": m.group(1)}
    m = re.match(r"^(.+?)\s+(?:is\s+)?(?:done|finished|complete|completed)$", n)
    if m:
        return "terminar", {"nombre": m.group(1)}
    m = re.match(r"^" + _PAUSAR + r"\s+(?:the\s+)?(.+)$", n)
    if m:
        return "pausar", {"nombre": m.group(1)}
    m = re.match(r"^(?:now\s+)?" + _EMPEZAR + r"\s+(?:with\s+|on\s+)?(?:the\s+)?(.+)$", n)
    if m:
        return "empezar", {"nombre": m.group(1), "texto": texto}
    # default: a new task (from the original text, to keep capitals)
    despues = bool(re.search(r"\b(?:for later|later|tomorrow|planned|afterwards)\b", n))
    _, minutos, hora = interpretar_tarea(texto)
    m = re.search(r"\b(?:called|named|titled|with the (?:name|title))\s+(.+)$", texto, re.I)
    t = m.group(1) if m else texto
    t = re.sub(r"^\s*(?:i\s+want\s+to|i'?d\s+like\s+to|i\s+need\s+to|i\s+have\s+to|i'?m\s+going\s+to|let'?s)?\s*"
               r"(?:add|create|make|new|log|note)?\s*(?:a\s+)?(?:new\s+task|task)?\b\s*:?\s*", "", t, flags=re.I)
    t = re.sub(r"\b(?:right now|now)\b\s*,?", "", t, flags=re.I)
    titulo, _m, _h = interpretar_tarea(t)
    titulo = re.sub(r"\s*\b(?:for later|later|tomorrow)\b", "", titulo, flags=re.I)
    titulo = re.sub(r"^(?:to|for|of)\s+", "", titulo.strip(" ,.;"), flags=re.I).strip(" ,.;")
    titulo = (titulo[:1].upper() + titulo[1:]) if titulo else titulo
    return "nueva", {"titulo": titulo, "minutos": minutos, "hora": hora, "empezar": not (despues or hora)}


SISTEMA = """You are Latido's planner, inside a task app. The user tells you by voice (automatically \
transcribed, so it may have transcription errors) what they want to do. You return their day plan.
Rules:
- Don't ask questions. If something is missing, assume something reasonable and say so in "nota".
- It is now {ahora}. If planning today, nothing starts before {desde}. If it's already late (after \
19:00) or they talk about tomorrow, plan for tomorrow ("dia": "manana") starting at 09:00 unless they \
say another time.
- Keep exactly the times, order and durations they said. If they didn't give a duration, estimate a \
realistic one for that task.
- No overlaps, unless they ask to do things at the same time.
- Don't add tasks they didn't mention (no lunch, breaks or buffers) unless they ask.
- Unless they say otherwise, the workday ends at 18:00.
- "titulo": short (max 6 words), in English, capitalized. Fix obvious transcription errors.
- "desc": any detail they gave about that task, or "" if none.
- Pending tasks they already have: {pendientes}. If they mention one of those, return it with its \
"id" and title; if they don't mention it, leave it out.
Reply ONLY with a JSON object, no markdown or text around it (keep the keys exactly as shown, in \
Spanish; "dia" is "hoy" for today or "manana" for tomorrow):
{{"dia": "hoy", "tareas": [{{"id": "", "titulo": "...", "desc": "", "inicio": "HH:MM", \
"minutos": 30}}], "nota": "one short, friendly sentence to the user, in English, with what you \
assumed; if you planned for tomorrow, say so"}}"""


def armar_pedido(contexto, texto, pendientes, plan_actual, ahora, desde):
    pend = "; ".join(json.dumps({"id": p["id"], "titulo": p["titulo"], "minutos": p["estimado"]},
                                ensure_ascii=False) for p in pendientes) or "none"
    sistema = SISTEMA.format(ahora=f"{ahora:%A %Y-%m-%d %H:%M}", desde=desde, pendientes=pend)
    if contexto:
        sistema += "\n- " + contexto
    if plan_actual is None:
        msg = f"What the user told me:\n{texto}"
    else:
        msg = (f"Current plan (JSON):\n{json.dumps(plan_actual, ensure_ascii=False)}\n\n"
               f"Change the user asks for:\n{texto}\n\n"
               "Return the COMPLETE corrected plan, in the same format.")
    return sistema, msg
