# Medir la carga

- **Decide con la segunda vuelta de los viajes.** Con 5 arranques y `--mode both` detecta una mejora de unos 100 ms. Continuar tiene un ruido de ±400–550 ms, y no decide.
- **Empieza con `--mode warm --boots 1`.** Con una diferencia cercana al ruido, sube a `--boots 3`. La comparación completa, con `--mode both --boots 5`, va solo cuando 3 arranques dejan la duda.
- **Dos medidas distintas no se comparan entre sí.** El mismo caso cambia de una a otra: compara A y B dentro de una medida.
- **Una diferencia de hasta el 3 % en los MB leídos es ruido.** Un salto mayor en Zora está explicado en [`lecturas.md`](lecturas.md).
- **`travel` vale por un viaje desde el mapa**: con la caché igual, lee los mismos MB. `goto`, `tp` y `teleport` no pasan por la pantalla de carga.
- **Los contadores de la carga no cuestan fps en el juego.**
- **La medida arranca a las 12:00 y con cielo despejado.** Tras el primer viaje, el reloj del juego vuelve a correr (#64). Una carga de noche o con lluvia queda sin medir.
- **Link responde cuando el runtime marca el control.** Con ZL pulsado desde la pantalla de carga, la cámara empieza a girar unos 34 ms después, en 8 de 8 viajes, con una muestra cada 30 ms aproximadamente. Datos en `build/loads/control-103938` (#59).
- **A y B llevan los dos el commit c5d7d1a.** Un ejecutable sin él se queda en el título: su `start_at_continue` no pulsa con la ventana oculta.
- **La máquina queda libre durante la medida**, también de tests y compilaciones.
- **La ventana visible y el dispositivo de audio no tienen un efecto claro en la carga a control.** Un arranque por versión da menos de 100 ms de diferencia media en la segunda vuelta. La medida corre con la ventana oculta.

## Lo que engaña en una traza

- **En Linux, el muestreador guarda solo la hoja de la pila.** Una espera del runtime sin zona propia sale como "en el sistema", sin causa.
- **`sigue esperando` es una espera de kernel que nadie termina dentro de la traza.**
- **Una espera nueva del runtime lleva `SW_WAIT`, y no `SW_ZONE`.** Con `SW_ZONE`, la espera que cruza el inicio o el final de la traza sale sin causa.
- **`analisis.txt` no muestra el grabador ni `present`.** El muestreador no toma muestras de esos hilos. La zona del grabador sale en `informe.txt`.
- **Una traza anterior a la zona `queue wait` suma la espera a la cola de comandos en "GPU".** Los 6401 ms de GPU del hilo principal en `fases-sin-tope` llevan las dos.

## Variables que la medida deja libres

`tools/load_measure.py` y su ini fijan el resto. Una medida que depende de una de estas lo dice en sus datos.

- El turbo, los relojes y las temperaturas de la CPU y la GPU. `loads.csv` los anota en cada carga.
- La RAM libre y el uso ajeno del SSD. `loads.csv` anota en cada carga los MB que salen del disco y los MB de otros procesos, y ninguno descarta el arranque.
- `fstrim`, la limpieza semanal del SSD. Multiplica la espera al disco, y `other_disk_mb` no la ve (#65).
- El compositor y el dispositivo de audio: [La ventana y el dispositivo de audio](#la-ventana-y-el-dispositivo-de-audio).

## El ruido

El mismo ejecutable contra sí mismo (commit 1b29431), con 5 arranques. El veredicto es "no se distingue" en los dos modos. Datos en `build/loads/a-contra-a` (#10).

| Segunda vuelta | A (ms) | B (ms) | Diferencia | Intervalo |
|---|---|---|---|---|
| En caliente | 8910 | 8933 | +23 | -34 a +87 |
| En frío | 9466 | 9459 | -6 | -80 a +55 |

En las 180 cargas, `before + screen + after` suma `total` (#8).

**La medida detecta un retraso conocido.** B espera 300 ms más al bajar la pantalla de carga. Con `--mode warm --boots 3`, el veredicto es "peor". La segunda vuelta da +273 ms, con un intervalo de +231 a +322. Datos en `build/loads/retraso` (#10).

## `travel` contra el mapa

De Ta'loh Naeg a Lakna Rokee, en el mismo arranque (#9):

| Viaje | MB | Lecturas | Espera (ms) |
|---|---|---|---|
| Desde el mapa, primera vez, con la caché fría para ese destino | 49.3 | 224 | 7800 |
| `travel` | 40.8 | 143 | 7750 |
| Desde el mapa, segunda vez | 40.7 | 145 | 7617 |

## El coste de los contadores

`perf_routes.py` a 2560x1440, sin tope, 3 rondas alternas. "Sin" es el mismo código con 37578b0 revertido. La diferencia cabe en el ruido entre rondas. Datos en `build/perf/contadores-con` y `contadores-sin` (#8).

| | Con (fps) | Sin (fps) | 1 % low con | 1 % low sin |
|---|---|---|---|---|
| Kakariko | 175.4 | 171.4 | 130.9 | 128.5 |
| Campo | 213.6 | 207.9 | 157.5 | 151.9 |
| Rito | 108.4 | 107.6 | 88.9 | 88.2 |

**Dentro de la carga, el coste es una hipótesis sin comprobar: unos 10 ms como mucho.** Una carga cuenta entre 64.000 y 106.000 esperas de núcleo, y la estimación supone 100 ns por cada una. La medida necesita los contadores y el log para dar sus tiempos, así que no puede medir una carga sin ellos.

## La ventana y el dispositivo de audio

Dos medidas con `--mode warm --boots 1` (#27). A y B son el mismo `build/savagewind` del commit a6a5bad, y B pasa por un envoltorio que cambia una sola variable de entorno:

- **Ventana:** B corre sin `SAVAGEWIND_HIDDEN`, en X11 con GNOME y una ventana de 1280x720. La ventana de B está en pantalla y con el foco, y la de A está oculta. Datos en `build/loads/ventana-1`.
- **Audio:** B corre con `SDL_AUDIO_DRIVER=dummy`. A abre un flujo de audio en el sistema, y B no abre ninguno. Las dos corren ocultas. Datos en `build/loads/audio-1`.

```
python3 tools/load_measure.py build/savagewind <envoltorio de B> --mode warm --boots 1
```

| Media por carga | A (ms) | B (ms) | Diferencia |
|---|---|---|---|
| Ventana visible, segunda vuelta | 4563 | 4485 | -78 |
| Ventana visible, primera vuelta | 4562 | 4566 | +4 |
| Ventana visible, Continuar | 6480 | 6473 | -7 |
| Audio `dummy`, segunda vuelta | 4541 | 4523 | -18 |
| Audio `dummy`, primera vuelta | 4565 | 4577 | +12 |
| Audio `dummy`, Continuar | 6486 | 6517 | +31 |

La ventana y el flujo de audio se comprobaron en el arranque que prepara la caché de cada versión, con el mismo envoltorio que el arranque medido. Los datos están en `comprobacion.txt`, en cada carpeta.

Un solo arranque no lleva intervalo, y no demuestra un efecto cero. En un viaje suelto de la segunda vuelta, la diferencia va de -170 a +111 ms. Wayland, la pantalla completa y otro dispositivo de audio quedan sin medir.

## El coste de apuntar las esperas

`SW_WAIT` apunta cada espera también sin traza en marcha. `perf_routes.py` a 2560x1440, sin tope, 3 rondas alternas, con el perfilador apagado. "Sin" es 2688ee2, y "con" es 2688ee2 con el cambio de #26. Los fps no bajan en ninguna ruta, y la diferencia de cada una está entre +0.3 % y +2.7 %. Datos en `build/perf/esperas-con` y `esperas-sin` (#26).

| | Con (fps) | Sin (fps) | 1 % low con | 1 % low sin |
|---|---|---|---|---|
| Kakariko | 174.6 | 174.0 | 131.0 | 130.4 |
| Campo | 217.8 | 212.1 | 160.7 | 158.0 |
| Rito | 110.4 | 108.3 | 90.3 | 88.7 |

Windows y un procesador de pocos núcleos quedan sin medir.

## Las esperas sin causa

Un viaje a Rito a 60 fps en `build/traces/esperas-60` (#26). El 0.1 % de las muestras paradas cae en el sistema sin zona, y ninguna muestra queda fuera por falta de hilo. `sigue esperando` suma 103 s-hilo y el audio 19 s-hilo, en toda la traza.
