#!/usr/bin/env python3
"""Punto de entrada de LocalAI Chat."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

# Permite ejecutar el archivo directamente desde la carpeta del proyecto.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from localai_chat.almacen import directorio_datos
from localai_chat.ventana import Ventana  # noqa: E402


def main() -> int:
    QApplication.setApplicationName("LocalAI Chat")
    QApplication.setOrganizationName("localai")
    QApplication.setApplicationDisplayName("LocalAI Chat")
    aplicacion = QApplication(sys.argv)
    aplicacion.setDesktopFileName("localai-chat")

    ruta_bloqueo = directorio_datos() / "localai-chat.lock"
    ruta_bloqueo.parent.mkdir(parents=True, exist_ok=True)
    bloqueo = QLockFile(str(ruta_bloqueo))
    bloqueo.setStaleLockTime(0)
    if not bloqueo.tryLock(100):
        QMessageBox.information(
            None,
            "LocalAI Chat",
            "LocalAI Chat ya está abierta.",
        )
        return 0

    ventana = Ventana(aplicacion)
    aplicacion._bloqueo_instancia = bloqueo  # evita que se libere antes de salir
    ventana.show()
    return aplicacion.exec()


if __name__ == "__main__":
    raise SystemExit(main())
