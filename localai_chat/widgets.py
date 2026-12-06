"""Widgets propios de la interfaz de chat.

Cada pieza conoce solo lo necesario para pintarse: no habla con Ollama ni
guarda nada en disco. Las acciones suben por señales.
"""

from __future__ import annotations

import math
import time

from PySide6.QtCore import (
    QEvent,
    QMimeData,
    QPoint,
    QPointF,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPalette,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from . import markdown
from .iconos import icono
from .tema import TEMAS, color_tema, movimiento_reducido, repolish


def tiempo_relativo(marca: float) -> str:
    """Texto breve tipo «hace 4 min» para la lista lateral."""
    segundos = max(0.0, time.time() - marca)
    if segundos < 60:
        return "ahora"
    minutos = int(segundos // 60)
    if minutos < 60:
        return f"hace {minutos} min"
    horas = int(minutos // 60)
    if horas < 24:
        return f"hace {horas} h"
    dias = int(horas // 24)
    if dias < 7:
        return f"hace {dias} d"
    return time.strftime("%d/%m/%Y", time.localtime(marca))


class EtiquetaElidida(QLabel):
    """Etiqueta de una línea que recorta el texto al ancho disponible.

    El recorte se recalcula en cada cambio de tamaño, así el título de la
    cabecera nunca queda cortado a mitad de una letra.
    """

    def __init__(self, texto: str = "", padre=None):
        super().__init__(texto, padre)
        self._texto_completo = texto
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def set_texto_completo(self, texto: str) -> None:
        self._texto_completo = texto
        self.setToolTip(texto)
        self.setAccessibleName(texto)
        self._recortar()

    def texto_completo(self) -> str:
        return self._texto_completo

    def _recortar(self) -> None:
        ancho = max(0, self.contentsRect().width())
        metricas = QFontMetrics(self.font())
        self.setText(
            metricas.elidedText(self._texto_completo, Qt.ElideRight, ancho)
        )

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._recortar()


class DelegadoModelo(QStyledItemDelegate):
    """Filas compactas y resaltado redondeado para el desplegable.

    La hoja de estilos no aplica bien las reglas ::item en los desplegables
    de Qt, así que el fondo y el redondeo se pintan aquí.
    """

    ALTO_FILA = 24
    RADIO = 8
    MARGEN = 3
    SANGRIA = 6

    def sizeHint(self, opcion, indice) -> QSize:
        ancho = super().sizeHint(opcion, indice).width()
        return QSize(ancho, self.ALTO_FILA)

    def paint(self, pintor, opcion, indice) -> None:
        seleccionado = bool(opcion.state & QStyle.State_Selected)
        bajo_raton = bool(opcion.state & QStyle.State_MouseOver)
        if seleccionado or bajo_raton:
            fondo = color_tema("activo" if seleccionado else "hover")
            recuadro = opcion.rect.adjusted(self.MARGEN, 2, -self.MARGEN, -2)
            pintor.save()
            pintor.setRenderHint(QPainter.Antialiasing, True)
            pintor.setPen(Qt.NoPen)
            pintor.setBrush(fondo)
            pintor.drawRoundedRect(recuadro, self.RADIO, self.RADIO)
            pintor.restore()

        # Se delega el texto en el estilo, sin su selección ni su foco.
        copia = QStyleOptionViewItem(opcion)
        copia.state &= ~QStyle.State_Selected
        copia.state &= ~QStyle.State_MouseOver
        copia.state &= ~QStyle.State_HasFocus
        copia.rect = copia.rect.adjusted(self.SANGRIA, 0, -self.SANGRIA, 0)
        copia.palette.setColor(QPalette.Text, color_tema("texto"))
        super().paint(pintor, copia, indice)


class ListaModelos(QListWidget):
    """Lista del desplegable: Enter elige el modelo y Escape lo cierra."""

    def keyPressEvent(self, evento) -> None:
        if evento.key() in (Qt.Key_Return, Qt.Key_Enter):
            actual = self.currentItem()
            if actual is not None:
                self.itemActivated.emit(actual)
            evento.accept()
            return
        if evento.key() == Qt.Key_Escape:
            self.window().close()
            evento.accept()
            return
        super().keyPressEvent(evento)


class PopupModelos(QFrame):
    """Desplegable propio, redondeado y compacto, para elegir el modelo."""

    RADIO = 14
    MARGEN = 4

    def __init__(self, combo, nombre_lista: str = "Modelos disponibles"):
        super().__init__(
            combo, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint
        )
        self.combo = combo
        self.setObjectName("PopupModelos")
        # Con la ventana translúcida, las esquinas del panel se ven redondeadas
        # también en Wayland, donde las máscaras no recortan la silueta.
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        caja = QVBoxLayout(self)
        caja.setContentsMargins(
            self.MARGEN, self.MARGEN, self.MARGEN, self.MARGEN
        )
        caja.setSpacing(0)

        self.lista = ListaModelos()
        self.lista.setObjectName("ListaModelos")
        self.lista.setItemDelegate(DelegadoModelo(self.lista))
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.lista.setMouseTracking(True)
        self.lista.viewport().setMouseTracking(True)
        self.lista.viewport().setAutoFillBackground(False)
        self.lista.setAttribute(Qt.WA_TranslucentBackground, True)
        self.lista.setAccessibleName(nombre_lista)
        caja.addWidget(self.lista)

        self.lista.itemClicked.connect(self._elegir)
        self.lista.itemActivated.connect(self._elegir)

    def paintEvent(self, evento) -> None:
        # La hoja de estilos no recorta el panel emergente en Wayland, así que
        # el fondo y el borde redondeados se pintan a mano.
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing, True)
        contorno = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        pintor.setPen(QPen(color_tema("borde"), 1))
        pintor.setBrush(color_tema("superficie"))
        pintor.drawRoundedRect(contorno, self.RADIO, self.RADIO)
        pintor.end()

    def abrir(self) -> None:
        """Rellena, dimensiona y muestra el desplegable junto al selector."""
        self.lista.clear()
        for indice in range(self.combo.count()):
            elemento = QListWidgetItem(self.combo.itemText(indice))
            elemento.setData(Qt.UserRole, indice)
            self.lista.addItem(elemento)
        self.lista.setCurrentRow(max(self.combo.currentIndex(), 0))

        filas = max(1, min(self.lista.count(), 8))
        alto_lista = filas * DelegadoModelo.ALTO_FILA
        self.lista.setFixedHeight(alto_lista)
        # El panel nunca es más estrecho que el selector, pero crece si una
        # opción no cabe: así ningún texto queda recortado.
        metricas = QFontMetrics(self.lista.font())
        texto_ancho = max(
            (
                metricas.horizontalAdvance(self.combo.itemText(i))
                for i in range(self.combo.count())
            ),
            default=0,
        )
        ancho = max(
            self.combo.width(),
            texto_ancho + 2 * DelegadoModelo.SANGRIA + 2 * self.MARGEN + 12,
        )
        self.resize(ancho, alto_lista + 2 * self.MARGEN + 2)

        punto = self.combo.mapToGlobal(QPoint(0, self.combo.height() + 4))
        pantalla = self.combo.screen() or QApplication.primaryScreen()
        disponible = pantalla.availableGeometry()
        x = min(
            max(punto.x(), disponible.left()),
            disponible.right() - self.width() + 1,
        )
        y = punto.y()
        if y + self.height() > disponible.bottom() + 1:
            y = self.combo.mapToGlobal(QPoint(0, -4)).y() - self.height()
        self.move(x, y)
        self.show()
        self.lista.setFocus()
        self.lista.scrollToItem(self.lista.currentItem())

    def _elegir(self, elemento) -> None:
        self.combo.setCurrentIndex(int(elemento.data(Qt.UserRole)))
        self.close()

    def hideEvent(self, evento) -> None:
        super().hideEvent(evento)
        self.combo.setFocus()


class ComboModelo(QComboBox):
    """Selector de modelo compacto: borde muy redondeado y chevrón propio.

    El desplegable nativo de Qt no se puede redondear en Wayland ni admite
    filas compactas, así que se reemplaza por PopupModelos.
    """

    def __init__(self, padre=None, nombre_popup: str = "Modelos disponibles"):
        super().__init__(padre)
        self._popup = PopupModelos(self, nombre_popup)

    def showPopup(self) -> None:
        if self.isEnabled() and self.count() > 0:
            self._popup.abrir()

    def hidePopup(self) -> None:
        self._popup.close()

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.Antialiasing, True)
        color = self.palette().color(QPalette.PlaceholderText)
        lapiz = QPen(color, 1.6)
        lapiz.setCapStyle(Qt.RoundCap)
        lapiz.setJoinStyle(Qt.RoundJoin)
        pintor.setPen(lapiz)

        # Chevrón de 8 x 4 px: más discreto que la flecha nativa.
        centro = QPointF(self.width() - 17, self.height() / 2)
        pintor.drawPolyline(
            QPolygonF(
                [
                    QPointF(centro.x() - 4, centro.y() - 2),
                    QPointF(centro.x(), centro.y() + 2),
                    QPointF(centro.x() + 4, centro.y() - 2),
                ]
            )
        )
        pintor.end()


class FilaConversacion(QWidget):
    """Fila de la lista lateral: título recortado y tiempo relativo."""

    def __init__(self, conversacion, tema: str, activa: bool = False, padre=None):
        super().__init__(padre)
        self.setObjectName("FilaConversacion")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setProperty("activa", activa)
        self.setToolTip(f"{conversacion.titulo}\n{conversacion.modelo}")
        self.setAccessibleName(
            f"Conversación: {conversacion.titulo}. Modelo: {conversacion.modelo}"
        )

        caja = QVBoxLayout(self)
        caja.setContentsMargins(10, 6, 10, 6)
        caja.setSpacing(1)

        self.titulo = QLabel()
        self.titulo.setObjectName("TituloFila")
        metricas = QFontMetrics(self.titulo.font())
        self.titulo.setText(
            metricas.elidedText(conversacion.titulo, Qt.ElideRight, 196)
        )
        # El modelo usado se ve en la lista: cada chat tiene el suyo.
        detalle = f"{conversacion.modelo} · {tiempo_relativo(conversacion.actualizada)}"
        self.subtitulo = QLabel()
        self.subtitulo.setObjectName("SubtituloFila")
        metricas_sub = QFontMetrics(self.subtitulo.font())
        self.subtitulo.setText(metricas_sub.elidedText(detalle, Qt.ElideRight, 196))

        # Los textos no interceptan el ratón: el hover y el clic son de la fila.
        for etiqueta in (self.titulo, self.subtitulo):
            etiqueta.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            caja.addWidget(etiqueta)

    def set_activa(self, activa: bool) -> None:
        self.setProperty("activa", activa)
        repolish(self)


class BurbujaUsuario(QWidget):
    """Mensaje del usuario alineado a la derecha, como en ChatGPT."""

    def __init__(self, texto: str, padre=None):
        super().__init__(padre)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        fila.addStretch(1)

        marco = QFrame()
        marco.setObjectName("BurbujaUsuario")
        marco.setAttribute(Qt.WA_StyledBackground, True)
        interior = QVBoxLayout(marco)
        interior.setContentsMargins(14, 10, 14, 10)

        etiqueta = QLabel(texto)
        etiqueta.setObjectName("TextoBurbuja")
        etiqueta.setTextFormat(Qt.PlainText)
        etiqueta.setWordWrap(True)
        etiqueta.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        etiqueta.setFocusPolicy(Qt.StrongFocus)
        etiqueta.setMaximumWidth(560)
        etiqueta.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        etiqueta.setAccessibleName("Tu mensaje")
        etiqueta.setAccessibleDescription(texto)
        interior.addWidget(etiqueta)

        fila.addWidget(marco)


class TextoMarkdown(QTextBrowser):
    """Visor de Markdown que crece con el contenido y no muestra barras."""

    def __init__(self, tema: str, padre=None):
        super().__init__(padre)
        self.tema = tema
        self._texto = ""
        self.setObjectName("TextoMarkdown")
        self.setAccessibleName("Respuesta del modelo")
        self.setFrameShape(QFrame.NoFrame)
        self.setOpenExternalLinks(True)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet("background: transparent; border: 0px;")
        self.document().setDocumentMargin(0)
        self._aplicar_estilo()
        self.document().contentsChanged.connect(self._ajustar_alto)

    def _aplicar_estilo(self) -> None:
        color = TEMAS[self.tema]
        self.document().setDefaultStyleSheet(
            f"""
            body {{ color: {color['texto']}; }}
            p {{ margin: 0px 0px 10px 0px; }}
            h1 {{ font-size: 19px; font-weight: 600; margin: 10px 0px 8px 0px; }}
            h2 {{ font-size: 17px; font-weight: 600; margin: 10px 0px 6px 0px; }}
            h3 {{ font-size: 15px; font-weight: 600; margin: 8px 0px 6px 0px; }}
            h4 {{ font-size: 14px; font-weight: 600; margin: 8px 0px 4px 0px; }}
            h5, h6 {{ font-size: 13px; font-weight: 600; margin: 6px 0px 4px 0px; }}
            code {{
                background-color: {color['codigo_fondo']};
                color: {color['codigo_texto']};
                font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace;
                font-size: 13px;
            }}
            pre {{
                background-color: {color['codigo_fondo']};
                color: {color['codigo_texto']};
                font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace;
                font-size: 13px;
                padding: 10px;
                margin: 4px 0px 10px 0px;
                white-space: pre-wrap;
            }}
            a {{ color: {color['enlace']}; }}
            ul, ol {{ margin: 4px 0px 10px 18px; }}
            li {{ margin: 2px 0px; }}
            blockquote {{
                margin: 4px 0px 10px 0px;
                padding-left: 12px;
                border-left: 3px solid {color['borde']};
                color: {color['texto_suave']};
            }}
            hr {{ border: 0px; border-top: 1px solid {color['borde']}; }}
            table {{ border-collapse: collapse; margin: 6px 0px 12px 0px; }}
            th, td {{
                border: 1px solid {color['borde']};
                padding: 6px 8px;
                vertical-align: top;
            }}
            th {{
                background-color: {color['superficie_alt']};
                text-align: left;
                font-weight: 600;
            }}
            """
        )
        paleta = self.palette()
        paleta.setColor(QPalette.Text, QColor(color["texto"]))
        paleta.setColor(QPalette.Base, QColor(Qt.transparent))
        self.setPalette(paleta)
        self.viewport().setAutoFillBackground(False)

    def establecer(self, texto: str) -> None:
        self._texto = texto
        self.setHtml(markdown.a_html(texto))
        self._ajustar_alto()

    def reaplicar_tema(self, tema: str) -> None:
        self.tema = tema
        self._aplicar_estilo()
        self.establecer(self._texto)

    def _ajustar_alto(self) -> None:
        ancho = self.viewport().width()
        if ancho <= 0:
            return
        self.document().setTextWidth(ancho)
        alto = math.ceil(self.document().size().height())
        if self.height() != alto:
            self.setFixedHeight(alto)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._ajustar_alto()


class MensajeAsistente(QWidget):
    """Respuesta del modelo: Markdown, indicador de escritura y copiar."""

    def __init__(self, tema: str, padre=None):
        super().__init__(padre)
        self.tema = tema
        self._texto = ""
        self._generando = False
        self._punto = 0

        caja = QVBoxLayout(self)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(2)

        self.markdown = TextoMarkdown(tema)
        caja.addWidget(self.markdown)

        self.indicador = QLabel("Escribiendo")
        self.indicador.setObjectName("IndicadorEscribiendo")
        self.indicador.setAccessibleName("El modelo está escribiendo")
        self.indicador.hide()
        caja.addWidget(self.indicador)

        self.pie = QWidget()
        pie_caja = QHBoxLayout(self.pie)
        pie_caja.setContentsMargins(0, 0, 0, 0)
        pie_caja.setSpacing(4)
        self.boton_copiar = QPushButton("Copiar")
        self.boton_copiar.setObjectName("BotonCopiar")
        self.boton_copiar.setCursor(Qt.PointingHandCursor)
        self.boton_copiar.setFocusPolicy(Qt.NoFocus)
        self.boton_copiar.setAccessibleName("Copiar la respuesta")
        self.boton_copiar.setToolTip("Copiar la respuesta (Ctrl+Shift+C)")
        self.boton_copiar.setIcon(icono("copiar", TEMAS[tema]["texto_suave"], 14))
        self.boton_copiar.setIconSize(QSize(14, 14))
        self.boton_copiar.clicked.connect(self.copiar)
        pie_caja.addWidget(self.boton_copiar)
        pie_caja.addStretch(1)
        self.pie.hide()
        caja.addWidget(self.pie)

        self._animacion = QTimer(self)
        self._animacion.setInterval(420)
        self._animacion.timeout.connect(self._latido)

    def actualizar(self, texto: str) -> None:
        self._texto = texto
        self.markdown.establecer(texto)
        if texto.strip():
            self._animacion.stop()
        self._sincronizar_visibilidad()

    def establecer_generando(self, generando: bool) -> None:
        self._generando = generando
        if generando:
            self._punto = 0
            if movimiento_reducido():
                self.indicador.setText("Escribiendo…")
            else:
                self.indicador.setText("Escribiendo")
                self._animacion.start()
        else:
            self._animacion.stop()
        self._sincronizar_visibilidad()

    def _sincronizar_visibilidad(self) -> None:
        tiene_texto = bool(self._texto.strip())
        self.pie.setVisible(tiene_texto and not self._generando)
        self.indicador.setVisible(self._generando and not tiene_texto)

    def _latido(self) -> None:
        self._punto = (self._punto + 1) % 4
        self.indicador.setText("Escribiendo" + "." * self._punto)

    def copiar(self) -> None:
        if not self._texto:
            return
        # Se copia el texto ya renderizado: al pegarlo en un editor de texto
        # no aparecen los símbolos del Markdown original.
        datos = QMimeData()
        datos.setText(self.markdown.toPlainText())
        datos.setHtml(self.markdown.toHtml())
        QApplication.clipboard().setMimeData(datos)
        self.boton_copiar.setText("Copiado")
        QTimer.singleShot(1400, self._restaurar_boton)

    def _restaurar_boton(self) -> None:
        self.boton_copiar.setText("Copiar")

    def reaplicar_tema(self, tema: str) -> None:
        self.tema = tema
        self.markdown.reaplicar_tema(tema)
        self.boton_copiar.setIcon(icono("copiar", TEMAS[tema]["texto_suave"], 14))


class CampoMensaje(QPlainTextEdit):
    """Campo que crece hasta seis líneas y envía con Enter."""

    enviar = Signal()

    def __init__(self, padre=None):
        super().__init__(padre)
        self.setObjectName("CampoMensaje")
        self.setPlaceholderText("Escribe un mensaje…")
        self.setAccessibleName("Mensaje")
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(0)
        self.textChanged.connect(self._ajustar_alto)
        self._ajustar_alto()

    def keyPressEvent(self, evento) -> None:
        if evento.key() in (Qt.Key_Return, Qt.Key_Enter) and not (
            evento.modifiers() & Qt.ShiftModifier
        ):
            self.enviar.emit()
            evento.accept()
            return
        super().keyPressEvent(evento)

    def _ajustar_alto(self) -> None:
        lineas = max(1, min(self.document().blockCount(), 6))
        alto = int(self.fontMetrics().lineSpacing() * lineas + 12)
        if self.height() != alto:
            self.setFixedHeight(alto)


class BarraCompositor(QFrame):
    """Tarjeta redondeada con el campo y el botón de enviar o detener."""

    enviar = Signal()
    detener = Signal()

    def __init__(self, tema: str, padre=None):
        super().__init__(padre)
        self.tema = tema
        self._generando = False
        self.setObjectName("TarjetaCompositor")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAccessibleName("Cuadro de mensaje")

        caja = QHBoxLayout(self)
        caja.setContentsMargins(14, 8, 8, 8)
        caja.setSpacing(8)

        self.campo = CampoMensaje(self)
        self.campo.enviar.connect(self.enviar)
        self.campo.textChanged.connect(self._actualizar_boton)
        caja.addWidget(self.campo, 1)

        self.boton = QPushButton()
        self.boton.setObjectName("BotonEnviar")
        self.boton.setFixedSize(32, 32)
        self.boton.setCursor(Qt.PointingHandCursor)
        self.boton.setIconSize(QSize(18, 18))
        self.boton.clicked.connect(self._pulsar)
        caja.addWidget(self.boton, 0, Qt.AlignBottom)

        self.campo.installEventFilter(self)
        self._actualizar_boton()

    def eventFilter(self, objeto, evento) -> bool:
        if objeto is self.campo:
            if evento.type() == QEvent.FocusIn:
                self.setProperty("conFoco", True)
                repolish(self)
            elif evento.type() == QEvent.FocusOut:
                self.setProperty("conFoco", False)
                repolish(self)
        return super().eventFilter(objeto, evento)

    def _pulsar(self) -> None:
        if self._generando:
            self.detener.emit()
        else:
            self.enviar.emit()

    def _actualizar_boton(self) -> None:
        color = TEMAS[self.tema]
        if self._generando:
            self.boton.setEnabled(True)
            self.boton.setIcon(icono("detener", color["acento_texto"]))
            self.boton.setToolTip("Detener la generación (Esc)")
            self.boton.setAccessibleName("Detener la generación")
            return
        tiene_texto = bool(self.campo.toPlainText().strip())
        self.boton.setEnabled(tiene_texto)
        tono = color["acento_texto"] if tiene_texto else color["texto_suave"]
        self.boton.setIcon(icono("enviar", tono))
        self.boton.setToolTip("Enviar (Enter)")
        self.boton.setAccessibleName("Enviar mensaje")

    def set_generando(self, generando: bool) -> None:
        self._generando = generando
        self._actualizar_boton()

    def texto(self) -> str:
        return self.campo.toPlainText()

    def limpiar(self) -> None:
        self.campo.clear()

    def set_texto(self, texto: str) -> None:
        self.campo.setPlainText(texto)
        cursor = self.campo.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.campo.setTextCursor(cursor)

    def enfocar(self) -> None:
        self.campo.setFocus()

    def reaplicar_tema(self, tema: str) -> None:
        self.tema = tema
        self._actualizar_boton()


class Bienvenida(QWidget):
    """Pantalla vacía con saludo y sugerencias."""

    elegir = Signal(str)

    def __init__(self, tema: str, padre=None):
        super().__init__(padre)
        self.tema = tema
        caja = QVBoxLayout(self)
        caja.setContentsMargins(32, 32, 32, 32)
        caja.setSpacing(10)
        caja.addStretch(1)

        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        self.logo.setPixmap(icono("chat", TEMAS[tema]["texto"], 40).pixmap(40, 40))
        caja.addWidget(self.logo)

        titulo = QLabel("¿En qué puedo ayudarte?")
        titulo.setObjectName("BienvenidaTitulo")
        titulo.setAlignment(Qt.AlignCenter)
        caja.addWidget(titulo)

        subtitulo = QLabel(
            "Pregunta lo que quieras a tus modelos locales. Nada sale de tu equipo."
        )
        subtitulo.setObjectName("BienvenidaTexto")
        subtitulo.setAlignment(Qt.AlignCenter)
        subtitulo.setWordWrap(True)
        caja.addWidget(subtitulo)

        caja.addSpacing(10)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addStretch(1)
        sugerencias = [
            (
                "Explícame un concepto",
                "Explícame un concepto complejo con un ejemplo sencillo.",
            ),
            (
                "Ayúdame a escribir",
                "Ayúdame a escribir un correo breve y claro.",
            ),
            (
                "Resume un texto",
                "Resume el texto que te voy a pegar en tres ideas clave.",
            ),
        ]
        for etiqueta, frase in sugerencias:
            boton = QPushButton(etiqueta)
            boton.setObjectName("Sugerencia")
            boton.setCursor(Qt.PointingHandCursor)
            boton.setAccessibleName(f"Sugerencia: {etiqueta}")
            boton.setMaximumWidth(200)
            boton.clicked.connect(lambda _=False, f=frase: self.elegir.emit(f))
            fila.addWidget(boton)
        fila.addStretch(1)
        caja.addLayout(fila)
        caja.addStretch(2)

    def reaplicar_tema(self, tema: str) -> None:
        self.tema = tema
        self.logo.setPixmap(icono("chat", TEMAS[tema]["texto"], 40).pixmap(40, 40))


class VistaMensajes(QScrollArea):
    """Columna centrada de mensajes con desplazamiento y «Ir al final»."""

    def __init__(self, tema: str, padre=None):
        super().__init__(padre)
        self.tema = tema
        self._pegado = True
        self._asistentes: list[MensajeAsistente] = []

        self.setObjectName("VistaMensajes")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Conversación")

        self.contenido = QWidget()
        self.contenido.setObjectName("ContenidoMensajes")
        self.disposicion = QVBoxLayout(self.contenido)
        self.disposicion.setContentsMargins(24, 20, 24, 20)
        self.disposicion.setSpacing(18)
        self.disposicion.addStretch(1)
        self.setWidget(self.contenido)

        self.boton_final = QPushButton("Ir al final", self.viewport())
        self.boton_final.setObjectName("BotonIrFinal")
        self.boton_final.setCursor(Qt.PointingHandCursor)
        self.boton_final.setAccessibleName("Ir al final de la conversación")
        self.boton_final.clicked.connect(self.ir_al_final)
        self.boton_final.hide()

        self.verticalScrollBar().valueChanged.connect(self._actualizar_boton)

    # ---------------------------------------------------------------- contenido
    def _insertar(self, widget: QWidget) -> None:
        self.disposicion.insertWidget(self.disposicion.count() - 1, widget)

    def agregar_usuario(self, texto: str) -> None:
        self._insertar(BurbujaUsuario(texto))
        self._pegado = True
        self.mantener_posicion()

    def agregar_asistente(self) -> MensajeAsistente:
        mensaje = MensajeAsistente(self.tema)
        self._insertar(mensaje)
        self._asistentes.append(mensaje)
        return mensaje

    def quitar(self, widget: QWidget) -> None:
        if widget in self._asistentes:
            self._asistentes.remove(widget)
        self.disposicion.removeWidget(widget)
        widget.deleteLater()

    def limpiar(self) -> None:
        for indice in range(self.disposicion.count() - 1, -1, -1):
            elemento = self.disposicion.itemAt(indice)
            if elemento is None:
                continue
            widget = elemento.widget()
            if widget is not None:
                self.disposicion.takeAt(indice)
                widget.deleteLater()
        self._asistentes.clear()
        self._pegado = True

    def cargar(self, mensajes) -> None:
        self.limpiar()
        for mensaje in mensajes:
            if mensaje.rol == "user" and mensaje.contenido.strip():
                self._insertar(BurbujaUsuario(mensaje.contenido))
            elif mensaje.rol == "assistant" and mensaje.contenido.strip():
                asistente = MensajeAsistente(self.tema)
                self._insertar(asistente)
                self._asistentes.append(asistente)
                asistente.actualizar(mensaje.contenido)
        self._pegado = True
        QTimer.singleShot(0, self.ir_al_final)

    # --------------------------------------------------------------- desplazamiento
    def _cerca_del_final(self) -> bool:
        barra = self.verticalScrollBar()
        return barra.value() >= barra.maximum() - 48

    def mantener_posicion(self) -> None:
        if self._pegado:
            QTimer.singleShot(0, self._bajar)

    def _bajar(self) -> None:
        barra = self.verticalScrollBar()
        barra.setValue(barra.maximum())

    def ir_al_final(self) -> None:
        self._pegado = True
        self._bajar()
        self._actualizar_boton()

    def keyPressEvent(self, evento) -> None:
        if evento.key() == Qt.Key_End:
            self.ir_al_final()
            evento.accept()
            return
        if evento.key() == Qt.Key_Home:
            self.verticalScrollBar().setValue(0)
            evento.accept()
            return
        super().keyPressEvent(evento)

    def _actualizar_boton(self) -> None:
        self._pegado = self._cerca_del_final()
        self.boton_final.setVisible(
            not self._pegado and self.verticalScrollBar().maximum() > 0
        )

    def _colocar_boton(self) -> None:
        margen = 16
        self.boton_final.adjustSize()
        x = max(margen, self.viewport().width() - self.boton_final.width() - margen)
        y = max(margen, self.viewport().height() - self.boton_final.height() - margen)
        self.boton_final.move(x, y)
        self.boton_final.raise_()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        margen = max(24, (self.viewport().width() - 760) // 2)
        self.disposicion.setContentsMargins(margen, 20, margen, 20)
        self._colocar_boton()

    # ------------------------------------------------------------------- tema
    def reaplicar_tema(self, tema: str) -> None:
        self.tema = tema
        for asistente in self._asistentes:
            asistente.reaplicar_tema(tema)
