# Auditoría offline de RX02-PIL-F03 · 22 de noviembre de 2026

**F03 quedó rechazado para la validación B02.** El replay reprodujo los eventos, el resumen y el recibo de cierre. Pasaron integridad, identidad USB, almacenamiento, apertura única, preámbulo del piloto y cierre. La conexión conserva su rechazo estricto. El journal final tiene 62.621 operaciones y cero bytes pendientes. El manifiesto del bundle tiene SHA-256 `81ddf0d8836099a6fd9a31e6c8a6a5f685195f8b298e516f56848265c79ee292`.

| Ventana | Filas incluidas | Filas por tramo de 5 s | Hueco máximo | Estado |
| --- | ---: | --- | ---: | --- |
| S | 145 | 25, 24, 23, 26, 23, 24 | 410,068 ms | Cobertura conforme y declaración registrada. El auditor final marca la ventana inelegible. |
| E | 147 | 25, 24, 22, 25, 25, 26 | 605,295 ms | Límite de 500 ms excedido. El sello fue oportuno y la declaración quedó pendiente. |

E se selló a T1+0,526 ms. El checkpoint registró la suspensión `receive_coverage:RX-02` a T1+3,312 ms. El lector se detuvo y el cierre de RX-02 quedó confirmado en `6710494820325` ns del reloj monotónico del host. El par completo permanece excluido. [Journal](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F03/operations.jsonl) · [Recibo de cierre](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F03/close-receipt.json)

## Reconstrucción del hueco

Se verificaron en las 147 filas de E el hash y número de línea, los offsets de sus bytes, las lecturas de inicio y retorno del LF y los metadatos originales. El máximo se calculó entre retornos de LF consecutivos y con ambos bordes de la ventana. Los bordes midieron 198,107 ms y 13,824 ms. El intervalo máximo empieza 14,399 s después de T0.

| Línea bruta | ID CSI | Bytes `[inicio, fin)` | Índice de lectura del LF | Operación `chunk` | `returned_ns` del LF | Timestamp local (µs) |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 1639 | 1545 | `[1310352, 1311245)` | 10304 | 61388 | 6694880622733 | 316809190 |
| 1640 | 1546 | `[1311245, 1312197)` | 10310 | 61496 | 6695485918201 | 317408889 |

`6695485918201 − 6694880622733 = 605295468 ns = 605,295468 ms`, **105,295468 ms sobre el límite**. Se cotejaron también los eventos `line` 2914 y 2917 del replay. [Bruto](local/piloto-presencia-rx02-20261121/bundles/RX02-PIL-F03/rx-02.serial.log) · [Regla de cobertura](../src/rx02_window_receive.py)

Entre el primer LF y el inicio de la lectura con bytes siguiente (`chunk` 61486, índice 10305) transcurrieron 532,282272 ms. Desde ese inicio al segundo LF transcurrieron 73,013196 ms. Entre ambas lecturas con datos, el journal contiene 95 `tick` y dos `storage_check`. Los IDs y los offsets de las dos líneas son contiguos, `queue_drops` vale 0 en ambas y el reloj local avanzó 599,699 ms. Los dos relojes registran un intervalo prolongado. La evidencia no identifica la causa física ni permite atribuirla a TX, al enlace WiFi, a RX o al transporte del host.

## Continuación del piloto

F04 conserva el orden E→S. El plan permite su preflight pese al rechazo de F03 porque existe cierre verificado. Mantener `B02-2026-11-22` y el mismo arranque de F03, con preflight, solicitud y permiso propios. La apertura de F04 solo procede desde `7010494820325` ns de ese arranque, 300 s después del cierre de F03. [Calendario y permisos](../docs/PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md#calendario-sellado)

El calendario vigente conserva F03 como intento fallido, sin reapertura, sustitución ni traslado de día. REC01 fue una enmienda específica de B01. B02 queda incompleto aunque F04 resulte admisible. La validación requiere dos pares admitidos y su registro íntegro es requisito para abrir la evaluación reservada. Cualquier recuperación requeriría aprobación y sellado prospectivo de una enmienda o de otro bloque de validación, con el criterio de admisión y el modelo congelado. [Política de validación](../docs/PILOTO_PROSPECTIVO_PRESENCIA_RX02_20261121.md#admisión-y-permisos) · [Enmienda B01](../docs/RECUPERACION_RX02_PIL_F02.md#enmienda-aprobada-y-preflight-preparado)

Los SHA-256 de 21 archivos de entrada coincidieron antes y después, incluidos el bundle, los tres registros de preparación de F03, el montaje sellado y el modelo. El modelo conserva `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d`. El replay se ejecutó con escrituras, apertura de dispositivos y acceso a datos fuera del alcance bloqueados. Para reproducir la auditoría nativa desde la raíz del repositorio, ejecutar el siguiente comando. Su salida 1 corresponde al rechazo auditable del par.

```bash
.venv/bin/python -B tools/piloto_presencia_rx02_prospectivo.py audit RX02-PIL-F03
```
