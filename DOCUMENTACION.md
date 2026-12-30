# Latido — documentación

Latido es una columna chiquita al costado de la pantalla. Ahí ves tus tareas del día con su tiempo, le hablás para manejarlas y te muestra cómo viene tu enfoque. Todo corre en tu PC: la voz se transcribe localmente, y el detector de enfoque mira qué programa usás, nunca qué hay adentro.

> Recorrido interactivo con capturas reales: [`docs/recorrido.html`](docs/recorrido.html)

---

## 1. La columna

Es lo que ves siempre, abajo a la derecha. **Cada círculo es una tarea.** Abajo de todo está el personaje: **Lati**, un corazoncito pixelado (o un corazón que late, o Clawd, si lo cambiás en Ajustes).

| Cómo se ve el círculo | Qué significa |
|---|---|
| Borde punteado, número fijo | **Planificada**: todavía no empezó. El número es lo que estimaste. |
| Anillo que se va vaciando | **En curso**: el número es lo que **le queda**. |
| Quieto, con ❚❚ | **En pausa**. Tocalo para seguir. |
| Rojo, con `+7'` | **Te pasaste** de lo estimado, en esos minutos. |
| Aro ámbar alrededor | **Ya es su hora**: era una tarea planificada para este horario. |

**El color del personaje es tu enfoque ahora** (últimos 10 minutos):

- **Verde**: enfocado, saltás entre programas menos de lo normal para vos.
- **Ámbar**: saltando más que de costumbre.
- **Rojo**: muy disperso.
- **Gris**: no estás usando la compu.
- **Con auriculares**: estás en una reunión o mirando un video.

**Pasá el mouse por la columna** y aparecen los rótulos. Cada tarea muestra su nombre, su estado y los botones ▶ / ❚❚ / ✓. Abajo hay un resumen ("2 hechas · 1h06m en tareas") y un botón **?** que explica cómo leer la columna.

**Click en un círculo** abre la tarjeta de la tarea (ver 3). **Click derecho** abre su menú: pausar, empezar, terminar, ver detalle.

**Click derecho en el personaje** abre el menú general:

- Hablarle a Latido
- Nueva tarea
- Planificar el día
- Pausar todo
- Abrir Latido
- Cómo leer Latido
- Salir

---

## 2. Hablarle (voz)

| Atajo | Qué hace |
|---|---|
| **Ctrl+J** (mantener) | Walkie-talkie: mantenelo apretado, hablá, soltá. Si lo tocás y soltás rápido, corta solo cuando te callás. |
| **Ctrl+Alt+N** | Nueva tarea con el micrófono ya abierto. |
| **Ctrl+Alt+P** | Planificar el día hablando. |

La voz se transcribe **en tu PC** con Whisper, usando la NPU de la notebook si hay, y si no la GPU o la CPU. El audio nunca sale de la máquina. El motor de voz corre en un **proceso aparte** (`voz.py --servidor`, o `Latido.exe --servidor` si está instalado, con prioridad baja), así la transcripción no traba la columna.

El motor ocupa entre 0,9 y 1,4 GB de memoria. Si no le hablás por **30 minutos** (contados desde que quedó lista, así una carga larga no la duerme enseguida), se duerme y libera esa memoria. Cuando volvés a apretar para hablar, se despierta mientras hablás: la primera frase puede tardar unos segundos más ("Despertando la voz…"). Se cambia con `voz_dormir_min` en `config.json` (0 = nunca se duerme).

**Qué le podés decir** (se interpreta localmente, al instante). En inglés entiende lo mismo: "check emails 20 minutes", "standup at nine thirty", "start the report", "pause everything", "I finished the report", "what's left", "plan my day". La gramática en inglés está en `voz_en.py`.

| Decís… | Hace… |
|---|---|
| "revisar mails 20 minutos" | Crea la tarea y la empieza. |
| "reunión con Juan a las 16" / "…para después" | La crea **planificada** (no la empieza). |
| "empezar el informe" / "ahora con los mails" | Empieza esa tarea (la busca por parecido). |
| "pausar los mails" / "pausar todo" | Pausa una o todas. |
| "terminé el informe" / "los mails están listos" | La marca como hecha. |
| "¿qué tengo?" / "qué me queda" | Te dice tu agenda. |
| "resumen" / "cómo vengo" | Abre la línea de tiempo del día. |
| "planificar el día: a las 9:30 la daily, después…" | Arma el plan (ver 4). |
| "historial" | Abre la carpeta del historial. |

Algunos detalles:

- **Ruido:** si dijiste "eh, bueno, nada", no hace nada.
- **Deshacer:** cuando crea algo por voz, te da un botón **Deshacer**.
- **Tarea que no existe:** si nombrás una tarea que no tenés, te ofrece **Crearla** o **Anotarla como hecha**.
- **Palabras que usás seguido:** en Ajustes → Hablarle podés cargar las tuyas (nombres de clientes, siglas de tu equipo) para que las transcriba bien.

---

## 3. La tarjeta de una tarea

Se abre con click en un círculo. Tiene:

- **Título** editable y estado (En curso / En pausa / Planificada).
- **Cronómetro** grande: cuánto le queda, cuánto llevás y de cuánto era.
- **Descripción** libre.
- **Cómo voy**: un deslizador de % de avance.
- **En qué la usaste**: los programas que usaste mientras la tarea corría, con su % y su tiempo (los 4 primeros; abajo dice cuántos más hubo). Aparece cuando ya hay al menos un minuto medido.
  - Cuenta solo el tiempo en que usaste la compu con la tarea corriendo, con las mismas reglas que el detector de enfoque (ver 7). Si un rato quedó en duda y después lo confirmás, también suma.
  - Si tenés dos tareas corriendo a la vez, cada segundo se reparte mitad y mitad.
  - Una tarea que pasa al día siguiente arranca de cero: cada día tiene su propio detalle.
- **Estimado**: 15', 30', 45', 1h, 1h30, 2h o un valor a mano.
- **Planificada para las…**, si es una tarea con hora.
- Botones **Pausar/Empezar**, **Terminar** y **Borrar**.

**De a una tarea:** por defecto, al empezar una tarea se pausan las demás. Si querías seguir con las dos, el aviso te da **"Seguir con las dos"**. Se puede apagar en Ajustes.

---

## 4. Planificar el día

**Ctrl+Alt+P**, o "Planificar el día" en el menú. Le contás el día como te salga: "a las 9:30 la daily, después el informe trimestral como hora y media, a la tarde mails".

- El plan lo arma **la IA que elegiste** en Ajustes (ver abajo). Respeta tus horarios, el orden y las duraciones, y no inventa tareas.
- Si la IA no responde, tarda demasiado o devuelve algo raro, arma una versión simple local, así nunca te quedás sin plan. La nota del plan te dice qué falló.
- Ves la propuesta, la corregís y la cargás. También podés **Cargar a mano**.
- Si ya es tarde o hablás de mañana, planifica para mañana.
- Usa lo que sabe de tu enfoque, como tus mejores franjas, para proponer mejor.

### Qué IA arma el plan (Ajustes → Planificador)

| Proveedor | Cómo se conecta | Costo y credencial |
|---|---|---|
| **Claude Code** (por defecto) | Ejecuta `claude -p` en segundo plano. | Tu suscripción de Claude, con el login de Claude Code. Sin costo extra. |
| **API de Anthropic** | HTTP directo a la API (`/v1/messages`). | API key, pago por uso. |
| **Compatible OpenAI** | HTTP a cualquier `/v1/chat/completions`: OpenAI, OpenRouter, LM Studio u **Ollama** (`http://localhost:11434/v1`). | API key si el servicio la pide. Un modelo local no la necesita y nada sale de tu PC. |

- **Qué Claude Code usa:** el más nuevo que encuentre en tu PC, entre el de la terminal (`claude` en el PATH o winget), el instalador nativo y el que trae la **app de escritorio de Claude**, que siempre está al día. Así anda aunque tu empresa exija una versión mínima y winget no te deje actualizar el de la terminal.
- **Modelo** y **Servidor** se cambian ahí mismo. Cada proveedor recuerda los suyos.
- **Probar conexión** manda un pedido mínimo y te dice si responde y cuánto tarda.
- **Dónde queda la API key:** en el **Administrador de credenciales de Windows**, como `Latido/anthropic` o `Latido/openai`. **Nunca en `config.json`.** Si existe la variable de entorno `ANTHROPIC_API_KEY` u `OPENAI_API_KEY`, esa tiene prioridad. En Ajustes solo ves si hay una key, nunca la key.
- **Por qué no "entrar con tu cuenta de Claude":** Anthropic no permite que apps de terceros ofrezcan el login de claude.ai sin aprobación previa. Para usar tu suscripción, Latido llama al CLI oficial `claude -p`, que es el uso automatizado que Anthropic documenta.
- Para sumar otro proveedor: una clase nueva en `ia.py` con `generar(sistema, mensaje) -> texto`, y una entrada en `PROVEEDORES` y `CLASES`.

---

## 5. Avisos

Son burbujas que salen junto a la columna. Las importantes tienen botones:

| Aviso | Botones |
|---|---|
| Se cumplió el tiempo de una tarea | ✓ Terminar · +10 min · +30 min |
| Es la hora de una tarea planificada | ▶ Empezar · En 15 min |
| ¿Lo estabas mirando? / ¿Seguías en la reunión? | Sí, contalo · No, me fui |
| ¿Seguís con «tarea»? | Sí, sigo · ❚❚ Pausarla |
| Informe semanal listo / Semana de medición lista | Tocá para verlo |

**¿Seguís con…?** Sale cuando hay una sola tarea corriendo desde hace más de 10 minutos y en los últimos 10 minutos estuviste casi siempre (más del 80%) en programas que no son los de esa tarea. "Los de esa tarea" son los que usaste antes en ella (al menos el 10% de su tiempo), más los que aprobaste con **Sí, sigo** y los que no cuentan como salto. Necesita que la tarea tenga al menos 5 minutos de historia, así que no pregunta en una tarea recién empezada. Pregunta como mucho una vez cada 30 minutos por tarea y se apaga en Ajustes → La columna.

Como máximo hay 3 avisos de los que se cierran solos; si llega otro, se va el más viejo. Los avisos fijos, como la bienvenida o la ayuda para sumar la extensión, no cuentan para ese tope y quedan hasta que los cerrás.

---

## 6. El panel (click derecho en el personaje → Abrir Latido)

### Hoy
- **Tres cuadros**: tareas hechas ("2 de 7"), tiempo en tareas y tu enfoque ahora.
- **Tus tareas de hoy**, con ▶/❚❚/✓, el botón **+ Nueva** y la **Línea de tiempo** del día.
  - La **Línea de tiempo** muestra cada tarea con estimado, real, diferencia, estado y el programa **Más usado** en ella (pasá el mouse para ver el detalle).
- **En qué se fue tu día**: una barra por tipo de trabajo y la lista de programas.
  - Los tipos son Producción, Comunicación, Reuniones, Navegación y Otros.
  - Cada programa muestra su logo, el % del día y el tiempo. En la barra de Teams, la parte de reunión va en otro color.

### Enfoque
- **Tu enfoque ahora**: Enfocado / Saltando / Muy disperso. También muestra cuántos saltos entre programas por minuto hiciste en los últimos 10 minutos y en qué programa estuviste más, con un medidor contra **lo normal para vos**.
- **Tu tiempo por tipo**: activo, reunión, mirando.
- **Bloques de foco**: tramos de **20 minutos o más sin saltar de programa**. Muestra cuántos hiciste y el tiempo total en foco.
- **Línea base / Tu normal** (ver 8).

### Semana
- **Resumen**: horas de uso, reuniones, minutos mirando y saltos por minuto contra tu normal.
- **Cuándo te dispersás**: un mapa de calor por día y hora (verde, ámbar, rojo, gris), con tu mejor franja y la más dispersa.
- **Bloques de foco por día** y **Qué te saca del foco**: los programas a los que más saltás, en veces por hora.
- **Meta de la semana**: se propone el lunes, con el informe de la semana anterior.
- **Sugerencias** concretas, como "dejá en tu mejor franja lo que requiere más foco".
- Las flechas ‹ › cambian de semana. El informe también se guarda como `.md`.

### Historial
- Tus últimos días. Cada día queda guardado como archivo `.md` en `latido\historial\`. En el detalle de cada tarea figura **En qué la usaste** (ej. "Excel 65% · Teams 18%").

### Ajustes
- **La columna**:
  - Tamaño (normal o compacta, sin números).
  - Personaje (Lati, corazón o Clawd).
  - Estilo (Años 90 o Actual; cambiarlo reinicia Latido).
  - **Idioma**: Como Windows, Español o English. Cambia la interfaz, la voz (Whisper escucha en ese idioma y entiende los comandos en ese idioma) y el pedido al planificador. Reinicia Latido.
  - **Siempre visible, encima de las otras ventanas**.
  - **Sonidos**.
  - **De a una tarea**.
  - **Preguntarme «¿Seguís con…?» si me voy a otros programas** (ver 5).
- **Hablarle**: el atajo (Ctrl+J, Ctrl+Alt+Espacio o Ctrl+Shift+Espacio) y las palabras que usás seguido.
- **Planificador · qué IA arma tu plan**: el proveedor (Claude Code, API de Anthropic o compatible OpenAI), el modelo, el servidor, la API key (Guardar key / Borrar) y **Probar conexión** (ver 4).
- **Enfoque**:
  - **Para vos es normal**: Pocas ventanas (1,2), Intermedio (2,0) o Muchas ventanas (3,5) saltos por minuto, con ajuste fino.
  - **Mirar los últimos**: 5, 10 o 15 minutos.
- **Presencia sin tocar nada**: después de cuánto preguntar si estabas mirando algo (20 min por defecto) o si seguías en la reunión (90 min).
- **No cuentan como salto**: programas que son parte de lo que hacés. Ir y volver de ellos no suma saltos.
- **Navegador**: estado de la extensión y cómo sumarla (ver 7).
- **Cuándo medir**: el detector siempre arranca prendido. Mide de lunes a viernes.

### Privacidad
- Qué mira y qué no (ver 9), dónde se guarda y los botones **Abrir carpeta de datos** y **Borrar mis datos de enfoque**.
- Abajo de todo, la versión de Latido y el link al código y las novedades.

---

## 7. Cómo mide el tiempo (detector de enfoque)

Una vez por segundo mira **qué programa está adelante**, por ejemplo `excel.exe`. Con eso:

- **Cuenta saltos**: cambiar de programa y quedarte al menos 2 segundos. Un vistazo rápido no cuenta.
- **Suma tiempo por programa**, pero solo si **lo estás usando**.

### ¿Cuándo cuenta que estás usando un programa?

| Situación | ¿Cuenta? |
|---|---|
| Tocás teclado o mouse | Sí. |
| Estás leyendo sin tocar nada y después volvés a tocar algo | Sí. A partir de los 15 s sin tocar nada, el tiempo queda "en duda" y se confirma cuando volvés. |
| Lo dejaste abierto y te fuiste | **No**. Ese rato en duda se descarta. |
| Estás en una llamada (mic o cámara en uso por otro programa) | Sí, como **reunión**, aunque estés escribiendo. |
| Hay sonido o video en ese programa, o está en pantalla completa | Sí, como **mirando**. |
| El programa está **trabajando**: Claude respondiendo, algo compilando | Sí, como **mirando**. Lo detecta por la CPU que usan ese programa y lo que lanzó. En los navegadores no se usa esta señal. |
| Pantalla bloqueada, o más de 3 h sin tocar nada | No. |

Cuando un rato pasivo es largo (más de 20 min mirando o 90 min de reunión), te pregunta **"¿Lo estabas mirando?"**. Lo que contestás lo va aprendiendo, y después pregunta menos. Si no contestás, ese tiempo queda "sin confirmar" y no suma.

### El navegador

**Sin extensión**, Edge o Chrome cuentan como un solo programa.

**Con la extensión opcional**, el tiempo se parte en:

- **Edge · Trabajo**: SharePoint, Office, GitHub, Jira, ServiceNow, Azure, Netskope…
- **Edge · IA**: Claude, ChatGPT, Gemini, Copilot…
- **Edge · Correo y chat**: Outlook web, Teams web, Gmail, WhatsApp web…
- **Edge · Búsqueda y docs**: Google, Learn, Stack Overflow, Wikipedia…
- **Edge · Video**, **Redes**, **Noticias**, **Compras**, **Otros sitios**.

Cada una suma a su tipo de trabajo: Trabajo e IA cuentan como Producción, Correo y chat como Comunicación.

**Instalarla** (2 minutos):
1. Ajustes → Navegador → **Cómo sumar la extensión**. Abre la carpeta `latido\extension_navegador`.
2. En Edge, abrí `edge://extensions` (en Chrome, `chrome://extensions`) y prendé **Modo de desarrollador**.
3. **Cargar desempaquetada** → elegí esa carpeta.
4. En Ajustes aparece "● Extensión conectada (Edge)".

Para sumar sitios tuyos, por ejemplo herramientas del cliente, abrí las **Opciones** de la extensión y escribí una línea por sitio: `dominio = categoría`.

---

## 8. Lo normal para vos (línea base)

Cada persona salta distinto entre programas. Alguien de soporte salta mucho más que alguien que programa, y está bien. Por eso Latido no te compara con un número fijo:

1. Las primeras **25 horas de uso** (de lunes a viernes) mide sin juzgar. El personaje no cambia de color.
2. Con eso calcula **tu normal** y prende los colores: verde, ámbar y rojo son relativos a vos.
3. Si no querés esperar, en la página Enfoque está **"Usar un perfil y ver colores ya"**.
4. Desde ahí, cada lunes te deja el **informe de la semana** anterior, con una **meta** chica y alcanzable.

---

## 9. Privacidad

**Lo que mira:**
- Qué programa está adelante y cuántas veces cambiás.
- Si el micrófono, la cámara o el sonido están en uso, y qué programa los usa.
- Si la pantalla está bloqueada o en pantalla completa.
- Cuánta CPU usa el programa de adelante, para saber si está trabajando.
- Con la extensión: solo el **tipo** de sitio, nunca la dirección.

**Lo que se manda afuera:** solo cuando pedís un plan, y a la IA que elegiste: lo que le contaste, el título y los minutos de las tareas de hoy planificadas o en pausa, el plan propuesto si lo estás corrigiendo y una frase con tu mejor y tu peor franja horaria de enfoque (nunca programas ni minutos). El botón Probar de Ajustes manda un texto fijo, sin datos tuyos. Con un modelo local, nada de eso sale de tu PC.

**Lo que nunca mira:** el contenido de la pantalla, los títulos de las ventanas, lo que se dice o lo que se ve. No usa la cámara.

**Dónde queda todo** (en tu PC, nada sale de ahí). Con Latido instalado, en `%LOCALAPPDATA%\Latido\`. Si lo corrés desde el código, en la misma carpeta del código. Lo decide `rutas.py`.

| Carpeta | Qué hay |
|---|---|
| `datos\` | Tus tareas del día. |
| `enfoque\` | Segundos de uso y saltos por minuto, minutos por programa (se borran a las 12 semanas). |
| `historial\` | Un `.md` por día y un informe `.md` por semana. |
| `config.json` | Tus ajustes. |
| `latido.log` | Registro técnico (errores, arranques). |
| `sonidos\`, `cache-voz\` | Se generan solos la primera vez: los sonidos de aviso y el caché del modelo de voz. |

Si un archivo está dañado, Latido no lo pisa: lo guarda aparte (`.corrupto-…`) y te avisa. Si el disco se llena, sigue andando y te avisa que lo último puede no haberse guardado.

La extensión del navegador habla con Latido por `127.0.0.1:47615`, solo dentro de tu PC. Le manda únicamente `{navegador, categoría}`. En InPrivate no manda nada.

La política de privacidad para quien instala Latido está en `docs/PRIVACIDAD.md` (español e inglés). Los avisos de las piezas de terceros, en `docs/AVISOS_TERCEROS.md`. El ejecutable lleva los dos archivos y, en `_internal\licencias\`, el texto de licencia de cada dependencia.

---

## 10. Archivos del proyecto

| Archivo | Qué es |
|---|---|
| `Latido.pyw` | La app: columna, panel, avisos, voz, planificador. |
| `enfoque.py` | Detector de enfoque: tiempo por programa, saltos, bloques, informes. |
| `presencia.py` | Decide si sin tocar nada estás en reunión, mirando o ausente. |
| `navegador.py` | Recibe la categoría de la extensión del navegador. |
| `voz.py` | Dictado local con Whisper y planificador (arma el pedido y valida el plan). |
| `ia.py` | Proveedores de IA del planificador y guardado de la API key. |
| `version.py` | Número de versión. |
| `idioma.py`, `idiomas\en.json` | Español o inglés: `tr()` busca cada texto en el catálogo. `voz_en.py` tiene los comandos de voz en inglés. |
| `rutas.py` | Dónde va cada cosa: desde el código, instalado (`%LOCALAPPDATA%\Latido`) o en pruebas (`LATIDO_DATOS`). |
| `extension_navegador\` | La extensión opcional para Edge/Chrome. |
| `docs\` | El recorrido interactivo (`recorrido.html`), el resumen de diseño (`resumen_diseno.md`) y su versión para recorrer (`diseno.html`, que usa `vendor\mermaid.min.js`). |
| `herramientas\` | Generador del recorrido (`recorrido\`), empaquetado (`empaquetar\`: `Latido.exe`, su prueba y el instalador) y `reiniciar_latido.ps1`. |
| `pruebas\` | Pruebas (`test_nav.py`, `test_ia.py`, `test_actividad.py`, `test_rutas.py`, `test_motor_voz.py`, `test_comandos.py`, `test_idioma.py`, `test_ajuste_idioma.py`, `test_pantallas_en.py`, `test_voz_dormir.py`, `test_robustez.py`, `test_primer_arranque.py`, `test_ext.js`). |
| `requirements.txt` | Paquetes de Python que necesita. |
| `modelos\`, `sonidos\` | Modelo de voz (y el caché que arma OpenVINO) y sonidos. Se generan o se bajan en tu PC, no se suben. |

Para reiniciar Latido, cerralo desde el menú (Salir) y abrilo con el acceso directo del escritorio. También podés correr `herramientas\reiniciar_latido.ps1`, que además cierra el motor de voz.
