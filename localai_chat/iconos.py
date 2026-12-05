"""Iconos vectoriales dibujados con QPainter.

No dependen del tema de iconos del sistema: se generan al vuelo con el color
del tema activo y se ven nítidos en pantallas HiDPI.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def icono(nombre: str, color: str, tamano: int = 18) -> QIcon:
    """Crea un QIcon con el trazo indicado."""
    pixeles = tamano * 2
    mapa = QPixmap(pixeles, pixeles)
    mapa.fill(Qt.transparent)
    mapa.setDevicePixelRatio(2.0)

    pintor = QPainter(mapa)
    pintor.setRenderHint(QPainter.Antialiasing, True)
    lapiz = QPen(QColor(color))
    lapiz.setWidthF(1.7)
    lapiz.setCapStyle(Qt.RoundCap)
    lapiz.setJoinStyle(Qt.RoundJoin)
    pintor.setPen(lapiz)
    pintor.setBrush(Qt.NoBrush)
    pintor.scale(tamano / 20.0, tamano / 20.0)
    _dibujar(pintor, nombre, QColor(color))
    pintor.end()
    return QIcon(mapa)


def _dibujar(pintor: QPainter, nombre: str, color: QColor) -> None:
    if nombre in {"nueva", "renombrar"}:
        ruta = QPainterPath()
        ruta.moveTo(13.2, 3.3)
        ruta.lineTo(16.7, 6.8)
        ruta.lineTo(7.2, 16.3)
        ruta.lineTo(3.3, 16.7)
        ruta.lineTo(3.7, 12.8)
        ruta.closeSubpath()
        pintor.drawPath(ruta)
        pintor.drawLine(QPointF(11.2, 5.3), QPointF(14.7, 8.8))
    elif nombre == "buscar":
        pintor.drawEllipse(QRectF(3.2, 3.2, 10.4, 10.4))
        pintor.drawLine(QPointF(12.2, 12.2), QPointF(16.8, 16.8))
    elif nombre == "panel":
        pintor.drawRoundedRect(QRectF(2.5, 3.5, 15, 13), 3, 3)
        pintor.drawLine(QPointF(8, 3.8), QPointF(8, 16.2))
    elif nombre == "luna":
        circulo = QPainterPath()
        circulo.addEllipse(QRectF(3.2, 3.2, 13.6, 13.6))
        recorte = QPainterPath()
        recorte.addEllipse(QRectF(8.8, 1.2, 12.4, 12.4))
        pintor.drawPath(circulo.subtracted(recorte))
    elif nombre == "sol":
        pintor.drawEllipse(QRectF(7, 7, 6, 6))
        radios = [
            (10, 1.6, 10, 3.4),
            (10, 16.6, 10, 18.4),
            (1.6, 10, 3.4, 10),
            (16.6, 10, 18.4, 10),
            (4.1, 4.1, 5.4, 5.4),
            (14.6, 14.6, 15.9, 15.9),
            (4.1, 15.9, 5.4, 14.6),
            (14.6, 5.4, 15.9, 4.1),
        ]
        for x1, y1, x2, y2 in radios:
            pintor.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif nombre == "enviar":
        pintor.drawLine(QPointF(10, 16.4), QPointF(10, 4.2))
        pintor.drawLine(QPointF(5.1, 9.1), QPointF(10, 4.2))
        pintor.drawLine(QPointF(14.9, 9.1), QPointF(10, 4.2))
    elif nombre == "detener":
        pintor.drawRoundedRect(QRectF(6.6, 6.6, 6.8, 6.8), 1.4, 1.4)
    elif nombre == "copiar":
        pintor.drawRoundedRect(QRectF(7.4, 3.4, 8.8, 9.6), 2, 2)
        pintor.drawRoundedRect(QRectF(3.8, 7.2, 8.8, 9.4), 2, 2)
    elif nombre == "refrescar":
        pintor.drawArc(QRectF(3.6, 3.6, 12.8, 12.8), 40 * 16, 285 * 16)
        puntas = QPainterPath()
        puntas.moveTo(11.4, 15.4)
        puntas.lineTo(14.7, 16.1)
        puntas.lineTo(15.2, 12.8)
        puntas.closeSubpath()
        pintor.drawPath(puntas)
    elif nombre == "eliminar":
        pintor.drawLine(QPointF(3.4, 5.4), QPointF(16.6, 5.4))
        pintor.drawLine(QPointF(8, 3.2), QPointF(12, 3.2))
        ruta = QPainterPath()
        ruta.moveTo(5.1, 5.5)
        ruta.lineTo(6.1, 16.5)
        ruta.lineTo(13.9, 16.5)
        ruta.lineTo(14.9, 5.5)
        pintor.drawPath(ruta)
        pintor.drawLine(QPointF(8.5, 8.4), QPointF(8.9, 13.6))
        pintor.drawLine(QPointF(11.5, 8.4), QPointF(11.1, 13.6))
    elif nombre == "menu":
        pintor.save()
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(color)
        for x in (5.2, 10, 14.8):
            pintor.drawEllipse(QPointF(x, 10), 1.15, 1.15)
        pintor.restore()
    elif nombre == "chat":
        ruta = QPainterPath()
        ruta.addRoundedRect(QRectF(2.6, 3.4, 14.8, 11.4), 3.4, 3.4)
        pintor.drawPath(ruta)
        cola = QPainterPath()
        cola.moveTo(6.2, 14.4)
        cola.lineTo(5.4, 17.6)
        cola.lineTo(9.4, 14.4)
        pintor.drawPath(cola)
        pintor.save()
        pintor.setPen(Qt.NoPen)
        pintor.setBrush(color)
        for x in (7.2, 10, 12.8):
            pintor.drawEllipse(QPointF(x, 9.1), 0.85, 0.85)
        pintor.restore()
