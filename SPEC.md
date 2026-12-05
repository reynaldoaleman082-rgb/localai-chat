# Especificación · LocalAI Chat

## Qué es

Aplicación de escritorio nativa (Qt) para conversar con los modelos locales de
Ollama. Interfaz simple inspirada en ChatGPT: barra lateral de conversaciones,
columna de lectura centrada y compositor redondeado. Solo chat, sin herramientas
ni acceso a archivos.

## Para quién

Una persona que ya tiene Ollama instalado en su equipo y quiere una ventana
limpia, rápida y privada para hablar con sus modelos.

## Plataforma

Linux de escritorio con Python 3.11 o superior y PySide6. Ollama en
`http://127.0.0.1:11434`.

## Criterios de aceptación

1. `./lanzar.sh` abre la ventana. Si Ollama no responde, la app no se cae:
   muestra el error en la cabecera y permite reintentar.
2. La cabecera lista los modelos instalados y el elegido es el que responde.
3. Cada petición incluye una guía de estilo (párrafos cortos, sin tablas ni
   adornos) y el nombre real del modelo, sin guardarla en el historial.
4. Cambiar de modelo en una conversación con mensajes abre una conversación
   nueva con ese modelo: el modelo nuevo no hereda el contexto ni la voz del
   anterior. El selector queda deshabilitado mientras se genera.
5. Enviar un mensaje muestra el texto del usuario al instante y la respuesta
   aparece en streaming, sin bloquear la ventana.
6. `Esc` o el botón de detener cortan la generación conservando lo recibido.
7. Las conversaciones se crean, seleccionan, renombran, eliminan y filtran; el
   título se genera con el primer mensaje y la lista lateral muestra el modelo
   usado en cada conversación.
8. Al cerrar y volver a abrir, el historial sigue ahí (JSON atómico + respaldo).
9. El markdown del asistente se renderiza: títulos, listas, tablas, negritas,
   código y enlaces. Los títulos pegados al párrafo, las listas comprimidas en
   una línea y las tablas se reparan para que no se vean símbolos sueltos.
10. El botón «Copiar» copia el texto ya formateado, sin los símbolos del
    Markdown original.
11. Todo se puede usar con teclado: foco visible, nombres accesibles, `Tab`
    ordenado, `Enter` envía, `Mayús+Enter` salta línea.
12. Tema claro y oscuro conmutable, persistido, con contraste legible.
13. `python -m unittest discover -s tests` pasa en verde.
14. El historial se guarda con permisos privados: carpeta `0700` y archivos
    `0600`.

## Fuera de alcance (v1)

- Herramientas, permisos, lectura/escritura de archivos y comandos.
- Adjuntar imágenes o documentos.
- Varias ventanas o sincronización remota.
- Publicación en tiendas o actualizador automático.
