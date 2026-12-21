# Los fps cambian la carga a control

Los datos son de un ejecutable con [la espera al sonido](fases.md#la-espera-al-sonido), quitada en el viaje actual.

| Carga a control | 30 fps | 60 fps | Sin tope (~200 fps) |
|---|---|---|---|
| Viaje, segunda vuelta | 9.4 s | 8.9 s | 17.4 s |
| Continuar | 12.0 s | 7.2–7.5 s | 4.6 s |

- **Calcular los colores del agua en un frame quita 1.8 s de Continuar a 60 fps y 3.3 s a 30 fps.** El juego original hace un paso por frame, y la pantalla de carga lo espera. Los viajes no cambian. Los datos están en [Los colores del agua en un frame](#los-colores-del-agua-en-un-frame).
- **Continuar sigue más lento a 30 fps**: 6.3 s, y 3.7 s a 60 fps.
- **Para un viaje, 60 fps está cerca del mínimo.** Bajar el tope a 30 fps durante la carga la alarga: idea descartada.
- **Sin tope, el viaje tarda más porque la música del mundo viejo tarda más en apagarse.** El tiempo de más cae mientras el juego aún dibuja el mundo viejo, y sin esa espera el viaje baja de ~18 s a ~4.7 s. Los datos están en [`fases.md`](fases.md#la-espera-al-sonido). Los frames de más son una consecuencia: cada uno cuesta lo mismo, y hay 6.6 veces más.
- **Sin tope, el hilo principal espera a `nvn-queue` más que a la GPU**: 4.2 s a la cola de comandos y 1.4 s a la GPU en la pantalla de carga. A 60 fps las dos suman menos de 0.1 s. La tabla está en [`fases.md`](fases.md#los-hilos-en-la-pantalla-de-carga).
- **Los MB subidos a la GPU crecen con los frames, y no con la carga**: ~1.1 MB por frame, del anillo de `vk_transient` (`runtime/nvn/vulkan/exec.c`).
- **Quitar las fichas de núcleo** (`SAVAGEWIND_CORES=0`) no arregla el viaje sin tope: idea descartada.

## El trabajo por etapas de Continuar

La pantalla de carga espera a la vez a dos cosas. Las direcciones son de la versión 1.9.0.

- **Un mínimo de 30–39 frames**, que comprueba `7001282a20`. El límite cambia de un arranque a otro.
- **La marca de que la escena está lista**, que lee `700148e1e0`. La ponen dos trabajos que avanza `700147c9dc`, con un paso de cada uno por frame: `700147d2b4` gasta 178 pasos y `700147d590` gasta 114. Son los mismos a 30 fps, a 60 fps y sin tope. Un paso lee el resultado anterior de la GPU y lanza el dibujo siguiente, y el paso que va detrás solo espera un frame.

Los trabajos empiezan antes de esa espera. Sin tope acaban antes de que empiece, y solo queda el mínimo. A 30 y a 60 fps, unos 130 pasos caen dentro de ella.

**La prueba causal.** A y B son el mismo ejecutable de diagnóstico, sobre `724c75f`, con un gancho en `700147c9dc`. B (`RE15_SKIP=1`) da los dos trabajos por acabados en la primera llamada, y A (`RE15_SKIP=0`) no toca nada. El log de B muestra `[re-skip] mode 1, done 0/0`: el gancho actúa antes de que acabe ninguno. Son 3 arranques por caso en caliente, con un script de una sola vez sobre `tools/load_measure.py`. Datos en `build/loads/continuar-causal` (#15). El intervalo es el de la t de Student sobre las diferencias por arranque.

| Pantalla de carga | A (ms) | B (ms) | Diferencia (ms) | Intervalo | Frames de menos |
|---|---|---|---|---|---|
| 60 fps | 5242 | 3473 | -1769 | -1788 a -1750 | 107 |
| 30 fps | 8654 | 5221 | -3433 | -3520 a -3346 | 103 |

El ahorro es el doble a 30 fps, con los mismos frames: el juego cuenta frames, y no tiempo. B no es un cambio válido, porque deja sin calcular los colores del agua.

**El paso de tiempo del juego no influye.** Con 60 fps y `SAVAGEWIND_DEBUG_FIXED_STEP=30`, la pantalla de carga dura 5238 ms, y sin esa variable 5197 ms, en una pasada. La diferencia cabe en el ruido. Datos en `build/loads/continuar-1` (#15).

## Los colores del agua en un frame

Los dos trabajos calculan el color de cada material de agua: `700147d2b4` hace 88 y `700147d590` hace 56. Cada color es un dibujo de 1x1 y su lectura. Ningún dibujo usa el resultado de otro.

**Las tablas son iguales byte a byte.** Son 3 arranques por caso a 30 fps y 3 a 60 fps, con un ejecutable de diagnóstico y un script de una sola vez sobre `tools/load_measure.py`. A (`WC_ORIG=1`) usa el método del juego, y B lanza todos los dibujos en un frame. Los 12 arranques dan las mismas dos tablas. A 60 fps, B acaba los dos trabajos en 3 frames, y A en unos 290. La GPU es una RTX 3090 con el driver 595.112.07. Datos en `build/loads/p33/tablas` (#33). El intervalo es el de la t de Student sobre las diferencias por arranque.

| Continuar, carga a control | A (ms) | B (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| 60 fps | 5507 | 3734 | -1773 | -2097 a -1448 |
| 30 fps | 9590 | 6279 | -3311 | -3439 a -3183 |

**La medida de carga lo confirma.** A es el ejecutable sin el cambio y B el que lo lleva, con `tools/load_measure.py A B --mode warm --boots 1` a 60 fps. B pasa la prueba de viaje. Datos en `build/loads/p33/ab2` (#33).

| Carga a control | A (ms) | B (ms) |
|---|---|---|
| Continuar | 5519 | 3600 |
| Viaje, segunda vuelta, media de 4 | 4564 | 4547 |

## Sin medir

- El agua de cerca, en pantalla: las capturas no la tienen en primer plano. La prueba es la igualdad de las tablas.
- Los colores del agua en un frame con otra GPU u otro driver.
- Los otros ~215 frames de Continuar a 30 fps y ~280 a 60 fps, que B no quita.
- 90 o 120 fps solo durante la pantalla de carga.
- El efecto de las fichas de núcleo a 60 fps, en una sola comparación. Dos medidas distintas dan 8384 ms sin fichas y 8923 con fichas.

## Las medidas

Cada una usa `tools/load_measure.py --mode warm --boots 3` con el mismo ejecutable en A y B. A lleva el tope de 60 fps.

**Sin tope** (B con `frame_rate = 0`). Datos en `build/loads/tope-fps` (#3).

| Carga a control | 60 fps (ms) | Sin tope (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7248 | 4621 | -2627 | -2665 a -2579 |
| Primera vuelta | 8305 | 14702 | +6398 | +6018 a +6673 |
| Segunda vuelta | 8923 | 17447 | +8524 | +7791 a +9128 |

**30 fps** (B con `frame_rate = 30`). Datos en `build/loads/tope-30` (#15).

| Carga a control | 60 fps (ms) | 30 fps (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7500 | 11967 | +4467 | +3714 a +4900 |
| Primera vuelta | 8329 | 9333 | +1004 | +883 a +1129 |
| Segunda vuelta | 8941 | 9350 | +409 | +295 a +563 |

**Sin fichas de núcleo** (A y B con `SAVAGEWIND_CORES=0`, B además con `frame_rate = 0`). `core_wait` vale 0 en las 54 cargas. Datos en `build/loads/sin-fichas` (#15).

| Carga a control | 60 fps (ms) | Sin tope (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7064 | 4106 | -2958 | -3738 a -2532 |
| Primera vuelta | 7812 | 13830 | +6018 | +5735 a +6246 |
| Segunda vuelta | 8384 | 16934 | +8550 | +8114 a +8801 |

**Los contadores por carga**, en la segunda vuelta. Las dos primeras columnas son medianas de Kakariko en `tope-fps`. Las dos últimas son medias de todas las zonas en `tope-30`.

| | 60 fps | Sin tope | 60 fps | 30 fps |
|---|---|---|---|---|
| Frames | 537 | 3641 | 535 | 280 |
| MB subidos a la GPU | 679 | 4313 | 609 | 327 |
| Espera a la GPU, todos los hilos (ms) | 77 | 3189 | 156 | 32 |
| CPU del hilo principal (ms) | 1000 | 5200 | 1284 | 688 |
| `core_wait` (ms) | 3500 | 6400 | 3851 | 3254 |

Yaz0 y los MB leídos son iguales a 60 fps y sin tope. El hilo principal gasta 2.4 ms por frame a 60 fps y 2.3 sin tope.

En Continuar, la pantalla de carga dura 5.2 s a 60 fps, 2.9 s sin tope y 8.6 s a 30 fps. La parte anterior a la pantalla pasa de 1.3 s a 60 fps a 2.4 s a 30 fps.
