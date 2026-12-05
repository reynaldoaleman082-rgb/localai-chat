"""Pruebas de interfaz: cambio de modelo, copiado y avisos.

Se ejecutan sin pantalla (offscreen) y con datos y ajustes temporales: no
tocan el historial ni la configuración reales.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Los ajustes de Qt deben ir a una carpeta temporal: nunca a la del usuario.
_AJUSTES_TMP = tempfile.TemporaryDirectory(prefix="localai-chat-qt-ajustes-")
os.environ["XDG_CONFIG_HOME"] = _AJUSTES_TMP.name
import atexit
atexit.register(_AJUSTES_TMP.cleanup)

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

from PySide6.QtCore import QObject, QSettings, QTimer, Qt, Signal
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import localai_chat.ventana as modulo_ventana
from localai_chat.almacen import Almacen


class CargadorFalso(QObject):
    listos = Signal(list)
    fallo = Signal(str)
    finished = Signal()

    def __init__(self, url_base="", padre=None):
        super().__init__(padre)
        self._activo = False

    def start(self):
        self._activo = True
        QTimer.singleShot(0, lambda: self.listos.emit(["modelo-a:1b", "modelo-b:7b"]))
        QTimer.singleShot(0, self.finished.emit)

    def isRunning(self):
        return self._activo


class GeneradorFalso(QObject):
    fragmento = Signal(str)
    terminado = Signal(int, int)
    fallo = Signal(str)
    incompleto = Signal(str)
    finished = Signal()

    lento = False
    instancias: list["GeneradorFalso"] = []

    def __init__(self, modelo, mensajes, url_base="", padre=None):
        super().__init__(padre)
        self.modelo = modelo
        self.mensajes = list(mensajes)
        self.detenido = False
        GeneradorFalso.instancias.append(self)

    def start(self):
        if GeneradorFalso.lento:
            return
        QTimer.singleShot(10, lambda: self.fragmento.emit("Hola **mundo**"))
        QTimer.singleShot(40, self._terminar)

    def _terminar(self):
        if not self.detenido:
            self.terminado.emit(3, 30)
        self.finished.emit()

    def detener(self):
        self.detenido = True

    def isRunning(self):
        return not self.detenido

    def isFinished(self):
        return self.detenido

    def wait(self, ms=0):
        return True


class BaseInterfaz(unittest.TestCase):
    """Arranque común: ventana real, ajustes y datos temporales."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.app.setApplicationName("LocalAI Chat")
        cls.app.setOrganizationName("rey")
        # Los ajustes se guardan en un archivo temporal, no en el del usuario.
        cls._ajustes_tmp = tempfile.TemporaryDirectory()
        for formato in (QSettings.IniFormat, QSettings.NativeFormat):
            QSettings.setPath(formato, QSettings.UserScope, cls._ajustes_tmp.name)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.processEvents()
        cls.app.quit()
        cls._ajustes_tmp.cleanup()

    def setUp(self) -> None:
        # Cada prueba parte de los ajustes limpios (los del usuario no se tocan).
        QSettings("localai", "localai-chat").clear()
        self._temporal = tempfile.TemporaryDirectory()
        self._cargador_real = modulo_ventana.CargadorModelos
        self._generador_real = modulo_ventana.Generador
        modulo_ventana.CargadorModelos = CargadorFalso
        modulo_ventana.Generador = GeneradorFalso
        GeneradorFalso.instancias = []
        GeneradorFalso.lento = False
        self.ventana = modulo_ventana.Ventana(
            self.app, Almacen(Path(self._temporal.name) / "conversaciones.json")
        )
        self.ventana.show()
        QTest.qWait(120)

    def tearDown(self) -> None:
        self.ventana.close()
        self.ventana.deleteLater()
        QTest.qWait(50)
        QApplication.processEvents()
        modulo_ventana.CargadorModelos = self._cargador_real
        modulo_ventana.Generador = self._generador_real
        self._temporal.cleanup()

    # ------------------------------------------------------------------ útiles
    def _enviar(self, texto: str) -> None:
        self.ventana.compositor.campo.setPlainText(texto)
        QTest.keyClick(self.ventana.compositor.campo, Qt.Key_Return)
        QTest.qWait(120)

    def _cambiar_modelo(self, nombre: str) -> None:
        self.ventana.combo_modelo.setCurrentText(nombre)
        QTest.qWait(50)


class InterfazTests(BaseInterfaz):
    """Cambio de modelo, copiado e historial."""

    # ------------------------------------------------------------------ pruebas
    def test_cambiar_modelo_abre_conversacion_nueva(self):
        self._enviar("Hola")
        anterior = self.ventana.actual
        self.assertTrue(anterior.mensajes)

        self._cambiar_modelo("modelo-b:7b")

        self.assertIsNot(self.ventana.actual, anterior)
        self.assertFalse(self.ventana.actual.mensajes)
        self.assertEqual(self.ventana.actual.modelo, "modelo-b:7b")
        self.assertIn(anterior, self.ventana.conversaciones)
        self.assertTrue(self.ventana.aviso.isVisible())

    def test_el_mensaje_siguiente_usa_el_modelo_nuevo(self):
        self._enviar("Hola")
        self._cambiar_modelo("modelo-b:7b")
        self._enviar("Otra pregunta")

        generador = GeneradorFalso.instancias[-1]
        self.assertEqual(generador.modelo, "modelo-b:7b")
        self.assertEqual(generador.mensajes[-1]["content"], "Otra pregunta")
        self.assertEqual(len(generador.mensajes), 1)

    def test_conversacion_vacia_solo_cambia_de_modelo(self):
        conversacion = self.ventana.actual
        self._cambiar_modelo("modelo-b:7b")
        self.assertIs(self.ventana.actual, conversacion)
        self.assertEqual(conversacion.modelo, "modelo-b:7b")

    def test_el_selector_se_deshabilita_durante_la_generacion(self):
        GeneradorFalso.lento = True
        self._enviar("Pregunta lenta")
        self.assertTrue(self.ventana._generando)
        self.assertFalse(self.ventana.combo_modelo.isEnabled())
        GeneradorFalso.lento = False
        self.ventana._detener_generacion()
        QTest.qWait(50)
        self.assertTrue(self.ventana.combo_modelo.isEnabled())

    def test_copiar_saca_texto_limpio(self):
        self._enviar("Hola")
        QTest.qWait(100)
        mensaje = self.ventana.vista._asistentes[0]
        mensaje.copiar()
        copiado = QApplication.clipboard().text()
        self.assertIn("Hola mundo", copiado)
        self.assertNotIn("**", copiado)
        # El portapapeles sin pantalla se queda colgado al salir del proceso.
        QApplication.clipboard().clear()

    def test_el_historial_guardado_no_contiene_el_sistema(self):
        self._enviar("Hola")
        self.ventana._guardar()
        historial = self.ventana.almacen.cargar()
        roles = [
            mensaje.rol
            for conversacion in historial
            for mensaje in conversacion.mensajes
        ]
        self.assertNotIn("system", roles)


class AccesibilidadTests(BaseInterfaz):
    """Nombres accesibles y recorrido del foco con el teclado."""

    def test_los_controles_principales_tienen_nombre_accesible(self):
        controles = {
            "combo de modelo": self.ventana.combo_modelo,
            "campo de búsqueda": self.ventana.busqueda,
            "lista de conversaciones": self.ventana.lista,
            "botón nueva": self.ventana.boton_nueva,
            "botón panel": self.ventana.boton_panel,
            "botón refrescar": self.ventana.boton_refrescar,
            "botón tema": self.ventana.boton_tema,
            "campo de mensaje": self.ventana.compositor.campo,
        }
        for etiqueta, control in controles.items():
            with self.subTest(control=etiqueta):
                self.assertTrue(control.accessibleName().strip())
                interfaz = QAccessible.queryAccessibleInterface(control)
                self.assertIsNotNone(interfaz)
                self.assertTrue(interfaz.text(QAccessible.Name))

    def test_la_lista_de_conversaciones_entra_en_el_tabulador(self):
        self._enviar("Hola")
        self.ventana.lista.setFocus()
        QTest.qWait(50)
        self.assertIs(QApplication.focusWidget(), self.ventana.lista)

    def test_el_tabulador_recorre_varios_controles(self):
        self._enviar("Hola")
        self.ventana.compositor.campo.setFocus()
        nombres: set[str] = set()
        foco = QApplication.focusWidget()
        if foco is not None:
            nombres.add(foco.accessibleName() or foco.objectName())
        for _ in range(20):
            QTest.keyClick(self.ventana.compositor.campo, Qt.Key_Tab)
            QTest.qWait(20)
            foco = QApplication.focusWidget()
            if foco is not None:
                nombres.add(foco.accessibleName() or foco.objectName())
        self.assertGreater(len(nombres), 3)
        self.assertIn("Lista de conversaciones", nombres)
        self.assertTrue(any("Mensaje" in n or "CampoMensaje" in n for n in nombres), nombres)


if __name__ == "__main__":
    unittest.main()
