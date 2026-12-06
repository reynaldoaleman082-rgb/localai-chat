"""Paletas y hoja de estilos global.

La interfaz sigue un lenguaje neutro inspirado en ChatGPT: grises suaves,
tipografía del sistema y un único color de acento para el foco. Los tokens
evitan colores sueltos por widget.
"""

from __future__ import annotations

from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

TEMAS: dict[str, dict[str, str]] = {
    "claro": {
        "fondo": "#ffffff",
        "lateral": "#f7f7f8",
        "borde": "#e5e5e5",
        "borde_fuerte": "#d4d4d4",
        "texto": "#0d0d0d",
        "texto_suave": "#5f5f5f",
        "burbuja": "#f4f4f4",
        "superficie": "#ffffff",
        "superficie_alt": "#f0f0f0",
        "hover": "#ececec",
        "activo": "#e3e3e3",
        "compositor": "#ffffff",
        "compositor_borde": "#d9d9d9",
        "acento": "#0d0d0d",
        "acento_hover": "#2e2e2e",
        "acento_texto": "#ffffff",
        "foco": "#2563eb",
        "seleccion_texto": "#ffffff",
        "peligro": "#b42318",
        "exito": "#157347",
        "codigo_fondo": "#f3f4f6",
        "codigo_texto": "#24292f",
        "enlace": "#0b57d0",
    },
    "oscuro": {
        "fondo": "#212121",
        "lateral": "#171717",
        "borde": "#2f2f2f",
        "borde_fuerte": "#3f3f3f",
        "texto": "#ececec",
        "texto_suave": "#a0a0a0",
        "burbuja": "#303030",
        "superficie": "#2a2a2a",
        "superficie_alt": "#262626",
        "hover": "#262626",
        "activo": "#323232",
        "compositor": "#2f2f2f",
        "compositor_borde": "#414141",
        "acento": "#ffffff",
        "acento_hover": "#d9d9d9",
        "acento_texto": "#0d0d0d",
        "foco": "#7aa7ff",
        "seleccion_texto": "#111111",
        "peligro": "#ff9b9b",
        "exito": "#77d69a",
        "codigo_fondo": "#171717",
        "codigo_texto": "#e6e6e6",
        "enlace": "#8ab4ff",
    },
}

_HOJA = Template(
    """
QWidget {
    color: $texto;
    font-family: "Inter", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 14px;
}
QMainWindow { background-color: $fondo; }
#Lienzo { background-color: $fondo; }
#BarraLateral { background-color: $lateral; border-right: 1px solid $borde; }
#Cabecera { background-color: $fondo; border-bottom: 1px solid $borde; }
#Marca { font-size: 15px; font-weight: 600; }
#EtiquetaSeccion { color: $texto_suave; font-size: 11px; font-weight: 600; }
#TituloCabecera { font-size: 15px; font-weight: 600; }
#TextoSuave { color: $texto_suave; }
#TextoVacio { color: $texto_suave; font-size: 13px; }

QPushButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px;
    color: $texto;
}
QPushButton:hover { background-color: $hover; }
QPushButton:pressed { background-color: $activo; }
QPushButton:focus { border: 1px solid $foco; }
QPushButton:disabled { color: $texto_suave; }
#BotonNueva, #BotonIcono, #BotonPanel { padding: 6px; border-radius: 8px; }
#BotonTema { text-align: left; padding: 8px 10px; color: $texto; }

QLineEdit#CampoBusqueda {
    background-color: $superficie_alt;
    border: 1px solid $borde;
    border-radius: 8px;
    padding: 7px 10px;
    color: $texto;
}
QLineEdit#CampoBusqueda:hover { border: 1px solid $borde_fuerte; }
QLineEdit#CampoBusqueda:focus { border: 1px solid $foco; background-color: $superficie; selection-color: $seleccion_texto; selection-background-color: $foco; }

QListWidget#ListaConversaciones { background: transparent; border: 0px; outline: 0; }
QListWidget#ListaConversaciones::item { border-radius: 8px; border: 1px solid transparent; }
QListWidget#ListaConversaciones::item:selected { background: transparent; }
QListWidget#ListaConversaciones::item:focus { border: 1px solid $foco; }
#FilaConversacion { background-color: transparent; border-radius: 8px; }
#FilaConversacion[activa="true"] { background-color: $activo; }
#FilaConversacion:hover { background-color: $hover; }
#TituloFila { font-size: 13px; font-weight: 500; }
#SubtituloFila { font-size: 11px; color: $texto_suave; }

QComboBox#ComboModelo, QComboBox#ComboBackend {
    background-color: $superficie;
    border: 1px solid $borde;
    border-radius: 15px;
    padding: 5px 30px 5px 12px;
    min-height: 22px;
}
/* La flecha la dibuja ComboModelo: aquí se oculta la nativa.
   Ojo: el pseudo-elemento va en cada selector de la lista. */
QComboBox#ComboModelo::drop-down, QComboBox#ComboBackend::drop-down {
    width: 0px;
    border: 0px;
}
QComboBox#ComboModelo::down-arrow, QComboBox#ComboBackend::down-arrow {
    image: none;
    width: 0px;
    height: 0px;
}
QComboBox#ComboModelo, QComboBox#ComboBackend:hover { border-color: $borde_fuerte; }
QComboBox#ComboModelo, QComboBox#ComboBackend:focus { border: 1px solid $foco; }
QComboBox#ComboModelo, QComboBox#ComboBackend:disabled { color: $texto_suave; background-color: $superficie_alt; }
/* Desplegable propio de los modelos: panel pintado por PopupModelos. */
#ListaModelos {
    background: transparent;
    border: 0px;
    outline: 0;
}

#TarjetaCompositor {
    background-color: $compositor;
    border: 1px solid $compositor_borde;
    border-radius: 22px;
}
#TarjetaCompositor[conFoco="true"] { border: 1px solid $foco; }
QPlainTextEdit#CampoMensaje {
    background: transparent;
    border: 0px;
    padding: 0px;
    color: $texto;
    selection-background-color: $foco;
    selection-color: $seleccion_texto;
    font-size: 15px;
}
#BotonEnviar, #BotonDetener {
    border-radius: 16px;
    border: 0px;
    padding: 0px;
}
#BotonEnviar { background-color: $acento; }
#BotonEnviar:hover { background-color: $acento_hover; }
#BotonEnviar:disabled { background-color: $superficie_alt; }
#BotonDetener { background-color: $acento; }
#BotonDetener:hover { background-color: $acento_hover; }
#BotonEnviar:focus, #BotonDetener:focus { border: 2px solid $foco; }
#AyudaCompositor { color: $texto_suave; font-size: 11px; }

QScrollArea#VistaMensajes { background: transparent; border: 0px; }
#ContenidoMensajes { background: transparent; }
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}
QScrollBar::handle:vertical {
    background-color: $borde_fuerte;
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background-color: $texto_suave; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { height: 0px; }

#BurbujaUsuario { background-color: $burbuja; border-radius: 18px; }
#TextoBurbuja { font-size: 15px; }
#BotonCopiar {
    color: $texto_suave;
    font-size: 12px;
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid transparent;
}
#BotonCopiar:hover { color: $texto; background-color: $hover; }
#BotonCopiar:focus { border: 1px solid $foco; }
#BotonIrFinal {
    background-color: $superficie;
    border: 1px solid $borde;
    border-radius: 14px;
    padding: 5px 12px;
    color: $texto;
    font-size: 12px;
}
#BotonIrFinal:hover { background-color: $hover; }
#IndicadorEscribiendo { color: $texto_suave; font-size: 13px; }

#BienvenidaTitulo { font-size: 28px; font-weight: 600; }
#BienvenidaTexto { color: $texto_suave; font-size: 14px; }
#Sugerencia {
    background-color: $superficie;
    border: 1px solid $borde;
    border-radius: 12px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    color: $texto;
}
#Sugerencia:hover { background-color: $hover; border-color: $borde_fuerte; }
#Sugerencia:focus { border: 1px solid $foco; }

#BannerError {
    background-color: $superficie_alt;
    border: 1px solid $borde;
    border-radius: 10px;
}
#BannerTexto { color: $peligro; font-size: 13px; }
#BannerAviso {
    background-color: $superficie;
    border: 1px solid $borde;
    border-radius: 10px;
}
#BannerAvisoTexto { color: $texto; font-size: 13px; }
#BotonBanner {
    color: $texto;
    font-size: 12px;
    padding: 4px 10px;
    border: 1px solid $borde;
    border-radius: 6px;
}
#BotonBanner:hover { background-color: $hover; }

QToolTip {
    background-color: $superficie;
    color: $texto;
    border: 1px solid $borde;
    padding: 5px 8px;
}
QMenu {
    background-color: $superficie;
    border: 1px solid $borde;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item { padding: 6px 22px 6px 10px; border-radius: 6px; }
QMenu::item:selected { background-color: $activo; }
QDialog, QMessageBox, QInputDialog { background-color: $superficie; }
QScrollArea { background: transparent; }
"""
)


_tema_actual = "claro"


def color_tema(nombre: str) -> QColor:
    """Color del tema aplicado, para widgets que pintan a mano."""
    return QColor(TEMAS[_tema_actual][nombre])


def aplicar_tema(app: QApplication, nombre: str) -> None:
    """Aplica paleta y hoja de estilos al conjunto de la aplicación."""
    global _tema_actual
    _tema_actual = nombre
    color = TEMAS[nombre]
    app.setStyle("Fusion")
    paleta = QPalette()
    paleta.setColor(QPalette.Window, QColor(color["fondo"]))
    paleta.setColor(QPalette.WindowText, QColor(color["texto"]))
    paleta.setColor(QPalette.Base, QColor(color["superficie"]))
    paleta.setColor(QPalette.AlternateBase, QColor(color["superficie_alt"]))
    paleta.setColor(QPalette.Text, QColor(color["texto"]))
    paleta.setColor(QPalette.Button, QColor(color["superficie"]))
    paleta.setColor(QPalette.ButtonText, QColor(color["texto"]))
    paleta.setColor(QPalette.Highlight, QColor(color["foco"]))
    paleta.setColor(QPalette.HighlightedText, QColor(color["seleccion_texto"]))
    paleta.setColor(QPalette.ToolTipBase, QColor(color["superficie"]))
    paleta.setColor(QPalette.ToolTipText, QColor(color["texto"]))
    paleta.setColor(QPalette.PlaceholderText, QColor(color["texto_suave"]))
    paleta.setColor(QPalette.Link, QColor(color["enlace"]))
    app.setPalette(paleta)
    app.setStyleSheet(_HOJA.substitute(color))


def repolish(widget: QWidget) -> None:
    """Vuelve a aplicar la hoja tras cambiar una propiedad dinámica."""
    estilo = widget.style()
    estilo.unpolish(widget)
    estilo.polish(widget)
    widget.update()


def movimiento_reducido() -> bool:
    """Indica si el sistema pide reducir las animaciones."""
    try:
        pistas = QGuiApplication.styleHints()
        return pistas.accessibility().motionPreference() == Qt.MotionPreference.ReduceMotion
    except AttributeError:
        return False
