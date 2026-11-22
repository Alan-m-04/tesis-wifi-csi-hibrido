# Auditoría offline de RX02-PIL-F04 · 22 de noviembre de 2026

**F04 queda admitido como par E→S de validación interna de B02.** La auditoría verificó inventario, tamaños y hashes del manifiesto, bytes referenciados por el journal, replay determinista, identidad USB, consumo del permiso, una única apertura, secuencia del protocolo, almacenamiento y cierre. El manifiesto tiene SHA-256 `8eb9bb6817b43e6cc56250dcb5c224277905b6e53b0f5e7d8226e02462a682e9`. Se reprodujeron el resumen, los eventos y el recibo de cierre. El journal final contiene 69.326 operaciones y 113 checkpoints, con cero bytes pendientes y sin escritor activo. [Manifiesto](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F04/manifest.json) · [Estado de persistencia](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F04/checkpoint-status.json)

## Ventanas y declaraciones

La cobertura se recalculó desde los retornos de LF de las 290 filas incluidas. Se cotejaron offsets, hashes y metadatos de cada fila contra el bruto y se incluyeron los bordes de cada ventana. El criterio exige al menos 120 filas en 30 s, al menos 15 por tramo de 5 s y un hueco máximo de 500 ms.

| Ventana | Filas | Filas por tramo de 5 s | Hueco máximo | Sello después de T1 | Checkpoint después de T1 |
| --- | ---: | --- | ---: | ---: | ---: |
| E | 144 | 23, 24, 24, 25, 23, 25 | 419,921 ms | 1,757 ms | 4,466 ms |
| S | 146 | 24, 24, 25, 24, 25, 24 | 412,171 ms | 2,876 ms | 6,347 ms |

Los dos sellos cumplieron el plazo T1+50 ms y sus checkpoints precedieron a los avisos correspondientes. El operador declaró E después del aviso de fin, con el puerto aún abierto, y S después del aviso de cierre confirmado. Ambas declaraciones llegaron dentro del plazo y registran que se estableció y mantuvo la condición y se oyeron los avisos. Son declaraciones humanas, con confirmación de reproducción de audio por software. [Journal](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F04/operations.jsonl) · [Resumen original](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F04/summary.json)

La conexión conserva el rechazo de calidad estricta por anomalías de arranque. El criterio del piloto admite el preámbulo porque el replay localizó las 89 anomalías antes de `READY` y verificó el prefijo. El lector se detuvo y RX-02 cerró con confirmación en `7700172251396` ns del reloj monotónico. La apertura de F04 ocurrió 646,364 s después del cierre auditado de F03, en la misma instancia de montaje `B02-2026-11-22` y con el mismo arranque del host. [Recibo de cierre](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F04/close-receipt.json)

## Preservación y resultado de B02

Se reprodujo el rechazo de F03 por cobertura de E. Coincidieron los SHA-256 de 40 archivos antes y después, incluidos los bundles y los tres registros de preparación de cada par, el montaje y el modelo. El modelo conserva `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. El replay se ejecutó con escrituras, apertura de dispositivos y acceso a datos locales fuera del alcance bloqueados. B02 tiene un par admitido y uno fallido, por lo que la validación sigue incompleta. [Auditoría de F03](AUDITORIA_RX02_PIL_F03.md) · [Propuesta para B02](../docs/PROPUESTA_ENMIENDA_B02_RX02_PIL.md)

Para reproducir la auditoría nativa desde la raíz del repositorio, ejecutar:

```bash
.venv/bin/python -B tools/piloto_presencia_rx02_prospectivo.py audit RX02-PIL-F04
```
