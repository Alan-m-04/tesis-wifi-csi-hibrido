# Comparación descriptiva offline de RX-02 entre B01 y B02

En B02, el RSSI fue menor y la amplitud media LLTF52 fue mayor en E y S que en B01. El contraste S−E de RSSI y amplitud media conservó el signo positivo en los cuatro pares. Con las reglas congeladas, LLTF52 predijo S en las cuatro ventanas de B02 y RSSI predijo E en las cuatro. Cada método acertó 2/4 y quedó por debajo de 4/4. El objetivo formal del protocolo se aplica a LLTF52. [Validación B02](VALIDACION_INTERNA_RX02_B02.md)

## Evidencia y método

Se reprodujeron las cuatro ventanas de ajuste de F01 y B01-REC01 con el auditor de admisión. Para F04 y B02-REC01 se leyeron las cuatro ventanas del registro íntegro de validación y se reprodujeron sus predicciones con el modelo congelado. B01 aporta ventanas de ajuste y B02 ventanas de validación. La comparación usa solo los pares admitidos. F02 y F03 quedan excluidos. La corrección de F02 se verificó únicamente como procedencia de la enmienda B01. [Cierre de B01](../docs/RECUPERACION_RX02_PIL_F02.md#cierre-del-sábado-21-y-continuación-del-domingo-22) · [Registro B02](local/piloto-presencia-rx02-20261121/validacion-interna.json)

Para cada fila se promedió la amplitud de los 52 tonos LLTF activos. Los rasgos son la media y la varianza poblacional temporal de esas medias por fila, en la escala original de amplitud CSI y su cuadrado. RSSI es el promedio de sus valores registrados en dBm por ventana. Los resúmenes por condición ponderan por igual sus dos ventanas. [Contrato de rasgos](../src/eligible_presence_features.py)

| Bloque | Ventana | Filas | RSSI medio (dBm) | Media LLTF52 | Varianza LLTF52 |
| --- | --- | ---: | ---: | ---: | ---: |
| B01 | F01-E | 150 | −50,000 | 12,4882 | 0,3929 |
| B01 | F01-S | 150 | −49,060 | 12,6148 | 0,4038 |
| B01 | B01-REC01-S | 150 | −48,940 | 12,8198 | 0,3300 |
| B01 | B01-REC01-E | 150 | −50,007 | 12,4440 | 0,2719 |
| B02 | F04-E | 144 | −58,972 | 13,0634 | 0,2550 |
| B02 | F04-S | 146 | −57,952 | 13,2561 | 0,3184 |
| B02 | B02-REC01-S | 146 | −55,918 | 13,2340 | 0,3296 |
| B02 | B02-REC01-E | 145 | −59,000 | 13,1829 | 0,3448 |

| Condición | Cambio B02−B01 del RSSI medio | Cambio de media LLTF52 | Cambio de varianza LLTF52 |
| --- | ---: | ---: | ---: |
| E | −8,983 dB | +0,6571 | −0,0325 |
| S | −7,935 dB | +0,5278 | −0,0429 |

En los cuatro pares, S superó a E en RSSI por entre 0,940 y 3,082 dB y en amplitud media LLTF52 por entre 0,0511 y 0,3758. La varianza se solapó entre bloques. S superó a E en varianza en F01, B01-REC01 y F04. En B02-REC01 la diferencia S−E de varianza fue −0,0152.

## Relación con las decisiones congeladas

- **RSSI.** En B02, incluso el mayor RSSI medio, −55,918 dBm, quedó por debajo del umbral de −49,502 dBm. Bajo la regla congelada, esto produjo los dos falsos negativos.
- **LLTF52.** La distancia absoluta de cada media B02 al ancla vacía 12,4440 fue de 0,6194 a 0,8121. Las cuatro distancias superaron el umbral de 0,1367, suficiente para predecir S en cada ventana. El criterio de varianza con umbral 0,3194 se activó en las dos ventanas de B02-REC01. En F04 bastó la distancia a la media del ancla. [Regla de inferencia](../src/ruview_presence_port.py#L83)

La comparación cubre dos días y dos pares admitidos por día. El cambio de bloque coincide con otra reinstalación y otro arranque del host. El diseño y los registros disponibles no identifican la causa física de las diferencias.

El modelo conservó SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. Los SHA-256 de los 38 archivos de entrada coincidieron antes y después. La ejecución bloqueó escrituras, reajuste, UART y acceso a la evaluación reservada. [Modelo congelado](local/piloto-presencia-rx02-20261121/modelo-sellado.json)
