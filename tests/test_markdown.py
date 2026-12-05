"""Pruebas del render de Markdown: formato básico y seguridad."""

from __future__ import annotations

import unittest
from pathlib import Path

from localai_chat.markdown import a_html

DATOS = Path(__file__).resolve().parent / "datos"


class MarkdownTests(unittest.TestCase):
    def test_titulos_listas_y_citas(self):
        html = a_html("# Uno\n\n- a\n- b\n\n> cita\n\n1. x\n2. y")
        self.assertIn("<h1>Uno</h1>", html)
        self.assertIn("<ul><li>a</li><li>b</li></ul>", html)
        self.assertIn("<blockquote>cita</blockquote>", html)
        self.assertIn("<ol><li>x</li><li>y</li></ol>", html)

    def test_codigo_escapado(self):
        html = a_html("```python\nprint('<hola>')\n```")
        self.assertIn('class="lenguaje-python"', html)
        self.assertIn("&lt;hola&gt;", html)
        self.assertNotIn("<hola>", html)

    def test_html_del_modelo_se_escapa(self):
        html = a_html('<script>alert("x")</script>\n\n<b>negrita</b>')
        self.assertNotIn("<script", html)
        self.assertNotIn("<b>negrita</b>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_enlace_peligroso_se_queda_en_texto(self):
        for destino in (
            "javascript:alert(1)",
            "data:text/html,<script>x</script>",
            "vbscript:msgbox(1)",
            "file:///etc/passwd",
        ):
            with self.subTest(destino=destino):
                html = a_html(f"[pulsa]({destino})")
                self.assertNotIn("href=", html)
                self.assertIn("pulsa", html)

    def test_enlaces_permitidos(self):
        for destino in (
            "https://ollama.com",
            "http://127.0.0.1:11434",
            "mailto:hola@ejemplo.com",
            "HTTPS://EJEMPLO.COM",
        ):
            with self.subTest(destino=destino):
                html = a_html(f"[enlace]({destino})")
                self.assertIn('href="', html)

    def test_enfasis_y_codigo_en_linea(self):
        html = a_html("**fuerte** y *suave* con `a < b` y ~~tachado~~")
        self.assertIn("<b>fuerte</b>", html)
        self.assertIn("<i>suave</i>", html)
        self.assertIn("<code>a &lt; b</code>", html)
        self.assertIn("<s>tachado</s>", html)

    def test_cerca_sin_cerrar_no_pierde_el_resto(self):
        html = a_html("```\nsin cierre\n\nMás texto")
        self.assertIn("<pre>", html)
        self.assertIn("Más texto", html)

    def test_texto_vacio(self):
        self.assertEqual(a_html(""), "")

    def test_titulo_pegado_al_parrafo_se_separa(self):
        """K2 escribía «### Título? Párrafo...» todo en la misma línea."""
        texto = (
            "### ¿Qué es un modelo de IA local? Un modelo de IA local es un "
            "programa que se ejecuta en tu propio equipo sin necesidad de "
            "internet y sin enviar tus datos a servidores externos."
        )
        html = a_html(texto)
        self.assertIn("<h3>¿Qué es un modelo de IA local?</h3>", html)
        self.assertIn("<p>", html)
        self.assertNotIn("###", html)

    def test_titulo_largo_sin_punto_de_corte_queda_como_parrafo(self):
        html = a_html("### " + "palabra " * 40)
        self.assertNotIn("<h3>", html)
        self.assertIn("<p>", html)

    def test_titulo_al_final_de_un_parrafo_empieza_en_su_linea(self):
        html = a_html("Explico el tema con detalle. #### Casos de uso típicos")
        self.assertIn("<h4>Casos de uso típicos</h4>", html)
        self.assertNotIn("####", html)

    def test_tabla_se_convierte_en_tabla(self):
        texto = (
            "| Característica | Significado |\n"
            "|---|---|\n"
            "| **Privacidad** | Los datos no salen |\n"
            "| Coste | Sin cuotas |"
        )
        html = a_html(texto)
        self.assertIn("<table", html)
        self.assertIn("<th align=\"left\">Característica</th>", html)
        self.assertIn("<td align=\"left\">", html)
        self.assertNotIn("|", html)

    def test_lista_anidada(self):
        html = a_html("- uno\n  - anidado\n- dos")
        self.assertIn("<ul><li>uno<ul><li>anidado</li></ul></li><li>dos</li></ul>", html)

    def test_lista_comprimida_en_una_linea(self):
        html = a_html("- **Primera** cosa. - **Segunda** cosa.")
        self.assertEqual(html.count("<li>"), 2)
        self.assertNotIn("- ", html)

    def test_vineta_unicode(self):
        html = a_html("• Primero\n• Segundo")
        self.assertIn("<ul><li>Primero</li><li>Segundo</li></ul>", html)

    def test_negrita_sin_cerrar_no_deja_simbolo(self):
        html = a_html("Una **negrita** y otra **sin cerrar")
        self.assertIn("<b>negrita</b>", html)
        self.assertNotIn("**", html)


class RespuestaRealTests(unittest.TestCase):
    """Una respuesta real de K2, con el formato que traía roto."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.texto = (DATOS / "respuesta_k2.md").read_text(encoding="utf-8")
        cls.html = a_html(cls.texto)

    def test_no_quedan_simbolos_de_markdown(self):
        self.assertNotIn("###", self.html)
        self.assertNotIn("**", self.html)
        # Ninguna fila de tabla se queda como texto con pipes.
        self.assertNotIn("|---", self.html)
        self.assertNotIn("| Característica |", self.html)
        self.assertNotIn("| Modelo |", self.html)

    def test_el_titulo_pegado_se_convierte_en_encabezado(self):
        self.assertIn("<h3>¿Qué es un <b>modelo de IA local</b>?</h3>", self.html)

    def test_las_tablas_se_convierten_en_tablas(self):
        self.assertIn("<table", self.html)
        self.assertIn("<th align=\"left\">", self.html)

    def test_las_listas_comprimidas_se_separan(self):
        self.assertGreaterEqual(self.html.count("<li>"), 10)

    def test_no_aparecen_titulos_gigantes(self):
        import re

        for titulo in re.findall(r"<h[1-6][^>]*>(.*?)</h[1-6]>", self.html, re.S):
            limpio = re.sub(r"<[^>]+>", "", titulo)
            self.assertLess(len(limpio), 80, f"título demasiado largo: {limpio[:60]}")


if __name__ == "__main__":
    unittest.main()
