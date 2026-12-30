# Política de privacidad de Latido

*English below.*

Latido corre en tu PC y está hecho para que tus datos se queden ahí. Esta política describe lo que hace la versión de Latido que tenés instalada. Si algo cambia, cambia esta política y lo anuncian las novedades de la versión.

## Lo que Latido mira

- Qué programa tenés adelante y cuántas veces cambiás de programa.
- Si el micrófono, la cámara o el sonido están en uso, y qué programa los usa. Así sabe si estás en una reunión o mirando un video.
- Si la pantalla está bloqueada o en pantalla completa, y cuándo tocaste el teclado o el mouse por última vez.
- Cuánta CPU usa el programa de adelante, para saber si está trabajando aunque no lo toques.
- Con la extensión opcional del navegador: solo el **tipo** de sitio (Trabajo, IA, Video, Redes…), calculado dentro del navegador. Nunca la dirección.

## Lo que Latido nunca mira

El contenido de la pantalla, los títulos de las ventanas, lo que escribís, lo que se dice o se escucha en una reunión, ni lo que hay dentro de los programas. No usa la cámara. En las ventanas privadas del navegador, la extensión no manda nada.

## Tu voz

Cuando le hablás, el audio se transcribe **en tu PC** con un modelo de voz local. El audio no se guarda y nunca sale de tu PC.

## Lo único que puede salir de tu PC

Cuando le pedís al **planificador** que arme o corrija tu día, le manda a la IA que elegiste en Ajustes:

- lo que le contaste, por voz o escrito;
- el título y los minutos estimados de las tareas de hoy que tenés planificadas o en pausa, para que las tenga en cuenta;
- si estás corrigiendo un plan, el plan que te propuso;
- si ya tenés mediciones de enfoque, una sola frase con tu mejor franja horaria para concentrarte y la más dispersa (por ejemplo, "de 9:00 a 11:00" y "martes de 15:00 a 17:00"). Nunca van los programas que usaste ni tus minutos.

Adónde va depende del proveedor:

- **Claude Code** (por defecto): se manda con tu cuenta de Claude, bajo las condiciones de Anthropic.
- **API de Anthropic** o **un servicio compatible con OpenAI**: se manda con tu API key, bajo las condiciones de ese proveedor.
- **Un modelo local** (Ollama, LM Studio): no sale de tu PC.

Si no pedís un plan, no se manda nada. La única excepción es el botón **Probar** de Ajustes, que manda un texto fijo de prueba sin ningún dato tuyo. Latido no tiene analíticas, telemetría, publicidad ni cuentas, y no se conecta a ningún servidor propio.

## Dónde quedan tus datos

En `%LOCALAPPDATA%\Latido\`, en tu PC: tareas, historial, mediciones de enfoque (se borran solas a las 12 semanas), ajustes y un registro técnico. Las API keys van al Administrador de credenciales de Windows, nunca a un archivo de Latido.

Podés borrarlos cuando quieras:

- tus mediciones de enfoque, desde **Ajustes → Privacidad → Borrar mis datos de enfoque**;
- todo, borrando esa carpeta o al desinstalar, que te pregunta si querés borrarlos.

## Contacto

Por dudas sobre privacidad, abrí un issue en <https://github.com/martinviretti/latido>.

---

# Latido privacy policy

Latido runs on your PC and is built so your data stays there. This policy describes what your installed version of Latido does. If anything changes, this policy changes and the release notes say so.

**What it looks at:**

- which app is in front and how often you switch;
- whether the microphone, camera or audio are in use, and by which app (to tell meetings and videos apart);
- whether the screen is locked or full screen, and when you last used the keyboard or mouse;
- how much CPU the front app uses;
- with the optional browser extension, only the *type* of site, worked out inside the browser, never the address.

**What it never looks at:** screen contents, window titles, what you type, what is said or heard in a meeting, or anything inside your apps. It doesn't use the camera.

**Your voice** is transcribed on your PC by a local model. Audio is never stored and never leaves your PC.

**The only thing that can leave your PC:** when you ask the planner to plan or adjust your day, it sends the AI you chose in Settings what you told it, the title and estimated minutes of today's planned or paused tasks, the plan it proposed if you're adjusting it, and, once there's focus data, a single sentence with your best and most scattered time windows (never the apps you used or your minutes). It goes to Claude Code under Anthropic's terms, an API under that provider's terms, or a local model, in which case nothing leaves your PC. If you don't ask for a plan, nothing is sent, except the Test button in Settings, which sends a fixed test text with none of your data. No analytics, telemetry, ads or accounts.

**Your data** lives in `%LOCALAPPDATA%\Latido\`. API keys go to Windows Credential Manager. You can delete your focus data from Settings → Privacy, and everything by deleting the folder or when uninstalling.

**Contact:** open an issue at <https://github.com/martinviretti/latido>.
