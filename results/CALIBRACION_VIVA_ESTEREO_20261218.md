# Calibración estéreo y estabilidad de zona · 18 de diciembre de 2026

En 342 ventanas de sesiones reservadas, el ensamble acertó 286 frente a 283 de la CNN anterior. Tras el suavizado, la zona activa cambió 5 veces frente a 10 y acertó 283 ventanas frente a 294. El deterioro se concentró en P3 y P4. Las etiquetas son constantes dentro de cada sesión, por lo que esta prueba mide fluctuaciones y carece de transiciones reales cronometradas.

## Comparación por sesión

| Métrica | Servicio anterior | Anterior con el mismo 80 % de ajuste | Ensamble |
|---|---:|---:|---:|
| Exactitud por ventana | 82,75 % | 79,82 % | 83,63 % |
| F1 VACIO | 0,7385 | 0,8108 | 0,8732 |
| F1 P1 | 0,8511 | 0,8605 | 0,9213 |
| F1 P2 | 0,9402 | 0,9217 | 0,9217 |
| F1 P3 | 0,7619 | 0,5714 | 0,6087 |
| F1 P4 | 0,8333 | 0,7595 | 0,7771 |
| Macro-F1 | 0,8250 | 0,7848 | 0,8204 |
| Exactitud de zona activa suavizada | 85,96 % | 82,46 % | 82,75 % |
| Macro-F1 suavizado | 0,8565 | 0,8120 | 0,8090 |
| Cambios dentro de sesión | 10 | 5 | 5 |
| P95 de procesamiento local | 4,17 ms | 4,28 ms | 4,60 ms |

La referencia es la copia local previa del servicio sobre `22092ce`, incluidas las opciones de un minuto y acumulación. SHA-256 del archivo previo `5414f82a16ceeb5913ed697c3409b18986175fbbe09b3140d3c299595bb1b16a`. El servicio anterior aprovechaba todas las ventanas disponibles de entrenamiento. El control de la columna central limita ese mismo algoritmo a las ventanas que recibe el optimizador nuevo.

Se usaron los dos pliegues de `exp_b_joint_5classes.folds` del [benchmark](BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json). Cada una de las 11 sesiones físicas aportó predicciones de prueba una vez, con sesiones disjuntas para entrenar en cada pliegue. Se tomaron las secuencias de `ht_256.inside.jsonl` por receptor y sus tramas en la base R2 de solo lectura, excluyendo las 12 tramas de frontera que SQLite también marca como interiores. Para cada RX se aplicó el extractor del servicio en orden, con su propio reloj, ocho pares int8 y ventanas de 16 tramas iniciadas cada 96 tramas desde la primera. Se emparejaron por orden hasta la última ventana común. La cadencia de muestreo de la evaluación difiere de la actualización normal del tablero.

P95 por rango más próximo sobre 342 tiempos de reloj monotónico. Cada medida incluye decodificación y validación de 32 tramas ya recibidas, extracción, inferencia, suavizado, construcción del estado y escritura SQLite temporal. Quedan fuera la adquisición, el intervalo entre emisiones, el transporte MQTT y el navegador. Los dos JSON completos ocuparon 46 308 y 37 412 bytes. Los modelos de evaluación se guardaron en un directorio temporal.

## Validación temporal interna

Se reservaron las últimas ventanas de cada zona, con corte en el entero inferior de 0,8 × N. En los dos pliegues se ajustaron 145 y 121 ventanas antes del balanceo y se reservaron 41 y 35. El servicio anterior se volvió a entrenar con ese mismo subconjunto inicial para medirlo en las mismas 76 ventanas. La validación interna comparte grabaciones con el ajuste y orienta la selección del modelo.

| Métrica interna | Anterior con 80 % | Ensamble |
|---|---:|---:|
| Exactitud | 70/76 (92,11 %) | 71/76 (93,42 %) |
| F1 VACIO, P1 y P2, cada una | 1,0000 | 1,0000 |
| F1 P3 | 0,7273 | 0,7826 |
| F1 P4 | 0,8235 | 0,8485 |

Se ejecutaron 26 épocas con tasa inicial 0,022, lotes de 16 y máximo de 90 ventanas por zona. Adam conserva los momentos y el paso entre épocas y la tasa sigue un coseno hasta el 5 % inicial. La normalización y el balanceo de la CNN emplean el tramo de ajuste. El bosque de 65 árboles aprende en paralelo sobre ese tramo con estadísticas por par, RSSI y diferencias ordenadas RX-01 menos RX-02. La exactitud interna elige conjuntamente época y peso del bosque entre 0,30, 0,50 y 0,70. La menor pérdida de entropía cruzada resuelve empates. Se seleccionaron las épocas 17 y 11 y pesos 0,50 y 0,70. Con un receptor se aplica la CNN.

La histéresis requiere dos votos consecutivos con ventaja de al menos 0,10 en la probabilidad suavizada sobre la zona activa. Se reinició el estado al cambiar de sesión. Se exploraron variantes del bosque y de la selección con estas grabaciones. La comparación es de desarrollo y requiere corroboración en otros días y con cambios reales de zona.

## Uso y verificación

Al terminar cada pasada completa se guardan las ventanas numéricas por zona mediante reemplazo atómico en `results/local/calibracion_viva_dataset.json`. El modo replay predeterminado usa `calibracion_replay_dataset.json`. El tablero permite **Cargar muestras guardadas** y después **Recalibrar CNN ahora**. El borrado total elimina las muestras locales. El JSON del modelo contiene los pesos, el bosque y las métricas. Las ventanas se conservan exclusivamente en el dataset local.

Python 3.14.4, 18 pruebas aprobadas en 10,814 s, incluidas REST, SSE, SQLite, Mosquitto local, continuidad de Adam, recarga, histéresis y asimetría. Se verificó la sintaxis JavaScript de ambas vistas. Evaluación por reproducción, sin acceder a UART. SHA-256 de SQLite R2 antes y después `b7bdcbcdfd219f8544dae8df0106bbe3df5237a0162d2bb142953b0da9505a70`.

```sh
python3 -m unittest tests/test_servicio_tiempo_real_csi.py tests/test_oe3_rest_mqtt_cap3.py tests/test_hito_fisico_20261215.py tests/test_benchmark_cap3_rf_mcnemar.py -v
```
