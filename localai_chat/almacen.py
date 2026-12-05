"""Persistencia de conversaciones en JSON.

El guardado es atómico: se escribe un archivo temporal, se conserva una copia
de respaldo del archivo anterior y solo entonces se reemplaza el principal.
Si el principal está corrupto al arrancar, se intenta el respaldo.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
from contextlib import contextmanager
from pathlib import Path
from time import time_ns
from typing import Iterator

from .modelo import Conversacion

NOMBRE_APP = "localai-chat"


def directorio_datos() -> Path:
    """Carpeta de datos del usuario, respetando XDG_DATA_HOME."""
    base = os.environ.get("XDG_DATA_HOME")
    if base:
        return Path(base) / NOMBRE_APP
    return Path.home() / ".local" / "share" / NOMBRE_APP


def _restringir(ruta: Path, modo: int) -> None:
    """Ajusta permisos sin fallar en sistemas que no los admiten."""
    try:
        os.chmod(ruta, modo)
    except OSError:
        pass


class Almacen:
    """Lee y escribe la lista de conversaciones con respaldo automático."""

    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.respaldo = self.ruta.with_name(self.ruta.name + ".bak")
        self.bloqueo = self.ruta.with_name(self.ruta.name + ".lock")

    @classmethod
    def predeterminado(cls) -> "Almacen":
        return cls(directorio_datos() / "conversaciones.json")

    @contextmanager
    def _bloquear(self) -> Iterator[None]:
        """Serializa lecturas y escrituras entre procesos."""
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        _restringir(self.ruta.parent, 0o700)
        descriptor = os.open(self.bloqueo, os.O_RDWR | os.O_CREAT, 0o600)
        _restringir(self.bloqueo, 0o600)
        try:
            with os.fdopen(descriptor, "r+b", closefd=True) as archivo:
                fcntl.flock(archivo.fileno(), fcntl.LOCK_EX)
                yield
        finally:
            # os.fdopen cierra el descriptor.
            pass

    def cargar(self) -> list[Conversacion]:
        """Devuelve las conversaciones válidas del principal o del respaldo."""
        with self._bloquear():
            for ruta in (self.ruta, self.respaldo):
                if not ruta.exists():
                    continue
                conversaciones = self._leer(ruta)
                if conversaciones is None:
                    continue
                # Si se recuperó del respaldo, se promueve a archivo principal.
                if ruta == self.respaldo:
                    try:
                        self._guardar(conversaciones, preservar_respaldo=True)
                    except OSError:
                        pass
                return conversaciones
            return []

    def _leer(self, ruta: Path) -> list[Conversacion] | None:
        """Convierte un archivo en conversaciones; None si no es utilizable."""
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(datos, list):
            return None
        conversaciones: list[Conversacion] = []
        for dato in datos:
            conversacion = Conversacion.desde_dict(dato)
            if conversacion is not None:
                conversaciones.append(conversacion)
                continue
            # Dict con forma de conversación pero esquema inválido: corrupción.
            # Dicts/no-dicts sin forma de conversación se ignoran por tolerancia.
            if isinstance(dato, dict):
                claves = {"id", "titulo", "modelo", "mensajes", "creada", "actualizada"}
                if claves.intersection(dato.keys()):
                    return None
            # Elemento basura o ajeno: se ignora.
        return conversaciones

    def guardar(self, conversaciones: list[Conversacion]) -> None:
        """Escribe de forma atómica y mantiene el respaldo anterior."""
        with self._bloquear():
            self._guardar(conversaciones, preservar_respaldo=False)

    def _guardar(
        self, conversaciones: list[Conversacion], preservar_respaldo: bool
    ) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        _restringir(self.ruta.parent, 0o700)
        temporal = self.ruta.with_name(
            f"{self.ruta.name}.{os.getpid()}.{time_ns()}.tmp"
        )
        texto = json.dumps(
            [conversacion.a_dict() for conversacion in conversaciones],
            ensure_ascii=False,
            indent=1,
        )
        # El archivo nace privado: el historial puede contener datos personales.
        descriptor = os.open(
            temporal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600
        )
        try:
            _restringir(temporal, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as archivo:
                archivo.write(texto)
                archivo.flush()
                os.fsync(archivo.fileno())
        except Exception:
            try:
                os.close(descriptor)
            except OSError:
                pass
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        try:
            if self.ruta.exists() and not preservar_respaldo:
                shutil.copy2(self.ruta, self.respaldo)
                _restringir(self.respaldo, 0o600)
            os.replace(temporal, self.ruta)
            _restringir(self.ruta, 0o600)
        finally:
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                pass
