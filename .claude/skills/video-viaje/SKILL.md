---
name: video-viaje
description: Graba en vídeo el viaje rápido de una o varias versiones del juego, lado a lado, con un reloj en milisegundos que para cuando Link tiene el control. Úsala cuando el dueño pide un vídeo de un viaje, de una carga o de una comparación entre versiones.
---

# El vídeo de un viaje

`tools/travel_video.py` arranca cada ejecutable con la partida de medida, viaja una vez para calentar, y graba el segundo viaje. El montaje pone los clips lado a lado. Cada reloj empieza con la orden `travel` y para en el primer `state` sin pantalla de carga ni evento, el mismo control que mide `load_cost.c`.

```
. build/env.sh && tools/venv/bin/python tools/travel_video.py --out build/video/<nombre> A=build/savagewind B=build/negro-B.sh
```

- Antes de grabar, comprueba que no corre una medida ni un juego del dueño: el vídeo usa el puerto 7790, la pantalla y la GPU. Un `savagewind` con `SAVAGEWIND_MEASURE` en `/proc/<pid>/environ` es de una medida, y uno sin ella es del dueño.
- La ventana se graba visible y en primer plano: avisa al dueño si está delante de la 3090.
- Una opción de benchopt va en un envoltorio como `build/negro-B.sh`, porque `load_measure` borra las variables `SAVAGEWIND_*`.
- Link levanta el escudo con ZL desde la orden `travel`: el escudo en el vídeo es la prueba visible del control. La salida dice cuándo gira la cámara, o `nunca`.
- Manda cada vídeo al dueño en cuanto el montaje acaba, sin esperar a que lo pida: `build/video/<nombre>/viaje.mp4` con `SendUserFile` y `status: proactive`. El pie lleva el tiempo de control de cada clip.
