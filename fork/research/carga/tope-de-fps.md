# Los fps cambian la espera total

Los datos son de un ejecutable con [la espera al sonido](fases.md#la-espera-al-sonido), quitada en el viaje actual.

| Espera total | 30 fps | 60 fps | Sin tope (~200 fps) |
|---|---|---|---|
| Viaje, segunda vuelta | 9.4 s | 8.9 s | 17.4 s |
| Continuar | 12.0 s | 7.2–7.5 s | 4.6 s |

- **Para un viaje, 60 fps está cerca del mínimo.** Bajar el tope a 30 fps durante la carga la alarga: idea descartada.
- **Sin tope, el viaje tarda más porque la música del mundo viejo tarda más en apagarse.** El tiempo de más cae mientras el juego aún dibuja el mundo viejo, y sin esa espera el viaje baja de ~18 s a ~4.7 s. Los datos están en [`fases.md`](fases.md#la-espera-al-sonido). Los frames de más son una consecuencia: cada uno cuesta lo mismo, y hay 6.6 veces más.
- **Sin tope, el hilo principal espera a `nvn-queue` más que a la GPU**: 4.2 s a la cola de comandos y 1.4 s a la GPU en la pantalla de carga. A 60 fps las dos suman menos de 0.1 s. La tabla está en [`fases.md`](fases.md#los-hilos-en-la-pantalla-de-carga).
- **Los MB subidos a la GPU crecen con los frames, y no con la carga**: ~1.1 MB por frame, del anillo de `vk_transient` (`runtime/nvn/vulkan/exec.c`).
- **Quitar las fichas de núcleo** (`SAVAGEWIND_CORES=0`) no arregla el viaje sin tope: idea descartada.

## Hipótesis sin comprobar

- Continuar avanza un paso por frame. Los tres topes encajan, pero el código que cuenta frames está sin localizar: #15.

## Sin medir

- 90 o 120 fps solo durante la pantalla de carga.
- El efecto de las fichas de núcleo a 60 fps, en una sola comparación. Dos medidas distintas dan 8384 ms sin fichas y 8923 con fichas.

## Las medidas

Cada una usa `tools/load_measure.py --mode warm --boots 3` con el mismo ejecutable en A y B. A lleva el tope de 60 fps.

**Sin tope** (B con `frame_rate = 0`). Datos en `build/loads/tope-fps` (#3).

| Espera total | 60 fps (ms) | Sin tope (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7248 | 4621 | -2627 | -2665 a -2579 |
| Primera vuelta | 8305 | 14702 | +6398 | +6018 a +6673 |
| Segunda vuelta | 8923 | 17447 | +8524 | +7791 a +9128 |

**30 fps** (B con `frame_rate = 30`). Datos en `build/loads/tope-30` (#15).

| Espera total | 60 fps (ms) | 30 fps (ms) | Diferencia (ms) | Intervalo |
|---|---|---|---|---|
| Continuar | 7500 | 11967 | +4467 | +3714 a +4900 |
| Primera vuelta | 8329 | 9333 | +1004 | +883 a +1129 |
| Segunda vuelta | 8941 | 9350 | +409 | +295 a +563 |

**Sin fichas de núcleo** (A y B con `SAVAGEWIND_CORES=0`, B además con `frame_rate = 0`). `core_wait` vale 0 en las 54 cargas. Datos en `build/loads/sin-fichas` (#15).

| Espera total | 60 fps (ms) | Sin tope (ms) | Diferencia (ms) | Intervalo |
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
