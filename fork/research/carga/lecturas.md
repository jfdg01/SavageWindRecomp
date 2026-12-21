# El disco y Yaz0

- **El disco y Yaz0 no son el cuello de botella en caliente.** Entre todos los hilos suman menos de 0.11 s de la pantalla de carga. La tabla está en [`fases.md`](fases.md#los-hilos-en-la-pantalla-de-carga).
- **El juego lee a veces un `Tex.sbfres` entero dos veces en la misma carga.** La carga a control no cambia. Si encuentras una lectura doble en otra situación, reabre #23 con el caso: allí está el plan para buscar la causa.
- **El streaming de otra zona no explica los MB de más de Zora**: idea descartada. Son los mismos archivos que lee toda carga de Zora, dentro de la pantalla de carga.
- **Un salto de 30–60 MB en `disk_mb` con la misma espera** es casi siempre una textura leída dos veces. `SAVAGEWIND_LOAD_FILES=1` lo muestra.

## Hipótesis sin comprobar

- Dos peticiones del mismo recurso de textura se cruzan, y las lecturas rápidas en caliente abren esa ventana.

## La medida de Zora

El mismo ejecutable en A y B, con `SAVAGEWIND_LOAD_FILES=1`. `tools/load_measure.py --boots 5`, en caliente y en frío. Datos en `build/loads/zora-files` (#13).

En las 180 cargas, la suma de los archivos difiere de `disk_mb` en 0.10 MB como mucho. Una carga normal de Zora lee 278–287 MB, de ~845 archivos. Las 20 cargas en frío son normales, y 5 de las 20 en caliente leen de más:

| MB leídos | Archivo leído dos veces | MB de más |
|---|---|---|
| 317.2, 317.8 y 321.8 | `Model/TwnObj_Village_Zora_A.Tex.sbfres` | 38.05 |
| 327.9 | el mismo, y `Model/TwnObj_Village_Hateno_A.Tex.sbfres` | 38.05 y 10.85 |
| 294.0 | `Model/FldObj_AncientLake_A.Tex.sbfres` | 13.1 |

No pasa solo en Zora: en Gerudo, `TwnObj_SmallOasis_A.Tex.sbfres` (+15.6 MB) se lee dos veces en una carga en frío, y texturas pequeñas como `UMii_Hylia_Face.Tex.sbfres` (0.3 MB) en muchas en caliente. La de Zora es el archivo más grande del recorrido, y la única que supera el aviso del 3 % de MB.

Una lectura doble añade ~50 ms a `yaz0_ms_sum`: 234 ms frente a 180, por ejemplo.
