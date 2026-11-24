# Auditoría offline de RX02-CAND-20261123-04-SE

El primer fallo fatal es **`receive_coverage:RX-02`**, activado por la operación **`seal_checkpointed`, `seq=24294`, línea 24295 del journal**, en **`1758928494465 ns` monotónicos**, A+121,397004720 s. La ventana sentada contiene un único hueco de **612,729343 ms**, superior al máximo vigente de 500 ms. El replay reproduce exactamente `Bundle sin admisión nativa para comparison (schedule, windows, no_fatal)`. Los tres motivos finales son consecuencias del rechazo de cobertura y de la interrupción del par S→E. La disponibilidad inicial, la identidad, el almacenamiento y el cierre pasan sus comprobaciones nativas.

La evidencia estructurada, con los hashes anteriores a la auditoría, está en [AUDITORIA_RX02_CAND_20261123_04_SE.evidencia.json](AUDITORIA_RX02_CAND_20261123_04_SE.evidencia.json). Todos los instantes siguientes son del reloj monotónico host del bundle; no se convierten a hora civil sin una correspondencia registrada.

## Primer fallo causal y evidencia bruta

| Evidencia | Última fila antes del hueco | Primera fila después del hueco |
| --- | --- | --- |
| Línea del bruto | 624 | 625 |
| ID CSI | 531 | 532 |
| Timestamp local original, µs | 110123876 | 110723954 |
| Retorno de la lectura que completa LF, ns host | 1746302222641 | 1746914951984 |
| Intervalo de bytes, inicio incluido y fin excluido | [459675, 460428) | [460428, 461305) |
| `chunk` que completa LF, `seq` / línea de journal | 21778 / 21779 | 21898 / 21899 |
| `queue_drops` / error de continuidad | 0 / ninguno | 0 / ninguno |

El hueco host queda constatado al completar la fila 532 en `chunk seq=21898`: 612729343 ns entre retornos, dentro de S, entre T0+17,377357688 s y T0+17,990087031 s. El reloj local también avanza **600078 µs**. Los IDs son consecutivos: esto no acredita una pérdida de registros numerados ni permite calcular pérdidas RF. [Bruto, línea 624](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/rx-02.serial.log#L624) · [Journal, línea 21899](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/operations.jsonl#L21899)

Entre el `chunk` que termina la fila 531 y el primero de la 532 (`seq=21884`) hay **103 ticks y dos controles de almacenamiento**, sin otro `chunk`; la separación máxima entre esos ticks es 5,512762 ms. El journal registra bloques con datos, no cada consulta de disponibilidad al descriptor. La evidencia no respalda una pausa global del coordinador de 600 ms, pero tampoco localiza el origen físico del hueco entre RF, firmware y transporte USB/host. No se confunden los relojes: la cobertura usa retornos host; el timestamp local es evidencia adicional.

La decisión fatal se difiere hasta el sello de la ventana. `seal_window seq=24293`, en `1758925710819 ns`, conserva la frontera hasta `seq=24292`, 509727 bytes, 682 líneas y cola cero; llega 0,845866 ms después de T1, dentro del drenaje permitido de 50 ms. **`seal_checkpointed seq=24294`** confirma el sello durable y evalúa la cobertura 3,629512 ms después de T1. Esa es la primera operación que establece `fatal`; produce `suspended`, evento `seq=1181`. [Journal causal](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/operations.jsonl#L24295) · [Evaluación al checkpoint](../src/rx02_devrep_r9_n01.py#L111) · [Criterio de cobertura](../src/rx02_window_receive.py#L39)

## Disponibilidad inicial y continuidad

La única apertura está en `opened seq=3`, `1636111162864 ns`, con identidad USB **5C93200689**, VID/PID `1a86:55d3`, ruta por identidad y huella del descriptor iguales a las verificadas. El nombre observado `ttyACM0` no se usa como identidad persistente. Ocurre **414,256906132 s** después del cierre auditado de ES, por encima del mínimo de 300 s.

El bruto conserva residuos y arranque. `READY` figura en la línea 91 y el retorno de `app_main` en la 92. Las filas 93–95, IDs 0–2, habilitan **A=`1637531489745 ns`**, en `tick seq=288`, línea 289 del journal; el checkpoint del preámbulo queda en `seq=289`. La política nativa admite ese preámbulo localizado antes de READY. La calidad estricta de la conexión conserva su rechazo por formato/preámbulo; ese antecedente no es el fallo fatal que impide esta comparación. [READY](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/rx-02.serial.log#L91)

La conexión conserva **590 filas CSI**, IDs 0–589 consecutivos, `queue_drops=0` constante y ningún error de continuidad en esas filas. El máximo intervalo entre filas completas es el mismo de 612,729343 ms. No aparece `availability_lost:RX-02`, cuyo límite de frescura es 1000 ms. El límite de cobertura de 500 ms sigue siendo independiente y más estricto.

## Ventanas y declaraciones

| Etapa | Instantes y resultado |
| --- | --- |
| Solicitud S | `request seq=6139`, `1667534669761 ns`, A+30,003180016 s; dentro del plazo de solicitud. |
| Aviso de establecer S | Acuse software satisfactorio en `1698288550644 ns`; no prueba audibilidad humana. |
| Ventana S | T0=`1728924864953 ns`, T1=`1758924864953 ns`: 30 s, A+91,393375208 a A+121,393375208 s; comienzo dentro del rango A+90 a A+120 s. |
| Cobertura S | 141 filas, mínimo 120; bins de 5 s `[23,24,24,23,24,23]`, mínimo 15 por bin: ambos pasan. El hueco 612,729343 ms excede 500 ms: falla. |
| Declaración S | `pending`, ninguna operación `declare`, sin tono de fin de ventana satisfactorio ni prompt habilitado por ese tono. El rechazo ocurre antes del plazo `1847531489745 ns` (A+210 s), con 88,602995280 s restantes. No es un vencimiento de declaración. |
| Ventana E | No solicitada ni iniciada. La solicitud prevista en `1877531489745 ns` (A+240 s) y su plazo A+420 s no se activaron. |

La agenda termina con `administrative_ok=true`, `failures=[]`, `complete=false` y `native_fatal=receive_coverage:RX-02`. El chequeo final `schedule=false` exige además las dos ventanas y las marcas `last=[false,true]`; solo existe S con `last=false`. `windows=false` conserva S inelegible y E no solicitada; `no_fatal=false` conserva la suspensión. La ausencia de declaración y de E es posterior al fallo de cobertura, sin aprobación retrospectiva de etiquetas. [Resumen original](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/summary.json) · [Chequeos de admisión](../src/rx02_presence_reference_export.py#L154)

## Permiso y cierre

El comprobante conserva `consumed=true` y `retry_allowed=false`. Su solicitud SHA-256 es `2256c8e76c2dfaa77bc22b1ac6ce8f7e3f29e98ce447e405a3854d8c004fd144`; la autorización es `19dd16174116ed3aa2ed9134487334da2d1aa4ab5577ea1e1cebd8a3e949e064`. Ambos hashes coinciden con los archivos de preparación y las copias de procedencia. La implementación escribe y sincroniza el consumo antes de `begin` y de abrir. El comprobante no tiene timestamp propio: no se inventa una hora de consumo. [Consumo](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/authorization-consumed.json) · [Orden de consumo y apertura](../src/rx02_presence_reference_acquisition.py#L84)

`closing seq=24295` pide detener el lector; **`closed seq=24296`, `1758931625173 ns`**, confirma lector detenido, retorno de `close` de pySerial y liberación de todos los descriptores, 3,130708 ms después del fatal. El runtime registra **una apertura, un cierre, cero reintentos**, `is_open=false`, `fd=null`, lector de arranque detenido y cola final de cero bytes. El cierre tiene prueba independiente del temporizador. Los avisos software de fallo y cierre obtienen acuses satisfactorios; no certifican escucha humana. Estos son estados históricos comprobados en el bundle, sin consultar ni abrir dispositivos actuales. [Recibo](local/campana-presencia-rx02-candidata/20261123-04/bundles/RX02-CAND-20261123-04-SE/close-receipt.json)

## Integridad y replay

Los tamaños e inventarios de los tres manifiestos pasan. El replay nativo verifica secuencia de operaciones, hashes y cobertura íntegra del bruto, fronteras y checkpoints; reproduce exactamente estado, eventos y recibo. SE conserva **24300 operaciones**, 3940 bloques/sincronizaciones de bruto, 43 checkpoints, `last_durable_seq=24299`, cero bytes pendientes y `no_inflight_writer=true`.

| Original SE | SHA-256 |
| --- | --- |
| `manifest.json` | `a49bde25283eda338f74e4dc95c2e0386bf0fcbb0ce277338fb523da36895785` |
| `rx-02.serial.log` | `ca2df5a52629ddd41b95fe9b00198ae5a809d4cf603290ce7e1c909e998c9f0d` |
| `operations.jsonl` | `fba41336dddab129d1f628155c61d87d1d2097d73f67ce5a570dae161f7a23a6` |
| `summary.json` | `6e91f37c19ad44273746e42ab6f9b5689132d524290cd822c2e987f6b05c723d` |

REF y ES se reauditaron sin modificarlos: REF tiene 146 filas elegibles en E; ES tiene 147/149 en E/S, con declaraciones guardadas, cierre y admisión nativa. Sus permisos propios están consumidos y sus runtime conservan una apertura/cierre cada uno. El sello REF **`a1f65f8f861c91bb3012eace9b3c9504474d7bd577b6380fa0128825b33cb7c8`** coincide con la exportación reauditable y con el vínculo del plan SE. SE impide completar la comparación del bloque; no se generan predicciones ni se combinan intentos.

## Diferencia con el bloqueo previo por terminal no TTY

El bloqueo previo por terminal no TTY es un antecedente comunicado por el usuario. `Campaign.acquire` ejecuta `require_terminal()` **antes** de leer el permiso, crear el bundle o construir la sesión; la sesión también comprueba la terminal antes de crear el journal y consumir la autorización. Si stdin o stdout no es TTY, lanza `Se requiere la terminal normal del operador` y no llega a abrir ni consumir por esa ruta. [Guardia inicial](../src/rx02_presence_reference_campaign.py#L262) · [Condición TTY](../tools/ejecutar_devrep_r8_n01.py#L49)

El bundle SE auditado pertenece al intento físico posterior: contiene consumo, apertura, 509727 bytes adquiridos y cierre comprobado. El error de admisión aparece al auditar **después de finalizar** la adquisición. El bloqueo no TTY no cuenta como una segunda apertura física ni explica el hueco de cobertura. Los originales del bloque no contienen una transcripción de aquel bloqueo; su instante y número de invocaciones fallidas no se deducen del journal físico.

## Comprobaciones y conservación

Se ejecutaron **19 pruebas offline**, cero fallos, errores u omisiones: `test_rx02_window_receive`, `test_rx02_presence_reference_export` y `test_rx02_presence_reference_campaign`. Usan datos inventados y PTY propios; no constituyen una nueva validación física. Replay y pruebas corrieron directamente con barrera de auditoría Python que bloquea acceso a UART físicos, procesos/red y escritura fuera de `/tmp` y PTY sintéticos en las pruebas; no se afirma aislamiento mediante Bubblewrap.

Los **63 archivos originales del bloque**, incluidas preparaciones, REF, ES, SE, audios y sellos, conservan exactamente sus SHA-256 anteriores a esta auditoría. Las fuentes de campaña coinciden con el bloque. El modelo congelado conserva SHA-256 `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d` y el montaje sellado `bbf6e77bb90aab7325784e6afa76d370b89b8e0f6af34d41effe533cb34dde71`. No se abrió UART, reintentó, preparó otro bloque, modificó hardware, originales, modelos o umbrales, ni se calibró o entrenó.
