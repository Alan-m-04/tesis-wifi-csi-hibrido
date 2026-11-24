# Sensibilidad a pérdidas sintéticas de filas en B01 y B02

**Las 5825 perturbaciones conservaron las predicciones de LLTF52 y RSSI, incluidos sus errores originales.** Hay evidencia de estabilidad de estos clasificadores estadísticos ante una ráfaga eliminada de 1–5 filas en estas ocho ventanas; **no hay evidencia suficiente para establecer otro límite temporal numérico**. El límite de 500 ms y todos los estados de admisión permanecen intactos.

## Ventanas y copias derivadas

Se usaron exclusivamente las ventanas admitidas de **F01 y B01-REC01 (ajuste B01)** y **F04 y B02-REC01 (validación de desarrollo B02)**: ocho ventanas, 1181 filas originales. Se verificaron manifiestos y replay de los cuatro bundles, preámbulo admitido, identidad, almacenamiento, cobertura, declaraciones y cierre. No se leyeron capturas rechazadas, datos B03 ni datos candidatos posteriores. La validación archivada B02 y las auditorías B01 acreditan los manifiestos seleccionados; no se invocó el cargador de roles que revisaría otros intentos.

Se copiaron las filas exactas de cada ventana a un CSV nuevo, conservando referencias originales, metadatos, relojes y límites T0/T1. El CSV copiado se volvió a decodificar con el perfil canónico: sus medias/varianzas LLTF52 y medias RSSI coinciden exactamente con el extractor nativo. Cada fila derivada conserva la media de amplitud de los 52 tonos LLTF activos; la varianza de ventana es la varianza poblacional temporal de esas medias. También se calculó varianza poblacional RSSI, solo descriptiva: el clasificador RSSI usa su media.

Para cada tamaño k=1…5 se eliminó **un grupo consecutivo en todas las N−k+1 posiciones**, incluidas las dos fronteras. No hubo selección por resultado ni pérdidas aleatorias adicionales. Son **5825 variantes deterministas y solapadas, no 5825 observaciones independientes**. Los timestamps de las filas retenidas no se desplazaron ni interpolaron. Cada hueco resultante se midió entre retornos host reales retenidos, incluyendo T0/primera fila y última fila/T1; los huecos RX interiores se conservaron por separado, sin inventar reloj RX para las fronteras host.

Las copias y todos los derivados están en [sensibilidad-perdidas-rx02-b01-b02-r1](local/sensibilidad-perdidas-rx02-b01-b02-r1/summary.json). `windows/*.rows.csv` conserva los bytes copiados, `windows/*.rows.json` sus rasgos y referencias, y `perturbations.jsonl` identifica cada perturbación **sintética**, las filas eliminadas, índices retenidos sobre la copia, huecos, cambios de rasgos, márgenes y decisiones. Esta representación compartida permite reconstruir cada variante sin duplicar miles de CSV. Todas llevan `experimental_admission=false`; no se fabrica un journal físico ni se declara adquirida una nueva ventana.

## Sensibilidad por tamaño de ráfaga

Los rangos muestran el **máximo hueco host de cada ventana perturbada**, no k multiplicado por 200 ms. Los deltas son máximos absolutos frente a la ventana original correspondiente; distintas celdas pueden proceder de distintas posiciones o ventanas.

| Filas eliminadas | Variantes | Hueco máximo resultante, rango ms | Máx. Δ media LLTF52 | Máx. Δ varianza LLTF52 | Máx. Δ RSSI medio, dB | Máx. Δ varianza RSSI, dB² | Con hueco ≤500 ms |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1181 | 222,574–620,521 | 0,017353 | 0,042531 | 0,027019 | 0,103799 | 1145 |
| 2 | 1173 | 404,635–827,451 | 0,018244 | 0,041612 | 0,028919 | 0,101734 | 6 |
| 3 | 1165 | 587,450–1025,912 | 0,021505 | 0,044749 | 0,029696 | 0,099641 | 0 |
| 4 | 1157 | 793,034–1226,996 | 0,032525 | 0,057761 | 0,039938 | 0,124299 | 0 |
| 5 | 1149 | 989,545–1422,361 | 0,029397 | 0,056957 | 0,039639 | 0,122326 | 0 |

Hubo **cero cambios de predicción en ambos métodos para cada fila de la tabla**, incluso fuera de 500 ms. Todas las variantes retienen suficientes filas y bins: ninguna baja de 120 filas o 15 por bin. Esto separa cantidad, distribución gruesa y continuidad temporal. Una sola fila eliminada puede unir un intervalo previo de aproximadamente 400 ms con otro de 200 ms; las fronteras también explican por qué el hueco no crece uniformemente con k. Pasar esa comprobación hipotética de 500 ms no confiere admisión.

## Comparación con cada ventana original

E=vacío, S=sentado. Las predicciones indicadas son iguales en el original y en todas sus variantes. Los máximos de cambio abarcan k=1…5. Las declaraciones originales se usan como objetivos heredados; no constituyen nuevas observaciones físicas.

| Ventana / declaración | Predicción LLTF52 / RSSI | Acierto LLTF52 / RSSI | Máx. Δ media LLTF52 | Máx. Δ varianza LLTF52 | Máx. Δ RSSI medio, dB | Máx. Δ varianza RSSI, dB² |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| F01-E / E | S / E | No / Sí | 0,027412 | 0,057761 | 0 | 0 |
| F01-S / S | S / S | Sí / Sí | 0,024200 | 0,022306 | 0,019184 | 0,017250 |
| B01-REC01-S / S | S / S | Sí / Sí | 0,021699 | 0,015235 | 0,012055 | 0,010754 |
| B01-REC01-E / E | E / E | Sí / Sí | 0,020537 | 0,013775 | 0,006667 | 0,006622 |
| F04-E / E | S / E | No / Sí | 0,019562 | 0,012905 | 0,006799 | 0,006467 |
| F04-S / S | S / E | Sí / No | 0,026358 | 0,020828 | 0,033761 | 0,026806 |
| B02-REC01-S / S | S / E | Sí / No | 0,032525 | 0,039464 | 0,039938 | 0,124299 |
| B02-REC01-E / E | S / E | No / Sí | 0,025874 | 0,017630 | 0,007143 | 0,006897 |

Los aciertos originales siguen siendo **B01: LLTF52 3/4, RSSI 4/4; B02: 2/4 en ambos**. Por ejemplo, F01-E mantiene un falso positivo LLTF52; las dos E de B02 mantienen falsos positivos LLTF52 y las dos S mantienen falsos negativos RSSI. No hubo correcciones de error ni nuevos errores de clase. Los 2165 derivados LLTF52 y 1440 derivados RSSI que mantienen un error son repeticiones sintéticas de esos mismos errores, sin aumentar la muestra física ni demostrar buen desempeño. B01 pertenece al ajuste y no estima exactitud independiente; B02 ya se utiliza para diagnóstico de desarrollo.

## Distancia a los umbrales congelados

Se registran **márgenes con signo**, sin confundirlos con probabilidades: `mV=varianza_float32−0,319410502910614`; `mM=|media_float32−12,443991661071777|−0,13665342330932617`, con la resta de media en binary32 del port; `mR=RSSI_medio−(−49,501666666666665)`. LLTF52 predice S cuando mV>0 **o** mM>0; RSSI predice S cuando mR>0 y se abstiene en igualdad. Las unidades de mV, mM y mR son diferentes; no se suman ni se presenta un único margen escalar que las mezcle. El `confidence_margin` nativo se conserva aparte, como margen acotado, no probabilidad.

Cada original y sus cambios de margen están en el [resumen verificable](SENSIBILIDAD_PERDIDAS_RX02_B01_B02.json). La tabla muestra el margen original → rango tras perturbación; el número de decimales se limita solo para presentación.

| Ventana | mV original → rango sintético | mM original → rango sintético | mR original → rango sintético, dB |
| --- | --- | --- | --- |
| F01-E | +0,073477 → [+0,015716; +0,084819] | −0,092450 → [−0,119862; −0,070387] | −0,498333 → [−0,498333; −0,498333] |
| F01-S | +0,084350 → [+0,062045; +0,097153] | +0,034151 → [+0,011880; +0,058351] | +0,441667 → [+0,439598; +0,460850] |
| B01-REC01-S | +0,010603 → [−0,004632; +0,020203] | +0,239155 → [+0,221982; +0,260854] | +0,561667 → [+0,549612; +0,563736] |
| B01-REC01-E | −0,047477 → [−0,061251; −0,039234] | −0,136653 → [−0,136652; −0,116116] | −0,505000 → [−0,505230; −0,498333] |
| F04-E | −0,064449 → [−0,077354; −0,057295] | +0,482781 → [+0,463218; +0,501128] | −9,470556 → [−9,477354; −9,469556] |
| F04-S | −0,000992 → [−0,021819; +0,007896] | +0,675460 → [+0,656242; +0,701818] | −8,450388 → [−8,484149; −8,420319] |
| B02-REC01-S | +0,010161 → [−0,029303; +0,019407] | +0,653349 → [+0,633398; +0,685874] | −6,416142 → [−6,456080; −6,377766] |
| B02-REC01-E | +0,025396 → [+0,007765; +0,037318] | +0,602234 → [+0,584717; +0,628109] | −9,498333 → [−9,505476; −9,491190] |

En **374 variantes la rama de varianza cambia de lado del umbral**: siete de B01-REC01-S, 326 de F04-S y 41 de B02-REC01-S. La rama de media mantiene S. Por tanto, la invariancia de clase puede ocultar cambios de una característica decisiva bajo otra combinación de condiciones. Los máximos absolutos de cambio de margen son 0,057761 en mV, 0,032525 en mM y 0,039938 dB en mR.

## Recomendación y validación independiente

**La evidencia justifica formular una revisión prospectiva, pero no fijar ni activar un límite mayor de 500 ms.** La estabilidad observada sugiere estudiar tolerancia a una ráfaga breve en rasgos agregados de 30 s; los errores estables de B02 impiden presentarla como exactitud suficiente. Estos clasificadores usan resúmenes sin un requisito explícito de continuidad dentro de la inferencia: que no cambien incluso con huecos de más de 1 s no certifica observación continua, latencia aceptable ni funcionamiento del capturador. Algunas variantes superarían el watchdog vigente antes de poder completar una adquisición; aquí solo se ejecuta un análisis sintético fuera de admisión.

Antes de proponer un valor temporal concreto se requiere un protocolo independiente sellado: nuevas sesiones completas separadas por montaje/arranque y con E/S balanceadas, declaraciones verificables, varios episodios por sesión y suficiente diversidad de días/participantes/condiciones para el alcance que se quiera defender. Mantener el modelo congelado, separar sesiones de diseño y prueba final y fijar de antemano límites de degradación de sensibilidad/especificidad, sesgo de rasgos y márgenes, además de duración/número acumulados de huecos. Comparar originales con perturbaciones no uniformes y múltiples ráfagas, y finalmente con huecos reales. La unidad de evaluación debe ser sesión/bloque, no variantes solapadas; el tamaño se deberá justificar según la precisión requerida. Una regla temporal nueva necesitaría además verificar agenda, frescura, cierre y etiquetas bajo su operación real. No se reserva, prepara ni consulta aquí ningún conjunto adicional.

La eliminación artificial no identifica la causa de un hueco RF/RX/USB, ni reproduce retrasos con filas agrupadas, reinicios, cambios de fase, pérdida dependiente de amplitud o ausencia de señal causada por la condición. Al borrar filas de una ventana admitida se condiciona el análisis a datos que sí llegaron; las observaciones físicamente ausentes podrían tener otra distribución. No se reetiquetan ventanas, readmiten F03/F06/SE ni trasladan estos resultados a evaluación reservada.

## Reproducción y conservación

El [ejecutor offline](../tools/sensibilidad_perdidas_rx02.py) acepta únicamente una salida nueva. Ejemplo para reproducir en otro directorio:

```bash
.venv/bin/python -B tools/sensibilidad_perdidas_rx02.py \
  --output-new results/local/sensibilidad-perdidas-rx02-b01-b02-REPRODUCCION-NUEVA
```

Pasaron **dos pruebas** sobre huecos irregulares reales, fronteras, enumeración, conservación de filas, varianza poblacional y decisión OR. Una comprobación adicional reconstruyó las 5825 variantes, verificó sus medias/varianzas con `math.fsum` y varianza centrada (tolerancia absoluta 1e−12) y cotejó todas las predicciones con `rx02_presence_pilot_model.predict`. Se verificaron el manifiesto derivado y los **80 archivos protegidos**, intactos por SHA-256 antes y después. La barrera Python bloqueó dispositivos, procesos/red, escritura de originales y acceso a datos locales fuera de la lista B01/B02. No se afirma aislamiento Bubblewrap.

El modelo conserva SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. No se entrenó, reajustó, repitió un benchmark computacional, abrió UART ni preparó una adquisición. Los originales físicos, contratos, umbral temporal y resultados históricos permanecen intactos.
