# Benchmark offline del modelo congelado RX-02 sobre B01

El benchmark procesa las cuatro ventanas de ajuste, 600 filas CSI en total, de `RX02-PIL-F01` y `RX02-PIL-B01-REC01`. Mide coste computacional en la laptop. Las decisiones solo se cotejan entre ejecuciones para detectar divergencias del recorrido. La estimación de precisión independiente queda fuera de su alcance.

## Resultados

Intel Core i7-1165G7 a 2,80 GHz, 4 núcleos y 8 hilos, con 14,91 GiB de RAM visible. Ubuntu 26.04.1 LTS x86_64, kernel 7.0.0-43-generic y CPython 3.14.4 compilado con GCC 15.2.0.

| Medición para las cuatro ventanas | Unidad | Mínimo | Mediana | Máximo |
| --- | --- | ---: | ---: | ---: |
| Lectura CSI | ms | 1,006 | 1,197 | 1,565 |
| Parseo CSI | ms | 65,849 | 71,941 | 86,091 |
| Lectura y parseo CSI | ms | 66,906 | 73,079 | 87,397 |
| Extracción LLTF52/RSSI | ms | 241,723 | 275,578 | 322,246 |
| Inferencia LLTF52/RSSI | µs | 81,589 | 90,689 | 148,203 |
| Auditoría y resto | s | 3,167 | 3,762 | 4,012 |
| Procesamiento total (pared) | s | 3,502 | 4,117 | 4,422 |
| Procesamiento total (CPU) | s | 3,501 | 4,107 | 4,421 |
| Pico de memoria residente del proceso | KiB | 62 396 | 63 474 | 63 708 |

El mayor pico de memoria residente fue **62,21 MiB**. Cada fila resume las diez mediciones de su etapa. Las latencias por ejecución y los hashes de origen están en el JSON, cuyo SHA-256 es `e88d2b19c7632e105a0fe70f24017fe22530a886337bed74406e46bdc6b9739a`. [Resultados brutos](BENCHMARK_RX02_B01_R1.json)

## Cómo se midió

Se ejecutó un calentamiento seguido de diez mediciones secuenciales, cada una en un proceso Python nuevo. Los SHA-256 se cotejaron antes y después del lote. La caché de archivos del sistema se calentó con lecturas previas y permaneció disponible. Se conserva el tiempo de pared de cada etapa con `perf_counter_ns`, el tiempo total de CPU y el pico de memoria residente del proceso con `getrusage(RUSAGE_SELF).ru_maxrss`. El pico incluye las importaciones y las estructuras de auditoría del proceso. El tiempo total empieza tras importar e instalar las sondas y termina al devolver las predicciones y sus recuentos.

| Etapa | Operaciones incluidas |
| --- | --- |
| Lectura CSI | Carga de los dos logs brutos en memoria dentro de la ruta nativa. |
| Parseo CSI | Selección y hash por offsets de las 600 filas, decodificación, validación CSV/JSON y comprobación de metadatos y formato. |
| Extracción LLTF52/RSSI | Construcción canónica LLTF, magnitud y media por fila, media y varianza poblacional por ventana y media RSSI en dBm. Incluye las comprobaciones del extractor sobre identidad, máscaras y pertenencia. |
| Inferencia | Construcción del clasificador congelado y las cuatro decisiones por método. Se excluye el cómputo de recuentos y métricas de esta etapa. |
| Auditoría y resto | Resto medido del recorrido, incluidas integridad, replay, adjudicación de ventanas, carga del modelo y metadatos, recuentos y coste de sondas. |

La ruta reutiliza `load_role('train')` para seleccionar y auditar los bundles de ajuste y `predict` para aplicar LLTF52 y RSSI. El cálculo de rendimiento usa registros ya adquiridos. Cada ventana física representó **30 s de adquisición**, y las cuatro suman **120 s** de señal nominal. El procesamiento cronometrado no incluye esos 30 s ni la agenda de captura, importaciones de Python, inventario de preservación o escritura del informe. [Ejecutor y sondas](../tools/benchmark_presencia_b01.py)

## Reproducción

Desde la raíz del repositorio, usar un nombre nuevo para la salida JSON.

```bash
.venv/bin/python -B tools/benchmark_presencia_b01.py --warmups 1 --repeats 10 \
  --output-new results/BENCHMARK_RX02_B01_R2.json
```

El informe JSON conserva hardware, versiones, comando, hashes, muestras individuales y resúmenes en ns y KiB. Se verificaron 36 archivos antes y después, incluido el modelo congelado con SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. El verificador de la enmienda B01 lee la corrección de etiqueta de F02 como procedencia. Las únicas capturas consultadas fueron F01 y B01-REC01. UART permaneció cerrado y B03 quedó sin consultar.
