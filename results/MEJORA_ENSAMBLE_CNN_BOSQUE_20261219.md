# Mejora del ensamble CNN y bosque estéreo · 19 de diciembre de 2026

**Decisión.** Se integra el reajuste completo con el peso global elegido antes de reajustar (AR). En las 342 ventanas de R2 acertó 304 frente a 286, y tras el suavizado acertó 306 frente a 283. Los cambios dentro de sesiones de etiqueta constante fueron cinco en ambos casos. La mejora de F1 en P3 fue de 0,6087 a 0,8333 y en P4 de 0,7771 a 0,8794. P1 bajó de 0,9213 a 0,9061. P2 mantuvo 0,9217.

Antes de evaluar fijamos como requisitos mejorar simultáneamente Macro-F1 por ventana, exactitud suavizada y F1 por ventana de P3 y P4, con hasta cinco cambios, P95 local inferior a 50 ms y artefacto inferior a 5 000 000 bytes. AR fue la única variante que cumplió todos. AER obtuvo un Macro-F1 de 0,8883, con seis cambios y menor exactitud suavizada que AR. La inferencia del ganador tardó 3,979 ms en el percentil 95 y el procesamiento local 4,731 ms.

## Evidencia por pliegue en cuatro zonas

| Pliegue | Prueba | Método | Macro-F1 | F1 P3 | F1 P4 | Exactitud suavizada |
|---|---:|---|---:|---:|---:|---:|
| 1 | 156 | A | 0,7455 | 0,0606 | 0,6667 | 79,49 % |
| 1 | 156 | AR | 0,9072 | 0,7200 | 0,8158 | 90,38 % |
| 2 | 186 | A | 0,8675 | 0,9153 | 0,9375 | 85,48 % |
| 2 | 186 | AR | 0,8755 | 0,9310 | 0,9538 | 88,71 % |

La mayor recuperación corresponde a P3 en el primer pliegue. El Macro-F1 de la salida suavizada agrupada pasó de 0,8090 a 0,8928. Las sesiones tienen etiqueta constante y permiten contar falsas transiciones. La respuesta ante desplazamientos reales sigue pendiente de medición.

## Cómo leer la ablación

La primera letra define la selección de época y la fusión. La E añade características y la R reajusta ambos modelos desde cero. Los sufijos pueden combinarse.

- **A** reproduce el servicio de `c172c6c` sobre la distribución de zonas de `b1d30be`. Escoge por exactitud y desempata por pérdida. Usa la CNN y un peso global del bosque entre 0,30, 0,50 y 0,70.
- **S** selecciona primero por menor entropía cruzada y desempata por mayor exactitud.
- **T** aplica temperatura independiente a cada modelo antes de seleccionar la mezcla y la época por pérdida.
- **C** añade a T una mezcla por clase regularizada hacia el peso global y renormalizada. Se trata de la variante de stacking ligero con pesos por clase.
- **B** y **D** son ocho controles adicionales para aislar el efecto de la calibración. Se fijan época y peso global de A para la misma configuración de características. B ajusta las temperaturas y D añade la ponderación por clase.
- **E** amplía las 102 características originales a 131. Las diferencias ordenadas RX-01 menos RX-02 de amplitud por par ya estaban incluidas. Se agregan la media de los cambios absolutos consecutivos de amplitud por par y de RSSI por receptor, la varianza entre pares promediada en el tiempo y la fracción de energía de RX-01 por par y global. Con energía conjunta nula se codifica una fracción nula. Son estadísticas de pares crudos.
- **R** reinicia los pesos y Adam, ajusta la normalización con el total disponible del pliegue de entrenamiento, balancea solo la CNN y reentrena el bosque. Se conserva el prefijo del coseno original hasta la época seleccionada y se congelan los parámetros de fusión.

Para T, C, B y D se minimizó por modelo la pérdida interna entre temperaturas 0,5, 0,75, 1, 1,25, 1,5, 2 y 3. Se elevó cada probabilidad de clase, con suelo de 10⁻⁶, a 1/T y se normalizó sobre las clases del plano. Para los pesos por clase se sumó al logit del peso global la suma de logaritmos del cociente de probabilidades bosque/CNN de la clase verdadera dividida por su soporte más cuatro. Se aplicó sigmoide, límite de 0,15 a 0,85 y normalización de la mezcla final. Se fijaron todos los parámetros con la reserva interna, antes de consultar las predicciones externas.

## Cuatro zonas · 11 sesiones, cinco clases

Las métricas de clase y Macro-F1 corresponden a la salida por ventana. Suav. es la exactitud de la zona activa con histéresis. El agregado se calcula sobre todas las predicciones de prueba concatenadas. Cada KB equivale a 1 000 bytes y se muestra el mayor JSON de los dos pliegues.

| Variante | Exact. % | Macro-F1 | VACIO | P1 | P2 | P3 | P4 | Suav. % | Cambios | P95 inf. ms | P95 local ms | KB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 83,63 | 0,8204 | 0,8732 | 0,9213 | 0,9217 | 0,6087 | 0,7771 | 82,75 | 5 | 3,974 | 4,697 | 46,308 |
| **AR** | **88,89** | **0,8865** | **0,8921** | **0,9061** | **0,9217** | **0,8333** | **0,8794** | **89,47** | **5** | **3,979** | **4,731** | **50,017** |
| AE | 82,75 | 0,8129 | 0,8794 | 0,9011 | 0,8929 | 0,6170 | 0,7742 | 84,50 | 3 | 4,140 | 4,879 | 46,156 |
| AER | 89,18 | 0,8883 | 0,8794 | 0,9274 | 0,9217 | 0,8333 | 0,8794 | 88,30 | 6 | 4,718 | 5,623 | 50,896 |
| S | 82,16 | 0,8058 | 0,8611 | 0,9091 | 0,9217 | 0,5806 | 0,7564 | 83,33 | 5 | 3,999 | 4,698 | 46,280 |
| SR | 81,87 | 0,8066 | 0,8493 | 0,8837 | 0,9217 | 0,6042 | 0,7742 | 83,04 | 5 | 4,019 | 4,709 | 49,947 |
| SE | 82,16 | 0,8058 | 0,8611 | 0,9091 | 0,9217 | 0,5806 | 0,7564 | 83,33 | 5 | 4,027 | 4,736 | 46,156 |
| SER | 81,58 | 0,8027 | 0,8493 | 0,8837 | 0,9217 | 0,5895 | 0,7692 | 82,16 | 7 | 4,050 | 4,767 | 50,896 |
| T | 82,46 | 0,8098 | 0,8611 | 0,9091 | 0,9217 | 0,5957 | 0,7613 | 83,92 | 4 | 3,994 | 4,707 | 46,308 |
| TR | 81,58 | 0,8009 | 0,8493 | 0,8902 | 0,9138 | 0,5870 | 0,7643 | 82,16 | 6 | 4,020 | 4,747 | 49,989 |
| TE | 82,16 | 0,8069 | 0,8611 | 0,9040 | 0,9123 | 0,5957 | 0,7613 | 83,92 | 4 | 4,127 | 4,859 | 46,191 |
| TER | 81,87 | 0,8034 | 0,8552 | 0,8966 | 0,9138 | 0,5870 | 0,7643 | 82,46 | 6 | 4,093 | 4,813 | 50,945 |
| C | 82,46 | 0,8098 | 0,8611 | 0,9091 | 0,9217 | 0,5957 | 0,7613 | 83,92 | 4 | 4,056 | 4,787 | 46,444 |
| CR | 81,58 | 0,8009 | 0,8493 | 0,8902 | 0,9138 | 0,5870 | 0,7643 | 82,16 | 6 | 3,980 | 4,650 | 50,135 |
| CE | 82,16 | 0,8069 | 0,8611 | 0,9040 | 0,9123 | 0,5957 | 0,7613 | 83,92 | 4 | 4,106 | 4,819 | 46,322 |
| CER | 81,87 | 0,8034 | 0,8552 | 0,8966 | 0,9138 | 0,5870 | 0,7643 | 82,46 | 6 | 4,091 | 4,795 | 51,086 |
| B | 83,33 | 0,8161 | 0,8857 | 0,9171 | 0,9123 | 0,5934 | 0,7722 | 83,63 | 7 | 3,969 | 4,700 | 46,333 |
| BR | 87,13 | 0,8622 | 0,8921 | 0,9290 | 0,9217 | 0,7327 | 0,8356 | 88,89 | 7 | 3,943 | 4,632 | 49,973 |
| BE | 80,70 | 0,7903 | 0,8986 | 0,8783 | 0,8519 | 0,5745 | 0,7484 | 83,92 | 6 | 4,920 | 5,741 | 46,180 |
| BER | 86,55 | 0,8556 | 0,9118 | 0,9239 | 0,9217 | 0,7071 | 0,8133 | 88,89 | 7 | 4,982 | 5,753 | 50,920 |
| D | 83,33 | 0,8162 | 0,8857 | 0,9222 | 0,9217 | 0,5870 | 0,7643 | 83,63 | 7 | 3,934 | 4,668 | 46,441 |
| DR | 84,80 | 0,8328 | 0,8921 | 0,9290 | 0,9217 | 0,6316 | 0,7895 | 83,92 | 6 | 3,951 | 4,666 | 50,081 |
| DE | 80,70 | 0,7903 | 0,8986 | 0,8783 | 0,8519 | 0,5745 | 0,7484 | 83,92 | 6 | 4,003 | 4,726 | 46,289 |
| DER | 84,50 | 0,8286 | 0,9118 | 0,9239 | 0,9217 | 0,6087 | 0,7771 | 83,92 | 6 | 4,341 | 5,367 | 51,029 |

## Tres zonas · comprobación temporal complementaria

El JSON tiene 170 ventanas distintas por clase, cuatro clases y ningún identificador de sesión. Se reservaron las últimas 34 de cada clase como prueba temporal (136 en total). Las 136 primeras por clase formaron el conjunto de desarrollo de 544. Se usaron 288 para ajuste interno y 72 para selección tras el límite de 90 por clase. Las variantes R usaron las 544 para el ajuste final. Se reinició el suavizador al cambiar de bloque de clase. Los cambios se cuentan dentro de esos bloques. Esta prueba únicamente informa sobre la misma secuencia temporal con las etiquetas del plano de tres zonas.

| Variante | Exact. % | Macro-F1 | VACIO | P1 | P2 | P3 | Suav. % | Cambios | P95 inf. ms | P95 local ms | KB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 3,909 | 4,133 | 39,356 |
| **AR** | **100,00** | **1,0000** | **1,0000** | **1,0000** | **1,0000** | **1,0000** | **100,00** | **0** | **3,904** | **4,112** | **48,539** |
| AE | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 6,911 | 7,524 | 41,592 |
| AER | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,354 | 4,776 | 49,567 |
| S | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 3,969 | 4,234 | 39,389 |
| SR | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,004 | 4,243 | 48,529 |
| SE | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 4,123 | 4,352 | 41,637 |
| SER | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,121 | 4,356 | 49,612 |
| T | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 100,00 | 0 | 4,011 | 4,241 | 39,480 |
| TR | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,029 | 4,263 | 48,620 |
| TE | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 4,075 | 4,301 | 41,757 |
| TER | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,107 | 4,366 | 49,732 |
| C | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 3,950 | 4,188 | 39,583 |
| CR | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 3,901 | 4,137 | 48,723 |
| CE | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 4,073 | 4,300 | 41,851 |
| CER | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,805 | 5,120 | 49,826 |
| B | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 100,00 | 0 | 3,883 | 4,142 | 39,382 |
| BR | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 3,879 | 4,112 | 48,495 |
| BE | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 5,060 | 5,414 | 41,616 |
| BER | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,179 | 4,440 | 49,591 |
| D | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 3,895 | 4,166 | 39,470 |
| DR | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 3,940 | 4,228 | 48,583 |
| DE | 97,79 | 0,9779 | 1,0000 | 1,0000 | 0,9577 | 0,9538 | 98,53 | 2 | 4,009 | 4,245 | 41,708 |
| DER | 100,00 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 1,0000 | 100,00 | 0 | 4,553 | 4,853 | 49,683 |

AR acertó las 136 ventanas reservadas frente a 133 de A. Con suavizado, A acertó 134. En una ejecución aparte se comprobó la recarga de un artefacto de 54 635 bytes reajustado con las 680 ventanas, con época 20 y peso del bosque 0,30. Esa ejecución se excluye de las métricas de prueba. El conjunto de 680 y el modelo de uso habitual siguieron en sus rutas originales. Todos los modelos de evaluación se crearon en almacenamiento temporal.

## Protocolo y límites

- Se usaron las particiones exactas de `exp_b_joint_5classes.folds` en [el benchmark de R2](BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json). Se comprobó la disyunción de sesiones por pliegue y una única aparición de cada sesión en prueba. La normalización, el balanceo, el ajuste de temperaturas, la selección y el reajuste excluyeron las sesiones externas. Los dos pliegues se emplearon para comparar métodos. Esta estimación de desarrollo requiere replicación en nuevas sesiones y días para evaluar generalización.
- Se reprodujo el [muestreo del 18 de diciembre](CALIBRACION_VIVA_ESTEREO_20261218.md) con la lista estricta `ht_256.inside.jsonl` de cada RX, excluyendo las 12 tramas de frontera. Se comprobaron geometría, estado, validez y perfil de cada trama. Se usaron 16 tramas cada 96, ocho pares int8 crudos, reloj propio y emparejamiento por orden hasta la última ventana común. La prueba de tres zonas parte de las características almacenadas. Se trabajó sin interpolar, sin decodificar subportadoras y sin acceder a dispositivos físicos.
- Configuración común de 26 épocas, semilla 20261218 de CNN y bosque, 65 árboles, semilla 2026 de barajado, Adam por lotes de 16 y coseno desde 0,022 hasta el 5 % de esa tasa. Se guardaron temporalmente las épocas para reutilizar cálculos idénticos. El corte temporal interno por clase usa el entero inferior de 0,8 × N, con hasta 90 ventanas por clase para la selección. Los tamaños de ajuste y selección fueron 145/41 y 121/35. AR reajustó con 186 y 156 ventanas en las épocas 17 y 11 y pesos de bosque 0,50 y 0,70, respectivamente.
- Se comprobó la equivalencia exacta del código integrado con AR en pesos de CNN, normalización, clases, árboles y peso de fusión en los dos pliegues y en la reserva temporal de tres zonas. Los JSON finales de R2 ocuparon 50 017 y 39 679 bytes. La regla para evitar épocas con pérdida alta prioriza candidatos con pérdida de hasta ln(2), equivalente a una media geométrica de probabilidad verdadera de al menos 0,5. En ese grupo se elige por exactitud y luego por pérdida. Si todos superan el umbral, gana la menor pérdida. La regla se verificó con una prueba sintética y conservó las épocas de AR en los datos reales. La mejora observada se atribuye al reajuste.
- Se usó EMA con alfa 0,45, margen 0,10 y dos votos consecutivos. P95 por rango más próximo, con `perf_counter_ns`. La columna de inferencia mide la predicción de ambos modelos y la fusión. El tiempo local incluye la preparación de la ventana, el suavizado, el estado y SQLite temporal. En R2 incluye además decodificación y validación de 32 tramas ya recibidas. Excluye la espera de señal, el transporte y el navegador. Los tiempos proceden de ejecuciones locales y fluctúan con la carga. Para A y AR se midió la ruta final del servicio. El resto corresponde a implementaciones experimentales temporales con su propia serialización.
- La implementación mantiene el formato v1 y la predicción CNN con un receptor. Al recalibrar, `training_windows` y `validation_windows` describen la selección interna, `refit_windows` indica la cantidad usada al reajustar. El coste adicional de entrenamiento ocurre durante la calibración. Las rutas REST, SSE, MQTT y SQLite de agregados conservan la privacidad de las ventanas.

## Verificación

Python 3.14.4, biblioteca estándar. Se aprobaron las 22 pruebas en 12,653 s, con los servicios de prueba en localhost. El control de stacking del conjunto de pruebas coincidió exactamente con la implementación experimental en 956 comparaciones de probabilidades (dos conjuntos de características por cada una de las 342 y 136 ventanas). Los hashes de entrada antes y después fueron idénticos.

| Entrada | SHA-256 |
|---|---|
| SQLite de las 11 sesiones | `b7bdcbcdfd219f8544dae8df0106bbe3df5237a0162d2bb142953b0da9505a70` |
| Dataset vivo de tres zonas | `426bc7b0765a05ea3e6f9bdb182683ee921ff74b846156e97ce1fb73765af36c` |

```sh
python3 -m unittest tests/test_servicio_tiempo_real_csi.py tests/test_oe3_rest_mqtt_cap3.py tests/test_hito_fisico_20261215.py tests/test_benchmark_cap3_rf_mcnemar.py -v
```
