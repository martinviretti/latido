# Avisos de terceros · Third-party notices

Latido usa estos componentes de terceros. El instalador incluye el texto completo de cada licencia en la carpeta `_internal\licencias\` del programa, una subcarpeta por paquete.

*Latido uses the following third-party components. The full text of each license ships in the program's `_internal\licencias\` folder, one subfolder per package.*

| Componente | Versión | Licencia | Para qué lo usa Latido |
|---|---|---|---|
| [Qt for Python (PySide6, shiboken6)](https://pyside.org) | 6.12 | LGPL-3.0 (también GPL-2.0/3.0) | Toda la interfaz |
| [OpenVINO](https://github.com/openvinotoolkit/openvino) | 2026.5 | Apache-2.0 | Correr el modelo de voz en la NPU, GPU o CPU |
| [OpenVINO GenAI](https://github.com/openvinotoolkit/openvino.genai), [OpenVINO Tokenizers](https://github.com/openvinotoolkit/openvino_tokenizers) | 2026.5 | Apache-2.0 | Whisper sobre OpenVINO |
| Modelo [whisper-small](https://huggingface.co/openai/whisper-small) de OpenAI, convertido a OpenVINO (`whisper-small-fp16-ov`) | — | Apache-2.0 (según la ficha del modelo convertido) | Pasar tu voz a texto, en tu PC |
| [NumPy](https://numpy.org) | 2.5 | BSD-3-Clause y otras compatibles (0BSD, MIT, Zlib, CC0-1.0) | Audio y sonidos |
| [psutil](https://github.com/giampaolo/psutil) | 7.2 | BSD-3-Clause | Uso de CPU de los programas (sin mirar su contenido) |
| [python-sounddevice](https://python-sounddevice.readthedocs.io) y [PortAudio](https://www.portaudio.com) | 0.5 | MIT | Micrófono |
| [pycaw](https://github.com/AndreMiras/pycaw) | 2026.09 | MIT | Saber si hay audio sonando (reuniones, videos) |
| [comtypes](https://github.com/enthought/comtypes) | 1.5 | MIT | Acceso a las APIs de Windows |
| [PyWinRT](https://pywinrt.readthedocs.io) (`winrt-*`) | 4.2 | MIT | Medios de Windows: si hay un video o una llamada |
| [OpenVINO Telemetry](https://github.com/openvinotoolkit/telemetry) | 2026.5 | Apache-2.0 | Viene con OpenVINO. Latido no la llama ni manda datos de uso |
| [typing-extensions](https://github.com/python/typing_extensions) | 4.16 | PSF-2.0 | Dependencia de otras bibliotecas |
| Bibliotecas que entran con OpenVINO Tokenizers y con el armado del ejecutable: [requests](https://requests.readthedocs.io), [huggingface_hub](https://github.com/huggingface/huggingface_hub), [protobuf](https://protobuf.dev), [packaging](https://packaging.pypa.io), [setuptools](https://setuptools.pypa.io), [hf-xet](https://github.com/huggingface/xet-core) | — | Apache-2.0 / BSD-3-Clause / MIT (ver cada carpeta) | No las llama Latido: el reconocimiento de voz usa el modelo que viene en el instalador y no descarga nada |
| [certifi](https://github.com/certifi/python-certifi), [tqdm](https://github.com/tqdm/tqdm) | — | MPL-2.0 (tqdm: MPL-2.0 y MIT) | Ídem. El código fuente de ambos está en sus repositorios |
| [urllib3](https://urllib3.readthedocs.io), [idna](https://github.com/kjd/idna), [charset-normalizer](https://github.com/jawah/charset_normalizer), [anyio](https://github.com/agronholm/anyio), [h11](https://github.com/python-hyper/h11), httpx2, httpcore2, [truststore](https://github.com/sethmlarson/truststore), [filelock](https://github.com/tox-dev/filelock), [fsspec](https://github.com/fsspec/filesystem_spec), [click](https://click.palletsprojects.com), [colorama](https://github.com/tartley/colorama), [PyYAML](https://pyyaml.org) | — | MIT / BSD-3-Clause | Ídem |
| [Python](https://www.python.org) | 3.13 | PSF License | El lenguaje en que está hecho Latido |

## Qt y la LGPL

Qt for Python se distribuye bajo la LGPL-3.0. Latido lo usa sin modificarlo y como bibliotecas aparte (archivos `.dll` y `.pyd` en la carpeta del programa), así que podés reemplazarlas por otra versión compatible. Los textos completos de la LGPL-3.0 y la GPL-3.0 están en `_internal\licencias\PySide6_Essentials\`. El código fuente de Qt for Python está en <https://code.qt.io/cgit/pyside/pyside-setup.git/>.

*Qt for Python is licensed under the LGPL-3.0. Latido uses it unmodified, as separate libraries (`.dll` and `.pyd` files in the program folder), so you can replace them with another compatible version. The full LGPL-3.0 and GPL-3.0 texts are in `_internal\licencias\PySide6_Essentials\`. Source code: <https://code.qt.io/cgit/pyside/pyside-setup.git/>.*

## Herramientas de desarrollo (no se distribuyen)

`docs/vendor/mermaid.min.js` (MIT) se usa solo para ver `docs/diseno.html`. PyInstaller (GPL-2.0 con excepción para el programa generado) e Inno Setup (licencia propia, uso comercial permitido) arman el instalador, pero no forman parte de él más allá de lo que esas licencias permiten.
