# Latido vendible: hoja de ruta

Meta (decidida el 26/12/2026): **calidad de producto**. Que alguien que no conoce Latido lo baje, lo instale con doble clic sin tener Python, lo entienda solo y no se le rompa. Todavía sin cobro. Idiomas: español e inglés. El modelo de voz va dentro del instalador.

Cada punto tiene un criterio que se puede medir. Un punto está hecho cuando el criterio se cumple y hay evidencia.

## Línea base (26/12/2026, medida en la PC de desarrollo)

| Qué | Valor |
|---|---|
| RAM de la app en reposo | 74 MB |
| CPU de la app en reposo | 0,02 % |
| RAM del motor de voz cargado | 904 MB |
| Instalación | a mano: Python, venv, pip y el modelo bajado aparte |
| Idiomas | solo español |
| Dónde guarda tus datos | en la carpeta del programa |

## Criterios

| # | Área | Criterio de hecho | Estado |
|---|---|---|---|
| 1 | Datos | Instalado, guarda todo en `%LOCALAPPDATA%\Latido` y no escribe nada en la carpeta del programa. Desde el código fuente sigue igual que antes | **hecho**: `rutas.py` y 15 pruebas en `pruebas/test_rutas.py` |
| 2 | Paquete | `Latido.exe` arranca en una consola sin Python en el PATH. La voz, el detector de enfoque y el planificador andan | **hecho**: `probar_exe.py`, 11 de 11 con un PATH sin Python |
| 3 | Instalador | Un solo `Latido-Setup-x.y.z.exe`, por usuario (sin admin), con el modelo de voz. Crea accesos directos, opción de arrancar con Windows y desinstalador que pregunta si borrar tus datos | pendiente |
| 4 | Idioma | Toda la interfaz y los comandos de voz en español e inglés. Una prueba verifica que no falte ninguna clave en ninguno de los dos idiomas | **hecho**: 479 textos; `test_idioma`, `test_comandos` (69 casos), `test_pantallas_en` (0 textos en español en 380 visibles) |
| 5 | Primer arranque | Una persona nueva llega a su primera tarea corriendo en menos de 1 minuto, guiada por la bienvenida | **hecho**: `test_primer_arranque.py` recorre el camino en es y en; el saludo sale a los 3-5 s y entra completo en 1366×768 y en 1280×720 al 125 % (los dos casos están en la prueba). Una vez, con la PC fría, el saludo tardó 20 s: la prueba tiene un vigía que vuelca qué estaba haciendo cada hilo si la interfaz se traba más de 3 s, para encontrar la causa cuando vuelva a pasar. Con la voz el camino es igual de corto, pero la primera carga tarda 1 o 2 minutos y lo avisa |
| 6 | Robustez | 0 `ERROR` en el log durante la sesión de prueba automática. Pruebas nuevas para datos corruptos, disco lleno y sin micrófono | **hecho**: `test_robustez` (9 escenarios, incluido el disco lleno desde el arranque; antes del arreglo fallaban 5) y `test_pantallas_en` sin errores |
| 7 | Rendimiento | App en reposo: menos de 120 MB y menos de 1 % de CPU. Motor de voz: se descarga solo tras 30 min sin usarlo (subido de 10: despertar tarda 5,5 a 17 s) | **hecho**: app 74 MB y 0,02 % de CPU; el motor (0,9 a 1,4 GB) se duerme y despierta solo, con `test_voz_dormir` |
| 8 | Marca | Ícono y nombre propios (sin personajes de terceros). Versión visible en Ajustes | **hecho**: Lati (personaje e ícono propios) por defecto; versión en Privacidad. Clawd sigue como opción hasta decidir si se saca |
| 9 | Legal | Licencia, política de privacidad y avisos de terceros (Qt, Whisper, OpenVINO) incluidos en el instalador | **en parte**: política de privacidad (`docs/PRIVACIDAD.md`, es/en) y avisos de terceros (`docs/AVISOS_TERCEROS.md`) escritos; el exe lleva los textos de licencia de cada dependencia. Falta elegir la licencia de Latido (ver `PREGUNTAS.md`) |
| 10 | Docs | README, documentación, recorrido y diseño al día con todo lo anterior | pendiente |

## Registro de avances

(una línea por iteración, la más nueva arriba)

- 27/12: criterio 6. La app ya no se cae con un día, una config o datos de enfoque con forma rara, ni con el disco lleno (avisa). Sin micrófono avisa y libera el botón.
- 27/12: criterio 7. El motor de voz se duerme después de 30 min sin uso y se despierta al hablar. Medí cuánto tarda en despertar (5,5 a 17 s, solapado con lo que hablás) y por eso subí el umbral de 10 a 30 min.
- 26/12: criterio 8. Lati, un corazoncito pixelado, reemplaza a Clawd como personaje por defecto y como ícono, con las mismas poses y animaciones. La versión se ve en Privacidad. La primera carga de la voz avisa que tarda 1 o 2 minutos.
- 27/12: criterio 9, en parte. Política de privacidad bilingüe, avisos de terceros y licencias de cada dependencia que viaja dentro del exe (sacada de lo que empaquetó PyInstaller), más LGPL/GPL de Qt, PortAudio y Python.
- 27/12: criterio 5. Prueba de primer arranque, de la bienvenida a la primera tarea en curso.
- 26/12: criterio 4. Español e inglés: `idioma.py` + `idiomas/en.json`, comandos de voz en inglés (`voz_en.py`), selector en Ajustes. Los ejemplos de la interfaz pasan a ser genéricos.
- 26/12: criterio 2. `Latido.exe` con PyInstaller (896 MB). El motor de voz es el mismo exe con `--servidor`. Arreglado: con silencio total Whisper inventaba "y". La receta del instalador ya está lista; falta Inno Setup en la PC. La primera carga de la voz tarda ~90 s (compila el caché), y eso hay que explicarlo en el primer arranque (criterio 5).
- 26/12: criterio 1. `rutas.py` separa los archivos del programa de los tuyos. El motor de voz y el reinicio ahora funcionan también desde un `Latido.exe`.
- 26/12: hoja de ruta y línea base.
