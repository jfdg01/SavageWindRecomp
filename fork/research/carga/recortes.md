# Cuánto baja un viaje con `load_fast`

- **La versión 3 de `load_fast`, la de por defecto, deja un viaje a 60 fps en unos 2.6 s.** La versión 0, el juego sin recortes, tarda unos 4.5 s. Continuar baja de 3.8 s a 2.3 s.
- **El recorte más grande son los sueños de carga del juego**, que duran como mucho 1 ms, junto al negro sin tope de fps. En una traza bajan el viaje de 4.5 s a 2.8 s.
- **Mandar al core3 los hilos que el juego pone en el core2 durante el negro** quita otros ~300 ms. El core3 no tiene ningún hilo del juego esperando en una carga.
- **El negro sin fichas de núcleo, la versión 4, baja el viaje a ~2.0 s en una traza**, y corre sobre heaps que el juego no protege: es solo para probar. Su riesgo vive en negro-sin-fichas (#56).
- **`black_no_draw`, encendida por defecto, quita del negro los dibujos del mundo viejo**, y deja los consejos. Cada carga baja unos 160 ms, con la versión 3: [El negro sin dibujos](#el-negro-sin-dibujos).
- **El fundido del negro al juego dura ~1 s en el juego, y 200 ms con la versión 3.** No cuenta en la carga a control, porque Link ya tiene el control.

## Las versiones

Cada versión de `load_fast` suma un cambio a la anterior. El texto de cada una está en `runtime/benchopt.h`.

| Versión | Suma | Viaje trazado (ms) |
|---|---|---|
| 0 | nada | 4498 |
| 1 | sueños de 1 ms y negro sin tope | 2781 |
| 2 | los hilos del core2 al core3 en el negro | 2439 |
| 3 | fundido de 200 ms | sin traza propia: el fundido no cuenta |
| 4 | sin fichas en el negro | 2009 |

Son una traza por versión de `tools/load_trace.py`, el tercer `[load] cost`. Sin intervalo: orientan, y no deciden.

## La medida de la versión 0 frente a la 3

A es `build/savagewind` con `SAVAGEWIND_OPT_ON=load_fast=0`, en un envoltorio de shell. B es el mismo ejecutable con la versión 3. Commit `0163485`, una pasada en caliente por versión.

```
tools/load_measure.py build/54/lf0/savagewind build/savagewind --mode warm --boots 1 --out build/loads/54-lf0-lf3
```

| Carga a control (ms) | A | B |
|---|---|---|
| Continuar | 3823 | 2310 |
| Primera vuelta de viajes | 4167–4628 | 2259–2645 |
| Segunda vuelta de viajes | 4417–4673 | 2354–2678 |

- La diferencia, ~1.9 s por viaje, supera de lejos el ruido de [`medir.md`](medir.md). La medida acaba en una pasada.
- **B actúa**: el log de A dice `[opt] load_fast off`, y B dibuja 610–760 frames por carga, frente a los 250–280 de A con tope.

## Dónde se va lo que queda

Los tramos de la traza de la versión 2, en ms desde el aviso de carga:

- **0–565, la máquina de pasos del juego.** Los pasos 18, 19 y 24 hacen trabajo de CPU: 86, 45 y 136 ms.
- **565–1000, la preparación**: una cadena de hilos, cada uno espera al anterior, y el último espera al hilo principal.
- **1000–1900, la carga del destino**, que espera al hilo de cada frame.
- **1900–2400, la cola**: los últimos hilos de carga esperan a que el hilo principal los despierte, con la GPU ocupada.

Los ~430 ms que gana la versión 4 son esperas de núcleo entre los hilos de los cores 0, 1 y 2.

## El negro sin dibujos

`black_no_draw` salta en el negro los dibujos con profundidad, el mundo viejo. La interfaz 2D de los consejos dibuja sin profundidad, y se queda. A es el commit `d1336ae` con la opción apagada, y B con la opción encendida. Tres recorridos medidos en caliente por versión, en `build/loads/negro-v2` (#57).

| Carga a control (ms) | A | B | Diferencia | Intervalo del 95 % |
|---|---|---|---|---|
| Continuar | 2344 | 2172 | -172 | -205 a -139 |
| Primera vuelta | 2579 | 2430 | -149 | -188 a -110 |
| Segunda vuelta | 2566 | 2409 | -157 | -193 a -126 |

- La prueba de viaje pasa con B.
- **B actúa**: su log dice `loading black: N draws skipped` en las 9 cargas de cada recorrido, con unos 160 000 dibujos por negro.
- En una traza del viaje a Rito, la espera a la GPU baja de 216 a 130 ms, y la cola de comandos deja de frenar.

## Ideas descartadas

- **Subir el tope del negro a 2000 fps**: el viaje sube a 2857 ms. Más frames ocupan los núcleos que la carga necesita. 180 fps también es peor: 2516 ms. El negro de las versiones 1 a 4 va sin tope de juego, con el techo de 360 fps. Con `black_no_draw`, un techo de 2000 fps en el negro también es peor: +307 ms en la segunda vuelta (intervalo de +266 a +337), en `build/loads/negro-2000`. Sin los dibujos, un frame todavía ocupa núcleos, y la causa exacta está sin trazar.
- **Correr los hilos de carga sin ficha, sin quitar las fichas al resto**: 2446 ms, lo mismo que el core3.

## Lo que quedó sin medir

- La versión 4 en `load_measure`, y su seguridad: #56.
- El fundido de 200 ms se ve en la traza, y la medida no lo cuenta.
- Los viajes a 30, 90 y 120 fps.
