# La carga en un portátil con GPU integrada

- **Un tope de 120 fps en el negro baja el viaje en caliente de 6.1 s a 3.4 s.** El tope es la opción `black_fps`, apagada por defecto. En la RTX 3090 un tope de 180 fps no ayuda: [`recortes.md`](recortes.md).
- **Windows Defender añade unos 5 ms a la primera apertura de cada archivo.** Una exclusión de la carpeta lo quita. Con `extracted/` como enlace a otra carpeta, la exclusión cubre también la carpeta real.

Las condiciones: Windows 11, Ryzen 7 170 con Radeon 680M (driver 26.11.2) y 16 GB, versión 1.9.0, `frame_rate = 30`, vsync apagado, ventana visible y una partida distinta de la de prueba. Todo sale de una sola sesión.

## El tope de fps en el negro

A y B son el mismo ejecutable (`1cbe24e`), en el mismo arranque. Cambia solo `opt black_fps`, con `tools/swctl.py`. Cada vuelta hace `travel` a cuatro santuarios ya visitados, con los topes en el orden 0, 60, 120, 180, 120, 60, 0. Los datos están en `build/traces/carmen/rama/run.log`, en la línea `[load] cost`.

| Tope | Viajes | Carga a control (ms) | CPU del hilo principal (ms) | Frames |
|---|---|---|---|---|
| Sin tope | 8 | 6067 ± 722 | 4062 | 1739 |
| 60 fps | 8 | 4208 ± 176 | 895 | 241 |
| 120 fps | 8 | 3445 ± 284 | 1082 | 344 |
| 180 fps | 4 | 3544 ± 816 | 1498 | 496 |

El intervalo incluye la diferencia entre santuarios. Los frames confirman que el tope actúa. Con la traza en marcha, la media es 4480 ms sin tope y 3299 ms con 120 fps, con 4 viajes por caso.

**Hipótesis, sin comprobar: los frames de más gastan la energía que comparten la CPU y la GPU.** En las líneas `[perf]` del negro, la CPU va a unos 2.0 GHz sin tope y a 2.7 GHz con 120 fps, y la GPU baja de 2200 a unos 500 MHz. Son 8 muestras sin tope y 4 con 120 fps.

## Defender

La prueba crea archivos nuevos y mide su primera apertura, con 300 archivos por grupo y 15 s de espera tras cambiar la exclusión: 5.21 ms sin ella, y entre 0.37 y 0.43 ms con ella.

Con la exclusión, cinco viajes a santuarios nuevos tardan entre 5.5 y 7.6 s. Sin ella, otros santuarios tardaron entre 8.3 y 12.7 s. Los destinos son distintos, así que el ahorro de un viaje queda sin medir. Continuar no mejora: 12.8 s con la exclusión y 12.3 s sin ella, con un arranque por caso.

## Sin medir

- El tope en Continuar y en un viaje en frío.
- Otra GPU integrada, y el portátil con batería.
- El mismo viaje en frío con la exclusión y sin ella.
