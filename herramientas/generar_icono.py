#!/usr/bin/env python3
"""Genera los PNG del icono a partir de icono.svg.

Uso: python3 herramientas/generar_icono.py
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def main() -> int:
    raiz = Path(__file__).resolve().parent.parent
    origen = raiz / "icono.svg"
    if not origen.exists():
        raise SystemExit(f"No existe {origen}")

    renderizador = QSvgRenderer(str(origen))
    if not renderizador.isValid():
        raise SystemExit("El SVG no es válido.")

    for tamano, nombre in ((512, "icono@512.png"), (256, "icono.png")):
        imagen = QImage(tamano, tamano, QImage.Format_ARGB32)
        imagen.fill(Qt.transparent)
        pintor = QPainter(imagen)
        pintor.setRenderHint(QPainter.Antialiasing, True)
        renderizador.render(pintor)
        pintor.end()
        destino = raiz / nombre
        if not imagen.save(str(destino), "PNG"):
            raise SystemExit(f"No se pudo guardar {destino}")
        print(f"generado: {destino}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
