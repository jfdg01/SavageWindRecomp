# La carga en un portátil con GPU integrada

- **El freno de un viaje en caliente es la CPU, y no el disco.** El portátil tarda 4.7 s y la RTX 3090 tarda 2.0 s, con el mismo recorrido y los mismos ajustes. La GPU es el segundo freno.
- **La CPU del portátil va por debajo de su reloj base durante el viaje.** Va a 2.0-2.6 GHz con una base de 3.2 GHz. Los viajes con traza, con el reloj a unos 3.6 GHz, tardan 0.9 s menos (#71).
- **Un tope de 120 fps en el negro baja el viaje en caliente de 6.1 s a 3.4 s.** El tope es la opción `black_fps`. En la RTX 3090 un tope de 180 fps no ayuda: [`recortes.md`](recortes.md).
- **Windows Defender añade unos 5 ms a la primera apertura de cada archivo.** Una exclusión de la carpeta lo quita. Con `extracted/` como enlace a otra carpeta, la exclusión cubre también la carpeta real.

Las condiciones: Windows 11, Ryzen 7 170 con Radeon 680M (driver 26.11.2) y 16 GB, versión 1.9.0, `frame_rate = 30`, vsync apagado, ventana visible y una partida distinta de la de prueba. Las secciones del tope y de Defender salen de una sola sesión.

## El mismo viaje en el portátil y en la 3090

Las dos máquinas corren `201c057` con la misma partida, el mismo ini y `load_fast` 3, a cuatro santuarios ya visitados. El portátil lleva el tope de 120 fps en el negro. Los datos están en `build/traces/teleport/`: `carmen.log`, `3090/` y las trazas en `a/`.

| | Portátil | 3090 |
|---|---|---|
| Carga a control, sin traza y sin tope en la 3090 (ms) | 4701 (12 viajes) | 1988 (8 viajes) |
| Carga a control, con el tope de 120 fps en las dos (ms) | 4701 (12 viajes) | 2603 (8 viajes) |
| CPU del hilo principal, sin tope en la 3090 (ms) | 1568-2044 | 543-751 |
| Disco, sumado entre todos los hilos (ms) | 156-305 | 14-22 |

Las trazas parten la pantalla de carga así, con un viaje por santuario y máquina:

| | Portátil | 3090 |
|---|---|---|
| Pantalla de carga (ms) | 3289-3984 | 1613-2157 |
| Un solo hilo trabaja (ms) | 945-1303 | 505-833 |
| Ningún hilo trabaja (ms) | 798-939 | 295-355 |
| Ningún hilo trabaja y la GPU sí (ms) | 415-573 | 87-130 |
| GPU ocupada | 62-66 % | 36-39 % |

- **El reparto se parece, y el portátil lo recorre más despacio.** El hilo principal gasta unas 3 veces más CPU, y pocos hilos trabajan a la vez en las dos máquinas.
- **El tope del negro explica una parte de la diferencia.** Añade 615 ms en la 3090, así que con el mismo tope el portátil tarda 1.8 veces más, y no 2.4. En el portátil quitar el tope empeora el viaje.
- **El primer viaje a un santuario tras arrancar lee más disco.** Suma entre 732 y 1028 ms de disco entre todos los hilos, y el viaje tarda entre 0.7 y 1.6 s más que en la segunda vuelta.

**Hipótesis, sin comprobar: Windows baja el reloj porque los hilos trabajan a ráfagas.** Los cuatro viajes con traza tardan 3758 ms de media, menos que los viajes sin traza. En dos de ellos `[perf]` marca 3.6 GHz y 40 W. En los viajes sin traza marca casi siempre 28-36 W, a unos 52 °C, así que ni la temperatura ni la potencia parecen el límite. Son pocas muestras, y ninguna prueba cambia solo el reloj.

## El tope de fps en el negro

A y B son el mismo ejecutable (`1cbe24e`), en el mismo arranque. Cambia solo `opt black_fps`, con `tools/swctl.py`. Cada vuelta hace `travel` a cuatro santuarios ya visitados, con los topes en el orden 0, 60, 120, 180, 120, 60, 0. Los datos están en `build/traces/carmen/rama/run.log`, en la línea `[load] cost`.

| Tope | Viajes | Carga a control (ms) | CPU del hilo principal (ms) | Frames |
|---|---|---|---|---|
| Sin tope | 8 | 6067 ± 722 | 4062 | 1739 |
| 60 fps | 8 | 4208 ± 176 | 895 | 241 |
| 120 fps | 8 | 3445 ± 284 | 1082 | 344 |
| 180 fps | 4 | 3544 ± 816 | 1498 | 496 |

El intervalo incluye la diferencia entre santuarios. Los frames confirman que el tope actúa. Con la traza en marcha, la media es 4480 ms sin tope y 3299 ms con 120 fps, con 4 viajes por caso.

**Hipótesis, sin comprobar: los frames de más gastan la energía que comparten la CPU y la GPU.** El reloj bajo con potencia de sobra, en la sección anterior, no la apoya. En las líneas `[perf]` del negro, la CPU va a unos 2.0 GHz sin tope y a 2.7 GHz con 120 fps, y la GPU baja de 2200 a unos 500 MHz. Son 8 muestras sin tope y 4 con 120 fps.

## Defender

La prueba crea archivos nuevos y mide su primera apertura, con 300 archivos por grupo y 15 s de espera tras cambiar la exclusión: 5.21 ms sin ella, y entre 0.37 y 0.43 ms con ella.

Con la exclusión, cinco viajes a santuarios nuevos tardan entre 5.5 y 7.6 s. Sin ella, otros santuarios tardaron entre 8.3 y 12.7 s. Los destinos son distintos, así que el ahorro de un viaje queda sin medir. Continuar no mejora: 12.8 s con la exclusión y 12.3 s sin ella, con un arranque por caso.

## Sin medir

- El viaje con el reloj de la CPU alto y sin traza (#71).
- El tope en Continuar y en un viaje en frío.
- Otra GPU integrada, y el portátil con batería.
- El mismo viaje en frío con la exclusión y sin ella.
