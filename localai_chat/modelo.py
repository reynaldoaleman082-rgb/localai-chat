"""Dominio de la aplicación: conversaciones y mensajes.

Este módulo no importa Qt ni conoce HTTP: solo reglas y datos.
"""

from __future__ import annotations

import math
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

TITULO_INICIAL = "Nueva conversación"
LIMITE_TITULO = 48
ROLES_VALIDOS = {"user", "assistant"}


def ahora() -> float:
    """Marca de tiempo en segundos desde la época."""
    return time.time()


def titulo_desde(texto: str, limite: int = LIMITE_TITULO) -> str:
    """Resume el primer mensaje en un título corto de una sola línea."""
    limpio = " ".join(str(texto).split())
    if not limpio:
        return TITULO_INICIAL
    if len(limpio) <= limite:
        return limpio
    return limpio[:limite].rstrip() + "…"


@dataclass
class Mensaje:
    rol: str
    contenido: str

    def a_dict(self) -> dict[str, str]:
        """Formato que entiende la API de Ollama."""
        return {"role": self.rol, "content": self.contenido}

    @classmethod
    def desde_dict(cls, datos: Any) -> "Mensaje | None":
        """Reconstruye un mensaje válido o descarta el dato corrupto."""
        if not isinstance(datos, dict):
            return None
        rol = datos.get("role")
        contenido = datos.get("content")
        if rol not in ROLES_VALIDOS or not isinstance(contenido, str):
            return None
        return cls(rol=rol, contenido=contenido)


@dataclass
class Conversacion:
    id: str
    titulo: str
    modelo: str
    mensajes: list[Mensaje] = field(default_factory=list)
    creada: float = field(default_factory=ahora)
    actualizada: float = field(default_factory=ahora)

    @classmethod
    def nueva(cls, modelo: str = "") -> "Conversacion":
        return cls(id=uuid.uuid4().hex, titulo=TITULO_INICIAL, modelo=modelo)

    def agregar(self, rol: str, contenido: str) -> Mensaje:
        """Añade un mensaje y actualiza el título si es el primero del usuario."""
        if rol not in ROLES_VALIDOS:
            raise ValueError(f"rol no válido: {rol}")
        mensaje = Mensaje(rol=rol, contenido=contenido)
        self.mensajes.append(mensaje)
        if rol == "user" and self.titulo in ("", TITULO_INICIAL):
            self.titulo = titulo_desde(contenido)
        self.actualizada = ahora()
        return mensaje

    def renombrar(self, titulo: str) -> None:
        limpio = " ".join(str(titulo).split())
        if not limpio:
            raise ValueError("El título no puede estar vacío.")
        self.titulo = limpio[:80]

    def vacia(self) -> bool:
        return not self.mensajes

    def para_ollama(self) -> list[dict[str, str]]:
        return [mensaje.a_dict() for mensaje in self.mensajes]

    def a_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "titulo": self.titulo,
            "modelo": self.modelo,
            "mensajes": [mensaje.a_dict() for mensaje in self.mensajes],
            "creada": self.creada,
            "actualizada": self.actualizada,
        }

    @classmethod
    def desde_dict(cls, datos: Any) -> "Conversacion | None":
        """Reconstruye una conversación válida o descarta el dato corrupto."""
        if not isinstance(datos, dict):
            return None
        identificador = datos.get("id")
        titulo = datos.get("titulo")
        if not isinstance(identificador, str) or not identificador:
            return None
        if not isinstance(titulo, str):
            return None
        modelo = datos.get("modelo") if isinstance(datos.get("modelo"), str) else ""
        mensajes_crudos = datos.get("mensajes", [])
        if not isinstance(mensajes_crudos, list):
            return None
        mensajes = []
        for dato in mensajes_crudos:
            mensaje = Mensaje.desde_dict(dato)
            if mensaje is not None:
                mensajes.append(mensaje)
        creada = datos.get("creada")
        actualizada = datos.get("actualizada")
        creada = (
            float(creada)
            if isinstance(creada, (int, float)) and math.isfinite(float(creada))
            else ahora()
        )
        actualizada = (
            float(actualizada)
            if isinstance(actualizada, (int, float)) and math.isfinite(float(actualizada))
            else creada
        )
        return cls(
            id=identificador,
            titulo=titulo or TITULO_INICIAL,
            modelo=modelo,
            mensajes=mensajes,
            creada=creada,
            actualizada=actualizada,
        )
