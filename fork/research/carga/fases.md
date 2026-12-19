# En qué se va el tiempo de un viaje

- **Un viaje rápido a 60 fps tarda unos 5 s.** Son datos de una pasada, en [El viaje sin la espera](#el-viaje-sin-la-espera).
- **La espera al sonido del mundo viejo está quitada**, y la pantalla negra sube de golpe. Con la espera, un viaje tarda unos 8.9 s.
- **La espera a la pantalla negra se queda.** Sin ella se ve cómo el juego desmonta el mundo viejo.
- Las conclusiones de abajo, la línea de tiempo y la tabla de los hilos son de un ejecutable con la espera al sonido.
- **El fundido de la música se alarga con los fps**: 2.2 s a 30 fps, 4.4 s a 60 y 8.8 s a 120. Por eso la fase dura más sin tope.
- **La carga del destino dura 2–2.5 s**, con tope y sin él.
- **Durante la mitad de la pantalla de carga ningún hilo trabaja**, y la GPU está casi parada. La espera más larga es la del sonido.
- **A 60 fps, `nvn-queue` no frena la pantalla de carga.** La mayor parte del tiempo no tiene comandos que traducir.

## Hipótesis sin comprobar

- El fundido de la música aplica dos veces el paso de tiempo: su duración crece como fps / 30. Qué código lo hace está sin localizar.
- El hilo principal señala, al final de esa fase, el objeto de kernel que despierta a los hilos de carga.
- Saltarse el dibujo del mundo viejo ahorra CPU y GPU, y no acorta la fase: la cierra el sonido.

## La espera al sonido

Una máquina de 27 pasos en el hilo principal (`7000c3fce4`, con el paso en `0x7001e11da4`) cambia de mundo. El juego dibuja el mundo viejo durante su paso 4, que espera dos cosas:

- la pantalla negra del juego, detrás de la pantalla de carga, está arriba del todo: ~1 s;
- el gestor de sonido (objeto de `0x7001e95920`) tiene apagado el bit 2 de `+0x238`. `70015516dc` lo enciende al empezar el paso. `7001551048` lo apaga cuando no queda música y callan dos grupos de sonidos.

**Después del paso 4, los hilos de carga tardan ~1.6 s más en nacer**, a 60 fps. Los pasos 5 a 26 desmontan el mundo viejo en ~0.8 s, y otro hilo prepara el escenario nuevo en ~0.75 s antes de crear los hilos.

### La prueba causal

A es el commit `4f5bce2` con un log de diagnóstico. B es el mismo ejecutable con `RE17_CUT=1`, que apaga el bit en cuanto el negro está arriba. `tools/load_measure.py --mode warm --boots 3 A B`. Datos en `build/loads/silencio-60`, y el parche en `build/loads/silencio-diagnostico/diagnostico.patch` (#17).

| Espera total a 60 fps | A (ms) | B (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7943 | 7461 | -482 | -512 a -446 |
| Primera vuelta | 8368 | 5575 | -2794 | -2847 a -2740 |
| Segunda vuelta | 8944 | 5533 | -3411 | -3517 a -3305 |

El veredicto del script es "mejor". El log confirma que B apagó el bit en las 27 cargas, y A en ninguna.

**Sin tope no hay intervalo**: la medida se cortó con un arranque de A y dos de B. Son medias, en `build/loads/silencio-sin-tope`. B apagó el bit en las 18 cargas.

| Espera total sin tope | A (ms) | B (ms) |
|---|---|---|
| Continuar | 5453 | 4965 |
| Primera vuelta | 15020 | 4741 |
| Segunda vuelta | 17973 | 4724 |

### Qué decide la duración

Una ejecución por caso, con 13 viajes a 60 fps y sin tope, y 4 a 30 y a 120 fps. Datos en `build/loads/silencio-diagnostico`.

| Duración del paso 4 | 30 fps | 60 fps | 120 fps | Sin tope |
|---|---|---|---|---|
| Con música al salir | 2.27 s | 4.43 s | 8.82 s | 12.1–16.0 s |
| Sin música: el primer viaje tras Continuar | 1.97 s | 1.98 s | 1.99 s | 1.98 s |
| B, con música o sin ella | sin medir | 1.03 s | sin medir | 1.0–1.2 s |

- **El origen y el destino no cambian la fase.** A 60 fps dura 266 frames en los 12 viajes con música, con cada zona como origen y como destino.
- **La espera a las vallas de la GPU no la cierra**: idea descartada. B no toca la GPU, y la fase acaba con el negro.
- **Un número fijo de frames no la cierra**: idea descartada. Son 68 frames a 30 fps y 1058 a 120.

### El viaje sin la espera

A es el commit `7089742`. B es el mismo con los parches `travel_sound_wait` y `travel_black` de `tools/patches.py`. Una pasada por versión a 60 fps, sin intervalo: orienta, y no decide. La pasada de viajes de A corrió con otra carga en la máquina. Datos en `build/loads/sin-espera`.

| Espera total a 60 fps | A (ms) | B (ms) |
|---|---|---|
| Continuar | 7951 | 6484 |
| Seis viajes | 7673–9336 | 4219–5401 |
| El viaje a Rito del vídeo, con ventana | 8635 | 4368 |
| Muerte | 4309 | 4238 |
| Entrada a un santuario | 18386 | 17053 |

- **La muerte no gana nada**, y el santuario gana ~1.3 s de pantalla de carga. El resto del santuario son sus animaciones: ~14 s fuera de la pantalla de carga.
- **La prueba de viaje pasa con B.** Datos en `build/loads/sin-espera-prueba`.
- **La música del origen no se queda.** En la grabación de B el sonido cae a silencio en cada carga, y vuelve en el destino.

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
| El hilo principal (`hilo-80`) espera a la cola de comandos * | 0 | 4178 |
| El hilo principal espera a la GPU * | 65 | 1423 |

La GPU trabaja el 12 % del tiempo en que ningún hilo trabaja, a 60 fps.

**Sin explicar:** los hilos del juego pasan 45 s-hilo a 60 fps y 89 sin tope en esperas sin causa. Son esperas que cruzan el inicio o el final de la traza, y el audio: en `build/traces/esperas-60`, con esas esperas apuntadas, quedan 0.3 s-hilo sin causa a 60 fps (#26). Sin tope queda sin medir.
