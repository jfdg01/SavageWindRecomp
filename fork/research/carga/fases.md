# En qué se va el tiempo de un viaje y de Continuar

- **Un viaje rápido a 60 fps tarda unos 2.6 s con `load_fast` 3, y 4.5 s sin recortes**: [`recortes.md`](recortes.md).
- **La espera al sonido del mundo viejo está quitada**, y la pantalla negra sube de golpe. Con la espera, un viaje tarda unos 8.9 s.
- **Continuar a 60 fps tarda unos 5.5 s, y volver de la muerte unos 3.1 s.** Las dos cargas saltan el fundido a la partida, que dura 1 s o más: [El fundido de Continuar y de la muerte](#el-fundido-de-continuar-y-de-la-muerte).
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

| Carga a control a 60 fps | A (ms) | B (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7943 | 7461 | -482 | -512 a -446 |
| Primera vuelta | 8368 | 5575 | -2794 | -2847 a -2740 |
| Segunda vuelta | 8944 | 5533 | -3411 | -3517 a -3305 |

El veredicto del script es "mejor". El log confirma que B apagó el bit en las 27 cargas, y A en ninguna.

**Sin tope no hay intervalo**: la medida se cortó con un arranque de A y dos de B. Son medias, en `build/loads/silencio-sin-tope`. B apagó el bit en las 18 cargas.

| Carga a control sin tope | A (ms) | B (ms) |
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

| Carga a control a 60 fps | A (ms) | B (ms) |
|---|---|---|
| Continuar | 7951 | 6484 |
| Seis viajes | 7673–9336 | 4219–5401 |
| El viaje a Rito del vídeo, con ventana | 8635 | 4368 |
| Muerte | 4309 | 4238 |
| Entrada a un santuario | 18386 | 17053 |

- **La muerte no gana nada**, y el santuario gana ~1.3 s de pantalla de carga. El resto del santuario son sus animaciones: ~14 s fuera de la pantalla de carga.
- **La prueba de viaje pasa con B.** Datos en `build/loads/sin-espera-prueba`.
- **La música del origen no se queda.** En la grabación de B el sonido cae a silencio en cada carga, y vuelve en el destino.

## El fundido de Continuar y de la muerte

El segundo entre la pantalla de carga y el control es el fundido de la pantalla negra (`0x4e`). `Demo025_0` lo espera antes de dar el control. El juego lanza ese evento en Continuar y al volver de la muerte.

A es el commit `56fbd20`. B es el mismo con `respawn_fade_skip` de `runtime/hle/framepace.c`. Una pasada por versión a 60 fps, sin intervalo, con un script de una sola vez: un arranque con Continuar y dos viajes, y otro con una muerte por caída. Datos en `build/loads/continuar-fundido` (#32).

| A 60 fps | A (ms) | B (ms) |
|---|---|---|
| Continuar, del fin de la pantalla de carga al control (`after_ms`) | 1000 | 33 |
| Continuar, carga a control | 6489 | 5516 |
| Muerte, del fin de la pantalla de carga al control (`after_ms`) | 1292 | 33 |
| Muerte, carga a control | 4376 | 3068 |
| Primer viaje, carga a control | 4632 | 4602 |
| Segundo viaje, carga a control | 4281 | 4225 |

- **El animador de la bajada es otro que el de la subida.** Cuelga de `+0x68` del layout, y el de la subida de `+0x60`.
- **La velocidad se escribe solo mientras no vale 0.** El juego la pone a 0 al llegar al final. Una escritura en cada frame quita el negro, pero la pantalla sigue ~1 s en "bajando" y `after_ms` no cambia.
- **El juego repone la velocidad en cada fundido.** El fundido del viaje siguiente dura lo mismo, ~1 s.
- **El mundo está completo en el primer frame sin negro**, en Continuar y tras la muerte. La luz de la hierba cambia entre arranques, con A y con B: son sombras de nubes.

Sin medir: otros fps, y cargar una partida desde el menú de pausa.

## La carga en negro

- **Con `black_loads` a 1, cada fundido dura 200 ms, de entrada y de salida, a 30, 60 y 120 fps.** Vale para Continuar, el viaje y la muerte. Lo dice la línea `[load] black fades` del log.
- **El ajuste a 1 cuesta unos 215 ms por viaje**, el fundido de entrada. Continuar cuesta unos 350 ms.
- **Con el ajuste a 0, el commit `31a2782` no cambia la carga a control.**

### Los fundidos

`build/savagewind` del commit `ed326a9` con la línea del log, y `black_loads` a 1. Un arranque por fps con un script de una sola vez: Continuar, dos viajes con `travel` (Kakariko y Rito) y una muerte con `kill`. A 120 fps, tres arranques. Datos en `build/fades/fps-*` (#48).

| fps | Entrada (ms) | Salida (ms) |
|---|---|---|
| 30 | 200 en las 4 cargas | 200 en las 4 cargas |
| 60 | 200 en las 4 cargas | 200 en las 4 cargas |
| 120 | 200 en las 12 cargas | 200 en 9, 192 en 2, 214 en 1 |

- El margen es un frame: 33 ms a 30 fps, 17 a 60 y 8 a 120.
- El 214 sale en un Continuar, y los otros dos arranques dan 200. Es un frame largo, y no el fundido.

### El ajuste a 0 y a 1

`tools/load_measure.py --mode warm --boots 1`, un arranque por versión, sin intervalo. RTX 3090, driver 595.112.07.

- **A 0 contra 0:** A es `60eba82` y B es `31a2782`, los dos con el ajuste a 0. Datos en `build/loads/negro-a0-b0`.
- **0 contra 1:** el mismo `build/savagewind` de `ed326a9`. B pasa por un envoltorio que escribe `black_loads = 1` en su ini. La prueba de viaje pasa con B. Datos en `build/loads/negro-0-contra-1`.

| Media por carga | A 0 (ms) | B 0 (ms) | Ajuste a 0 (ms) | Ajuste a 1 (ms) |
|---|---|---|---|---|
| Continuar | 3797 | 3660 | 2170 | 2516 |
| Primera vuelta | 4656 | 4617 | 2411 | 2631 |
| Segunda vuelta | 4553 | 4585 | 2396 | 2608 |

- A 0 contra 0 difiere en +32 ms en la segunda vuelta, dentro del ruido de [`medir.md`](medir.md).
- Las dos medidas no se comparan entre sí: `ed326a9` lleva `load_fast` y `black_no_draw`.

Sin medir: el ajuste a 1 fuera de 1.9.0, donde el spinner conserva su espera de 0.87 s.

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
