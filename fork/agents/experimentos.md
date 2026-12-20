# Los experimentos

Un experimento responde a la pregunta de una issue. La issue lleva la pregunta y el plan. Los resultados viven en `fork/research/`, con sus datos: un comentario de una issue cerrada no lo encuentra nadie.

- **El cuerpo lleva las hipótesis y el plan.** Cada hipótesis va con los datos que la apoyan. Cada experimento del plan dice qué resultado confirma o descarta cada hipótesis, antes de correrlo.
- **A y B difieren en una sola cosa.** Una diferencia que `tools/load_measure.py` no expresa, como una variable de entorno o una opción solo en B, va en un envoltorio de shell de una sola vez en `build/`, fuera de git. El envoltorio se borra tras escribir los datos.
- **La medida empieza corta, y crece solo con la duda.** Empieza con una pasada por versión. Si la diferencia supera con claridad el ruido de `fork/research/carga/medir.md`, la medida acaba ahí. Más arranques, el modo en frío o la medida sin tope (`--set frame_rate=0`) entran solo cuando su resultado puede cambiar la decisión. Antes de lanzarlos, di qué decisión cambia y cuántos minutos cuesta.
- **Cada experimento acaba en `fork/research/`**, en el mismo turno y como Show. La issue recibe un comentario de una línea, con la conclusión y el enlace al archivo. El archivo lleva:
  - la conclusión en una o dos frases, arriba, con las demás del archivo;
  - qué es A y qué es B: el ejecutable, las opciones y las variables de entorno;
  - el comando, la GPU y el driver, y la carpeta de datos en `build/`;
  - los números, con su intervalo del 95 % y el veredicto del script si hay más de una pasada;
  - las hipótesis, aparte y marcadas sin comprobar;
  - lo que quedó sin medir. Abre una issue solo si puede cambiar una decisión.
- **Un experimento se poda al escribir su resultado.** En su carpeta de `build/` quedan los CSV, los logs, los ajustes y los análisis. Las capturas, los vídeos, las partidas y las copias del juego se borran: una medida se puede lanzar otra vez. Una traza se guarda, con su ejecutable, solo si un archivo de `fork/research/` la cita. Una traza sin cita se borra al cerrar la issue que la usa.
- **Una comprobación confirma que el cambio de B actuó.** Un dato del log o de `loads.csv` lo demuestra, como `core_wait` a 0 sin fichas de núcleo.
- **Un análisis de traza que no responde a la pregunta de su issue abre una issue `pendiente`.** La issue nombra la zona o el número que faltó, con la traza que lo mostró.
- **Una mejora de `tools/load_analysis.py` se corre otra vez sobre las trazas que citan los archivos de `fork/research/carga/`**, guardadas en `build/traces/`. Una conclusión que cambia se corrige en su archivo.

## Cómo se ordena `fork/research/`

Un agente carga solo lo que su tarea necesita, como en un código bien partido en módulos.

- **Un resultado entra en el archivo que ya trata su tema**, junto a los experimentos relacionados. Un archivo cubre un tema, y no un experimento ni una issue.
- **Un archivo se parte cuando una tarea típica carga mucho que no usa**, como 100 líneas para usar 20. Pasa a ser una carpeta con su nombre, con un archivo por tema y un `README.md` que dice qué pregunta responde cada uno. Un archivo de la carpeta que crece se parte igual.
- **Los temas salen del contenido.** El nombre del archivo dice qué hay dentro, como `lecturas.md`. Dos archivos que siempre se leen juntos van en la misma carpeta, y se juntan en uno solo cuando los dos son pequeños.
- **Un dato vive en un solo archivo**, y los demás lo enlazan.
- **Una idea descartada entra también**: evita que otro agente la pruebe otra vez.
- **Una hipótesis va marcada**, y sale cuando un experimento la confirma o la descarta.
- **Un hallazgo que un experimento nuevo contradice se sustituye.**
- **Una variable que cambia el tiempo de carga** y que la medida no controla entra en `fork/research/carga/medir.md`.
