#!/usr/bin/env bash
# Arranca el backend si hace falta y abre la aplicación.
set -u

DIRECTORIO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ -x "$DIRECTORIO/.venv/bin/python" ]; then
    PYTHON="$DIRECTORIO/.venv/bin/python"
else
    PYTHON="$(command -v python3 || true)"
fi

if [ -z "$PYTHON" ]; then
    echo "No encuentro Python 3. Instala python3 y PySide6." >&2
    exit 1
fi

if ! "$PYTHON" -c "import PySide6" >/dev/null 2>&1; then
    echo "Falta PySide6 en $PYTHON." >&2
    echo "Instálalo con: $PYTHON -m pip install PySide6" >&2
    exit 1
fi

# Intenta arrancar el servicio de usuario de Ollama sin fallar si ya está.
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user is-active --quiet ollama 2>/dev/null \
        || systemctl --user start ollama >/dev/null 2>&1 \
        || true
fi

# Espera a que la API de Ollama responda (máximo 20 segundos).
if command -v curl >/dev/null 2>&1; then
    for _ in $(seq 1 40); do
        if curl -fsS --max-time 1 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
            break
        fi
        sleep 0.5
    done
fi

exec "$PYTHON" -m localai_chat "$@"
