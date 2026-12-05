"""Pruebas del dominio: títulos, mensajes y serialización."""

from __future__ import annotations

import time
import unittest

from localai_chat.modelo import (
    TITULO_INICIAL,
    Conversacion,
    Mensaje,
    titulo_desde,
)


class TituloTests(unittest.TestCase):
    def test_espacios_colapsados(self):
        self.assertEqual(titulo_desde("  hola   mundo  "), "hola mundo")

    def test_texto_vacio(self):
        self.assertEqual(titulo_desde("   "), TITULO_INICIAL)

    def test_se_recorta_con_puntos_suspensivos(self):
        titulo = titulo_desde("palabra " * 20)
        self.assertTrue(titulo.endswith("…"))
        self.assertLessEqual(len(titulo), 49)


class MensajeTests(unittest.TestCase):
    def test_formato_ollama(self):
        mensaje = Mensaje("user", "hola")
        self.assertEqual(mensaje.a_dict(), {"role": "user", "content": "hola"})

    def test_descarta_roles_desconocidos(self):
        self.assertIsNone(Mensaje.desde_dict({"role": "tool", "content": "x"}))
        self.assertIsNone(Mensaje.desde_dict({"role": "user"}))
        self.assertIsNone(Mensaje.desde_dict("texto"))


class ConversacionTests(unittest.TestCase):
    def test_titulo_automatico_con_el_primer_mensaje(self):
        conversacion = Conversacion.nueva("modelo:1")
        self.assertEqual(conversacion.titulo, TITULO_INICIAL)
        conversacion.agregar("user", "Explícame la fotosíntesis")
        self.assertEqual(conversacion.titulo, "Explícame la fotosíntesis")
        conversacion.agregar("user", "Otra cosa")
        self.assertEqual(conversacion.titulo, "Explícame la fotosíntesis")

    def test_actualiza_la_marca_de_tiempo(self):
        conversacion = Conversacion.nueva("modelo:1")
        conversacion.creada = conversacion.actualizada = time.time() - 100
        conversacion.agregar("user", "hola")
        self.assertGreater(conversacion.actualizada, time.time() - 5)

    def test_renombrar_limpia_y_rechaza_vacio(self):
        conversacion = Conversacion.nueva("modelo:1")
        conversacion.renombrar("  Mi   título  ")
        self.assertEqual(conversacion.titulo, "Mi título")
        with self.assertRaises(ValueError):
            conversacion.renombrar("   ")

    def test_serializacion_ida_y_vuelta(self):
        conversacion = Conversacion.nueva("modelo:1")
        conversacion.agregar("user", "hola")
        conversacion.agregar("assistant", "buenas")
        copia = Conversacion.desde_dict(conversacion.a_dict())
        self.assertIsNotNone(copia)
        self.assertEqual(copia.id, conversacion.id)
        self.assertEqual(copia.titulo, "hola")
        self.assertEqual(copia.modelo, "modelo:1")
        self.assertEqual(
            [(m.rol, m.contenido) for m in copia.mensajes],
            [("user", "hola"), ("assistant", "buenas")],
        )

    def test_descarta_datos_corruptos(self):
        self.assertIsNone(Conversacion.desde_dict({"titulo": "sin id"}))
        self.assertIsNone(Conversacion.desde_dict("texto"))
        conversacion = Conversacion.desde_dict(
            {
                "id": "abc",
                "titulo": "válida",
                "modelo": 3,
                "mensajes": [
                    {"role": "user", "content": "ok"},
                    {"role": "system", "content": "descartar"},
                    "basura",
                ],
            }
        )
        self.assertIsNotNone(conversacion)
        self.assertEqual(conversacion.modelo, "")
        self.assertEqual(len(conversacion.mensajes), 1)

    def test_para_ollama(self):
        conversacion = Conversacion.nueva("modelo:1")
        conversacion.agregar("user", "hola")
        conversacion.agregar("assistant", "buenas")
        self.assertEqual(
            conversacion.para_ollama(),
            [
                {"role": "user", "content": "hola"},
                {"role": "assistant", "content": "buenas"},
            ],
        )


if __name__ == "__main__":
    unittest.main()
