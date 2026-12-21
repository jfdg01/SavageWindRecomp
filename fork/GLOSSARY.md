# Savage Wind

El runtime que ejecuta en PC el juego recompilado, con su lanzador y sus herramientas.

## Lo que escribe el runtime

**Línea de log**:
Un hecho del runtime, escrito para leerlo después. Lleva la hora cuando el log la tiene activada, y cuenta para el tope del log.
_Evita_: mensaje, aviso

**Informe de crash**:
Lo que el runtime escribe al morir, para saber por qué. Queda fuera del tope del log.
_Evita_: volcado, log de error

**Respuesta de comando**:
Un texto para quien lanzó un comando en la terminal. No es log, aunque salga por el mismo canal.
_Evita_: salida, log de la CLI

**Traza**:
Lo que graba el perfilador en un tramo del juego: qué hace cada hilo, cuándo y cuánto tarda.
_Evita_: captura, perfil

**Número de hilo**:
El orden en que el juego creó un hilo. Dice qué hilo es, y vale para comparar dos trazas.
_Evita_: handle, nombre del hilo

**Papel**:
Lo que un hilo hace la mayor parte de una traza, como leer disco. Describe al hilo y no lo identifica.
_Evita_: rol, tipo de hilo

## La carga

**Carga a control**:
El tiempo desde que el jugador pide una carga hasta que controla a Link.
_Evita_: tiempo de carga, espera total

**Pantalla de carga**:
La parte de la carga a control en la que el juego tapa el mundo, con su consejo o en negro.
_Evita_: tiempo de carga

**Spinner de carga**:
Los tres puntos que el juego dibuja sobre el negro para decir que está cargando.
_Evita_: puntitos, indicador, icono de carga

**Continuar**:
La carga que lleva de la pantalla de título a la partida guardada. Empieza cuando el jugador elige esa opción.
_Evita_: arranque, carga inicial

**Lectura doble**:
Un archivo que el juego lee entero dos veces en la misma carga.
_Evita_: lectura de más, lectura repetida

**Viaje instantáneo**:
Un viaje rápido en el que el jugador cierra el mapa y ya controla a Link en el destino. Su carga a control es solo el trabajo de cargar el destino, sin fundidos ni animaciones.
_Evita_: teletransporte instantáneo, carga instantánea

**Medida de carga**:
Un grupo de cargas repetidas en condiciones fijas, para comparar dos versiones del runtime.
_Evita_: benchmark, prueba de carga

**Recorrido**:
La serie de cargas de un arranque: Continuar y los viajes a cada destino, en dos vueltas. Un recorrido de prueba hace la prueba de viaje y llena la caché de shaders. Un recorrido medido da los tiempos de la medida de carga.
_Evita_: run, pasada

**Prueba de viaje**:
Las comprobaciones que confirman que un viaje deja el juego sano: Link vivo y bajo control en el destino, sin eventos colgados, con la partida intacta y la imagen del mundo.
_Evita_: test de integridad, test de consistencia
