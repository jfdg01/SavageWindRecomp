# La carga

Lo comprobado sobre la carga a control, para no medirlo dos veces. Los términos están en `fork/GLOSSARY.md`. Lee solo el archivo de tu pregunta:

- [`fases.md`](fases.md): en qué se va el tiempo de un viaje y de Continuar, y qué hace cada hilo en la pantalla de carga, y cuánto cuesta la carga en negro.
- [`tope-de-fps.md`](tope-de-fps.md): por qué los fps cambian la carga a control, y qué pasa en `nvn-queue` y la GPU sin tope.
- [`lecturas.md`](lecturas.md): el disco, Yaz0 y los archivos leídos dos veces.
- [`recortes.md`](recortes.md): cuánto baja un viaje cada versión de `load_fast`, qué queda y qué se descartó.
- [`tras-el-control.md`](tras-el-control.md): los parones justo después de una carga, y cuáles no son del juego.
- [`gpu-integrada.md`](gpu-integrada.md): cuánto tarda un viaje en un portátil con Windows, el tope de fps en el negro y el coste de Defender.
- [`medir.md`](medir.md): cuánto ruido tiene la medida, qué engaña y qué variables deja libres.

## Las condiciones de los datos

Salvo que un dato diga otra cosa: Linux, RTX 3090 (driver 595.112.07), versión 1.9.0, los ajustes de `tools/load_measure.ini` (tope de 60 fps, vsync apagado), la partida de prueba `c9b4ee31…` y la carga en caliente.

Un intervalo es del 95 %. Una sola traza no lleva intervalo: sus números orientan, y no deciden. Las carpetas de `build/` están en la máquina de medida, fuera de git.
