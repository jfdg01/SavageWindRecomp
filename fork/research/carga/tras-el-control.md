# Los parones tras recuperar el control

El parón del santuario del castillo (Saas Ko'sah) no se reproduce, y su causa queda sin saber. Ni "Cargas en negro", ni la animación del viaje, ni el primer viaje a la zona lo causan por sí solos (#49, #50).

## El parón visto

Una partida a mano a 120 fps, con la animación entera y "Cargas en negro". En el primer viaje al castillo, los 5 s tras recuperar el control tienen 9 frames de más de 33 ms, y el peor es de 66.2 ms. Las fogatas se encienden tarde, según el dueño. Ningún frame espera a un pipeline, y el registro no tiene ahí una pérdida del foco.

## Los intentos

Doce viajes con el juego oculto, cada uno el primero al castillo en su arranque: 120 fps, 2560x1440, unos 450 MB leídos. Ninguno tiene un frame de más de 33 ms en los 5 s tras el control.

| "Cargas en negro" | Animación | Link al llegar | Viajes | Frame más lento (ms) |
|---|---|---|---|---|
| no | entera | quieto | 2 | 14.9 |
| no | acortada | quieto | 2 | 14.0 |
| sí | entera | quieto | 3 | 13.3 |
| sí | entera | anda | 1 | 13.2 |
| no | acortada | anda | 1 | 13.2 |
| sí | entera | escudo (ZL) y anda | 1 | 12.8 |
| no | acortada | escudo (ZL) y anda | 1 | 12.9 |
| no | entera | escudo (ZL) y anda | 1 | 12.0 |

La cámara de llegada mira al santuario, y las fogatas quedan detrás: ZL la gira. En las capturas, las fogatas arden en la primera imagen que las enseña, alrededor de medio segundo después de ZL.

El dueño repite el viaje a mano, con la ventana visible y la traza en marcha, y tampoco ve el parón.

Los registros están en `build/fogatas`.

## Lo que parece un parón del juego y no lo es

- **La ventana pierde el foco:** un frame de 63 a 71 ms, cuatro veces de cuatro en la partida a mano. El registro escribe `[window] focus lost` unos 0.1 s antes.
- **`swctl shot`:** cada captura para el juego unos 490 ms a 2560x1440. Un viaje con capturas no sirve para medir frames.

## Sin medir

- El primer viaje al castillo con la ventana visible, el sonido y el ratón, más de una vez.
- Un retraso de las fogatas de menos de medio segundo.
