"""Backends de chat locales (Ollama y APIs compatibles con OpenAI).

Solo usa biblioteca estándar. La generación corre en QThread.
"""

from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
from http.client import HTTPResponse
from typing import Any

from PySide6.QtCore import QThread, Signal

TIEMPO_LISTADO = 4.0
TIEMPO_GENERACION = 300.0

# Sin proxies: evita filtrar localhost por accidente.
_OPENER_SIN_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _texto_error(error: Exception) -> str:
    if isinstance(error, urllib.error.HTTPError):
        detalle = ""
        try:
            detalle = error.read().decode("utf-8", "replace")[:300]
        except Exception:  # noqa: BLE001
            detalle = ""
        if detalle:
            return f"HTTP {error.code}: {detalle}"
        return f"HTTP {error.code}: {error.reason}"
    if isinstance(error, urllib.error.URLError):
        motivo = error.reason
        if isinstance(motivo, socket.timeout):
            return "El servicio no respondió a tiempo."
        return str(motivo)
    if isinstance(error, socket.timeout):
        return "El servicio no respondió a tiempo."
    return str(error) or error.__class__.__name__


def duracion_milisegundos(valor: object) -> int:
    try:
        nanosegundos = int(valor or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, nanosegundos // 1_000_000)


INSTRUCCION_ESTILO = """\
Eres el modelo «{modelo}», ejecutándose en el equipo del usuario.
Si te preguntan tu nombre, responde «{modelo}».

Formato:
- Responde en el idioma del usuario, con claridad y sin adornos.
- Escribe párrafos de 2 o 3 frases, separados por una línea en blanco.
- No uses títulos en respuestas cortas. Si una respuesta larga los necesita,
  el título ocupa su propia línea y después va una línea en blanco.
- Usa listas solo para pasos o enumeraciones reales, con un elemento por línea.
- Usa negritas solo para uno o dos conceptos importantes, nunca en frases
  enteras.
- No uses tablas, emojis, separadores ni títulos decorativos salvo que el
  usuario los pida expresamente.
- No repitas la pregunta ni empieces con muletillas.
- Si el usuario pide un formato concreto, respétalo por encima de esta guía.
- El código va en bloques con su lenguaje.
"""


def instruccion_estilo(modelo: str) -> str:
    return INSTRUCCION_ESTILO.format(modelo=modelo or "local")


def mensajes_con_sistema(mensajes: list[dict], modelo: str = "") -> list[dict]:
    sistema = {"role": "system", "content": instruccion_estilo(modelo)}
    return [sistema, *mensajes]


class Backend:
    nombre = "backend"
    etiqueta = "Backend"
    host_defecto = "127.0.0.1"
    puerto_defecto = 11434
    usa_instruccion_estilo = True

    def __init__(self, host: str = "", puerto: int | None = None, api_key: str = "", usar_estilo: bool | None = None):
        self.host = (host or self.host_defecto).strip() or self.host_defecto
        self.puerto = int(puerto or self.puerto_defecto)
        self.api_key = (api_key or "").strip()
        self.usar_estilo = self.usa_instruccion_estilo if usar_estilo is None else bool(usar_estilo)

    @property
    def url_base(self) -> str:
        host = self.host
        if host.startswith("http://") or host.startswith("https://"):
            base = host.rstrip("/")
        else:
            base = f"http://{host}"
        # si el host ya trae puerto, no duplicar
        if ":" in base.split("//", 1)[-1].rsplit("/", 1)[0] and not base.rsplit(":", 1)[-1].isdigit():
            return base
        # si ya tiene puerto explícito en host no lo añadimos
        parte = base.split("//", 1)[-1]
        if ":" in parte:
            return base
        return f"{base}:{self.puerto}"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def listar_modelos(self) -> list[str]:
        raise NotImplementedError

    def crear_generador(self, modelo: str, mensajes: list[dict], padre=None) -> "GeneradorBase":
        raise NotImplementedError

    def descripcion_error_conexion(self) -> str:
        return f"No puedo conectar con {self.etiqueta} en {self.url_base}."


class GeneradorBase(QThread):
    fragmento = Signal(str)
    terminado = Signal(int, int)
    fallo = Signal(str)
    incompleto = Signal(str)

    def __init__(self, modelo: str, mensajes: list[dict], backend: Backend | str = None, padre=None):
        # Compat: firma antigua (modelo, mensajes, url_base, padre)
        if isinstance(backend, str) or backend is None:
            from urllib.parse import urlparse
            url = backend or URL_BASE
            p = urlparse(url)
            backend_obj = OllamaBackend(host=p.hostname or "127.0.0.1", puerto=p.port or 11434)
            super().__init__(padre)
            self.backend = backend_obj
        else:
            super().__init__(padre)
            self.backend = backend
        self.modelo = modelo
        self.mensajes = mensajes
        self._detener = False
        self._respuesta: HTTPResponse | None = None
        self._bloqueo = threading.Lock()

    def detener(self) -> None:
        self._detener = True
        with self._bloqueo:
            respuesta = self._respuesta
        if respuesta is not None:
            try:
                respuesta.close()
            except Exception:  # noqa: BLE001
                pass

    def _abrir(self, peticion: urllib.request.Request) -> HTTPResponse:
        respuesta = _OPENER_SIN_PROXY.open(peticion, timeout=TIEMPO_GENERACION)
        with self._bloqueo:
            self._respuesta = respuesta
        return respuesta


class OllamaBackend(Backend):
    nombre = "ollama"
    etiqueta = "Ollama"
    host_defecto = "127.0.0.1"
    puerto_defecto = 11434
    usa_instruccion_estilo = True

    def listar_modelos(self) -> list[str]:
        peticion = urllib.request.Request(
            f"{self.url_base}/api/tags", headers=self._headers(), method="GET"
        )
        with _OPENER_SIN_PROXY.open(peticion, timeout=TIEMPO_LISTADO) as respuesta:
            datos = json.load(respuesta)
        if not isinstance(datos, dict):
            return []
        modelos = datos.get("models")
        if not isinstance(modelos, list):
            return []
        nombres = {
            modelo.get("name")
            for modelo in modelos
            if isinstance(modelo, dict) and isinstance(modelo.get("name"), str)
        }
        return sorted(nombres, key=str.lower)

    def crear_generador(self, modelo: str, mensajes: list[dict], padre=None) -> "GeneradorOllama":
        return GeneradorOllama(modelo, mensajes, self, padre)


class GeneradorOllama(GeneradorBase):
    def run(self) -> None:  # noqa: D401
        mensajes = self.mensajes
        if getattr(self.backend, "usar_estilo", True):
            mensajes = mensajes_con_sistema(self.mensajes, self.modelo)
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "stream": True,
            "options": {"temperature": 0.4},
        }
        peticion = urllib.request.Request(
            f"{self.backend.url_base}/api/chat",
            data=json.dumps(cuerpo).encode("utf-8"),
            headers=self.backend._headers(),
            method="POST",
        )
        try:
            respuesta = self._abrir(peticion)
            with respuesta:
                for linea in respuesta:
                    if self._detener:
                        return
                    linea = linea.strip()
                    if not linea:
                        continue
                    try:
                        evento = json.loads(linea)
                    except ValueError:
                        continue
                    if not isinstance(evento, dict):
                        continue
                    if evento.get("error"):
                        self.fallo.emit(str(evento["error"]))
                        return
                    mensaje = evento.get("message")
                    if isinstance(mensaje, dict):
                        texto = mensaje.get("content")
                        if isinstance(texto, str) and texto:
                            self.fragmento.emit(texto)
                    if evento.get("done"):
                        if evento.get("done_reason") == "error":
                            self.fallo.emit("Ollama informó un error al terminar la respuesta.")
                            return
                        self.terminado.emit(
                            int(evento.get("eval_count") or 0),
                            duracion_milisegundos(evento.get("eval_duration")),
                        )
                        return
            if not self._detener:
                self.incompleto.emit("La respuesta llegó incompleta: la conexión se cortó.")
        except Exception as error:  # noqa: BLE001
            if not self._detener:
                self.fallo.emit(_texto_error(error))
        finally:
            with self._bloqueo:
                self._respuesta = None


class OpenAIBackend(Backend):
    nombre = "openai"
    etiqueta = "OpenAI-compatible"
    host_defecto = "127.0.0.1"
    puerto_defecto = 1234
    usa_instruccion_estilo = False

    @property
    def url_base(self) -> str:
        base = super().url_base
        # Si el usuario ya puso /v1, respetarlo.
        if base.rstrip("/").endswith("/v1"):
            return base.rstrip("/")
        return base.rstrip("/")

    def _url(self, ruta: str) -> str:
        base = self.url_base
        if base.endswith("/v1"):
            return f"{base}{ruta}"
        return f"{base}/v1{ruta}"

    def listar_modelos(self) -> list[str]:
        peticion = urllib.request.Request(
            self._url("/models"), headers=self._headers(), method="GET"
        )
        with _OPENER_SIN_PROXY.open(peticion, timeout=TIEMPO_LISTADO) as respuesta:
            datos = json.load(respuesta)
        if not isinstance(datos, dict):
            return []
        modelos = datos.get("data")
        if not isinstance(modelos, list):
            # Algunos servidores devuelven lista directa
            if isinstance(datos.get("models"), list):
                modelos = datos["models"]
            else:
                return []
        nombres = []
        for modelo in modelos:
            if isinstance(modelo, dict):
                nombre = modelo.get("id") or modelo.get("name")
                if isinstance(nombre, str) and nombre:
                    nombres.append(nombre)
            elif isinstance(modelo, str):
                nombres.append(modelo)
        return sorted(set(nombres), key=str.lower)

    def crear_generador(self, modelo: str, mensajes: list[dict], padre=None) -> "GeneradorOpenAI":
        return GeneradorOpenAI(modelo, mensajes, self, padre)


class GeneradorOpenAI(GeneradorBase):
    def run(self) -> None:  # noqa: D401
        mensajes = self.mensajes
        if getattr(self.backend, "usar_estilo", False):
            mensajes = mensajes_con_sistema(self.mensajes, self.modelo)
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "stream": True,
            "temperature": 0.4,
        }
        peticion = urllib.request.Request(
            self.backend._url("/chat/completions"),
            data=json.dumps(cuerpo).encode("utf-8"),
            headers=self.backend._headers(),
            method="POST",
        )
        texto_total = ""
        try:
            respuesta = self._abrir(peticion)
            with respuesta:
                for linea in respuesta:
                    if self._detener:
                        return
                    if not linea:
                        continue
                    linea = linea.decode("utf-8", "replace").strip()
                    if not linea or not linea.startswith("data:"):
                        continue
                    dato = linea[5:].strip()
                    if dato == "[DONE]":
                        self.terminado.emit(0, 0)
                        return
                    try:
                        evento = json.loads(dato)
                    except ValueError:
                        continue
                    if not isinstance(evento, dict):
                        continue
                    error = evento.get("error")
                    if isinstance(error, dict):
                        self.fallo.emit(str(error.get("message") or error))
                        return
                    opciones = evento.get("choices")
                    if not isinstance(opciones, list) or not opciones:
                        continue
                    opcion = opciones[0]
                    if not isinstance(opcion, dict):
                        continue
                    delta = opcion.get("delta")
                    if isinstance(delta, dict):
                        contenido = delta.get("content")
                        if isinstance(contenido, str) and contenido:
                            texto_total += contenido
                            self.fragmento.emit(contenido)
                    if opcion.get("finish_reason") in {"stop", "length", "tool_calls"}:
                        self.terminado.emit(0, 0)
                        return
            if not self._detener:
                # Algunos servidores cierran sin [DONE] pero con contenido.
                if texto_total:
                    self.terminado.emit(0, 0)
                else:
                    self.incompleto.emit("La respuesta llegó incompleta: la conexión se cortó.")
        except Exception as error:  # noqa: BLE001
            if not self._detener:
                self.fallo.emit(_texto_error(error))
        finally:
            with self._bloqueo:
                self._respuesta = None


BACKENDS: dict[str, type[Backend]] = {
    "ollama": OllamaBackend,
    "openai": OpenAIBackend,
}


def crear_backend(nombre: str, host: str = "", puerto: int | None = None, api_key: str = "", usar_estilo: bool | None = None) -> Backend:
    clase = BACKENDS.get((nombre or "ollama").lower(), OllamaBackend)
    return clase(host=host, puerto=puerto, api_key=api_key, usar_estilo=usar_estilo)


class CargadorModelos(QThread):
    """Consulta modelos del backend fuera del hilo de la interfaz."""

    listos = Signal(list)
    fallo = Signal(str)

    def __init__(self, backend: Backend, padre=None):
        super().__init__(padre)
        self.backend = backend

    def run(self) -> None:  # noqa: D401
        try:
            self.listos.emit(self.backend.listar_modelos())
        except Exception as error:  # noqa: BLE001
            self.fallo.emit(_texto_error(error))


# Compatibilidad hacia atrás
URL_BASE = "http://127.0.0.1:11434"
