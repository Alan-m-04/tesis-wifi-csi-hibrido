# Capítulo IV · Resultados técnicos del 19 de diciembre de 2026

## Presencia y localización por ventana

R2 reúne 11 sesiones y 342 ventanas de vacío o una persona. Cada sesión
aparece una vez en prueba en dos pliegues disjuntos. Las cinco clases son estados
espaciales. Las cifras iniciales contextualizan la ablación posterior.

| Referencia inicial | Macro-F1 |
| --- | --- |
| Centroide | 0,6881 |
| Random Forest | 0,8222 |
| CNN | 0,8841 |

La variante A selecciona la época y el peso global de fusión en una reserva temporal.
AR mantiene ambos valores y reajusta la CNN y el bosque estéreo con todas las
ventanas de entrenamiento del pliegue. El F1 se calcula antes del suavizado.

| Clase | A | AR | Δ F1 |
| --- | --- | --- | --- |
| VACIO | 0,8732 | 0,8921 | +0,0189 |
| P1 | 0,9213 | 0,9061 | -0,0152 |
| P2 | 0,9217 | 0,9217 | 0,0000 |
| P3 | 0,6087 | 0,8333 | +0,2246 |
| P4 | 0,7771 | 0,8794 | +0,1023 |
| Macro-F1 | 0,8204 | 0,8865 | +0,0661 |

[Figura vectorial](figuras_cap4_20261219/fig_cap4_ablacion_ensamble_ar.svg)

La recuperación se concentra en P3 y P4. P2 se mantiene y P1 retrocede.
La exactitud por ventana pasa de 83,63 % a 88,89 %.
La selección de variante usó estos resultados de desarrollo. La generalización
a nuevos días y las transiciones en movimiento requieren evaluación independiente.

## Localización XY

| Error (m) | CNN directa | CNN ponderada | Centroide |
| --- | --- | --- | --- |
| Mediana | 0,1005 | 0,0010 | 0,0000 |
| Media | 0,3013 | 0,1907 | 0,4551 |
| RMSE | 0,6103 | 0,5269 | 0,8841 |
| P90 | 0,9956 | 0,8449 | 1,9138 |

[Figura vectorial](figuras_cap4_20261219/fig_cap4_error_localizacion_xy_metros.svg)

Las tres medianas cumplen ≤ 1,5 m con los centros nominales del ensayo XY.
El P90 del centroide muestra la dispersión que oculta su mediana nula.
Falta verificar con cinta métrica las posiciones intermedias. Este ensayo
es independiente de AR y conserva la geometría del benchmark original.

## Verificación histórica en vivo

| Indicador | Observado | Criterio | Estado |
| --- | --- | --- | --- |
| Muestreo mediano RX1 / RX2 | 100 / 100 Hz | ≥ 95 Hz | Cumple |
| Disponibilidad dual | 100 % | ≥ 95 % | Cumple |
| Inferencia P95 | 10,902 ms | < 500 ms (P95) | Cumple |
| Extremo a extremo P95 | 32,07 ms | ≤ 2000 ms (P95) | Cumple |
| Éxito REST | 100 % (200/200) | ≥ 99 % | Cumple |
| Campos identificables | 0 PII | 0 campos identificables | Cumple |

[Figura vectorial](figuras_cap4_20261219/fig_cap4_latencias_y_tabla_3_14.svg)

El alcance se limita a 30 s. En el ensayo separado de AR, el P95 de inferencia fue
3,979 ms y el de procesamiento local fue 4,731 ms. La verificación REST
corresponde al servicio observado en esa fecha. C7 y la nueva exportación BI
requieren verificación posterior en campo.

## Pendientes de campo

- Capturar sesiones independientes con 2+ personas y evaluar el conteo.
- Comparar WiFi-CSI y video óptico con posiciones marcadas y consentimiento.
- Recopilar al menos tres cotizaciones en USD por alternativa, consumos, tarifa y tasa BCE.
- Aplicar las encuestas de aceptación y privacidad percibida.

## Trazabilidad

| Archivo | SHA-256 |
| --- | --- |
| [BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json](BENCHMARK_CAP3_RF_CNN_MCNEMAR_20261215.json) | `2182cfefd0c943a2669310da3658164636dba8545bd69d06a5f4e956d07164f8` |
| [BENCHMARK_CAP3_COORDENADAS_XY_20261218.json](BENCHMARK_CAP3_COORDENADAS_XY_20261218.json) | `54b77b8d95adadddcbfd777b9c1a7508c9346d62ee22cdc435be0e515d41bd0c` |
| [VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json](VERIFICACION_OE1_OE3_TABLA_3_14_VIVO_20261218.json) | `aaba2fdcf8d2b20d95bf1a63e0b444d74049f780be520cf112248b206ac2f664` |
| [MEJORA_ENSAMBLE_CNN_BOSQUE_20261219.md](MEJORA_ENSAMBLE_CNN_BOSQUE_20261219.md) | `99cec1e73a019ad4a55a47e89f184445bc80e1c8ea1e61b894b6fb196580eaa1` |
| [fig_cap4_ablacion_ensamble_ar.svg](figuras_cap4_20261219/fig_cap4_ablacion_ensamble_ar.svg) | `35fe671cf1e069bbd99b77f50a43eda2e391550b8af77d8036a8d61d0e5557c6` |
| [fig_cap4_error_localizacion_xy_metros.svg](figuras_cap4_20261219/fig_cap4_error_localizacion_xy_metros.svg) | `5dfad8745152a2726119c3e2699d503d51c0fdc319da726fb49176b12ebdf936` |
| [fig_cap4_latencias_y_tabla_3_14.svg](figuras_cap4_20261219/fig_cap4_latencias_y_tabla_3_14.svg) | `4106831d8fdf301800cddc28e35f4931404d07ad6c032f7a3ce2bf388788feb7` |
