# Latido

Tus tareas del día con reloj, en una columna chiquita al costado de la pantalla. En español o en inglés. Le hablás para manejarlas, te arma el plan del día y te muestra cómo viene tu enfoque. Todo corre en tu PC.

- **Recorrido interactivo:** [`docs/recorrido.html`](docs/recorrido.html). Bajalo y abrilo en el navegador: son 21 pasos con capturas reales.
- **Documentación completa:** [`DOCUMENTACION.md`](DOCUMENTACION.md)
- **Diseño para recorrer** (el mismo resumen, con diagramas paso a paso): [`docs/diseno.html`](docs/diseno.html). Bajá la carpeta `docs` y abrilo en el navegador.
- **Resumen de diseño** en Markdown (se lee directo en GitHub): [`docs/resumen_diseno.md`](docs/resumen_diseno.md)

## Qué hace

- **Tareas con tiempo:** cada círculo de la columna es una tarea; el anillo se vacía mientras corre y avisa cuando se cumple.
- **Voz local:** mantené `Ctrl+J` y decí "revisar mails 20 minutos", "terminé el informe", "qué tengo". Whisper corre en tu PC (NPU, GPU o CPU).
- **Planificar el día:** le contás el día y la IA que elijas arma el plan con horarios: Claude Code (tu suscripción), la API de Anthropic o cualquier servicio compatible con OpenAI, incluso un modelo local con Ollama. Si no responde, arma uno simple local.
- **Detector de enfoque:**
  - Cuenta cuánto saltás entre programas, comparado con **lo normal para vos**.
  - Muestra en qué se fue tu día, por programa y por tipo de trabajo.
  - Detecta reuniones, videos y programas trabajando, sin mirar nunca el contenido.
- **Extensión de navegador (opcional):** parte Edge o Chrome en Trabajo, IA, Video, Redes… y manda solo la categoría.

## Instalar (Windows 10/11)

```powershell
python -m venv "$env:USERPROFILE\.venvs\latido"
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" -m pip install -r requirements.txt
```

1. **Modelo de voz:** va en `modelos\whisper-small-fp16-ov\`, que no se sube porque pesa ~470 MB (además, OpenVINO arma un caché de ~1,4 GB en `modelos\cache\` la primera vez). Es el Whisper small exportado a OpenVINO; verificá el origen antes de bajarlo.
2. **Accesos directos:** `.\crear_acceso_directo.ps1` crea uno en el Escritorio y otro en Inicio, para que arranque solo. Con `-SinInicio` no arranca solo.
3. **Planificador:** por defecto usa Claude Code logueado: el más nuevo que encuentre (el de la terminal o el que trae la app de escritorio de Claude). En Ajustes → Planificador podés elegir la API de Anthropic o un servicio compatible con OpenAI (OpenAI, OpenRouter, Ollama, LM Studio). La API key se guarda en el Administrador de credenciales de Windows o se lee de `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`, nunca en `config.json`.

## Armar el ejecutable y el instalador

```powershell
cd herramientas\empaquetar
.\empaquetar.ps1
```

1. Arma `Latido.exe` con PyInstaller, en `dist\Latido\` (~900 MB, con el modelo de voz adentro). Funciona sin Python instalado.
2. Lo prueba como lo usaría alguien sin Python (`probar_exe.py`): carga el motor de voz, arranca la app y verifica que no escriba en la carpeta del programa.
3. Si tenés [Inno Setup 6](https://jrsoftware.org/isinfo.php) (`winget install JRSoftware.InnoSetup`), arma `salida\Latido-Setup-x.y.z.exe`. Se instala por usuario, sin permisos de administrador. Tus datos quedan en `%LOCALAPPDATA%\Latido` y al desinstalar te pregunta si borrarlos.

La versión está en `version.py`.

## Privacidad

Nunca lee el contenido de la pantalla, los títulos de las ventanas ni lo que se dice. No usa la cámara. Tus datos (`config.json`, `datos\`, `enfoque\`, `historial\`) quedan en tu PC y están en `.gitignore`.

La política completa, en español e inglés, está en [docs/PRIVACIDAD.md](docs/PRIVACIDAD.md). Las licencias de las piezas de terceros (Qt, OpenVINO, el modelo Whisper y otras) están en [docs/AVISOS_TERCEROS.md](docs/AVISOS_TERCEROS.md); el ejecutable trae sus textos completos en `_internal\licencias\`.

## Estructura

| Archivo | Qué es |
|---|---|
| `Latido.pyw` | La app: columna, panel, avisos, voz, planificador |
| `enfoque.py` | Tiempo por programa, saltos, bloques de foco, informes |
| `presencia.py` | Sin tocar nada: ¿reunión, mirando, programa trabajando o ausente? |
| `navegador.py` | Recibe la categoría de la extensión (127.0.0.1) |
| `voz.py` | Dictado local (Whisper/OpenVINO, en un proceso aparte: `voz.py --servidor`) y planificador |
| `ia.py` | Proveedores de IA del planificador (Claude Code, API de Anthropic, compatible OpenAI) y API keys |
| `version.py` | Número de versión (Ajustes, instalador) |
| `idioma.py`, `idiomas/en.json`, `voz_en.py` | Español e inglés: los textos de la interfaz y los comandos de voz |
| `rutas.py` | Dónde guarda cada cosa: junto al código, en `%LOCALAPPDATA%\Latido` si está instalado, o en una carpeta temporal en las pruebas |
| `extension_navegador/` | Extensión opcional para Edge/Chrome |
| `docs/recorrido.html` | Recorrido interactivo |
| `docs/diseno.html` | El resumen de diseño para recorrer: diagramas paso a paso y nombres de código que llevan a su línea. Se genera desde `resumen_diseno.md` con `herramientas/diseno/gen_diseno.mjs` |
| `docs/vendor/mermaid.min.js` | Mermaid, para que `diseno.html` dibuje los diagramas sin internet |
| `docs/resumen_diseno.md` | El mismo resumen en Markdown con Mermaid |
| `herramientas/recorrido/` | Regenera el recorrido con capturas nuevas |
| `herramientas/empaquetar/` | Arma `Latido.exe` (PyInstaller), lo prueba y arma el instalador (Inno Setup) |
| `herramientas/reiniciar_latido.ps1` | Cierra Latido y su motor de voz y lo vuelve a abrir |
| `pruebas/` | Pruebas |
| `requirements.txt` | Paquetes de Python |
| `CLAUDE.md` | Reglas del proyecto para trabajar con Claude Code |

## Mantener el recorrido al día

```powershell
cd herramientas\recorrido
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" capturas_tour.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" gen_tour.py
```

Corre Latido offscreen con datos de ejemplo en una carpeta temporal, sin tocar tus datos, y reescribe `docs/recorrido.html`. Los textos de cada paso están en `tour_plantilla.html`.

## Pruebas

```powershell
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_nav.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_ia.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_actividad.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_rutas.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_motor_voz.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_comandos.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_idioma.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_ajuste_idioma.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_pantallas_en.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_voz_dormir.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_robustez.py
& "$env:USERPROFILE\.venvs\latido\Scripts\python.exe" pruebas\test_primer_arranque.py
node pruebas\test_ext.js extension_navegador\background.js
```

## Hacia dónde va

- **Más proveedores para planificar:** ya se elige entre Claude Code, la API de Anthropic y cualquier servicio compatible con OpenAI. Sumar otro es una clase en `ia.py`.
- Pulir la app y el recorrido en cada cambio.
