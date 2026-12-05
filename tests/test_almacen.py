"""Pruebas de persistencia: respaldo, recuperación y guardado atómico."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from localai_chat.almacen import Almacen
from localai_chat.modelo import Conversacion


class AlmacenTests(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.ruta = Path(self.temporal.name) / "datos" / "conversaciones.json"
        self.almacen = Almacen(self.ruta)

    def tearDown(self):
        self.temporal.cleanup()

    def _conversacion(self, texto: str, modelo: str = "modelo:1") -> Conversacion:
        conversacion = Conversacion.nueva(modelo)
        conversacion.agregar("user", texto)
        return conversacion

    def test_sin_archivos_devuelve_lista_vacia(self):
        self.assertEqual(self.almacen.cargar(), [])

    def test_guardar_y_cargar(self):
        original = self._conversacion("hola")
        self.almacen.guardar([original])
        cargadas = self.almacen.cargar()
        self.assertEqual(len(cargadas), 1)
        self.assertEqual(cargadas[0].id, original.id)
        self.assertEqual(cargadas[0].mensajes[0].contenido, "hola")

    def test_segundo_guardado_crea_respaldo(self):
        primera = self._conversacion("primera")
        segunda = self._conversacion("segunda")
        self.almacen.guardar([primera])
        self.almacen.guardar([segunda])
        self.assertTrue(self.almacen.respaldo.exists())
        respaldo = json.loads(self.almacen.respaldo.read_text(encoding="utf-8"))
        self.assertEqual(respaldo[0]["id"], primera.id)

    def test_principal_corrupto_usa_el_respaldo(self):
        primera = self._conversacion("primera")
        segunda = self._conversacion("segunda")
        self.almacen.guardar([primera])
        self.almacen.guardar([segunda])
        self.ruta.write_text("{esto no es json", encoding="utf-8")

        cargadas = self.almacen.cargar()
        self.assertEqual([c.id for c in cargadas], [primera.id])
        # El respaldo se promueve a principal con contenido válido.
        reparado = json.loads(self.ruta.read_text(encoding="utf-8"))
        self.assertEqual(reparado[0]["id"], primera.id)

    def test_ambos_corruptos_devuelve_vacio(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text("no json", encoding="utf-8")
        self.almacen.respaldo.write_text("tampoco", encoding="utf-8")
        self.assertEqual(self.almacen.cargar(), [])

    def test_no_deja_archivo_temporal(self):
        self.almacen.guardar([self._conversacion("hola")])
        temporales = list(self.ruta.parent.glob("*.tmp"))
        self.assertEqual(temporales, [])

    def test_ignora_elementos_invalidos_de_la_lista(self):
        self.ruta.parent.mkdir(parents=True)
        valida = self._conversacion("válida").a_dict()
        self.ruta.write_text(
            json.dumps([valida, {"sin": "id"}, 42]), encoding="utf-8"
        )
        cargadas = self.almacen.cargar()
        self.assertEqual(len(cargadas), 1)
        self.assertEqual(cargadas[0].mensajes[0].contenido, "válida")

    def test_archivo_que_no_es_lista(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text('{"clave": "valor"}', encoding="utf-8")
        self.assertEqual(self.almacen.cargar(), [])

    def test_permisos_privados_en_archivos_y_carpeta(self):
        self.almacen.guardar([self._conversacion("primera")])
        self.almacen.guardar([self._conversacion("segunda")])
        self.assertEqual(self.ruta.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.almacen.respaldo.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.ruta.parent.stat().st_mode & 0o777, 0o700)

    def test_endurece_permisos_anteriores(self):
        self.ruta.parent.mkdir(parents=True)
        self.ruta.write_text("[]", encoding="utf-8")
        os.chmod(self.ruta.parent, 0o755)
        os.chmod(self.ruta, 0o644)
        self.almacen.guardar([self._conversacion("hola")])
        self.assertEqual(self.ruta.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.ruta.parent.stat().st_mode & 0o777, 0o700)

    def test_elemento_con_esquema_invalido_usa_respaldo(self):
        buena = self._conversacion("Mensaje original")
        self.almacen.guardar([buena])
        respaldo = self.almacen.respaldo
        respaldo.write_text(self.ruta.read_text(encoding="utf-8"), encoding="utf-8")
        # 'mensajes' con tipo incorrecto: debe cargar respaldo válido.
        self.ruta.write_text(
            '[{"id":"x","titulo":"x","modelo":"m","mensajes":42,"creada":1,"actualizada":2}]',
            encoding="utf-8",
        )
        cargadas = self.almacen.cargar()
        self.assertEqual(len(cargadas), 1)
        self.assertEqual(cargadas[0].mensajes[0].contenido, "Mensaje original")

    def test_promocion_de_respaldo_no_sobrescribe_respaldo_valido(self):
        buena = self._conversacion("Desde respaldo")
        self.almacen.guardar([buena])
        contenido_respaldo = self.ruta.read_text(encoding="utf-8")
        self.almacen.respaldo.write_text(contenido_respaldo, encoding="utf-8")
        self.ruta.write_text("{corrupto", encoding="utf-8")
        cargadas = self.almacen.cargar()
        self.assertEqual(cargadas[0].mensajes[0].contenido, "Desde respaldo")
        # La promoción al principal no debe destruir un respaldo válido.
        self.assertIn("Desde respaldo", self.almacen.respaldo.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
