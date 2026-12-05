"""Cliente mínimo de la API local de Ollama.

Solo usa la biblioteca estándar: no hay dependencias HTTP externas.
La generación vive en un QThread para no bloquear la interfaz.
"""

from __future__ import annotations

import json
import socket
import threading
import urllib.error
import urllib.request
from http.client import HTTPResponse

from PySide6.QtCore import QThread, Signal

URL_BASE = "http://127.0.0.1:11434"
TIEMPO_LISTADO = 4.0
TIEMPO_GENERACION = 300.0

# Las peticiones van siempre directas al loopback local. Ignoramos proxies del
# entorno para que el historial no salga del equipo por accidente.
_OPENER_SIN_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# Guía de estilo que se envía en cada petición como mensaje de sistema.
# Los modelos pequeños se liaban con el formato: escribían títulos pegados al
# párrafo, tablas y listas comprimidas en una sola línea. Con estas reglas el
# K2 pasa de 40 líneas con 6 títulos y 22 líneas de tabla a párrafos limpios.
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
    """Instrucciones de estilo adaptadas al modelo que va a responder."""
    return INSTRUCCION_ESTILO.format(modelo=modelo or "local")


def mensajes_con_sistema(
    mensajes: list[dict], modelo: str = ""
) -> list[dict]:
    """Antepone las instrucciones de estilo sin tocar el historial guardado."""
    sistema = {"role": "system", "content": instruccion_estilo(modelo)}
    return [sistema, *mensajes]


def duracion_milisegundos(valor: object) -> int:
    """Convierte los nanosegundos de Ollama a milisegundos.

    Qt transporta enteros de 32 bits: los nanosegundos de una generación
    normal (más de 2 segundos) desbordaban la señal y el chat terminaba con
    un «OverflowError» en lugar de dar la respuesta por buena.
    """
    try:
        nanosegundos = int(valor or 0)
    except (TypeError, ValueError):
        return 0
    return max(0, nanosegundos // 1_000_000)


def _texto_error(error: Exception) -> str:
    """Traduce errores técnicos a un mensaje breve para la interfaz."""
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


def listar_modelos(url_base: str = URL_BASE) -> list[str]:
    """Nombres de los modelos instalados, ordenados alfabéticamente."""
    peticion = urllib.request.Request(f"{url_base}/api/tags", method="GET")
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


class CargadorModelos(QThread):
    """Consulta /api/tags fuera del hilo de la interfaz."""

    listos = Signal(list)
    fallo = Signal(str)

    def __init__(self, url_base: str = URL_BASE, padre=None):
        super().__init__(padre)
        self.url_base = url_base

    def run(self) -> None:  # noqa: D401
        try:
            self.listos.emit(listar_modelos(self.url_base))
        except Exception as error:  # noqa: BLE001
            self.fallo.emit(_texto_error(error))


class Generador(QThread):
    """Envía el historial a /api/chat y emite la respuesta por fragmentos."""

    fragmento = Signal(str)
    terminado = Signal(int, int)  # tokens evaluados, duración en milisegundos
    fallo = Signal(str)
    incompleto = Signal(str)

    def __init__(
        self,
        modelo: str,
        mensajes: list[dict],
        url_base: str = URL_BASE,
        padre=None,
    ):
        super().__init__(padre)
        self.modelo = modelo
        self.mensajes = mensajes
        self.url_base = url_base
        self._detener = False
        self._respuesta: HTTPResponse | None = None
        self._bloqueo = threading.Lock()

    def detener(self) -> None:
        """Pide detener la generación y cierra la conexión activa."""
        self._detener = True
        with self._bloqueo:
            respuesta = self._respuesta
        if respuesta is not None:
            try:
                respuesta.close()
            except Exception:  # noqa: BLE001
                pass

    def run(self) -> None:  # noqa: D401
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes_con_sistema(self.mensajes, self.modelo),
            "stream": True,
            "options": {"temperature": 0.4},
        }
        peticion = urllib.request.Request(
            f"{self.url_base}/api/chat",
            data=json.dumps(cuerpo).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        respuesta = None
        try:
            respuesta = _OPENER_SIN_PROXY.open(peticion, timeout=TIEMPO_GENERACION)
            with self._bloqueo:
                self._respuesta = respuesta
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
                    # El razonamiento de algunos modelos llega aparte;
                    # esta versión solo muestra el contenido final.
                    texto = mensaje.get("content")
                    if isinstance(texto, str) and texto:
                        self.fragmento.emit(texto)
                if evento.get("done"):
                    if evento.get("done_reason") == "error":
                        self.fallo.emit("Ollama informó un error al terminar la respuesta.")
                        return
                    tokens = int(evento.get("eval_count") or 0)
                    duracion = duracion_milisegundos(evento.get("eval_duration"))
                    self.terminado.emit(tokens, duracion)
                    return
            if self._detener:
                return
            self.incompleto.emit("La respuesta se cortó antes de terminar.")
        except Exception as error:  # noqa: BLE001
            if self._detener:
                return
            self.fallo.emit(_texto_error(error))
        finally:
            with self._bloqueo:
                self._respuesta = None
            if respuesta is not None:
                try:
                    respuesta.close()
                except Exception:  # noqa: BLE001
                    pass
