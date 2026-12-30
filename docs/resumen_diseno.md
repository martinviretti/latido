# Latido: resumen de diseño

Foto de lo que tiene Latido hoy, en dos partes: **qué hace y cómo se usa** (diseño funcional) y **cómo está construido** (diseño técnico). Sale del código, de [`DOCUMENTACION.md`](../DOCUMENTACION.md) y del [`README.md`](../README.md). Las diferencias entre ellos están al final. Hay una versión interactiva, con los diagramas que se recorren paso a paso: [`diseno.html`](diseno.html).

> Estado: diciembre 2026, commit `e25db1f`. Windows 10/11, Python + PySide6.

---

# Parte 1: diseño funcional

## 1.1 Qué es, en una frase

Una columna chiquita al costado de la pantalla. Cada círculo es una tarea con su reloj, le hablás para manejarla y el personaje te muestra cómo viene tu enfoque. Todo corre en tu PC.

```mermaid
mindmap
  root((Latido))
    Tareas con reloj
      Círculo por tarea
      Estimado y lo que queda
      Avisos con botones
      Una tarea a la vez
    Voz local
      Ctrl+J mantener y hablar
      Crear, empezar, pausar, terminar
      Qué tengo, resumen
    Planificar el día
      Contás el día
      La IA arma el plan
      Plan local de respaldo
    Detector de enfoque
      Saltos entre programas
      En qué se fue tu día
      Reuniones, video, programa trabajando
      Lo normal para vos
    Panel
      Hoy, Enfoque, Semana
      Historial, Ajustes, Privacidad
    Privacidad
      Nunca contenido ni títulos
      Todo queda en tu PC
```

## 1.2 Las piezas que ve la persona

| Pieza | Cómo se abre | Para qué |
|---|---|---|
| **Columna** | Siempre visible, abajo a la derecha | Ver tus tareas y su tiempo de un vistazo |
| **Rótulos** | Pasar el mouse por la columna | Nombres, estado y botones ▶ ❚❚ ✓ |
| **Personaje** (Lati, corazón o Clawd) | Abajo de la columna | Su color es tu enfoque; click derecho abre el menú |
| **Tarjeta de tarea** | Click en un círculo | Editar título, descripción, estimado, avance; ver en qué programas se fue su tiempo |
| **Planificar el día** | `Ctrl+Alt+P` o menú | Contar el día y recibir un plan con horarios |
| **Avisos** | Solos, junto a la columna | Tiempo cumplido, hora de una tarea, "¿lo estabas mirando?", "¿seguís con…?" |
| **Panel** | Menú → Abrir Latido | Hoy, Enfoque, Semana, Historial, Ajustes, Privacidad |
| **Línea de tiempo** | Botón en Hoy, o decir "resumen" | El día tarea por tarea: estimado contra real y el programa más usado |
| **Extensión del navegador** (opcional) | Se carga en Edge o Chrome | Partir el navegador en Trabajo, IA, Video… |

## 1.3 Un día con Latido

```mermaid
flowchart TD
    A["Arranca Windows<br/>Latido se abre solo"] --> B{"¿Tenés plan?"}
    B -- "No" --> C["Ctrl+Alt+P<br/>contás el día"]
    C --> D["La IA propone tareas con hora<br/>(o el plan local)"]
    D --> E["Corregís y cargás"]
    B -- "Sí" --> F
    E --> F["Columna con las tareas"]
    F --> G["Ctrl+J: empezar el informe"]
    G --> H["Corre el reloj<br/>se pausan las demás"]
    H --> I{"Aviso"}
    I -- "Tiempo cumplido" --> J["✓ Terminar / +10 / +30 min"]
    I -- "Es su hora" --> K["▶ Empezar / En 15 min"]
    J --> F
    K --> F
    F --> L["Fin del día: panel Hoy<br/>en qué se fue tu día"]
    L --> M["Cada lunes: informe semanal<br/>y una meta chica"]
```

<!-- pasos
A | Prendés la PC y Latido se abre solo, con lo que quedó pendiente de ayer.
B, C, D, E | Si no tenés plan, con Ctrl+Alt+P contás el día. La IA propone tareas con hora (o el plan local, si no responde) y las corregís antes de cargarlas.
F | Las tareas quedan en la columna, cada una con su círculo.
G, H | Le decís "empezar el informe": corre su reloj y se pausan las demás.
I, J, K | Cuando se cumple el tiempo o llega la hora de otra tarea, un aviso con botones lo resuelve en un click.
L, M | Al final del día, el panel Hoy muestra en qué se fue tu día. Cada lunes llega el informe semanal con una meta chica.
-->

## 1.4 Ciclo de vida de una tarea

```mermaid
stateDiagram-v2
    [*] --> Planificada: crear (voz, Nueva o plan)
    Planificada --> EnCurso: ▶ Empezar
    EnCurso --> EnPausa: ❚❚ Pausar / empezar otra
    EnPausa --> EnCurso: ▶ Reanudar
    EnCurso --> Hecha: ✓ Terminar
    EnPausa --> Hecha: ✓ Terminar
    Planificada --> Hecha: Anotarla como hecha
    Hecha --> [*]
    EnCurso --> EnCurso: se pasó del estimado (rojo, +min)
```

<!-- pasos
Planificada | Toda tarea nace planificada: por voz, con + Nueva o desde el plan.
EnCurso | ▶ Empezar la pone en curso y arranca su reloj. Si se pasa del estimado, el círculo se pone rojo.
EnPausa | ❚❚ Pausar, o empezar otra con "De a una tarea", la deja en pausa. ▶ la reanuda.
Hecha | ✓ Terminar la cierra, esté en curso o en pausa. Una planificada también se puede anotar como hecha.
-->

| Cómo se ve el círculo | Estado |
|---|---|
| Borde punteado, número fijo | Planificada (el número es lo estimado) |
| Anillo que se vacía | En curso (el número es lo que queda) |
| Quieto con ❚❚ | En pausa |
| Rojo con `+7'` | Te pasaste |
| Aro ámbar | Planificada, y ya es su hora |

## 1.5 Hablarle: qué entiende

Se mantiene `Ctrl+J`, se habla y se suelta. La transcripción y la interpretación son locales.

| Decís | Acción |
|---|---|
| "revisar mails 20 minutos" | Crea la tarea y la empieza (si no decís tiempo: 30 min) |
| "reunión con Juan a las 16" / "…para después" | La crea planificada |
| "empezar el informe" | Empieza la más parecida y pausa las demás |
| "pausar los mails" / "pausar todo" | Pausa una o todas |
| "terminé el informe" | La marca hecha (si no existe: crearla o anotarla) |
| "qué tengo" / "resumen" / "historial" | Agenda / línea de tiempo / carpeta del historial |
| "planificar el día: …" | Abre el planificador con lo dicho |

Atajos: `Ctrl+J` hablar · `Ctrl+Alt+N` nueva tarea con micrófono · `Ctrl+Alt+P` planificar.

En inglés, la misma tabla sale de `voz_en.py`: "check emails 20 minutes", "standup at nine thirty", "start the report", "pause everything", "I finished the report", "what's left", "plan my day". Whisper escucha en el idioma de la interfaz.

## 1.6 Cómo decide si estás usando un programa

```mermaid
flowchart TD
    S["Cada segundo:<br/>¿qué programa está adelante?"] --> T{"¿Tocaste teclado o mouse<br/>hace menos de 15 s?"}
    T -- "Sí" --> U{"¿Mic o cámara en uso<br/>por otro programa?"}
    U -- "Sí" --> R["Reunión"]
    U -- "No" --> A["Activo"]
    T -- "No" --> D{"¿Menos de 2 min<br/>sin tocar nada?"}
    D -- "Sí" --> Q["En duda"]
    Q -- "volvés a tocar" --> A
    D -- "No" --> X{"¿Señales?"}
    X -- "Pantalla bloqueada<br/>o más de 3 h" --> F["Ausente: no cuenta"]
    X -- "Mic / cámara" --> R
    X -- "Sonido, video,<br/>pantalla completa<br/>o CPU del programa" --> M["Mirando"]
    X -- "Nada" --> F
    Q -. "pasa a pasivo" .-> M
    Q -. "te fuiste" .-> F
    M --> P{"¿Más de 20 min<br/>(90 en reunión)?"}
    P -- "Sí" --> PR["Pregunta:<br/>¿lo estabas mirando?"]
```

<!-- pasos
S, T | Cada segundo mira qué programa está adelante y si tocaste teclado o mouse en los últimos 15 s.
U, R, A | Si tocaste: con mic o cámara en uso por otro programa es Reunión; si no, Activo.
D, Q | Si no tocaste hace menos de 2 min, queda En duda: cuenta solo si volvés a tocar.
X, F, M | Pasados los 2 min, decide por las señales: bloqueo o más de 3 h es Ausente; sonido, video, pantalla completa o CPU es Mirando.
P, PR | Si estás Mirando mucho rato (20 min, 90 en reunión), te pregunta si lo estabas mirando.
-->

- **Saltos:** cambiar de programa y quedarte al menos 2 s. El color del personaje compara tus saltos por minuto de los últimos 10 min con **lo normal para vos**.
- **Lo normal para vos:** se calcula con tus primeras 25 h de uso (lunes a viernes). Si no querés esperar, elegís un perfil: 1,2 / 2,0 / 3,5 saltos por minuto.
- **Bloque de foco:** 20 min o más sin saltar de programa.

## 1.7 Qué mira y qué no

| Mira | Nunca mira |
|---|---|
| Nombre del programa de adelante (`excel.exe`) | Contenido de la pantalla |
| Mic, cámara y sonido en uso, y por qué programa | Títulos de ventanas |
| Pantalla bloqueada o completa | Lo que se dice o se ve |
| CPU del programa de adelante | La cámara (no la usa) |
| Con extensión: solo el **tipo** de sitio | Direcciones o páginas |

---

# Parte 2: diseño técnico

## 2.1 Mapa de módulos

```mermaid
flowchart LR
    subgraph App["Proceso Latido (pythonw)"]
        L["Latido.pyw<br/>UI y Control"]
        V["voz.py<br/>Voz + Planificador"]
        IA["ia.py<br/>proveedores de IA"]
        E["enfoque.py<br/>detector de enfoque"]
        P["presencia.py<br/>activo / reunión / mirando / ausente"]
        N["navegador.py<br/>receptor 127.0.0.1:47615"]
    end
    subgraph Motor["Proceso aparte"]
        VS["voz.py --servidor<br/>Whisper OpenVINO"]
    end
    subgraph Nav["Edge / Chrome"]
        EXT["extension_navegador<br/>background.js"]
    end
    subgraph Fuera["Fuera de Latido"]
        CC["Claude Code CLI<br/>claude -p"]
        API["API Anthropic /<br/>compatible OpenAI / Ollama"]
        WIN["Windows: foreground, input,<br/>registro de mic/cam, audio,<br/>medios, credenciales"]
    end
    subgraph Disco["Disco (en la PC)"]
        D1["datos/*.json"]
        D2["enfoque/*.json"]
        D3["historial/*.md"]
        D4["config.json"]
    end
    L --> V
    L --> IA
    L --> E
    L --> N
    E --> P
    E -. "categoría del sitio" .-> N
    E -. "al_contar: segundo de uso" .-> L
    V --> IA
    V <-->|"pipes: audio y texto JSON"| VS
    IA --> CC
    IA --> API
    IA --> WIN
    EXT -->|"POST {nav, cat}"| N
    P --> WIN
    E --> WIN
    L --> D1
    L --> D3
    L --> D4
    E --> D2
```

<!-- pasos
L, V, IA | Latido.pyw es la interfaz y el Control central. Usa voz.py para hablar y planificar, e ia.py para llamar a la IA.
VS | Whisper corre en otro proceso para que la voz no trabe la interfaz. Se hablan por pipes.
E, P, N, EXT | enfoque.py mide el uso con presencia.py. navegador.py recibe de la extensión solo el tipo de sitio.
CC, API, WIN | Afuera: Claude Code o una API para el plan, y Windows para el programa de adelante, el input y el audio.
D1, D2, D3, D4 | Todo se guarda en la PC: tareas, enfoque, historial y ajustes.
-->

## 2.2 Módulos

| Archivo | Líneas | Qué hace | Depende de |
|---|---|---|---|
| `Latido.pyw` | 5550 | Toda la UI (columna, rótulos, tarjetas, panel, avisos), el `Control` central, el día (`Dia`), atajos globales, historial `.md` | PySide6, numpy (sonidos), `voz`, `ia`, `enfoque`, `presencia`, `navegador` |
| `voz.py` | 727 | `Voz`: graba y manda audio al motor. `Planificador`: arma el pedido, llama a `ia`, valida el JSON o cae a `plan_local`. Interpreta comandos hablados | numpy, sounddevice, PySide6 (señales), openvino-genai (solo el motor), `ia` |
| `ia.py` | 390 | Proveedores con la misma interfaz `generar(sistema, mensaje) -> texto`. Elige el `claude.exe` más nuevo. Guarda las API keys en el Administrador de credenciales | Solo biblioteca estándar (urllib, subprocess, ctypes) |
| `enfoque.py` | 995 | Muestrea el programa de adelante cada segundo: saltos, tiempo por programa y tipo, "en duda", bloques de foco, línea base, informe semanal, metas | ctypes (user32/kernel32), `presencia`, `navegador` (opcional) |
| `presencia.py` | 297 | Sin input: decide reunión / mirando / ausente. Las señales caras se leen en un hilo cada 5 s | winreg, ctypes, pycaw + comtypes, winrt (medios), psutil (CPU) |
| `idioma.py` | 62 | `tr(texto, **datos)`: el español es la clave y el inglés sale de `idiomas/en.json`. El idioma se fija al arrancar (config `idioma`: auto/es/en). `elegir(es, en)` para listas y regex | `rutas` |
| `voz_en.py` | 203 | La gramática de voz en inglés (duraciones, horas con am/pm, comandos) y el pedido al planificador en inglés | Solo biblioteca estándar |
| `rutas.py` | 59 | Decide dónde va cada cosa: código, instalado (`%LOCALAPPDATA%\Latido`) o pruebas (`LATIDO_DATOS`). Cómo relanzar Latido o su motor de voz en otro proceso | Solo biblioteca estándar |
| `navegador.py` | 114 | Servidor HTTP mínimo en `127.0.0.1:47615`: recibe `{nav, cat}`, lo valida y guarda la última categoría por navegador | Solo biblioteca estándar (http.server) |
| `extension_navegador/` | 127 + 23 | MV3: mapea el dominio a una categoría **dentro del navegador** y manda solo la categoría. Opciones para dominios propios | APIs `tabs`, `alarms`, `storage` del navegador |

## 2.3 Ciclos que corren en `Control`

| Cada | Qué | Dónde |
|---|---|---|
| 40 ms | Animación y repintado de la columna | `Columna` |
| 1 s | Avisos: tiempo cumplido y hora de tareas | `Control._avisos` |
| 1 s | Muestreo del detector de enfoque | `Control._medir_enfoque` → `Enfoque.muestrear` |
| 1 min | Guardar enfoque a disco, detectar el cambio de día y revisar si seguís con la tarea | `Control._cada_minuto`, `_revisar_seguis` |
| A los 4 s de arrancar y después cada minuto | Línea base, informe semanal, metas, contexto para el planificador | `Control._revisar_enfoque` |
| Hilo propio | Atajos globales (`RegisterHotKey` + `GetAsyncKeyState` para "mantener") | `Atajos` |
| Hilo propio, cada 5 s solo si hace falta | Audio, medios, pantalla completa, CPU | `presencia.Senales` |

## 2.4 Flujo: hablarle a Latido

```mermaid
sequenceDiagram
    actor U as Persona
    participant AT as Atajos (hilo)
    participant C as Control
    participant V as Voz
    participant M as voz.py --servidor
    participant I as interpretar_comando
    participant D as Dia
    U->>AT: mantiene Ctrl+J
    AT->>C: disparo("hablar")
    C->>V: grabar(destino)
    V->>V: sounddevice, 16 kHz
    U->>AT: suelta Ctrl+J
    AT->>V: parar
    V->>M: línea JSON {id, n, pista} + audio float32
    M->>M: Whisper (NPU, GPU o CPU)
    M-->>V: {"ev":"texto", "txt": "..."}
    V-->>C: señal texto
    C->>I: interpretar
    I-->>C: acción y datos
    C->>D: nueva / empezar / pausar / terminar
    C-->>U: aviso con Deshacer
```

<!-- pasos
#1-4 | Mantenés Ctrl+J: el hilo de atajos avisa al Control y Voz empieza a grabar.
#5-7 | Soltás: Voz manda el audio al motor, que corre en otro proceso.
#8-10 | Whisper lo transcribe y el texto vuelve a Latido.
#11-14 | Se interpreta el comando, se aplica a las tareas del día y te avisa con Deshacer.
-->

El motor de voz corre en **otro proceso** (`voz.py --servidor`, prioridad baja) para que Whisper no trabe la interfaz. Se habla con él por stdin/stdout, y vigila al proceso padre para cerrarse si Latido muere. Si no se usa por 30 minutos se cierra ("dormida", libera ~1 GB) y `empezar()` lo vuelve a lanzar apenas apretás para hablar, así carga mientras hablás (medido: 5,5 a 17 s).

## 2.5 Flujo: planificar con cualquier IA

```mermaid
sequenceDiagram
    actor U as Persona
    participant VP as VentanaPlan
    participant PL as Planificador (hilo)
    participant IA as ia.crear(cfg)
    participant PR as Proveedor
    participant LO as plan_local
    U->>VP: cuenta el día
    VP->>PL: pedir(texto, pendientes)
    PL->>IA: proveedor elegido en Ajustes
    IA-->>PL: ClaudeCode / AnthropicAPI / CompatibleOpenAI
    PL->>PR: generar(SISTEMA, texto)
    alt responde JSON válido
        PR-->>PL: texto
        PL->>PL: extraer_json y _validar
    else error, timeout o JSON inválido
        PL->>LO: plan simple local
    end
    PL-->>VP: listo {tareas, dia, nota, origen}
    VP-->>U: propuesta para corregir y cargar
```

<!-- pasos
#1-2 | Contás el día y la ventana se lo pasa al Planificador, que corre en otro hilo.
#3-4 | Se crea el proveedor que elegiste en Ajustes.
#5-7 | Le manda tu texto con las reglas; si responde un JSON válido, se usa.
#8 | Si falla, tarda o el JSON no sirve, arma un plan simple local.
#9-10 | La propuesta vuelve a la ventana para que la corrijas y la cargues.
-->

| Proveedor | Conexión | Credencial |
|---|---|---|
| `claude_code` (por defecto) | `claude -p --output-format json`, sin tools, con el `claude.exe` **más nuevo** de la PC (PATH, winget, nativo o el de la app de escritorio) | Login de Claude Code (suscripción) |
| `anthropic` | HTTPS a `/v1/messages` | `ANTHROPIC_API_KEY` o Administrador de credenciales (`Latido/anthropic`) |
| `openai` | HTTP a `/v1/chat/completions` (OpenAI, OpenRouter, LM Studio, Ollama) | `OPENAI_API_KEY` o `Latido/openai`; local sin key |

## 2.6 Flujo: navegador por tipo de sitio

```mermaid
sequenceDiagram
    participant T as Pestaña activa
    participant X as background.js
    participant R as navegador.Receptor
    participant E as Enfoque.muestrear
    T->>X: onActivated / onUpdated / foco / alarma 30 s
    X->>X: dominio a categoría (lista + tus sitios)
    X->>R: POST /categoria {nav:"edge", cat:"video"} + X-Latido: 1
    R->>R: valida origen, header, tamaño y categoría
    Note over R: guarda (categoría, momento) por navegador
    E->>R: categoria("msedge.exe")
    R-->>E: "video" (si tiene menos de 75 s)
    E->>E: suma a "msedge.exe#video" (Edge · Video)
```

<!-- pasos
#1-2 | Cuando cambiás de pestaña, la extensión traduce el dominio a una categoría, dentro del navegador.
#3-4 | Manda solo la categoría al receptor local, que la valida y la guarda.
#5-7 | Cada segundo, el detector pregunta la categoría y suma el tiempo a "Edge · Video", por ejemplo.
-->

Defensas del receptor: solo escucha en `127.0.0.1`; rechaza `OPTIONS` (sin CORS) y los pedidos sin `X-Latido: 1` o con `Origin` de una web; cuerpo de 512 bytes como máximo; categorías de una lista cerrada. En incógnito la extensión no manda nada.

## 2.7 Datos en disco

Las rutas salen de `rutas.py`. Instalado, todo va a `%LOCALAPPDATA%\Latido` y la carpeta del programa no se toca. Desde el código, junto al código. En pruebas, al padre de `LATIDO_DATOS`.

| Ruta | Contenido | Lo escribe |
|---|---|---|
| `config.json` | Ajustes, atajos, vocabulario, proveedor de IA (sin keys) | `Latido.pyw` |
| `datos/AAAA-MM-DD.json` | Tareas del día con sus tramos de tiempo y los segundos por programa de cada una (`apps`) | `Dia` |
| `enfoque/AAAA-MM-DD.json` | Por minuto: saltos, activo, reunión, mirando, sin confirmar. Por programa: segundos, saltos, reunión | `Enfoque` |
| `enfoque/base.json`, `metas.json`, `aprendido.json`, `rutas.json` | Línea base, metas, respuestas aprendidas, ruta del .exe (solo para el logo) | `Enfoque` |
| `historial/AAAA-MM-DD.md`, `historial.md`, `enfoque-AAAA-MM-DD.md` | Día en markdown, índice, informe semanal | `Latido.pyw` |
| `latido.log` | Registro técnico | `registro()` |

Escritura atómica (`.tmp` y después replace); un archivo dañado se aparta con `.danado-…`. Al leer, `sanear_tarea`, `sanear_cfg` y `meta_valida` descartan o corrigen lo que tenga una forma rara (un JSON editado a mano o de otra versión), en vez de tumbar la app. Si no se puede escribir (disco lleno, sin permiso), `escribir_seguro` no rompe: lo anota y avisa en pantalla, como mucho una vez cada 10 minutos. El enfoque se borra a las 12 semanas. Todo esto está en `.gitignore`.

## 2.8 Dependencias

| Paquete | Para qué | Si falta |
|---|---|---|
| PySide6-Essentials | Toda la interfaz | No arranca |
| numpy | Audio y sonidos sintetizados | No arranca |
| sounddevice | Micrófono | Sin voz (el resto anda) |
| openvino-genai | Whisper local (NPU/GPU/CPU) | Sin voz |
| psutil | CPU del programa ("programa trabajando") | Sin esa señal |
| pycaw + comtypes | Qué programa está sonando | Sin señal de sonido |
| winrt-Windows.Media.Control (+ Foundation) | Qué se está reproduciendo | Sin señal de medios |
| Claude Code CLI (externo) | Proveedor por defecto del planificador | Plan local u otro proveedor |

`voz`, `enfoque`, `presencia` y `navegador` se importan dentro de `try`: si uno falla, Latido sigue sin esa parte.

## 2.9 Herramientas y pruebas

| Ruta | Qué hace |
|---|---|
| `pruebas/test_nav.py` | "En duda", navegador por categoría, programa trabajando, receptor HTTP |
| `pruebas/test_ia.py` | Proveedores con servidores falsos, credenciales, elección del `claude.exe` más nuevo |
| `pruebas/test_actividad.py` | Actividad por tarea (reparto entre tareas, segundos "en duda"), aviso "¿Seguís con…?", tarjeta, línea de tiempo e historial, offscreen |
| `pruebas/test_rutas.py` | Dónde guarda cada cosa: código, instalado (simulado) y pruebas |
| `pruebas/test_motor_voz.py` | Motor de voz con un Whisper falso: silencio y ruido no llegan al modelo, alucinaciones conocidas se descartan |
| `pruebas/test_comandos.py` | Lo que entiende al hablarle, en español y en inglés (69 casos) |
| `pruebas/test_idioma.py` | Que cada `tr()` tenga su inglés con los mismos campos |
| `pruebas/test_ajuste_idioma.py` | El selector de Ajustes: guarda y reinicia solo si cambia el idioma |
| `pruebas/test_pantallas_en.py` | Recorre todas las pantallas en inglés y falla si queda un texto en español |
| `pruebas/test_voz_dormir.py` | Con el modelo real: se duerme sin uso, libera la memoria, despierta al hablar y transcribe |
| `pruebas/test_robustez.py` | La app entera con datos rotos o con forma rara (día, config, enfoque), disco lleno y sin micrófono: arranca, se usa y no tira errores |
| `pruebas/test_primer_arranque.py` | Alguien nuevo, en español y en inglés: el saludo sale solo y entra en una pantalla chica, "Escribir una tarea" lleva a la primera tarea en curso y el saludo no se repite |
| `pruebas/test_ext.js` | Lógica de la extensión con node (categorías, envío, incógnito) |
| `herramientas/recorrido/` | Saca capturas offscreen con datos de ejemplo y arma `docs/recorrido.html` |
| `herramientas/empaquetar/` | `latido.spec` (PyInstaller, modo carpeta, modelo adentro), `probar_exe.py` (humo sin Python en el PATH), `latido.iss` (instalador por usuario) y `empaquetar.ps1`, que hace los tres pasos |
| `herramientas/reiniciar_latido.ps1` | Cierra Latido y su motor de voz y lo vuelve a abrir |

---

# Diferencias entre código y documentación

Al armar este resumen aparecieron 5 diferencias. **Ya están corregidas** en `DOCUMENTACION.md` y `README.md` (commit siguiente a `eaebc31`):

| # | Dónde | Qué decía | Cómo quedó |
|---|---|---|---|
| 1 | `README.md`, Instalar | El modelo de voz "pesa ~1 GB" | ~470 MB, más el caché de OpenVINO (~1,4 GB) que se arma en la PC |
| 2 | `DOCUMENTACION.md` §5 | "Nunca hay más de 3 avisos a la vez" | Máximo 3 de los que se cierran solos; los fijos no cuentan |
| 3 | `DOCUMENTACION.md` §6 Ajustes | Faltaba la sección Planificador | Agregada: proveedor, modelo, servidor, API key y Probar conexión |
| 4 | Tablas de archivos de ambos | Incompletas | Agregados `docs/`, `herramientas/`, `pruebas/`, `requirements.txt`, el script de reinicio y `CLAUDE.md` |
| 5 | Ambos | No decían que la voz corre aparte | Mencionan el proceso `voz.py --servidor` |

En lo importante ya coincidían: atajos, tiempos (2 s, 15 s, 2 min, 20/90 min, 25 h, 12 semanas), categorías del navegador, proveedores de IA y privacidad.
