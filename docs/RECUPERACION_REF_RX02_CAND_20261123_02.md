# Propuesta de recuperación de REF con RX-02

El bloque propuesto es `20261123-02` y su primer intento sería `RX02-CAND-20261123-02-REF`. El ID estaba libre al revisar el repositorio. Se propone para el `2026-11-23` en `America/Guayaquil`, sujeto a que el montaje y el arranque nuevos se puedan confirmar ese día. Si la fecha pasa, corresponde asignar un bloque nuevo con la fecha real. La propuesta queda en revisión offline, con preparación y permiso físico pendientes.

## Corrección verificada

Con el CLI anterior, tanto una declaración válida como un vencimiento llegaron a mostrar el prompt en los bytes de una PTY. Al reproducir el avance y borrado de líneas ANSI, el prompt desapareció de la pantalla y del historial visible. En el caso de vencimiento quedaron el encabezado y la detención, unidos al JSON final en la misma línea. Esto reproduce la salida compartida. El bundle físico carece de una transcripción de la pantalla o del teclado, por lo que sigue sin poder determinarse por qué faltó la declaración humana. [Auditoría del intento físico](../results/AUDITORIA_RX02_CAND_20261123_01_REF.md)

La revisión `rx02-cand-ref-fixed-agenda-2` fija una sola solicitud en el plan, termina REF cuando se guarda su declaración válida y verifica `complete` durante el replay. Conserva la solicitud en `A+30 s` con tolerancia de 2 s, la banda de `T0` entre `A+90 s` y `A+120 s`, los 30 s de ventana y el plazo de declaración en `A+210 s`. Se mantienen los perfiles, los criterios de captura y elegibilidad, los umbrales y ambos modelos. La revisión anterior de REF sigue disponible para reauditar evidencia archivada con las fuentes de `6bbcf69`. [Agenda](../src/rx02_presence_reference_agenda.py)

La prueba de terminal ejecuta `acquire REF` por el CLI con PTY de operador y receptor sintético propios. Verifica la salida al finalizar, el journal y el checkpoint de la declaración. Pasaron declaración a tiempo, vencimiento después del cierre y replay hasta `A+430 s` sin segunda solicitud. El caso de vencimiento preservó la orden en la pantalla y mostró «PLAZO VENCIDO». También se verificó el rechazo original al reauditarlo y 37 pruebas de campaña, exportación, candidata, piloto y R9. [Pruebas con PTY](../tests/test_rx02_presence_reference_campaign.py)

## Referencias para el bloque nuevo

| Fuente o sello | SHA-256 |
| --- | --- |
| `src/rx02_presence_reference_agenda.py` | `de4a8b87d69072fb91440c507013db411c0257264e130ec3fb1aaaba1706cf54` |
| `src/rx02_presence_reference_acquisition.py` | `0a90b7a7d7505b6c73616fe3b0dc58dfbcc1f4458967e48468137e311fdd701e` |
| `src/rx02_presence_reference_campaign.py` | `ff49ad8d3d8c1b7edfbb924d4866316f3c94ed403377191a9037efe2095ded8d` |
| `src/rx02_presence_reference_export.py` | `2b177d19a1d604170ffc9f9dceda7be822faf10d14477d898fdc748a392e080c` |
| `src/rx02_presence_reference_candidate.py` | `b8930a5b20c093f0a85312746163f892865ad7e47c00bf8a3633de87991f08ed` |
| `tools/ejecutar_presencia_referencia_rx02.py` | `40fb8d102247709bcee26b4a42c3b092d856486b68a631580f32e7894b9bedc5` |
| Montaje nominal sellado | `bbf6e77bb90aab7325784e6afa76d370b89b8e0f6af34d41effe533cb34dde71` |
| Modelo original congelado | `1ac2fe00a8462322a05ceee9e9b577c46c2dd3a79128c5123a73f0c436d66f4d` |

El bloque `20261123-01` conserva REF rechazada, el manifiesto `ca4498cf1bb1de6bd6fab6c984cd23e527dd99e1045f97e36a36099acd9bfe20` y el permiso consumido `22fbd03ca6aa45d96691a1e6d7da7c6c56fa138913dcd4758c32fc0ac70deeb8`. El bloque nuevo requiere un preflight, una solicitud y una autorización vinculados a su propio plan y a los hashes vigentes. [Procedimiento de campaña](OPERACION_CAMPANA_CANDIDATA_RX02.md)

## Secuencia propuesta

1. Documentar una nueva instancia de montaje con la geometría sellada, un nuevo arranque del host y el cierre de la evaluación original. Confirmar TX-01 en el cargador, RX-02 serie `5C93200689` conectado por USB directo, RX-01 desconectado, terminal interactiva y avisos audibles.
2. Si se confirma la fecha del ID, preparar el bloque con el ejecutor, generar el preflight de `REF` y cotejar su agenda, fuentes e identidad USB antes de generar la solicitud. Revisar el riesgo de ausencia de `READY` y registrar una autorización nueva de una sola apertura para el SHA-256 de esa solicitud.
3. Durante la captura autorizada, mantener el recinto vacío con la puerta cerrada hasta los tres tonos largos. Ante «CIERRE FÍSICO COMPROBADO. Regresa al recinto y declara.» comprobar el tiempo restante y escribir `declare RX02-CAND-20261123-02-REF-E yes` si se cumplieron la condición y los avisos. Ante duda, usar `declare RX02-CAND-20261123-02-REF-E uncertain MOTIVO`. Comprobar el mensaje «DECLARACIÓN GUARDADA» y el resultado de la auditoría.
4. Si REF resulta admisible, auditarla y sellarla en el mismo arranque. El sello de esa REF habilita la preparación posterior de ES y SE en el bloque. Las tres etapas conservan permisos propios.
