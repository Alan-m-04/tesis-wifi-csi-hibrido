# Auditoría offline de RX02-CAND-20261123-01-REF

El intento físico completó la toma de 30 s y cerró RX-02. La primera parada fatal ocurrió después del cierre, al vencer el plazo de la declaración de la ventana vacía. El replay reprodujo `Bundle sin admisión nativa para reference (schedule, windows, no_fatal)`. El intento queda rechazado como referencia del bloque. [Resumen](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/summary.json)

## Secuencia verificada

| `seq` del journal | Tiempo monotónico (ns) | Evidencia |
| --- | ---: | --- |
| 3 | 589110319057 | `opened` confirma la única apertura física de RX-02, con identidad vinculada al descriptor. |
| 5923 | 620358781278 | `request` solicita `RX02-CAND-20261123-01-REF-E` con `last=true`. |
| 23113–23114 | 711752558394–711755442131 | Sello de la ventana dentro del plazo de drenaje y checkpoint durable. |
| 25086 | 722269345139 | `closed` confirma la parada del lector y la liberación de los descriptores. |
| 25442 | 724271905675 | `cue_ack` confirma que el software terminó de reproducir el aviso de cierre. Quedaban 76,082 s hasta el plazo de la declaración. |
| 39026 | 800354731847 | `tick` cruza el plazo de `A+210 s` (`800354175517` ns). El reductor emite `missing_declaration_by_deadline` y fija `fatal=interrupt`. |

El journal carece de operaciones `declare`, `interrupt` externas o `io_error`. El `interrupt` del resumen surge dentro del `tick` que detectó el vencimiento. Los registros permiten confirmar la reproducción del aviso en software. La audibilidad y cualquier entrada que no llegara como orden al journal quedan indeterminadas. [Journal, línea 39027](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/operations.jsonl#L39027) · [Evento de agenda, `seq` 1299](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/events.json#L23533)

El preámbulo conservó 87 anomalías localizadas antes de `READY`, incluida una primera línea con UTF-8 inválido. Pasó el criterio nativo de preámbulo. La ventana pasó de `T0=681752194463` a `T1=711752194463` ns y quedó `complete` con 150 filas, `[24, 26, 25, 25, 25, 25]` por bin de 5 s y un hueco máximo de 226,018 ms. La etiqueta quedó `pending`. En la auditoría, la suspensión activa las exclusiones `connection_suspended` y `anomaly_intersects_or_unlocated` por el intervalo del `interrupt` sin inicio localizado. La etiqueta pendiente activa `label_quality_ok` como motivo de rechazo. Pasaron preámbulo, identidad, almacenamiento, cierre y conexión única. [Resumen](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/summary.json) · [Criterios de admisión](../src/rx02_presence_reference_export.py#L148)

## Consumo, cierre e integridad

El marcador persistido antes de abrir contiene `consumed=true` y `retry_allowed=false`. Sus hashes coinciden con la solicitud y la autorización guardadas. El recibo de cierre contiene `selected_confirmed=true` y `read_loop_stopped=true`, con prueba `pyserial_close_returned_and_all_fds_released` y sin error. El resumen registra un intento de apertura y uno de cierre, cero reintentos, `startup_reader_stopped=true`, `is_open=false` y `fd=null`. [Consumo](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/authorization-consumed.json) · [Recibo de cierre](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/close-receipt.json)

El SHA-256 del manifiesto coincide con la finalización (`ca4498cf1bb1de6bd6fab6c984cd23e527dd99e1045f97e36a36099acd9bfe20`). El replay verificó los hashes del bruto y del prefijo del journal del recibo, reprodujo los eventos y el resumen, y comprobó las 39 029 operaciones, 4 204 lecturas, cero bytes pendientes y ausencia de escritor activo al final. [Finalización](local/campana-presencia-rx02-candidata/20261123-01/preparacion/RX02-CAND-20261123-01-REF/finalizacion.json) · [Checkpoint final](local/campana-presencia-rx02-candidata/20261123-01/bundles/RX02-CAND-20261123-01-REF/checkpoint-status.json)

## Compatibilidad de la ventana única

El coordinador de campaña toma el número de ventanas del plan, marca la única `E` como final y termina tras el cierre y la declaración. El exportador admite la cantidad y la marca final que indica ese plan, con agenda administrativa válida y elegibilidad nativa. En un replay bifurcado en memoria tras el acuse de audio, una orden `declare … yes` hipotética completó el coordinador y la ventana resultó elegible. Esa orden fue una prueba de software y no se incorporó al bundle. Pasaron las seis pruebas de campaña y exportación con PTY propios y CSI inventado, incluida la admisión completa de una REF sintética de una sola ventana. [Coordinador de campaña](../src/rx02_presence_reference_acquisition.py#L81) · [Auditor de campaña](../src/rx02_presence_reference_export.py#L148) · [Prueba integral](../tests/test_rx02_presence_reference_campaign.py#L107)

La agenda DEVREP heredada sigue esperando dos slots y calcula `complete=false` con una sola ventana incluso si está declarada. Si se mantiene el reductor activo más allá de `A+242 s`, exige la segunda solicitud y emite `missing_scheduled_request`. Esa limitación de integración es reproducible en memoria. El exportador de campaña evita depender de `complete` y el fallo real sucedió antes, a `A+210 s`, por falta de declaración registrada. La causa de esa ausencia queda abierta. [Agenda y criterio de completitud de DEVREP](../src/rx02_devrep_r7_n01/contract.py#L118)

Se conservaron el bundle, las preparaciones y los modelos. La auditoría se ejecutó en lectura, sin relanzar REF, abrir UART, sellar la referencia ni preparar ES o SE.
