# En qué se va el tiempo de un viaje

- **Un viaje rápido tarda unos 8.9 s, y casi todo es pantalla de carga.** En frío tarda unos 9.5 s. Los datos están en [`medir.md`](medir.md#el-ruido).
- **La primera mitad de la pantalla de carga no carga nada.** El juego dibuja el mundo viejo detrás de la pantalla, con ~5000 draws por frame, y los hilos de carga esperan parados. Es el objetivo más grande. Qué cierra esa fase no se sabe: #17.
- **La carga del destino dura 2–2.5 s**, con tope y sin él.
- **Durante la mitad de la pantalla de carga ningún hilo trabaja**, y la GPU está casi parada. La carga espera algo que no es CPU ni GPU.
- **A 60 fps, `nvn-queue` no frena la pantalla de carga.** La mayor parte del tiempo no tiene comandos que traducir.

## Hipótesis sin comprobar

- Algo del juego espera a que acabe la fase del mundo viejo. Candidatos: la descarga del mundo viejo, que libera recursos tras las vallas de la GPU, o un fundido o una demo medidos en frames o en tiempo.
- El hilo principal señala, al final de esa fase, el objeto de kernel que despierta a los hilos de carga.
- Saltarse el dibujo del mundo viejo ahorra CPU y GPU. No está claro que acorte la espera.

## La línea de tiempo

Viaje a Rito tras un viaje a Kakariko, una traza por caso. `tools/load_trace.py build/savagewind`, y otra vez con `--set frame_rate=0`. Datos en `build/traces/tope-60` y `build/traces/sin-tope` (#15).

| Momento | 60 fps | Sin tope |
|---|---|---|
| La pantalla de carga sube | 0 s | 0 s |
| El mundo viejo deja de dibujarse | ~4.6 s | ~11.5 s |
| El juego crea los hilos de carga (`CreateThread` 151–154) | 6.1 s | sin dato |
| `Demo005_1`, la llegada | 6.3 s | 12.9 s |
| La pantalla de carga baja | 8.7 s | 14.9 s |

La espera más larga de los hilos de carga es de 4.7 s a 60 fps y de 11.7 s sin tope.

## Los hilos en la pantalla de carga

Viaje a Rito, una traza por caso, con `tools/load_analysis.py`. Las filas sin marca salen de `build/traces/fases-60` y `fases-sin-tope` (#15). Las filas con * salen de `build/traces/zonas-60` y `zonas-sin-tope` (#19).

| | 60 fps (ms) | Sin tope (ms) |
|---|---|---|
| Duración | 8553 | 14474 |
| Ningún hilo trabaja | 4282 | 1889 |
| El hilo que presenta espera el ritmo de frames | 8193 | 2678 |
| Espera de ficha de núcleo, todos los hilos | 3229 | 5317 |
| Disco y Yaz0, todos los hilos | 71 | 110 |
| `nvn-queue` trabaja * | 2394 | 9712 |
| `nvn-queue` sin trabajo * | 6178 | 3991 |
| El hilo principal (`guest-101`) espera a la cola de comandos * | 0 | 4178 |
| El hilo principal espera a la GPU * | 65 | 1423 |

La GPU trabaja el 12 % del tiempo en que ningún hilo trabaja, a 60 fps.

**Sin explicar:** los hilos del juego pasan 45 s-hilo a 60 fps y 89 sin tope en esperas sin causa. Hipótesis: una parte son esperas que empiezan antes de la captura, #26.
