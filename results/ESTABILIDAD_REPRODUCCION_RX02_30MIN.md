# Estabilidad del modo continuo RX-02 por reproducción

El ensayo observa el tablero y el proceso continuo en Ubuntu con los datos de ajuste de F01 y B01-REC01. El alcance es la estabilidad del software. La eficacia del detector y la continuidad del hardware quedan fuera de esta prueba.

## Resultados del ensayo R1

El tablero estuvo en observación **1.800,009 s**, desde el 23 de noviembre de 2026 a las 02:36:37,926 UTC hasta el envío de SIGTERM. Se completaron **14 ciclos y 57 ventanas válidas**. La última ventana estaba recibiendo y sus 22 filas quedaron registradas con `no_decision` y motivo `interrupted`. Los T0/T1 y las decisiones LLTF52 y RSSI se repitieron exactamente para cada ID de ventana.

| Medición | Resultado |
| --- | --- |
| Sondas de la página | 61 de 61 con HTTP 200 · máximo 20,19 ms |
| Flujo SSE | 8.747 eventos en una conexión · 57 predicciones retiradas en el DOM simulado |
| Tiempo de CPU del tablero | 39,61 s acumulados · 2,19 % de un núcleo en promedio · máximo por intervalo de 4,50 % |
| RSS | 33.488 KiB al inicio · 74.576 KiB de mediana · 74.588 KiB de pico y al final |
| Hilos y descriptores en las muestras | 3 hilos tras el arranque · 6 descriptores durante todo el ensayo |
| Tamaño del JSONL | 377 a 84.376 bytes · 118 entradas · crecimiento medio de 2.800 bytes/min |
| Parada | SIGTERM · salida 0 en 315 ms · `stopped/stop_requested` en JSONL y SSE · cierre SSE `done` |

El RSS subió en los primeros ciclos. Desde el minuto 9:30 hasta el envío de SIGTERM se mantuvo entre 74.564 y 74.588 KiB, una variación de 24 KiB en 42 muestras. No se observó crecimiento sostenido tras ese tramo inicial. El resumen de errores quedó vacío. El registro HTTP contiene solo accesos 200 y el registro de diagnóstico de Node quedó vacío.

Se comprobaron los SHA-256 de 36 archivos de B01 antes y después, incluido el modelo congelado `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. UART permaneció cerrado y B03 quedó sin consultar. El ensayo usó Ubuntu 26.04.1 LTS, Linux 7.0.0-43-generic, Python 3.14.4 y Node 22.20.0. El tablero corresponde al commit `5bcaf39`.

[Resumen JSON](local/operacion-continua-rx02/estabilidad-replay-r1-30min/resumen.json) · [Muestras de proceso](local/operacion-continua-rx02/estabilidad-replay-r1-30min/muestras.jsonl) · [Traza SSE](local/operacion-continua-rx02/estabilidad-replay-r1-30min/estados-sse.jsonl) · [JSONL del tablero](local/operacion-continua-rx02/estabilidad-replay-r1-30min.jsonl) · [Configuración y argumentos](local/operacion-continua-rx02/estabilidad-replay-r1-30min/configuracion.json)

## Reproducción del ensayo

Este fue el comando ejecutado desde la raíz del repositorio.

```bash
.venv/bin/python -B tools/ensayar_estabilidad_replay_rx02.py \
  --name estabilidad-replay-r1-30min --duration-s 1800 --sample-s 30
```

Para repetirlo, usar un nombre de salida nuevo, por ejemplo `estabilidad-replay-r2-30min`. El SHA-256 del script observador es `94905e451d2412ad07a251fca998ac0652e73bbd858d7b45e13d77ddce9f62c4`.

El observador inicia `tools/panel_dispositivos.py --continuo-ajuste` en un puerto efímero de localhost. Desde que el tablero publica su URL mide 1.800 s con reloj monotónico y después envía SIGTERM al proceso que inició. Mantiene una conexión SSE durante todo el recorrido y hace un GET de la página cada 30 s, con la última sonda justo antes de la señal. Las transiciones SSE se entregan al módulo JavaScript real del tablero en un DOM simulado de Node para comprobar que la predicción solo aparece en estado `valid` y se borra al salir de él.

Cada muestra guarda RSS, pico RSS, tiempo de CPU acumulado del proceso del tablero, uso de CPU por intervalo como porcentaje de un núcleo, tamaño del JSONL en bytes, hilos, descriptores y respuesta HTTP. Los datos de CPU y memoria se leen en `/proc`. El proceso de medición y el verificador de interfaz quedan fuera de esas métricas.

El directorio de resultados queda bajo `results/local/operacion-continua-rx02/`. Las métricas, la traza SSE, el registro del tablero y los registros de diagnóstico quedan identificados como reproducción. Los archivos locales permanecen fuera del dataset experimental.
