"""Ventana principal de LocalAI Chat.

Coordina la barra lateral, el modelo activo, la generación en streaming y la
persistencia. La lógica de dominio y la red viven en sus propios módulos.
"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QSettings,
    QSignalBlocker,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
)
from PySide6.QtGui import QCloseEvent, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .almacen import Almacen
from .iconos import icono
from .modelo import Conversacion
from .backends import BACKENDS, crear_backend, CargadorModelos as _CargadorModelos, GeneradorBase

# Compatibilidad con pruebas/monkeypatch
Generador = GeneradorBase
CargadorModelos = _CargadorModelos
from .tema import TEMAS, aplicar_tema, movimiento_reducido
from .widgets import (
    BarraCompositor,
    Bienvenida,
    ComboModelo,
    EtiquetaElidida,
    FilaConversacion,
    VistaMensajes,
)

ANCHO_LATERAL = 264
ANCHO_COLUMNA = 760


class Ventana(QMainWindow):
    """Ventana única de la aplicación."""

    def __init__(self, app, almacen: Almacen | None = None):
        super().__init__()
        self.app = app
        self.almacen = almacen or Almacen.predeterminado()
        self.ajustes = QSettings("localai", "localai-chat")

        self.conversaciones = self.almacen.cargar()
        self.actual: Conversacion | None = None
        self._guardada = False
        self.modelos: list[str] = []
        self._modelo_preferido = str(self.ajustes.value("modelo", "") or "")
        self._tema = self._tema_inicial()

        # Backend activo
        nombre_backend = str(self.ajustes.value("backend", "ollama") or "ollama")
        host = str(self.ajustes.value("host", "") or "")
        puerto = int(self.ajustes.value("puerto", 0) or 0)
        api_key = str(self.ajustes.value("api_key", "") or "")
        self.backend = crear_backend(nombre_backend, host=host, puerto=puerto or None, api_key=api_key)

        self.generador: GeneradorBase | None = None
        self._cargador: CargadorModelos | None = None
        self._retirados: list[GeneradorBase] = []
        self._generando = False
        self._deteniendo = False
        self._buffer = ""
        self._ultimo_volcado = ""
        self._mensaje_actual = None
        self._timer_render: QTimer | None = None
        self._lateral_abierto = True
        self._animacion_lateral: QVariantAnimation | None = None
        self._refrescando = False
        self._atajos: list[QShortcut] = []

        self.setWindowTitle("LocalAI Chat")
        ruta_icono = Path(__file__).resolve().parent.parent / "icono.png"
        if ruta_icono.exists():
            self.setWindowIcon(QIcon(str(ruta_icono)))
        self.resize(1180, 780)
        self.setMinimumSize(900, 600)

        self._construir()
        aplicar_tema(self.app, self._tema)
        self._aplicar_iconos()
        self._restaurar_geometria()
        self._refrescar_lateral()
        self._abrir_conversacion_inicial()
        self._actualizar_titulo()
        QTimer.singleShot(0, self._cargar_modelos)

    # ------------------------------------------------------------------ montaje
    def _tema_inicial(self) -> str:
        guardado = str(self.ajustes.value("tema", "") or "")
        if guardado in TEMAS:
            return guardado
        try:
            if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark:
                return "oscuro"
        except AttributeError:
            pass
        return "claro"

    def _construir(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        raiz = QHBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        self._construir_lateral()
        self._construir_principal()
        raiz.addWidget(self.lateral)
        raiz.addWidget(self.principal, 1)

        self._registrar_atajos()

    def _construir_lateral(self) -> None:
        self.lateral = QFrame()
        self.lateral.setObjectName("BarraLateral")
        self.lateral.setAttribute(Qt.WA_StyledBackground, True)
        self.lateral.setFixedWidth(ANCHO_LATERAL)

        caja = QVBoxLayout(self.lateral)
        caja.setContentsMargins(10, 12, 10, 10)
        caja.setSpacing(8)

        fila_marca = QHBoxLayout()
        fila_marca.setContentsMargins(2, 0, 0, 0)
        marca = QLabel("LocalAI Chat")
        marca.setObjectName("Marca")
        self.boton_nueva = QPushButton()
        self.boton_nueva.setObjectName("BotonNueva")
        self.boton_nueva.setFixedSize(32, 32)
        self.boton_nueva.setCursor(Qt.PointingHandCursor)
        self.boton_nueva.setAccessibleName("Nueva conversación")
        self.boton_nueva.setToolTip("Nueva conversación (Ctrl+N)")
        self.boton_nueva.clicked.connect(self._nueva_conversacion)
        fila_marca.addWidget(marca)
        fila_marca.addStretch(1)
        fila_marca.addWidget(self.boton_nueva)
        caja.addLayout(fila_marca)

        self.busqueda = QLineEdit()
        self.busqueda.setObjectName("CampoBusqueda")
        self.busqueda.setPlaceholderText("Buscar conversaciones")
        self.busqueda.setClearButtonEnabled(True)
        self.busqueda.setAccessibleName("Buscar conversaciones")
        self.busqueda.textChanged.connect(self._refrescar_lateral)
        caja.addWidget(self.busqueda)

        etiqueta = QLabel("CONVERSACIONES")
        etiqueta.setObjectName("EtiquetaSeccion")
        caja.addWidget(etiqueta)

        self.lista = QListWidget()
        self.lista.setObjectName("ListaConversaciones")
        self.lista.setSelectionMode(QListWidget.SingleSelection)
        self.lista.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lista.setSpacing(2)
        self.lista.setFocusPolicy(Qt.StrongFocus)
        self.lista.setAccessibleName("Lista de conversaciones")
        self.lista.currentItemChanged.connect(self._seleccionar_item)
        self.lista.itemDoubleClicked.connect(self._renombrar_desde_item)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu_lateral)

        self.pila_lateral = QStackedWidget()
        self.pila_lateral.addWidget(self.lista)
        self.etiqueta_vacia = QLabel("Aún no hay conversaciones.")
        self.etiqueta_vacia.setObjectName("TextoVacio")
        self.etiqueta_vacia.setAlignment(Qt.AlignCenter)
        self.etiqueta_vacia.setWordWrap(True)
        self.pila_lateral.addWidget(self.etiqueta_vacia)
        caja.addWidget(self.pila_lateral, 1)

        self.boton_tema = QPushButton("Cambiar a tema oscuro")
        self.boton_tema.setObjectName("BotonTema")
        self.boton_tema.setCursor(Qt.PointingHandCursor)
        self.boton_tema.setAccessibleName("Cambiar el tema de la aplicación")
        self.boton_tema.setToolTip("Cambiar el tema (Ctrl+Shift+T)")
        self.boton_tema.clicked.connect(self._alternar_tema)
        caja.addWidget(self.boton_tema)

    def _construir_principal(self) -> None:
        self.principal = QWidget()
        self.principal.setObjectName("Lienzo")
        caja = QVBoxLayout(self.principal)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.setSpacing(0)

        # Cabecera
        self.cabecera = QFrame()
        self.cabecera.setObjectName("Cabecera")
        self.cabecera.setFixedHeight(56)
        fila = QHBoxLayout(self.cabecera)
        fila.setContentsMargins(12, 0, 12, 0)
        fila.setSpacing(8)

        self.boton_panel = QPushButton()
        self.boton_panel.setObjectName("BotonPanel")
        self.boton_panel.setFixedSize(32, 32)
        self.boton_panel.setCursor(Qt.PointingHandCursor)
        self.boton_panel.setAccessibleName("Mostrar u ocultar la barra lateral")
        self.boton_panel.setToolTip("Mostrar u ocultar la barra lateral (Ctrl+B)")
        self.boton_panel.clicked.connect(self._alternar_lateral)
        fila.addWidget(self.boton_panel)

        self.titulo_cabecera = EtiquetaElidida("Nueva conversación")
        self.titulo_cabecera.setObjectName("TituloCabecera")
        fila.addWidget(self.titulo_cabecera, 1)

        etiqueta_backend = QLabel("Backend")
        etiqueta_backend.setObjectName("TextoSuave")
        fila.addWidget(etiqueta_backend)

        self.combo_backend = ComboModelo(nombre_popup="Backends disponibles")
        self.combo_backend.setObjectName("ComboBackend")
        self.combo_backend.setMinimumWidth(140)
        self.combo_backend.setAccessibleName("Backend activo")
        for clave, cls in BACKENDS.items():
            self.combo_backend.addItem(cls.etiqueta, clave)
        idx = self.combo_backend.findData(self.backend.nombre)
        if idx >= 0:
            self.combo_backend.setCurrentIndex(idx)
        self.combo_backend.currentIndexChanged.connect(self._cambiar_backend)
        fila.addWidget(self.combo_backend)

        self.boton_ajustes = QPushButton("Ajustes")
        self.boton_ajustes.setObjectName("BotonSecundario")
        self.boton_ajustes.setCursor(Qt.PointingHandCursor)
        self.boton_ajustes.setAccessibleName("Abrir preferencias del backend")
        self.boton_ajustes.clicked.connect(self._abrir_ajustes)
        fila.addWidget(self.boton_ajustes)

        etiqueta_modelo = QLabel("Modelo")
        etiqueta_modelo.setObjectName("TextoSuave")
        fila.addWidget(etiqueta_modelo)

        self.combo_modelo = ComboModelo()
        self.combo_modelo.setObjectName("ComboModelo")
        self.combo_modelo.setMinimumWidth(200)
        self.combo_modelo.setMaximumWidth(280)
        self.combo_modelo.setAccessibleName("Modelo activo")
        self.combo_modelo.setToolTip("Modelo activo")
        self.combo_modelo.currentTextChanged.connect(self._cambiar_modelo)
        fila.addWidget(self.combo_modelo)

        self.boton_refrescar = QPushButton()
        self.boton_refrescar.setObjectName("BotonIcono")
        self.boton_refrescar.setFixedSize(32, 32)
        self.boton_refrescar.setCursor(Qt.PointingHandCursor)
        self.boton_refrescar.setAccessibleName("Volver a cargar los modelos")
        self.boton_refrescar.setToolTip("Volver a cargar modelos (Ctrl+R)")
        self.boton_refrescar.clicked.connect(self._cargar_modelos)
        fila.addWidget(self.boton_refrescar)

        caja.addWidget(self.cabecera)

        # Aviso de conexión
        self.banner = QFrame()
        self.banner.setObjectName("BannerError")
        banner_caja = QHBoxLayout(self.banner)
        banner_caja.setContentsMargins(16, 8, 16, 8)
        banner_caja.setSpacing(12)
        self.banner_texto = QLabel()
        self.banner_texto.setObjectName("BannerTexto")
        self.banner_texto.setWordWrap(True)
        self.boton_banner = QPushButton("Reintentar")
        self.boton_banner.setObjectName("BotonBanner")
        self.boton_banner.setCursor(Qt.PointingHandCursor)
        self.boton_banner.clicked.connect(self._accion_banner)
        self._banner_tipo = ""
        banner_caja.addWidget(self.banner_texto, 1)
        banner_caja.addWidget(self.boton_banner)
        self.banner.hide()
        caja.addWidget(self.banner)

        # Aviso informativo (por ejemplo, al cambiar de modelo)
        self.aviso = QFrame()
        self.aviso.setObjectName("BannerAviso")
        aviso_caja = QHBoxLayout(self.aviso)
        aviso_caja.setContentsMargins(16, 8, 16, 8)
        self.aviso_texto = QLabel()
        self.aviso_texto.setObjectName("BannerAvisoTexto")
        self.aviso_texto.setWordWrap(True)
        aviso_caja.addWidget(self.aviso_texto, 1)
        self.aviso.hide()
        caja.addWidget(self.aviso)
        self._temporizador_aviso = QTimer(self)
        self._temporizador_aviso.setSingleShot(True)
        self._temporizador_aviso.timeout.connect(self.aviso.hide)

        # Páginas: bienvenida o mensajes
        self.paginas = QStackedWidget()
        self.bienvenida = Bienvenida(self._tema)
        self.bienvenida.elegir.connect(self._usar_sugerencia)
        self.vista = VistaMensajes(self._tema)
        self.paginas.addWidget(self.bienvenida)
        self.paginas.addWidget(self.vista)
        caja.addWidget(self.paginas, 1)

        # Compositor
        self.compositor = BarraCompositor(self._tema)
        self.compositor.setMaximumWidth(ANCHO_COLUMNA)
        self.compositor.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.compositor.enviar.connect(self._enviar)
        self.compositor.detener.connect(self._detener_generacion)
        zona = QWidget()
        zona_caja = QHBoxLayout(zona)
        zona_caja.setContentsMargins(24, 6, 24, 12)
        zona_caja.setSpacing(0)
        zona_caja.addStretch(1)
        zona_caja.addWidget(self.compositor, 100)
        zona_caja.addStretch(1)
        caja.addWidget(zona)

    # ------------------------------------------------------------------- atajos
    def _registrar_atajos(self) -> None:
        atajos = [
            ("Ctrl+N", self._nueva_conversacion),
            ("Ctrl+F", self._enfocar_busqueda),
            ("Ctrl+B", self._alternar_lateral),
            ("Ctrl+R", self._cargar_modelos),
            ("Ctrl+Shift+T", self._alternar_tema),
            ("F2", self._renombrar_actual),
            ("Ctrl+Q", self.close),
            ("Escape", self._escape),
        ]
        for secuencia, accion in atajos:
            atajo = QShortcut(QKeySequence(secuencia), self)
            atajo.activated.connect(accion)
            self._atajos.append(atajo)

    def _escape(self) -> None:
        if self._generando:
            self._detener_generacion()

    # ------------------------------------------------------------------- modelos
    def _cargar_modelos(self) -> None:
        if self._generando or self._deteniendo:
            self._mostrar_aviso("Espera a que termine la respuesta para recargar modelos.")
            return
        if self._cargador is not None and self._cargador.isRunning():
            return
        self.boton_refrescar.setEnabled(False)
        cargador = CargadorModelos(self.backend, self)
        self._cargador = cargador
        cargador.listos.connect(self._modelos_listos)
        cargador.fallo.connect(self._modelos_fallo)
        cargador.finished.connect(lambda c=cargador: self._cargador_terminado(c))
        cargador.start()

    def _cargador_terminado(self, cargador: CargadorModelos) -> None:
        if self._cargador is cargador:
            self._cargador = None
        cargador.deleteLater()

    def _modelos_listos(self, nombres: list[str]) -> None:
        self.modelos = list(nombres)
        self.boton_refrescar.setEnabled(True)
        with QSignalBlocker(self.combo_modelo):
            self.combo_modelo.clear()
            if not self.modelos:
                self.combo_modelo.addItem("Sin modelos instalados")
                self.combo_modelo.setEnabled(False)
            else:
                self.combo_modelo.addItems(self.modelos)
                habilitado = not (self._generando or self._deteniendo)
                self.combo_modelo.setEnabled(habilitado)
                if self.actual is not None:
                    if not self._generando and not self._deteniendo and self.actual.modelo not in self.modelos:
                        self.actual.modelo = (
                            self._modelo_preferido
                            if self._modelo_preferido in self.modelos
                            else self.modelos[0]
                        )
                    objetivo = self.actual.modelo or (
                        self._modelo_preferido
                        if self._modelo_preferido in self.modelos
                        else self.modelos[0]
                    )
                    if objetivo in self.modelos:
                        self.combo_modelo.setCurrentText(objetivo)
                else:
                    objetivo = (
                        self._modelo_preferido
                        if self._modelo_preferido in self.modelos
                        else self.modelos[0]
                    )
                    self.combo_modelo.setCurrentText(objetivo)
        if self.modelos:
            self._ocultar_banner("conexion")
        else:
            self._mostrar_banner(
                "conexion",
                "No hay modelos instalados. Ejecuta «ollama pull <modelo>» y reintenta.",
            )

    def _modelos_fallo(self, mensaje: str) -> None:
        self.boton_refrescar.setEnabled(True)
        if not self.modelos:
            with QSignalBlocker(self.combo_modelo):
                self.combo_modelo.clear()
                self.combo_modelo.addItem("Sin conexión")
                self.combo_modelo.setEnabled(False)
        self._mostrar_banner(
            "conexion",
            f"{self.backend.descripcion_error_conexion()} {mensaje}",
        )

    def _cambiar_backend(self, indice: int) -> None:
        nombre = str(self.combo_backend.itemData(indice) or "ollama")
        if nombre == self.backend.nombre:
            return
        # guardar backend actual
        self.ajustes.setValue("backend", nombre)
        host = str(self.ajustes.value(f"host_{nombre}", "") or "")
        puerto = int(self.ajustes.value(f"puerto_{nombre}", 0) or 0)
        api_key = str(self.ajustes.value(f"api_key_{nombre}", "") or "")
        usar_estilo = self.ajustes.value(f"usar_estilo_{nombre}", None)
        if isinstance(usar_estilo, str):
            usar_estilo = usar_estilo.lower() in {"1", "true", "yes"}
        self.backend = crear_backend(nombre, host=host, puerto=puerto or None, api_key=api_key, usar_estilo=usar_estilo)
        self.modelos = []
        self._cargar_modelos()

    def _abrir_ajustes(self) -> None:
        dialogo = QDialog(self)
        dialogo.setWindowTitle("Preferencias")
        layout = QVBoxLayout(dialogo)
        form = QFormLayout()

        combo = QComboBox()
        for clave, cls in BACKENDS.items():
            combo.addItem(cls.etiqueta, clave)
        idx = combo.findData(self.backend.nombre)
        if idx >= 0:
            combo.setCurrentIndex(idx)
        form.addRow("Backend", combo)

        host = QLineEdit(self.backend.host)
        form.addRow("Host", host)
        puerto = QSpinBox()
        puerto.setRange(1, 65535)
        puerto.setValue(int(self.backend.puerto))
        form.addRow("Puerto", puerto)
        api_key = QLineEdit(self.backend.api_key)
        api_key.setPlaceholderText("(opcional)")
        form.addRow("API key", api_key)
        usar_estilo = QCheckBox("Enviar instrucción de estilo del sistema")
        usar_estilo.setChecked(bool(getattr(self.backend, "usar_estilo", self.backend.usa_instruccion_estilo)))
        form.addRow("", usar_estilo)

        layout.addLayout(form)
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        layout.addWidget(botones)
        botones.accepted.connect(dialogo.accept)
        botones.rejected.connect(dialogo.reject)

        if dialogo.exec() != QDialog.Accepted:
            return
        nombre = str(combo.currentData() or "ollama")
        self.ajustes.setValue("backend", nombre)
        self.ajustes.setValue(f"host_{nombre}", host.text().strip())
        self.ajustes.setValue(f"puerto_{nombre}", int(puerto.value()))
        self.ajustes.setValue(f"api_key_{nombre}", api_key.text().strip())
        self.ajustes.setValue(f"usar_estilo_{nombre}", bool(usar_estilo.isChecked()))
        self.backend = crear_backend(nombre, host=host.text().strip(), puerto=int(puerto.value()), api_key=api_key.text().strip(), usar_estilo=usar_estilo.isChecked())
        # sincronizar combo cabecera
        idx2 = self.combo_backend.findData(nombre)
        if idx2 >= 0:
            with QSignalBlocker(self.combo_backend):
                self.combo_backend.setCurrentIndex(idx2)
        self.modelos = []
        self._cargar_modelos()

    def _cambiar_modelo(self, nombre: str) -> None:
        if self._generando or self.actual is None or not nombre:
            return
        if nombre not in self.modelos:
            return
        if self.actual.modelo == nombre:
            return

        self._modelo_preferido = nombre
        self.ajustes.setValue("modelo", nombre)

        if self.actual.mensajes:
            # Cambiar de modelo a mitad de una conversación reinicia el
            # contexto: si se mantuvieran los mensajes anteriores, el modelo
            # nuevo seguiría la voz del viejo y no cambiaría de verdad.
            self._nueva_conversacion()
            self._mostrar_aviso(
                f"Modelo cambiado a {nombre}. Se ha iniciado una conversación "
                "nueva para que el cambio surta efecto; la anterior sigue en "
                "la barra lateral."
            )
            return

        self.actual.modelo = nombre
        self._guardar()

    def _modelo_actual(self) -> str:
        nombre = self.combo_modelo.currentText()
        if nombre in self.modelos:
            return nombre
        return self.modelos[0] if self.modelos else ""

    def _sincronizar_modelo(self) -> None:
        if self.actual is None or not self.modelos:
            return
        if self.actual.modelo not in self.modelos:
            self.actual.modelo = (
                self._modelo_preferido
                if self._modelo_preferido in self.modelos
                else self.modelos[0]
            )
        with QSignalBlocker(self.combo_modelo):
            self.combo_modelo.setCurrentText(self.actual.modelo)

    # --------------------------------------------------------------- avisos
    def _mostrar_banner(self, tipo: str, texto: str, accion: str = "Reintentar") -> None:
        self._banner_tipo = tipo
        self.banner_texto.setText(texto)
        self.boton_banner.setText(accion)
        self.boton_banner.setVisible(tipo in {"conexion", "guardado"})
        self.banner.show()

    def _ocultar_banner(self, tipo: str | None = None) -> None:
        if tipo is not None and getattr(self, "_banner_tipo", None) != tipo:
            return
        self._banner_tipo = ""
        self.banner.hide()

    def _accion_banner(self) -> None:
        tipo = getattr(self, "_banner_tipo", "")
        if tipo == "guardado":
            self._guardar()
            if not getattr(self, "_banner_tipo", ""):
                self._mostrar_aviso("Historial guardado.")
            return
        self._cargar_modelos()

    def _mostrar_aviso(self, texto: str, milisegundos: int = 5000) -> None:
        """Muestra un aviso informativo que se oculta solo."""
        self.aviso_texto.setText(texto)
        self.aviso.show()
        self._temporizador_aviso.start(milisegundos)

    # ----------------------------------------------------------- conversaciones
    def _abrir_conversacion_inicial(self) -> None:
        identificador = str(self.ajustes.value("conversacion_actual", "") or "")
        elegida = next(
            (c for c in self.conversaciones if c.id == identificador), None
        )
        if elegida is None and self.conversaciones:
            elegida = max(self.conversaciones, key=lambda c: c.actualizada)
        if elegida is not None:
            self._abrir(elegida)
        else:
            self._nueva_conversacion()

    def _nueva_conversacion(self) -> None:
        if self._generando or self._deteniendo:
            self._mostrar_aviso("Espera a que termine la respuesta antes de cambiar de conversación.")
            return
        if (
            self.actual is not None
            and not self.actual.mensajes
            and not self._guardada
            and self.paginas.currentWidget() is self.bienvenida
        ):
            self.compositor.enfocar()
            return
        self.actual = Conversacion.nueva(self._modelo_actual())
        self._guardada = False
        self.titulo_cabecera.setText("Nueva conversación")
        self.vista.limpiar()
        self.paginas.setCurrentWidget(self.bienvenida)
        self._refrescar_lateral()
        self.ajustes.remove("conversacion_actual")
        self._actualizar_titulo()
        self.compositor.enfocar()

    def _abrir(self, conversacion: Conversacion) -> None:
        if self._generando or self._deteniendo:
            self._mostrar_aviso("Espera a que termine la respuesta antes de cambiar de conversación.")
            return
        self.actual = conversacion
        self._guardada = True
        self._sincronizar_modelo()
        self.vista.cargar(conversacion.mensajes)
        self.paginas.setCurrentWidget(
            self.vista if conversacion.mensajes else self.bienvenida
        )
        self.ajustes.setValue("conversacion_actual", conversacion.id)
        self._actualizar_titulo()
        self._refrescar_lateral()
        self.compositor.enfocar()

    def _seleccionar_item(self, actual: QListWidgetItem | None, anterior=None) -> None:
        if self._refrescando or actual is None:
            return
        identificador = actual.data(Qt.UserRole)
        conversacion = next(
            (c for c in self.conversaciones if c.id == identificador), None
        )
        if conversacion is None or conversacion is self.actual:
            return
        self._abrir(conversacion)

    def _refrescar_lateral(self, *_args) -> None:
        if not hasattr(self, "lista"):
            return
        self._refrescando = True
        filtro = self.busqueda.text().strip().lower()
        conversaciones = sorted(
            self.conversaciones, key=lambda c: c.actualizada, reverse=True
        )
        if filtro:
            conversaciones = [c for c in conversaciones if filtro in c.titulo.lower()]

        self.lista.clear()
        for conversacion in conversaciones:
            elemento = QListWidgetItem()
            elemento.setData(Qt.UserRole, conversacion.id)
            elemento.setSizeHint(QSize(0, 52))
            self.lista.addItem(elemento)
            fila = FilaConversacion(
                conversacion,
                self._tema,
                activa=bool(self.actual and self.actual.id == conversacion.id),
            )
            self.lista.setItemWidget(elemento, fila)

        if conversaciones:
            self.pila_lateral.setCurrentIndex(0)
        else:
            self.etiqueta_vacia.setText(
                "Sin coincidencias." if filtro else "Aún no hay conversaciones."
            )
            self.pila_lateral.setCurrentIndex(1)

        if self.actual is not None:
            for indice in range(self.lista.count()):
                elemento = self.lista.item(indice)
                if elemento.data(Qt.UserRole) == self.actual.id:
                    self.lista.setCurrentItem(elemento)
                    break
        self._refrescando = False

    def _registrar_actual(self) -> None:
        if self.actual is None:
            return
        if not self._guardada:
            self.conversaciones.append(self.actual)
            self._guardada = True
        self.actual.actualizada = time.time()
        self.ajustes.setValue("conversacion_actual", self.actual.id)
        self._guardar()
        self._refrescar_lateral()

    def _guardar(self) -> None:
        try:
            self.almacen.guardar(self.conversaciones)
        except OSError as error:
            self._mostrar_banner(
                "guardado",
                f"No se pudo guardar el historial: {error}",
                "Reintentar guardado",
            )
            return
        self._ocultar_banner("guardado")

    def _renombrar_actual(self) -> None:
        if self.actual is not None:
            self._renombrar(self.actual)

    def _renombrar_desde_item(self, elemento: QListWidgetItem) -> None:
        conversacion = self._conversacion_de(elemento)
        if conversacion is not None:
            self._renombrar(conversacion)

    def _renombrar(self, conversacion: Conversacion) -> None:
        texto, aceptado = QInputDialog.getText(
            self,
            "Renombrar conversación",
            "Título:",
            text=conversacion.titulo,
        )
        if not aceptado:
            return
        try:
            conversacion.renombrar(texto)
        except ValueError as error:
            QMessageBox.warning(self, "Título no válido", str(error))
            return
        if conversacion is self.actual and not self._guardada:
            self.conversaciones.append(conversacion)
            self._guardada = True
            self.ajustes.setValue("conversacion_actual", conversacion.id)
        conversacion.actualizada = time.time()
        if conversacion is self.actual:
            self._actualizar_titulo()
        self._guardar()
        self._refrescar_lateral()

    def _eliminar(self, conversacion: Conversacion) -> None:
        respuesta = QMessageBox.question(
            self,
            "Eliminar conversación",
            f"¿Eliminar «{conversacion.titulo}»?\nEsta acción no se puede deshacer.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if respuesta != QMessageBox.Yes:
            return
        self.conversaciones = [
            c for c in self.conversaciones if c.id != conversacion.id
        ]
        if conversacion is self.actual:
            self.actual = None
            self._guardada = False
            self._nueva_conversacion()
        self._guardar()
        self._refrescar_lateral()

    def _conversacion_de(self, elemento: QListWidgetItem) -> Conversacion | None:
        identificador = elemento.data(Qt.UserRole)
        return next(
            (c for c in self.conversaciones if c.id == identificador), None
        )

    def _menu_lateral(self, punto) -> None:
        elemento = self.lista.itemAt(punto)
        if elemento is None:
            return
        conversacion = self._conversacion_de(elemento)
        if conversacion is None:
            return
        color = TEMAS[self._tema]
        menu = QMenu(self)
        accion_renombrar = menu.addAction(
            icono("renombrar", color["texto"], 16), "Renombrar"
        )
        accion_eliminar = menu.addAction(
            icono("eliminar", color["peligro"], 16), "Eliminar"
        )
        elegida = menu.exec(self.lista.viewport().mapToGlobal(punto))
        if elegida is accion_renombrar:
            self._renombrar(conversacion)
        elif elegida is accion_eliminar:
            self._eliminar(conversacion)

    def _enfocar_busqueda(self) -> None:
        if not self._lateral_abierto:
            self._alternar_lateral()
        self.busqueda.setFocus()
        self.busqueda.selectAll()

    def _usar_sugerencia(self, texto: str) -> None:
        self.compositor.set_texto(texto)
        self.compositor.enfocar()

    # ------------------------------------------------------------------ título
    def _actualizar_titulo(self) -> None:
        if not hasattr(self, "cabecera"):
            return
        texto = self.actual.titulo if self.actual is not None else "Nueva conversación"
        self.titulo_cabecera.set_texto_completo(texto)
        self.setWindowTitle(f"{texto} · LocalAI Chat" if self._guardada else "LocalAI Chat")

    # ------------------------------------------------------------------ generación
    def _enviar(self) -> None:
        if self._generando or self._deteniendo:
            return
        if not self.modelos:
            self._mostrar_banner(
                "conexion",
                "No hay un modelo disponible. Comprueba Ollama y pulsa Reintentar.",
            )
            return
        texto = self.compositor.texto().strip()
        if not texto:
            return
        if self.actual is None:
            self._nueva_conversacion()
        if self.actual is None:
            return
        modelo = self._modelo_actual()
        if modelo:
            self.actual.modelo = modelo
        self.actual.agregar("user", texto)
        self._registrar_actual()
        self.compositor.limpiar()
        self.paginas.setCurrentWidget(self.vista)
        self.vista.agregar_usuario(texto)
        self._actualizar_titulo()
        self._iniciar_generacion()

    def _iniciar_generacion(self) -> None:
        if self.actual is None:
            return
        self._generando = True
        # Durante la generación no se cambia de modelo: la respuesta en curso
        # pertenece al modelo anterior.
        self.combo_modelo.setEnabled(False)
        self._buffer = ""
        self._ultimo_volcado = ""
        self.actual.agregar("assistant", "")
        self._mensaje_actual = self.vista.agregar_asistente()
        self._mensaje_actual.establecer_generando(True)
        self.compositor.set_generando(True)

        if self._timer_render is None:
            self._timer_render = QTimer(self)
            self._timer_render.setInterval(60)
            self._timer_render.timeout.connect(self._volcar)
        self._timer_render.start()

        historial = [
            mensaje.a_dict()
            for mensaje in self.actual.mensajes
            if mensaje.rol == "user"
            or (mensaje.rol == "assistant" and mensaje.contenido.strip())
        ]
        generador = Generador(self.actual.modelo, historial, self.backend, self)
        self.generador = generador
        generador.fragmento.connect(self._recibir_fragmento)
        generador.terminado.connect(self._generacion_terminada)
        generador.fallo.connect(self._generacion_fallida)
        generador.incompleto.connect(self._generacion_incompleta)
        generador.finished.connect(lambda g=generador: self._liberar_hilo(g))
        generador.start()
        self.vista.mantener_posicion()

    def _recibir_fragmento(self, texto: str) -> None:
        if self.sender() is not self.generador:
            return
        self._buffer += texto

    def _volcar(self) -> None:
        if not self._generando or self._mensaje_actual is None:
            return
        if self._buffer == self._ultimo_volcado:
            return
        self._ultimo_volcado = self._buffer
        self._mensaje_actual.actualizar(self._buffer)
        self.vista.mantener_posicion()

    def _generacion_terminada(self, tokens: int, duracion: int) -> None:
        if self.sender() is not self.generador:
            return
        del tokens, duracion
        generador = self.generador
        self.generador = None
        self._finalizar()
        if generador is not None and not generador.isFinished():
            generador.finished.connect(lambda g=generador: self._liberar_hilo(g))

    def _generacion_incompleta(self, mensaje: str) -> None:
        if self.sender() is not self.generador:
            return
        generador = self.generador
        self.generador = None
        self._finalizar(con_error=True)
        if generador is not None and not generador.isFinished():
            generador.finished.connect(lambda g=generador: self._liberar_hilo(g))
        self._mostrar_banner("generacion", mensaje)

    def _generacion_fallida(self, mensaje: str) -> None:
        if self.sender() is not self.generador:
            return
        generador = self.generador
        self.generador = None
        self._finalizar(con_error=True)
        if generador is not None and not generador.isFinished():
            generador.finished.connect(lambda g=generador: self._liberar_hilo(g))
        self._mostrar_banner("generacion", f"Error de Ollama: {mensaje}")

    def _liberar_hilo(self, generador: GeneradorBase) -> None:
        if generador in self._retirados:
            self._retirados.remove(generador)
        generador.deleteLater()

    def _detener_generacion(self, silencioso: bool = False) -> None:
        if not self._generando:
            return
        self._deteniendo = True
        generador = self.generador
        self.generador = None
        if generador is not None:
            generador.detener()
            for senal, ranura in (
                (generador.fragmento, self._recibir_fragmento),
                (generador.terminado, self._generacion_terminada),
                (generador.fallo, self._generacion_fallida),
                (generador.incompleto, self._generacion_incompleta),
            ):
                try:
                    senal.disconnect(ranura)
                except (RuntimeError, TypeError):
                    pass
            if generador.isFinished():
                self._liberar_hilo(generador)
            else:
                generador.finished.connect(lambda g=generador: self._liberar_hilo(g))
                self._retirados.append(generador)
        self._finalizar(detenido=True, silencioso=silencioso)
        self._deteniendo = False
        self.combo_modelo.setEnabled(bool(self.modelos))

    def _finalizar(
        self,
        detenido: bool = False,
        con_error: bool = False,
        silencioso: bool = False,
    ) -> None:
        if self._timer_render is not None:
            self._timer_render.stop()
        if self._generando and self._mensaje_actual is not None:
            if self._buffer != self._ultimo_volcado:
                self._mensaje_actual.actualizar(self._buffer)
        self._generando = False
        self.combo_modelo.setEnabled(bool(self.modelos) and not self._deteniendo)

        if self.actual is not None and self.actual.mensajes:
            ultimo = self.actual.mensajes[-1]
            if ultimo.rol == "assistant":
                ultimo.contenido = self._buffer

        if self._mensaje_actual is not None:
            self._mensaje_actual.establecer_generando(False)
            if not self._buffer.strip():
                self.vista.quitar(self._mensaje_actual)
                self._mensaje_actual = None
                if (
                    self.actual is not None
                    and self.actual.mensajes
                    and self.actual.mensajes[-1].rol == "assistant"
                    and not self.actual.mensajes[-1].contenido.strip()
                ):
                    self.actual.mensajes.pop()
            else:
                self._mensaje_actual.actualizar(self._buffer)
        self._mensaje_actual = None
        self._buffer = ""
        self._ultimo_volcado = ""
        self.compositor.set_generando(False)

        if self.actual is not None:
            self.actual.actualizada = time.time()
            self._guardar()
            if not silencioso:
                self._refrescar_lateral()
        if not silencioso:
            self.compositor.enfocar()
        if not con_error and not detenido:
            self._ocultar_banner("generacion")

    # ------------------------------------------------------------------- tema
    def _alternar_tema(self) -> None:
        self._tema = "claro" if self._tema == "oscuro" else "oscuro"
        self.ajustes.setValue("tema", self._tema)
        aplicar_tema(self.app, self._tema)
        self._aplicar_iconos()
        self.vista.reaplicar_tema(self._tema)
        self.bienvenida.reaplicar_tema(self._tema)
        self.compositor.reaplicar_tema(self._tema)
        self._refrescar_lateral()

    def _aplicar_iconos(self) -> None:
        color = TEMAS[self._tema]
        self.boton_nueva.setIcon(icono("nueva", color["texto"], 18))
        self.boton_panel.setIcon(icono("panel", color["texto"], 18))
        self.boton_refrescar.setIcon(icono("refrescar", color["texto_suave"], 17))
        self.boton_refrescar.setIconSize(QSize(17, 17))
        # El botón anuncia la acción y el tema de destino, no el actual.
        if self._tema == "oscuro":
            self.boton_tema.setText("Cambiar a tema claro")
            self.boton_tema.setIcon(icono("sol", color["texto"], 16))
        else:
            self.boton_tema.setText("Cambiar a tema oscuro")
            self.boton_tema.setIcon(icono("luna", color["texto"], 16))
        self.boton_tema.setIconSize(QSize(16, 16))

    # ------------------------------------------------------------------ lateral
    def _alternar_lateral(self) -> None:
        self._lateral_abierto = not self._lateral_abierto
        destino = ANCHO_LATERAL if self._lateral_abierto else 0
        if self._animacion_lateral is not None:
            self._animacion_lateral.stop()
            self._animacion_lateral = None
        if movimiento_reducido():
            self.lateral.setFixedWidth(destino)
            self.lateral.setVisible(self._lateral_abierto)
            return
        if self._lateral_abierto:
            self.lateral.setVisible(True)
        animacion = QVariantAnimation(self)
        animacion.setStartValue(self.lateral.width())
        animacion.setEndValue(destino)
        animacion.setDuration(180)
        animacion.setEasingCurve(QEasingCurve.InOutCubic)
        animacion.valueChanged.connect(
            lambda valor: self.lateral.setFixedWidth(int(valor))
        )
        animacion.finished.connect(self._lateral_animado)
        animacion.start(QAbstractAnimation.DeleteWhenStopped)
        self._animacion_lateral = animacion

    def _lateral_animado(self) -> None:
        self.lateral.setFixedWidth(ANCHO_LATERAL if self._lateral_abierto else 0)
        self.lateral.setVisible(self._lateral_abierto)
        self._animacion_lateral = None

    # ------------------------------------------------------------- geometría
    def _restaurar_geometria(self) -> None:
        geometria = self.ajustes.value("geometria")
        if geometria:
            try:
                self.restoreGeometry(geometria)
            except TypeError:
                pass

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._actualizar_titulo()

    def closeEvent(self, evento: QCloseEvent) -> None:
        if self._generando:
            self._detener_generacion(silencioso=True)
        else:
            self._guardar()
        self.ajustes.setValue("geometria", self.saveGeometry())
        self.ajustes.setValue("tema", self._tema)
        if self.actual is not None and self._guardada:
            self.ajustes.setValue("conversacion_actual", self.actual.id)
        else:
            self.ajustes.remove("conversacion_actual")

        if self._cargador is not None and self._cargador.isRunning():
            self._cargador.requestInterruption()
            if not self._cargador.wait(1500):
                self._cargador.quit()
                self._cargador.wait(500)

        hilos: list[GeneradorBase] = []
        if self.generador is not None:
            hilos.append(self.generador)
        hilos.extend(self._retirados)
        for hilo in hilos:
            hilo.detener()
        for hilo in hilos:
            if not hilo.wait(2000):
                hilo.wait(500)
        super().closeEvent(evento)
