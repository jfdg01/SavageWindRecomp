# Savage Wind

El runtime que ejecuta en PC el juego recompilado, con su lanzador y sus herramientas.

## Lo que escribe el runtime

**Línea de log**:
Un hecho del runtime, escrito para leerlo después. Lleva la hora cuando el log la tiene activada, y cuenta para el tope del log.
_Evita_: mensaje, traza, aviso

**Informe de crash**:
Lo que el runtime escribe al morir, para saber por qué. Queda fuera del tope del log.
_Evita_: volcado, log de error

**Respuesta de comando**:
Un texto para quien lanzó un comando en la terminal. No es log, aunque salga por el mismo canal.
_Evita_: salida, log de la CLI
