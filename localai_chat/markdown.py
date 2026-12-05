"""Conversión de Markdown a HTML seguro para QTextBrowser.

No pretende cubrir todo CommonMark: resuelve lo que un chat necesita
(títulos, listas, citas, código, negritas, cursivas, enlaces y separadores)
sin permitir HTML incrustado ni enlaces con esquemas peligrosos.

Los modelos pequeños suelen comprimir varias estructuras en una sola línea
(un título pegado al párrafo, dos viñetas en la misma línea). Aquí se reparan
esas roturas antes de convertir, para que no aparezcan símbolos sueltos.
"""

from __future__ import annotations

import html
import re

_IDIOMAS = re.compile(r"^[A-Za-z0-9_+.#-]{0,20}$")

# Un título más largo que esto no es un título: es un párrafo que el modelo
# dejó pegado a su encabezado.
LIMITE_TITULO = 80

# Viñetas Unicode que algunos modelos usan en lugar de "- ".
_VIÑETA = re.compile(r"^(\s*)[•·▪◦‣–—]\s+")

# "texto. #### Título" en mitad de línea: el título debe empezar en su línea.
_TITULO_PEGADO = re.compile(r"[ \t]+(#{1,6}[ \t]+.*)$")

# "texto. - elemento - otro elemento": cada elemento va en su línea. Solo se
# parte donde terminaba una frase, para no romper una raya dentro del texto.
_LISTA_COMPRIMIDA = re.compile(
    r"(?<=[.!?:;)\"'])[ \t]+(?=(?:[-*+]|\d+[.)])[ \t]+(?:\*|[A-ZÁÉÍÓÚÑÜ¿¡]))"
)


def a_html(texto: str) -> str:
    """Devuelve HTML a partir del Markdown recibido."""
    if not texto:
        return ""
    return "\n".join(_convertir(_normalizar(texto)))


def _convertir(lineas: list[str]) -> list[str]:
    """Convierte líneas ya normalizadas en fragmentos de HTML."""
    salida: list[str] = []
    parrafo: list[str] = []

    def cerrar_parrafo() -> None:
        if parrafo:
            texto = " ".join(parrafo)
            # Un separador pegado al final del párrafo no aporta nada.
            texto = re.sub(r"\s*[-*_]{3,}\s*$", "", texto)
            if texto:
                salida.append(f"<p>{_en_linea(texto)}</p>")
            parrafo.clear()

    indice = 0
    while indice < len(lineas):
        linea = lineas[indice]
        limpia = linea.strip()

        # Bloques de código cercados.
        if limpia.startswith("```"):
            cerrar_parrafo()
            lenguaje = limpia[3:].strip()
            indice += 1
            bloque: list[str] = []
            while indice < len(lineas) and not lineas[indice].strip().startswith("```"):
                bloque.append(lineas[indice])
                indice += 1
            indice += 1  # salta la cerca de cierre
            clase = ""
            if lenguaje and _IDIOMAS.match(lenguaje):
                clase = f' class="lenguaje-{html.escape(lenguaje)}"'
            codigo = html.escape("\n".join(bloque))
            salida.append(f"<pre><code{clase}>{codigo}</code></pre>")
            continue

        if not limpia:
            cerrar_parrafo()
            indice += 1
            continue

        # Separador horizontal.
        if re.fullmatch(r"(?:-\s*){3,}|(?:\*\s*){3,}|(?:_\s*){3,}", limpia):
            cerrar_parrafo()
            salida.append("<hr/>")
            indice += 1
            continue

        # Tablas: una cabecera y al menos una fila.
        if limpia.startswith("|"):
            html_tabla, indice = _tabla(lineas, indice)
            if html_tabla:
                cerrar_parrafo()
                salida.append(html_tabla)
                continue

        # Títulos.
        titulo = re.match(r"^(#{1,6})\s+(.*)$", limpia)
        if titulo:
            cerrar_parrafo()
            nivel = len(titulo.group(1))
            contenido = titulo.group(2).strip()
            if len(contenido) <= LIMITE_TITULO:
                salida.append(f"<h{nivel}>{_en_linea(contenido)}</h{nivel}>")
            else:
                # Título y párrafo en la misma línea: se separan.
                partes = _dividir_titulo(contenido)
                if partes is None:
                    salida.append(f"<p>{_en_linea(contenido)}</p>")
                else:
                    cabeza, resto = partes
                    salida.append(f"<h{nivel}>{_en_linea(cabeza)}</h{nivel}>")
                    # El resto puede ser un párrafo o una lista: se convierte
                    # con las mismas reglas que el resto del texto.
                    salida.extend(_convertir(_normalizar(resto)))
            indice += 1
            continue

        # Citas.
        if limpia.startswith(">"):
            cerrar_parrafo()
            citas: list[str] = []
            while indice < len(lineas) and lineas[indice].strip().startswith(">"):
                citas.append(lineas[indice].strip()[1:].strip())
                indice += 1
            salida.append(f"<blockquote>{_en_linea(' '.join(citas))}</blockquote>")
            continue

        # Listas (con o sin anidamiento).
        if re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", linea):
            cerrar_parrafo()
            html_lista, indice = _lista(lineas, indice)
            salida.append(html_lista)
            continue

        parrafo.append(limpia)
        indice += 1

    cerrar_parrafo()
    return salida


def _normalizar(texto: str) -> list[str]:
    """Repara las estructuras que el modelo dejó comprimidas en una línea."""
    lineas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    salida: list[str] = []
    dentro_de_codigo = False

    for linea in lineas:
        if linea.strip().startswith("```"):
            dentro_de_codigo = not dentro_de_codigo
            salida.append(linea)
            continue
        if dentro_de_codigo:
            salida.append(linea)
            continue

        limpia = _VIÑETA.sub(r"\1- ", linea)
        if limpia != linea:
            linea = limpia

        # Un título pegado al final de un párrafo empieza en línea propia.
        partido = _separar_titulo(linea)
        if partido is not None:
            antes, titulo = partido
            salida.extend(_partir_lista(antes))
            salida.append(titulo)
            continue

        # Varios elementos de lista en la misma línea: uno por línea, todos al
        # mismo nivel para no inventar anidamientos que el modelo no escribió.
        if re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", linea):
            salida.extend(_partir_lista(linea))
            continue

        salida.append(linea)

    return salida


def _partir_lista(linea: str) -> list[str]:
    """Separa en líneas propias los elementos de lista comprimidos."""
    if not re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", linea):
        return [linea] if linea.strip() else []
    sangria = re.match(r"^(\s*)", linea).group(1)
    separador = "\n" + sangria
    trozos = _LISTA_COMPRIMIDA.sub(separador, linea).split("\n")
    return [trozo for trozo in trozos if trozo.strip()]


def _separar_titulo(linea: str) -> tuple[str, str] | None:
    """Separa «... texto. #### Título» en dos líneas."""
    coincidencia = _TITULO_PEGADO.search(linea)
    if coincidencia is None:
        return None
    antes = linea[: coincidencia.start()].strip()
    titulo = coincidencia.group(1).strip()
    if not antes or not titulo:
        return None
    # Solo se separa si terminaba una frase o si el título es corto y claro.
    if antes[-1] in ".!?:" or (len(antes) > 40 and len(titulo) < 60):
        return antes, titulo
    return None


def _dividir_titulo(contenido: str) -> tuple[str, str] | None:
    """Separa un título largo del párrafo que el modelo le pegó."""
    for corte in re.finditer(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑÜ¿¡])", contenido):
        cabeza = contenido[: corte.start()].strip()
        resto = contenido[corte.end() :].strip()
        if 0 < len(cabeza) <= LIMITE_TITULO and len(resto) >= 40:
            return cabeza, resto
    return None


def _lista(lineas: list[str], indice: int) -> tuple[str, int]:
    """Convierte un bloque de lista, respetando los niveles de sangría."""
    patron = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
    base: int | None = None
    elementos: list[tuple[int, str, str]] = []

    while indice < len(lineas):
        coincidencia = patron.match(lineas[indice])
        if coincidencia is None:
            break
        sangria = len(coincidencia.group(1).expandtabs(4))
        if base is None:
            base = sangria
        nivel = max(0, (sangria - base) // 2)
        etiqueta = "ol" if coincidencia.group(2)[0].isdigit() else "ul"
        texto = coincidencia.group(3).strip()
        # El modelo a veces deja un separador suelto al final del bloque.
        texto = re.sub(r"\s*[-*_]{2,}\s*$", "", texto)
        elementos.append((nivel, etiqueta, texto))
        indice += 1

    if not elementos:
        return "", indice

    return _render_lista(_construir_arbol(elementos)), indice


def _construir_arbol(elementos: list[tuple[int, str, str]]) -> list[dict]:
    """Agrupa los elementos de lista según su nivel de sangría."""
    raiz: list[dict] = []
    pila: list[tuple[int, list[dict]]] = [(0, raiz)]
    for nivel, etiqueta, texto in elementos:
        while len(pila) > 1 and pila[-1][0] > nivel:
            pila.pop()
        if pila[-1][0] < nivel:
            padre = pila[-1][1][-1]
            pila.append((nivel, padre["hijos"]))
        pila[-1][1].append(
            {"etiqueta": etiqueta, "texto": texto, "hijos": []}
        )
    return raiz


def _render_lista(elementos: list[dict]) -> str:
    """Dibuja la lista; las sublistas van dentro de su elemento."""
    if not elementos:
        return ""
    partes: list[str] = []
    abierta: str | None = None
    for nodo in elementos:
        if nodo["etiqueta"] != abierta:
            if abierta:
                partes.append(f"</{abierta}>")
            abierta = nodo["etiqueta"]
            partes.append(f"<{abierta}>")
        hijos = _render_lista(nodo["hijos"]) if nodo["hijos"] else ""
        partes.append(f"<li>{_en_linea(nodo['texto'])}{hijos}</li>")
    if abierta:
        partes.append(f"</{abierta}>")
    return "".join(partes)


def _tabla(lineas: list[str], indice: int) -> tuple[str, int]:
    """Convierte una tabla de Markdown en una tabla HTML legible."""
    filas: list[str] = []
    while indice < len(lineas) and lineas[indice].strip().startswith("|"):
        filas.append(lineas[indice].strip())
        indice += 1

    if len(filas) < 2 or not re.fullmatch(r"\|[\s:\-|]+\|?", filas[1]):
        return "", indice

    def celdas(fila: str) -> list[str]:
        return [celda.strip() for celda in fila.strip().strip("|").split("|")]

    cabecera = celdas(filas[0])
    cuerpo = [celdas(fila) for fila in filas[2:]]
    columnas = max([len(cabecera), *(len(fila) for fila in cuerpo)] or [0])

    def fila_una(celdas_fila: list[str], etiqueta: str) -> str:
        partes = []
        for numero in range(columnas):
            valor = celdas_fila[numero] if numero < len(celdas_fila) else ""
            partes.append(f'<{etiqueta} align="left">{_en_linea(valor)}</{etiqueta}>')
        return "<tr>" + "".join(partes) + "</tr>"

    partes = [
        '<table cellspacing="0" cellpadding="6" border="0" width="100%">',
        "<thead>" + fila_una(cabecera, "th") + "</thead>",
        "<tbody>",
    ]
    partes.extend(fila_una(fila, "td") for fila in cuerpo)
    partes.append("</tbody>")
    partes.append("</table>")
    return "".join(partes), indice


def _en_linea(texto: str) -> str:
    """Aplica el formato en línea escapando primero el HTML del usuario."""
    piezas: list[str] = []

    def guardar(fragmento: str) -> str:
        piezas.append(fragmento)
        return f"\x00{len(piezas) - 1}\x00"

    # El código en línea se protege antes de aplicar énfasis.
    texto = re.sub(
        r"`([^`\n]+)`",
        lambda coincidencia: guardar(
            f"<code>{html.escape(coincidencia.group(1))}</code>"
        ),
        texto,
    )

    # Enlaces con esquemas permitidos.
    def enlace(coincidencia: re.Match) -> str:
        etiqueta = html.escape(coincidencia.group(1))
        destino = coincidencia.group(2).strip()
        if not re.match(r"^(https?://|mailto:)", destino, re.IGNORECASE):
            return etiqueta
        return guardar(
            f'<a href="{html.escape(destino, quote=True)}">{etiqueta}</a>'
        )

    texto = re.sub(r"\[([^\]\n]+)\]\(([^)\s]+)\)", enlace, texto)

    # Un marcador sin pareja (por ejemplo "**negrita** y **otra") deja un
    # símbolo suelto: se elimina el que sobra.
    texto = _equilibrar(texto, "**")
    texto = _equilibrar(texto, "__")
    texto = _equilibrar(texto, "~~")

    # A partir de aquí el texto ya no contiene HTML propio.
    texto = html.escape(texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texto)
    texto = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", texto)
    texto = re.sub(r"__(.+?)__", r"<b>\1</b>", texto)
    texto = re.sub(r"~~(.+?)~~", r"<s>\1</s>", texto)

    # Recupera los fragmentos protegidos.
    return re.sub(
        r"\x00(\d+)\x00",
        lambda coincidencia: piezas[int(coincidencia.group(1))],
        texto,
    )


def _equilibrar(texto: str, marca: str) -> str:
    """Quita el último marcador si queda sin pareja."""
    if texto.count(marca) % 2 == 0:
        return texto
    posicion = texto.rfind(marca)
    if posicion == -1:
        return texto
    return texto[:posicion] + texto[posicion + len(marca) :]
