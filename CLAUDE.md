# Latido — reglas del proyecto

## Cada cambio se publica
- Repo **público** (desde 18/12/2026, lo ven reclutadores): https://github.com/martinviretti/latido (rama `main`). Historial viejo en la rama local `respaldo-historial`, no pushearla.
- Martín autorizó commitear y **pushear a `main` cada mejora** sin volver a preguntar. `push --force`, `reset --hard` y borrar historia siguen requiriendo preguntar.
- En cada cambio a la app, actualizá también:
  - `DOCUMENTACION.md`
  - el recorrido: textos en `herramientas/recorrido/tour_plantilla.html`, después `capturas_tour.py` y `gen_tour.py`, que reescriben `docs/recorrido.html`
  - `README.md`, si cambia algo de instalación o estructura
  - el diseño: `docs/resumen_diseno.md` (es la fuente; los pasos de cada diagrama van en un comentario `<!-- pasos -->` debajo de él) y después regenerar `docs/diseno.html` con `node gen_diseno.mjs` desde `herramientas/diseno` (la primera vez, `npm install` ahí)
- Corré `pruebas/` antes de commitear. Mensajes de commit en español.

## Privacidad (no negociable)
- La app nunca lee el contenido de la pantalla ni los títulos de ventanas, ni usa la cámara.
- Nunca subas datos personales: `config.json`, `datos/`, `enfoque/`, `historial/` y `latido.log` están en `.gitignore`.
- Nada de nombres de clientes en el código. El vocabulario real de Martín va en su `config.json` local.
- Las pruebas usan `LATIDO_DATOS` apuntando a una carpeta temporal. Nunca tocan los datos reales.

## Entorno
- Windows 11, venv en `%USERPROFILE%\.venvs\latido`. Usá ese python, porque el python del sistema es un alias de la Store que se cuelga. Poné `PYTHONIOENCODING=utf-8`.
- Para reiniciar Latido después de un cambio: `herramientas/reiniciar_latido.ps1`.
- Las capturas para el recorrido se sacan offscreen con `herramientas/recorrido/comun.py`. Ahí los logos de programas salen genéricos, y eso es normal.

## Planificador (hecho)
- Proveedores en `ia.py`: Claude Code (usa el `claude.exe` más nuevo de la PC, incluido el que trae la app de escritorio, porque la empresa exige una versión mínima y winget no deja actualizar desde un usuario administrador), API de Anthropic y compatible OpenAI (Ollama, LM Studio, etc.). El plan local queda de respaldo.
