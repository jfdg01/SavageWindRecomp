# Los experimentos

Un experimento responde a la pregunta de una issue. La issue es el cuaderno: su cuerpo lleva el plan, y sus comentarios los resultados.

- **El cuerpo lleva las hipótesis y el plan.** Cada hipótesis va con los datos que la apoyan. Cada experimento del plan dice qué resultado confirma o descarta cada hipótesis, antes de correrlo.
- **A y B difieren en una sola cosa.** Una diferencia que `tools/load_measure.py` no expresa, como una variable de entorno o una opción solo en B, va en un envoltorio de shell de una sola vez en `build/`, fuera de git. El envoltorio se borra tras el informe.
- **Una mejora de la carga se mide dos veces.** Con el tope de 60 fps del ini de medida, y otra vez sin tope (`frame_rate = 0`, vsync apagado), con las mismas rutas y repeticiones.
- **Cada experimento deja un comentario `## Informe: <el resultado en una frase>`.** El informe lleva:
  - qué es A y qué es B: el ejecutable, las opciones y las variables de entorno;
  - el comando, la GPU y el driver, y la carpeta de datos en `build/`;
  - los números con su intervalo del 95 %, y el veredicto del script;
  - las hipótesis, aparte y marcadas sin comprobar;
  - lo que quedó sin medir.
- **Una comprobación confirma que el cambio de B actuó.** Un dato del log o de `loads.csv` lo demuestra, como `core_wait` a 0 sin fichas de núcleo.
- **Las variables que cambian el tiempo de carga** están en la issue #14. Una variable nueva que aparece en un experimento entra en esa lista.
- **Un análisis de traza que no responde a la pregunta de su issue abre una issue `pendiente`.** La issue nombra la zona o el número que faltó, con la traza que lo mostró.
- **Una mejora de `tools/load_analysis.py` se corre otra vez sobre las trazas de los informes abiertos**, guardadas en `build/traces/`. Un informe que cambia de conclusión lleva un comentario nuevo.
