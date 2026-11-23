# Auditoría offline de RX02-CAND-20261123-03-ES

El primer fallo fatal fue `availability_lost:RX-02` en el `tick` 29199 del journal. Habían transcurrido 1.000,080 ms desde el retorno de la última fila CSI válida, frente a un límite de frescura de 1.000 ms. La ventana vacía ya había terminado y quedaban 60,554 s para declarar. El auditor reprodujo el rechazo `Bundle sin admisión nativa para comparison (schedule, windows, no_fatal)`. [Journal](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/operations.jsonl#L29200) · [Resumen](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/summary.json)

## Arranque y ventanas

La única apertura ocurrió 464,547 s después del cierre auditado de REF. En el bruto de ES, la línea 93 contiene el `READY` de RX-02 y la 94 el retorno de `app_main`. Las filas 95–97 habilitaron la disponibilidad inicial en `A=992911369968 ns`. La política nativa admitió el preámbulo conservado. La calidad estricta de la conexión quedó rechazada. [Bruto](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/rx-02.serial.log#L93) · [Eventos](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/events.json)

| Ventana | Estado | Cobertura y declaración |
| --- | --- | --- |
| E, vacía | Completó 30 s, de `1084311068346` a `1114311068346 ns` (de A+91,400 a A+121,400 s). | Pasó cobertura con 139 filas, bins de 5 s `[23, 22, 25, 23, 21, 25]` y hueco máximo de 415,410 ms. La etiqueta quedó `pending`, sin operación `declare`. Su plazo era A+210 s (`1202911369968 ns`). La suspensión y la etiqueta pendiente excluyen la ventana. |
| S, sentada | Quedó suspendida antes de la solicitud prevista en A+240 s. | No se abrió una ventana para medir cobertura. El plazo previsto A+420 s (`1412911369968 ns`) quedó sin activar. |

## Pérdida de frescura y prompt

El último bloque leído, `chunk` con `seq=29091`, entregó 2.321 bytes y completó las líneas 759–761. Las tres filas comparten la marca de retorno `1141356992694 ns`. La última tiene ID 666, `queue_drops=0` y termina en LF. El journal registró ese bloque 451,076 ms después de su retorno. Entre ese bloque y el primer fatal hubo 104 `tick` sin otro bloque de datos. El `tick` anterior al fatal aún tenía una edad de 994,743 ms para la última fila. La suspensión quedó en `1142357072948 ns` (A+149,446 s), después de 1.000,080 ms sin una fila CSI válida más reciente. El desfase entre retorno y registro agrupa varias operaciones del host. Los archivos no identifican qué originó la falta de nuevas filas en el host. [Último bloque](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/operations.jsonl#L29092) · [Control de frescura](../src/persistent_presence_v4.py#L302)

El acuse del tono corto de fin de E habilitó el prompt en A+131,906 s. Al fallo habían pasado 17,540 s desde ese acuse. El acuse acredita reproducción en software. ES usa `PilotConsole`, que escribe la orden `declare RX02-CAND-20261123-03-ES-E yes` como estado repintable. En una PTY propia, con el estado y las marcas del replay, la orden y el contador se mostraron y el repintado de «ADQUISICIÓN DETENIDA» los borró. El mensaje genérico de inicio permaneció. El bundle físico carece de una transcripción de pantalla, por lo que la visibilidad real y la audibilidad para el operador quedan indeterminadas. [Selección de consola](../src/rx02_presence_reference_acquisition.py#L181) · [Estado de ES](../tools/piloto_presencia_rx02_prospectivo.py#L35) · [Repintado](../src/devrep_keyboard_prompt.py#L153)

## Permiso, cierre e integridad

El permiso se consumió antes de abrir, con `consumed=true` y `retry_allowed=false`. Los hashes del comprobante coinciden con la solicitud y la autorización guardadas. El `closed` en `seq=29201` y el recibo verifican que se detuvo el lector, retornó `close` de pySerial y se liberaron todos los descriptores. El resumen confirma una apertura, un cierre, cero reintentos, `is_open=false` y `fd=null`. El checkpoint guardó las 29.205 operaciones con cero bytes pendientes y sin escritor activo. [Consumo](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/authorization-consumed.json) · [Cierre](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/close-receipt.json) · [Checkpoint](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/checkpoint-status.json)

El manifiesto `64b33cc8e9d95a750900358da8a69243cbede1f2c80714f249d923e1e52e9d7d` coincide con la finalización. El replay reprodujo los eventos, el resumen y el recibo a partir del bruto y el journal. [Manifiesto](local/campana-presencia-rx02-candidata/20261123-03/bundles/RX02-CAND-20261123-03-ES/manifest.json) · [Finalización](local/campana-presencia-rx02-candidata/20261123-03/preparacion/RX02-CAND-20261123-03-ES/finalizacion.json)

| Original conservado | SHA-256 |
| --- | --- |
| `rx-02.serial.log` | `558594010021f3400264c820a05c81560403d270022779c16ddd7b13244255ce` |
| `operations.jsonl` | `749d1aae617bd780dae7d4f4e3cd8279fbecdd9e8c0443d617c48a5c1de86227` |
| `summary.json` | `17ac03e5882d9a5cbec14722db7cb38703e5c5b52a92cefa5bfa99e170569837` |

Pasaron las seis pruebas offline de campaña y la comprobación del prompt en PTY. Se conservaron los originales, umbrales, etiquetas, modelos y sello de REF. El UART quedó cerrado. ES conserva su rechazo y SE carece de preparación.
