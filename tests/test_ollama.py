"""Pruebas del cliente de Ollama: estilo, duración y streaming."""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from localai_chat.ollama import (
    Generador,
    duracion_milisegundos,
    instruccion_estilo,
    mensajes_con_sistema,
)


class ServidorFalso(BaseHTTPRequestHandler):
    """Responde como Ollama: un fragmento y el evento final."""

    duracion_ns = 142_251_340_000

    def log_message(self, *args) -> None:  # silencia el servidor en las pruebas
        pass

    def do_POST(self) -> None:
        longitud = int(self.headers.get("Content-Length", 0))
        self.rfile.read(longitud)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for evento in (
            {"message": {"content": "Hola "}},
            {"message": {"content": "mundo"}, "done": False},
            {
                "done": True,
                "eval_count": 42,
                "eval_duration": self.duracion_ns,
            },
        ):
            self.wfile.write((json.dumps(evento) + "\n").encode("utf-8"))
        self.wfile.flush()


class InstruccionEstiloTests(unittest.TestCase):
    def test_incluye_el_nombre_del_modelo(self):
        texto = instruccion_estilo("qwen2.5:7b")
        self.assertIn("qwen2.5:7b", texto)
        self.assertIn("párrafos", texto)

    def test_los_mensajes_no_se_modifican(self):
        historial = [{"role": "user", "content": "hola"}]
        mensajes = mensajes_con_sistema(historial, "qwen2.5:7b")
        self.assertEqual(historial, [{"role": "user", "content": "hola"}])
        self.assertEqual(len(mensajes), 2)

    def test_el_sistema_va_delante_y_no_se_guarda(self):
        historial = [{"role": "user", "content": "hola"}]
        mensajes = mensajes_con_sistema(historial, "ifm/k2-horizon:3.7b")
        self.assertEqual(mensajes[0]["role"], "system")
        self.assertIn("ifm/k2-horizon:3.7b", mensajes[0]["content"])
        self.assertEqual(mensajes[1:], historial)
        self.assertNotIn("system", [mensaje["role"] for mensaje in historial])


class DuracionTests(unittest.TestCase):
    def test_los_nanosegundos_no_desbordan(self):
        self.assertEqual(duracion_milisegundos(142_251_340_000), 142_251)
        self.assertEqual(duracion_milisegundos(None), 0)
        self.assertEqual(duracion_milisegundos("basura"), 0)


class GeneradorTests(unittest.TestCase):
    """El generador contra un servidor que imita a Ollama."""

    def setUp(self) -> None:
        self.app = QCoreApplication.instance() or QCoreApplication([])
        self.servidor = HTTPServer(("127.0.0.1", 0), ServidorFalso)
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"

    def tearDown(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()

    def test_una_generacion_larga_no_termina_en_error(self):
        generador = Generador(
            "modelo-de-prueba", [{"role": "user", "content": "hola"}], self.url
        )
        fragmentos: list[str] = []
        terminados: list[tuple[int, int]] = []
        fallos: list[str] = []
        generador.fragmento.connect(fragmentos.append)
        generador.terminado.connect(lambda tokens, duracion: terminados.append((tokens, duracion)))
        generador.fallo.connect(fallos.append)

        bucle = QEventLoop()
        generador.terminado.connect(lambda *_: bucle.quit())
        generador.fallo.connect(lambda *_: bucle.quit())
        QTimer.singleShot(15000, bucle.quit)
        generador.start()
        bucle.exec()

        # La señal se emite desde el hilo de trabajo: hay que esperar a que
        # termine antes de soltar el objeto, o Qt aborta con «QThread:
        # Destroyed while thread is still running».
        self.assertTrue(generador.wait(5000), "el hilo del generador no terminó")

        self.assertEqual(fallos, [])
        self.assertEqual("".join(fragmentos), "Hola mundo")
        self.assertEqual(terminados, [(42, 142_251)])


if __name__ == "__main__":
    unittest.main()

from localai_chat import ollama


class _RespuestaFalsa:
    def __init__(self, lineas):
        self._lineas = lineas

    def __iter__(self):
        return iter(self._lineas)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ClienteOllamaTests(unittest.TestCase):
    def test_el_cliente_no_usa_proxy_del_entorno(self) -> None:
        handlers = [type(h).__name__ for h in getattr(ollama._OPENER_SIN_PROXY, "handlers", [])]
        self.assertNotIn("ProxyHandler", handlers)

    def test_una_respuesta_incompleta_emite_incompleto(self) -> None:
        generador = ollama.Generador("m", [{"role": "user", "content": "hola"}])
        fragmentos: list[str] = []
        errores: list[str] = []
        incompletos: list[str] = []
        terminados: list[tuple[int, int]] = []
        generador.fragmento.connect(fragmentos.append)
        generador.fallo.connect(errores.append)
        generador.incompleto.connect(incompletos.append)
        generador.terminado.connect(lambda t, d: terminados.append((t, d)))

        respuesta = _RespuestaFalsa([b'{"message":{"content":"Hola"}}\n'])
        original = ollama._OPENER_SIN_PROXY.open
        ollama._OPENER_SIN_PROXY.open = lambda *a, **k: respuesta
        try:
            generador.run()
        finally:
            ollama._OPENER_SIN_PROXY.open = original

        self.assertEqual(fragmentos, ["Hola"])
        self.assertEqual(terminados, [])
        self.assertEqual(errores, [])
        self.assertEqual(len(incompletos), 1)

    def test_una_respuesta_con_error_de_ollama_se_reporta(self) -> None:
        generador = ollama.Generador("m", [{"role": "user", "content": "hola"}])
        errores: list[str] = []
        incompletos: list[str] = []
        generador.fallo.connect(errores.append)
        generador.incompleto.connect(incompletos.append)

        respuesta = _RespuestaFalsa([b'{"done":true,"done_reason":"load","error":"modelo no encontrado"}\n'])
        original = ollama._OPENER_SIN_PROXY.open
        ollama._OPENER_SIN_PROXY.open = lambda *a, **k: respuesta
        try:
            generador.run()
        finally:
            ollama._OPENER_SIN_PROXY.open = original

        self.assertEqual(len(errores), 1)
        self.assertEqual(incompletos, [])


if __name__ == "__main__":
    unittest.main()
