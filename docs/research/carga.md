# La carga: lo que sabemos

Lo comprobado sobre la espera total, para no medirlo dos veces. Los términos están en `GLOSSARY.md`. Cada hallazgo enlaza su informe, con los datos y el método.

Los números salen de Linux, una RTX 3090 (driver 595.112.07), la versión 1.9.0 y los ajustes de `tools/load_measure.ini`. Salvo que se diga otra cosa, son de la carga en caliente con tope de 60 fps. Una sola traza no lleva intervalo: sus números orientan, y no deciden.

## A dónde se va el tiempo

- **Un viaje rápido tarda unos 8.9 s, y casi todo es pantalla de carga.** En frío tarda unos 9.5 s. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/10#issuecomment-7841679032))
- **La primera mitad de la pantalla de carga no carga nada.** En el viaje a Rito, el juego dibuja el mundo viejo detrás de la pantalla durante unos 4.6 s de 8.7, con ~5000 draws por frame. Los hilos de carga esperan parados. La carga del destino dura después 2–2.5 s, con tope y sin él. Es el objetivo más grande. Qué cierra esa fase no se sabe: #17. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7845194167))
- **Durante la mitad de la pantalla de carga ningún hilo trabaja**, y la GPU está casi parada. La carga espera algo que no es CPU ni GPU. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7847181141))
- **El disco y Yaz0 no son el cuello de botella en caliente.** Entre todos los hilos suman menos de 0.11 s de la pantalla de carga. (el mismo informe)
- **A 60 fps, `nvn-queue` no frena la pantalla de carga.** Trabaja 2.4 s, y pasa 6.2 s sin comandos que traducir. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/19#issuecomment-7865772691))

## Los fps cambian la espera total

| Espera total | 30 fps | 60 fps | Sin tope (~200 fps) |
|---|---|---|---|
| Viaje, segunda vuelta | 9.4 s | 8.9 s | 17.4 s |
| Continuar | 12.0 s | 7.2–7.5 s | 4.6 s |

([30 fps](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7845065568), [sin tope](https://github.com/jfdg01/SavageWindRecomp/issues/3#issuecomment-7843579265))

- **Sin tope, el tiempo de más del viaje es trabajo de frames.** Cae entero en la fase del mundo viejo: `nvn-queue` traduce 8 s más de comandos. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7847181141))
- **Sin tope, el hilo principal espera a `nvn-queue` más que a la GPU.** En la pantalla de carga, `guest-101` espera 4.2 s a la cola de comandos y 1.4 s a la GPU. A 60 fps las dos esperas suman menos de 0.1 s. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/19#issuecomment-7865772691))
- **Los MB subidos a la GPU crecen con los frames, y no con la carga**: ~1.1 MB por frame, del anillo de `vk_transient`. ([lectura del código](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7844563146))
- **Hipótesis: Continuar avanza un paso por frame.** Los tres topes encajan, pero el código que cuenta frames está sin localizar: #15.
- **Sin medir:** 90 o 120 fps solo durante la pantalla de carga.

## Ideas descartadas

- **Quitar las fichas de núcleo** (`SAVAGEWIND_CORES=0`) no arregla el viaje sin tope: +8550 ms, contra +8524 con fichas. Su efecto a 60 fps está sin medir en una sola comparación. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7844478398))
- **Bajar el tope a 30 fps** durante la carga la alarga. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/15#issuecomment-7845065568))
- **El streaming de otra zona** no explica los MB de más de Zora: son texturas de la propia carga, leídas enteras dos veces. La espera no cambia. Quién pide la segunda lectura: #23. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/13#issuecomment-7858649934))

## Lo que engaña al medir

- **Decide con la segunda vuelta de los viajes.** Con 5 arranques y `--mode both` (unos 52 min) detecta una mejora de unos 100 ms. Continuar tiene un ruido de ±400–550 ms, y no decide. ([informe](https://github.com/jfdg01/SavageWindRecomp/issues/10#issuecomment-7841679032))
- **Dos medidas distintas no se comparan entre sí.** El mismo caso cambia de una a otra: compara A y B dentro de una medida.
- **Un salto de 30–60 MB en `disk_mb` con la misma espera** es casi siempre una textura leída dos veces. `SAVAGEWIND_LOAD_FILES=1` lo muestra.
- **`travel` vale por un viaje desde el mapa**: con la caché igual, lee los mismos MB. `goto`, `tp` y `teleport` no pasan por la pantalla de carga. ([prueba](https://github.com/jfdg01/SavageWindRecomp/issues/9#issuecomment-7840093123))
- **En Linux, el muestreador de la traza guarda solo la hoja de la pila.** Una espera del runtime sin zona propia sale como "en el sistema", sin causa.
- **Una espera que empieza antes de la captura sale sin causa**, también con zona propia: #26.
- **`analisis.txt` no muestra el grabador ni `present`.** El muestreador no toma muestras de esos hilos. La zona del grabador sale en `informe.txt`.

## Variables que la medida deja libres

`tools/load_measure.py` y su ini fijan el resto. Una medida que depende de una de estas lo dice en su informe. Cuáles pasan a controladas: #14.

- La hora del día y el tiempo del mundo, que cambian lo que se carga en el destino.
- El governor, el turbo y la temperatura de la CPU.
- El reloj y la temperatura de la GPU, y el compositor.
- La RAM libre: con poca, una carga caliente se vuelve medio fría.
- Otra lectura o escritura en el SSD, que cuenta sobre todo en frío.
- El foco y la visibilidad de la ventana, con un efecto sin medir.
- El dispositivo de audio: el juego decodifica el audio también con el volumen a 0.
- El coste de los contadores y del log dentro de la carga, sin medir.
