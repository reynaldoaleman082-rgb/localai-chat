# LocalAI Chat

Cliente de escritorio minimalista para conversar con **modelos locales** (Ollama, LM Studio, vLLM, llama.cpp, KoboldCPP...).
Interfaz de chat simple, sin herramientas ni telemetría: los datos se quedan en tu equipo.

## Funciones

- **Multi-backend**: cambia entre Ollama, LM Studio, vLLM, llama.cpp server y otros compatibles con OpenAI.
- Lista y selecciona los modelos instalados en el backend activo.
- Respuestas en streaming, con botón para detener (Esc).
- Instrucciones de estilo opcionales para que las respuestas se lean bien: párrafos cortos, sin tablas ni adornos.
- Cambio de modelo real: al cambiarlo se abre una conversación nueva.
- Conversaciones en barra lateral: nueva, buscar, renombrar y eliminar, con el modelo usado en cada una.
- Título automático a partir del primer mensaje.
- Historial persistente con guardado atómico y respaldo.
- Markdown renderizado (títulos, listas, tablas, código, enlaces), reparando los títulos y las listas que el modelo deja pegados.
- Copia de la respuesta ya formateada, sin símbolos de Markdown.
- Tema claro y oscuro.
- Atajos de teclado y foco visible (accesibilidad).

## Requisitos

- Python 3.11+
- PySide6
- **Al menos un backend local corriendo**:
  - **Ollama** (por defecto en `http://127.0.0.1:11434`)
  - **LM Studio** (server en `http://127.0.0.1:1234/v1`)
  - **vLLM / llama.cpp server / KoboldCPP** (endpoint OpenAI-compatible)

## Instalación rápida (desarrollo)

```bash
git clone https://github.com/reynaldoaleman082-rgb/localai-chat
cd localai-chat
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Esto deja el comando `localai-chat` disponible en tu PATH.

## Instalación para usuario final (AppImage)

Descarga el último `localai-chat-<version>-x86_64.AppImage` de la [página de releases](https://github.com/reynaldoaleman082-rgb/localai-chat/releases), dale permisos de ejecución y ejecútalo:

```bash
chmod +x localai-chat-*.AppImage
./localai-chat-*.AppImage
```

## Uso

```bash
localai-chat
```

Al arrancar, intenta conectar a Ollama en localhost. Si no está disponible, abre Preferencias (Ctrl+,) y configura tu backend.

### Atajos

| Atajo | Acción |
|---|---|
| `Enter` | Enviar |
| `Mayús+Enter` | Salto de línea |
| `Esc` | Detener la generación |
| `Ctrl+N` | Nueva conversación |
| `Ctrl+F` | Buscar conversaciones |
| `Ctrl+B` | Mostrar u ocultar la barra lateral |
| `Ctrl+R` | Recargar modelos del backend actual |
| `Ctrl+Shift+T` | Cambiar tema |
| `F2` | Renombrar la conversación activa |
| `Inicio` / `Fin` | Ir al principio o al final |
| `Ctrl+Q` | Salir |
| `Ctrl+,` | Preferencias (backend, host, puerto, API key) |

## Configuración de backends

En **Preferencias → Backend** puedes elegir:

| Backend | Host por defecto | Puerto | Endpoint modelos | Endpoint chat |
|---|---|---|---|---|
| **Ollama** | `127.0.0.1` | `11434` | `/api/tags` | `/api/chat` |
| **OpenAI-compatible** (LM Studio, vLLM, llama.cpp) | `127.0.0.1` | `1234` | `/v1/models` | `/v1/chat/completions` |

- **API Key**: opcional (algunos backends la requieren).
- **Instrucción de estilo**: toggle por backend (solo Ollama la usa por defecto).

## Datos

- Conversaciones: `~/.local/share/localai-chat/conversaciones.json` (y `.bak` como respaldo).
- Preferencias: `~/.config/localai-chat/localai-chat.conf`.

La carpeta de datos se crea con permisos `0700` y los archivos con `0600`: solo tu usuario puede leer el historial.

## Limitaciones conocidas

- El contexto lo decide el backend (Ollama: 4096 tokens por defecto).
- Detener la respuesta corta en cuanto llega el siguiente fragmento.
- Modelos con razonamiento separado (`thinking`) no muestran esa parte en esta versión.
- Los enlaces del markdown se abren en el navegador del sistema.
- Cambiar de modelo a mitad de conversación abre una conversación nueva.
- El selector de modelo se deshabilita mientras el modelo está escribiendo.

## Fallos posibles

| Síntoma | Solución |
|---|---|
| «No puedo conectar con el backend» | Verifica que el servicio esté activo y host/puerto en Preferencias. |
| No aparece ningún modelo | Descarga un modelo en tu backend y pulsa `Ctrl+R`. |
| La ventana no abre | Comprueba que PySide6 está instalado (`pip install PySide6`). |

## Pruebas

```bash
python -m unittest discover -s tests -v
```

Las pruebas no tocan tus datos ni tus ajustes: cada una usa carpetas temporales.

## Licencia

MIT — úsalo, modifícalo, distribúyelo libremente.
