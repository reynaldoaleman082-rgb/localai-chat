"""Compatibilidad: reexporta el backend Ollama (API antigua de la app)."""

from .backends import (  # noqa: F401
    URL_BASE,
    TIEMPO_LISTADO,
    TIEMPO_GENERACION,
    _OPENER_SIN_PROXY,
    _texto_error,
    duracion_milisegundos,
    instruccion_estilo,
    mensajes_con_sistema,
    OllamaBackend,
    GeneradorOllama as Generador,
    CargadorModelos as _CargadorBase,
)

_ms = duracion_milisegundos

_backend = OllamaBackend()

def listar_modelos(url_base: str = URL_BASE) -> list[str]:
    b = OllamaBackend(host=url_base.replace("http://", "").replace("https://", "").split(":")[0] if url_base else "", puerto=int(url_base.rsplit(":",1)[-1]) if url_base and ":" in url_base.rsplit("/",1)[-1] else None)
    # simpler: honor url_base
    b2 = OllamaBackend()
    # override url_base via host parsing
    from urllib.parse import urlparse
    p = urlparse(url_base)
    if p.hostname:
        b2.host = p.hostname
    if p.port:
        b2.puerto = p.port
    return b2.listar_modelos()


class CargadorModelos(_CargadorBase):
    def __init__(self, url_base: str = URL_BASE, padre=None):
        from urllib.parse import urlparse
        p = urlparse(url_base)
        b = OllamaBackend(host=p.hostname or "127.0.0.1", puerto=p.port or 11434)
        super().__init__(b, padre)
        self.url_base = url_base
