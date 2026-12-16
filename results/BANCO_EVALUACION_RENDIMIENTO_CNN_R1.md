# Banco offline de evaluación y rendimiento CNN — R1

10 de diciembre de 2026. **Banco implementado, probado y ejecutado** en copia
privada persistente, sin entrenar y sin usar capturas físicas para crear tensores.
Se reutilizan el contrato, adaptador, CNN, guard, ejemplos y pesos de la entrega
anterior con copias verificadas, sin modificarla ni repetir su suite intacta.

## Comando y rutas

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/banco-cnn-offline-20261210-r1/demostrar.sh
```

Cada invocación crea una salida nueva. `--mode tests`, `--mode evaluate` y
`--mode benchmark` permiten repetir solo la etapa necesaria; default all.
Python3.14.4 existente, biblioteca estándar; sin paquetes nuevos o red.

Raíz privada: `/home/alan-monar/tesis-wifi-csi-hibrido/results/local/banco-cnn-offline-20261210-r1/`.
Versión: `banco-cnn-offline-r1`, reutiliza `cnn-offline-r1` desde
`results/local/cnn-offline-20261209-r1/`. Base Git principal:
`dde75f8195f7a5364c3e99a2115d3374a6eccbbb`.

| Artefacto | Ruta relativa a la raíz privada |
|---|---|
| Entrega completa medida | `ejecuciones/banco-w0729eh2/` |
| Evaluación y referencias actuales | `ejecuciones/banco-46xd62un/`: `evaluation.json`, `evaluation.csv`, `pairs.csv`, `evaluation-hand-inputs.json`, `expected-hand-arithmetic.json` |
| Suite final | `ejecuciones/banco-ypbbb8vh/tests.json`, `tests.log`, `completion.json` |
| Benchmark y método | `benchmark.json`, `protocol-frozen.json`, `timings.json`, `timings.csv`, `latencies-summary.csv` |
| Exportación futura | `dashboard.json`, `dashboard.csv` |
| Pruebas/procedencia/manifiesto | `tests.log`, `tests.json`, `provenance.json`, `completion.json` |
| Protocolo previo a medición | `PROTOCOLO.json` |
| Contrato y métricas | `docs/METRICAS_Y_EXPORTACION.md`, `docs/evaluation-record.schema.json` |
| Contrato dashboard | `docs/dashboard.schema.json` |
| Informe de rendimiento | `docs/RENDIMIENTO.md` |
| Continuación y auditoría final | `PUNTO_CONTINUACION.md`, `evidencia/VALIDACION_FINAL_R2.json` |
| Diff de implementación nueva | `evidencia/cambios.patch` |

## Evaluadores funcionales

`src/metrics.py` evalúa conteos y conjuntos XY de futuras predicciones/referencias
admisibles como metadatos, sin crear tensores. La admisión declarada del registro
no readmite los pilotos actuales. Se requiere referencia independiente, IDs
únicos y unidades/marcos explícitos. Los datos inválidos, bloqueos, máscaras,
abstenciones y desconocidos permanecen visibles con denominadores y causas.

El emparejamiento devuelve índices de cada par; maximiza cardinalidad dentro de
un umbral y luego minimiza distancia total. Hasta ocho XY conocidas por conjunto;
exceder capacidad bloquea la parte espacial sin truncar. Se informa error espacial
de pares, cobertura, posiciones conocidas sin localizar y sobrantes/omisiones
exactos solo cuando son identificables. Con referencia parcial se dan límites y
null, sin declarar como falsas detecciones las posiciones que podrían corresponder
a personas sin XY de referencia. Vacíos y ausencia de pares no producen error
espacial cero: media/RMSE/percentiles quedan null. Conteo cero conocido sí se
distingue de conteo desconocido.

Se agregan resultados por sesión, condición y contexto espacial; nunca se
promedian distancias de unidades incompatibles. La media condicional de pares
siempre se acompaña de omisiones, sobrantes, cobertura y tamaño de subconjunto.

Los diez ejemplos manuales, ajenos a predicciones CNN, fijan expectativas por
aritmética independiente: conteo MAE=.75 y RMSE=1 en ocho pares comparables de
nueve referencias conocidas; cinco pares espaciales con media .24 synthetic_unit,
cuatro posiciones conocidas sin localizar entre nueve. Los sobrantes exactos
suman cuatro en seis intentos completos; los otros cuatro quedan ambiguos.
Estas cifras comprueban el evaluador, **no son precisión de la CNN**.

## Pruebas pertinentes

31 pruebas nuevas aprobadas: cero fallos, errores u omisiones. Incluyen expectativas
manuales y oracle exhaustivo independiente de la programación dinámica, orden de
personas, caso adverso para matching greedy, umbral inclusivo, vacíos, máscaras
con NaN/Inf, abstenciones, entradas inválidas, ausencia de referencias completas,
unidades incompatibles, denominadores/agregación, CSV/null y exportación sin escena
inventada. Una integración verifica las copias/modelo/ejemplos necesarios; no se
repiten las 36 pruebas intactas de la entrega anterior.

La primera ejecución del banco terminó completa; no hubo fallos que ocultar o
descartar. Los intentos fallidos anteriores siguen en sus rutas originales.
En revisión se añadió un desempate canónico por coordenadas: con referencias
x=0,1 y predicciones2,3, dos matching tienen igual suma pero distinta distribución
de distancias. Se fijó el desempate para que RMSE/percentiles no dependan del
orden de entrada, con una prueba adicional. Se conservaron las fuentes de la
primera ejecución en evidencia/fuentes-primera-ejecucion/. Se reejecutó únicamente
la suite modificada (31) y los ejemplos de evaluación; no el benchmark, cuyo
modelo, adaptador y código de medición permanecen sin cambios.
La CLI conserva FAILED_<etapa>.json si ocurre un fallo futuro y continúa tareas
independientes; completion solo es complete cuando terminan las pedidas.

## Benchmark corto ejecutado

Protocolo fijado antes de medir y sellado antes de calentamiento: X[2,2,16,128,6],
batch2, K4, 570 parámetros, seed1729, un hilo Python, cinco calentamientos y treinta
repeticiones. Entradas y pesos son copias exactas sintéticas de la entrega anterior.
No se generan nuevas capturas ni se alinea el reloj driver entre ESP.

CPU expuesta: Intel Core i7-1165G7, ocho CPU lógicas. No hay exclusividad, afinidad
fijada, control de temperatura o frecuencia. Se registran snapshot lscpu de solo
lectura, kernel, Python, afinidad visible y relojes. perf_counter_ns usa
CLOCK_MONOTONIC con resolución declarada de 1 ns; process_time_ns registra CPU.

Valores en ms POR BATCH DE DOS, sin descartar muestras:

| Etapa | Mediana | p95 | Media | Desviación poblacional |
|---|---:|---:|---:|---:|
| Preparación/lectura/adaptación | 4,996 | 5,316 | 5,005 | 0,171 |
| CNN.forward y validación | 25,010 | 27,158 | 25,362 | 1,031 |
| Posprocesamiento/JSON en memoria | 0,120 | 0,135 | 0,121 | 0,009 |
| Pipeline medido | 30,030 | 32,331 | 30,494 | 1,121 |

120 muestras de etapa (30x4) con ns wall/CPU y procedencia en JSON/CSV. Escritura
de reportes, imports, carga de pesos, pruebas, consulta de hardware y métricas
contra referencias quedan fuera del tiempo. La barrera sí está activa e incluida.
Percentiles de n=30 son descriptivos, sin garantías de cola o rendimiento real.

Tamaño: pesos JSON 18.055 bytes; nominal float64 4.560 bytes; estimación recursiva
deduplicada del grafo de pesos Python 24.885 bytes. No se confunden con RAM total.
ru_maxrss Linux: 28.676 KiB antes y 33.036 KiB después, máximo acumulado de proceso
que incluye las pruebas previas, sin atribuir diferencias a una etapa. Un pase
tracemalloc separado de dos pipelines registra pico Python 2.050.422 bytes y
corriente 38.916; excluye pesos anteriores al trazado y memoria nativa no trazada.
Los hashes de pesos antes/después coinciden.

Esto mide rendimiento del prototipo sin entrenar con entrada sintética en ese PC.
No mide adquisición, recepción, precisión experimental o rendimiento integral Edge.

## Contratos reutilizables y estado

JSON/CSV incluyen procedencia. Cada celda CSV codifica un valor JSON: null literal
no equivale a vacío o cero. `dashboard` conserva synthetic, diagnostic, unknown y
blocked. Conteo físico, XY, unidad/marco y heatmap son null; los logits/slots
iniciales solo aparecen en diagnóstico sintético. El registro de puerta física
es copia verificada del recibo anterior, sin revalidación física o UART nuevos.
Los JSON Schema se entregan con comprobación de sintaxis e invariantes stdlib,
sin atribuir ejecución de un validador externo completo o construcción de UI.

## Conservación, Git y pendientes

La auditoría final compara fuentes/copias, salidas, muestras, estadísticas,
contratos, archivos protegidos y estado Git. `git add` del informe retornó 128:
`index.lock: Read-only file system`. No hay commit nuevo. Se conservan un
respaldo verificable y diff, sin ajustar permisos, índice o almacenamiento Git
para eludir el bloqueo.
Los detalles y rutas finales están en el punto de continuación y recibo de respaldo.

Pendientes: datos y referencias independientes admisibles, presencia validada,
marco físico/tiempo, pesos entrenados en una etapa autorizada y medición con carga
real/backend futuro. No se entrenó ni se creó un tensor de una captura física.
Entregas previas, dd707f8, ejecutores y decodificador opcional intactos.
Sin UART, flasheo, reclasificación o publicación.
