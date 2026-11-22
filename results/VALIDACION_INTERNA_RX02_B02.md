# Validación interna RX-02 · B02 · 22 de noviembre de 2026

**La validación quedó completa. LLTF52 y RSSI acertaron 2/4 cada uno y ambos quedaron por debajo de 4/4.** El protocolo fija 4/4 como objetivo formal de LLTF52 y registra RSSI como referencia descriptiva. B02 registra tres intentos, F03 fallido y excluido por `receive_coverage:RX-02`, F04 E→S admitido y B02-REC01 S→E admitido. La inferencia usó exclusivamente las cuatro ventanas de los dos pares admitidos. [Registro íntegro de validación](local/piloto-presencia-rx02-20261121/validacion-interna.json) · [Enmienda sellada](local/piloto-presencia-rx02-20261121/enmiendas/RX02-PIL-B02-REC01.json)

## Admisión de B02-REC01

El auditor verificó inventario, tamaños, hashes, bytes del journal, replay, identidad USB, consumo del permiso, apertura única, almacenamiento y cierre. El manifiesto tiene SHA-256 `24bb8f6871531825c28df84b924337cf8d93cc45beb133ee69e46d0530b1fa35`. El journal final registró 68.685 operaciones, 111 checkpoints y cero bytes pendientes. RX-02 cerró en `8926957112205` ns del reloj monotónico. La apertura del suplemento ocurrió 883,562 s después del cierre auditado de F04, en el mismo montaje y arranque de B02. [Auditoría del suplemento](local/piloto-presencia-rx02-20261121/auditorias/RX02-PIL-B02-REC01.json) · [Auditoría de F04](AUDITORIA_RX02_PIL_F04.md)

| Ventana | Filas | Filas por tramo de 5 s | Hueco máximo | Sello después de T1 | Checkpoint después de T1 |
| --- | ---: | --- | ---: | ---: | ---: |
| S | 146 | 23, 24, 25, 25, 24, 25 | 403,679 ms | 1,874 ms | 4,559 ms |
| E | 145 | 24, 24, 24, 25, 24, 24 | 410,759 ms | 1,611 ms | 4,941 ms |

Las dos ventanas cumplieron la cobertura y los plazos de sello y declaración. El operador declaró S después del aviso de fin y E después del aviso de cierre confirmado. La conexión conserva el rechazo estricto por preámbulo. Las 89 anomalías quedaron localizadas antes de `READY` y cumplen la regla de preámbulo del piloto. [Recibo de cierre](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-B02-REC01/close-receipt.json) · [Auditoría de F03](AUDITORIA_RX02_PIL_F03.md)

## Predicciones y errores

E significa vacío y S sentado. El umbral RSSI congelado es −49,502 dBm, con S hacia valores mayores. El reporte JSON conserva los valores completos, los rasgos, el margen LLTF52 y cada predicción.

| Ventana | Declaración | Predicción LLTF52 | Predicción RSSI | RSSI medio (dBm) |
| --- | --- | --- | --- | ---: |
| F04-E | E | S · falso positivo | E | −58,972 |
| F04-S | S | S | E · falso negativo | −57,952 |
| B02-REC01-S | S | S | E · falso negativo | −55,918 |
| B02-REC01-E | E | S · falso positivo | E | −59,000 |

| Método | Condición declarada | Predijo E | Predijo S | Abstención |
| --- | --- | ---: | ---: | ---: |
| LLTF52 | E | 0 | 2 | 0 |
| LLTF52 | S | 0 | 2 | 0 |
| RSSI | E | 2 | 0 | 0 |
| RSSI | S | 2 | 0 | 0 |

| Método | Aciertos | Cobertura | Sensibilidad | Especificidad | Falsos positivos | Falsos negativos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LLTF52 | 2/4 (50 %) | 100 % | 100 % | 0 % | 2 | 0 |
| RSSI | 2/4 (50 %) | 100 % | 0 % | 100 % | 0 | 2 |

Los resultados son descriptivos para cuatro ventanas de un solo bloque. Ambos métodos emitieron la misma clase en todas las ventanas, S para LLTF52 y E para RSSI.

## Preservación y reproducibilidad

La CLI `validate` guardó las cuatro predicciones por método, las matrices y las métricas. Una segunda reproducción en solo lectura coincidió exactamente con el registro, cuyo SHA-256 es `9d3b13440839f31b7dd20eef1b74c3147db3fdc0afa6ee93ba66571aa80ffa5a`. Coincidieron los hashes de 60 archivos originales. El modelo conserva SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. La ejecución bloqueó reajuste, acceso a dispositivos y lectura de la evaluación reservada. [Validación guardada](local/piloto-presencia-rx02-20261121/validacion-interna.json)

La comparación de características y la preparación del lunes están registradas. [Diagnóstico B01/B02](DIAGNOSTICO_RX02_B01_B02.md) · [Guía de F05 y F06](../docs/OPERACION_RX02_B03_20261123.md)
