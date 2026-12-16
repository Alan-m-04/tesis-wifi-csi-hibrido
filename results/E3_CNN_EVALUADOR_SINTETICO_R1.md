# E3 — contrato temporal v2, CNN y evaluador existentes

11 de diciembre de2026. **Recorrido ejecutable sintético completado** en
`results/local/consolidacion-offline-e3-r1/`, con copias fijadas de los
componentes canónicos. No se creó otro modelo o evaluador y no se modificóE2.

```bash
bash /home/alan-monar/tesis-wifi-csi-hibrido/results/local/consolidacion-offline-e3-r1/demostrar.sh
```

Comando ejecutado desde /tmp con retorno0. Entrega final:
`results/local/consolidacion-offline-e3-r1/ejecuciones/e3-5rfl_jn9/`.
Python3.14.4 stdlib existente. Default ejecuta16pruebas nuevas y la demo;
--mode demo omite pruebas, --mode tests las aísla. Salida nueva en cada orden.

## Integración y trazabilidad

Se reutilizan sin cambios temporal/fixtures de E2, los cinco módulosCNNv1 y
el evaluador finalmetrics.py del banco (SHA-256
`a04160a7975e93905b07ae16e1fd6a59c05bdc424dfaf124a693748e956c8acb`).
FUENTES.json fija13copias; no se copiaron mediciones del benchmark.
El código nuevo solo orquesta, convierte formatos sintéticos y exporta.

Manifest, referencias y contextos ficticios se fijan antes del forward. Se
exigen enlaces exactos por entrada/receptor/ventana/estado/relojes/límites,
sin correspondencias por proximidad temporal. E2 conserva T exacta, máscaras
y muestras/timestamps completos como sidecar. Cada ventana usa B1/R1 y su
Config; no se emparejan receptores ni se mezclan tramos/geometrías/épocas.

Cada registro enlaza hashes de entrada/referencia, adaptación, pesos iniciales,
salida original y proyección antes de entrar al evaluador canónico. Los pares
exportados conservan índices de predicción/referencia y slot fuente. Todas las
salidas físicas originales siguen desconocidas.

La regla sintética de interfaz, fijada previamente, usa argmax de conteo con
overflow desconocido y slots objectness>=0.5 de forma independiente. No fuerza
acuerdo entre cabezas; conserva todos los slots originales y seleccionados/
excluidos. XY tiene solo unidad/marco ficticios declarados. Es una decisión
de prueba de interfaz, sin calibración o validez física. Ausencia/abstención
mantiene count=null y localización no disponible, nunca se convierte en0.

## Resultados guardados

| Artefacto dentro de la ejecución | Contenido |
|---|---|
| model-pipeline.json | Ledger completo, registros, denominadores y evaluación sintética del modelo inicial |
| model-diagnostic-evaluation.json / .csv | Evaluador canónico sobre salidas iniciales; no precisión experimental |
| model-trace.csv / model-pairs.csv | Procedencia por intento e índices de pares/slots |
| known-cases-evaluation.json / .csv / known-cases-pairs.csv | Diez casos manuales independientes de las salidas del modelo |
| references-synthetic.json / references-frozen.json | Referencias explícitas fijadas antes del forward |
| input-manifest.json / synthetic-inputs/ | Entradas completas, incluidaT257sin recorte |
| adapted/ / model-output/ / projections/ / initial-weights/ | Evidencia trazable entre etapas y pesos INITIAL_UNTRAINED |
| real-gate-blocked.json | Metadatos físicos bloqueados antes de muestras/tensor; fuera de evaluación |
| tests.json/tests.log, completion/provenance/inicio.json | Pruebas, versiones, cierre y hashes |

Cada celdaCSV esJSON; null no es cero o celda vacía. Conservar archivos de
procedencia y cierre junto a las tablas para resolver sus enlaces.

La demo tiene13intentos de ventana en11exportaciones sintéticas:12admitidos
como fixtures y unoT257bloqueado sin forward. Dos abstenciones permanecen
entre los12admisibles, dejando10conteos comparables. El ledger conserva13
referencias de conteo conocidas y15XY declaradas, incluidas dosXY del intento
bloqueado. El evaluador usa sus12referencias de conteo/13XY admisibles; esos
denominadores no se presentan como los de todo el manifest. No son sesiones
experimentales independientes ni capturas físicas.

Los10casos manuales separados comprueban emparejamientos/omisiones/sobrantes,
vacíos, desconocidos y abstención. Aritmética fijada: MAE0.75/RMSE1 con8conteos
comparables de9referencias conocidas;5pares con media0.24synthetic_unit,
4posiciones conocidas omitidas y4sobrantes exactos en6intentos completos.
El ejemplo miss_and_extra conserva un par0.6, dos omitidos, un sobrante y error
de conteo1. Son comprobaciones del evaluador, no resultados de precisiónCNN.

## Pruebas y conservación

16pruebas nuevas aprobadas, cero fallos/errores/omisiones. Criterios fijados
antes de probar en CRITERIOS_PREVIOS.md y conservados con cada fuente ejecutada.
Se comprueban ruta completa, fuentes/refs/procedencia, máscaras/T/timestamps,
selección y cabezas discordantes, overflow/abstenciones, receptores separados,
rechazos, gate físico previo a lectura y métricas/CSV/pares conocidos.

La ejecución anterior e3-a83eqnc7 también fue válida; se conserva intacta.
En revisión se amplió el ledger para explicitar las XY de los bloqueados, sin
alterar el evaluador; se volvió a probar únicamente la integración modificada.
No sumar16+16ni repetir suitesE2/CNN/banco como pruebas nuevas. No hubo una
ejecución incompleta inesperada de E3. Los negativos y ensayos de fallo de las
pruebas quedan guardados; la nota de edición conserva un parche rechazado por
contexto antes de la revisión final, sin escritura parcial del prototipo.

## Límites y siguiente paso

Solo entradas/referencias sintéticas, pesos iniciales sin entrenamiento.
El prepared real de E1 es únicamente test negativo: no se abren sus muestras
ni se crea tensor o resultado del modelo. T fuera de contrato se conserva
rechazada, sin modificarE2, recortar o rellenar. Datos/etiquetas/referencia
física/relojes y fusión continúan bloqueados. Las máscaras y rechazos previos
permanecen; no se reinterpreta una abstención como ocupación vacía.

Sin benchmark nuevo ni transferencia deT16, sin conclusiones experimentales
de exactitud o rendimiento. El siguiente paso posible es E5, un enlace
explícito de estos contratos/resultados sintéticos hacia otra copia del panel;
no modificar el panel validado o habilitar datos físicos por completarE3.

Entrega fijada por SHA256SUMS.json, diff y respaldo verificable, sin escrituras
Git o cambios de permisos. Punto en la raíz privada. Sin Word, UART, flasheo,
entrenamiento, publicación, merges o modificación de originales. dd707f8,
ejecutores e interpretaciones opcionales se conservan intactos/desactivados.
